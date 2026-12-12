"""Testes de integração do router de parametrização (`api/parametrizacao.py`).

Diferente dos routers Sefin/ADN, estas rotas não têm `E####` nem certificado: o contrato declara
200/400/404 e um `ResultadoConsulta*` com `mensagem`. A bancada é mínima de propósito — o
dataset real (`data/parametrizacao.json`) carregado **uma vez** pelo loader do composition root e
injetado no router. Cada corpo é validado pelo schema pydantic do contrato (`extra="forbid"`),
o que confere o casing literal e a ausência de chave inventada.

Cobre os seis endpoints, as vigências (alíquota 2024 × 2026, regime encerrado, retenções do
artigo 6º, benefício encerrado), os 400 de forma (`codigoMunicipio`/`competência`/
`numeroBeneficio`) e os 404 «município/serviço/benefício sem parametrização», além de o router
ser read-only (POST → 405).
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from nfse_sandbox.api import models, parametrizacao

pytestmark = pytest.mark.integration

_BASE = "/parametrizacao"
_MUNICIPIO = "3550308"
_MUNICIPIO_REJEICAO = "2507507"
_MUNICIPIO_NAO_ADERENTE = "5300108"
_MUNICIPIO_SEM_PARAMETRIZACAO = "3304557"
_BENEFICIO_ISENCAO = "35503080100001"
_BENEFICIO_ALIQUOTA = "35503080400001"
_BENEFICIO_ENCERRADO = "35503080400002"
_COMPETENCIA_2026 = "2026-01-15"
_COMPETENCIA_2024 = "2024-06-01"


# ------------------------------------------------------------------------------ composição
@pytest.fixture(scope="module")
def parametrizacoes() -> parametrizacao.Parametrizacoes:
    return parametrizacao.carregar_parametrizacao()


@pytest.fixture(scope="module")
def cliente(parametrizacoes: parametrizacao.Parametrizacoes) -> Iterator[TestClient]:
    app = FastAPI()
    app.include_router(
        parametrizacao.criar_router(
            parametrizacao.DependenciasParametrizacao(parametrizacoes)
        )
    )
    with TestClient(app) as http:
        yield http


# --------------------------------------------------------------------------------- helpers
def _validar(modelo: type[BaseModel], resposta: httpx.Response) -> dict[str, Any]:
    assert resposta.status_code == 200, resposta.text
    corpo: dict[str, Any] = resposta.json()
    modelo.model_validate(corpo)
    return corpo


def _recusar(
    modelo: type[BaseModel], resposta: httpx.Response, status: int
) -> dict[str, Any]:
    assert resposta.status_code == status, resposta.text
    corpo: dict[str, Any] = resposta.json()
    modelo.model_validate(corpo)
    assert set(corpo) == {"mensagem"}, corpo
    assert corpo["mensagem"]
    return corpo


# ----------------------------------------------------------------------------------- carga
def test_carga_indexa_os_tres_municipios_e_o_cenario_das_regras(
    parametrizacoes: parametrizacao.Parametrizacoes,
) -> None:
    assert set(parametrizacoes.por_municipio) == {
        _MUNICIPIO,
        _MUNICIPIO_REJEICAO,
        _MUNICIPIO_NAO_ADERENTE,
    }
    feliz = parametrizacoes.obter(_MUNICIPIO)
    assert feliz is not None
    assert feliz.cenario.prazo_cancelamento_dias == 30
    assert feliz.cenario.limite_valor_cancelamento == Decimal("100000.00")
    assert feliz.convenio.aderente_ambiente_nacional == 1
    nao_aderente = parametrizacoes.obter(_MUNICIPIO_NAO_ADERENTE)
    assert nao_aderente is not None
    assert nao_aderente.cenario.prazo_cancelamento_dias is None
    assert parametrizacoes.obter(_MUNICIPIO_SEM_PARAMETRIZACAO) is None


# -------------------------------------------------------------------------------- convenio
def test_convenio_devolve_os_seis_campos_com_o_casing_do_contrato(
    cliente: TestClient,
) -> None:
    corpo = _validar(
        models.ResultadoConsultaConfiguracoesConvenio,
        cliente.get(f"{_BASE}/{_MUNICIPIO}/convenio"),
    )
    assert corpo == {
        "parametrosConvenio": {
            "tipoConvenioDeserializationSetter": 1,
            "aderenteAmbienteNacional": 1,
            "aderenteEmissorNacional": 1,
            "situacaoEmissaoPadraoContribuintesRFB": 1,
            "aderenteMAN": 1,
            "permiteAproveitametoDeCreditos": False,
        }
    }


def test_convenio_omite_o_campo_nulo_do_municipio_nao_aderente(
    cliente: TestClient,
) -> None:
    corpo = _validar(
        models.ResultadoConsultaConfiguracoesConvenio,
        cliente.get(f"{_BASE}/{_MUNICIPIO_NAO_ADERENTE}/convenio"),
    )
    assert corpo["parametrosConvenio"] == {
        "tipoConvenioDeserializationSetter": 2,
        "aderenteAmbienteNacional": 0,
        "aderenteEmissorNacional": 0,
        "situacaoEmissaoPadraoContribuintesRFB": 0,
        "aderenteMAN": 0,
    }


def test_convenio_404_para_municipio_sem_parametrizacao(cliente: TestClient) -> None:
    _recusar(
        models.ResultadoConsultaConfiguracoesConvenio,
        cliente.get(f"{_BASE}/{_MUNICIPIO_SEM_PARAMETRIZACAO}/convenio"),
        404,
    )


def test_convenio_400_para_codigo_ibge_fora_de_sete_digitos(
    cliente: TestClient,
) -> None:
    _recusar(
        models.ResultadoConsultaConfiguracoesConvenio,
        cliente.get(f"{_BASE}/355030/convenio"),
        400,
    )


# --------------------------------------------------------------------------------- aliquota
def test_aliquota_vigente_na_competencia_de_2026(cliente: TestClient) -> None:
    corpo = _validar(
        models.ResultadoConsultaAliquotas,
        cliente.get(f"{_BASE}/{_MUNICIPIO}/010101/{_COMPETENCIA_2026}/aliquota"),
    )
    assert corpo == {
        "aliquotas": {
            "010101": [
                {
                    "Incidencia": (
                        "ISSQN devido no município do estabelecimento do prestador"
                    ),
                    "Aliq": 5.0,
                    "DtIni": "2025-01-01T00:00:00-03:00",
                }
            ]
        }
    }


def test_aliquota_de_2026_nao_devolve_a_vigencia_encerrada_em_2024(
    cliente: TestClient,
) -> None:
    corpo = _validar(
        models.ResultadoConsultaAliquotas,
        cliente.get(f"{_BASE}/{_MUNICIPIO}/010101/{_COMPETENCIA_2024}/aliquota"),
    )
    assert corpo["aliquotas"]["010101"] == [
        {
            "Incidencia": "ISSQN devido no município do estabelecimento do prestador",
            "Aliq": 4.5,
            "DtIni": "2024-01-01T00:00:00-03:00",
            "DtFim": "2024-12-31T23:59:59-03:00",
        }
    ]


@pytest.mark.parametrize(
    "competencia",
    ["2026-01-15", "2026-01-15T10:00:00-03:00", "2026-01-15T10:00Z"],
)
def test_aliquota_aceita_data_simples_e_date_time(
    cliente: TestClient, competencia: str
) -> None:
    _validar(
        models.ResultadoConsultaAliquotas,
        cliente.get(f"{_BASE}/{_MUNICIPIO}/010101/{competencia}/aliquota"),
    )


def test_aliquota_400_para_competencia_invalida(cliente: TestClient) -> None:
    for competencia in ("2026-13-01", "2026-02-30", "2026-12"):
        _recusar(
            models.ResultadoConsultaAliquotas,
            cliente.get(f"{_BASE}/{_MUNICIPIO}/010101/{competencia}/aliquota"),
            400,
        )


def test_aliquota_404_para_servico_sem_vigencia(cliente: TestClient) -> None:
    _recusar(
        models.ResultadoConsultaAliquotas,
        cliente.get(f"{_BASE}/{_MUNICIPIO}/999999/{_COMPETENCIA_2026}/aliquota"),
        404,
    )


# ------------------------------------------------------------------------ historicoaliquotas
def test_historico_devolve_as_duas_vigencias_em_ordem(cliente: TestClient) -> None:
    corpo = _validar(
        models.ResultadoConsultaAliquotas,
        cliente.get(f"{_BASE}/{_MUNICIPIO}/010101/historicoaliquotas"),
    )
    historico = corpo["aliquotas"]["010101"]
    assert [(item["Aliq"], item["DtIni"]) for item in historico] == [
        (4.5, "2024-01-01T00:00:00-03:00"),
        (5.0, "2025-01-01T00:00:00-03:00"),
    ]
    assert historico[0]["DtFim"] == "2024-12-31T23:59:59-03:00"
    assert "DtFim" not in historico[1]


def test_historico_404_para_servico_sem_parametrizacao(cliente: TestClient) -> None:
    _recusar(
        models.ResultadoConsultaAliquotas,
        cliente.get(f"{_BASE}/{_MUNICIPIO}/999999/historicoaliquotas"),
        404,
    )


# ------------------------------------------------------------------------ regimes_especiais
def test_regimes_especiais_vigentes_agrupados_por_regime(cliente: TestClient) -> None:
    corpo = _validar(
        models.ResultadoConsultaRegimesEspeciais,
        cliente.get(
            f"{_BASE}/{_MUNICIPIO}/010101/{_COMPETENCIA_2026}/regimes_especiais"
        ),
    )
    assert corpo == {
        "regimesEspeciais": {
            "010101": {
                "5": [
                    {
                        "situacao": 1,
                        "dataInicio": "2025-01-01T00:00:00-03:00",
                        "observacoes": (
                            "Regime parametrizado pelo município para o serviço 010101"
                        ),
                    }
                ]
            }
        }
    }


def test_regimes_especiais_de_2024_alcancam_o_regime_encerrado(
    cliente: TestClient,
) -> None:
    corpo = _validar(
        models.ResultadoConsultaRegimesEspeciais,
        cliente.get(
            f"{_BASE}/{_MUNICIPIO}/170101/{_COMPETENCIA_2024}/regimes_especiais"
        ),
    )
    vigencia = corpo["regimesEspeciais"]["170101"]["1"][0]
    assert vigencia["dataInicio"] == "2024-01-01T00:00:00-03:00"
    assert vigencia["dataFim"] == "2024-12-31T23:59:59-03:00"


def test_regimes_especiais_404_fora_da_vigencia(cliente: TestClient) -> None:
    _recusar(
        models.ResultadoConsultaRegimesEspeciais,
        cliente.get(
            f"{_BASE}/{_MUNICIPIO}/170101/{_COMPETENCIA_2026}/regimes_especiais"
        ),
        404,
    )


# --------------------------------------------------------------------------------- retencoes
def test_retencoes_na_competencia_filtram_historico_e_servicos(
    cliente: TestClient,
) -> None:
    corpo = _validar(
        models.ResultadoConsultaRetencoes,
        cliente.get(f"{_BASE}/{_MUNICIPIO}/{_COMPETENCIA_2026}/retencoes"),
    )
    retencoes = corpo["retencoes"]
    assert retencoes["artigoSexto"] == {
        "habilitado": True,
        "historico": [{"dataInicioVigencia": "2025-01-01T00:00:00-03:00"}],
    }
    municipais = retencoes["retencoesMunicipais"]
    assert [item["tiposRetencao"] for item in municipais] == [[2], [3]]
    assert [item["servicos"][0]["codigoCompleto"] for item in municipais] == [
        "070101",
        "200101",
    ]


def test_retencoes_de_2024_nao_trazem_a_norma_de_2025(cliente: TestClient) -> None:
    corpo = _validar(
        models.ResultadoConsultaRetencoes,
        cliente.get(f"{_BASE}/{_MUNICIPIO}/{_COMPETENCIA_2024}/retencoes"),
    )
    retencoes = corpo["retencoes"]
    assert retencoes["artigoSexto"]["historico"] == [
        {
            "dataInicioVigencia": "2024-01-01T00:00:00-03:00",
            "dataFimVigencia": "2024-12-31T23:59:59-03:00",
        }
    ]
    assert retencoes["retencoesMunicipais"] == []


def test_retencoes_do_municipio_sem_aderencia_respondem_vazio(
    cliente: TestClient,
) -> None:
    corpo = _validar(
        models.ResultadoConsultaRetencoes,
        cliente.get(f"{_BASE}/{_MUNICIPIO_NAO_ADERENTE}/{_COMPETENCIA_2026}/retencoes"),
    )
    assert corpo["retencoes"] == {
        "artigoSexto": {"habilitado": False, "historico": []},
        "retencoesMunicipais": [],
    }


def test_retencoes_404_para_municipio_sem_parametrizacao(
    cliente: TestClient,
) -> None:
    _recusar(
        models.ResultadoConsultaRetencoes,
        cliente.get(
            f"{_BASE}/{_MUNICIPIO_SEM_PARAMETRIZACAO}/{_COMPETENCIA_2026}/retencoes"
        ),
        404,
    )


# --------------------------------------------------------------------------------- beneficio
def test_beneficio_de_isencao_omite_reducao_de_base(cliente: TestClient) -> None:
    corpo = _validar(
        models.ResultadoConsultaBeneficio,
        cliente.get(
            f"{_BASE}/{_MUNICIPIO}/{_BENEFICIO_ISENCAO}/{_COMPETENCIA_2026}/beneficio"
        ),
    )
    beneficio = corpo["beneficio"]
    assert beneficio["codigoBeneficio"] == _BENEFICIO_ISENCAO
    assert beneficio["tipoBeneficio"] == 1
    assert beneficio["restritoAoMunicipio"] is True
    assert "tipoReducaoBC" not in beneficio
    assert "reducaoPercentualBC" not in beneficio
    assert "aliquotaDiferenciada" not in beneficio
    assert beneficio["servicos"] == [
        {
            "codigoServico": "010101",
            "dataInicioVigencia": "2025-01-01T00:00:00-03:00",
        }
    ]


def test_beneficio_de_aliquota_diferenciada_converte_para_float(
    cliente: TestClient,
) -> None:
    corpo = _validar(
        models.ResultadoConsultaBeneficio,
        cliente.get(
            f"{_BASE}/{_MUNICIPIO}/{_BENEFICIO_ALIQUOTA}/{_COMPETENCIA_2026}/beneficio"
        ),
    )
    beneficio = corpo["beneficio"]
    assert beneficio["tipoBeneficio"] == 4
    assert beneficio["aliquotaDiferenciada"] == 2.5
    assert beneficio["restritoAoMunicipio"] is False


def test_beneficio_encerrado_em_2024_nao_vigora_em_2026(cliente: TestClient) -> None:
    _recusar(
        models.ResultadoConsultaBeneficio,
        cliente.get(
            f"{_BASE}/{_MUNICIPIO}/{_BENEFICIO_ENCERRADO}/{_COMPETENCIA_2026}/beneficio"
        ),
        404,
    )
    corpo = _validar(
        models.ResultadoConsultaBeneficio,
        cliente.get(
            f"{_BASE}/{_MUNICIPIO}/{_BENEFICIO_ENCERRADO}/{_COMPETENCIA_2024}/beneficio"
        ),
    )
    assert corpo["beneficio"]["dataFimVigencia"] == "2024-12-31T23:59:59-03:00"


def test_beneficio_400_para_numero_fora_de_quatorze_digitos(
    cliente: TestClient,
) -> None:
    _recusar(
        models.ResultadoConsultaBeneficio,
        cliente.get(f"{_BASE}/{_MUNICIPIO}/12345/{_COMPETENCIA_2026}/beneficio"),
        400,
    )


def test_beneficio_404_para_numero_inexistente(cliente: TestClient) -> None:
    _recusar(
        models.ResultadoConsultaBeneficio,
        cliente.get(
            f"{_BASE}/{_MUNICIPIO}/35503089900001/{_COMPETENCIA_2026}/beneficio"
        ),
        404,
    )


# ------------------------------------------------------------------------------- read-only
def test_rotas_de_parametrizacao_sao_somente_leitura(cliente: TestClient) -> None:
    resposta = cliente.post(f"{_BASE}/{_MUNICIPIO}/convenio")
    assert resposta.status_code == 405
