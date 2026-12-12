"""Assinatura e verificação XMLDSig enveloped — único módulo com signxml.

A assinatura cobre o elemento que carrega o atributo de identificação
(``infDPS``/``infNFSe``) e é anexada à raiz do documento, com
``Reference URI="#<Id>"``. Os algoritmos de digest, assinatura e
canonicalização — e a lista de transforms — são injetados em
``ConfigXmlDsig``: nenhuma fonte oficial nomeia o algoritmo
(``docs/notas-implementacao.md`` §4.1), então a escolha RSA-SHA256 + C14N é
decisão de implementação, não regra, e trocável sem editar a lógica.

O emitente é localizado pelo caminho injetado (``caminho_emitente``) e o
documento do assinante é extraído do certificado embutido em
``ds:X509Certificate`` via ``certs/inspect.py``. Validade e cadeia do
certificado não são verificadas pelo simulador; a assinatura é conferida com
o próprio certificado embutido.

Design: ``specs/004-core/design.md`` §1.6 e §3.4.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
from enum import Enum
from io import BytesIO
from typing import Any, Final
from xml.etree import ElementTree as std

from signxml import (
    CanonicalizationMethod,
    DigestAlgorithm,
    SignatureConfiguration,
    SignatureMethod,
    XMLSignatureProcessor,
    XMLSigner,
    XMLVerifier,
    exceptions,
    methods,
)

from nfse_sandbox.certs.generate import MaterialCertificado
from nfse_sandbox.certs.inspect import inspecionar_titular

_NAMESPACE_XMLDSIG: Final = "http://www.w3.org/2000/09/xmldsig#"


class AssinaturaInvalida(ValueError):
    """E0714 — assinatura XMLDSig inválida (integridade, reference ou digest)."""

    codigo: str = "E0714"

    def __init__(self, motivo: str) -> None:
        self.motivo = motivo
        super().__init__(f"Assinatura XMLDSig inválida: {motivo}")


class AssinaturaAusente(ValueError):
    """E0717 — documento sem ``ds:Signature`` e aceitação não configurada."""

    codigo: str = "E0717"

    def __init__(self, motivo: str) -> None:
        self.motivo = motivo
        super().__init__(f"Assinatura XMLDSig ausente: {motivo}")


class AssinanteDivergente(ValueError):
    """E0718 — documento do certificado do assinante difere do emitente."""

    codigo: str = "E0718"

    def __init__(self, assinante: str, emitente: str) -> None:
        self.assinante = assinante
        self.emitente = emitente
        super().__init__(f"Assinante {assinante!r} difere do emitente {emitente!r}")


@dataclass(frozen=True)
class ConfigXmlDsig:
    """Algoritmos, transforms e caminhos injetados para assinar/verificar."""

    assinatura_uri: str
    digest_uri: str
    canonicalizacao_uri: str
    transforms: tuple[str, ...]
    atributo_id: str
    caminho_emitente: tuple[str, ...]

    def __post_init__(self) -> None:
        _validar_uri(self.assinatura_uri, SignatureMethod, "assinatura")
        _validar_uri(self.digest_uri, DigestAlgorithm, "digest")
        _validar_uri(
            self.canonicalizacao_uri, CanonicalizationMethod, "canonicalização"
        )
        if not self.transforms or not all(self.transforms):
            raise ValueError("transforms deve listar ao menos um URI")
        if not self.atributo_id.strip():
            raise ValueError("atributo_id não pode ser vazio")
        if not self.caminho_emitente or not all(self.caminho_emitente):
            raise ValueError("caminho_emitente deve ter ao menos um elemento")


def assinar(xml: str, material: MaterialCertificado, config: ConfigXmlDsig) -> str:
    """Assina ``xml`` (enveloped, ``Reference #Id``) e devolve o XML assinado."""
    raiz = XMLSignatureProcessor().get_root(xml)
    referencia = _referencia(raiz, config.atributo_id)
    assinador = XMLSigner(
        method=methods.enveloped,
        signature_algorithm=config.assinatura_uri,
        digest_algorithm=config.digest_uri,
        c14n_algorithm=config.canonicalizacao_uri,
    )
    assinado = assinador.sign(
        raiz,
        key=material.chave_privada_pem,
        cert=material.certificado_pem.decode("ascii"),
        reference_uri=f"#{referencia}",
        id_attribute=config.atributo_id,
    )
    return _serializar(assinado)


def verificar(xml: str, config: ConfigXmlDsig, aceita_dps_sem_assinatura: bool) -> None:
    """Verifica a assinatura e o assinante; levanta ``E0714``/``E0717``/``E0718``."""
    arvore = _arvore(xml)
    assinatura = arvore.find(f".//{{{_NAMESPACE_XMLDSIG}}}Signature")
    if assinatura is None:
        if aceita_dps_sem_assinatura:
            return
        raise AssinaturaAusente("documento sem ds:Signature")
    certificado = _certificado_embutido(assinatura)
    _validar_assinatura(xml, certificado, config)
    _validar_transforms(arvore, config)
    _validar_emitente(arvore, certificado, config)


def _validar_uri(valor: str, tipo: type[Enum], rotulo: str) -> None:
    try:
        tipo(valor)
    except ValueError as erro:
        raise ValueError(f"URI de {rotulo} desconhecida: {valor!r}") from erro


def _referencia(raiz: Any, atributo: str) -> str:
    for elemento in raiz.iter():
        valor = elemento.get(atributo)
        if valor:
            return valor
    raise ValueError(f"elemento com atributo {atributo!r} não encontrado")


def _serializar(elemento: Any) -> str:
    buffer = BytesIO()
    elemento.getroottree().write(buffer, encoding="utf-8")
    return buffer.getvalue().decode("utf-8")


def _arvore(xml: str) -> std.Element:
    try:
        return std.fromstring(xml)
    except std.ParseError as erro:
        raise AssinaturaInvalida(f"XML malformado: {erro}") from erro


def _certificado_embutido(assinatura: std.Element) -> bytes:
    elemento = next(
        (e for e in assinatura.iter() if _localname(e.tag) == "X509Certificate"),
        None,
    )
    if elemento is None or not elemento.text:
        raise AssinaturaInvalida("ds:Signature sem ds:X509Certificate")
    try:
        der = base64.b64decode("".join(elemento.text.split()), validate=True)
    except ValueError as erro:
        raise AssinaturaInvalida(
            "certificado do assinante em base64 inválido"
        ) from erro
    return (
        b"-----BEGIN CERTIFICATE-----\n"
        + base64.b64encode(der)
        + b"\n-----END CERTIFICATE-----\n"
    )


def _validar_assinatura(xml: str, certificado: bytes, config: ConfigXmlDsig) -> None:
    configuracao = SignatureConfiguration(
        signature_methods=frozenset({SignatureMethod(config.assinatura_uri)}),
        digest_algorithms=frozenset({DigestAlgorithm(config.digest_uri)}),
        default_reference_c14n_method=CanonicalizationMethod(
            config.canonicalizacao_uri
        ),
    )
    try:
        XMLVerifier().verify(
            xml,
            x509_cert=certificado.decode("ascii"),
            id_attribute=config.atributo_id,
            validate_schema=False,
            expect_config=configuracao,
        )
    except exceptions.SignXMLException as erro:
        raise AssinaturaInvalida(str(erro)) from erro


def _validar_transforms(arvore: std.Element, config: ConfigXmlDsig) -> None:
    transforms = tuple(
        e.get("Algorithm") for e in arvore.iter() if _localname(e.tag) == "Transform"
    )
    if transforms != config.transforms:
        raise AssinaturaInvalida(
            f"transforms {transforms} divergem da configuração {config.transforms}"
        )


def _validar_emitente(
    arvore: std.Element, certificado: bytes, config: ConfigXmlDsig
) -> None:
    titular = inspecionar_titular(certificado)
    emitente = _texto_em(arvore, config.caminho_emitente)
    if emitente != titular.documento:
        raise AssinanteDivergente(titular.documento, emitente)


def _texto_em(arvore: std.Element, caminho: tuple[str, ...]) -> str:
    atual = arvore
    for nome in caminho:
        filho = next((e for e in atual if _localname(e.tag) == nome), None)
        if filho is None:
            raise ValueError(f"caminho de emitente não encontrado: {'/'.join(caminho)}")
        atual = filho
    return (atual.text or "").strip()


def _localname(tag: object) -> str:
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1]
