"""Inspeção do titular (CNPJ/CPF) do certificado — único pacote com cryptography.

O simulador mantém uma única verificação de certificado: a presença de CNPJ/CPF
na extensão ``otherName`` OID ``2.16.76.1.3.3`` do ``subjectAltName``. Validade e
cadeia são ignoradas (OpenAPI, descrição geral; ``E1209``). O valor aceita
``IA5String`` e ``UTF8String``; o tipo é derivado do tamanho do documento
(14 dígitos = CNPJ, 11 = CPF).

Design: ``specs/004-core/design.md`` §3.6.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Final, Literal

from cryptography import x509
from cryptography.x509.oid import ObjectIdentifier

OID_DOCUMENTO: Final = ObjectIdentifier("2.16.76.1.3.3")

_TAG_IA5: Final = 0x16
_TAG_UTF8: Final = 0x0C
_TAMANHOS: Final[dict[str, int]] = {"CNPJ": 14, "CPF": 11}
_TIPO_POR_TAMANHO: Final[dict[int, Literal["CNPJ", "CPF"]]] = {
    14: "CNPJ",
    11: "CPF",
}


class CodificacaoDocumento(Enum):
    """Codificação ASN.1 do valor do documento no ``otherName``."""

    IA5 = "IA5String"
    UTF8 = "UTF8String"


@dataclass(frozen=True)
class TitularCertificado:
    """Documento do titular extraído do certificado; ``tipo`` derivado do tamanho."""

    tipo: Literal["CNPJ", "CPF"]
    documento: str

    def __post_init__(self) -> None:
        tamanho = _TAMANHOS.get(self.tipo)
        if tamanho is None:
            raise ValueError(f"tipo de documento desconhecido: {self.tipo!r}")
        if len(self.documento) != tamanho or not self.documento.isdigit():
            raise ValueError(
                f"documento {self.documento!r} não é {self.tipo} de {tamanho} dígitos"
            )


class CertificadoSemCnpjCpf(ValueError):
    """E1209 — certificado sem CNPJ/CPF na extensão OID 2.16.76.1.3.3."""

    codigo: str = "E1209"

    def __init__(self, motivo: str) -> None:
        self.motivo = motivo
        super().__init__(
            f"Certificado sem CNPJ/CPF no OID {OID_DOCUMENTO.dotted_string}: {motivo}"
        )


def inspecionar_titular(certificado: bytes) -> TitularCertificado:
    """Extrai o CNPJ/CPF do ``otherName``; ausência do OID levanta ``E1209``."""
    cert = x509.load_pem_x509_certificate(certificado)
    try:
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except x509.ExtensionNotFound as erro:
        raise CertificadoSemCnpjCpf("extensão subjectAltName ausente") from erro
    for outro_nome in san.get_values_for_type(x509.OtherName):
        if outro_nome.type_id != OID_DOCUMENTO:
            continue
        documento = _decodificar_string_der(outro_nome.value)
        if documento is None:
            continue
        tipo = _TIPO_POR_TAMANHO.get(len(documento))
        if tipo is not None and documento.isdigit():
            return TitularCertificado(tipo=tipo, documento=documento)
    raise CertificadoSemCnpjCpf("OID ausente ou sem documento CNPJ/CPF válido")


def _decodificar_string_der(der: bytes) -> str | None:
    """Decodifica um ``IA5String``/``UTF8String`` DER; ``None`` se não for um deles."""
    conteudo = _conteudo_der(der)
    if conteudo is None:
        return None
    try:
        if der[0] == _TAG_IA5:
            return conteudo.decode("ascii")
        if der[0] == _TAG_UTF8:
            return conteudo.decode("utf-8")
    except UnicodeDecodeError:
        return None
    return None


def _conteudo_der(der: bytes) -> bytes | None:
    """Extrai o conteúdo do TLV DER; ``None`` se o cabeçalho for inválido."""
    if len(der) < 2:
        return None
    tamanho = der[1]
    inicio = 2
    if tamanho & 0x80:
        bytes_tamanho = tamanho & 0x7F
        if bytes_tamanho == 0 or len(der) < 2 + bytes_tamanho:
            return None
        tamanho = int.from_bytes(der[2 : 2 + bytes_tamanho], "big")
        inicio += bytes_tamanho
    conteudo = der[inicio : inicio + tamanho]
    if len(conteudo) != tamanho:
        return None
    return conteudo
