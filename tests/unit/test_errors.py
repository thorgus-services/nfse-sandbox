"""Testes unitários do catálogo e tradutor único de erros `E####` (errors.py).

Cobrem a tabela explícita `codigo -> contexto -> (status, shape)` dos 39 códigos do contrato,
as descrições oficiais (Anexo I/II v1.02 e swagger ADN), a tradução contextual Sefin × ADN,
o fallback de código/contexto não declarado e os status do contrato que não têm código.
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
    SEM_CODIGO,
    BaseResposta,
    ContextoErro,
    ErroCatalogado,
    FormaCorpo,
    MotivoSemCodigo,
    RespostaErro,
    TraducaoErro,
    resposta_sem_codigo,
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

# Textos oficiais colhidos das fontes: Anexo I/II v1.02 (coluna da mensagem), Anexo I 1.01
# para E9996 (ausente em 1.02) e a tabela de erros do swagger ADN.
TEXTO_OFICIAL = {
    "E1209": "Certificado de Transmissão sem CNPJ ou CPF.",
    "E1225": "Falha na decodificação da base 64 da área de dados",
    "E1226": "Estrutura descompactada mal formada.",
    "E1228": "Uso de prefixo de namespace não permitido na área de dados descompactada.",
    "E1229": "XML não está utilizando codificação UTF8.",
    "E1235": "Falha no esquema XML do DF-e.",
    "E0714": "Arquivo enviado com erro na assinatura.",
    "E0717": "A assinatura é obrigatória quando for enviado para o Web Service.",
    "E0004": (
        "Conteúdo do identificador informado na DPS difere da concatenação dos campos "
        "correspondentes."
    ),
    "E1263": (
        "Conteúdo informado no identificador da NFS-e difere da concatenação dos campos "
        "correspondentes que formam o identificador."
    ),
    "E0042": "Chave de NFS-e a ser substituída é inválida.",
    "E1831": (
        "O pedido de registro de evento não pode ser validado pois a NFS-e indicada não "
        "existe no Ambiente de Dados Nacional NFS-e."
    ),
    "E0812": (
        "O CNPJ do autor do pedido de registro de evento não corresponde à base do CNPJ "
        "informada no certificado digital da assinatura do pedido."
    ),
    "E0822": (
        "O prazo para o cancelamento da NFS-e expirou, conforme parametrização do município "
        "emissor da NFS-e."
    ),
    "E0823": (
        "Valor da NFS-e a ser cancelada acima do permitido, conforme parametrização do "
        "município emissor da NFS-e."
    ),
    "E9996": (
        "Nesta versão da aplicação, não é permitida a emissão de NFS-e pelo tomador ou "
        "intermediário."
    ),
    "E2210": "Certificado de transmissão inválido.",
    "E2245": "Não há procuração da inscrição {0} para a inscrição {1}.",
    "E999": "Falha não tratada. A descrição traz um identificador para acionamento do suporte.",
}

# Status que o contrato declara SEM código E#### (texto oficial do swagger Sefin).
MOTIVOS_SEM_CODIGO = (
    (MotivoSemCodigo.CHAVE_FORA_DO_PADRAO, 400, ContextoErro.CONSULTA),
    (MotivoSemCodigo.CERTIFICADO_AUSENTE, 401, ContextoErro.CONSULTA),
    (MotivoSemCodigo.CONSULTA_NAO_PERMITIDA, 403, ContextoErro.CONSULTA),
    (MotivoSemCodigo.CHAVE_NAO_ENCONTRADA, 404, ContextoErro.CONSULTA),
    (MotivoSemCodigo.ID_DPS_INVALIDO, 400, ContextoErro.CONSULTA),
    (MotivoSemCodigo.DPS_NAO_GERADA, 404, ContextoErro.CONSULTA),
    (MotivoSemCodigo.DPS_NAO_ENCONTRADO, 404, ContextoErro.CONSULTA),
    (MotivoSemCodigo.SEM_PERMISSAO_EVENTOS, 401, ContextoErro.EVENTO),
    (MotivoSemCodigo.EVENTO_NAO_ENCONTRADO, 404, ContextoErro.EVENTO),
    (MotivoSemCodigo.REGRA_DE_NEGOCIO_EVENTO, 422, ContextoErro.EVENTO),
)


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
        assert entrada.fonte.startswith("Contrato:"), (codigo, entrada.fonte)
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


def test_status_nao_declarado_no_contexto_e_recusado_na_tabela():
    with pytest.raises(ValueError, match="status"):
        ErroCatalogado(
            codigo="E0099",
            descricao="Descrição qualquer do catálogo.",
            fonte="Contrato:1",
            traducoes={ContextoErro.EMISSAO: TraducaoErro(404, FormaCorpo.SEFIN_ERROS)},
        )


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


# ------------------------------------------------------- descrições oficiais e citações


@pytest.mark.parametrize("codigo", sorted(TEXTO_OFICIAL))
def test_descricao_e_o_texto_oficial_da_fonte(codigo: str):
    assert CATALOGO[codigo].descricao == TEXTO_OFICIAL[codigo]


def test_descricoes_sefin_citam_celula_do_anexo():
    for codigo in CODIGOS_ESPERADOS - {*ADN_400, *ADN_404}:
        assert "Anexo" in CATALOGO[codigo].fonte, codigo


def test_E9996_cita_o_anexo_101_e_registra_a_ausencia_em_102():
    fonte = CATALOGO["E9996"].fonte
    assert "1.01" in fonte
    assert "1.02" in fonte


def test_descricoes_adn_citam_o_swagger_oficial():
    for codigo in (*ADN_400, *ADN_404):
        assert "SwaggerADN" in CATALOGO[codigo].fonte, codigo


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
    assert (
        CATALOGO["E0714"].traducoes[ContextoErro.EMISSAO].forma
        is FormaCorpo.SEFIN_ERROS
    )
    assert (
        CATALOGO["E0714"].traducoes[ContextoErro.EVENTO].forma is FormaCorpo.SEFIN_ERRO
    )


@pytest.mark.parametrize(
    "codigo", ("E1225", "E1226", "E1228", "E1229", "E1235", "E0717")
)
def test_codigos_de_recepcao_tambem_sao_declarados_no_evento(codigo: str):
    # Anexo II v1.02 tem a aba RN_RECEP_PED.REG.EVENTO com os mesmos códigos de recepção.
    assert _traduzir(codigo, ContextoErro.EVENTO).status == 400


def test_codigo_catalogado_em_contexto_nao_declarado_vira_erro_interno():
    resposta = _traduzir("E0014", ContextoErro.CONSULTA)
    assert resposta.status == 500
    assert resposta.corpo["erro"]["codigo"] == "E0014"


def test_E0718_nao_e_declarado_no_evento_e_vira_erro_interno():
    resposta = _traduzir("E0718", ContextoErro.EVENTO)
    assert resposta.status == 500
    assert resposta.corpo["erro"]["codigo"] == "E0718"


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
    assert (
        _traduzir("E0014", ContextoErro.EMISSAO, id_dps=id_dps).corpo["idDPS"] == id_dps
    )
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
    resposta = traduzir_erro(
        ErroDeDominio("E7777", "lacuna oficial"), _base(ContextoErro.EMISSAO)
    )
    assert resposta.status == 500
    assert resposta.corpo["erros"][0]["codigo"] == "E7777"
    assert resposta.corpo["erros"][0]["descricao"] == "lacuna oficial"


def test_erro_sem_codigo_na_sefin_devolve_500_sem_inventar_codigo():
    resposta = traduzir_erro(RuntimeError("boom"), _base(ContextoErro.CONSULTA))
    assert resposta.status == 500
    assert "codigo" not in resposta.corpo["erro"]
    assert resposta.corpo["erro"]["descricao"] == "boom"


def test_codigo_fora_do_catalogo_no_adn_devolve_E999_com_complemento():
    resposta = traduzir_erro(
        ErroDeDominio("E7777", "lacuna oficial"), _base(ContextoErro.ADN)
    )
    assert resposta.status == 400
    erro = resposta.corpo["Erros"][0]
    assert erro["Codigo"] == "E999"
    assert erro["Descricao"] == CATALOGO["E999"].descricao
    assert erro["Complemento"] == "lacuna oficial"


# ------------------------------------------------- status do contrato sem código E####


def test_tabela_sem_codigo_cobre_todos_os_motivos():
    assert set(SEM_CODIGO) == set(MotivoSemCodigo)


@pytest.mark.parametrize(("motivo", "status", "contexto"), MOTIVOS_SEM_CODIGO)
def test_status_sem_codigo_usa_texto_oficial_e_nao_forja_codigo(
    motivo: MotivoSemCodigo, status: int, contexto: ContextoErro
):
    resposta = resposta_sem_codigo(None, motivo, _base(contexto))
    assert resposta.status == status == SEM_CODIGO[motivo].status
    mensagem = resposta.corpo["erro"]
    assert mensagem["descricao"] == SEM_CODIGO[motivo].descricao
    assert "codigo" not in mensagem
    assert mensagem["complemento"] == ""
    assert resposta.corpo["tipoAmbiente"] == 2
    assert SEM_CODIGO[motivo].fonte.startswith("SwaggerSefin:")


def test_sem_codigo_traz_o_detalhe_do_core_no_complemento():
    resposta = resposta_sem_codigo(
        ErroDeDominio("E0014", "chave inexistente"),
        MotivoSemCodigo.CHAVE_NAO_ENCONTRADA,
        _base(ContextoErro.CONSULTA),
    )
    assert resposta.corpo["erro"]["complemento"] == "chave inexistente"
    assert "codigo" not in resposta.corpo["erro"]


def test_sem_codigo_com_status_nao_declarado_no_contexto_e_recusado():
    with pytest.raises(ValueError, match="status"):
        resposta_sem_codigo(
            None, MotivoSemCodigo.REGRA_DE_NEGOCIO_EVENTO, _base(ContextoErro.EMISSAO)
        )


def test_sem_codigo_no_adn_e_recusado():
    with pytest.raises(ValueError, match="ADN"):
        resposta_sem_codigo(
            None, MotivoSemCodigo.CHAVE_NAO_ENCONTRADA, _base(ContextoErro.ADN)
        )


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
        assert not any(n.endswith("errors") for n in _importacoes(caminho)), (
            caminho.name
        )
