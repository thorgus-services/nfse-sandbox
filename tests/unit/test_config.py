"""Testes unitários da configuração fonte-única (config.py).

Cobrem as invariantes de `Settings` (porta, caminhos, flags, versão do aplicativo
e o `ConfigXmlDsig` parametrizável), a imutabilidade e a pureza da construção
(nem ambiente, nem disco). A disponibilidade dos recursos é verificada à parte,
por `exigir_recursos`, que o composition root chama antes de subir.
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest
from signxml import CanonicalizationMethod, DigestAlgorithm, SignatureMethod

from nfse_sandbox.config import (
    PORTA_MAXIMA,
    PORTA_MINIMA,
    VERSAO_APLICATIVO_PADRAO,
    ConfiguracaoInvalida,
    Settings,
)
from nfse_sandbox.core.signature import ConfigXmlDsig

pytestmark = pytest.mark.unit

_RAIZ = Path("/nfse-sandbox")
_DB = _RAIZ / "var" / "simulador.db"
_CERTS = _RAIZ / "certs"
_XSD_101 = _RAIZ / "docs/official/xsd/1.01"
_XSD_102 = _RAIZ / "docs/official/xsd/1.02"
_URI_ENVELOPED = "http://www.w3.org/2000/09/xmldsig#enveloped-signature"
_URI_C14N11 = CanonicalizationMethod.CANONICAL_XML_1_1.value
_URI_RSA_SHA256 = SignatureMethod.RSA_SHA256.value
_URI_SHA256 = DigestAlgorithm.SHA256.value
# Nomes plausíveis de variável de ambiente: se a construção os lesse, os valores
# abaixo sobrescreveriam o que foi passado explicitamente.
_VAR_AMBIENTE = ("PORTA", "NFSE_PORTA", "NFSE_DB", "DB_PATH", "NFSE_CERTS_DIR")


def _settings(
    porta=8000,
    db_path=_DB,
    certs_dir=_CERTS,
    xsd_dir_101=_XSD_101,
    xsd_dir_102=_XSD_102,
    modo_mtls=True,
    aceita_dps_sem_assinatura=False,
    versao_aplicativo="simulador-1.0",
    dsig: ConfigXmlDsig | None = None,
):
    """`Settings` válido; `dsig=None` exercita o padrão do módulo."""
    if dsig is None:
        return Settings(
            porta,
            db_path,
            certs_dir,
            xsd_dir_101,
            xsd_dir_102,
            modo_mtls,
            aceita_dps_sem_assinatura,
            versao_aplicativo,
        )
    return Settings(
        porta,
        db_path,
        certs_dir,
        xsd_dir_101,
        xsd_dir_102,
        modo_mtls,
        aceita_dps_sem_assinatura,
        versao_aplicativo,
        dsig,
    )


def _criar_settings(dsig):
    """Chamada direta ao construtor, para exercitar um `dsig` fora do tipo."""
    return Settings(
        8000, _DB, _CERTS, _XSD_101, _XSD_102, True, False, "simulador-1.0", dsig
    )


def _tmp_config(tmp_path, **alterado):
    """`Settings` apontando para uma árvore temporária completa."""
    (tmp_path / "certs").mkdir(exist_ok=True)
    (tmp_path / "xsd/1.01").mkdir(parents=True, exist_ok=True)
    (tmp_path / "xsd/1.02").mkdir(parents=True, exist_ok=True)
    return _settings(
        db_path=alterado.get("db_path", tmp_path / "var" / "simulador.db"),
        certs_dir=alterado.get("certs_dir", tmp_path / "certs"),
        xsd_dir_101=alterado.get("xsd_dir_101", tmp_path / "xsd/1.01"),
        xsd_dir_102=alterado.get("xsd_dir_102", tmp_path / "xsd/1.02"),
    )


# ---------------------------------------------------------------- cenário válido


def test_settings_valido_preserva_todos_os_campos():
    config = _settings(porta=8443, modo_mtls=False, aceita_dps_sem_assinatura=True)
    assert config.porta == 8443
    assert config.db_path == _DB
    assert config.certs_dir == _CERTS
    assert config.xsd_dir_101 == _XSD_101
    assert config.xsd_dir_102 == _XSD_102
    assert config.modo_mtls is False
    assert config.aceita_dps_sem_assinatura is True
    assert config.versao_aplicativo == "simulador-1.0"


def test_settings_tem_dsig_e_versao_padrao_parametrizaveis():
    config = _settings()
    assert isinstance(config.dsig, ConfigXmlDsig)
    assert config.versao_aplicativo == VERSAO_APLICATIVO_PADRAO
    assert config.dsig.assinatura_uri == _URI_RSA_SHA256
    assert config.dsig.digest_uri == _URI_SHA256
    assert config.dsig.canonicalizacao_uri == _URI_C14N11
    assert config.dsig.transforms == (_URI_ENVELOPED, _URI_C14N11)
    assert config.dsig.atributo_id == "Id"
    assert config.dsig.caminho_emitente == ("infDPS", "prest", "CNPJ")


def test_dsig_pode_ser_trocado_por_outro_algoritmo_aceito():
    outro = ConfigXmlDsig(
        SignatureMethod.RSA_SHA512.value,
        DigestAlgorithm.SHA512.value,
        CanonicalizationMethod.EXCLUSIVE_XML_CANONICALIZATION_1_0.value,
        (
            _URI_ENVELOPED,
            CanonicalizationMethod.EXCLUSIVE_XML_CANONICALIZATION_1_0.value,
        ),
        "Id",
        ("infEvento", "autor", "CNPJ"),
    )
    config = _settings(dsig=outro)
    assert config.dsig == outro
    assert config.dsig.assinatura_uri != _URI_RSA_SHA256


def test_settings_e_imutavel():
    config = _settings()
    with pytest.raises(FrozenInstanceError):
        config.porta = 9000


def test_dsig_aninhado_e_imutavel_sem_colecao_mutable():
    dsig = _settings().dsig
    with pytest.raises(FrozenInstanceError):
        dsig.assinatura_uri = "http://exemplo.invalid#outro"
    assert isinstance(dsig.transforms, tuple)
    assert isinstance(dsig.caminho_emitente, tuple)


# ------------------------------------------------------------- invariantes


@pytest.mark.parametrize("porta", [0, -1, PORTA_MINIMA - 1, PORTA_MAXIMA + 1, 70000])
def test_porta_fora_da_faixa_levanta_erro(porta):
    with pytest.raises(ConfiguracaoInvalida) as erro:
        _settings(porta=porta)
    assert erro.value.campo == "porta"


@pytest.mark.parametrize("porta", [True, "8000", 8000.0, None])
def test_porta_que_nao_e_inteiro_levanta_erro(porta):
    with pytest.raises(ConfiguracaoInvalida) as erro:
        _settings(porta=porta)
    assert erro.value.campo == "porta"


@pytest.mark.parametrize(
    "caminho", [Path("var/simulador.db"), Path(""), Path("."), None]
)
def test_db_path_invalido_levanta_erro(caminho):
    with pytest.raises(ConfiguracaoInvalida) as erro:
        _settings(db_path=caminho)
    assert erro.value.campo == "db_path"


def test_db_path_sem_nome_de_arquivo_levanta_erro():
    with pytest.raises(ConfiguracaoInvalida) as erro:
        _settings(db_path=Path("/"))
    assert erro.value.campo == "db_path"


@pytest.mark.parametrize(
    ("campo", "caminho"),
    [
        ("certs_dir", Path("certs")),
        ("certs_dir", None),
        ("xsd_dir_101", Path("docs/official/xsd/1.01")),
        ("xsd_dir_102", ""),
    ],
)
def test_diretorio_exigido_invalido_levanta_erro(campo, caminho):
    with pytest.raises(ConfiguracaoInvalida) as erro:
        _settings(**{campo: caminho})
    assert erro.value.campo == campo


def test_pacotes_xsd_identicos_levantam_erro():
    with pytest.raises(ConfiguracaoInvalida) as erro:
        _settings(xsd_dir_102=_XSD_101)
    assert erro.value.campo == "xsd_dir_102"


@pytest.mark.parametrize("valor", [1, 0, "sim", None])
def test_flags_fora_de_bool_levantam_erro(valor):
    with pytest.raises(ConfiguracaoInvalida) as erro:
        _settings(modo_mtls=valor)
    assert erro.value.campo == "modo_mtls"
    with pytest.raises(ConfiguracaoInvalida) as erro:
        _settings(aceita_dps_sem_assinatura=valor)
    assert erro.value.campo == "aceita_dps_sem_assinatura"


@pytest.mark.parametrize("versao", ["", "   ", "\t"])
def test_versao_aplicativo_vazia_levanta_erro(versao):
    with pytest.raises(ConfiguracaoInvalida) as erro:
        _settings(versao_aplicativo=versao)
    assert erro.value.campo == "versao_aplicativo"


@pytest.mark.parametrize("dsig", [object(), "rsa-sha256", 42, None])
def test_dsig_fora_do_tipo_levanta_erro(dsig):
    with pytest.raises(ConfiguracaoInvalida) as erro:
        _criar_settings(dsig)
    assert erro.value.campo == "dsig"


@pytest.mark.parametrize(
    ("assinatura", "digest", "canonicalizacao"),
    [
        ("http://exemplo.invalid#rsa-nada", _URI_SHA256, _URI_C14N11),
        (_URI_RSA_SHA256, "http://exemplo.invalid#sha-nada", _URI_C14N11),
        (_URI_RSA_SHA256, _URI_SHA256, "http://exemplo.invalid#c14n-nada"),
    ],
)
def test_uri_de_dsig_nao_aceita_e_recusada_antes_de_chegar_ao_settings(
    assinatura, digest, canonicalizacao
):
    """`ConfigXmlDsig` é o dono da validação: nenhum `Settings` carrega URI inválida."""
    with pytest.raises(ValueError, match="URI de"):
        ConfigXmlDsig(
            assinatura, digest, canonicalizacao, (_URI_ENVELOPED,), "Id", ("infDPS",)
        )


def test_dsig_com_transforms_vazia_e_recusado():
    with pytest.raises(ValueError, match="transforms"):
        ConfigXmlDsig(_URI_RSA_SHA256, _URI_SHA256, _URI_C14N11, (), "Id", ("infDPS",))


# ------------------------------------------------- pureza da construção


def test_settings_nao_le_variaveis_de_ambiente(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for nome, valor in zip(_VAR_AMBIENTE, ("1", "2", "3", "4", "5"), strict=True):
        monkeypatch.setenv(nome, valor)
    config = _settings()
    assert config.porta == 8000
    assert config.db_path == _DB
    assert config.certs_dir == _CERTS
    assert Path.cwd() == tmp_path


def test_settings_nao_toca_disco_na_construcao(monkeypatch):
    def proibido(*_args, **_kwargs):
        raise AssertionError("config.py não pode ler disco na construção")

    for nome in (
        "is_dir",
        "is_file",
        "exists",
        "stat",
        "open",
        "read_text",
        "read_bytes",
    ):
        monkeypatch.setattr(Path, nome, proibido)
    assert _settings().porta == 8000


# ---------------------------------------------------- recursos exigidos


def test_exigir_recursos_passa_com_os_recursos_presentes(tmp_path):
    config = _tmp_config(tmp_path)
    (tmp_path / "var").mkdir()
    config.exigir_recursos()


@pytest.mark.parametrize(
    ("campo", "ausente"),
    [
        ("certs_dir", "certs"),
        ("xsd_dir_101", "xsd/1.01"),
        ("xsd_dir_102", "xsd/1.02"),
    ],
)
def test_exigir_recursos_aponta_diretorio_ausente(campo, ausente, tmp_path):
    config = _tmp_config(tmp_path)
    (tmp_path / "var").mkdir()
    (tmp_path / ausente).rmdir()
    with pytest.raises(ConfiguracaoInvalida) as erro:
        config.exigir_recursos()
    assert erro.value.campo == campo


def test_exigir_recursos_aponta_diretorio_do_banco_ausente(tmp_path):
    config = _tmp_config(tmp_path)
    with pytest.raises(ConfiguracaoInvalida) as erro:
        config.exigir_recursos()
    assert erro.value.campo == "db_path"


def test_exigir_recursos_recusa_db_path_que_e_diretorio(tmp_path):
    config = _tmp_config(tmp_path, db_path=tmp_path)
    with pytest.raises(ConfiguracaoInvalida) as erro:
        config.exigir_recursos()
    assert erro.value.campo == "db_path"


def test_exigir_recursos_aceita_banco_ja_criado(tmp_path):
    config = _tmp_config(tmp_path)
    (tmp_path / "var").mkdir()
    config.db_path.write_bytes(b"")
    config.exigir_recursos()
    assert config.db_path.is_file()
