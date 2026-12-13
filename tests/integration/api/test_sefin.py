"""Testes de integração do router Sefin (`api/sefin.py`).

O teste monta a borda como o composition root fará (T15): SQLite temporário com o schema real,
validadores XSD dos pacotes oficiais, certificados sintéticos de `certs/generate.py`, codec e
assinatura reais e os use cases do core. O certificado do cliente entra no escopo ASGI por um
middleware puro porque o uvicorn 0.56.0 ainda não publica `client_cert` (nota do T11).

Cobre o que a tarefa exige: as seis operações com caminho/verbo exatos, a montagem dupla
(`/SefinNacional` e `/API/SefinNacional`), o 201 com `nfseXmlGZipB64` validando no XSD, `HEAD` sem
corpo, estado sobrevivendo a reabrir o banco e cada família de rejeição de emissão/consulta/evento
no status/corpo do contrato. Nenhum documento fiscal real: CNPJs e XMLs são sintéticos.

Pitfall de composição (para o T15): a conexão SQLite é criada no thread do teste e usada pelos
handlers síncronos no threadpool do Starlette, então o teste abre com `check_same_thread=False`.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Generator, Mapping
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Final

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.types import ASGIApp, Receive, Scope, Send

from nfse_sandbox.api import models, sefin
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
from nfse_sandbox.core.ids import (
    Chave,
    IdDps,
    LacunaMapeamentoAlfanumerico,
    Leiaute,
)
from nfse_sandbox.core.nfse import (
    EnderecoEmitente,
    construir_nfse,
    exigir_leiaute_de_emissao,
)
from nfse_sandbox.core.signature import assinar, verificar
from nfse_sandbox.core.use_cases import (
    DependenciasConsulta,
    DependenciasEmissao,
    DependenciasEvento,
    FichaEmitente,
    Operacao,
    Plataforma,
    Regras,
    Resposta,
)
from nfse_sandbox.core.xsd import SchemaInvalido, ValidadoresXml, carregar_validadores
from nfse_sandbox.errors import (
    CATALOGO,
    SEM_CODIGO,
    BaseResposta,
    ContextoErro,
    MotivoSemCodigo,
    formatar_instante,
)

pytestmark = pytest.mark.integration

_RAIZ = Path(__file__).resolve().parents[3]
_DIR_101: Final = _RAIZ / "docs" / "official" / "xsd" / "1.01"
_DIR_102: Final = _RAIZ / "docs" / "official" / "xsd" / "1.02"

_NAMESPACE: Final = "http://www.sped.fazenda.gov.br/nfse"
_CNPJ: Final = "11222333000181"
_CNPJ_TERCEIRO: Final = "99887766000155"
# CNPJ tipo C da NT 009: `TSCNPJ` 1.02 aceita `[0-9A-Z]{14}`, mas o DV alfanumérico não tem
# regra escrita (AD-3) — a emissão 1.02 com ele é rejeitada sem forjar `E####`.
_CNPJ_ALFANUMERICO: Final = "1122233300018A"
_MUNICIPIO: Final = "3550308"
_INSCRICAO: Final = _CNPJ.zfill(14)
_VERSAO_APLICATIVO: Final = "simulador-1.0"
_ANO_MES: Final = "2612"
_VALIDO_DE: Final = datetime(2020, 1, 1, tzinfo=timezone.utc)
_VALIDO_ATE: Final = datetime(2100, 1, 1, tzinfo=timezone.utc)
_FUSO: Final = timezone(timedelta(hours=-3))
_AGORA: Final = datetime(2026, 12, 12, 9, 30, 15, tzinfo=_FUSO)
_BASE: Final = "/SefinNacional"
_BASE_ALTERNATIVA: Final = "/API/SefinNacional"
_TIPO_EVENTO_CANCELAMENTO: Final = "101101"
_TIPO_EVENTO_SUBSTITUICAO: Final = "105102"
# Chave 1.02 só com letras (9+14+22+4+1, DV ``1`` numérico): forma aceita pelo leiaute, DV
# alfanumérico sem regra escrita (AD-3) — forma, nunca aceitação fiscal.
_CHAVE_ALFANUMERICA_102: Final = "355030822AB2223330001810000000000100261200001ABCD1"

# Os caminhos do certificado diferem por documento assinado: DPS na entrada, NFSe/evento na
# saída e `pedRegEvento` (raiz própria) na verificação do pedido do autor.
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
    """Certificado de outra inscrição: não é ator da NFS-e emitida (403/401)."""
    return _certificado(
        _autoridade(3), "Terceiro sintetico", _CNPJ_TERCEIRO, 4
    ).certificado_pem


# --------------------------------------------------------------------------- documentos XML
def _id_dps(numero: str = "100") -> str:
    """`DPS` + Cód.Mun.Emisor(7) + Tp.Inscr.(1) + Inscrição(14) + Série(5) + Núm.DPS(15)."""
    return f"DPS{_MUNICIPIO}2{_CNPJ}00001{numero.zfill(15)}"


def _dps(
    *,
    tp_amb: str = "2",
    dh_emi: str = "2026-12-01T12:00:00-03:00",
    versao: str = "1.01",
) -> str:
    """DPS válida no pacote da versão e nas regras de emissão (emitente = prestador)."""
    return (
        f'<DPS xmlns="{_NAMESPACE}" versao="{versao}">'
        f'<infDPS Id="{_id_dps()}">'
        f"<tpAmb>{tp_amb}</tpAmb>"
        f"<dhEmi>{dh_emi}</dhEmi>"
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


def _dps_102(
    *,
    cnpj: str = _CNPJ,
    serie: str = "1",
    ibscbs: bool = True,
) -> str:
    """DPS 1.02 válida no pacote XSD: ``finNFSe``/``indDest`` obrigatórios e ``IBSCBS`` opcional.

    O ``IBSCBS`` declarado (``TCRTCInfoIBSCBS`` mínimo: CST de 3 e cClassTrib de 6 dígitos) é
    preservado pela DPS embutida na NFS-e (design 006 AD-4). O ``Id`` usa o ``Tp.Inscr.`` "2"
    (CNPJ) porque ``TSIdDPS`` 1.02 só admite ``2[0-9A-Z]{14}`` do lado CNPJ.
    """
    id_dps = f"DPS{_MUNICIPIO}2{cnpj}{serie.zfill(5)}{'100'.zfill(15)}"
    grupo_ibscbs = (
        "<IBSCBS><valores><trib><CST>000</CST>"
        "<cClassTrib>000000</cClassTrib></trib></valores></IBSCBS>"
        if ibscbs
        else ""
    )
    return (
        f'<DPS xmlns="{_NAMESPACE}" versao="1.02">'
        f'<infDPS Id="{id_dps}">'
        "<tpAmb>2</tpAmb>"
        "<dhEmi>2026-12-01T12:00:00-03:00</dhEmi>"
        "<verAplic>SIMULADOR-0.1.0</verAplic>"
        f"<serie>{serie}</serie>"
        "<nDPS>100</nDPS>"
        "<dCompet>2026-12-01</dCompet>"
        "<tpEmit>1</tpEmit>"
        "<finNFSe>0</finNFSe>"
        f"<cLocEmi>{_MUNICIPIO}</cLocEmi>"
        f"<prest><CNPJ>{cnpj}</CNPJ>"
        "<regTrib><opSimpNac>1</opSimpNac><regEspTrib>0</regEspTrib></regTrib>"
        "</prest>"
        "<indDest>0</indDest>"
        f"<serv><locPrest><cLocPrestacao>{_MUNICIPIO}</cLocPrestacao></locPrest>"
        "<cServ><cTribNac>010101</cTribNac>"
        "<xDescServ>Servico sintetico de exemplo</xDescServ></cServ></serv>"
        "<valores><vServPrest><vServ>100.00</vServ></vServPrest>"
        "<trib><tribMun><tribISSQN>1</tribISSQN><tpRetISSQN>1</tpRetISSQN></tribMun>"
        "<totTrib><indTotTrib>0</indTotTrib></totTrib></trib></valores>"
        f"{grupo_ibscbs}"
        "</infDPS></DPS>"
    )


def _pedido(
    chave: str,
    *,
    codigo: str = _TIPO_EVENTO_CANCELAMENTO,
    versao: str = "1.01",
    substituta: str | None = None,
    autor: str = _CNPJ,
    dh_evento: str = "2026-12-02T09:00:00-03:00",
) -> str:
    """`pedRegEvento` na versão pedida, com o `Id` = `PRE` + chave + código do evento."""
    if codigo == _TIPO_EVENTO_SUBSTITUICAO:
        if substituta is None:
            raise ValueError("o 105102 exige a chave da NFS-e substituta")
        grupo = (
            "<e105102><xDesc>Cancelamento de NFS-e por Substituição</xDesc>"
            "<cMotivo>01</cMotivo>"
            "<xMotivo>Erro na emissao da NFS-e de teste</xMotivo>"
            f"<chSubstituta>{substituta}</chSubstituta></e105102>"
        )
    else:
        grupo = (
            "<e101101><xDesc>Cancelamento de NFS-e</xDesc><cMotivo>1</cMotivo>"
            "<xMotivo>Erro na emissao da NFS-e de teste</xMotivo></e101101>"
        )
    return (
        f'<pedRegEvento xmlns="{_NAMESPACE}" versao="{versao}">'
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
    """`Cód.Num.` de 9 posições cujo DV módulo 11 é documentado para este NSU."""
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


def _chave_divergente() -> str:
    """50 posições numéricas com DV inválido (o contrato não tem código na consulta)."""
    valida = _chave_valida(900)
    return valida[:-1] + ("0" if valida[-1] != "0" else "1")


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


def _parametrizacao_padrao() -> rules.ParametrizacaoMunicipal:
    return rules.ParametrizacaoMunicipal(municipio=_MUNICIPIO)


def _resolver_parametrizacao(
    base: rules.ParametrizacaoMunicipal | None,
) -> Callable[[str], rules.ParametrizacaoMunicipal]:
    def resolver(municipio: str) -> rules.ParametrizacaoMunicipal:
        if base is None:
            return _parametrizacao_padrao()
        return replace(base, municipio=municipio)

    return resolver


def _regras(base: rules.ParametrizacaoMunicipal | None) -> Regras:
    return Regras(
        fatos_da_dps=rules.fatos_da_dps,
        fatos_do_pedido=rules.fatos_do_pedido_evento,
        conferir_emissao=rules.conferir_emissao,
        conferir_evento=rules.conferir_evento,
        conferir_proporcao=rules.conferir_proporcao_issqn_do_documento,
        parametrizacao=_resolver_parametrizacao(base),
        exigir_leiaute_de_emissao=exigir_leiaute_de_emissao,
        construir_nfse=construir_nfse,
        construir_evento=construir_evento,
        construir_pedido_substituicao=construir_pedido_substituicao,
        autorizar_distribuicao=rules.autorizar_distribuicao,
        conferir_referencia_da_chave=rules.conferir_referencia_da_chave,
        conferir_titularidade=rules.conferir_titularidade_da_consulta,
    )


def _respostas(
    validadores: ValidadoresXml,
    emissor: MaterialCertificado,
    *,
    aceita_dps_sem_assinatura: bool,
) -> Resposta:
    return Resposta(
        decodificar=codec.decodificar,
        codificar=codec.codificar,
        validar_xml=validadores.validar,
        verificar_dps=lambda xml: verificar(
            xml, CONFIG_DSIG_DPS, aceita_dps_sem_assinatura
        ),
        verificar_pedido=lambda xml: verificar(
            xml, _CONFIG_PEDIDO, aceita_dps_sem_assinatura
        ),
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


def _aplicacao(dependencias: sefin.DependenciasSefin) -> FastAPI:
    app = FastAPI()
    router = sefin.criar_router(dependencias)
    app.include_router(router, prefix=_BASE)
    app.include_router(router, prefix=_BASE_ALTERNATIVA)
    return app


@dataclass
class Bancada:
    """Cliente HTTP e estado persistido de uma montagem da aplicação."""

    cliente: TestClient
    conexao: sqlite3.Connection
    sequencia: store.SequenciaNsuSqlite
    dps: store.RepositorioDpsSqlite
    emissor: MaterialCertificado


@contextmanager
def _montar(
    caminho_db: Path,
    validadores: ValidadoresXml,
    emissor: MaterialCertificado,
    *,
    parametrizacao: rules.ParametrizacaoMunicipal | None = None,
    agora: datetime = _AGORA,
    certificado: bytes | None = None,
    aceita_dps_sem_assinatura: bool = False,
) -> Generator[Bancada]:
    # `check_same_thread=False`: o handler síncrono roda no threadpool do Starlette (T15).
    conexao = sqlite3.connect(caminho_db, isolation_level=None, check_same_thread=False)
    conexao.execute("PRAGMA foreign_keys = ON")
    store.criar_esquema(conexao)
    nfse = store.RepositorioNfseSqlite(conexao)
    dps = store.RepositorioDpsSqlite(conexao)
    evento = store.RepositorioEventoSqlite(conexao)
    sequencia = store.SequenciaNsuSqlite(conexao)
    respostas = _respostas(
        validadores, emissor, aceita_dps_sem_assinatura=aceita_dps_sem_assinatura
    )
    regras = _regras(parametrizacao)
    operacao = Operacao(
        agora=agora,
        plataforma=Plataforma(_VERSAO_APLICATIVO, 10),
        codigo_numerico_da_chave=_gerador_de_codigo(sequencia),
        codigo_aleatorio_da_chave=_gerador_de_codigo_aleatorio(),
        ficha_do_emitente=_ficha,
    )
    dependencias = sefin.DependenciasSefin(
        emissao=DependenciasEmissao(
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
        ),
        evento=DependenciasEvento(
            respostas=respostas,
            regras=regras,
            operacao=operacao,
            nfse_consulta=nfse,
            evento_comando=evento,
            evento_consulta=evento,
            nsu_comando=sequencia,
        ),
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
        relogio=lambda: agora,
        versao_aplicativo=_VERSAO_APLICATIVO,
    )
    app = _aplicacao(dependencias)
    app.add_middleware(_CertificadoNoEscopo, certificado=certificado)
    with TestClient(app) as cliente:
        yield Bancada(cliente, conexao, sequencia, dps, emissor)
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
    bancada: Bancada,
    dps: str | None = None,
    *,
    base: str = _BASE,
) -> dict[str, Any]:
    xml = _dps() if dps is None else dps
    assinada = _assinar_com_emissor(xml, bancada.emissor)
    resposta = bancada.cliente.post(
        f"{base}/nfse",
        json={"dpsXmlGZipB64": codec.codificar(assinada)},
    )
    assert resposta.status_code == 201, resposta.text
    corpo: dict[str, Any] = resposta.json()
    return corpo


def _assinar_com_emissor(
    xml: str, emissor: MaterialCertificado, config: Any = CONFIG_DSIG_DPS
) -> str:
    return assinar(xml, emissor, config)


def _mensagem(corpo: Mapping[str, Any]) -> Mapping[str, Any]:
    if "erros" in corpo:
        return corpo["erros"][0]
    return corpo["erro"]


def _conferir_rejeicao(resposta: httpx.Response, status: int, codigo: str) -> None:
    assert resposta.status_code == status, resposta.text
    corpo = resposta.json()
    mensagem = _mensagem(corpo)
    assert mensagem["codigo"] == codigo
    assert mensagem["descricao"] == CATALOGO[codigo].descricao
    assert mensagem["complemento"]


def _conferir_sem_codigo(
    resposta: httpx.Response, status: int, motivo: MotivoSemCodigo
) -> None:
    assert resposta.status_code == status, resposta.text
    corpo = resposta.json()
    mensagem = _mensagem(corpo)
    assert "codigo" not in mensagem
    assert mensagem["descricao"] == SEM_CODIGO[motivo].descricao
    situacao = SEM_CODIGO[motivo]
    assert situacao.status == status


# --------------------------------------------------------------------------------- emissão
def test_emissao_201_devolve_nfse_valida_no_xsd(montar, validadores) -> None:
    with montar() as bancada:
        corpo = _emitir(bancada)
        assert corpo["tipoAmbiente"] == 2
        assert corpo["versaoAplicativo"] == _VERSAO_APLICATIVO
        assert corpo["dataHoraProcessamento"] == formatar_instante(_AGORA)
        assert corpo["idDps"] == _id_dps()
        assert corpo["alertas"] == []
        chave = Chave.parse(f"NFS{corpo['chaveAcesso']}", Leiaute.V1_01)
        assert chave.dv_verificado
        validadores.validar(codec.decodificar(corpo["nfseXmlGZipB64"]))
        models.NFSePostResponseSucesso.model_validate(corpo)


def test_emissao_persiste_nsu_e_sobrevive_ao_reabrir_o_banco(
    montar, validadores
) -> None:
    with montar() as primeira:
        corpo = _emitir(primeira)
        assert primeira.sequencia.nsu_atual(_INSCRICAO) == 1
    with montar() as segunda:
        nfse = segunda.cliente.get(f"{_BASE}/nfse/{corpo['chaveAcesso']}")
        assert nfse.status_code == 200
        assert nfse.json()["chaveAcesso"] == corpo["chaveAcesso"]
        validadores.validar(codec.decodificar(nfse.json()["nfseXmlGZipB64"]))
        dps = segunda.cliente.get(f"{_BASE}/dps/{corpo['idDps']}")
        assert dps.status_code == 200
        assert dps.json()["chaveAcesso"] == corpo["chaveAcesso"]
        head = segunda.cliente.head(f"{_BASE}/dps/{corpo['idDps']}")
        assert head.status_code == 200
        assert head.content == b""


@pytest.mark.parametrize("base", [_BASE, _BASE_ALTERNATIVA])
def test_router_responde_nas_duas_bases(montar, base: str) -> None:
    with montar() as bancada:
        corpo = _emitir(bancada, base=base)
        assert corpo["chaveAcesso"]
        assert (
            bancada.cliente.get(f"{base}/nfse/{corpo['chaveAcesso']}").status_code
            == 200
        )


@pytest.mark.parametrize(
    ("cenario", "codigo", "status"),
    [
        ("tpAmb=1", "E0006", 400),
        ("payload invalido", "E1225", 400),
        ("xml malformado", "E1226", 400),
        ("sem assinatura", "E0717", 400),
    ],
)
def test_emissao_rejeita_antes_de_persistir(
    montar, emissor, cenario: str, codigo: str, status: int
) -> None:
    payloads = {
        "tpAmb=1": codec.codificar(_assinar_com_emissor(_dps(tp_amb="1"), emissor)),
        "payload invalido": "isto-nao-e-base64",
        "xml malformado": codec.codificar("<DPS"),
        "sem assinatura": codec.codificar(_dps()),
    }
    with montar() as bancada:
        resposta = bancada.cliente.post(
            f"{_BASE}/nfse", json={"dpsXmlGZipB64": payloads[cenario]}
        )
        _conferir_rejeicao(resposta, status, codigo)
        assert resposta.json()["dataHoraProcessamento"] == formatar_instante(_AGORA)
        assert bancada.sequencia.nsu_atual(_INSCRICAO) == 0


def test_emissao_rejeita_dps_fora_do_xsd(montar) -> None:
    with montar() as bancada:
        resposta = bancada.cliente.post(
            f"{_BASE}/nfse",
            json={
                "dpsXmlGZipB64": codec.codificar(_dps().replace("<serie>1</serie>", ""))
            },
        )
        _conferir_rejeicao(resposta, 400, "E1235")


def test_emissao_rejeita_assinatura_adulterada(montar, emissor) -> None:
    assinada = _assinar_com_emissor(_dps(), emissor)
    adulterada = assinada.replace("<serie>1</serie>", "<serie>2</serie>", 1)
    with montar() as bancada:
        resposta = bancada.cliente.post(
            f"{_BASE}/nfse", json={"dpsXmlGZipB64": codec.codificar(adulterada)}
        )
        _conferir_rejeicao(resposta, 400, "E0714")


def test_reemissao_da_mesma_dps_responde_E0014_sem_novo_nsu(montar, emissor) -> None:
    payload = codec.codificar(_assinar_com_emissor(_dps(), emissor))
    with montar() as bancada:
        _emitir(bancada)
        resposta = bancada.cliente.post(
            f"{_BASE}/nfse", json={"dpsXmlGZipB64": payload}
        )
        _conferir_rejeicao(resposta, 400, "E0014")
        assert bancada.sequencia.nsu_atual(_INSCRICAO) == 1


def test_emissao_sem_certificado_devolve_E1209(montar) -> None:
    with montar(certificado=None) as bancada:
        resposta = bancada.cliente.post(
            f"{_BASE}/nfse", json={"dpsXmlGZipB64": codec.codificar(_dps())}
        )
        _conferir_rejeicao(resposta, 403, "E1209")


@pytest.mark.parametrize(
    ("dps", "versao", "leiaute"),
    [
        (_dps_102(), "1.02", Leiaute.V1_02),
        (_dps(), "1.01", Leiaute.V1_01),
        (_dps(versao="1.00"), "1.00", Leiaute.V1_01),
    ],
)
def test_emissao_valida_cruzado_so_no_pacote_da_versao(
    montar, validadores, dps: str, versao: str, leiaute: Leiaute
) -> None:
    """201 na versão da DPS; o XML só valida no pacote dela (o outro rejeita o `@versao`).

    ``ValidadoresXml`` escolhe o pacote pelo ``@versao`` da raiz; forçar o literal da outra
    versão é a única alça que o loader expõe para provar a rejeição cruzada sem duplicar o
    carregamento dos XSDs.
    """
    outra = "1.01" if versao == "1.02" else "1.02"
    with montar() as bancada:
        corpo = _emitir(bancada, dps)
        assert corpo["idDps"] == _id_dps()
        assert corpo["versaoAplicativo"] == _VERSAO_APLICATIVO
        assert len(corpo["chaveAcesso"]) == 50
        chave = Chave.parse(f"NFS{corpo['chaveAcesso']}", leiaute)
        assert chave.dv_verificado
        if versao == "1.02":
            assert chave.corpo[40:45] == "00001"
        xml = codec.decodificar(corpo["nfseXmlGZipB64"])
        assert f'versao="{versao}"' in xml[:200]
        if versao == "1.02":
            assert "<IBSCBS><valores><trib><CST>000</CST>" in xml
        validadores.validar(xml)
        with pytest.raises(SchemaInvalido):
            validadores.validar(
                xml.replace(f'versao="{versao}"', f'versao="{outra}"', 1)
            )
        models.NFSePostResponseSucesso.model_validate(corpo)


def test_emissao_102_persiste_versao_e_sobrevive_ao_reabrir(
    montar, validadores
) -> None:
    """A coluna ``versao`` guarda o literal ``1.02`` e sobrevive a reabrir o SQLite."""
    with montar() as primeira:
        corpo = _emitir(primeira, _dps_102())
        registro = primeira.dps.por_id(IdDps.parse(corpo["idDps"], Leiaute.V1_02))
        assert registro is not None
        assert registro.versao == "1.02"
    with montar() as segunda:
        nfse = segunda.cliente.get(f"{_BASE}/nfse/{corpo['chaveAcesso']}")
        assert nfse.status_code == 200
        xml = codec.decodificar(nfse.json()["nfseXmlGZipB64"])
        assert xml.startswith(f'<NFSe xmlns="{_NAMESPACE}" versao="1.02">')
        validadores.validar(xml)
        dps = segunda.cliente.get(f"{_BASE}/dps/{corpo['idDps']}")
        assert dps.status_code == 200
        registro = segunda.dps.por_id(IdDps.parse(corpo["idDps"], Leiaute.V1_02))
        assert registro is not None
        assert registro.versao == "1.02"
        assert registro.xml.lstrip().startswith("<DPS")
        assert 'versao="1.02"' in registro.xml
        assert registro.chave is not None
        assert registro.chave.valor == f"NFS{corpo['chaveAcesso']}"


def test_emissao_102_com_cnpj_alfanumerico_devolve_400_sem_escrever(montar) -> None:
    """CNPJ tipo C: o DV alfanumérico não tem regra escrita, então a emissão rejeita (AD-3).

    O certificado sintético de `certs/generate.py` só carrega CNPJ numérico e o assinante tem de
    ser o prestador, então a DPS vai sem assinatura sob `aceita_dps_sem_assinatura` — o gate do
    assinante sai do caminho e o CNPJ alfanumérico chega ao cálculo do DV.
    """
    with montar(aceita_dps_sem_assinatura=True) as bancada:
        resposta = bancada.cliente.post(
            f"{_BASE}/nfse",
            json={"dpsXmlGZipB64": codec.codificar(_dps_102(cnpj=_CNPJ_ALFANUMERICO))},
        )
        _conferir_sem_codigo(resposta, 400, MotivoSemCodigo.EMISSAO_INVALIDA)
        assert "mapeamento alfanumérico" in _mensagem(resposta.json())["complemento"]
        assert bancada.conexao.execute("SELECT COUNT(*) FROM nfse").fetchone()[0] == 0
        assert bancada.conexao.execute("SELECT COUNT(*) FROM dps").fetchone()[0] == 0


def test_emissao_com_cnpj_alfanumerico_devolve_400_sem_codigo() -> None:
    base = BaseResposta(
        contexto=ContextoErro.EMISSAO,
        versao_aplicativo=_VERSAO_APLICATIVO,
        agora=_AGORA,
    )
    resposta = sefin._erro_de_emissao(
        LacunaMapeamentoAlfanumerico("1122233300018A"), base
    )
    assert resposta.status == 400
    mensagem = _mensagem(resposta.corpo)
    assert "codigo" not in mensagem
    situacao = SEM_CODIGO[MotivoSemCodigo.EMISSAO_INVALIDA]
    assert mensagem["descricao"] == situacao.descricao
    assert "mapeamento alfanumérico" in mensagem["complemento"]


# --------------------------------------------------------------------------------- consultas
def test_consultar_nfse_200_entrega_o_xml_persistido(montar, validadores) -> None:
    with montar() as bancada:
        emitida = _emitir(bancada)
        resposta = bancada.cliente.get(f"{_BASE}/nfse/{emitida['chaveAcesso']}")
        assert resposta.status_code == 200
        corpo = resposta.json()
        assert corpo["chaveAcesso"] == emitida["chaveAcesso"]
        assert corpo["tipoAmbiente"] == 2
        assert corpo["dataHoraProcessamento"] == formatar_instante(_AGORA)
        validadores.validar(codec.decodificar(corpo["nfseXmlGZipB64"]))
        models.NFSeGetResponseSucesso.model_validate(corpo)


def test_consultar_nfse_chave_fora_do_padrao_400(montar) -> None:
    with montar() as bancada:
        resposta = bancada.cliente.get(f"{_BASE}/nfse/123")
        _conferir_sem_codigo(resposta, 400, MotivoSemCodigo.CHAVE_FORA_DO_PADRAO)


def test_consultar_nfse_dv_divergente_404(montar) -> None:
    with montar() as bancada:
        resposta = bancada.cliente.get(f"{_BASE}/nfse/{_chave_divergente()}")
        _conferir_sem_codigo(resposta, 404, MotivoSemCodigo.CHAVE_NAO_ENCONTRADA)


def test_consultar_nfse_inexistente_404(montar) -> None:
    with montar() as bancada:
        resposta = bancada.cliente.get(f"{_BASE}/nfse/{_chave_valida(900)}")
        _conferir_sem_codigo(resposta, 404, MotivoSemCodigo.CHAVE_NAO_ENCONTRADA)


def test_consultar_nfse_de_terceiro_403(montar, terceiro) -> None:
    with montar(certificado=terceiro) as bancada:
        emitida = _emitir(bancada)
        resposta = bancada.cliente.get(f"{_BASE}/nfse/{emitida['chaveAcesso']}")
        _conferir_sem_codigo(resposta, 403, MotivoSemCodigo.CONSULTA_NAO_PERMITIDA)


def test_consultar_nfse_sem_certificado_401_E1209(montar) -> None:
    with montar(certificado=None) as bancada:
        resposta = bancada.cliente.get(f"{_BASE}/nfse/{_chave_valida(900)}")
        _conferir_rejeicao(resposta, 401, "E1209")


def test_consultar_dps_200_404_e_id_invalido(montar) -> None:
    with montar() as bancada:
        emitida = _emitir(bancada)
        resposta = bancada.cliente.get(f"{_BASE}/dps/{emitida['idDps']}")
        assert resposta.status_code == 200
        corpo = resposta.json()
        assert corpo["idDps"] == emitida["idDps"]
        assert corpo["chaveAcesso"] == emitida["chaveAcesso"]
        models.DpsGetResponse.model_validate(corpo)
        inexistente = bancada.cliente.get(f"{_BASE}/dps/{_id_dps('999')}")
        _conferir_sem_codigo(inexistente, 404, MotivoSemCodigo.DPS_NAO_GERADA)
        invalido = bancada.cliente.get(f"{_BASE}/dps/XYZ")
        _conferir_sem_codigo(invalido, 400, MotivoSemCodigo.ID_DPS_INVALIDO)


def test_verificar_dps_head_nao_tem_corpo(montar) -> None:
    with montar() as bancada:
        emitida = _emitir(bancada)
        encontrada = bancada.cliente.head(f"{_BASE}/dps/{emitida['idDps']}")
        assert encontrada.status_code == 200
        assert encontrada.content == b""
        ausente = bancada.cliente.head(f"{_BASE}/dps/{_id_dps('999')}")
        assert ausente.status_code == 404
        assert ausente.content == b""


def test_consultar_dps_de_terceiro_404(montar, terceiro) -> None:
    with montar(certificado=terceiro) as bancada:
        emitida = _emitir(bancada)
        resposta = bancada.cliente.get(f"{_BASE}/dps/{emitida['idDps']}")
        _conferir_sem_codigo(resposta, 404, MotivoSemCodigo.DPS_NAO_GERADA)


# ---------------------------------------------------------------------------------- eventos
def _post_evento(
    bancada: Bancada, chave: str, pedido: str, *, base: str = _BASE
) -> httpx.Response:
    return bancada.cliente.post(
        f"{base}/nfse/{chave}/eventos",
        json={"pedidoRegistroEventoXmlGZipB64": codec.codificar(pedido)},
    )


def test_registrar_e_consultar_evento(montar, emissor, validadores) -> None:
    with montar() as bancada:
        emitida = _emitir(bancada)
        chave = emitida["chaveAcesso"]
        assinado = _assinar_com_emissor(_pedido(chave), emissor, _CONFIG_PEDIDO)
        resposta = _post_evento(bancada, chave, assinado)
        assert resposta.status_code == 201, resposta.text
        corpo = resposta.json()
        assert corpo["tipoAmbiente"] == 2
        evento_xml = codec.decodificar(corpo["eventoXmlGZipB64"])
        validadores.validar(evento_xml)
        models.EventosPostResponseSucesso.model_validate(corpo)
        consulta = bancada.cliente.get(
            f"{_BASE}/nfse/{chave}/eventos/{_TIPO_EVENTO_CANCELAMENTO}/1"
        )
        assert consulta.status_code == 200, consulta.text
        assert codec.decodificar(consulta.json()["eventoXmlGZipB64"]) == evento_xml


def test_consultar_evento_inexistente_e_tipo_invalido(montar) -> None:
    with montar() as bancada:
        emitida = _emitir(bancada)
        chave = emitida["chaveAcesso"]
        inexistente = bancada.cliente.get(
            f"{_BASE}/nfse/{chave}/eventos/{_TIPO_EVENTO_CANCELAMENTO}/9"
        )
        _conferir_sem_codigo(inexistente, 404, MotivoSemCodigo.EVENTO_NAO_ENCONTRADO)
        invalido = bancada.cliente.get(f"{_BASE}/nfse/{chave}/eventos/111111/1")
        assert invalido.status_code == 422


def test_evento_sem_certificado_devolve_E1209(montar, emissor) -> None:
    with montar(certificado=None) as bancada:
        resposta = _post_evento(
            bancada, _chave_valida(900), _pedido(_chave_valida(900))
        )
        _conferir_rejeicao(resposta, 401, "E1209")
        consulta = bancada.cliente.get(
            f"{_BASE}/nfse/{_chave_valida(900)}/eventos/101101/1"
        )
        _conferir_rejeicao(consulta, 401, "E1209")


def test_evento_de_terceiro_401(montar, terceiro, emissor) -> None:
    with montar(certificado=terceiro) as bancada:
        emitida = _emitir(bancada)
        chave = emitida["chaveAcesso"]
        assinado = _assinar_com_emissor(_pedido(chave), emissor, _CONFIG_PEDIDO)
        resposta = _post_evento(bancada, chave, assinado)
        _conferir_sem_codigo(resposta, 401, MotivoSemCodigo.SEM_PERMISSAO_EVENTOS)
        consulta = bancada.cliente.get(
            f"{_BASE}/nfse/{chave}/eventos/{_TIPO_EVENTO_CANCELAMENTO}/1"
        )
        _conferir_sem_codigo(consulta, 401, MotivoSemCodigo.SEM_PERMISSAO_EVENTOS)


def test_evento_nfse_inexistente_devolve_E1831(montar, emissor) -> None:
    chave = _chave_valida(900)
    with montar() as bancada:
        assinado = _assinar_com_emissor(_pedido(chave), emissor, _CONFIG_PEDIDO)
        _conferir_rejeicao(_post_evento(bancada, chave, assinado), 400, "E1831")


def test_evento_autor_diferente_do_certificado_devolve_E0812(montar, emissor) -> None:
    with montar() as bancada:
        chave = _emitir(bancada)["chaveAcesso"]
        pedido = _pedido(chave, autor=_CNPJ_TERCEIRO)
        assinado = _assinar_com_emissor(pedido, emissor, _CONFIG_PEDIDO)
        _conferir_rejeicao(_post_evento(bancada, chave, assinado), 401, "E0812")


def test_evento_assinatura_adulterada_devolve_E0714(montar, emissor) -> None:
    with montar() as bancada:
        chave = _emitir(bancada)["chaveAcesso"]
        assinado = _assinar_com_emissor(_pedido(chave), emissor, _CONFIG_PEDIDO)
        adulterado = assinado.replace("<cMotivo>1</cMotivo>", "<cMotivo>2</cMotivo>", 1)
        _conferir_rejeicao(_post_evento(bancada, chave, adulterado), 400, "E0714")


def test_evento_chave_divergente_na_rota_devolve_400(montar, emissor) -> None:
    chave = _chave_divergente()
    with montar() as bancada:
        assinado = _assinar_com_emissor(_pedido(chave), emissor, _CONFIG_PEDIDO)
        _conferir_sem_codigo(
            _post_evento(bancada, chave, assinado),
            400,
            MotivoSemCodigo.CHAVE_FORA_DO_PADRAO,
        )


def test_evento_pedido_fora_da_rota_422(montar, emissor) -> None:
    with montar() as bancada:
        chave = _emitir(bancada)["chaveAcesso"]
        outra = _chave_valida(900)
        assinado = _assinar_com_emissor(_pedido(outra), emissor, _CONFIG_PEDIDO)
        _conferir_sem_codigo(
            _post_evento(bancada, chave, assinado),
            422,
            MotivoSemCodigo.REGRA_DE_NEGOCIO_EVENTO,
        )


def test_consultar_evento_chave_fora_do_padrao_422(montar) -> None:
    with montar() as bancada:
        resposta = bancada.cliente.get(
            f"{_BASE}/nfse/123/eventos/{_TIPO_EVENTO_CANCELAMENTO}/1"
        )
        _conferir_sem_codigo(resposta, 422, MotivoSemCodigo.REGRA_DE_NEGOCIO_EVENTO)


def test_evento_prazo_de_cancelamento_expirado_E0822(montar, emissor) -> None:
    with montar() as bancada:
        chave = _emitir(bancada)["chaveAcesso"]
    with montar(
        agora=_AGORA + timedelta(days=2),
        parametrizacao=replace(
            _parametrizacao_padrao(), prazo_cancelamento=timedelta(days=1)
        ),
    ) as bancada:
        assinado = _assinar_com_emissor(_pedido(chave), emissor, _CONFIG_PEDIDO)
        _conferir_rejeicao(_post_evento(bancada, chave, assinado), 400, "E0822")


def test_evento_valor_acima_do_limite_E0823(montar, emissor) -> None:
    with montar() as bancada:
        chave = _emitir(bancada)["chaveAcesso"]
    with montar(
        parametrizacao=replace(
            _parametrizacao_padrao(), limite_valor_cancelamento=Decimal("10.00")
        )
    ) as bancada:
        assinado = _assinar_com_emissor(_pedido(chave), emissor, _CONFIG_PEDIDO)
        _conferir_rejeicao(_post_evento(bancada, chave, assinado), 400, "E0823")


# ------------------------------------------------------------------------------- eventos 1.02
def test_registrar_evento_102_101101_valida_so_no_pacote_102(
    montar, emissor, validadores
) -> None:
    """Pedido e evento herdam o ``@versao`` 1.02; o XML só valida no pacote 1.02.

    Forçar o literal 1.01 na raiz do evento é a alça do loader para provar a rejeição cruzada
    (o mesmo padrão de ``test_emissao_valida_cruzado_so_no_pacote_da_versao``).
    """
    with montar() as bancada:
        chave = _emitir(bancada, _dps_102())["chaveAcesso"]
        assinado = _assinar_com_emissor(
            _pedido(chave, versao="1.02"), emissor, _CONFIG_PEDIDO
        )
        resposta = _post_evento(bancada, chave, assinado)
        assert resposta.status_code == 201, resposta.text
        corpo = resposta.json()
        evento_xml = codec.decodificar(corpo["eventoXmlGZipB64"])
        assert 'versao="1.02"' in evento_xml[:200]
        validadores.validar(evento_xml)
        with pytest.raises(SchemaInvalido):
            validadores.validar(evento_xml.replace('versao="1.02"', 'versao="1.01"', 1))
        models.EventosPostResponseSucesso.model_validate(corpo)
        consulta = bancada.cliente.get(
            f"{_BASE}/nfse/{chave}/eventos/{_TIPO_EVENTO_CANCELAMENTO}/1"
        )
        assert consulta.status_code == 200, consulta.text
        assert codec.decodificar(consulta.json()["eventoXmlGZipB64"]) == evento_xml


def test_registrar_evento_102_105102_com_chSubstituta_alfanumerica(
    montar, emissor, validadores
) -> None:
    """``chSubstda`` só com letras: forma aceita, DV não forjado (AD-3)."""
    with montar() as bancada:
        chave = _emitir(bancada, _dps_102())["chaveAcesso"]
        pedido = _pedido(
            chave,
            codigo=_TIPO_EVENTO_SUBSTITUICAO,
            versao="1.02",
            substituta=_CHAVE_ALFANUMERICA_102,
        )
        assinado = _assinar_com_emissor(pedido, emissor, _CONFIG_PEDIDO)
        resposta = _post_evento(bancada, chave, assinado)
        assert resposta.status_code == 201, resposta.text
        corpo = resposta.json()
        evento_xml = codec.decodificar(corpo["eventoXmlGZipB64"])
        assert 'versao="1.02"' in evento_xml[:200]
        assert f"<chSubstituta>{_CHAVE_ALFANUMERICA_102}</chSubstituta>" in evento_xml
        validadores.validar(evento_xml)
        models.EventosPostResponseSucesso.model_validate(corpo)


def test_evento_102_chNFSe_com_letras_devolve_E1831(montar, emissor) -> None:
    """Forma 1.02 aceita na rota, mas a referência inexistente nunca vira aceitação (AD-3/AD-4)."""
    with montar() as bancada:
        pedido = _pedido(_CHAVE_ALFANUMERICA_102, versao="1.02")
        assinado = _assinar_com_emissor(pedido, emissor, _CONFIG_PEDIDO)
        resposta = _post_evento(bancada, _CHAVE_ALFANUMERICA_102, assinado)
        _conferir_rejeicao(resposta, 400, "E1831")
        assert bancada.conexao.execute("SELECT COUNT(*) FROM evento").fetchone()[0] == 0


def test_evento_102_sobrevive_ao_reabrir_o_banco(montar, emissor, validadores) -> None:
    """A consulta reabre o SQLite e devolve o mesmo evento 1.02, com a versão preservada."""
    with montar() as primeira:
        chave = _emitir(primeira, _dps_102())["chaveAcesso"]
        assinado = _assinar_com_emissor(
            _pedido(chave, versao="1.02"), emissor, _CONFIG_PEDIDO
        )
        resposta = _post_evento(primeira, chave, assinado)
        assert resposta.status_code == 201, resposta.text
        evento_xml = codec.decodificar(resposta.json()["eventoXmlGZipB64"])
    with montar() as segunda:
        consulta = segunda.cliente.get(
            f"{_BASE}/nfse/{chave}/eventos/{_TIPO_EVENTO_CANCELAMENTO}/1"
        )
        assert consulta.status_code == 200, consulta.text
        reaberto = codec.decodificar(consulta.json()["eventoXmlGZipB64"])
        assert reaberto == evento_xml
        assert 'versao="1.02"' in reaberto[:200]
        validadores.validar(reaberto)
