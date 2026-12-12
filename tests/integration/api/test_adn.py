"""Testes de integração do router ADN (`api/adn.py`).

A bancada é a mesma do T12 (`tests/integration/api/test_sefin.py`): SQLite temporário com o
schema real, validadores XSD dos pacotes oficiais, certificados sintéticos de
`certs/generate.py`, codec/assinatura/regras/use cases reais e um middleware ASGI que escreve
`client_cert` no escopo (o uvicorn 0.56.0 não o publica — nota do T11). Aqui o estado é criado
chamando os use cases do core direto, porque o objeto do teste é a distribuição e não a borda
Sefin.

Cobre o que a tarefa exige: lote de `distribuir_dfe_por_nsu` fundindo NFS-e e eventos em ordem
de NSU, exclusividade do `NSU` (`nsu > nsu_apos`), `lote=false`, NSU monotônico por inscrição
entre reinícios, escopo do NSU por inscrição (consulta `CnpjBase`), a nota + eventos de
`distribuir_eventos_por_chave` e cada código de autorização no status/corpo do contrato
(`E2210`/`E2220`/`E2230`/`E2241`/`E2243`/`E2244`/`E2245`), além do fallback `E999` para o que
não tem código de ADN. Nenhum documento fiscal real: CNPJs e XMLs são sintéticos.

Pitfall de composição (para o T15): a conexão SQLite é criada no thread do teste e usada pelos
handlers síncronos no threadpool do Starlette, então o teste abre com `check_same_thread=False`.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Generator, Mapping
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Final

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.types import ASGIApp, Receive, Scope, Send

from nfse_sandbox.api import adn, models
from nfse_sandbox.api.deps import AtorDoCertificado
from nfse_sandbox.certs.generate import (
    ConfiguracaoCertificado,
    DocumentoCertificado,
    MaterialCertificado,
    gerar_autoridade_certificadora,
    gerar_certificado_cliente,
)
from nfse_sandbox.config import CONFIG_DSIG_DPS
from nfse_sandbox.core import codec, rules, store
from nfse_sandbox.core.eventos import construir_evento, construir_pedido_substituicao
from nfse_sandbox.core.ids import Chave, Leiaute
from nfse_sandbox.core.nfse import (
    EnderecoEmitente,
    construir_nfse,
    exigir_leiaute_de_emissao,
)
from nfse_sandbox.core.rules import Ator
from nfse_sandbox.core.signature import assinar, verificar
from nfse_sandbox.core.use_cases import (
    DependenciasConsulta,
    DependenciasEmissao,
    DependenciasEvento,
    DtoEventoRegistrado,
    DtoNfseEmitida,
    EmitirNfse,
    FichaEmitente,
    Operacao,
    PedidoDeEmissao,
    PedidoDeEvento,
    Plataforma,
    RegistrarEvento,
    Regras,
    Resposta,
)
from nfse_sandbox.core.xsd import ValidadoresXml, carregar_validadores
from nfse_sandbox.errors import CATALOGO, formatar_instante

pytestmark = pytest.mark.integration

_RAIZ = Path(__file__).resolve().parents[3]
_DIR_101: Final = _RAIZ / "docs" / "official" / "xsd" / "1.01"
_DIR_102: Final = _RAIZ / "docs" / "official" / "xsd" / "1.02"

_NAMESPACE: Final = "http://www.sped.fazenda.gov.br/nfse"
_CNPJ: Final = "11222333000181"
_CNPJ_FILIAL: Final = "11222333000262"  # mesma base 11222333, outra inscrição
_CNPJ_TERCEIRO: Final = "99887766000155"
_CPF: Final = "12345678901"
_MUNICIPIO: Final = "3550308"
_INSCRICAO: Final = _CNPJ.zfill(14)
_VERSAO_APLICATIVO: Final = "simulador-1.0"
_ANO_MES: Final = "2612"
_VALIDO_DE: Final = datetime(2020, 1, 1, tzinfo=timezone.utc)
_VALIDO_ATE: Final = datetime(2100, 1, 1, tzinfo=timezone.utc)
_FUSO: Final = timezone(timedelta(hours=-3))
_AGORA: Final = datetime(2026, 12, 12, 9, 30, 15, tzinfo=_FUSO)
_DH_EMI: Final = "2026-12-01T12:00:00-03:00"
_DFE: Final = "/contribuintes/DFe"
_EVENTOS: Final = "/contribuintes/NFSe"
_TIPO_EVENTO_CANCELAMENTO: Final = "101101"

_CONFIG_NFSE: Final = replace(
    CONFIG_DSIG_DPS, caminho_emitente=("infNFSe", "emit", "CNPJ")
)
_CONFIG_EVENTO: Final = replace(
    CONFIG_DSIG_DPS,
    caminho_emitente=("infEvento", "pedRegEvento", "infPedReg", "CNPJAutor"),
)
_CONFIG_PEDIDO: Final = replace(
    CONFIG_DSIG_DPS, caminho_emitente=("infPedReg", "CNPJAutor")
)


# ------------------------------------------------------------------------------- certificados
@pytest.fixture(scope="module")
def validadores() -> ValidadoresXml:
    return carregar_validadores(_DIR_101, _DIR_102)


def _autoridade(serial: int) -> MaterialCertificado:
    return gerar_autoridade_certificadora(
        ConfiguracaoCertificado("CA de teste", _VALIDO_DE, _VALIDO_ATE, serial)
    )


def _certificado(
    autoridade: MaterialCertificado, nome: str, documento: str, serial: int
) -> MaterialCertificado:
    return gerar_certificado_cliente(
        ConfiguracaoCertificado(nome, _VALIDO_DE, _VALIDO_ATE, serial),
        autoridade,
        DocumentoCertificado("CNPJ", documento),
    )


@pytest.fixture(scope="module")
def emissor() -> MaterialCertificado:
    return _certificado(_autoridade(1), "Emitente sintetico", _CNPJ, 2)


@pytest.fixture(scope="module")
def terceiro() -> bytes:
    """Certificado de outra inscrição: não referencia a NFS-e do emitente (`E2241`)."""
    return _certificado(
        _autoridade(3), "Terceiro sintetico", _CNPJ_TERCEIRO, 4
    ).certificado_pem


@pytest.fixture(scope="module")
def filial() -> bytes:
    """Certificado de outro estabelecimento da **mesma base**: autoriza por `CnpjBase`."""
    return _certificado(
        _autoridade(5), "Filial sintetica", _CNPJ_FILIAL, 6
    ).certificado_pem


# --------------------------------------------------------------------------- documentos XML
def _id_dps(numero: str, cnpj: str) -> str:
    """`DPS` + Cód.Mun.Emisor(7) + Tp.Inscr.(1) + Inscrição(14) + Série(5) + Núm.DPS(15)."""
    return f"DPS{_MUNICIPIO}2{cnpj}00001{numero.zfill(15)}"


def _dps(*, cnpj: str = _CNPJ, numero: str = "100") -> str:
    """DPS 1.01 válida no pacote XSD e nas regras de emissão (emitente = prestador)."""
    return (
        f'<DPS xmlns="{_NAMESPACE}" versao="1.01">'
        f'<infDPS Id="{_id_dps(numero, cnpj)}">'
        "<tpAmb>2</tpAmb>"
        f"<dhEmi>{_DH_EMI}</dhEmi>"
        "<verAplic>SIMULADOR-0.1.0</verAplic>"
        "<serie>1</serie>"
        f"<nDPS>{numero}</nDPS>"
        "<dCompet>2026-12-01</dCompet>"
        "<tpEmit>1</tpEmit>"
        f"<cLocEmi>{_MUNICIPIO}</cLocEmi>"
        f"<prest><CNPJ>{cnpj}</CNPJ>"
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


def _pedido(
    chave: str,
    *,
    codigo: str = _TIPO_EVENTO_CANCELAMENTO,
    autor: str = _CNPJ,
    dh_evento: str = "2026-12-02T09:00:00-03:00",
) -> str:
    """`pedRegEvento` 1.01 com o `Id` = `PRE` + chave + código, como o leiaute exige."""
    grupo = (
        "<e101101><xDesc>Cancelamento de NFS-e</xDesc><cMotivo>1</cMotivo>"
        "<xMotivo>Erro na emissao da NFS-e de teste</xMotivo></e101101>"
    )
    return (
        f'<pedRegEvento xmlns="{_NAMESPACE}" versao="1.01">'
        f'<infPedReg Id="PRE{chave}{codigo}">'
        "<tpAmb>2</tpAmb>"
        "<verAplic>CONTRIBUINTE-1.0</verAplic>"
        f"<dhEvento>{dh_evento}</dhEvento>"
        f"<CNPJAutor>{autor}</CNPJAutor>"
        f"<chNFSe>{chave}</chNFSe>"
        f"{grupo}"
        "</infPedReg></pedRegEvento>"
    )


def _corpo_da_chave(nsu: int, codigo: str) -> str:
    return _MUNICIPIO + "2" + "2" + _INSCRICAO + str(nsu).zfill(13) + _ANO_MES + codigo


def _codigo_com_dv(nsu: int) -> str:
    """`Cód.Num.` de 9 posições cujo DV módulo 11 é válido para este NSU."""
    for tentativa in range(1, 100):
        codigo = f"{tentativa:09d}"
        try:
            Chave.build(_corpo_da_chave(nsu, codigo), Leiaute.V1_01)
        except ValueError:
            continue
        return codigo
    raise AssertionError(f"sem Cód.Num. com DV válido para o NSU {nsu}")


def _chave_valida(nsu: int) -> str:
    """Chave de acesso (50 posições) com DV válido e fora da sequência persistida."""
    return Chave.build(
        _corpo_da_chave(nsu, _codigo_com_dv(nsu)), Leiaute.V1_01
    ).valor.removeprefix("NFS")


# ------------------------------------------------------------------------------ composição
def _ficha(_fatos: object) -> FichaEmitente:
    return FichaEmitente(
        nome="Emitente Sintetico",
        endereco=EnderecoEmitente(
            logradouro="Rua de Teste",
            numero="100",
            bairro="Centro",
            uf="SP",
            cep="01001000",
        ),
        descricao_municipio_emissor="Sao Paulo/SP",
        descricao_local_prestacao="Sao Paulo/SP",
        descricao_tributacao_nacional="Servicos de processamento de dados",
        aliquota_aplicada="2.00",
    )


def _regras() -> Regras:
    def parametrizacao(municipio: str) -> rules.ParametrizacaoMunicipal:
        return rules.ParametrizacaoMunicipal(municipio=municipio)

    return Regras(
        fatos_da_dps=rules.fatos_da_dps,
        fatos_do_pedido=rules.fatos_do_pedido_evento,
        conferir_emissao=rules.conferir_emissao,
        conferir_evento=rules.conferir_evento,
        conferir_proporcao=rules.conferir_proporcao_issqn_do_documento,
        parametrizacao=parametrizacao,
        exigir_leiaute_de_emissao=exigir_leiaute_de_emissao,
        construir_nfse=construir_nfse,
        construir_evento=construir_evento,
        construir_pedido_substituicao=construir_pedido_substituicao,
        autorizar_distribuicao=rules.autorizar_distribuicao,
        conferir_referencia_da_chave=rules.conferir_referencia_da_chave,
        conferir_titularidade=rules.conferir_titularidade_da_consulta,
    )


def _respostas(validadores: ValidadoresXml, emissor: MaterialCertificado) -> Resposta:
    return Resposta(
        decodificar=codec.decodificar,
        codificar=codec.codificar,
        validar_xml=validadores.validar,
        verificar_dps=lambda xml: verificar(xml, CONFIG_DSIG_DPS, False),
        verificar_pedido=lambda xml: verificar(xml, _CONFIG_PEDIDO, False),
        assinar_nfse=lambda xml: assinar(xml, emissor, _CONFIG_NFSE),
        assinar_evento=lambda xml: assinar(xml, emissor, _CONFIG_EVENTO),
    )


def _gerador_de_codigo(sequencia: store.SequenciaNsuSqlite) -> Callable[[], str]:
    """Alinha o `Cód.Num.` ao NSU recém-alocado (a lacuna de DV é por número)."""

    def gerar() -> str:
        return _codigo_com_dv(sequencia.nsu_atual(_INSCRICAO))

    return gerar


def _gerador_de_codigo_aleatorio() -> Callable[[], str]:
    """``Cód.Aleat.`` de 4 posições (1.02); o core repete até o DV fechar."""
    sequencia = iter(range(10**4))
    return lambda: f"{next(sequencia):04d}"


class _CertificadoNoEscopo:
    """Preenche `client_cert` no escopo HTTP, como o protocolo mTLS do T15 fará."""

    def __init__(self, app: ASGIApp, certificado: bytes | None) -> None:
        self.app = app
        self.certificado = certificado

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if self.certificado is not None:
            scope["client_cert"] = self.certificado
        await self.app(scope, receive, send)


@dataclass
class Bancada:
    """Cliente HTTP, estado persistido e os use cases reais de uma montagem."""

    cliente: TestClient
    conexao: sqlite3.Connection
    sequencia: store.SequenciaNsuSqlite
    emissao: DependenciasEmissao
    evento: DependenciasEvento
    emissor: MaterialCertificado


@contextmanager
def _montar(
    caminho_db: Path,
    validadores: ValidadoresXml,
    emissor: MaterialCertificado,
    *,
    certificado: bytes | None,
) -> Generator[Bancada]:
    # `check_same_thread=False`: o handler síncrono roda no threadpool do Starlette (T15).
    conexao = sqlite3.connect(caminho_db, isolation_level=None, check_same_thread=False)
    conexao.execute("PRAGMA foreign_keys = ON")
    store.criar_esquema(conexao)
    nfse = store.RepositorioNfseSqlite(conexao)
    dps = store.RepositorioDpsSqlite(conexao)
    evento = store.RepositorioEventoSqlite(conexao)
    sequencia = store.SequenciaNsuSqlite(conexao)
    respostas = _respostas(validadores, emissor)
    regras = _regras()
    operacao = Operacao(
        agora=_AGORA,
        plataforma=Plataforma(_VERSAO_APLICATIVO, 10),
        codigo_numerico_da_chave=_gerador_de_codigo(sequencia),
        codigo_aleatorio_da_chave=_gerador_de_codigo_aleatorio(),
        ficha_do_emitente=_ficha,
    )
    emissao = DependenciasEmissao(
        respostas=respostas,
        regras=regras,
        operacao=operacao,
        nfse_comando=nfse,
        nfse_consulta=nfse,
        dps_comando=dps,
        dps_consulta=dps,
        evento_comando=evento,
        evento_consulta=evento,
        nsu_comando=sequencia,
    )
    registro = DependenciasEvento(
        respostas=respostas,
        regras=regras,
        operacao=operacao,
        nfse_consulta=nfse,
        evento_comando=evento,
        evento_consulta=evento,
        nsu_comando=sequencia,
    )
    dependencias = adn.DependenciasAdn(
        consulta=DependenciasConsulta(
            respostas=respostas,
            regras=regras,
            operacao=operacao,
            nfse_consulta=nfse,
            dps_consulta=dps,
            evento_consulta=evento,
            nsu_consulta=sequencia,
        ),
        estrategia=AtorDoCertificado(),
        relogio=lambda: _AGORA,
        versao_aplicativo=_VERSAO_APLICATIVO,
    )
    app = FastAPI()
    app.include_router(adn.criar_router(dependencias))
    app.add_middleware(_CertificadoNoEscopo, certificado=certificado)
    with TestClient(app) as cliente:
        yield Bancada(cliente, conexao, sequencia, emissao, registro, emissor)
    conexao.close()


@pytest.fixture
def montar(
    tmp_path: Path,
    validadores: ValidadoresXml,
    emissor: MaterialCertificado,
) -> Callable[..., AbstractContextManager[Bancada]]:
    """Fábrica de aplicações sobre o mesmo banco temporário do teste."""

    def fabricar(**opcoes: Any) -> AbstractContextManager[Bancada]:
        opcoes.setdefault("certificado", emissor.certificado_pem)
        return _montar(tmp_path / "simulador.db", validadores, emissor, **opcoes)

    return fabricar


# -------------------------------------------------------------------------------- helpers
def _emitir(
    bancada: Bancada, *, cnpj: str = _CNPJ, numero: str = "100"
) -> DtoNfseEmitida:
    """Emite pela via real (`EmitirNfse`), com a DPS assinada pelo emissor."""
    dps = assinar(_dps(cnpj=cnpj, numero=numero), bancada.emissor, CONFIG_DSIG_DPS)
    return EmitirNfse(bancada.emissao).executar(
        PedidoDeEmissao(codec.codificar(dps), Ator(cnpj))
    )


def _registrar_evento(bancada: Bancada, chave: str) -> DtoEventoRegistrado:
    """Registra o cancelamento `101101` da chave, assinado pelo autor do pedido."""
    pedido = assinar(_pedido(chave), bancada.emissor, _CONFIG_PEDIDO)
    return RegistrarEvento(bancada.evento).executar(
        PedidoDeEvento(chave, codec.codificar(pedido), Ator(_CNPJ))
    )


def _lote(resposta: httpx.Response) -> Mapping[str, Any]:
    assert resposta.status_code == 200, resposta.text
    corpo: dict[str, Any] = resposta.json()
    models.LoteDistribuicaoNSUResponseConsulta.model_validate(corpo)
    assert corpo["TipoAmbiente"] == "HOMOLOGACAO"
    assert corpo["VersaoAplicativo"] == _VERSAO_APLICATIVO
    assert corpo["DataHoraProcessamento"] == formatar_instante(_AGORA)
    assert corpo["Alertas"] == []
    return corpo


def _conferir_rejeicao_adn(
    resposta: httpx.Response, status: int, codigo: str
) -> Mapping[str, Any]:
    """Corpo do `LoteDistribuicao...`: `Erros` em `PascalCase` e status de processamento."""
    assert resposta.status_code == status, resposta.text
    corpo: dict[str, Any] = resposta.json()
    models.LoteDistribuicaoNSUResponseConsulta.model_validate(corpo)
    assert corpo["TipoAmbiente"] == "HOMOLOGACAO"
    assert corpo["DataHoraProcessamento"] == formatar_instante(_AGORA)
    assert corpo["Alertas"] == []
    assert corpo["TipoConsulta"] == "InscricaoCertificado"
    esperado = "REJEICAO" if status == 400 else "NENHUM_DOCUMENTO_LOCALIZADO"
    assert corpo["StatusProcessamento"] == esperado
    erro = corpo["Erros"][0]
    assert erro["Codigo"] == codigo
    assert erro["Descricao"] == CATALOGO[codigo].descricao
    assert erro["Complemento"]
    return corpo


def _nsus(corpo: Mapping[str, Any]) -> list[int]:
    return [linha["NSU"] for linha in corpo["LoteDFe"]]


# ------------------------------------------------------------------------------ por NSU
def test_distribuicao_por_nsu_funde_nfse_e_evento_em_ordem(
    montar, validadores: ValidadoresXml
) -> None:
    with montar() as bancada:
        nota = _emitir(bancada)
        evento = _registrar_evento(bancada, nota.chave)
        corpo = _lote(bancada.cliente.get(f"{_DFE}/0"))
        assert corpo["TipoConsulta"] == "InscricaoCertificado"
        assert corpo["StatusProcessamento"] == "DOCUMENTOS_LOCALIZADOS"
        assert (nota.nsu, evento.nsu) == (1, 2)
        assert _nsus(corpo) == [nota.nsu, evento.nsu]
        nfse, cancelamento = corpo["LoteDFe"]
        assert nfse["TipoDocumento"] == "NFSE"
        assert nfse["TipoEvento"] is None
        assert nfse["ChaveAcesso"] == nota.chave
        assert nfse["DataHoraGeracao"] == _DH_EMI
        assert cancelamento["TipoDocumento"] == "EVENTO"
        assert cancelamento["TipoEvento"] == "CANCELAMENTO"
        assert cancelamento["ChaveAcesso"] == nota.chave
        assert cancelamento["DataHoraGeracao"] is None
        assert nfse["ArquivoXml"] == nota.nfse_xml
        assert cancelamento["ArquivoXml"] == evento.evento_xml
        validadores.validar(codec.decodificar(nfse["ArquivoXml"]))
        validadores.validar(codec.decodificar(cancelamento["ArquivoXml"]))


def test_nsu_e_exclusivo_e_lote_false_devolve_um_documento(montar) -> None:
    with montar() as bancada:
        nota = _emitir(bancada)
        evento = _registrar_evento(bancada, nota.chave)
        a_partir_do_um = _lote(bancada.cliente.get(f"{_DFE}/1"))
        assert _nsus(a_partir_do_um) == [evento.nsu]
        um_documento = _lote(bancada.cliente.get(f"{_DFE}/0", params={"lote": "false"}))
        assert _nsus(um_documento) == [nota.nsu]


def test_nsu_monotonico_por_inscricao_entre_reinicios(montar) -> None:
    with montar() as primeira:
        nota = _emitir(primeira)
        evento = _registrar_evento(primeira, nota.chave)
        assert primeira.sequencia.nsu_atual(_INSCRICAO) == 2
    with montar() as segunda:
        segunda_nota = _emitir(segunda, numero="200")
        assert (nota.nsu, evento.nsu, segunda_nota.nsu) == (1, 2, 3)
        corpo = _lote(segunda.cliente.get(f"{_DFE}/0"))
        assert _nsus(corpo) == [1, 2, 3]
        assert corpo["LoteDFe"][2]["ChaveAcesso"] == segunda_nota.chave
        assert segunda.sequencia.nsu_atual(_INSCRICAO) == 3


def test_consulta_por_cnpj_base_le_a_inscricao_do_cnpj_consultado(
    montar, filial
) -> None:
    """Certificado da filial (mesma base) consulta a inscrição da matriz: `CnpjBase`."""
    with montar(certificado=filial) as bancada:
        nota = _emitir(bancada)
        corpo = _lote(bancada.cliente.get(f"{_DFE}/0", params={"cnpjConsulta": _CNPJ}))
        assert corpo["TipoConsulta"] == "CnpjBase"
        assert _nsus(corpo) == [nota.nsu]
        assert corpo["LoteDFe"][0]["ChaveAcesso"] == nota.chave
        _conferir_rejeicao_adn(bancada.cliente.get(f"{_DFE}/0"), 404, "E2220")


# ---------------------------------------------------------------------------- por chave
def test_distribuicao_por_chave_devolve_nota_e_eventos(montar) -> None:
    with montar() as bancada:
        nota = _emitir(bancada)
        evento = _registrar_evento(bancada, nota.chave)
        resposta = bancada.cliente.get(f"{_EVENTOS}/{nota.chave}/Eventos")
        assert resposta.status_code == 200, resposta.text
        corpo = resposta.json()
        models.LoteDistribuicaoNSUResponse.model_validate(corpo)
        assert "TipoConsulta" not in corpo
        assert corpo["StatusProcessamento"] == "DOCUMENTOS_LOCALIZADOS"
        assert corpo["TipoAmbiente"] == "HOMOLOGACAO"
        assert corpo["DataHoraProcessamento"] == formatar_instante(_AGORA)
        assert _nsus(corpo) == [nota.nsu, evento.nsu]
        assert corpo["LoteDFe"][1]["TipoDocumento"] == "EVENTO"
        assert corpo["LoteDFe"][1]["TipoEvento"] == "CANCELAMENTO"


# ---------------------------------------------------------------------- rejeições do ADN
def test_distribuicao_sem_certificado_devolve_E2210(montar) -> None:
    with montar(certificado=None) as bancada:
        _conferir_rejeicao_adn(bancada.cliente.get(f"{_DFE}/0"), 400, "E2210")
        _conferir_rejeicao_adn(
            bancada.cliente.get(f"{_EVENTOS}/{_chave_valida(900)}/Eventos"),
            400,
            "E2210",
        )


def test_parametros_de_consulta_autorizam_ou_rejeitam_com_codigo(montar) -> None:
    with montar() as bancada:
        dois = bancada.cliente.get(
            f"{_DFE}/0",
            params={"cnpjConsulta": _CNPJ, "cpfConsulta": _CPF},
        )
        _conferir_rejeicao_adn(dois, 400, "E2244")
        outra_base = bancada.cliente.get(
            f"{_DFE}/0", params={"cnpjConsulta": _CNPJ_TERCEIRO}
        )
        _conferir_rejeicao_adn(outra_base, 400, "E2243")
        cpf_de_terceiro = bancada.cliente.get(f"{_DFE}/0", params={"cpfConsulta": _CPF})
        _conferir_rejeicao_adn(cpf_de_terceiro, 400, "E2245")


def test_nsu_acima_do_ultimo_devolve_E2230(montar) -> None:
    with montar() as bancada:
        _emitir(bancada)
        _conferir_rejeicao_adn(bancada.cliente.get(f"{_DFE}/2"), 404, "E2230")


def test_nsu_igual_ao_ultimo_devolve_E2220(montar) -> None:
    with montar() as bancada:
        _emitir(bancada)
        _conferir_rejeicao_adn(bancada.cliente.get(f"{_DFE}/1"), 404, "E2220")


def test_chave_inexistente_devolve_E2240(montar) -> None:
    with montar() as bancada:
        _conferir_rejeicao_adn(
            bancada.cliente.get(f"{_EVENTOS}/{_chave_valida(900)}/Eventos"),
            404,
            "E2240",
        )


def test_chave_de_terceiro_devolve_E2241(montar, terceiro: bytes) -> None:
    with montar(certificado=terceiro) as bancada:
        nota = _emitir(bancada)
        _conferir_rejeicao_adn(
            bancada.cliente.get(f"{_EVENTOS}/{nota.chave}/Eventos"), 404, "E2241"
        )


def test_entradas_sem_codigo_de_adn_caem_no_E999(montar) -> None:
    """NSU negativo e chave fora do padrão não têm código de ADN: o fallback é `E999` (400)."""
    with montar() as bancada:
        _conferir_rejeicao_adn(bancada.cliente.get(f"{_DFE}/-1"), 400, "E999")
        _conferir_rejeicao_adn(
            bancada.cliente.get(f"{_EVENTOS}/123/Eventos"), 400, "E999"
        )
