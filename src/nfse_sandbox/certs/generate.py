"""Geração de certificados de teste (CA, e-CNPJ/e-CPF e servidor) com cryptography.

A saída é sempre PEM em memória (``MaterialCertificado``), com CN e validade
injetados — nenhuma escrita implícita em disco. O certificado de cliente carrega
o documento do titular no ``subjectAltName``/``otherName`` OID 2.16.76.1.3.3,
o único dado de certificado que o simulador verifica (``certs/inspect.py``).

Design: ``specs/004-core/design.md`` §3.6.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Final, Literal

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from nfse_sandbox.certs.inspect import OID_DOCUMENTO, CodificacaoDocumento

_TAMANHO_CHAVE: Final = 2048
_TAG_IA5: Final = 0x16
_TAG_UTF8: Final = 0x0C
_TAMANHOS: Final[dict[str, int]] = {"CNPJ": 14, "CPF": 11}


@dataclass(frozen=True)
class ConfiguracaoCertificado:
    """Metadados injetados: nome comum, janela de validade e serial opcional."""

    nome_comum: str
    valido_de: datetime
    valido_ate: datetime
    serial: int | None = None

    def __post_init__(self) -> None:
        if not self.nome_comum.strip():
            raise ValueError("nome_comum não pode ser vazio")
        if self.valido_de.tzinfo is None or self.valido_ate.tzinfo is None:
            raise ValueError("validade deve ter fuso horário explícito")
        if self.valido_de >= self.valido_ate:
            raise ValueError("valido_de deve ser anterior a valido_ate")
        if self.serial is not None and self.serial <= 0:
            raise ValueError("serial deve ser positivo")


@dataclass(frozen=True)
class DocumentoCertificado:
    """CNPJ/CPF do titular e a codificação ASN.1 usada no ``otherName``."""

    tipo: Literal["CNPJ", "CPF"]
    valor: str
    codificacao: CodificacaoDocumento = CodificacaoDocumento.IA5

    def __post_init__(self) -> None:
        tamanho = _TAMANHOS.get(self.tipo)
        if tamanho is None:
            raise ValueError(f"tipo de documento desconhecido: {self.tipo!r}")
        if len(self.valor) != tamanho or not self.valor.isdigit():
            raise ValueError(f"{self.tipo} deve ter {tamanho} dígitos")
        if not isinstance(self.codificacao, CodificacaoDocumento):
            raise TypeError("codificacao deve ser CodificacaoDocumento")


@dataclass(frozen=True)
class MaterialCertificado:
    """Certificado e chave privada em PEM, prontos para uso em memória."""

    certificado_pem: bytes
    chave_privada_pem: bytes


@dataclass(frozen=True)
class _Solicitacao:
    subject: x509.Name
    public_key: rsa.RSAPublicKey
    issuer: x509.Name


def gerar_autoridade_certificadora(
    dados: ConfiguracaoCertificado,
) -> MaterialCertificado:
    """Gera uma CA de teste autoassinada."""
    chave = _chave_rsa()
    nome = _nome(dados.nome_comum)
    builder = _base(dados, _Solicitacao(nome, chave.public_key(), nome))
    builder = builder.add_extension(
        x509.BasicConstraints(ca=True, path_length=0), critical=True
    )
    builder = builder.add_extension(_key_usage(ca=True), critical=True)
    return _material(builder.sign(chave, hashes.SHA256()), chave)


def gerar_certificado_cliente(
    dados: ConfiguracaoCertificado,
    ca: MaterialCertificado,
    documento: DocumentoCertificado,
) -> MaterialCertificado:
    """Gera um e-CNPJ/e-CPF de cliente assinado pela CA, com o OID do documento."""
    chave_ca, cert_ca = _carregar(ca)
    chave = _chave_rsa()
    solicitacao = _Solicitacao(
        _nome(dados.nome_comum), chave.public_key(), cert_ca.subject
    )
    builder = _base(dados, solicitacao)
    builder = builder.add_extension(
        x509.BasicConstraints(ca=False, path_length=None), critical=True
    )
    builder = builder.add_extension(_key_usage(ca=False), critical=True)
    builder = builder.add_extension(
        x509.ExtendedKeyUsage([ExtendedKeyUsageOID.CLIENT_AUTH]), critical=False
    )
    builder = builder.add_extension(_san(documento), critical=False)
    builder = builder.add_extension(
        x509.AuthorityKeyIdentifier.from_issuer_public_key(chave_ca.public_key()),
        critical=False,
    )
    return _material(builder.sign(chave_ca, hashes.SHA256()), chave)


def gerar_certificado_servidor(
    dados: ConfiguracaoCertificado,
    ca: MaterialCertificado,
) -> MaterialCertificado:
    """Gera o certificado de servidor (mTLS) assinado pela CA, sem OID de titular."""
    chave_ca, cert_ca = _carregar(ca)
    chave = _chave_rsa()
    solicitacao = _Solicitacao(
        _nome(dados.nome_comum), chave.public_key(), cert_ca.subject
    )
    builder = _base(dados, solicitacao)
    builder = builder.add_extension(
        x509.BasicConstraints(ca=False, path_length=None), critical=True
    )
    builder = builder.add_extension(_key_usage(ca=False), critical=True)
    builder = builder.add_extension(
        x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False
    )
    return _material(builder.sign(chave_ca, hashes.SHA256()), chave)


def _chave_rsa() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=_TAMANHO_CHAVE)


def _nome(nome_comum: str) -> x509.Name:
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, nome_comum)])


def _base(
    dados: ConfiguracaoCertificado, solicitacao: _Solicitacao
) -> x509.CertificateBuilder:
    serial = dados.serial if dados.serial is not None else x509.random_serial_number()
    return (
        x509.CertificateBuilder()
        .subject_name(solicitacao.subject)
        .issuer_name(solicitacao.issuer)
        .public_key(solicitacao.public_key)
        .serial_number(serial)
        .not_valid_before(dados.valido_de)
        .not_valid_after(dados.valido_ate)
    )


def _key_usage(ca: bool) -> x509.KeyUsage:
    return x509.KeyUsage(
        digital_signature=True,
        content_commitment=False,
        key_encipherment=not ca,
        data_encipherment=False,
        key_agreement=False,
        key_cert_sign=ca,
        crl_sign=ca,
        encipher_only=False,
        decipher_only=False,
    )


def _san(documento: DocumentoCertificado) -> x509.SubjectAlternativeName:
    return x509.SubjectAlternativeName(
        [x509.OtherName(OID_DOCUMENTO, _der_string(documento))]
    )


def _der_string(documento: DocumentoCertificado) -> bytes:
    """Codifica o documento como ``IA5String``/``UTF8String`` DER para o otherName."""
    if documento.codificacao is CodificacaoDocumento.IA5:
        tag, conteudo = _TAG_IA5, documento.valor.encode("ascii")
    else:
        tag, conteudo = _TAG_UTF8, documento.valor.encode("utf-8")
    return bytes([tag, len(conteudo)]) + conteudo


def _carregar(
    material: MaterialCertificado,
) -> tuple[rsa.RSAPrivateKey, x509.Certificate]:
    chave = serialization.load_pem_private_key(
        material.chave_privada_pem, password=None
    )
    if not isinstance(chave, rsa.RSAPrivateKey):
        raise TypeError("a chave da CA deve ser RSA")
    return chave, x509.load_pem_x509_certificate(material.certificado_pem)


def _material(
    certificado: x509.Certificate, chave: rsa.RSAPrivateKey
) -> MaterialCertificado:
    return MaterialCertificado(
        certificado_pem=certificado.public_bytes(serialization.Encoding.PEM),
        chave_privada_pem=chave.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ),
    )
