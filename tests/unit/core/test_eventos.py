"""Testes unitários do builder de eventos (core/eventos.py).

Cobrem o contrato da task T07 — ``101101`` e ``105102`` a partir do ``pedRegEvento``, a DPS com
``subst`` disparando o ``105102``, e os demais tipos do `choice` levantando erro "não suportado"
**sem código forjado** — além da concatenação dos identificadores (``EVT``/``PRE``), das sequências
de ``TCInfEvento``/``TCInfPedReg`` e das invariantes das entradas frozen. Tudo com ``xml.etree``,
sem ``lxml``.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ElementTree
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from nfse_sandbox.core.eventos import (
    DpsInaptaParaSubstituicao,
    EventoNaoSuportado,
    IdPedidoDivergente,
    InfosEvento,
    InfosSubstituicao,
    LeiauteEventoNaoSuportado,
    PedidoIncompativel,
    construir_evento,
    construir_pedido_substituicao,
)
from nfse_sandbox.core.ids import Chave, ChaveSubstituidaInvalida, Leiaute

pytestmark = pytest.mark.unit

_NS = 'xmlns="http://www.sped.fazenda.gov.br/nfse"'
_SPED = "{http://www.sped.fazenda.gov.br/nfse}"
_MUN = "3550308"
_CNPJ = "11222333000181"
_CNPJ_MUNICIPIO = "44112233000180"
_FUSO = timezone(timedelta(hours=-3))
_PROCESSADO = datetime(2026, 12, 5, 12, 0, 0, tzinfo=_FUSO)
# As 50 posições de ``TSChaveNFSe`` (= Id da NFS-e sem ``NFS``) do documento cancelado.
_CHAVE = "35503082211222333000181000000000010026121234567896"
# Mesmas 49 posições de corpo com o DV trocado: formato válido, dígito errado (``E0042``).
_CHAVE_COM_DV_TROCADO = (_CHAVE[:-1] + "0", _CHAVE[:-1] + "9")
# A NFS-e recém-emitida no cenário de substituição (DV ``5``, corpo terminado em ``987654321``).
_CHAVE_SUBSTITUTA = "NFS35503082211222333000181000000000010026129876543215"
_SUBSTITUTA = "35503082211222333000181000000000010026129876543215"
_CHAVE_102 = "NFS355030822AB2223330001810000000000100261200001ABCD1"
# As mesmas 50 posições de ``TSChaveNFSe`` do leiaute 1.02 (letras fora do DV).
_CHAVE_102_POSICOES = "355030822AB2223330001810000000000100261200001ABCD1"
# Os 14 tipos do ``choice`` de ``tiposEventos_v1.01.xsd``:129–212 que o simulador não gera.
_CODIGOS_NAO_SUPORTADOS = (
    "101103",
    "105104",
    "105105",
    "202201",
    "202205",
    "203202",
    "203206",
    "204203",
    "204207",
    "205204",
    "205208",
    "305101",
    "305102",
    "305103",
)
# Sequência de ``TCInfEvento`` (1.01) para o que este builder sempre emite.
_SEQUENCIA_INF_EVENTO = (
    "verAplic",
    "ambGer",
    "nSeqEvento",
    "dhProc",
    "nDFSe",
    "pedRegEvento",
)
_SEQUENCIA_INF_PEDREG = (
    "tpAmb",
    "verAplic",
    "dhEvento",
    "CNPJAutor",
    "chNFSe",
    "e105102",
)
_X_MOTIVO = "Erro na emissão do documento fiscal prestado"


def _e101101(*, motivo: str = _X_MOTIVO) -> str:
    return (
        "<e101101><xDesc>Cancelamento de NFS-e</xDesc><cMotivo>1</cMotivo>"
        f"<xMotivo>{motivo}</xMotivo></e101101>"
    )


def _e105102(*, substituta: str = _SUBSTITUTA, motivo: str = _X_MOTIVO) -> str:
    return (
        "<e105102><xDesc>Cancelamento de NFS-e por Substituição</xDesc>"
        f"<cMotivo>01</cMotivo><xMotivo>{motivo}</xMotivo>"
        f"<chSubstituta>{substituta}</chSubstituta></e105102>"
    )


def _pedido(
    *,
    versao: str | None = "1.01",
    chave: str = _CHAVE,
    codigo: str = "101101",
    identificador: str | None = None,
    especifico: str | None = None,
    assinatura: str = "",
    autor: str = _CNPJ,
) -> str:
    """``pedRegEvento`` coerente: ``Id`` = ``PRE`` + chave + código do evento."""
    id_pedido = identificador
    if id_pedido is None:
        id_pedido = f"PRE{chave}{codigo}"
    conteudo = especifico
    if conteudo is None:
        conteudo = _e101101() if codigo == "101101" else _e105102()
    atributo = "" if versao is None else f' versao="{versao}"'
    return (
        f"<pedRegEvento {_NS}{atributo}>"
        f'<infPedReg Id="{id_pedido}">'
        "<tpAmb>2</tpAmb>"
        "<verAplic>CONTRIBUINTE-1.0</verAplic>"
        "<dhEvento>2026-12-04T10:00:00-03:00</dhEvento>"
        f"<CNPJAutor>{autor}</CNPJAutor>"
        f"<chNFSe>{chave}</chNFSe>"
        f"{conteudo}"
        "</infPedReg>"
        f"{assinatura}"
        "</pedRegEvento>"
    )


def _dps(
    *,
    versao: str | None = "1.01",
    substituindo: str | None = _CHAVE,
    motivo: str | None = _X_MOTIVO,
    justificativa: str = "01",
) -> str:
    """DPS com ``infDPS/subst`` (``chSubstda``/``cMotivo``/``xMotivo``) — o gatilho do 105102."""
    subst = ""
    if substituindo is not None:
        subst = (
            f"<subst><chSubstda>{substituindo}</chSubstda>"
            f"<cMotivo>{justificativa}</cMotivo>"
        )
        if motivo is not None:
            subst += f"<xMotivo>{motivo}</xMotivo>"
        subst += "</subst>"
    atributo = "" if versao is None else f' versao="{versao}"'
    id_dps = f"DPS{_MUN}2{_CNPJ}00001{'0' * 12}100"
    return (
        f"<DPS {_NS}{atributo}>"
        f'<infDPS Id="{id_dps}">'
        "<tpAmb>2</tpAmb>"
        "<dhEmi>2026-12-05T09:00:00-03:00</dhEmi>"
        "<verAplic>CONTRIBUINTE-1.0</verAplic>"
        "<serie>1</serie><nDPS>100</nDPS><dCompet>2026-11-30</dCompet>"
        "<tpEmit>1</tpEmit>"
        f"<cLocEmi>{_MUN}</cLocEmi>"
        f"{subst}"
        f"<prest><CNPJ>{_CNPJ}</CNPJ>"
        "<regTrib><opSimpNac>1</opSimpNac><regEspTrib>0</regEspTrib></regTrib>"
        "</prest>"
        "<serv><locPrest><cLocPrestacao>3550308</cLocPrestacao></locPrest>"
        "<cServ><cTribNac>010101</cTribNac><xDescServ>Serviço de teste</xDescServ>"
        "</cServ></serv>"
        "<valores><vServPrest><vServ>1000.00</vServ></vServPrest>"
        "<trib><tribMun><tribISSQN>1</tribISSQN><tpRetISSQN>1</tpRetISSQN>"
        "</tribMun><totTrib><indTotTrib>0</indTotTrib></totTrib></trib></valores>"
        "</infDPS></DPS>"
    )


def _substituicao(**mudanca: Any) -> InfosSubstituicao:
    base: dict[str, Any] = {
        "evento": _infos_evento(),
        "chave_substituta": Chave(_CHAVE_SUBSTITUTA, Leiaute.V1_01),
        "cnpj_autor": _CNPJ_MUNICIPIO,
    }
    base.update(mudanca)
    return InfosSubstituicao(**base)


def _pedido_autorado(dps: str | None = None, **mudanca: Any) -> str:
    return construir_pedido_substituicao(
        _dps() if dps is None else dps, _substituicao(**mudanca)
    )


def _infos_evento(**mudanca: Any) -> InfosEvento:
    base: dict[str, Any] = {
        "ver_aplic": "SIMULADOR-0.1.0",
        "numero_dfse": 205,
        "processado_em": _PROCESSADO,
        "num_seq_evento": 1,
    }
    base.update(mudanca)
    return InfosEvento(**base)


def _evento(pedido: str | None = None, **mudanca: Any) -> str:
    return construir_evento(
        _pedido() if pedido is None else pedido, _infos_evento(**mudanca)
    )


def _raiz(xml: str) -> ElementTree.Element:
    return ElementTree.fromstring(xml)


def _inf_evento(xml: str) -> ElementTree.Element:
    return _bloco(_raiz(xml), "infEvento")


def _bloco(elemento: ElementTree.Element, *caminho: str) -> ElementTree.Element:
    alvo = "/".join(f"{_SPED}{nome}" for nome in caminho)
    encontrado = elemento.find(alvo)
    if encontrado is None:
        raise AssertionError(f"documento sem {'/'.join(caminho)}")
    return encontrado


def _nomes(elemento: ElementTree.Element) -> tuple[str, ...]:
    return tuple(filho.tag.rpartition("}")[2] for filho in elemento)


def _identificador(elemento: ElementTree.Element) -> str:
    """O ``@Id`` como texto — o leiaute o exige, então ausente é falha de teste."""
    valor = elemento.get("Id")
    assert valor is not None
    return valor


def _ids(xml: str) -> list[str]:
    """Os ``@Id`` do documento na ordem DFS — a que o assinador percorre."""
    return [valor for e in _raiz(xml).iter() if (valor := e.get("Id"))]


def _campo(pai: ElementTree.Element, nome: str) -> str:
    """Texto de um filho obrigatório, sem o ``None`` que ``find`` admite."""
    filho = pai.find(f"{_SPED}{nome}")
    assert filho is not None
    return filho.text or ""


def _valor(xml: str, *caminho: str) -> str | None:
    """Texto do caminho sob ``infEvento`` — ``None`` quando o campo foi omitido."""
    encontrado = _inf_evento(xml).find("/".join(f"{_SPED}{nome}" for nome in caminho))
    return None if encontrado is None else encontrado.text


def _sem_campo(xml: str, nome: str) -> str:
    """Recorta um elemento inteiro do documento — simula o campo obrigatório ausente."""
    abertura = re.search(rf"<{nome}(?:\s[^>]*)?>", xml)
    if abertura is None:
        raise AssertionError(f"documento de teste sem {nome}")
    fechamento = f"</{nome}>"
    return xml[: abertura.start()] + xml[xml.index(fechamento) + len(fechamento) :]


def _escapar(texto: str) -> str:
    """Texto com os entidades que ``xml.etree`` decodifica de volta para ``texto``."""
    return texto.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ------------------------------------------------- tipos gerados × tipos não suportados
@pytest.mark.parametrize("codigo", ["101101", "105102"])
def test_construir_evento_aceita_os_dois_tipos_que_o_simulador_gera(
    codigo: str,
) -> None:
    bloco = _bloco(
        _inf_evento(_evento(_pedido(codigo=codigo))),
        "pedRegEvento",
        "infPedReg",
        f"e{codigo}",
    )
    assert bloco.find(f"{_SPED}xDesc") is not None


def test_construir_evento_cancela_com_o_101101_do_pedido() -> None:
    xml = _evento()
    assert _nomes(_inf_evento(xml)) == _SEQUENCIA_INF_EVENTO
    assert _valor(xml, "pedRegEvento", "infPedReg", "e101101", "cMotivo") == "1"


def test_construir_evento_cancela_por_substituicao_com_o_105102_do_pedido() -> None:
    xml = _evento(_pedido(codigo="105102"))
    assert (
        _valor(xml, "pedRegEvento", "infPedReg", "e105102", "chSubstituta")
        == _SUBSTITUTA
    )


@pytest.mark.parametrize("codigo", _CODIGOS_NAO_SUPORTADOS)
def test_construir_evento_recusa_os_demais_tipos_do_choice(codigo: str) -> None:
    """Erro "não suportado" documentado: E0845/E1963 etc. não estão nos 39 códigos do contrato."""
    with pytest.raises(EventoNaoSuportado) as erro:
        _evento(
            _pedido(
                codigo=codigo, especifico=f"<e{codigo}><xDesc>x</xDesc></e{codigo}>"
            )
        )
    assert erro.value.codigo_evento == codigo
    assert codigo in str(erro.value)
    assert not hasattr(erro.value, "codigo")


def test_construir_evento_recusa_pedido_sem_elemento_de_evento() -> None:
    with pytest.raises(PedidoIncompativel):
        _evento(_pedido(especifico=""))


def test_construir_evento_recusa_codigo_com_mais_de_seis_digitos() -> None:
    with pytest.raises(PedidoIncompativel):
        _evento(_pedido(especifico="<e1011010><xDesc>x</xDesc></e1011010>"))


# ---------------------------------------------------------------- leiaute herdado do pedido
@pytest.mark.parametrize("versao", ["1.00", "1.01", "1.02"])
def test_construir_evento_herda_o_versao_literal_do_pedido(versao: str) -> None:
    xml = _evento(_pedido(versao=versao))
    assert _raiz(xml).get("versao") == versao
    assert _raiz(xml).tag == f"{_SPED}evento"


@pytest.mark.parametrize("versao", [None, "", "9.99", "1.03"])
def test_construir_evento_rejeita_versao_ausente_ou_desconhecida(
    versao: str | None,
) -> None:
    with pytest.raises(LeiauteEventoNaoSuportado):
        _evento(_pedido(versao=versao))


# ---------------------------------------------------------------- chave no leiaute 1.02
def test_construir_evento_102_aceita_chave_alfanumerica() -> None:
    xml = _evento(
        _pedido(
            versao="1.02",
            chave=_CHAVE_102_POSICOES,
            identificador=f"PRE{_CHAVE_102_POSICOES}101101",
        )
    )
    assert _raiz(xml).get("versao") == "1.02"
    assert _identificador(_inf_evento(xml)) == f"EVT{_CHAVE_102_POSICOES}101101001"


def test_infEvento_id_102_segue_o_pattern_TSIdEvento() -> None:
    xml = _evento(
        _pedido(
            versao="1.02",
            chave=_CHAVE_102_POSICOES,
            identificador=f"PRE{_CHAVE_102_POSICOES}101101",
        )
    )
    assert re.fullmatch(
        r"EVT[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9]{10}",
        _identificador(_inf_evento(xml)),
    )


def test_infPedReg_id_102_segue_o_pattern_TSIdPedRegEvt() -> None:
    xml = _evento(
        _pedido(
            versao="1.02",
            chave=_CHAVE_102_POSICOES,
            identificador=f"PRE{_CHAVE_102_POSICOES}101101",
        )
    )
    pedido = _bloco(_inf_evento(xml), "pedRegEvento", "infPedReg")
    assert re.fullmatch(
        r"PRE[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9][0-9]{6}",
        _identificador(pedido),
    )


def test_construir_evento_102_105102_aceita_chSubstituta_alfanumerica() -> None:
    xml = _evento(
        _pedido(
            versao="1.02",
            chave=_CHAVE_102_POSICOES,
            codigo="105102",
            especifico=_e105102(substituta=_CHAVE_102_POSICOES),
        )
    )
    assert (
        _valor(xml, "pedRegEvento", "infPedReg", "e105102", "chSubstituta")
        == _CHAVE_102_POSICOES
    )


# --------------------------------------------------------------- concatenação dos Ids
def test_infEvento_id_e_a_concatenacao_oficial_de_62_posicoes() -> None:
    """Anexo II 1.01, `LEIAUTE EVENTO_PED.REG.EVENTO`!D5: EVT + Id do PRE sem PRE + nSeqEvento."""
    identificador = _identificador(_inf_evento(_evento()))
    assert identificador == f"EVT{_CHAVE}101101001"
    assert len(identificador) == 62


def test_infEvento_id_segue_o_pattern_TSIdEvento() -> None:
    assert re.fullmatch(r"EVT[0-9]{59}", _identificador(_inf_evento(_evento())))


@pytest.mark.parametrize(
    ("num_seq_evento", "esperado"), [(1, "001"), (12, "012"), (999, "999")]
)
def test_nSeqEvento_sai_com_tres_posicoes_e_repete_no_id(
    num_seq_evento: int, esperado: str
) -> None:
    xml = _evento(num_seq_evento=num_seq_evento)
    assert _valor(xml, "nSeqEvento") == esperado
    assert _identificador(_inf_evento(xml)).endswith(esperado)


def test_dois_eventos_do_mesmo_pedido_diferem_solo_pelo_sequencial() -> None:
    primeiro = _identificador(_inf_evento(_evento(num_seq_evento=1)))
    segundo = _identificador(_inf_evento(_evento(num_seq_evento=2)))
    assert primeiro[:-3] == segundo[:-3]
    assert primeiro != segundo


@pytest.mark.parametrize(
    "identificador",
    [
        f"PRE{_CHAVE}105102",  # código do Id ≠ código do choice
        f"PRE{'9' * 50}101101",  # chave ≠ chNFSe
        f"PRE{_CHAVE}1011010",  # uma posição a mais
        f"PRE{_CHAVE[:49]}101101",  # uma posição a menos
        "PRE123",  # formato impossível
        f"ID{_CHAVE}101101",  # literal errado
    ],
)
def test_construir_evento_recusa_id_do_pedido_divergente(identificador: str) -> None:
    with pytest.raises(IdPedidoDivergente) as erro:
        _evento(_pedido(identificador=identificador))
    assert erro.value.esperado == f"PRE{_CHAVE}101101"
    assert not hasattr(erro.value, "codigo")  # E1802/E1827 não estão nos 39 códigos


def test_construir_evento_recusa_pedido_sem_id() -> None:
    with pytest.raises(PedidoIncompativel):
        _evento(_pedido(identificador=""))


# ------------------------------------------------------------------------- XML produzido
def test_xml_resultante_e_bem_formado_na_sequencia_do_leiaute() -> None:
    xml = _evento()
    assert _nomes(_raiz(xml)) == ("infEvento",)
    assert _nomes(_inf_evento(xml)) == _SEQUENCIA_INF_EVENTO


def test_xml_resultante_declara_o_namespace_padrao_sem_prefixo() -> None:
    xml = _evento()
    assert f'xmlns="{_SPED[1:-1]}"' in xml
    assert "ns0:" not in xml and "ns:" not in xml


def test_construir_evento_nao_assina_o_documento() -> None:
    """``TCEvento``:14 exige ``ds:Signature`` depois de ``infEvento`` — quem assina é T09."""
    assert "Signature" not in _evento()


def test_construir_evento_embute_o_pedido_como_recebido() -> None:
    pedido = _pedido()
    xml = _evento(pedido)
    assert pedido in xml
    assert _nomes(_bloco(_inf_evento(xml), "pedRegEvento")) == ("infPedReg",)


def test_construir_evento_preserva_a_assinatura_embutida_do_autor() -> None:
    bloco = (
        '<ds:Signature xmlns:ds="http://www.w3.org/2000/09/xmldsig#">'
        "<ds:SignedInfo>bytes originais</ds:SignedInfo></ds:Signature>"
    )
    assert bloco in _evento(_pedido(assinatura=bloco))


def test_construir_evento_produz_saida_sem_declaracao_xml() -> None:
    """Com declaração no texto, ``signature.assinar`` (o passo seguinte) recusa o documento."""
    xml = _evento(f'<?xml version="1.0" encoding="UTF-8"?>\n{_pedido()}')
    assert xml.startswith("<evento ")
    assert xml.count("<?xml") == 0
    assert _nomes(_inf_evento(xml))[-1] == "pedRegEvento"


def test_construir_evento_preserva_o_versao_do_pedido_embutido() -> None:
    embutido = _bloco(_inf_evento(_evento(_pedido(versao="1.00"))), "pedRegEvento")
    assert embutido.get("versao") == "1.00"


def test_construir_evento_propaga_xml_malformado() -> None:
    with pytest.raises(ElementTree.ParseError):
        _evento("<pedRegEvento versao='1.01'>")


def test_construir_evento_recusa_raiz_que_nao_e_pedido() -> None:
    with pytest.raises(PedidoIncompativel):
        _evento(f'<evento {_NS} versao="1.01"/>')


@pytest.mark.parametrize("nome", ["infPedReg", "chNFSe"])
def test_construir_evento_recusa_pedido_sem_campo_obrigatorio(nome: str) -> None:
    with pytest.raises(PedidoIncompativel):
        _evento(_sem_campo(_pedido(), nome))


# ------------------------------------------------------------------------- chNFSe
@pytest.mark.parametrize(
    "chave",
    [
        _CHAVE[:49],
        f"{_CHAVE}9",
        "355030822112223330001810000000000100261212345678AB",
        "",
    ],
)
def test_construir_evento_recusa_chNFSe_fora_de_TSChaveNFSe(chave: str) -> None:
    with pytest.raises(PedidoIncompativel):
        _evento(_pedido(chave=chave, identificador=f"PRE{chave}101101"))


@pytest.mark.parametrize("chave", [_CHAVE[:-1] + "0", _CHAVE[:-1] + "3"])
def test_construir_evento_nao_confere_o_dv_da_chave_do_pedido(chave: str) -> None:
    """O DV é do use case (``E1263``/``E1831``); o builder só vê as 50 posições do leiaute."""
    xml = _evento(_pedido(chave=chave))
    assert _identificador(_inf_evento(xml)) == f"EVT{chave}101101001"


def test_construir_evento_102_nao_confere_o_dv_da_chave_do_pedido() -> None:
    """1.02 numérica: a forma casa e o DV trocado segue invisível ao builder (AD-2)."""
    chave = _CHAVE[:-1] + "0"
    xml = _evento(_pedido(versao="1.02", chave=chave))
    assert _identificador(_inf_evento(xml)) == f"EVT{chave}101101001"


# --------------------------------------------------------------------- chSubstituta
@pytest.mark.parametrize("substituta", [_SUBSTITUTA[:49], "0" * 49 + "A", ""])
def test_construir_evento_exige_chSubstituta_valida_no_105102(substituta: str) -> None:
    with pytest.raises(PedidoIncompativel):
        _evento(_pedido(codigo="105102", especifico=_e105102(substituta=substituta)))


def test_construir_evento_omite_chSubstituta_no_101101() -> None:
    assert "chSubstituta" not in _evento()


# ------------------------------------------------------------------ campos de infEvento
def test_verAplic_ambGer_e_nDFSe_vem_das_infos() -> None:
    xml = _evento(ver_aplic="SIMULADOR-0.1.0", numero_dfse=205, ambiente_gerador="3")
    assert _valor(xml, "verAplic") == "SIMULADOR-0.1.0"
    assert _valor(xml, "ambGer") == "3"
    assert _valor(xml, "nDFSe") == "205"


def test_ambiente_gerador_padrao_e_a_sefin_nacional() -> None:
    assert _valor(_evento(), "ambGer") == "2"


def test_dhProc_sai_no_formato_TSDateTimeUTC() -> None:
    assert _valor(_evento(), "dhProc") == "2026-12-05T12:00:00-03:00"


def test_dhProc_de_fuso_zero_sai_com_TZD_numerico() -> None:
    instante = datetime(2026, 12, 5, 15, 0, 0, tzinfo=timezone.utc)
    assert (
        _valor(_evento(processado_em=instante), "dhProc") == "2026-12-05T15:00:00+00:00"
    )


def test_dhProc_preserva_fuso_positivo_na_saida() -> None:
    instante = datetime(2026, 12, 5, 12, 0, 0, tzinfo=timezone(timedelta(hours=12)))
    assert (
        _valor(_evento(processado_em=instante), "dhProc") == "2026-12-05T12:00:00+12:00"
    )


def test_o_primeiro_id_do_documento_e_o_do_infEvento() -> None:
    """``signature.assinar`` pega o primeiro ``@Id`` em DFS: tem de ser o ``EVT…``."""
    assert _ids(_evento())[0].startswith("EVT")


# ------------------------------------------------------ DPS com subst dispara o 105102
def test_construir_pedido_substituicao_autora_o_id_pre_coerente() -> None:
    inf = _bloco(_raiz(_pedido_autorado()), "infPedReg")
    assert _raiz(_pedido_autorado()).tag == f"{_SPED}pedRegEvento"
    assert _identificador(inf) == f"PRE{_CHAVE}105102"
    assert re.fullmatch(r"PRE[0-9]{56}", _identificador(inf))


def test_pedido_de_substituicao_segue_a_sequencia_de_TCInfPedReg() -> None:
    assert (
        _nomes(_bloco(_raiz(_pedido_autorado()), "infPedReg")) == _SEQUENCIA_INF_PEDREG
    )


def test_pedido_de_substituicao_vincula_o_evento_a_chave_original() -> None:
    inf = _bloco(_raiz(_pedido_autorado()), "infPedReg")
    assert _campo(inf, "chNFSe") == _CHAVE
    assert _campo(_bloco(inf, "e105102"), "chSubstituta") == _SUBSTITUTA


def test_pedido_de_substituicao_repete_o_xDesc_literal_do_TE105102() -> None:
    grupo = _bloco(_raiz(_pedido_autorado()), "infPedReg", "e105102")
    assert _campo(grupo, "xDesc") == "Cancelamento de NFS-e por Substituição"


def test_pedido_de_substituicao_copia_cMotivo_e_xMotivo_da_dps() -> None:
    grupo = _bloco(_raiz(_pedido_autorado()), "infPedReg", "e105102")
    assert _nomes(grupo) == ("xDesc", "cMotivo", "xMotivo", "chSubstituta")
    assert _campo(grupo, "cMotivo") == "01"
    assert _campo(grupo, "xMotivo") == _X_MOTIVO


@pytest.mark.parametrize("justificativa", ["02", "05", "99"])
def test_pedido_de_substituicao_replica_a_justificativa_da_dps(
    justificativa: str,
) -> None:
    grupo = _bloco(
        _raiz(_pedido_autorado(_dps(justificativa=justificativa))),
        "infPedReg",
        "e105102",
    )
    assert _campo(grupo, "cMotivo") == justificativa


def test_pedido_de_substituicao_omite_xMotivo_ausente_na_dps() -> None:
    """``TE105102`` declara ``xMotivo`` com ``minOccurs=0`` (mesmo anexo, !C27)."""
    grupo = _bloco(_raiz(_pedido_autorado(_dps(motivo=None))), "infPedReg", "e105102")
    assert _nomes(grupo) == ("xDesc", "cMotivo", "chSubstituta")


def test_pedido_de_substituicao_escapa_o_motivo_da_dps() -> None:
    motivo = "Tomador rejeitou & pediu substituição <novo>"
    pedido = _pedido_autorado(_dps(motivo=_escapar(motivo)))
    grupo = _bloco(_raiz(pedido), "infPedReg", "e105102")
    assert _campo(grupo, "xMotivo") == motivo
    assert "&amp;" in pedido and "&lt;" in pedido


def test_pedido_de_substituicao_usa_instante_e_verAplic_compartilhados() -> None:
    inf = _bloco(_raiz(_pedido_autorado()), "infPedReg")
    assert _campo(inf, "dhEvento") == "2026-12-05T12:00:00-03:00"
    assert _campo(inf, "verAplic") == "SIMULADOR-0.1.0"
    assert _campo(inf, "tpAmb") == "2"
    assert _campo(inf, "CNPJAutor") == _CNPJ_MUNICIPIO


@pytest.mark.parametrize("versao", ["1.00", "1.01"])
def test_pedido_de_substituicao_herda_o_versao_da_dps(versao: str) -> None:
    assert _raiz(_pedido_autorado(_dps(versao=versao))).get("versao") == versao


def test_pedido_de_substituicao_herda_o_versao_102_da_dps() -> None:
    """A DPS 1.02 não é rebaixada: o pedido autorado sai com o literal ``1.02`` (AD-1)."""
    pedido = _pedido_autorado(
        _dps(versao="1.02"), chave_substituta=Chave(_CHAVE_102, Leiaute.V1_02)
    )
    assert _raiz(pedido).get("versao") == "1.02"


@pytest.mark.parametrize(
    ("versao", "substituta"),
    [
        ("1.01", Chave(_CHAVE_102, Leiaute.V1_02)),
        ("1.02", Chave(_CHAVE_SUBSTITUTA, Leiaute.V1_01)),
    ],
)
def test_construir_pedido_exige_substituta_do_leiaute_da_dps(
    versao: str, substituta: Chave
) -> None:
    """AD-5: a substituta é a NFS-e recém-emitida pela mesma DPS — leiautes têm de casar."""
    with pytest.raises(DpsInaptaParaSubstituicao) as erro:
        _pedido_autorado(_dps(versao=versao), chave_substituta=substituta)
    assert not hasattr(erro.value, "codigo")


def test_pedido_de_substituicao_102_copia_a_chSubstda_alfanumerica() -> None:
    pedido = _pedido_autorado(
        _dps(versao="1.02", substituindo=_CHAVE_102_POSICOES),
        chave_substituta=Chave(_CHAVE_102, Leiaute.V1_02),
    )
    inf = _bloco(_raiz(pedido), "infPedReg")
    assert _campo(inf, "chNFSe") == _CHAVE_102_POSICOES
    assert _campo(_bloco(inf, "e105102"), "chSubstituta") == _CHAVE_102_POSICOES


@pytest.mark.parametrize("substituindo", _CHAVE_COM_DV_TROCADO)
def test_construir_pedido_102_confere_o_dv_da_substituida_numerica(
    substituindo: str,
) -> None:
    """1.02 numérica é verificável: DV trocado segue ``E0042`` (o letras é que é lacuna)."""
    with pytest.raises(ChaveSubstituidaInvalida) as erro:
        _pedido_autorado(
            _dps(versao="1.02", substituindo=substituindo),
            chave_substituta=Chave(_CHAVE_102, Leiaute.V1_02),
        )
    assert erro.value.codigo == "E0042"


@pytest.mark.parametrize(
    ("dps", "esperado"),
    [
        (_dps(substituindo=None), "subst"),
        (_dps(substituindo=""), "chSubstda"),
        (f'<DPS {_NS} versao="1.01"/>', "infDPS"),
        (f'<NFSe {_NS} versao="1.01"/>', "raiz"),
    ],
)
def test_construir_pedido_exige_dps_com_subst(dps: str, esperado: str) -> None:
    with pytest.raises(DpsInaptaParaSubstituicao) as erro:
        construir_pedido_substituicao(dps, _substituicao())
    assert esperado in str(erro.value)
    assert not hasattr(erro.value, "codigo")


@pytest.mark.parametrize("substituindo", _CHAVE_COM_DV_TROCADO)
def test_construir_pedido_confere_o_dv_da_chave_substituida(substituindo: str) -> None:
    """A única rejeição com ``E####`` daqui vem de ``ids``: ``E0042`` (``RN DPS_NFS-e``!D170)."""
    with pytest.raises(ChaveSubstituidaInvalida) as erro:
        _pedido_autorado(_dps(substituindo=substituindo))
    assert erro.value.codigo == "E0042"


def test_construir_pedido_recusa_chSubstda_com_letras() -> None:
    """Sem mapeamento alfanumérico documentado, o leiaute 1.01 só aceita as 50 posições numéricas."""
    with pytest.raises(DpsInaptaParaSubstituicao):
        _pedido_autorado(_dps(substituindo=_CHAVE[:49] + "A"))


def test_dps_com_subst_dispara_o_105102_ate_o_id_do_evento() -> None:
    """Os dois builders compõem: o pedido autorado gera o evento ``EVT…105102…``."""
    xml = construir_evento(_pedido_autorado(), _infos_evento())
    assert _identificador(_inf_evento(xml)) == f"EVT{_CHAVE}105102001"
    assert _nomes(_inf_evento(xml)) == _SEQUENCIA_INF_EVENTO


def test_evento_de_substituicao_referencia_o_id_do_evento_ao_assinar() -> None:
    """O ``@Id`` que o assinador pega é o do ``infEvento``, não o do pedido gerado."""
    xml = construir_evento(_pedido_autorado(), _infos_evento())
    identificador = _ids(xml)
    assert identificador[0] == f"EVT{_CHAVE}105102001"
    assert f"PRE{_CHAVE}105102" in identificador


# ---------------------------------------------------------------------- entradas frozen
def test_infos_sao_imutaveis() -> None:
    infos = _infos_evento()
    campo = "numero_dfse"
    with pytest.raises(FrozenInstanceError):
        setattr(infos, campo, 1)
    params = _substituicao()
    atributo = "cnpj_autor"
    with pytest.raises(FrozenInstanceError):
        setattr(params, atributo, "0" * 14)


@pytest.mark.parametrize(
    ("campo", "valor"),
    [
        ("ver_aplic", ""),
        ("ver_aplic", "SIMULADOR-" + "X" * 20),
        ("numero_dfse", 0),
        ("numero_dfse", 10**13),
        ("num_seq_evento", 0),
        ("num_seq_evento", 1000),
        ("ambiente_gerador", "4"),
        ("ambiente_gerador", "01"),
    ],
)
def test_infos_recusam_invariante_violada_na_construcao(campo: str, valor: Any) -> None:
    with pytest.raises(ValueError):
        _infos_evento(**{campo: valor})


@pytest.mark.parametrize("valor", ["1", True, 1.0, None])
def test_infos_recusam_tipo_errado_de_sequencial(valor: Any) -> None:
    with pytest.raises(TypeError):
        _infos_evento(num_seq_evento=valor)


@pytest.mark.parametrize(
    "processado_em",
    [
        datetime(2026, 12, 5, 12, 0, 0),
        datetime(2026, 12, 5, 12, 0, 0, tzinfo=timezone(timedelta(minutes=-150))),
        datetime(2026, 12, 5, 12, 0, 0, tzinfo=timezone(timedelta(hours=-12))),
        "2026-12-05T12:00:00-03:00",
    ],
)
def test_infos_recusam_instante_sem_fuso_valido(processado_em: Any) -> None:
    with pytest.raises((ValueError, TypeError)):
        _infos_evento(processado_em=processado_em)


@pytest.mark.parametrize(
    ("campo", "valor", "esperado"),
    [
        ("evento", "x", TypeError),
        ("chave_substituta", _SUBSTITUTA, TypeError),
        ("cnpj_autor", "123", ValueError),
    ],
)
def test_infos_substituicao_exigem_tipos_do_leiaute(
    campo: str, valor: Any, esperado: type[Exception]
) -> None:
    with pytest.raises(esperado):
        _substituicao(**{campo: valor})


def test_infos_substituicao_aceitam_chave_102_na_construcao() -> None:
    """AD-5: a entrada aceita os dois leiautes; a coerência é do builder, não da construção."""
    infos = _substituicao(chave_substituta=Chave(_CHAVE_102, Leiaute.V1_02))
    assert infos.chave_substituta.leiaute is Leiaute.V1_02


def test_mesmas_infos_autorizam_o_pedido_e_montam_o_evento() -> None:
    """Um ``InfosEvento`` só: ``dhEvento`` do pedido autorado e ``dhProc`` do evento são iguais."""
    infos = _infos_evento(numero_dfse=301)
    pedido = construir_pedido_substituicao(_dps(), _substituicao(evento=infos))
    xml = construir_evento(pedido, infos)
    assert _valor(xml, "nDFSe") == "301"
    assert _valor(xml, "dhProc") == "2026-12-05T12:00:00-03:00"
    embutido = _bloco(_inf_evento(xml), "pedRegEvento", "infPedReg")
    assert _campo(embutido, "dhEvento") == "2026-12-05T12:00:00-03:00"
