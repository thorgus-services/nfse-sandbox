"""Validação XSD dual (1.01/1.02) dos documentos da NFS-e — único módulo com lxml.

O pacote 1.01 valida os leiautes 1.00 e 1.01 (``TVerNFSe`` = ``1\\.00|1\\.01``);
o pacote 1.02 valida ``1\\.02``. O pacote é escolhido pelo atributo ``versao`` do
elemento raiz, nunca pela forma do conteúdo, e uma versão ausente ou fora do
conjunto é rejeitada com ``E1235``.

O XSD 1.01 traz um defeito em ``TSSerieDPS``
(``docs/official/xsd/1.01/tiposSimples_v1.01.xsd:161``): o padrão
``^0{0,4}\\d{1,5}$`` usa âncoras e ``\\d``, que a regex XSD não interpreta como
âncoras nem como classe de dígitos. O loader corrige o padrão **em memória**,
apenas para o pacote 1.01, para ``0{0,4}[0-9]{1,5}`` — a regex XSD já casa o
valor inteiro, então as âncoras precisam sair para o patch surtir efeito. O
1.02 já saiu corrigido na origem (``[0-9]{1,4}|[0-8][0-9]{4}``) e não recebe
patch. Nenhum byte de ``docs/official/`` é reescrito.

Design: ``specs/004-core/design.md`` §1.1, §1.2 e §3.2.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from lxml import etree  # type: ignore  # lxml 6 não publica stubs (sem py.typed)

_PACOTE_101: Final = "1.01"
_PACOTE_102: Final = "1.02"
_PACOTE_POR_VERSAO: Final[dict[str, str]] = {
    "1.00": _PACOTE_101,
    "1.01": _PACOTE_101,
    "1.02": _PACOTE_102,
}
_RAIZES_VALIDAVEIS: Final[frozenset[str]] = frozenset(
    {"DPS", "NFSe", "evento", "pedRegEvento"}
)
_ARQUIVO_TIPOS_SIMPLES_101: Final = "tiposSimples_v1.01.xsd"
_PADRAO_SERIE_DEFEITUOSO: Final = "^0{0,4}\\d{1,5}$"
_PADRAO_SERIE_CORRIGIDO: Final = "0{0,4}[0-9]{1,5}"


class SchemaInvalido(ValueError):
    """E1235 — versão ausente/desconhecida ou documento inválido no pacote."""

    codigo: str = "E1235"

    def __init__(self, motivo: str) -> None:
        self.motivo = motivo
        super().__init__(f"Documento inválido para o schema: {motivo}")


class PatchXsdInesperado(RuntimeError):
    """O XSD 1.01 divergiu do defeito conhecido; falha alto em vez de patch cego."""

    def __init__(self, arquivo: str, ocorrencias: int) -> None:
        self.arquivo = arquivo
        self.ocorrencias = ocorrencias
        super().__init__(
            f"Padrão defeituoso de TSSerieDPS esperado uma vez em {arquivo}, "
            f"encontrado {ocorrencias} vez(es)"
        )


@dataclass
class ValidadoresXml:
    """Valida documentos contra o pacote 1.01 ou 1.02 escolhido por ``@versao``."""

    dir_101: Path
    dir_102: Path
    _tipos_simples_101: str
    _esquemas: dict[tuple[str, str], etree.XMLSchema] = field(default_factory=dict)

    def validar(self, xml: str) -> None:
        """Valida ``xml`` contra o pacote selecionado; levanta ``E1235`` em erro."""
        raiz = _parsear(xml)
        pacote = _pacote_da_versao(raiz)
        nome = etree.QName(raiz).localname
        if nome not in _RAIZES_VALIDAVEIS:
            raise SchemaInvalido(f"elemento raiz sem schema: {nome}")
        esquema = self._esquema(pacote, nome)
        try:
            esquema.assertValid(raiz)
        except etree.DocumentInvalid as erro:
            raise SchemaInvalido(str(erro)) from erro

    def _esquema(self, pacote: str, raiz: str) -> etree.XMLSchema:
        chave = (pacote, raiz)
        esquema = self._esquemas.get(chave)
        if esquema is None:
            esquema = self._compilar(pacote, raiz)
            self._esquemas[chave] = esquema
        return esquema

    def _compilar(self, pacote: str, raiz: str) -> etree.XMLSchema:
        diretorio = self.dir_101 if pacote == _PACOTE_101 else self.dir_102
        parser = etree.XMLParser()
        if pacote == _PACOTE_101:
            parser.resolvers.add(_ResolverSerieDps(self._tipos_simples_101))
        caminho = diretorio / f"{raiz}_v{pacote}.xsd"
        return etree.XMLSchema(etree.parse(str(caminho), parser))


class _ResolverSerieDps(etree.Resolver):
    """Serve a versão corrigida em memória de ``tiposSimples_v1.01.xsd``."""

    def __init__(self, tipos_simples: str) -> None:
        super().__init__()
        self._tipos_simples = tipos_simples

    def resolve(self, url: str, pubid: str, context: object) -> object:
        if Path(url).name == _ARQUIVO_TIPOS_SIMPLES_101:
            return self.resolve_string(self._tipos_simples, context, base_url=url)
        return None


def carregar_validadores(dir_101: Path, dir_102: Path) -> ValidadoresXml:
    """Carrega os dois pacotes injetados e prepara o patch em memória do 1.01."""
    tipos_simples = _tipos_simples_corrigido(Path(dir_101))
    return ValidadoresXml(Path(dir_101), Path(dir_102), tipos_simples)


def _tipos_simples_corrigido(dir_101: Path) -> str:
    caminho = dir_101 / _ARQUIVO_TIPOS_SIMPLES_101
    texto = caminho.read_text(encoding="utf-8")
    ocorrencias = texto.count(_PADRAO_SERIE_DEFEITUOSO)
    if ocorrencias != 1:
        raise PatchXsdInesperado(_ARQUIVO_TIPOS_SIMPLES_101, ocorrencias)
    return texto.replace(_PADRAO_SERIE_DEFEITUOSO, _PADRAO_SERIE_CORRIGIDO)


def _parsear(xml: str) -> etree._Element:
    try:
        return etree.fromstring(xml.encode("utf-8"))
    except etree.XMLSyntaxError as erro:
        raise SchemaInvalido(str(erro)) from erro


def _pacote_da_versao(raiz: etree._Element) -> str:
    versao = raiz.get("versao")
    pacote = _PACOTE_POR_VERSAO.get(versao or "")
    if pacote is None:
        raise SchemaInvalido(f"@versao ausente ou desconhecida: {versao!r}")
    return pacote
