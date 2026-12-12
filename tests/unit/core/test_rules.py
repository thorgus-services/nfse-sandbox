"""Testes unitários das regras determinísticas `E####` (core/rules.py).

Cada código do catálogo dispara na condição da fonte **e** não dispara no caso positivo. Os
XMLs carregam os campos que as regras consultam — a conformidade com os XSDs é coberta pela
suíte de integração (``tests/integration/core/test_xsd.py``), não por estas projeções.
"""

from __future__ import annotations

import xml.etree.ElementTree as ElementTree
from collections.abc import Callable, Mapping
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from nfse_sandbox.core import rules
from nfse_sandbox.core.ids import IdDpsInvalido
from nfse_sandbox.core.rules import (
    AliquotaNaoPermitidaNoSimples,
    AmbienteDivergente,
    Ator,
    AutorEventoDiferenteDoCertificado,
    CenarioEmissao,
    CenarioEvento,
    CompetenciaPosteriorAEmissao,
    ConjuntoJaEmitido,
    DpsIdDivergenteDaConcatenacao,
    EmissaoPorTomadorOuIntermediario,
    EmissaoPosteriorAoProcessamento,
    EmitenteSemEstabelecimentoNoMunicipio,
    EnderecoPrestadorInformado,
    InscricaoMunicipalSemComplemento,
    NfseInexistenteParaEvento,
    NomePrestadorInformado,
    ParametrizacaoMunicipal,
    PrazoCancelamentoExpirado,
    PrestadorIdentificadoPorNif,
    ProporcaoIssqnInconsistente,
    ValorAcimaDoLimiteDeCancelamento,
    ValoresIssqn,
    conferir_proporcao_issqn_do_documento,
    fatos_da_dps,
    fatos_do_pedido_evento,
    validar_emissao,
    validar_evento,
)
from nfse_sandbox.errors import CODIGOS_CONTRATO

pytestmark = pytest.mark.unit

_NS = 'xmlns="http://www.sped.fazenda.gov.br/nfse"'
_MUN = "3550308"
_CNPJ = "11222333000181"
_CNPJ_FILIAL = "11222333000182"
_CNPJ_TOMADOR = "99887766000155"
_CPF = "12345678901"
_CPF_OUTRO = "12345678902"
_FUSO = timezone(timedelta(hours=-3))
_AGORA = datetime(2026, 12, 5, 12, 0, 0, tzinfo=_FUSO)
# Chave de NFS-e de teste: 7+1+1+14+13+4+9+1 = 50 posições (o DV é de conta de `ids.py`).
_CHAVE = _MUN + "2" + "2" + _CNPJ + "0000000000100" + "2612" + "123456789" + "0"
_BM = "BM35503080400001"


def _id_dps(
    municipio: str, tipo_inscricao: str, inscricao: str, serie: str, numero: str
) -> str:
    return (
        "DPS"
        + municipio
        + tipo_inscricao
        + inscricao.zfill(14)
        + serie.zfill(5)
        + numero.zfill(15)
    )


def _dps(
    *,
    versao: str = "1.01",
    tp_amb: str = "2",
    dh_emi: str = "2026-12-01T12:00:00-03:00",
    serie: str = "1",
    numero: str = "100",
    competencia: str = "2026-12-01",
    tp_emit: str = "1",
    municipio: str = _MUN,
    c_trib_nac: str = "010101",
    tipo_identificacao: str = "CNPJ",
    inscricao_prestador: str = _CNPJ,
    im: str | None = None,
    x_nome: str | None = None,
    endereco_prestador: bool = False,
    op_simp_nac: str = "1",
    regime_apuracao: str | None = None,
    ret_issqn: str = "1",
    aliquota: str | None = None,
    beneficio: str | None = None,
    id_dps: str | None = None,
    valores_extra: str = "",
) -> str:
    """DPS 1.01 mínima: apenas os campos que as regras de emissão consultam."""
    tipo_inscricao = {"CNPJ": "2", "CPF": "1"}.get(tipo_identificacao, "1")
    identificador = id_dps or _id_dps(
        municipio, tipo_inscricao, inscricao_prestador, serie, numero
    )
    prest = f"<{tipo_identificacao}>{inscricao_prestador}</{tipo_identificacao}>"
    if im is not None:
        prest += f"<IM>{im}</IM>"
    if x_nome is not None:
        prest += f"<xNome>{x_nome}</xNome>"
    if endereco_prestador:
        # A regra consulta a presença do grupo; o conteúdo do endereço é irrelevante.
        prest += "<end><endNac><Aend>Rua de teste</Aend><UF>SP</UF></endNac></end>"
    reg_trib = f"<opSimpNac>{op_simp_nac}</opSimpNac>"
    if regime_apuracao is not None:
        reg_trib += f"<regApTribSN>{regime_apuracao}</regApTribSN>"
    reg_trib += "<regEspTrib>0</regEspTrib>"
    trib_mun = "<tribISSQN>1</tribISSQN>"
    if beneficio is not None:
        trib_mun += f"<BM><nBM>{beneficio}</nBM></BM>"
    trib_mun += f"<tpRetISSQN>{ret_issqn}</tpRetISSQN>"
    if aliquota is not None:
        trib_mun += f"<pAliq>{aliquota}</pAliq>"
    valores = (
        "<valores>"
        "<vServPrest><vServ>1000.00</vServ></vServPrest>"
        f"<trib><tribMun>{trib_mun}</tribMun></trib>"
        f"{valores_extra}"
        "</valores>"
    )
    return (
        f'<DPS {_NS} versao="{versao}">'
        f'<infDPS Id="{identificador}">'
        f"<tpAmb>{tp_amb}</tpAmb>"
        f"<dhEmi>{dh_emi}</dhEmi>"
        "<verAplic>SIMULADOR-TESTE</verAplic>"
        f"<serie>{serie}</serie>"
        f"<nDPS>{numero}</nDPS>"
        f"<dCompet>{competencia}</dCompet>"
        f"<tpEmit>{tp_emit}</tpEmit>"
        f"<cLocEmi>{municipio}</cLocEmi>"
        f"<prest>{prest}<regTrib>{reg_trib}</regTrib></prest>"
        f"<toma><CNPJ>{_CNPJ_TOMADOR}</CNPJ><xNome>Tomador de teste</xNome></toma>"
        f"<interm><CNPJ>{_CNPJ_TOMADOR}</CNPJ><xNome>Intermediário de teste</xNome></interm>"
        f"<serv><locPrest><cLocPrestacao>{municipio}</cLocPrestacao></locPrest>"
        f"<cServ><cTribNac>{c_trib_nac}</cTribNac>"
        "<xDescServ>Serviço de teste</xDescServ></cServ></serv>"
        f"{valores}"
        "</infDPS></DPS>"
    )


def _dps_me_epp_simples(
    op_simp_nac: str = "3",
    regime_apuracao: str | None = "1",
    ret_issqn: str = "1",
    beneficio: str | None = None,
) -> str:
    """DPS nas condições do E0625: ME/EPP do SN, apuração pelo SN, sem retenção, com alíquota."""
    return _dps(
        op_simp_nac=op_simp_nac,
        regime_apuracao=regime_apuracao,
        ret_issqn=ret_issqn,
        aliquota="2.00",
        beneficio=beneficio,
    )


def _parametrizacao(
    convenio_aderente_ambiente_nacional: bool = True,
    estabelecimento_no_municipio: bool = True,
    informacoes_complementares_no_cnc: bool = True,
    tipos_beneficio: Mapping[str, str] | None = None,
    prazo_cancelamento: timedelta | None = None,
    limite_valor_cancelamento: Decimal | None = None,
) -> ParametrizacaoMunicipal:
    return ParametrizacaoMunicipal(
        municipio=_MUN,
        convenio_aderente_ambiente_nacional=convenio_aderente_ambiente_nacional,
        estabelecimento_no_municipio=estabelecimento_no_municipio,
        informacoes_complementares_no_cnc=informacoes_complementares_no_cnc,
        tipos_beneficio=tipos_beneficio or {},
        prazo_cancelamento=prazo_cancelamento,
        limite_valor_cancelamento=limite_valor_cancelamento,
    )


def _cenario(
    agora: datetime = _AGORA,
    parametrizacao: ParametrizacaoMunicipal | None = None,
    conjunto_ja_emitido: bool = False,
) -> CenarioEmissao:
    return CenarioEmissao(
        agora=agora,
        parametrizacao=parametrizacao or _parametrizacao(),
        conjunto_ja_emitido=conjunto_ja_emitido,
    )


def _pedido(
    *,
    evento: str = "e101101",
    autor: str = "CNPJAutor",
    documento: str = _CNPJ,
    chave: str = _CHAVE,
) -> str:
    identificador = f' Id="PRE{chave}{evento[1:]}"'
    return (
        f'<pedRegEvento {_NS} versao="1.01">'
        f"<infPedReg{identificador}>"
        "<tpAmb>2</tpAmb>"
        "<verAplic>SIMULADOR-TESTE</verAplic>"
        "<dhEvento>2026-12-05T10:00:00-03:00</dhEvento>"
        f"<{autor}>{documento}</{autor}>"
        f"<chNFSe>{chave}</chNFSe>"
        f"<{evento}><xDesc>Evento de teste</xDesc><cMotivo>1</cMotivo>"
        f"<xMotivo>Erro na emissão</xMotivo></{evento}>"
        "</infPedReg></pedRegEvento>"
    )


def _nfse_persistida(
    *, dh_proc: str = "2026-12-01T12:00:00-03:00", v_liq: str = "1000.00"
) -> str:
    return (
        f'<NFSe {_NS} versao="1.01">'
        f'<infNFSe id="NFS{_CHAVE}">'
        f"<dhProc>{dh_proc}</dhProc>"
        f"<valores><vLiq>{v_liq}</vLiq></valores>"
        "</infNFSe></NFSe>"
    )


def _nfse_com_trio(v_bc: str, aliquota: str, v_issqn: str) -> str:
    return (
        f'<NFSe {_NS} versao="1.01"><infNFSe id="NFS{_CHAVE}">'
        f"<valores><vBC>{v_bc}</vBC><pAliqAplic>{aliquota}</pAliqAplic>"
        f"<vISSQN>{v_issqn}</vISSQN></valores></infNFSe></NFSe>"
    )


def _cenario_evento(
    *,
    agora: datetime = _AGORA,
    nfse_xml: str | None = None,
    prazo_cancelamento: timedelta | None = None,
    limite_valor_cancelamento: Decimal | None = None,
) -> CenarioEvento:
    return CenarioEvento(
        agora=agora,
        parametrizacao=_parametrizacao(
            prazo_cancelamento=prazo_cancelamento,
            limite_valor_cancelamento=limite_valor_cancelamento,
        ),
        nfse_xml=_nfse_persistida() if nfse_xml is None else nfse_xml,
    )


def _codigo_de(erro: pytest.ExceptionInfo[ValueError]) -> str:
    codigo = getattr(erro.value, "codigo", None)
    assert isinstance(codigo, str)
    return codigo


# ---------------------------------------------------------------------------- caso feliz
def test_dps_de_homologacao_passa_todas_as_regras_de_emissao():
    assert validar_emissao(_dps(), _cenario()) is None


def test_id_dps_tem_as_larguras_fixas_da_concatenacao():
    esperado = "DPS355030821122233300018100001000000000000100"
    assert _id_dps(_MUN, "2", _CNPJ, "1", "100") == esperado
    assert len(esperado) == 45


def test_pedido_de_cancelamento_regular_passa_todas_as_regras_de_evento():
    assert validar_evento(_pedido(), Ator(documento=_CNPJ), _cenario_evento()) is None


def test_xml_malformado_propaga_sem_captura_nem_codigo_forjado():
    with pytest.raises(ElementTree.ParseError):
        validar_emissao("<DPS versao='1.01'>", _cenario())


# ------------------------------------------------------------------- exceções × catálogo
def test_toda_rejeicao_de_regra_usa_codigo_do_catalogo_do_contrato():
    rejeicoes = {
        obj.codigo
        for obj in vars(rules).values()
        if isinstance(obj, type)
        and issubclass(obj, rules.RejeicaoDeRegra)
        and obj is not rules.RejeicaoDeRegra
    }
    assert rejeicoes == {
        "E0004",
        "E0006",
        "E0008",
        "E0014",
        "E0015",
        "E2241",
        "E2243",
        "E2244",
        "E2245",
        "E0084",
        "E0112",
        "E0120",
        "E0121",
        "E0128",
        "E0625",
        "E0812",
        "E0822",
        "E0823",
        "E1289",
        "E1831",
        "E9996",
    }
    assert rejeicoes <= CODIGOS_CONTRATO


def test_rejeicao_carrega_o_motivo_que_vira_complemento_na_borda():
    with pytest.raises(AmbienteDivergente) as erro:
        validar_emissao(_dps(tp_amb="1"), _cenario())
    assert erro.value.motivo == str(erro.value)


# ------------------------------------------------------------------ insumos congelados
def test_cenario_exige_agora_com_fuso_horario():
    with pytest.raises(ValueError):
        CenarioEmissao(
            agora=datetime(2026, 12, 5, 12, 0, 0), parametrizacao=_parametrizacao()
        )


def test_parametrizacao_e_congelada_e_copia_os_beneficios_informados():
    beneficios = {_BM: "1"}
    param = ParametrizacaoMunicipal(municipio=_MUN, tipos_beneficio=beneficios)
    campo = "municipio"
    with pytest.raises(FrozenInstanceError):
        setattr(param, campo, "0000000")
    beneficios["BM35503080400002"] = "4"
    assert "BM35503080400002" not in param.tipos_beneficio


def test_parametrizacao_rejeita_prazo_de_cancelamento_negativo():
    with pytest.raises(ValueError):
        _parametrizacao(prazo_cancelamento=timedelta(days=-1))


def test_parametrizacao_rejeita_limite_de_valor_negativo():
    with pytest.raises(ValueError):
        _parametrizacao(limite_valor_cancelamento=Decimal(-1))


@pytest.mark.parametrize("documento", ["", "   ", "123", "1" * 12])
def test_ator_rejeita_documento_fora_de_cpf_ou_cnpj(documento: str) -> None:
    with pytest.raises(ValueError):
        Ator(documento=documento)


def test_base_do_ator_sao_as_oito_primeiras_posicoes_do_cnpj():
    assert Ator(documento=_CNPJ).base == _CNPJ[:8]
    assert Ator(documento=_CPF).base == _CPF


# ------------------------------------------------------------------ E0006, E0008, E0015
def test_e0006_quando_tpamb_diverge_do_ambiente_do_simulador():
    with pytest.raises(AmbienteDivergente) as erro:
        validar_emissao(_dps(tp_amb="1"), _cenario())
    assert _codigo_de(erro) == "E0006"
    assert erro.value.tp_amb == "1"


def test_e0008_quando_dhemi_e_posterior_ao_instante_injetado():
    with pytest.raises(EmissaoPosteriorAoProcessamento) as erro:
        validar_emissao(_dps(dh_emi="2026-12-06T12:00:00-03:00"), _cenario())
    assert _codigo_de(erro) == "E0008"


def test_e0008_nao_dispara_quando_dhemi_iguala_o_processamento():
    assert validar_emissao(_dps(dh_emi=_AGORA.isoformat()), _cenario()) is None


def test_e0008_compara_apenas_com_o_agora_injetado_nunca_com_o_relogio():
    ontem = _AGORA - timedelta(days=1)
    assert (
        validar_emissao(_dps(dh_emi=ontem.isoformat()), _cenario(agora=_AGORA)) is None
    )


def test_e0015_quando_a_competencia_e_posterior_a_emissao():
    with pytest.raises(CompetenciaPosteriorAEmissao) as erro:
        validar_emissao(_dps(competencia="2026-12-02"), _cenario())
    assert _codigo_de(erro) == "E0015"


def test_e0015_nao_dispara_com_a_competencia_do_dia_da_emissao():
    assert validar_emissao(_dps(competencia="2026-12-01"), _cenario()) is None


# ------------------------------------------------------------------------------- E0004
def test_e0004_quando_o_id_diverge_da_concatenacao_dos_campos():
    com_serie_trocada = _id_dps(_MUN, "2", _CNPJ, "9", "100")
    with pytest.raises(DpsIdDivergenteDaConcatenacao) as erro:
        validar_emissao(_dps(id_dps=com_serie_trocada), _cenario())
    assert _codigo_de(erro) == "E0004"
    assert erro.value.esperado == _id_dps(_MUN, "2", _CNPJ, "1", "100")


def test_e0004_quando_a_serie_do_id_nao_e_a_serie_informada():
    with pytest.raises(DpsIdDivergenteDaConcatenacao):
        validar_emissao(
            _dps(serie="9", id_dps=_id_dps(_MUN, "2", _CNPJ, "1", "100")), _cenario()
        )


def test_e0004_quando_o_tipo_de_inscricao_do_id_nao_corresponde_a_inscricao():
    with pytest.raises(DpsIdDivergenteDaConcatenacao) as erro:
        validar_emissao(_dps(id_dps=_id_dps(_MUN, "1", _CNPJ, "1", "100")), _cenario())
    esperado = erro.value.esperado
    assert esperado is not None
    assert esperado == _id_dps(_MUN, "2", _CNPJ, "1", "100")


def test_e0004_quando_o_id_nao_tem_a_forma_do_leiaute():
    with pytest.raises(IdDpsInvalido) as erro:
        validar_emissao(_dps(id_dps="DPS123"), _cenario())
    assert _codigo_de(erro) == "E0004"


def test_e0004_completa_o_cpf_com_zeros_a_esquerda_na_inscricao_federal():
    assert (
        validar_emissao(
            _dps(tipo_identificacao="CPF", inscricao_prestador=_CPF), _cenario()
        )
        is None
    )


def test_e0004_exige_inscricao_federal_para_formar_a_concatenacao():
    # Sem CNPJ/CPF no emitente não há concatenação a conferir: rejeita com E0004.
    dps = _dps(
        tipo_identificacao="cNaoNIF",
        inscricao_prestador="0",
        id_dps=_id_dps(_MUN, "2", _CNPJ, "1", "100"),
    )
    with pytest.raises(DpsIdDivergenteDaConcatenacao) as erro:
        validar_emissao(dps, _cenario())
    assert erro.value.esperado is None


def test_versao_do_documento_sem_leiaute_conhecido_nao_forja_codigo():
    with pytest.raises(rules.DocumentoInconsistente) as erro:
        validar_emissao(_dps(versao="1.03"), _cenario())
    assert not hasattr(erro.value, "codigo")


# ------------------------------------------------------------------------------- E9996
@pytest.mark.parametrize("tp_emit", ["2", "3"])
def test_e9996_quem_emite_nao_e_o_prestador(tp_emit: str) -> None:
    with pytest.raises(EmissaoPorTomadorOuIntermediario) as erro:
        validar_emissao(_dps(tp_emit=tp_emit), _cenario())
    assert _codigo_de(erro) == "E9996"


# --------------------------------------------------------------- E0112, E0121, E0128
def test_e0112_quando_o_prestador_emitente_e_identificado_por_nif():
    with pytest.raises(PrestadorIdentificadoPorNif) as erro:
        validar_emissao(
            _dps(tipo_identificacao="NIF", inscricao_prestador="12345678"), _cenario()
        )
    assert _codigo_de(erro) == "E0112"
    assert erro.value.nif == "12345678"


def test_e0121_quando_o_prestador_emitente_informa_o_proprio_nome():
    with pytest.raises(NomePrestadorInformado) as erro:
        validar_emissao(_dps(x_nome="Prestador de teste"), _cenario())
    assert _codigo_de(erro) == "E0121"
    assert erro.value.nome == "Prestador de teste"


def test_e0128_quando_o_prestador_emitente_informa_o_proprio_endereco():
    with pytest.raises(EnderecoPrestadorInformado) as erro:
        validar_emissao(_dps(endereco_prestador=True), _cenario())
    assert _codigo_de(erro) == "E0128"


def test_im_do_prestador_emitente_nao_e_endereco_nem_nome():
    # IM tem regra própria (E0120) e o endereço do tomador não é o do prestador.
    assert validar_emissao(_dps(im="12345"), _cenario()) is None


# --------------------------------------------------------------------- E0084, E0120 (cenário)
def test_e0084_quando_o_emitente_nao_tem_estabelecimento_no_municipio():
    param = _parametrizacao(estabelecimento_no_municipio=False)
    with pytest.raises(EmitenteSemEstabelecimentoNoMunicipio) as erro:
        validar_emissao(_dps(), _cenario(parametrizacao=param))
    assert _codigo_de(erro) == "E0084"
    assert (erro.value.inscricao, erro.value.municipio) == (_CNPJ, _MUN)


def test_e0084_nao_se_aplica_a_emissao_por_cpf():
    # A fonte fala em "CNPJ do emitente prestador"; o mesmo cenário não alcança CPF.
    param = _parametrizacao(estabelecimento_no_municipio=False)
    dps = _dps(tipo_identificacao="CPF", inscricao_prestador=_CPF)
    assert validar_emissao(dps, _cenario(parametrizacao=param)) is None


@pytest.mark.parametrize("op_simp_nac", ["2", "3"])
@pytest.mark.parametrize("c_trib_nac", ["990201", "990501"])
def test_e0084_exceto_mei_e_me_epp_com_tributacao_nacional_da_lista(
    op_simp_nac: str, c_trib_nac: str
) -> None:
    param = _parametrizacao(estabelecimento_no_municipio=False)
    dps = _dps(op_simp_nac=op_simp_nac, c_trib_nac=c_trib_nac)
    assert validar_emissao(dps, _cenario(parametrizacao=param)) is None


def test_e0084_fora_da_lista_de_tributacao_nao_ha_excecao():
    param = _parametrizacao(estabelecimento_no_municipio=False)
    with pytest.raises(EmitenteSemEstabelecimentoNoMunicipio):
        validar_emissao(
            _dps(op_simp_nac="3", c_trib_nac="010101"), _cenario(parametrizacao=param)
        )


def test_e0120_quando_o_im_nao_tem_informacoes_complementares_no_cnc():
    param = _parametrizacao(informacoes_complementares_no_cnc=False)
    with pytest.raises(InscricaoMunicipalSemComplemento) as erro:
        validar_emissao(_dps(im="54321"), _cenario(parametrizacao=param))
    assert _codigo_de(erro) == "E0120"
    assert erro.value.im == "54321"


def test_e0120_nao_dispara_havendo_informacoes_complementares():
    assert validar_emissao(_dps(im="54321"), _cenario()) is None


def test_e0120_nao_dispara_sem_im_informado():
    param = _parametrizacao(informacoes_complementares_no_cnc=False)
    assert validar_emissao(_dps(), _cenario(parametrizacao=param)) is None


# ------------------------------------------------------------------------------- E0625
def test_e0625_quando_aliquota_e_informada_para_me_epp_do_simples_sem_retencao():
    with pytest.raises(AliquotaNaoPermitidaNoSimples) as erro:
        validar_emissao(_dps_me_epp_simples(), _cenario())
    assert _codigo_de(erro) == "E0625"
    assert erro.value.aliquota == Decimal("2.00")


def test_e0625_sem_aliquota_informada_nao_ha_o_que_vedar():
    assert (
        validar_emissao(_dps(op_simp_nac="3", regime_apuracao="1"), _cenario()) is None
    )


_VARIANTES_E0625: dict[str, Callable[[], str]] = {
    "nao_optante": lambda: _dps_me_epp_simples(op_simp_nac="1"),
    "mei": lambda: _dps_me_epp_simples(op_simp_nac="2"),
    "issqn_por_fora_do_sn": lambda: _dps_me_epp_simples(regime_apuracao="2"),
    "apuracao_por_fora_do_sn": lambda: _dps_me_epp_simples(regime_apuracao="3"),
    "retencao_pelo_tomador": lambda: _dps_me_epp_simples(ret_issqn="2"),
}


@pytest.mark.parametrize("variante", sorted(_VARIANTES_E0625))
def test_e0625_exige_as_cinco_condicoes_simultaneamente(variante: str) -> None:
    assert validar_emissao(_VARIANTES_E0625[variante](), _cenario()) is None


def test_e0625_nao_dispara_quando_o_convenio_nao_esta_aderente_ao_ambiente_nacional():
    param = _parametrizacao(convenio_aderente_ambiente_nacional=False)
    assert (
        validar_emissao(_dps_me_epp_simples(), _cenario(parametrizacao=param)) is None
    )


@pytest.mark.parametrize("tipo", ["1", "4"])
def test_e0625_nao_dispara_com_beneficio_de_isencao_ou_aliquota_diferenciada(
    tipo: str,
) -> None:
    param = _parametrizacao(tipos_beneficio={_BM: tipo})
    dps = _dps_me_epp_simples(beneficio=_BM)
    assert validar_emissao(dps, _cenario(parametrizacao=param)) is None


@pytest.mark.parametrize("tipo", ["2", "3"])
def test_e0625_dispara_com_beneficio_de_reducao_da_base_de_calculo(tipo: str) -> None:
    param = _parametrizacao(tipos_beneficio={_BM: tipo})
    dps = _dps_me_epp_simples(beneficio=_BM)
    with pytest.raises(AliquotaNaoPermitidaNoSimples):
        validar_emissao(dps, _cenario(parametrizacao=param))


def test_e0625_dispara_para_beneficio_nao_parametrizado_no_municipio():
    dps = _dps_me_epp_simples(beneficio="BM35503080400099")
    with pytest.raises(AliquotaNaoPermitidaNoSimples):
        validar_emissao(dps, _cenario())


# ------------------------------------------------------------------------------- E1289
def test_e1289_quando_vissqn_difere_de_vbc_veze_aliquota():
    with pytest.raises(ProporcaoIssqnInconsistente) as erro:
        conferir_proporcao_issqn_do_documento(
            _nfse_com_trio("1000.00", "2.00", "25.00")
        )
    assert _codigo_de(erro) == "E1289"
    assert erro.value.esperado == Decimal("20.00")


def test_e1289_nao_dispara_quando_a_proporcao_confere():
    assert (
        conferir_proporcao_issqn_do_documento(
            _nfse_com_trio("1000.00", "2.00", "20.00")
        )
        is None
    )


def test_e1289_arredonda_meio_para_cima_o_produto_da_base_pela_aliquota():
    # 999.99 × 2.00 / 100 = 19.9998 → 20.00 (a fonte não fixa o arredondamento).
    assert (
        conferir_proporcao_issqn_do_documento(_nfse_com_trio("999.99", "2.00", "20.00"))
        is None
    )
    with pytest.raises(ProporcaoIssqnInconsistente):
        conferir_proporcao_issqn_do_documento(_nfse_com_trio("999.99", "2.00", "19.99"))


def test_e1289_tambem_avalia_o_grupo_valores_de_uma_dps_que_o_carregue():
    trio = "<vBC>1000.00</vBC><pAliqAplic>2.00</pAliqAplic><vISSQN>25.00</vISSQN>"
    with pytest.raises(ProporcaoIssqnInconsistente):
        validar_emissao(_dps(valores_extra=trio), _cenario())


def test_e1289_exige_o_trio_completo_para_ser_avaliado():
    incompleto = "<vBC>1000.00</vBC><vISSQN>25.00</vISSQN>"
    assert validar_emissao(_dps(valores_extra=incompleto), _cenario()) is None
    assert fatos_da_dps(_dps(valores_extra=incompleto)).valores_issqn is None


def test_valores_issqn_rejeita_valores_negativos():
    with pytest.raises(ValueError):
        ValoresIssqn(Decimal(-1), Decimal("2.00"), Decimal("0.00"))


# ------------------------------------------------------------------------------- E0014
def test_e0014_quando_ja_existe_nfse_para_o_conjunto_da_dps():
    with pytest.raises(ConjuntoJaEmitido) as erro:
        validar_emissao(_dps(), _cenario(conjunto_ja_emitido=True))
    assert _codigo_de(erro) == "E0014"
    assert erro.value.conjunto == ("1", "100", _MUN, _CNPJ)


def test_e0014_nao_dispara_para_conjunto_nunca_emitido():
    assert validar_emissao(_dps(), _cenario(conjunto_ja_emitido=False)) is None


# --------------------------------------------------------- E1831, E0812, E0822, E0823
def test_e1831_quando_a_nfse_indicada_nao_existe_no_adn():
    cena = CenarioEvento(agora=_AGORA, parametrizacao=_parametrizacao(), nfse_xml=None)
    with pytest.raises(NfseInexistenteParaEvento) as erro:
        validar_evento(_pedido(), Ator(documento=_CNPJ), cena)
    assert _codigo_de(erro) == "E1831"
    assert erro.value.chave == _CHAVE


def test_e0812_quando_o_autor_nao_corresponde_a_base_do_certificado():
    with pytest.raises(AutorEventoDiferenteDoCertificado) as erro:
        validar_evento(
            _pedido(documento=_CNPJ_TOMADOR), Ator(documento=_CNPJ), _cenario_evento()
        )
    assert _codigo_de(erro) == "E0812"


def test_e0812_compara_apenas_a_base_de_oito_posicoes_do_cnpj():
    # Matriz × filial: mesma base (Anexo II!D27 — "Verificar apenas o CNPJ base").
    pedido = _pedido(documento=_CNPJ_FILIAL)
    assert validar_evento(pedido, Ator(documento=_CNPJ), _cenario_evento()) is None


def test_e0812_com_cpf_exige_igualdade_exata():
    ator = Ator(documento=_CPF)
    cena = _cenario_evento()
    assert validar_evento(_pedido(autor="CPFAutor", documento=_CPF), ator, cena) is None
    with pytest.raises(AutorEventoDiferenteDoCertificado):
        validar_evento(_pedido(autor="CPFAutor", documento=_CPF_OUTRO), ator, cena)


def test_e0812_dispara_entre_inscricoes_de_tipos_diferentes():
    with pytest.raises(AutorEventoDiferenteDoCertificado):
        validar_evento(
            _pedido(autor="CPFAutor", documento=_CPF),
            Ator(documento=_CNPJ),
            _cenario_evento(),
        )


def test_e0822_quando_o_prazo_de_cancelamento_expirou():
    cena = _cenario_evento(prazo_cancelamento=timedelta(days=3))
    with pytest.raises(PrazoCancelamentoExpirado) as erro:
        validar_evento(_pedido(), Ator(documento=_CNPJ), cena)
    assert _codigo_de(erro) == "E0822"
    assert erro.value.prazo == timedelta(days=3)


def test_e0822_nao_dispara_dentro_do_prazo_parametrizado():
    tres_dias_depois = datetime(2026, 12, 4, 12, 0, 0, tzinfo=_FUSO)
    cena = CenarioEvento(
        agora=tres_dias_depois,
        parametrizacao=_parametrizacao(prazo_cancelamento=timedelta(days=3)),
        nfse_xml=_nfse_persistida(),
    )
    assert validar_evento(_pedido(), Ator(documento=_CNPJ), cena) is None


def test_e0822_sem_prazo_parametrizado_nao_ha_limite_a_violar():
    assert validar_evento(_pedido(), Ator(documento=_CNPJ), _cenario_evento()) is None


def test_e0822_alcancia_tambem_o_cancelamento_por_substituicao():
    cena = _cenario_evento(prazo_cancelamento=timedelta(days=1))
    with pytest.raises(PrazoCancelamentoExpirado):
        validar_evento(_pedido(evento="e105102"), Ator(documento=_CNPJ), cena)


def test_e0822_e_e0823_nao_se_aplicam_a_evento_que_nao_e_cancelamento():
    cena = _cenario_evento(
        prazo_cancelamento=timedelta(days=1), limite_valor_cancelamento=Decimal("1.00")
    )
    assert (
        validar_evento(_pedido(evento="e202201"), Ator(documento=_CNPJ), cena) is None
    )


def test_e0823_quando_o_valor_da_nfse_excede_o_limite_de_cancelamento():
    cena = _cenario_evento(limite_valor_cancelamento=Decimal("500.00"))
    with pytest.raises(ValorAcimaDoLimiteDeCancelamento) as erro:
        validar_evento(_pedido(), Ator(documento=_CNPJ), cena)
    assert _codigo_de(erro) == "E0823"
    assert (erro.value.valor, erro.value.limite) == (
        Decimal("1000.00"),
        Decimal("500.00"),
    )


def test_e0823_nao_dispara_ate_o_limite_exato():
    cena = _cenario_evento(limite_valor_cancelamento=Decimal("1000.00"))
    assert validar_evento(_pedido(), Ator(documento=_CNPJ), cena) is None


def test_e0823_sem_limite_parametrizado_nao_ha_o_que_ultrapassar():
    assert validar_evento(_pedido(), Ator(documento=_CNPJ), _cenario_evento()) is None


# --------------------------------------------------------------------------- projeção
def test_fatos_da_dps_projetam_os_campos_que_as_regras_consultam():
    fatos = fatos_da_dps(_dps(im="54321", aliquota="2.00", beneficio=_BM))
    assert (fatos.versao, fatos.tp_amb, fatos.tp_emit) == ("1.01", "2", "1")
    assert (fatos.identificacao_prestador, fatos.documento_prestador) == ("CNPJ", _CNPJ)
    assert (fatos.tipo_inscricao_emitente, fatos.documento_emitente) == ("2", _CNPJ)
    assert fatos.municipio_emissor == _MUN
    assert fatos.competencia.isoformat() == "2026-12-01"
    assert fatos.dh_emi.utcoffset() == timedelta(hours=-3)
    assert (fatos.inscricao_municipal, fatos.beneficio_numero) == ("54321", _BM)
    assert fatos.aliquota == Decimal("2.00")
    assert (fatos.op_simp_nac, fatos.regime_apuracao_sn, fatos.tipo_retencao_issqn) == (
        "1",
        None,
        "1",
    )
    assert fatos.nif_informado is False
    assert fatos.nome_prestador is None
    assert fatos.endereco_prestador_informado is False
    assert fatos.id_dps == _id_dps(_MUN, "2", _CNPJ, "1", "100")


def test_fatos_da_dps_seguem_o_grupo_do_emitente_apontado_por_tpemit():
    fatos = fatos_da_dps(_dps(tp_emit="2"))
    assert (fatos.tipo_inscricao_emitente, fatos.documento_emitente) == (
        "2",
        _CNPJ_TOMADOR,
    )


def test_fatos_do_pedido_projetam_autor_chave_e_codigo_do_evento():
    fatos = fatos_do_pedido_evento(
        _pedido(evento="e105102", autor="CPFAutor", documento=_CPF)
    )
    assert (fatos.versao, fatos.tipo_autor, fatos.documento_autor) == (
        "1.01",
        "CPF",
        _CPF,
    )
    assert (fatos.codigo_evento, fatos.chave_nfse, fatos.eh_cancelamento) == (
        "105102",
        _CHAVE,
        True,
    )


def test_pedido_sem_evento_e_documento_inconsistente():
    sem_evento = _pedido().replace("<e101101>", "<x>").replace("</e101101>", "</x>")
    with pytest.raises(rules.DocumentoInconsistente):
        fatos_do_pedido_evento(sem_evento)


def test_pedido_sem_cnpj_ou_cpf_autor_e_documento_inconsistente():
    with pytest.raises(rules.DocumentoInconsistente):
        fatos_do_pedido_evento(_pedido(autor="NIFAutor"))


def test_ordem_de_verificacao_rejeita_primeiro_o_ambiente():
    # tpAmb=1 + dhEmi futura + tomador emitindo: sempre E0006, determinístico.
    with pytest.raises(AmbienteDivergente):
        validar_emissao(
            _dps(tp_amb="1", dh_emi="2027-01-01T00:00:00-03:00", tp_emit="2"),
            _cenario(),
        )


# --------------------------------------------------------------- autorização de consulta
def _ator(documento: str = _CNPJ) -> Ator:
    return Ator(documento=documento)


def test_consulta_sem_parametro_e_autorizada_pelo_certificado():
    autorizada = rules.autorizar_distribuicao(_ator(), None, None)

    assert autorizada.inscricao == _CNPJ
    assert autorizada.tipo_consulta == "InscricaoCertificado"


def test_cnpj_igual_ao_certificado_nao_precisa_de_base():
    autorizada = rules.autorizar_distribuicao(_ator(), _CNPJ, None)

    assert autorizada.tipo_consulta == "InscricaoCertificado"


def test_cnpj_de_mesma_base_consulta_o_estabelecimento_como_cnpj_base():
    autorizada = rules.autorizar_distribuicao(_ator(), _CNPJ_FILIAL, None)

    assert autorizada.inscricao == _CNPJ_FILIAL
    assert autorizada.tipo_consulta == "CnpjBase"


def test_cnpj_de_base_divergente_levanta_e2243():
    with pytest.raises(rules.CnpjBaseDivergente) as erro:
        rules.autorizar_distribuicao(_ator(), _CNPJ_TOMADOR, None)

    assert erro.value.codigo == "E2243"
    assert erro.value.cnpj_consulta == _CNPJ_TOMADOR


def test_cnpj_e_cpf_juntos_levanta_e2244():
    with pytest.raises(rules.CnpjECpfNaConsulta) as erro:
        rules.autorizar_distribuicao(_ator(), _CNPJ_FILIAL, _CPF)

    assert erro.value.codigo == "E2244"


def test_cpf_do_certificado_e_autorizado_e_o_de_terceiro_levanta_e2245():
    assert rules.autorizar_distribuicao(_ator(_CPF), _CPF, None).tipo_consulta == (
        "InscricaoCertificado"
    )
    with pytest.raises(rules.ProcuracaoInexistente) as erro:
        rules.autorizar_distribuicao(_ator(_CPF), None, _CPF_OUTRO)

    assert erro.value.codigo == "E2245"


def test_inscricao_autorizada_e_congelada_e_rejeita_tipo_inesperado():
    autorizada = rules.InscricaoAutorizada(_CNPJ, "InscricaoCertificado")

    campo = "inscricao"
    with pytest.raises(FrozenInstanceError):
        setattr(autorizada, campo, _CNPJ_FILIAL)
    with pytest.raises(ValueError, match="tipo_consulta"):
        rules.InscricaoAutorizada(_CNPJ, "Procuracao")


def test_referencia_da_chave_acesta_mesma_base_e_rejeita_terceiro_com_e2241():
    assert rules.conferir_referencia_da_chave(_ator(), _CNPJ_FILIAL) is None

    with pytest.raises(rules.ChaveNaoReferenciaSolicitante) as erro:
        rules.conferir_referencia_da_chave(_ator(), _CNPJ_TOMADOR)

    assert erro.value.codigo == "E2241"


def test_titularidade_da_consulta_rejeita_terceiro_sem_codigo_forjado():
    assert rules.conferir_titularidade_da_consulta(_ator(), _CNPJ_FILIAL) is None

    with pytest.raises(rules.AcessoDeTerceiro) as erro:
        rules.conferir_titularidade_da_consulta(_ator(), _CNPJ_TOMADOR)

    assert not hasattr(erro.value, "codigo")
    assert erro.value.inscricao == _CNPJ_TOMADOR


def test_base_de_cnpj_nao_confunde_inscricoes_de_larguras_diferentes():
    # Um CPF de 11 posições jamais "tem a base" de um CNPJ de 14.
    with pytest.raises(rules.AcessoDeTerceiro):
        rules.conferir_titularidade_da_consulta(_ator(_CPF), _CNPJ)


# ------------------------------------------------------------------ projeção da substituição
def _dps_substituindo(*, chave: str, versao: str = "1.01") -> str:
    """DPS com ``infDPS/subst`` — o gatilho do ``105102`` que a borda precisa reconhecer."""
    subst = (
        f"<subst><chSubstda>{chave}</chSubstda><cMotivo>01</cMotivo>"
        "<xMotivo>Erro na prestação</xMotivo></subst>"
    )
    return _dps(versao=versao).replace("</infDPS>", f"{subst}</infDPS>")


def test_dps_sem_subst_nao_projet_chave_substituida():
    assert fatos_da_dps(_dps()).chave_substituida is None


def test_dps_com_subst_projet_chave_substituida_sem_conferir_dv():
    fato = fatos_da_dps(_dps_substituindo(chave="1" * 50))

    assert fato.chave_substituida == "1" * 50


def test_fatos_da_dps_de_102_tambem_projet_a_substituicao():
    fato = fatos_da_dps(_dps_substituindo(versao="1.02", chave="1" * 50))

    assert fato.chave_substituida == "1" * 50
