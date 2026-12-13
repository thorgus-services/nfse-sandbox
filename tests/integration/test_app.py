"""Testes de integração do composition root (`app.py`) e da CLI (`__main__.py`).

A bancada exercita o que só o root pode provar: a montagem das três bases de rota
(`/SefinNacional` **e** `/API/SefinNacional`, `/contribuintes`, `/parametrizacao`), a injeção
explícita dos adaptadores com SQLite real e certificados de `certs/generate.py`, a sobrevivência
do estado ao reabrir o banco, o ator por certificado (mTLS) × ator da DPS (`--no-mtls`) e as
opções de processo da CLI (`--reset`, `OPTIONAL`).

O `TestClient` não publica `client_cert`; nos cenários mTLS o PEM entra por um wrapper ASGI puro,
exatamente como o `H11ProtocolComCertificado` fará no uvicorn. Nenhum documento fiscal real:
CNPJs e XMLs são sintéticos.
"""

from __future__ import annotations

import ssl
from collections.abc import Callable, Generator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Final

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.types import ASGIApp, Receive, Scope, Send

from nfse_sandbox import __main__ as cli
from nfse_sandbox.api import sefin
from nfse_sandbox.app import create_app
from nfse_sandbox.certs.generate import (
    ConfiguracaoCertificado,
    DocumentoCertificado,
    MaterialCertificado,
    gerar_autoridade_certificadora,
    gerar_certificado_cliente,
    gerar_certificado_servidor,
)
from nfse_sandbox.config import CONFIG_DSIG_DPS, ConfiguracaoInvalida, Settings
from nfse_sandbox.core import codec
from nfse_sandbox.core.nfse import LeiauteEmissaoNaoSuportado
from nfse_sandbox.core.signature import assinar
from nfse_sandbox.errors import BaseResposta, ContextoErro
from nfse_sandbox.tls import _pem_do_transporte

pytestmark = pytest.mark.integration

_RAIZ = Path(__file__).resolve().parents[2]
_DIR_101: Final = _RAIZ / "docs" / "official" / "xsd" / "1.01"
_DIR_102: Final = _RAIZ / "docs" / "official" / "xsd" / "1.02"

_NAMESPACE: Final = "http://www.sped.fazenda.gov.br/nfse"
_CNPJ: Final = "11222333000181"
_MUNICIPIO: Final = "3550308"
_VERSAO_APLICATIVO: Final = "simulador-1.0"
_VALIDO_DE: Final = datetime(2020, 1, 1, tzinfo=timezone.utc)
_VALIDO_ATE: Final = datetime(2100, 1, 1, tzinfo=timezone.utc)
_CONFIG_PEDIDO: Final = replace(
    CONFIG_DSIG_DPS, caminho_emitente=("infPedReg", "CNPJAutor")
)


# ------------------------------------------------------------------------------- certificados
def _autoridade(serial: int) -> MaterialCertificado:
    return gerar_autoridade_certificadora(
        ConfiguracaoCertificado("CA de teste", _VALIDO_DE, _VALIDO_ATE, serial)
    )


@pytest.fixture(scope="module")
def material() -> tuple[bytes, MaterialCertificado]:
    """PEM da CA e material do emitente/simulador (o mesmo par assina e se apresenta)."""
    ca = _autoridade(1)
    emissor = gerar_certificado_cliente(
        ConfiguracaoCertificado("Emitente sintetico", _VALIDO_DE, _VALIDO_ATE, 2),
        ca,
        DocumentoCertificado("CNPJ", _CNPJ),
    )
    return ca.certificado_pem, emissor


@pytest.fixture(scope="module")
def emissor(material: tuple[bytes, MaterialCertificado]) -> MaterialCertificado:
    return material[1]


@pytest.fixture(scope="module")
def servidor() -> MaterialCertificado:
    return gerar_certificado_servidor(
        ConfiguracaoCertificado("Servidor de teste", _VALIDO_DE, _VALIDO_ATE, 3),
        _autoridade(4),
    )


def _escrever_certs(
    certs_dir: Path,
    ca_pem: bytes,
    servidor: MaterialCertificado,
    emissor: MaterialCertificado,
) -> Path:
    certs_dir.mkdir(parents=True, exist_ok=True)
    arquivos = {
        "ca.crt": ca_pem,
        "servidor.crt": servidor.certificado_pem,
        "servidor.key": servidor.chave_privada_pem,
        "emitente.crt": emissor.certificado_pem,
        "emitente.key": emissor.chave_privada_pem,
    }
    for nome, conteudo in arquivos.items():
        (certs_dir / nome).write_bytes(conteudo)
    return certs_dir


def _settings(
    tmp_path: Path,
    ca_pem: bytes,
    servidor: MaterialCertificado,
    emissor: MaterialCertificado,
    *,
    modo_mtls: bool,
) -> Settings:
    return Settings(
        porta=8000,
        db_path=tmp_path / "simulador.db",
        certs_dir=_escrever_certs(tmp_path / "certs", ca_pem, servidor, emissor),
        xsd_dir_101=_DIR_101,
        xsd_dir_102=_DIR_102,
        modo_mtls=modo_mtls,
        aceita_dps_sem_assinatura=False,
        versao_aplicativo=_VERSAO_APLICATIVO,
    )


# --------------------------------------------------------------------------- documentos XML
def _id_dps(numero: str = "100") -> str:
    return f"DPS{_MUNICIPIO}2{_CNPJ}00001{numero.zfill(15)}"


def _dps() -> str:
    return (
        f'<DPS xmlns="{_NAMESPACE}" versao="1.01">'
        f'<infDPS Id="{_id_dps()}">'
        "<tpAmb>2</tpAmb>"
        "<dhEmi>2026-12-01T12:00:00-03:00</dhEmi>"
        "<verAplic>SIMULADOR-0.1.0</verAplic>"
        "<serie>1</serie>"
        "<nDPS>100</nDPS>"
        "<dCompet>2026-12-01</dCompet>"
        "<tpEmit>1</tpEmit>"
        f"<cLocEmi>{_MUNICIPIO}</cLocEmi>"
        f"<prest><CNPJ>{_CNPJ}</CNPJ>"
        "<regTrib><opSimpNac>1</opSimpNac><regEspTrib>0</regEspTrib></regTrib>"
        "</prest>"
        f"<serv><locPrest><cLocPrestacao>{_MUNICIPIO}</cLocPrestacao></locPrest>"
        "<cServ><cTribNac>010101</cTribNac>"
        "<xDescServ>Servico sintetico de exemplo</xDescServ></cServ></serv>"
        "<valores><vServPrest><vServ>100.00</vServ></vServPrest>"
        "<trib><tribMun><tribISSQN>1</tribISSQN><tpRetISSQN>1</tpRetISSQN></tribMun>"
        "<totTrib><indTotTrib>0</indTotTrib></totTrib></trib></valores>"
        "</infDPS></DPS>"
    )


def _pedido(chave: str) -> str:
    return (
        f'<pedRegEvento xmlns="{_NAMESPACE}" versao="1.01">'
        f'<infPedReg Id="PRE{chave}101101">'
        "<tpAmb>2</tpAmb>"
        "<verAplic>CONTRIBUINTE-1.0</verAplic>"
        "<dhEvento>2026-12-02T09:00:00-03:00</dhEvento>"
        f"<CNPJAutor>{_CNPJ}</CNPJAutor>"
        f"<chNFSe>{chave}</chNFSe>"
        "<e101101><xDesc>Cancelamento de NFS-e</xDesc><cMotivo>1</cMotivo>"
        "<xMotivo>Erro na emissao da NFS-e de teste</xMotivo></e101101>"
        "</infPedReg></pedRegEvento>"
    )


def _payload(
    xml: str, emissor: MaterialCertificado, config: Any = CONFIG_DSIG_DPS
) -> str:
    return codec.codificar(assinar(xml, emissor, config))


# ----------------------------------------------------------------------------- wrapper mTLS
class _CertificadoNoEscopo:
    """Escreve ``client_cert`` no escopo HTTP, como o protocolo do T15 fará no uvicorn."""

    def __init__(self, app: ASGIApp, certificado: bytes | None) -> None:
        self.app = app
        self.certificado = certificado

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if self.certificado is not None and scope["type"] == "http":
            scope["client_cert"] = self.certificado
        await self.app(scope, receive, send)


@dataclass
class Bancada:
    cliente: TestClient
    settings: Settings


@contextmanager
def _montar(settings: Settings, certificado: bytes | None = None) -> Generator[Bancada]:
    app: FastAPI = create_app(settings)
    with TestClient(_CertificadoNoEscopo(app, certificado)) as cliente:
        yield Bancada(cliente, settings)


@pytest.fixture
def montar(
    tmp_path: Path,
    material: tuple[bytes, MaterialCertificado],
    servidor: MaterialCertificado,
) -> Callable[..., AbstractContextManager[Bancada]]:
    ca_pem, emissor = material

    def fabricar(
        *, modo_mtls: bool = True, certificado: bytes | None = None
    ) -> AbstractContextManager[Bancada]:
        settings = _settings(tmp_path, ca_pem, servidor, emissor, modo_mtls=modo_mtls)
        return _montar(settings, certificado)

    return fabricar


# ---------------------------------------------------------------------------------- rotas
def test_rotas_dos_tres_contratos_existem(montar, emissor) -> None:
    with montar(certificado=emissor.certificado_pem) as b:
        assert b.cliente.get("/parametrizacao/3550308/convenio").status_code == 200
        adn = b.cliente.get("/contribuintes/DFe/1")
        assert adn.status_code == 404
        assert adn.json()["Erros"][0]["Codigo"] == "E2230"
        for base in ("/SefinNacional", "/API/SefinNacional"):
            resposta = b.cliente.post(f"{base}/nfse", json={"dpsXmlGZipB64": "x"})
            assert resposta.status_code == 400, resposta.text
            assert resposta.json()["erros"][0]["codigo"] == "E1225"


def test_mtls_emite_e_estado_sobrevive_ao_reabrir_o_banco(montar, emissor) -> None:
    with montar(certificado=emissor.certificado_pem) as b:
        resposta = b.cliente.post(
            "/SefinNacional/nfse",
            json={"dpsXmlGZipB64": _payload(_dps(), emissor)},
        )
        assert resposta.status_code == 201, resposta.text
        corpo = resposta.json()
        assert corpo["tipoAmbiente"] == 2
        assert corpo["idDps"] == _id_dps()
        chave = corpo["chaveAcesso"]
        assert chave
    with montar(certificado=emissor.certificado_pem) as b:
        consulta = b.cliente.get(f"/SefinNacional/nfse/{chave}")
        assert consulta.status_code == 200, consulta.text
        assert consulta.json()["chaveAcesso"] == chave
        head = b.cliente.head(f"/SefinNacional/dps/{_id_dps()}")
        assert head.status_code == 200
        assert head.content == b""


def test_e2e_fluxo_feliz_completo(montar, emissor) -> None:
    with montar(certificado=emissor.certificado_pem) as b:
        emissao = b.cliente.post(
            "/SefinNacional/nfse",
            json={"dpsXmlGZipB64": _payload(_dps(), emissor)},
        )
        assert emissao.status_code == 201, emissao.text
        assert emissao.json()["tipoAmbiente"] == 2
        chave = emissao.json()["chaveAcesso"]
        assert chave

        consulta = b.cliente.get(f"/SefinNacional/nfse/{chave}")
        assert consulta.status_code == 200, consulta.text
        assert consulta.json()["chaveAcesso"] == chave

        evento = b.cliente.post(
            f"/SefinNacional/nfse/{chave}/eventos",
            json={
                "pedidoRegistroEventoXmlGZipB64": _payload(
                    _pedido(chave), emissor, _CONFIG_PEDIDO
                )
            },
        )
        assert evento.status_code == 201, evento.text

        distribuicao = b.cliente.get("/contribuintes/DFe/0")
        assert distribuicao.status_code == 200, distribuicao.text
        assert distribuicao.json()["LoteDFe"], distribuicao.text


def test_mtls_sem_certificado_responde_codigo_da_familia(montar, emissor) -> None:
    with montar() as b:
        resposta = b.cliente.post(
            "/SefinNacional/nfse",
            json={"dpsXmlGZipB64": _payload(_dps(), emissor)},
        )
        assert resposta.status_code == 403, resposta.text
        assert resposta.json()["erros"][0]["codigo"] == "E1209"


def test_no_mtls_infere_ator_da_dps_e_do_pedido(montar, emissor) -> None:
    with montar(modo_mtls=False) as b:
        emissao = b.cliente.post(
            "/SefinNacional/nfse",
            json={"dpsXmlGZipB64": _payload(_dps(), emissor)},
        )
        assert emissao.status_code == 201, emissao.text
        chave = emissao.json()["chaveAcesso"]
        pedido = _payload(_pedido(chave), emissor, _CONFIG_PEDIDO)
        evento = b.cliente.post(
            f"/SefinNacional/nfse/{chave}/eventos",
            json={"pedidoRegistroEventoXmlGZipB64": pedido},
        )
        assert evento.status_code == 201, evento.text
        # Sem corpo, o ator é o emissor configurado (titular de emitente.crt), não a DPS.
        consulta = b.cliente.get(f"/SefinNacional/nfse/{chave}")
        assert consulta.status_code == 200, consulta.text
        assert consulta.json()["chaveAcesso"] == chave
        head = b.cliente.head(f"/SefinNacional/dps/{_id_dps()}")
        assert head.status_code == 200
        assert head.content == b""
        distribuicao = b.cliente.get("/contribuintes/DFe/0")
        assert distribuicao.status_code == 200, distribuicao.text
        assert distribuicao.json()["LoteDFe"], distribuicao.text


def test_validacao_global_monta_o_corpo_do_contrato(montar) -> None:
    with montar(modo_mtls=False) as b:
        parametrizacao = b.cliente.get("/parametrizacao/abc/convenio")
        assert parametrizacao.status_code == 400
        assert parametrizacao.json() == {"mensagem": "Requisição inválida."}
        adn = b.cliente.get("/contribuintes/DFe/abc")
        assert adn.status_code == 400
        assert adn.json()["Erros"][0]["Codigo"] == "E999"
        sem_corpo = b.cliente.post("/SefinNacional/nfse")
        assert sem_corpo.status_code == 400, sem_corpo.text
        mensagem = sem_corpo.json()["erros"][0]
        assert "codigo" not in mensagem
        assert mensagem["descricao"] == "Não foi possível criar a NFS-e"


def test_leiaute_nao_suportado_devolve_400_sem_codigo_ficticio() -> None:
    base = BaseResposta(
        contexto=ContextoErro.EMISSAO,
        versao_aplicativo=_VERSAO_APLICATIVO,
        agora=datetime(2026, 12, 12, 9, 0, tzinfo=timezone(timedelta(hours=-3))),
    )
    resposta = sefin._erro_de_emissao(LeiauteEmissaoNaoSuportado("9.99"), base)
    assert resposta.status == 400
    assert "codigo" not in resposta.corpo["erros"][0]


# ------------------------------------------------------------------------------------ CLI
def test_reset_apaga_o_banco_e_a_cli_monta_settings(tmp_path: Path) -> None:
    db = tmp_path / "var" / "simulador.db"
    db.parent.mkdir()
    db.write_bytes(b"banco antigo")
    cli.apagar_banco(db)
    assert not db.exists()
    argumentos = cli._parser().parse_args(
        ["--db", str(db), "--port", "9000", "--no-mtls", "--reset"]
    )
    settings = cli.settings_da_cli(argumentos)
    assert settings.porta == 9000
    assert settings.modo_mtls is False
    assert settings.db_path == db.resolve()
    assert db.parent.is_dir()


def test_opcoes_do_servidor_mtls_usam_optional_e_protocolo(
    tmp_path: Path,
    material: tuple[bytes, MaterialCertificado],
    servidor: MaterialCertificado,
) -> None:
    ca_pem, emissor = material
    mtls = _settings(tmp_path, ca_pem, servidor, emissor, modo_mtls=True)
    opcoes = cli.opcoes_do_servidor(mtls)
    assert opcoes["ssl_cert_reqs"] == ssl.CERT_OPTIONAL
    assert opcoes["http"] == "nfse_sandbox.tls:H11ProtocolComCertificado"
    assert str(opcoes["ssl_ca_certs"]).endswith("ca.crt")
    sem_mtls = replace(mtls, modo_mtls=False)
    assert "ssl_certfile" not in cli.opcoes_do_servidor(sem_mtls)


def test_pem_do_transporte_publica_o_certificado(emissor) -> None:
    der = ssl.PEM_cert_to_DER_cert(emissor.certificado_pem.decode("ascii"))

    class _Ssl:
        def getpeercert(self, binary_form: bool = False) -> Any:
            return der if binary_form else {}

    class _Transporte:
        def get_extra_info(self, nome: str) -> Any:
            return _Ssl() if nome == "ssl_object" else None

    class _SemTls:
        def get_extra_info(self, nome: str) -> Any:
            return None

    pem = _pem_do_transporte(_Transporte())
    assert pem is not None
    assert pem.startswith(b"-----BEGIN CERTIFICATE-----")
    assert ssl.PEM_cert_to_DER_cert(pem.decode("ascii")) == der
    assert _pem_do_transporte(_SemTls()) is None


def test_material_de_assinatura_ausente_falha_na_composicao(
    tmp_path: Path,
    material: tuple[bytes, MaterialCertificado],
    servidor: MaterialCertificado,
) -> None:
    ca_pem, emissor = material
    settings = _settings(tmp_path, ca_pem, servidor, emissor, modo_mtls=False)
    (settings.certs_dir / "emitente.key").unlink()
    with pytest.raises(ConfiguracaoInvalida):
        create_app(settings)
