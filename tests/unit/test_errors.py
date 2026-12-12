"""Testes unitários do catálogo e tradutor único de erros `E####` (errors.py).

Cobrem a tabela `codigo -> (status, shape, contexto)` dos 39 códigos do contrato,
a tradução contextual Sefin × ADN e o fallback de código fora do catálogo.
"""

from __future__ import annotations

import ast
import sys
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

import nfse_sandbox
from nfse_sandbox.errors import (
    CATALOGO,
    CODIGOS_CONTRATO,
    BaseResposta,
    ContextoErro,
    ErroCatalogado,
    FormaCorpo,
    RespostaErro,
    TraducaoErro,
    traduzir_erro,
)

pytestmark = pytest.mark.unit

AGORA = datetime(2026, 12, 11, 15, 30, 45, tzinfo=timezone(timedelta(hours=-3)))
ISO_AGORA = "2026-12-11T15:30:45-03:00"
VERSAO = "simulador-1.0"
MOTIVO = "detalhe levantado pelo core"
_TRADUCOES_EMISSAO = {ContextoErro.EMISSAO: TraducaoErro(400, FormaCorpo.SEFIN_ERROS)}

# Os 39 códigos do contrato (design.md §1.7): união dos `x-simulador-erros` de
# emitir_nfse, registrar_evento, distribuir_dfe_por_nsu e distribuir_eventos_por_chave.
CODIGOS_ESPERADOS = frozenset(
    {
        "E0004",
        "E0006",
        "E0008",
        "E0014",
        "E0015",
        "E0042",
        "E0084",
        "E0112",
        "E0120",
        "E0121",
        "E0128",
        "E0625",
        "E0714",
        "E0717",
        "E0718",
        "E0812",
        "E0822",
        "E0823",
        "E1209",
        "E1225",
        "E1226",
        "E1228",
        "E1229",
        "E1235",
        "E1263",
        "E1289",
        "E1831",
        "E2210",
        "E2220",
        "E2230",
        "E2240",
        "E2241",
        "E2243",
        "E2244",
        "E2245",
        "E2246",
        "E2247",
        "E999",
        "E9996",
    }
)

# Códigos de emissão rejeitados com 400 na Sefin (Contrato:108–153).
EMISSAO_400 = (
    "E1225",
    "E1226",
    "E1228",
    "E1229",
    "E1235",
    "E0714",
    "E0717",
    "E0718",
    "E0004",
    "E1263",
    "E0042",
    "E0014",
    "E0006",
    "E0008",
    "E0015",
    "E0112",
    "E0121",
    "E0128",
    "E0625",
    "E0084",
    "E0120",
    "E1289",
    "E9996",
)

ADN_400 = ("E2210", "E2243", "E2244", "E2245", "E2246", "E2247", "E999")
ADN_404 = ("E2220", "E2230", "E2240", "E2241")


class ErroDeDominio(ValueError):
    """Imita as exceções do core da 004: `codigo` acompanha a mensagem."""

    def __init__(self, codigo: str, motivo: str = MOTIVO) -> None:
        self.codigo = codigo
        super().__init__(motivo)


def _base(
    contexto: ContextoErro, agora: datetime = AGORA, id_dps: str | None = None
) -> BaseResposta:
    return BaseResposta(
        contexto=contexto, versao_aplicativo=VERSAO, agora=agora, id_dps=id_dps
    )


def _traduzir(
    codigo: str, contexto: ContextoErro, id_dps: str | None = None
) -> RespostaErro:
    return traduzir_erro(ErroDeDominio(codigo), _base(contexto, id_dps=id_dps))


# -------------------------------------------------------------------------- catálogo


def test_catalogo_contem_exatamente_os_39_codigos_do_contrato():
    assert CODIGOS_CONTRATO == CODIGOS_ESPERADOS
    assert len(CATALOGO) == 39


def test_catalogo_recusa_escrita_do_shell():
    alvo: Any = CATALOGO
    with pytest.raises(TypeError):
        alvo["E9999"] = CATALOGO["E999"]


def test_traducoes_do_codigo_recusam_escrita_do_shell():
    traducoes: Any = CATALOGO["E999"].traducoes
    par = traducoes[ContextoErro.ADN]
    with pytest.raises(TypeError):
        traducoes[ContextoErro.CONSULTA] = par


def test_cada_codigo_tem_descricao_e_fonte_citadas():
    for codigo, entrada in CATALOGO.items():
        assert entrada.codigo == codigo
        assert entrada.descricao.strip() == entrada.descricao
        assert len(entrada.descricao) > 5, codigo
        assert entrada.fonte.startswith(("Contrato:", "SwaggerADN:")), (codigo, entrada.fonte)
        assert entrada.traducoes, codigo


def test_toda_traducao_usa_a_forma_de_corpo_do_proprio_contexto():
    for codigo, entrada in CATALOGO.items():
        for contexto, traducao in entrada.traducoes.items():
            assert traducao.forma is forma_esperada(contexto), (codigo, contexto)


def forma_esperada(contexto: ContextoErro) -> FormaCorpo:
    return {
        ContextoErro.EMISSAO: FormaCorpo.SEFIN_ERROS,
        ContextoErro.CONSULTA: FormaCorpo.SEFIN_ERRO,
        ContextoErro.EVENTO: FormaCorpo.SEFIN_ERRO,
        ContextoErro.ADN: FormaCorpo.ADN_LOTE,
    }[contexto]


def test_entrada_com_forma_de_corpo_incompativel_com_o_contexto_e_recusada():
    with pytest.raises(ValueError, match="forma"):
        ErroCatalogado(
            codigo="E0099",
            descricao="Descrição qualquer do catálogo.",
            fonte="Contrato:1",
            traducoes={ContextoErro.ADN: TraducaoErro(400, FormaCorpo.SEFIN_ERRO)},
        )


def test_entrada_com_status_fora_de_4xx_5xx_e_recusada():
    with pytest.raises(ValueError, match="status HTTP"):
        TraducaoErro(200, FormaCorpo.SEFIN_ERROS)


def test_entrada_sem_descricao_e_recusada():
    with pytest.raises(ValueError, match="descricao"):
        ErroCatalogado("E0099", "  ", "Contrato:1", _TRADUCOES_EMISSAO)


def test_entrada_sem_fonte_e_recusada():
    with pytest.raises(ValueError, match="fonte"):
        ErroCatalogado(
            "E0099", "Descrição qualquer do catálogo.", "  ", _TRADUCOES_EMISSAO
        )


def test_entrada_sem_contexto_traduzido_e_recusada():
    with pytest.raises(ValueError, match="nenhum contexto"):
        ErroCatalogado("E0099", "Descrição qualquer do catálogo.", "Contrato:1", {})


def test_entrada_com_codigo_fora_do_padrao_e_recusada():
    with pytest.raises(ValueError, match="padrao"):
        ErroCatalogado("X999", "Descrição qualquer do catálogo.", "Contrato:1", {})


# ------------------------------------------------------------------- tradução Sefin


def test_E1209_na_emissao_devolve_403_com_lista_erros():
    resposta = _traduzir("E1209", ContextoErro.EMISSAO)
    assert resposta.status == 403
    assert resposta.corpo["erros"][0]["codigo"] == "E1209"


def test_E1209_na_consulta_devolve_401_com_objeto_erro():
    resposta = _traduzir("E1209", ContextoErro.CONSULTA)
    assert resposta.status == 401
    assert resposta.corpo["erro"]["codigo"] == "E1209"
    assert "erros" not in resposta.corpo


def test_E1209_no_registro_de_evento_devolve_401():
    assert _traduzir("E1209", ContextoErro.EVENTO).status == 401


@pytest.mark.parametrize("codigo", EMISSAO_400)
def test_regras_de_emissao_devolvem_400_com_lista_erros(codigo: str):
    resposta = _traduzir(codigo, ContextoErro.EMISSAO)
    assert resposta.status == 400
    assert resposta.corpo["erros"] == [
        {
            "codigo": codigo,
            "descricao": CATALOGO[codigo].descricao,
            "complemento": MOTIVO,
        }
    ]


def test_E0042_e_E1263_fazem_parte_da_tabela_e_devolvem_400():
    for codigo in ("E0042", "E1263"):
        assert codigo in CATALOGO
        assert _traduzir(codigo, ContextoErro.EMISSAO).status == 400


def test_E0812_no_evento_devolve_401():
    assert _traduzir("E0812", ContextoErro.EVENTO).status == 401


@pytest.mark.parametrize("codigo", ("E1831", "E0822", "E0823", "E0714"))
def test_regras_de_evento_devolvem_400_com_objeto_erro(codigo: str):
    resposta = _traduzir(codigo, ContextoErro.EVENTO)
    assert resposta.status == 400
    assert resposta.corpo["erro"]["codigo"] == codigo


def test_E0714_e_traduzido_por_contexto_na_emissao_e_no_evento():
    assert _traduzir("E0714", ContextoErro.EMISSAO).status == 400
    assert _traduzir("E0714", ContextoErro.EVENTO).status == 400
    assert CATALOGO["E0714"].traducoes[ContextoErro.EMISSAO].forma is FormaCorpo.SEFIN_ERROS
    assert CATALOGO["E0714"].traducoes[ContextoErro.EVENTO].forma is FormaCorpo.SEFIN_ERRO


def test_codigo_catalogado_em_contexto_nao_declarado_usa_o_status_padrao_do_contexto():
    resposta = _traduzir("E0014", ContextoErro.CONSULTA)
    assert resposta.status == 400
    assert resposta.corpo["erro"]["codigo"] == "E0014"


# ----------------------------------------------------------------------- tradução ADN


@pytest.mark.parametrize("codigo", ADN_400)
def test_rejeicoes_do_adn_devolvem_400(codigo: str):
    resposta = _traduzir(codigo, ContextoErro.ADN)
    assert resposta.status == 400
    assert resposta.corpo["StatusProcessamento"] == "REJEICAO"
    assert resposta.corpo["Erros"][0]["Codigo"] == codigo


@pytest.mark.parametrize("codigo", ADN_404)
def test_documentos_nao_localizados_no_adn_devolvem_404(codigo: str):
    resposta = _traduzir(codigo, ContextoErro.ADN)
    assert resposta.status == 404
    assert resposta.corpo["StatusProcessamento"] == "NENHUM_DOCUMENTO_LOCALIZADO"
    assert resposta.corpo["Erros"][0]["Codigo"] == codigo


# --------------------------------------------------------------------- formas de corpo


@pytest.mark.parametrize(
    "contexto",
    (ContextoErro.EMISSAO, ContextoErro.CONSULTA, ContextoErro.EVENTO),
)
def test_corpo_sefin_e_camelCase_com_tipoAmbiente_homologacao(contexto: ContextoErro):
    corpo = _traduzir("E1209", contexto).corpo
    assert corpo["tipoAmbiente"] == 2
    assert corpo["versaoAplicativo"] == VERSAO
    assert corpo["dataHoraProcessamento"] == ISO_AGORA
    chaves = set(corpo)
    assert all(chave[0].islower() for chave in chaves), chaves
    mensagem = corpo.get("erro") or (corpo.get("erros") or [{}])[0]
    assert mensagem
    assert set(mensagem) == {"codigo", "descricao", "complemento"}


def test_corpo_adn_e_PascalCase_com_TipoAmbiente_homologacao():
    corpo = _traduzir("E2210", ContextoErro.ADN).corpo
    assert corpo["TipoAmbiente"] == "HOMOLOGACAO"
    assert corpo["TipoConsulta"] == "InscricaoCertificado"
    assert corpo["Alertas"] == []
    assert corpo["VersaoAplicativo"] == VERSAO
    assert corpo["DataHoraProcessamento"] == ISO_AGORA
    assert all(chave[0].isupper() for chave in set(corpo)), set(corpo)
    assert set(corpo["Erros"][0]) == {"Codigo", "Descricao", "Complemento"}


def test_idDPS_só_aparece_quando_o_shell_informou_o_identificador():
    id_dps = "DPS" + "2" * 42
    assert _traduzir("E0014", ContextoErro.EMISSAO, id_dps=id_dps).corpo["idDPS"] == id_dps
    assert "idDPS" not in _traduzir("E0014", ContextoErro.EMISSAO).corpo


def test_dataHoraProcessamento_usa_o_instante_injetado():
    base = _base(ContextoErro.CONSULTA, AGORA + timedelta(days=1))
    corpo = traduzir_erro(ErroDeDominio("E0812"), base).corpo
    assert corpo["dataHoraProcessamento"] == "2026-12-12T15:30:45-03:00"


def test_base_resposta_rejeita_instante_sem_fuso_e_versao_vazia():
    with pytest.raises(ValueError, match="fuso"):
        BaseResposta(ContextoErro.EMISSAO, VERSAO, AGORA.replace(tzinfo=None))
    with pytest.raises(ValueError, match="versao_aplicativo"):
        BaseResposta(ContextoErro.EMISSAO, "  ", AGORA)


# ------------------------------------------------------------------ fora do catálogo


def test_codigo_fora_do_catalogo_na_sefin_propaga_como_500_sem_remapear():
    resposta = traduzir_erro(ErroDeDominio("E7777", "lacuna oficial"), _base(ContextoErro.EMISSAO))
    assert resposta.status == 500
    assert resposta.corpo["erros"][0]["codigo"] == "E7777"
    assert resposta.corpo["erros"][0]["descricao"] == "lacuna oficial"


def test_erro_sem_codigo_na_sefin_devolve_500_sem_inventar_codigo():
    resposta = traduzir_erro(RuntimeError("boom"), _base(ContextoErro.CONSULTA))
    assert resposta.status == 500
    assert "codigo" not in resposta.corpo["erro"]
    assert resposta.corpo["erro"]["descricao"] == "boom"


def test_codigo_fora_do_catalogo_no_adn_devolve_E999_com_complemento():
    resposta = traduzir_erro(ErroDeDominio("E7777", "lacuna oficial"), _base(ContextoErro.ADN))
    assert resposta.status == 400
    erro = resposta.corpo["Erros"][0]
    assert erro["Codigo"] == "E999"
    assert erro["Descricao"] == CATALOGO["E999"].descricao
    assert erro["Complemento"] == "lacuna oficial"


# --------------------------------------------------------------------- imutabilidade


def test_resposta_e_imutavel():
    resposta: Any = _traduzir("E0014", ContextoErro.EMISSAO)
    with pytest.raises(FrozenInstanceError):
        resposta.status = 200


def test_codigo_inexistente_no_catalogo_nao_tem_default_silencioso():
    with pytest.raises(KeyError):
        CATALOGO["E0001"]


# -------------------------------------------------------------------------- boundary


def _importacoes(caminho: Path) -> set[str]:
    arvore = ast.parse(caminho.read_text(encoding="utf-8"))
    nomes: set[str] = set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            nomes.update(alias.name for alias in no.names)
        elif isinstance(no, ast.ImportFrom) and no.level == 0 and no.module:
            nomes.add(no.module)
    return nomes


def test_errors_importa_apenas_stdlib_sem_frameworks():
    modulo = Path(nfse_sandbox.__file__).resolve().parent / "errors.py"
    for nome in _importacoes(modulo):
        assert nome.split(".")[0] in sys.stdlib_module_names, nome


def test_nenhum_modulo_do_core_importa_errors():
    raiz = Path(nfse_sandbox.__file__).resolve().parent
    for caminho in sorted((raiz / "core").rglob("*.py")):
        assert not any(n.endswith("errors") for n in _importacoes(caminho)), caminho.name
