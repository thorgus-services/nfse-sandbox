"""Codec de payloads ``gzip + base64`` — stdlib puro, sem I/O.

O contrato da NFS-e Nacional transporta o XML compactado em gzip e codificado
em base64 (``*XmlGZipB64``). ``decodificar`` desfaz a codificação e devolve o
texto XML, recusando cada cenário com o código correspondente do contrato:

- ``E1225`` — base64 ou gzip inválido (payload não é gzip+base64).
- ``E1226`` — XML malformado (well-formedness via ``xml.etree``).
- ``E1228`` — uso de prefixo de namespace no XML.
- ``E1229`` — bytes descompactados fora de UTF-8.

Fontes: ``docs/nfse-nacional-simulador.openapi.yaml`` (códigos ``E1225`` a
``E1229``) e ``specs/004-core/design.md`` §3.1.

``codificar`` é a inversa exata (UTF-8 → gzip → base64) e produz
``nfseXmlGZipB64``/``eventoXmlGZipB64``/``ArquivoXml`` das respostas.

Decisões de implementação (não norma):

- O bloco ``ds:Signature`` do XMLDSig é legítimo e usa o prefixo ``ds:``; por
  isso a varredura de ``E1228`` tem uma whitelist explícita do prefixo
  sancionado ``ds`` e do namespace padrão (prefixo vazio, usado pelos elementos
  do próprio documento).
- A validação de conteúdo vive só no lado da leitura. ``codificar`` recebe XML
  que o ``core`` acabou de construir e validar (``xsd``/``rules``), então
  revalidar aqui duplicaria o trabalho e criaria códigos de erro no caminho de
  saída, onde o contrato não os prevê.
- ``mtime=0`` é explícito: o cabeçalho gzip de ``mtime=None`` pode embutir o
  relógio do interpretador, e a pureza destes módulos exige bytes
  determinísticos para entrada idêntica.
"""

from __future__ import annotations

import base64
import binascii
import gzip
import io
import xml.etree.ElementTree as ElementTree
import zlib

# Prefixos aceitos: o namespace padrão (``xmlns="..."``) e o ``ds:`` do XMLDSig.
_PREFIXOS_SANCIONADOS = frozenset({"", "ds"})


class PayloadInvalido(ValueError):
    """E1225 — falha ao descompactar gzip/base64."""

    codigo: str = "E1225"

    def __init__(self, etapa: str, motivo: str) -> None:
        self.etapa = etapa
        self.motivo = motivo
        super().__init__(f"Payload inválido ({etapa}): {motivo}")


class XmlMalformado(ValueError):
    """E1226 — XML malformado."""

    codigo: str = "E1226"

    def __init__(self, motivo: str) -> None:
        self.motivo = motivo
        super().__init__(f"XML malformado: {motivo}")


class PrefixoNamespaceInvalido(ValueError):
    """E1228 — uso de prefixo de namespace no XML."""

    codigo: str = "E1228"

    def __init__(self, prefixos: tuple[str, ...]) -> None:
        self.prefixos = prefixos
        super().__init__("Prefixo de namespace não permitido: " + ", ".join(prefixos))


class XmlForaDeUtf8(ValueError):
    """E1229 — XML não está em UTF-8."""

    codigo: str = "E1229"

    def __init__(self, motivo: str) -> None:
        self.motivo = motivo
        super().__init__(f"XML fora de UTF-8: {motivo}")


def decodificar(payload: str) -> str:
    """Decodifica ``base64(gzip(xml UTF-8))`` e devolve o texto XML."""
    if not isinstance(payload, str):
        raise TypeError(f"payload deve ser str, recebido {type(payload).__name__}")
    compactado = _de_base64(payload)
    bytes_xml = _descompactar(compactado)
    texto = _decodificar_utf8(bytes_xml)
    _validar_xml(bytes_xml)
    return texto


def codificar(xml: str) -> str:
    """Codifica XML como ``base64(gzip(xml UTF-8))`` — inversa de ``decodificar``."""
    if not isinstance(xml, str):
        raise TypeError(f"xml deve ser str, recebido {type(xml).__name__}")
    compactado = gzip.compress(xml.encode("utf-8"), mtime=0)
    return base64.b64encode(compactado).decode("ascii")


def _de_base64(payload: str) -> bytes:
    # base64Binary admite espaços em branco no espaço lexical; removê-los antes
    # do validate evita rejeitar payloads apenas line-wrapped.
    limpo = "".join(payload.split())
    try:
        return base64.b64decode(limpo, validate=True)
    except (binascii.Error, ValueError) as erro:
        raise PayloadInvalido("base64", str(erro)) from erro


def _descompactar(dados: bytes) -> bytes:
    if not dados:
        raise PayloadInvalido("gzip", "payload vazio")
    try:
        return gzip.decompress(dados)
    except (OSError, EOFError, zlib.error) as erro:
        raise PayloadInvalido("gzip", str(erro)) from erro


def _decodificar_utf8(dados: bytes) -> str:
    try:
        return dados.decode("utf-8")
    except UnicodeDecodeError as erro:
        raise XmlForaDeUtf8(str(erro)) from erro


def _validar_xml(dados: bytes) -> None:
    prefixos: set[str] = set()
    try:
        for _, (prefixo, _uri) in ElementTree.iterparse(
            io.BytesIO(dados), events=("start-ns",)
        ):
            prefixos.add(prefixo)
    except ElementTree.ParseError as erro:
        raise XmlMalformado(str(erro)) from erro
    invasores = tuple(sorted(prefixos - _PREFIXOS_SANCIONADOS))
    if invasores:
        raise PrefixoNamespaceInvalido(invasores)
