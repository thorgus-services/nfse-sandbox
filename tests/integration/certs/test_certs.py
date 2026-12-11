"""Testes de integração da geração e inspeção de certificados (certs/)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from nfse_sandbox.certs.generate import (
    ConfiguracaoCertificado,
    DocumentoCertificado,
    MaterialCertificado,
    gerar_autoridade_certificadora,
    gerar_certificado_cliente,
    gerar_certificado_servidor,
)
from nfse_sandbox.certs.inspect import (
    CertificadoSemCnpjCpf,
    CodificacaoDocumento,
    TitularCertificado,
    inspecionar_titular,
)

pytestmark = pytest.mark.integration

_VALIDO_DE = datetime(2026, 1, 1, tzinfo=timezone.utc)
_VALIDO_ATE = _VALIDO_DE + timedelta(days=365)
_CNPJ = "00000000000000"
_CPF = "00000000000"
_CN_CLIENTE = "Cliente de teste"


def _config(nome_comum: str, serial: int) -> ConfiguracaoCertificado:
    return ConfiguracaoCertificado(nome_comum, _VALIDO_DE, _VALIDO_ATE, serial)


@pytest.fixture(scope="module")
def ca() -> MaterialCertificado:
    return gerar_autoridade_certificadora(_config("CA de teste", serial=1))


@pytest.fixture(scope="module")
def cliente_cnpj(ca: MaterialCertificado) -> MaterialCertificado:
    documento = DocumentoCertificado("CNPJ", _CNPJ, CodificacaoDocumento.IA5)
    return gerar_certificado_cliente(_config(_CN_CLIENTE, 2), ca, documento)


@pytest.fixture(scope="module")
def cliente_cpf(ca: MaterialCertificado) -> MaterialCertificado:
    documento = DocumentoCertificado("CPF", _CPF, CodificacaoDocumento.UTF8)
    return gerar_certificado_cliente(_config("Cliente CPF", 3), ca, documento)


@pytest.fixture(scope="module")
def servidor(ca: MaterialCertificado) -> MaterialCertificado:
    return gerar_certificado_servidor(_config("Servidor de teste", 4), ca)


def _certificado(material: MaterialCertificado) -> x509.Certificate:
    return x509.load_pem_x509_certificate(material.certificado_pem)


def test_inspecionar_cnpj_ia5_extrai_titular(cliente_cnpj):
    titular = inspecionar_titular(cliente_cnpj.certificado_pem)
    assert titular == TitularCertificado(tipo="CNPJ", documento=_CNPJ)


def test_inspecionar_cpf_utf8_extrai_titular(cliente_cpf):
    titular = inspecionar_titular(cliente_cpf.certificado_pem)
    assert titular == TitularCertificado(tipo="CPF", documento=_CPF)


def test_inspecionar_certificado_sem_oid_carrega_e1209(servidor):
    with pytest.raises(CertificadoSemCnpjCpf) as erro:
        inspecionar_titular(servidor.certificado_pem)
    assert erro.value.codigo == "E1209"


def test_gerar_autoridade_certificadora_emite_pem_autoassinado_com_metadados(ca):
    assert isinstance(ca.certificado_pem, bytes)
    assert ca.certificado_pem.startswith(b"-----BEGIN CERTIFICATE-----")
    cert = _certificado(ca)
    assert cert.subject == cert.issuer
    assert cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value == (
        "CA de teste"
    )
    assert cert.not_valid_before_utc == _VALIDO_DE
    assert cert.not_valid_after_utc == _VALIDO_ATE
    assert cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca


def test_gerar_certificado_cliente_assina_com_a_ca(ca, cliente_cnpj):
    cert_ca = _certificado(ca)
    cert_cliente = _certificado(cliente_cnpj)
    assert cert_cliente.issuer == cert_ca.subject
    assert (
        cert_cliente.subject.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value
        == _CN_CLIENTE
    )
    chave_ca = cert_ca.public_key()
    assert isinstance(chave_ca, rsa.RSAPublicKey)
    chave_ca.verify(
        cert_cliente.signature,
        cert_cliente.tbs_certificate_bytes,
        padding.PKCS1v15(),
        hashes.SHA256(),
    )


def test_gerar_certificado_servidor_tem_eku_de_servidor(servidor):
    cert = _certificado(servidor)
    eku = cert.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
    assert ExtendedKeyUsageOID.SERVER_AUTH in eku


def test_configuracao_com_validade_invertida_e_rejeitada():
    with pytest.raises(ValueError):
        ConfiguracaoCertificado("invalida", _VALIDO_ATE, _VALIDO_DE)
