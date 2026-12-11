"""Testes de integração da assinatura XMLDSig (core/signature.py)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from signxml import CanonicalizationMethod, DigestAlgorithm, SignatureMethod

from nfse_sandbox.certs.generate import (
    ConfiguracaoCertificado,
    DocumentoCertificado,
    MaterialCertificado,
    gerar_autoridade_certificadora,
    gerar_certificado_cliente,
)
from nfse_sandbox.core.signature import (
    AssinanteDivergente,
    AssinaturaAusente,
    AssinaturaInvalida,
    ConfigXmlDsig,
    assinar,
    verificar,
)

pytestmark = pytest.mark.integration

_NAMESPACE = "http://www.sped.fazenda.gov.br/nfse"
_URI_ENVELOPED = "http://www.w3.org/2000/09/xmldsig#enveloped-signature"
_URI_C14N11 = CanonicalizationMethod.CANONICAL_XML_1_1.value
_URI_C14N_EXCLUSIVE = (
    CanonicalizationMethod.EXCLUSIVE_XML_CANONICALIZATION_1_0.value
)
_URI_RSA_SHA256 = SignatureMethod.RSA_SHA256.value
_URI_RSA_SHA512 = SignatureMethod.RSA_SHA512.value
_URI_SHA256 = DigestAlgorithm.SHA256.value
_URI_SHA512 = DigestAlgorithm.SHA512.value
_VALIDO_DE = datetime(2020, 1, 1, tzinfo=timezone.utc)
_VALIDO_ATE = datetime(2100, 1, 1, tzinfo=timezone.utc)
_CNPJ = "00000000000000"
_CNPJ_DIVERGENTE = "11111111111111"
_ID = "DPS" + "0" * 42


@pytest.fixture(scope="module")
def cliente() -> MaterialCertificado:
    ca = gerar_autoridade_certificadora(
        ConfiguracaoCertificado("CA de teste", _VALIDO_DE, _VALIDO_ATE, 1)
    )
    return gerar_certificado_cliente(
        ConfiguracaoCertificado("Cliente de teste", _VALIDO_DE, _VALIDO_ATE, 2),
        ca,
        DocumentoCertificado("CNPJ", _CNPJ),
    )


def _config(
    assinatura_uri: str = _URI_RSA_SHA256,
    digest_uri: str = _URI_SHA256,
    canonicalizacao_uri: str = _URI_C14N11,
    transforms: tuple[str, ...] = (_URI_ENVELOPED, _URI_C14N11),
) -> ConfigXmlDsig:
    return ConfigXmlDsig(
        assinatura_uri,
        digest_uri,
        canonicalizacao_uri,
        transforms,
        "Id",
        ("infDPS", "prest", "CNPJ"),
    )


def _dps(cnpj: str = _CNPJ, serie: str = "1") -> str:
    return (
        f'<DPS xmlns="{_NAMESPACE}" versao="1.01">'
        f'<infDPS Id="{_ID}"><serie>{serie}</serie>'
        f"<prest><CNPJ>{cnpj}</CNPJ></prest></infDPS></DPS>"
    )


def test_assinar_verificar_roundtrip(cliente):
    assinado = assinar(_dps(), cliente, _config())

    assert assinado.startswith("<DPS ")
    assert 'Reference URI="#' + _ID + '"' in assinado
    assert verificar(assinado, _config(), aceita_dps_sem_assinatura=False) is None


def test_verificar_documento_adulterado_carrega_e0714(cliente):
    assinado = assinar(_dps(), cliente, _config())
    adulterado = assinado.replace("<serie>1</serie>", "<serie>2</serie>")

    with pytest.raises(AssinaturaInvalida) as erro:
        verificar(adulterado, _config(), aceita_dps_sem_assinatura=False)
    assert erro.value.codigo == "E0714"


def test_verificar_sem_assinatura_carrega_e0717():
    with pytest.raises(AssinaturaAusente) as erro:
        verificar(_dps(), _config(), aceita_dps_sem_assinatura=False)
    assert erro.value.codigo == "E0717"


def test_verificar_sem_assinatura_aceita_retorna_sem_erro():
    assert verificar(_dps(), _config(), aceita_dps_sem_assinatura=True) is None


def test_verificar_assinante_divergente_carrega_e0718(cliente):
    assinado = assinar(_dps(cnpj=_CNPJ_DIVERGENTE), cliente, _config())

    with pytest.raises(AssinanteDivergente) as erro:
        verificar(assinado, _config(), aceita_dps_sem_assinatura=False)
    assert erro.value.codigo == "E0718"
    assert erro.value.assinante == _CNPJ
    assert erro.value.emitente == _CNPJ_DIVERGENTE


def test_algoritmos_injetados_sha512_e_c14n_exclusivo(cliente):
    config = _config(
        assinatura_uri=_URI_RSA_SHA512,
        digest_uri=_URI_SHA512,
        canonicalizacao_uri=_URI_C14N_EXCLUSIVE,
        transforms=(_URI_ENVELOPED, _URI_C14N_EXCLUSIVE),
    )
    assinado = assinar(_dps(), cliente, config)

    assert _URI_RSA_SHA512 in assinado
    assert _URI_SHA512 in assinado
    assert verificar(assinado, config, aceita_dps_sem_assinatura=False) is None


def test_configuracao_de_digest_divergente_carrega_e0714(cliente):
    assinado = assinar(_dps(), cliente, _config())
    config_sha512 = _config(digest_uri=_URI_SHA512, assinatura_uri=_URI_RSA_SHA512)

    with pytest.raises(AssinaturaInvalida) as erro:
        verificar(assinado, config_sha512, aceita_dps_sem_assinatura=False)
    assert erro.value.codigo == "E0714"


def test_transforms_divergentes_carregam_e0714(cliente):
    assinado = assinar(_dps(), cliente, _config())
    config_parcial = _config(transforms=(_URI_ENVELOPED,))

    with pytest.raises(AssinaturaInvalida) as erro:
        verificar(assinado, config_parcial, aceita_dps_sem_assinatura=False)
    assert erro.value.codigo == "E0714"


def test_uri_de_algoritmo_desconhecida_e_rejeitada_na_configuracao():
    with pytest.raises(ValueError):
        _config(assinatura_uri="http://exemplo.invalido/algoritmo")