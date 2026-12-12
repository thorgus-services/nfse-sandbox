"""Carga dos datasets estáticos de ``data/`` — origem, forma e suficiência.

O critério de aceite da T08 é que os três JSON sejam válidos, carregáveis como estruturas
frozen e **suficientes** para os 6 endpoints de ``/parametrizacao/`` e para os cenários
configuráveis de ``core/rules.py``. Daí o formato do teste: validar o envelope de procedência,
as invariantes de cada arquivo, a integridade cruzada entre eles e, por fim, construir o
``ParametrizacaoMunicipal`` congelado que o composition root injeta no core — o que prova a
suficiência sem escrever uma linha de produção em ``core/``.

Nada aqui reinterpreta regra de negócio: os enumerados vêm dos schemas do contrato
(``docs/nfse-nacional-simulador.openapi.yaml``) e dos XSDs citados nos próprios datasets.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator, Mapping
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from importlib import resources
from pathlib import Path
from typing import Any

import pytest

from nfse_sandbox.core.rules import ParametrizacaoMunicipal

pytestmark = pytest.mark.unit

NOME_ARQUIVOS = ("municipios.json", "servicos.json", "parametrizacao.json")
RAIZ_DO_REPO = Path(__file__).resolve().parents[3]

_CHAVE_DE_DOCUMENTO = re.compile(r"(NFS\d{47}|\d{44,50})")
_SO_DIGITOS = re.compile(r"[0-9]+")

# Enumerados do contrato (docs/nfse-nacional-simulador.openapi.yaml).
_TIPO_CONVENIO = frozenset({1, 2})
_TIPO_SIM_NAO = frozenset({0, 1, -1})
_TIPO_BENEFICIO = frozenset({1, 2, 3, 4})
_TIPO_REDUCAO_BC = frozenset({1, 2})
_TIPO_SITUACAO_REGIME = frozenset({1, 2, 3})
_TIPO_RETENCAO = frozenset({0, 1, 2, 3})

# `TSRegEspTrib` (docs/official/xsd/1.01/tiposSimples_v1.01.xsd).
_REGIMES_OFICIAIS: Mapping[str, str] = {
    "0": "Nenhum",
    "1": "Ato Cooperado (Cooperativa)",
    "2": "Estimativa",
    "3": "Microempresa Municipal",
    "4": "Notário ou Registrador",
    "5": "Profissional Autônomo",
    "6": "Sociedade de Profissionais",
    "9": "Outros",
}

# `TSNumBeneficioMunicipal`: IBGE (7) + tipo de parametrização (2) + sequencial (5).
_TIPOS_PARAMETRIZACAO = frozenset({"01", "02", "03", "04"})

MUNICIPIO_FELIZ = "3550308"
MUNICIPIO_REJEICAO = "2507507"
MUNICIPIO_NAO_ADERENTE = "5300108"


# --------------------------------------------------------------------------- carga
def _carregar(nome: str) -> dict[str, Any]:
    recurso = resources.files("nfse_sandbox").joinpath("data", nome)
    assert recurso.is_file(), f"dataset ausente do pacote: data/{nome}"
    return json.loads(recurso.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def municipios() -> dict[str, Any]:
    return _carregar("municipios.json")


@pytest.fixture(scope="module")
def servicos() -> dict[str, Any]:
    return _carregar("servicos.json")


@pytest.fixture(scope="module")
def parametrizacao() -> dict[str, Any]:
    return _carregar("parametrizacao.json")


def _por_municipio(parametrizacao: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        registro["codigo_municipio"]: registro
        for registro in parametrizacao["parametrizacoes"]
    }


# ----------------------------------------------------------------------- envelope
@pytest.mark.parametrize("nome", NOME_ARQUIVOS)
def test_dataset_existe_dentro_do_pacote_e_declara_envelope(nome: str) -> None:
    dados = _carregar(nome)
    assert dados["dataset"] == Path(nome).stem
    assert re.fullmatch(r"\d+\.\d+", dados["versao"]), dados["versao"]
    assert _instante(dados["publicado_em"]).date().isoformat() == dados["publicado_em"]
    assert dados["fonte"], "o dataset precisa declarar de onde foi extraído"
    assert isinstance(dados["notas"], list) and len(dados["notas"]) >= 3


@pytest.mark.parametrize("nome", NOME_ARQUIVOS)
def test_toda_fonte_que_nomeia_arquivo_do_repo_existe(nome: str) -> None:
    caminhos = list(_caminhos_de_fonte(_carregar(nome)))
    assert caminhos, nome
    for caminho in caminhos:
        assert (RAIZ_DO_REPO / caminho).is_file(), caminho


def _caminhos_de_fonte(dados: Mapping[str, Any]) -> Iterator[str]:
    for valor in dados["fonte"].values():
        valores = valor if isinstance(valor, list) else [valor]
        yield from (str(item) for item in valores if str(item).startswith("docs/"))


# --------------------------------------------------------------------- municipios
def test_codigo_ibge_dos_municipios_e_unico_e_de_sete_posicoes(
    municipios: Mapping[str, Any],
) -> None:
    registros = municipios["municipios"] + municipios["localidades_gerais"]
    codigos = [registro["codigo_ibge"] for registro in registros]
    assert len(codigos) == len(set(codigos)), "código IBGE duplicado no dataset"
    for codigo, registro in zip(codigos, registros, strict=True):
        assert re.fullmatch(r"[0-9]{7}", codigo), f"{codigo} não cabe em TSCodMunIBGE"
        assert registro["nome"].strip(), codigo


def test_municipios_parametrizados_existem_e_sobra_um_para_o_404(
    municipios: Mapping[str, Any], parametrizacao: Mapping[str, Any]
) -> None:
    parametrizados = set(_por_municipio(parametrizacao))
    cadastrados = {registro["codigo_ibge"] for registro in municipios["municipios"]}
    assert parametrizados <= cadastrados, sorted(parametrizados - cadastrados)
    assert MUNICIPIO_FELIZ in cadastrados
    assert cadastrados - parametrizados, "nenhum município livre para o 404 do contrato"


def test_localidade_geral_das_aguas_maritimas_veio_da_aba_oficial(
    municipios: Mapping[str, Any],
) -> None:
    assert "TAB.LOC.GERAL" in municipios["fonte"]["abas"]
    gerais = {
        registro["codigo_ibge"]: registro["nome"]
        for registro in municipios["localidades_gerais"]
    }
    assert gerais == {"0000000": "ÁGUAS MARÍTIMAS"}


# ------------------------------------------------------------------------- servicos
@pytest.mark.parametrize("campo", ["servicos", "codigos_sem_lista"])
def test_c_trib_nac_e_a_concatenacao_de_item_subitem_desdobro(
    servicos: Mapping[str, Any], campo: str
) -> None:
    for registro in servicos[campo]:
        montado = registro["item"] + registro["subitem"] + registro["desdobro"]
        assert registro["c_trib_nac"] == montado, registro["c_trib_nac"]
        assert re.fullmatch(r"[0-9]{6}", montado), registro["c_trib_nac"]


def test_todo_item_referenciado_tem_grupo_descrito(servicos: Mapping[str, Any]) -> None:
    itens = {
        registro["item"]
        for registro in servicos["servicos"] + servicos["codigos_sem_lista"]
    }
    grupos = {registro["item"] for registro in servicos["grupos"]}
    assert itens == grupos, sorted(itens ^ grupos)
    for registro in servicos["grupos"]:
        assert registro["descricao"].strip(), registro["item"]


def test_descricao_oficial_so_falta_onde_a_lista_nao_a_tem(
    servicos: Mapping[str, Any],
) -> None:
    for registro in servicos["servicos"] + servicos["grupos"] + servicos["nbs"]:
        assert registro["descricao"].strip(), registro
    for registro in servicos["codigos_sem_lista"]:
        assert registro["descricao"] is None, registro["c_trib_nac"]
        assert "D209" in registro["fonte"], registro["c_trib_nac"]
    assert len(servicos["codigos_sem_lista"]) == 8


def test_codigo_nbs_e_a_notacao_do_anexo_b_sem_os_pontos(
    servicos: Mapping[str, Any],
) -> None:
    for registro in servicos["nbs"]:
        assert registro["codigo"] == registro["notacao_anexo_b"].replace(".", "")
        assert re.fullmatch(r"[0-9]{9}", registro["codigo"]), registro["codigo"]


# --------------------------------------------------------------------- parametrizacao
def test_cada_municipio_parametrizado_tem_um_perfil_declarado(
    parametrizacao: Mapping[str, Any],
) -> None:
    registros = parametrizacao["parametrizacoes"]
    codigos = [registro["codigo_municipio"] for registro in registros]
    assert len(codigos) == len(set(codigos)), "município parametrizado duas vezes"
    assert set(codigos) == {
        MUNICIPIO_FELIZ,
        MUNICIPIO_REJEICAO,
        MUNICIPIO_NAO_ADERENTE,
    }
    for registro in registros:
        assert registro["perfil"].strip(), registro["codigo_municipio"]


def test_convenio_reproduz_os_seis_campos_do_contrato(
    parametrizacao: Mapping[str, Any],
) -> None:
    obrigatorios = {
        "tipo_convenio",
        "aderente_ambiente_nacional",
        "aderente_emissor_nacional",
        "aderente_man",
        "situacao_emissao_padrao_contribuintes_rfb",
        "permite_aproveitamento_de_creditos",
    }
    for registro in parametrizacao["parametrizacoes"]:
        convenio = registro["convenio"]
        assert set(convenio) == obrigatorios, registro["codigo_municipio"]
        assert convenio["tipo_convenio"] in _TIPO_CONVENIO
        for campo in obrigatorios - {
            "tipo_convenio",
            "permite_aproveitamento_de_creditos",
        }:
            assert convenio[campo] in _TIPO_SIM_NAO, (campo, convenio[campo])
        assert convenio["permite_aproveitamento_de_creditos"] in (True, False, None)


def test_as_vigencias_de_aliquota_ordenam_sem_sobreposicao(
    parametrizacao: Mapping[str, Any],
) -> None:
    for registro in parametrizacao["parametrizacoes"]:
        por_servico: dict[str, list[tuple[datetime, datetime | None]]] = {}
        for aliquota in registro["aliquotas"]:
            inicio = _instante(aliquota["data_inicio_vigencia"])
            fim = _instante_ou_nulo(aliquota["data_fim_vigencia"])
            assert fim is None or inicio < fim, aliquota
            por_servico.setdefault(aliquota["codigo_servico"], []).append((inicio, fim))
        for servico, intervalos in por_servico.items():
            assert sum(fim is None for _, fim in intervalos) <= 1, servico
            _conferir_sequencia(intervalos, registro["codigo_municipio"], servico)


def _conferir_sequencia(
    intervalos: list[tuple[datetime, datetime | None]], municipio: str, servico: str
) -> None:
    """Vigências do mesmo serviço não se sobrepõem e a aberta é a mais recente."""
    ordenados = sorted(intervalos, key=lambda par: par[0])
    if any(fim is None for _, fim in ordenados):
        assert ordenados[-1][1] is None, (municipio, servico)
    for (inicio, fim), (proximo_inicio, _) in zip(
        ordenados, ordenados[1:], strict=False
    ):
        assert fim is None or fim <= proximo_inicio, (municipio, servico, inicio)


def test_toda_referencia_a_servico_aparece_na_lista_nacional(
    servicos: Mapping[str, Any], parametrizacao: Mapping[str, Any]
) -> None:
    conhecidos = {
        registro["c_trib_nac"]
        for registro in servicos["servicos"] + servicos["codigos_sem_lista"]
    }
    referenciados = _servicos_referenciados(parametrizacao)
    assert referenciados <= conhecidos, sorted(referenciados - conhecidos)


def _servicos_referenciados(parametrizacao: Mapping[str, Any]) -> set[str]:
    referenciados: set[str] = set()
    for registro in parametrizacao["parametrizacoes"]:
        for aliquota in registro["aliquotas"]:
            referenciados.add(aliquota["codigo_servico"])
        for regime in registro["regimes_especiais"]:
            referenciados.add(regime["codigo_servico"])
        for retencao in registro["retencoes"]["municipais"]:
            for servico in retencao["servicos"]:
                referenciados.add(servico["codigo_completo"])
                _conferir_vigencia_de_historico(servico["historico"])
        for beneficio in registro["beneficios"]:
            for servico in beneficio["servicos"]:
                referenciados.add(servico["codigo_servico"])
    return referenciados


def _conferir_vigencia_de_historico(historico: list[dict[str, Any]]) -> None:
    assert historico, "serviço retido sem nenhuma vigência"
    for item in historico:
        inicio = _instante(item["data_inicio_vigencia"])
        fim = _instante_ou_nulo(item["data_fim_vigencia"])
        assert fim is None or inicio < fim, item


def test_regimes_retencoes_e_beneficios_respeitam_os_enumerados(
    parametrizacao: Mapping[str, Any],
) -> None:
    for registro in parametrizacao["parametrizacoes"]:
        for regime in registro["regimes_especiais"]:
            assert regime["situacao"] in _TIPO_SITUACAO_REGIME, regime
            esperado = _REGIMES_OFICIAIS.get(regime["codigo_regime"])
            assert esperado is not None, regime["codigo_regime"]
            assert regime["nome_regime"] == esperado, regime
            _conferir_vigencia_de_historico([_como_vigencia(regime)])
        for retencao in registro["retencoes"]["municipais"]:
            assert retencao["descricao"].strip()
            assert set(retencao["tipos_retencao"]) <= _TIPO_RETENCAO, retencao
            assert retencao["tipos_retencao"], retencao["descricao"]
            _conferir_vigencia_de_historico([_como_vigencia(retencao)])
        for beneficio in registro["beneficios"]:
            assert beneficio["descricao"].strip()
            assert beneficio["tipo_beneficio"] in _TIPO_BENEFICIO, beneficio
            assert "contribuintes" not in beneficio, "sem inscrição de terceiro"
            reducao = beneficio["tipo_reducao_bc"]
            assert reducao is None or reducao in _TIPO_REDUCAO_BC, beneficio


def _como_vigencia(registro: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "data_inicio_vigencia": registro["data_inicio_vigencia"],
        "data_fim_vigencia": registro["data_fim_vigencia"],
    }


def test_numero_do_beneficio_segue_o_criterio_oficial(
    parametrizacao: Mapping[str, Any],
) -> None:
    for registro in parametrizacao["parametrizacoes"]:
        for beneficio in registro["beneficios"]:
            numero = beneficio["numero_beneficio"]
            assert re.fullmatch(r"[0-9]{14}", numero), numero
            assert numero[:7] == registro["codigo_municipio"], numero
            assert numero[7:9] in _TIPOS_PARAMETRIZACAO, numero
            assert isinstance(beneficio["restrito_ao_municipio"], bool)
            _conferir_decimal(beneficio["aliquota_diferenciada"], numero)
            _conferir_decimal(beneficio["reducao_percentual_bc"], numero)


def test_aliquotas_sao_decimal_de_duas_casas_com_incidencia(
    parametrizacao: Mapping[str, Any],
) -> None:
    for registro in parametrizacao["parametrizacoes"]:
        assert registro["aliquotas"], registro["codigo_municipio"]
        for aliquota in registro["aliquotas"]:
            assert aliquota["incidencia"].strip(), aliquota["codigo_servico"]
            valor = _conferir_decimal(aliquota["aliquota"], aliquota["codigo_servico"])
            assert valor is not None and valor >= 0, aliquota


def _conferir_decimal(valor: str | None, contexto: str) -> Decimal | None:
    if valor is None:
        return None
    try:
        lido = Decimal(valor)
    except InvalidOperation as erro:  # pragma: no cover - guardado para a mensagem
        raise AssertionError(f"{contexto}: {valor!r} não é decimal") from erro
    assert lido.as_tuple().exponent == -2, (contexto, valor)
    return lido


# --------------------------------------------------------- suficiência (regras e borda)
@pytest.mark.parametrize(
    ("municipio", "estabelecimento", "cnc", "prazo_dias", "limite"),
    [
        (MUNICIPIO_FELIZ, True, True, 30, "100000.00"),
        (MUNICIPIO_REJEICAO, False, False, 1, "1000.00"),
        (MUNICIPIO_NAO_ADERENTE, True, True, None, None),
    ],
)
def test_parametrizacao_municipal_congelada_a_partir_do_dataset(
    parametrizacao: Mapping[str, Any],
    municipio: str,
    estabelecimento: bool,
    cnc: bool,
    prazo_dias: int | None,
    limite: str | None,
) -> None:
    registro = _por_municipio(parametrizacao)[municipio]
    regras = registro["cenarios_de_regra"]
    cena = ParametrizacaoMunicipal(
        municipio=registro["codigo_municipio"],
        convenio_aderente_ambiente_nacional=registro["convenio"][
            "aderente_ambiente_nacional"
        ]
        == 1,
        estabelecimento_no_municipio=regras["estabelecimento_no_municipio"],
        informacoes_complementares_no_cnc=regras["informacoes_complementares_no_cnc"],
        tipos_beneficio={
            beneficio["numero_beneficio"]: str(beneficio["tipo_beneficio"])
            for beneficio in registro["beneficios"]
        },
        prazo_cancelamento=(
            timedelta(days=regras["prazo_cancelamento_dias"])
            if regras["prazo_cancelamento_dias"] is not None
            else None
        ),
        limite_valor_cancelamento=(
            None
            if regras["limite_valor_cancelamento"] is None
            else Decimal(regras["limite_valor_cancelamento"])
        ),
    )
    assert cena.municipio == municipio
    assert cena.estabelecimento_no_municipio is estabelecimento
    assert cena.informacoes_complementares_no_cnc is cnc
    assert cena.prazo_cancelamento == (
        None if prazo_dias is None else timedelta(days=prazo_dias)
    )
    assert cena.limite_valor_cancelamento == (
        None if limite is None else Decimal(limite)
    )
    assert isinstance(cena.tipos_beneficio, Mapping)
    campo = "municipio"
    with pytest.raises(FrozenInstanceError):
        setattr(cena, campo, "0000000")


def test_todos_os_cenarios_configuraveis_de_regra_sao_alcancaveis(
    parametrizacao: Mapping[str, Any],
) -> None:
    registros = parametrizacao["parametrizacoes"]
    # E0084/E0120 exigem a bandeira de cadastro desligada em algum município.
    assert any(
        not r["cenarios_de_regra"]["estabelecimento_no_municipio"] for r in registros
    )
    assert any(
        not r["cenarios_de_regra"]["informacoes_complementares_no_cnc"]
        for r in registros
    )
    # E0625 só dispara em município aderente; E0822/E0823 só com prazo e limite parametrizados.
    assert any(r["convenio"]["aderente_ambiente_nacional"] == 1 for r in registros)
    assert any(
        r["cenarios_de_regra"]["prazo_cancelamento_dias"] is not None for r in registros
    )
    assert any(r["cenarios_de_regra"]["limite_valor_cancelamento"] for r in registros)
    # O benefício que afasta E0625 é isenção (1) ou alíquota diferenciada (4).
    tipos = {
        beneficio["tipo_beneficio"]
        for registro in registros
        for beneficio in registro["beneficios"]
    }
    assert {1, 4} <= tipos, tipos


def test_os_seis_endpoints_de_parametrizacao_tem_de_que_responder(
    parametrizacao: Mapping[str, Any],
) -> None:
    feliz = _por_municipio(parametrizacao)[MUNICIPIO_FELIZ]
    assert feliz["convenio"], "/convenio"
    vigente = _aliquota_vigente(feliz, "010101", "2026-01-15T00:00:00-03:00")
    assert vigente is not None and vigente["aliquota"] == "5.00", "/aliquota"
    historico = [a for a in feliz["aliquotas"] if a["codigo_servico"] == "010101"]
    assert len(historico) == 2, "/historicoaliquotas"
    assert _aliquota_vigente(feliz, "010101", "2024-06-01T00:00:00-03:00") is not None
    assert _aliquota_vigente(feliz, "010101", "2027-01-01T00:00:00-03:00") is not None
    assert feliz["regimes_especiais"], "/regimes_especiais"
    assert feliz["retencoes"]["artigo_sexto"]["habilitado"], "/retencoes"
    assert feliz["retencoes"]["municipais"], "/retencoes"
    assert any(
        b["numero_beneficio"] == "35503080100001" for b in feliz["beneficios"]
    ), "/beneficio"


def _aliquota_vigente(
    registro: Mapping[str, Any], servico: str, competencia: str
) -> Mapping[str, Any] | None:
    corte = _instante(competencia)
    for aliquota in registro["aliquotas"]:
        if aliquota["codigo_servico"] != servico:
            continue
        inicio = _instante(aliquota["data_inicio_vigencia"])
        fim = _instante_ou_nulo(aliquota["data_fim_vigencia"])
        if inicio <= corte and (fim is None or corte < fim):
            return aliquota
    return None


# ----------------------------------------------------------------- sem dado fiscal
@pytest.mark.parametrize("nome", NOME_ARQUIVOS)
def test_nenhum_dado_fiscal_real_em_qualquer_dataset(nome: str) -> None:
    dados = _carregar(nome)
    chaves = {chave.lower() for chave in _chaves(dados)}
    assert not chaves & {"chave", "chaveacesso", "cnpj", "cpf", "im", "inscricao"}, (
        nome,
        sorted(chaves),
    )
    for valor in _valores(dados):
        if not isinstance(valor, str):
            continue
        assert not _CHAVE_DE_DOCUMENTO.search(valor), (nome, valor)
        if _SO_DIGITOS.fullmatch(valor) and len(valor) == 14:
            assert valor[7:9] in _TIPOS_PARAMETRIZACAO, (nome, valor)


def _chaves(valor: Any) -> Iterator[str]:
    if isinstance(valor, Mapping):
        for chave, filho in valor.items():
            yield str(chave)
            yield from _chaves(filho)
    elif isinstance(valor, list):
        for item in valor:
            yield from _chaves(item)


def _valores(valor: Any) -> Iterator[Any]:
    if isinstance(valor, Mapping):
        for filho in valor.values():
            yield from _valores(filho)
    elif isinstance(valor, list):
        for item in valor:
            yield from _valores(item)
    else:
        yield valor


def _instante(texto: str) -> datetime:
    return datetime.fromisoformat(texto)


def _instante_ou_nulo(texto: str | None) -> datetime | None:
    return None if texto is None else _instante(texto)
