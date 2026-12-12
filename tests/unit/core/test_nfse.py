"""Testes unitários do builder da NFS-e (core/nfse.py).

Cobrem o contrato da task T06 — herança do ``@versao`` literal da DPS, chave formada com DV válido
e coerente com o documento, rejeição explícita do leiaute 1.02 e XML bem-formado — sempre com
``xml.etree``, sem ``lxml``. A aritmética de ``infNFSe/valores`` (o trio que o ``E1289`` confere no
documento gerado) e as invariantes de ``InfosEmissao`` também são daqui.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ElementTree
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import pytest

from nfse_sandbox.core.ids import (
    Chave,
    ChaveDivergente,
    LacunaDvNaoDocumentada,
    LacunaMapeamentoAlfanumerico,
    Leiaute,
)
from nfse_sandbox.core.nfse import (
    ChaveDivergenteDaDps,
    DpsInaptaParaEmissao,
    EmitenteRepresentante,
    EnderecoEmitente,
    InfosEmissao,
    LeiauteEmissaoNaoSuportado,
    SaidaForaDoLeiaute,
    construir_nfse,
)
from nfse_sandbox.core.rules import (
    ProporcaoIssqnInconsistente,
    conferir_proporcao_issqn_do_documento,
)

pytestmark = pytest.mark.unit

_NS = 'xmlns="http://www.sped.fazenda.gov.br/nfse"'
_SPED = "{http://www.sped.fazenda.gov.br/nfse}"
_MUN = "3550308"
_MUN_OUTRO = "2507507"
_CNPJ = "11222333000181"
_CNPJ_OUTRO = "99887766000150"
_CNPJ_ALFANUMERICO = "12ABC34501DE35"
_CPF = "12345678901"
_FUSO = timezone(timedelta(hours=-3))
_PROCESSADO = datetime(2026, 12, 5, 12, 0, 0, tzinfo=_FUSO)
# Sequência de ``TCInfNFSe`` para os campos que este builder sempre emite.
_SEQUENCIA_BASICA = (
    "xLocEmi",
    "xLocPrestacao",
    "nNFSe",
    "xTribNac",
    "verAplic",
    "ambGer",
    "tpEmis",
    "cStat",
    "dhProc",
    "nDFSe",
    "emit",
    "valores",
    "DPS",
)


def _corpo(
    *,
    municipio: str = _MUN,
    ambiente: str = "2",
    tipo_inscricao: str = "2",
    inscricao: str | None = None,
    numero_nfse: str = "0000000000100",
    ano_mes: str = "2612",
    codigo_numerico: str = "123456789",
) -> str:
    """As 49 posições da chave (sem ``NFS`` e sem DV); o padrão aqui rende DV ``6``."""
    documento = inscricao or (_CNPJ if tipo_inscricao == "2" else _CPF)
    return (
        municipio
        + ambiente
        + tipo_inscricao
        + documento.zfill(14)
        + numero_nfse
        + ano_mes
        + codigo_numerico
    )


def _corpo_102(
    *,
    serie: str = "00001",
    codigo_aleatorio: str = "0000",
    municipio: str = _MUN,
    ambiente: str = "2",
    tipo_inscricao: str = "2",
    inscricao: str | None = None,
    numero_nfse: str = "0000000000100",
    ano_mes: str = "2612",
) -> str:
    """As 49 posições 1.02: ``Série`` (5) + ``Cód.Aleat.`` (4); padrão com DV ``4``."""
    documento = inscricao or (_CNPJ if tipo_inscricao == "2" else _CPF)
    return (
        municipio
        + ambiente
        + tipo_inscricao
        + documento.zfill(14)
        + numero_nfse
        + ano_mes
        + serie
        + codigo_aleatorio
    )


def _dps(
    *,
    versao: str | None = "1.01",
    municipio: str = _MUN,
    tipo_identificacao: str = "CNPJ",
    inscricao: str = _CNPJ,
    dh_emi: str = "2026-12-01T12:00:00-03:00",
    im: str | None = None,
    fone: str | None = None,
    email: str | None = None,
    v_serv: str = "1000.00",
    descontos: str = "",
    deducoes: str = "",
    beneficio: str = "",
    retencoes: str = "",
    tipo_retencao: str = "1",
    aliquota: str | None = "2.00",
) -> str:
    """DPS 1.01 com os grupos que o builder lê; ``pAliq`` declarado difere da parametrização."""
    tipo_inscricao = "2" if tipo_identificacao == "CNPJ" else "1"
    identificador = (
        f"DPS{municipio}{tipo_inscricao}{inscricao.zfill(14)}{'00001'}{'0' * 12}100"
    )
    prest = f"<{tipo_identificacao}>{inscricao}</{tipo_identificacao}>"
    if im is not None:
        prest += f"<IM>{im}</IM>"
    if fone is not None:
        prest += f"<fone>{fone}</fone>"
    if email is not None:
        prest += f"<email>{email}</email>"
    prest += "<regTrib><opSimpNac>1</opSimpNac><regEspTrib>0</regEspTrib></regTrib>"
    trib_mun = (
        f"<tribISSQN>1</tribISSQN>{beneficio}<tpRetISSQN>{tipo_retencao}</tpRetISSQN>"
    )
    if aliquota is not None:
        trib_mun += f"<pAliq>{aliquota}</pAliq>"
    atributo = "" if versao is None else f' versao="{versao}"'
    return (
        f"<DPS {_NS}{atributo}>"
        f'<infDPS Id="{identificador}">'
        "<tpAmb>2</tpAmb>"
        f"<dhEmi>{dh_emi}</dhEmi>"
        "<verAplic>CONTRIBUINTE-1.0</verAplic>"
        "<serie>1</serie>"
        "<nDPS>100</nDPS>"
        "<dCompet>2026-11-30</dCompet>"
        "<tpEmit>1</tpEmit>"
        f"<cLocEmi>{municipio}</cLocEmi>"
        f"<prest>{prest}</prest>"
        "<serv><locPrest><cLocPrestacao>{municipio}</cLocPrestacao></locPrest>"
        "<cServ><cTribNac>010101</cTribNac><xDescServ>Serviço de teste</xDescServ>"
        "</cServ></serv>"
        "<valores>"
        f"<vServPrest><vServ>{v_serv}</vServ></vServPrest>"
        f"{descontos}{deducoes}"
        f"<trib><tribMun>{trib_mun}</tribMun>{retencoes}"
        "<totTrib><indTotTrib>0</indTotTrib></totTrib></trib>"
        "</valores>"
        "</infDPS></DPS>"
    )


def _sem_grupo(dps: str, nome: str) -> str:
    """Remove um grupo inteiro da DPS — simula o documento sem o campo obrigatório."""
    abertura = re.search(rf"<{nome}(?:\s[^>]*)?>", dps)
    if abertura is None:
        raise AssertionError(f"DPS de teste sem o grupo {nome}")
    fechamento = f"</{nome}>"
    fim = dps.index(fechamento) + len(fechamento)
    return dps[: abertura.start()] + dps[fim:]


def _endereco(**mudanca: Any) -> EnderecoEmitente:
    base: dict[str, Any] = {
        "logradouro": "Rua de Teste",
        "numero": "100",
        "bairro": "Centro",
        "uf": "SP",
        "cep": "01001000",
    }
    base.update(mudanca)
    return EnderecoEmitente(**base)


def _infos(**mudanca: Any) -> InfosEmissao:
    base: dict[str, Any] = {
        "numero_dfse": 100,
        "processado_em": _PROCESSADO,
        "ver_aplic": "SIMULADOR-0.1.0",
        "nome_emitente": "Prestador de Teste",
        "endereco_emitente": _endereco(),
        "descricao_municipio_emissor": "São Paulo/SP",
        "descricao_local_prestacao": "São Paulo/SP",
        "descricao_tributacao_nacional": "Serviços de processamento de dados",
        "aliquota_aplicada": Decimal("5.00"),
    }
    base.update(mudanca)
    return InfosEmissao(**base)


def _nfse(dps: str | None = None, corpo: str | None = None, **mudanca: Any) -> str:
    return construir_nfse(
        _dps() if dps is None else dps,
        _corpo() if corpo is None else corpo,
        _infos(**mudanca),
    )


def _inf(xml: str) -> ElementTree.Element:
    return _bloco(ElementTree.fromstring(xml), "infNFSe")


def _bloco(elemento: ElementTree.Element, *caminho: str) -> ElementTree.Element:
    alvo = "/".join(f"{_SPED}{nome}" for nome in caminho)
    encontrado = elemento.find(alvo)
    if encontrado is None:
        raise AssertionError(f"documento sem {'/'.join(caminho)}")
    return encontrado


def _nomes(elemento: ElementTree.Element) -> tuple[str, ...]:
    return tuple(filho.tag.rpartition("}")[2] for filho in elemento)


def _valor(xml: str, *caminho: str) -> str | None:
    """Texto do caminho sob ``infNFSe`` — ``None`` quando o campo foi omitido."""
    encontrado = _inf(xml).find("/".join(f"{_SPED}{nome}" for nome in caminho))
    return None if encontrado is None else encontrado.text


# ---------------------------------------------------------------- leiaute herdado da DPS
@pytest.mark.parametrize("versao", ["1.00", "1.01"])
def test_construir_nfse_herda_o_versao_literal_da_dps(versao: str) -> None:
    xml = _nfse(_dps(versao=versao))
    assert ElementTree.fromstring(xml).get("versao") == versao
    assert ElementTree.fromstring(xml).tag == f"{_SPED}NFSe"


def test_construir_nfse_emite_102_com_chave_no_leiaute_v1_02() -> None:
    corpo = _corpo_102()
    xml = _nfse(_dps(versao="1.02"), corpo=corpo)
    assert ElementTree.fromstring(xml).get("versao") == "1.02"
    identificador = _inf(xml).get("Id")
    assert identificador == f"NFS{corpo}4"
    assert Chave.parse(identificador, Leiaute.V1_02).dv_verificado is True


@pytest.mark.parametrize("versao", [None, "", "9.99", "1.03"])
def test_construir_nfse_rejeita_versao_ausente_ou_desconhecida(
    versao: str | None,
) -> None:
    with pytest.raises(LeiauteEmissaoNaoSuportado):
        _nfse(_dps(versao=versao))


def test_construir_nfse_102_com_corpo_vazio_ainda_falha_na_chave() -> None:
    with pytest.raises(ChaveDivergente):
        _nfse(_dps(versao="1.02"), corpo="")


def test_construir_nfse_102_com_cnpj_alfanumerico_nao_forja_o_dv() -> None:
    with pytest.raises(LacunaMapeamentoAlfanumerico):
        _nfse(
            _dps(versao="1.02", inscricao=_CNPJ_ALFANUMERICO),
            corpo=_corpo_102(inscricao=_CNPJ_ALFANUMERICO),
        )


# ------------------------------------------------------------------ chave de acesso e Id
def test_construir_nfse_forma_o_id_com_dv_valido_no_leiaute_101() -> None:
    corpo = _corpo()
    xml = _nfse()
    identificador = _inf(xml).get("Id")
    assert identificador == f"NFS{corpo}6"
    assert Chave.parse(identificador, Leiaute.V1_01).dv_verificado is True


@pytest.mark.parametrize(
    "corpo",
    ["", "1234", _corpo(codigo_numerico="12345678A"), _corpo(municipio="355030")],
)
def test_construir_nfse_recusa_corpo_fora_do_formato_da_chave(corpo: str) -> None:
    with pytest.raises(ChaveDivergente):
        _nfse(corpo=corpo)


def test_construir_nfse_propaga_a_lacuna_oficial_do_dv() -> None:
    with pytest.raises(LacunaDvNaoDocumentada):
        _nfse(corpo=_corpo(inscricao="99887766000155"))


@pytest.mark.parametrize(
    "campo, mudanca",
    [
        ("Cód.Mun.Emi.", {"municipio": _MUN_OUTRO}),
        ("Amb.Ger.", {"ambiente": "1"}),
        ("Tp.Inscr.Federal", {"tipo_inscricao": "1"}),
        ("Inscrição Federal", {"inscricao": _CNPJ_OUTRO}),
        ("AnoMes", {"ano_mes": "2611"}),
    ],
)
def test_construir_nfse_exige_chave_coerente_com_a_dps(
    campo: str, mudanca: dict
) -> None:
    with pytest.raises(ChaveDivergenteDaDps) as erro:
        _nfse(corpo=_corpo(**mudanca))
    assert campo in str(erro.value)


def test_construir_nfse_aceita_a_inscricao_de_cpf_padded_da_chave() -> None:
    xml = _nfse(
        _dps(tipo_identificacao="CPF", inscricao=_CPF),
        corpo=_corpo(tipo_inscricao="1"),
    )
    assert _valor(xml, "emit", "CPF") == _CPF


@pytest.mark.parametrize(
    "numero_nfse, esperado",
    [
        ("0000000000100", "100"),
        ("0000000123456", "123456"),
        ("0000009999999", "9999999"),
    ],
)
def test_construir_nfse_tira_o_nNFSe_da_chave_sem_zeros_a_esquerda(
    numero_nfse: str, esperado: str
) -> None:
    assert _valor(_nfse(corpo=_corpo(numero_nfse=numero_nfse)), "nNFSe") == esperado


def test_construir_nfse_recusa_nNFSe_zero_da_chave() -> None:
    with pytest.raises(ChaveDivergenteDaDps) as erro:
        _nfse(corpo=_corpo(numero_nfse="0000000000000"))
    assert "No.NFS-e" in str(erro.value)


# ------------------------------------------------------------------------ XML produzido
def test_xml_resultante_e_bem_formado_na_sequencia_do_leiaute() -> None:
    xml = _nfse()
    assert _nomes(ElementTree.fromstring(xml)) == ("infNFSe",)
    assert _nomes(_inf(xml)) == _SEQUENCIA_BASICA


def test_xml_102_omite_verCalcIBSCBS_e_emitRepres_por_padrao() -> None:
    xml = _nfse(_dps(versao="1.02"), corpo=_corpo_102())
    assert _nomes(_inf(xml)) == _SEQUENCIA_BASICA
    assert _valor(xml, "verCalcIBSCBS") is None
    assert _valor(xml, "emitRepres") is None


def test_xml_102_emite_verCalcIBSCBS_e_emitRepres_quando_informados() -> None:
    xml = _nfse(
        _dps(versao="1.02"),
        corpo=_corpo_102(),
        ver_calc_ibscbs="1.00",
        emitente_representante=EmitenteRepresentante(ind_representacao="1", cnpj=_CNPJ),
    )
    assert _nomes(_inf(xml)) == (
        "xLocEmi",
        "xLocPrestacao",
        "nNFSe",
        "xTribNac",
        "verAplic",
        "ambGer",
        "verCalcIBSCBS",
        "tpEmis",
        "cStat",
        "dhProc",
        "nDFSe",
        "emit",
        "emitRepres",
        "valores",
        "DPS",
    )
    assert _valor(xml, "verCalcIBSCBS") == "1.00"
    assert _valor(xml, "emitRepres", "indRepresentacao") == "1"
    assert _valor(xml, "emitRepres", "CNPJ") == _CNPJ


def test_verCalcIBSCBS_nao_vaza_para_o_leiaute_101() -> None:
    xml = _nfse(ver_calc_ibscbs="1.00")
    assert _valor(xml, "verCalcIBSCBS") is None
    assert "<verCalcIBSCBS>" not in xml


def test_xml_resultante_declara_o_namespace_padrao_sem_prefixo() -> None:
    xml = _nfse()
    assert f'xmlns="{_SPED[1:-1]}"' in xml
    assert "ns0:" not in xml and "ns:" not in xml


def test_construir_nfse_nao_assina_o_documento() -> None:
    assert "Signature" not in _nfse()


def test_construir_nfse_embute_a_dps_como_recebida() -> None:
    dps = _dps()
    xml = _nfse(dps)
    assert dps in xml
    embutida = _bloco(_inf(xml), "DPS")
    assert _nomes(embutida) == ("infDPS",)


def test_construir_nfse_preserva_a_assinatura_embutida_do_cliente() -> None:
    bloco = (
        '<ds:Signature xmlns:ds="http://www.w3.org/2000/09/xmldsig#">'
        "<ds:SignedInfo>bytes originais</ds:SignedInfo></ds:Signature>"
    )
    dps = _dps().replace("</infDPS>", f"{bloco}</infDPS>")
    assert bloco in _nfse(dps)


def test_construir_nfse_produzi_saida_sem_declaracao_xml() -> None:
    """Com declaração no texto, ``signature.assinar`` (o passo seguinte) recusa o documento."""
    xml = _nfse(f'<?xml version="1.0" encoding="UTF-8"?>\n{_dps()}')
    assert xml.startswith("<NFSe ")
    assert xml.count("<?xml") == 0
    assert _nomes(_inf(xml))[-1] == "DPS"


def test_construir_nfse_escapa_o_texto_entrante() -> None:
    xml = _nfse(
        nome_emitente="A & B <Consultoria>", observacoes='Nota "citada" & afins'
    )
    assert _valor(xml, "emit", "xNome") == "A & B <Consultoria>"
    assert _valor(xml, "xOutInf") == 'Nota "citada" & afins'
    assert _nomes(_inf(xml))[-2] == "xOutInf"


def test_construir_nfse_propaga_xml_malformado() -> None:
    with pytest.raises(ElementTree.ParseError):
        _nfse("<DPS versao='1.01'>")


def test_construir_nfse_recusa_raiz_que_nao_e_dps() -> None:
    with pytest.raises(DpsInaptaParaEmissao):
        _nfse(f'<NFSe {_NS} versao="1.01"/>')


@pytest.mark.parametrize("grupo", ["infDPS", "prest", "valores", "trib", "vServPrest"])
def test_construir_nfse_recusa_dps_sem_grupo_obrigatorio(grupo: str) -> None:
    with pytest.raises(DpsInaptaParaEmissao):
        _nfse(_sem_grupo(_dps(), grupo))


# ----------------------------------------------------------------------- grupo emit
def test_emit_usa_documento_e_contato_da_dps_com_nome_do_cadastro() -> None:
    xml = _nfse(
        _dps(im="12345", fone="1133334444", email="prestador@exemplo.test"),
        nome_fantasia="Fantasia de Teste",
    )
    emit = _bloco(_inf(xml), "emit")
    assert _nomes(emit) == ("CNPJ", "IM", "xNome", "xFant", "enderNac", "fone", "email")
    assert _valor(xml, "emit", "CNPJ") == _CNPJ
    assert _valor(xml, "emit", "xNome") == "Prestador de Teste"
    assert _valor(xml, "emit", "enderNac", "cMun") == _MUN
    assert _valor(xml, "emit", "enderNac", "CEP") == "01001000"


def test_emit_omite_os_campos_de_cadastro_nao_informados() -> None:
    xml = _nfse(_dps())
    assert _nomes(_bloco(_inf(xml), "emit")) == (
        "CNPJ",
        "xNome",
        "enderNac",
    )


@pytest.mark.parametrize("identificacao", ["NIF", "cNaoNIF"])
def test_emit_exige_cnpj_ou_cpf_da_dps(identificacao: str) -> None:
    dps = _dps().replace(
        "<CNPJ>11222333000181</CNPJ>", f"<{identificacao}>EXT-001</{identificacao}>"
    )
    with pytest.raises(DpsInaptaParaEmissao):
        _nfse(dps)


# -------------------------------------------------------------------- grupo valores
def test_valores_traz_o_trio_do_issqn_na_proporcao_que_o_E1289_confere() -> None:
    xml = _nfse()
    assert _nomes(_bloco(_inf(xml), "valores")) == (
        "vBC",
        "pAliqAplic",
        "vISSQN",
        "vLiq",
    )
    assert _valor(xml, "valores", "vBC") == "1000.00"
    assert _valor(xml, "valores", "pAliqAplic") == "5.00"
    assert _valor(xml, "valores", "vISSQN") == "50.00"
    conferir_proporcao_issqn_do_documento(xml)


def test_pAliqAplic_e_a_aliquota_parametrizada_nao_a_declarada_na_dps() -> None:
    xml = _nfse()
    assert _valor(xml, "valores", "pAliqAplic") == "5.00"
    assert "<pAliq>2.00</pAliq>" in xml  # só dentro da DPS embutida


def test_conferencia_do_E1289_continua_rejeitando_proporcao_trocada() -> None:
    quebrado = _nfse().replace("<vISSQN>50.00</vISSQN>", "<vISSQN>70.00</vISSQN>")
    with pytest.raises(ProporcaoIssqnInconsistente):
        conferir_proporcao_issqn_do_documento(quebrado)


@pytest.mark.parametrize(
    "descontos, base, liquido",
    [
        (
            "<vDescCondIncond><vDescIncond>200.00</vDescIncond></vDescCondIncond>",
            "800.00",
            "800.00",
        ),
        (
            "<vDescCondIncond><vDescCond>100.00</vDescCond></vDescCondIncond>",
            "1000.00",
            "900.00",
        ),
        (
            "<vDescCondIncond><vDescIncond>100.00</vDescIncond>"
            "<vDescCond>200.00</vDescCond></vDescCondIncond>",
            "900.00",
            "700.00",
        ),
    ],
)
def test_desconto_incondicionado_reduz_a_base_e_o_condicionado_s_o_liquido(
    descontos: str, base: str, liquido: str
) -> None:
    xml = _nfse(_dps(descontos=descontos))
    assert _valor(xml, "valores", "vBC") == base
    assert _valor(xml, "valores", "vLiq") == liquido


@pytest.mark.parametrize(
    "deducoes, vCalcDR, base",
    [
        ("<vDedRed><vDR>300.00</vDR></vDedRed>", "300.00", "700.00"),
        ("<vDedRed><pDR>25.00</pDR></vDedRed>", "250.00", "750.00"),
        (
            "<vDedRed><documentos><docDedRed><nDoc>1</nDoc><tpDedRed>1</tpDedRed>"
            "<dtEmiDoc>2026-11-01</dtEmiDoc><vDedutivelRedutivel>500.00</vDedutivelRedutivel>"
            "<vDeducaoReducao>150.00</vDeducaoReducao></docDedRed>"
            "<docDedRed><nDoc>2</nDoc><tpDedRed>1</tpDedRed>"
            "<dtEmiDoc>2026-11-02</dtEmiDoc><vDedutivelRedutivel>400.00</vDedutivelRedutivel>"
            "<vDeducaoReducao>100.00</vDeducaoReducao></docDedRed></documentos></vDedRed>",
            "250.00",
            "750.00",
        ),
    ],
)
def test_deducao_compoe_vCalcDR_e_a_base_de_calculo(
    deducoes: str, vCalcDR: str, base: str
) -> None:
    xml = _nfse(_dps(deducoes=deducoes))
    assert _valor(xml, "valores", "vCalcDR") == vCalcDR
    assert _valor(xml, "valores", "vBC") == base


@pytest.mark.parametrize(
    "ajuste, vCalcAjuste, base",
    [
        (
            "<vAjusteBC><vAjusteBCISSQN>300.00</vAjusteBCISSQN></vAjusteBC>",
            "300.00",
            "700.00",
        ),
        (
            "<vAjusteBC><pAjusteBCISSQN>25.00</pAjusteBCISSQN></vAjusteBC>",
            "250.00",
            "750.00",
        ),
        (
            "<vAjusteBC><documentos>"
            "<docAjusteBC><tpAjusteBC>1</tpAjusteBC><vTotDoc>500.00</vTotDoc>"
            "<vAjusteAplic>150.00</vAjusteAplic></docAjusteBC>"
            "<docAjusteBC><tpAjusteBC>1</tpAjusteBC><vTotDoc>400.00</vTotDoc>"
            "<vAjusteAplic>100.00</vAjusteAplic></docAjusteBC>"
            "</documentos></vAjusteBC>",
            "250.00",
            "750.00",
        ),
    ],
)
def test_ajuste_de_base_102_compoe_vCalcAjusteBCISSQN_e_a_base(
    ajuste: str, vCalcAjuste: str, base: str
) -> None:
    xml = _nfse(_dps(versao="1.02", deducoes=ajuste), corpo=_corpo_102())
    assert _valor(xml, "valores", "vCalcAjusteBCISSQN") == vCalcAjuste
    assert _valor(xml, "valores", "vCalcDR") is None
    assert _valor(xml, "valores", "vBC") == base


def test_regressao_101_continua_emitindo_vCalcDR_e_nao_o_ajuste_102() -> None:
    xml = _nfse(_dps(deducoes="<vDedRed><vDR>300.00</vDR></vDedRed>"))
    assert _valor(xml, "valores", "vCalcDR") == "300.00"
    assert _valor(xml, "valores", "vCalcAjusteBCISSQN") is None


@pytest.mark.parametrize(
    "beneficio, tpBM, vCalcBM, base",
    [
        ("<BM><nBM>1</nBM><vRedBCBM>200.00</vRedBCBM></BM>", "3", "200.00", "800.00"),
        ("<BM><nBM>1</nBM><pRedBCBM>10.00</pRedBCBM></BM>", "2", "100.00", "900.00"),
        ("<BM><nBM>1</nBM></BM>", None, None, "1000.00"),
    ],
)
def test_beneficio_municipal_reduz_a_base_e_o_tpBM_vem_da_forma_conhecida(
    beneficio: str, tpBM: str | None, vCalcBM: str | None, base: str
) -> None:
    xml = _nfse(_dps(beneficio=beneficio))
    assert _valor(xml, "valores", "tpBM") == tpBM
    assert _valor(xml, "valores", "vCalcBM") == vCalcBM
    assert _valor(xml, "valores", "vBC") == base


def test_tpBM_parametrizado_prevalece_sobre_a_forma_do_beneficio() -> None:
    xml = _nfse(
        _dps(beneficio="<BM><nBM>7</nBM><pRedBCBM>50.00</pRedBCBM></BM>"),
        tipo_beneficio="1",
    )
    assert _valor(xml, "valores", "tpBM") == "1"
    assert _valor(xml, "valores", "vBC") == "500.00"


def test_retencao_do_issqn_compoe_vTotalRet_e_o_liquido() -> None:
    xml = _nfse(
        _dps(
            tipo_retencao="2",
            retencoes="<tribFed><vRetCP>30.00</vRetCP><vRetIRRF>20.00</vRetIRRF></tribFed>",
        )
    )
    assert _valor(xml, "valores", "vTotalRet") == "100.00"
    assert _valor(xml, "valores", "vLiq") == "900.00"


def test_issqn_nao_retido_fora_do_vTotalRet() -> None:
    xml = _nfse(_dps(retencoes="<tribFed><vRetCSLL>15.00</vRetCSLL></tribFed>"))
    assert _valor(xml, "valores", "vTotalRet") == "15.00"
    assert _valor(xml, "valores", "vLiq") == "985.00"


def test_sem_retencao_o_grupo_valores_omite_vTotalRet() -> None:
    assert _valor(_nfse(), "valores", "vTotalRet") is None


def test_sem_aliquota_parametrizada_o_trio_do_ISSQN_e_omitido() -> None:
    xml = _nfse(aliquota_aplicada=None)
    assert _nomes(_bloco(_inf(xml), "valores")) == ("vLiq",)
    assert _valor(xml, "valores", "vLiq") == "1000.00"


def test_base_de_calculo_negativa_e_saida_fora_do_leiaute() -> None:
    with pytest.raises(SaidaForaDoLeiaute) as erro:
        _nfse(_dps(deducoes="<vDedRed><vDR>1500.00</vDR></vDedRed>"))
    assert erro.value.campo == "vBC"


def test_liquido_negativo_e_saida_fora_do_leiaute() -> None:
    with pytest.raises(SaidaForaDoLeiaute) as erro:
        _nfse(
            _dps(
                descontos="<vDescCondIncond><vDescIncond>800.00</vDescIncond></vDescCondIncond>",
                retencoes="<tribFed><vRetCP>1500.00</vRetCP></tribFed>",
            )
        )
    assert erro.value.campo == "vLiq"


def test_valor_acima_do_TSDec15V2_e_saida_fora_do_leiaute() -> None:
    with pytest.raises(SaidaForaDoLeiaute):
        _nfse(_dps(v_serv="1000000000000000.00"))


# ----------------------------------------------------------------- entradas frozen
def test_infos_e_imutaveis() -> None:
    infos = _infos()
    campo = "numero_dfse"
    with pytest.raises(FrozenInstanceError):
        setattr(infos, campo, 1)
    endereco = _endereco()
    atributo = "cep"
    with pytest.raises(FrozenInstanceError):
        setattr(endereco, atributo, "00000000")


@pytest.mark.parametrize(
    "campo, valor",
    [
        ("situacao", "999"),
        ("tipo_emissao", "3"),
        ("processo_emissao", "4"),
        ("tipo_beneficio", "9"),
        ("municipio_incidencia", "ABC"),
        ("numero_dfse", 0),
        ("numero_dfse", 10**13),
        ("numero_dfse", "100"),
        ("ver_aplic", " "),
        ("nome_emitente", ""),
        ("descricao_municipio_emissor", None),
        ("descricao_local_prestacao", ""),
        ("descricao_tributacao_nacional", ""),
        ("aliquota_aplicada", Decimal("10.00")),
        ("aliquota_aplicada", Decimal("-1.00")),
        ("aliquota_aplicada", "5.00"),
        ("endereco_emitente", "Rua de Teste"),
        ("ver_calc_ibscbs", " "),
        ("emitente_representante", "x"),
    ],
)
def test_infos_recusa_invariante_violada_na_construcao(campo: str, valor: Any) -> None:
    with pytest.raises((ValueError, TypeError)):
        _infos(**{campo: valor})


def test_emitente_representante_aceita_cnpj_alfanumerico() -> None:
    representante = EmitenteRepresentante(
        ind_representacao="2", cnpj=_CNPJ_ALFANUMERICO
    )
    assert representante.cnpj == _CNPJ_ALFANUMERICO
    assert representante.cpf is None


@pytest.mark.parametrize(
    "mudanca",
    [
        {"ind_representacao": "4", "cnpj": _CNPJ},
        {"ind_representacao": "1"},
        {"ind_representacao": "1", "cnpj": _CNPJ, "cpf": _CPF},
        {"ind_representacao": "1", "cnpj": "123"},
        {"ind_representacao": "1", "cnpj": "12abc34501de35"},
        {"ind_representacao": "1", "cpf": "123"},
        {"ind_representacao": "1", "cpf": "1234567890A"},
    ],
)
def test_emitente_representante_recusa_invariante_violada(
    mudanca: dict,
) -> None:
    with pytest.raises((ValueError, TypeError)):
        EmitenteRepresentante(**mudanca)


def test_emitente_representante_e_imutavel() -> None:
    representante = EmitenteRepresentante(ind_representacao="1", cnpj=_CNPJ)
    atributo = "ind_representacao"
    with pytest.raises(FrozenInstanceError):
        setattr(representante, atributo, "2")


@pytest.mark.parametrize(
    "processado_em",
    [
        datetime(2026, 12, 5, 12, 0, 0),
        datetime(2026, 12, 5, 12, 0, 0, tzinfo=timezone(timedelta(minutes=30))),
        datetime(2026, 12, 5, 12, 0, 0, tzinfo=timezone(timedelta(hours=13))),
        datetime(2026, 12, 5, 12, 0, 0, tzinfo=timezone(timedelta(hours=-12))),
        "2026-12-05T12:00:00-03:00",
    ],
)
def test_infos_recusa_instante_sem_fuso_inteiro(processado_em: Any) -> None:
    with pytest.raises((ValueError, TypeError)):
        _infos(processado_em=processado_em)


@pytest.mark.parametrize(
    "uf, cep",
    [("SP", "0100100"), ("sp", "01001000"), ("SSP", "01001000"), ("S1", "01001000")],
)
def test_endereco_do_emitente_valida_uf_e_cep(uf: str, cep: str) -> None:
    with pytest.raises(ValueError):
        _endereco(uf=uf, cep=cep)


def test_endereco_do_emitente_exige_texto_nao_vazio() -> None:
    with pytest.raises(ValueError):
        _endereco(bairro="")


# --------------------------------------------------------------------------- saída
def test_dhProc_de_fuso_zero_sai_com_TZD_numerico() -> None:
    xml = _nfse(processado_em=datetime(2026, 12, 5, 12, 0, 0, tzinfo=timezone.utc))
    assert _valor(xml, "dhProc") == "2026-12-05T12:00:00+00:00"


def test_dhProc_preserva_fuso_negativo_na_saida() -> None:
    assert _valor(_nfse(), "dhProc") == "2026-12-05T12:00:00-03:00"


def test_nDFSe_e_verAplic_e_cStat_vem_das_infos() -> None:
    xml = _nfse(
        numero_dfse=77,
        ver_aplic="SIMULADOR-0.2.0",
        situacao="107",
        tipo_emissao="2",
        processo_emissao="3",
    )
    assert _valor(xml, "nDFSe") == "77"
    assert _valor(xml, "verAplic") == "SIMULADOR-0.2.0"
    assert _valor(xml, "cStat") == "107"
    assert _valor(xml, "tpEmis") == "2"
    assert _valor(xml, "procEmi") == "3"


def test_ambGer_vem_da_chave_e_o_municipio_do_endereco_tambem() -> None:
    xml = _nfse()
    assert _valor(xml, "ambGer") == "2"


def test_campos_facultativos_de_incidencia_respeitam_a_ordem_do_leiaute() -> None:
    xml = _nfse(
        municipio_incidencia=_MUN_OUTRO,
        descricao_local_incidencia="João Pessoa/PB",
        descricao_tributacao_municipal="01.01.01",
        descricao_nbs="123456789",
    )
    assert _nomes(_inf(xml))[:10] == (
        "xLocEmi",
        "xLocPrestacao",
        "nNFSe",
        "cLocIncid",
        "xLocIncid",
        "xTribNac",
        "xTribMun",
        "xNBS",
        "verAplic",
        "ambGer",
    )
