"""Builder do ``evento`` (leiautes 1.00/1.01/1.02) a partir do ``pedRegEvento`` — stdlib puro.

O módulo monta o documento ``evento`` (``infEvento`` + o ``pedRegEvento`` recebido embutido)
que ``core/use_cases.py`` assina em seguida com o adaptador injetado: aqui não entram
``signxml`` nem ``lxml`` — a saída é texto determinístico e bem-formado, **sem** a assinatura.

Fontes do leiaute (``docs/official/xsd/1.01/`` e ``docs/official/anexos-layout/1.01/``):

===========================  ==============================================================
Coisa                        Onde
===========================  ==============================================================
Raiz ``evento/@versao``      ``evento_v1.01.xsd``:11 + ``TVerNFSe`` (``tiposSimples``:3)
Sequência de ``infEvento``   ``tiposEventos_v1.01.xsd`` ``TCEvento``:11, ``TCInfEvento``:20
``infEvento/@Id``            Anexo II 1.01, `LEIAUTE EVENTO_PED.REG.EVENTO`!C5/D5 (62 posições)
``infPedReg/@Id``            mesmo anexo, !C14/D14 (59 posições) + ``TSIdPedRegEvt``:1508
``ds:Signature`` obrigatório ``tiposEventos_v1.01.xsd``:14 (``TCEvento``)
Sequência de ``infPedReg``   ``tiposEventos_v1.01.xsd`` ``TCPedRegEvt``:70, ``TCInfPedReg``:81
``e101101`` / ``e105102``    ``tiposEventos_v1.01.xsd``:130/:135, ``TE101101``:218, ``TE105102``:262
`choice` de 16 eventos       ``tiposEventos_v1.01.xsd``:129–212 (notas §5.3)
``subst`` da DPS             ``tiposComplexos_v1.01.xsd`` ``TCSubstituicao``:849 (``chSubstda``)
Padrões e enums              ``TSIdEvento``:1521, ``TSNum3Dig``:1468, ``TSAmbGeradorEvt``:85,
                             ``TSNumDFe``:1558, ``TSVerAplic``:149, ``TSDateTimeUTC``:140,
                             ``TSChaveNFSe``:199, ``TSCodJustSubst``:235
===========================  ==============================================================

Formação dos identificadores (o anexo é a fonte; o ``<xs:documentation>`` do XSD não):

- ``infPedReg/@Id`` = ``"PRE"`` + Chave de acesso da NFS-e (50) + Código do evento (6) — 59
  posições, **sem** ``nPedRegEvento``: o texto do XSD menciona 3 posições a mais, que o próprio
  ``pattern PRE[0-9]{56}`` e que o `LEIAUTE` negam.
- ``infEvento/@Id`` = ``"EVT"`` + ``infPedReg/@Id`` **sem o literal** ``"PRE"`` (56) +
  ``nSeqEvento`` (3, com zeros à esquerda) — as 62 posições do ``maxLength``. Repetir a
  concatenação é a regra oficial ``E1802``, que não está nos 39 códigos do contrato.
- A chave entra como as 50 posições de ``TSChaveNFSe``, isto é, o ``Id`` da NFS-e **sem** o
  ``"NFS"`` (contrato: ``chaveAcesso`` = "50 posições = Id da NFS-e sem o prefixo 'NFS'").

Decisões de simulação (onde a norma não fixa, o código decide e registra onde decidiu):

- **Só ``101101`` e ``105102`` são gerados** (``docs/notas-implementacao.md`` §5.3): os outros 14
  do `choice` levantam :class:`EventoNaoSuportado`. O contrato não tem ``E####`` para "evento não
  suportado", então a exceção é deliberadamente **sem** ``codigo`` e a borda devolve a mensagem
  descritiva — nunca se forja um código.
- **O ``@versao`` tem uma única fonte: o documento de entrada.** O ``evento`` herda o literal do
  ``pedRegEvento`` (``1.00``, ``1.01``, ``1.02``) e :func:`construir_pedido_substituicao` herda o
  da DPS; ``_LEIAUTE_POR_VERSAO`` traduz o literal no leiaute da chave (``1.00``/``1.01`` →
  ``V1_01``, ``1.02`` → ``V1_02``) e versão ausente/desconhecida levanta
  :class:`LeiauteEventoNaoSuportado` **sem rebaixar** (design 009, AD-1).
- **O ``pedRegEvento`` é embutido como recebido.** ``xml.etree`` regravaria prefixos e ordem de
  atributos, o que quebraria a ``ds:Signature`` do autor sobre ``infPedReg`` (obrigatória para
  ``101101`` — Anexo II, `TIPO EVENTOS DE NFSe`!H2); entra como texto literal, só sem a declaração
  ``<?xml …?>``.
- **A DPS com ``subst`` também produz ``105102``** (notas §5.6): o cancelamento por substituição é
  registrado **contra a NFS-e original** e vinculado à substituta. Nesse caso não há pedido do
  cliente — o `TIPO EVENTOS DE NFSe`!G3/:H3 marca o autor como ``MEmis`` (município emissor) e a
  assinatura do pedido como não obrigatória, então :func:`construir_pedido_substituicao` **autora**
  o ``pedRegEvento`` a partir de ``infDPS/subst`` e o resultado alimenta :func:`construir_evento`.
  O DV da chave substituída é conferido aqui quando numérica
  (:meth:`nfse_sandbox.core.ids.Chave.parse_substituida` → ``E0042``, ``RN DPS_NFS-e``!D170/H170),
  porque o XSD só vê 50 posições e o ``xsd.validar`` da DPS não confere o DV; a substituta 1.02
  com letras tem a forma aceita e o DV não verificável (lacuna, AD-3).
- **``nSeqEvento`` e ``nDFSe`` vêm de quem persiste** (T09): o sequencial é por (chave, tipo de
  evento) — ``UNIQUE (chave_ref, codigo_evento, num_seq_evento)`` no store (T03) — e ``nDFSe`` é o
  NSU alocado por inscrição para o próprio evento. Nada aqui lê disco ou relógio.
- **``tpAmb`` do pedido autorado é ``2``** e ``ambGer`` do evento é ``2`` (Sefin Nacional), ambos
  travados como no restante do simulador; ``dhEvento`` do pedido autorado usa o **mesmo** instante
  injetado de ``dhProc`` — o município autorar o pedido e registrá-lo são o mesmo ato.
- **A saída não tem declaração ``<?xml>``** e o documento montado **nunca** é XSD-válido sozinho:
  ``TCEvento``:14 exige ``ds:Signature`` depois de ``infEvento``, então o evento só valida depois
  de ``signature.assinar`` — exatamente como a NFS-e (T06). ``signature.assinar`` referencia o
  primeiro ``@Id`` em ordem DFS, que é o de ``infEvento`` (``EVT…``), **não** o do pedido embutido.
- ``processado_em`` é formatado com fuso numérico de hora inteira (``TSDateTimeUTC`` não aceita
  ``Z`` nem meia hora) e sem fração de segundo.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ElementTree
from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType
from typing import Final, Mapping
from xml.sax.saxutils import escape

from nfse_sandbox.core.ids import Chave, Leiaute

_NAMESPACE: Final = "http://www.sped.fazenda.gov.br/nfse"
_VERSOES_DE_EVENTO: Final = frozenset({"1.00", "1.01", "1.02"})
_LEIAUTE_POR_VERSAO: Final[Mapping[str, Leiaute]] = MappingProxyType(
    {"1.00": Leiaute.V1_01, "1.01": Leiaute.V1_01, "1.02": Leiaute.V1_02}
)
_AMBIENTE_SEFIN: Final = "2"
_AMBIENTES_GERADORES: Final = frozenset({"1", "2", "3"})
_LITERAL_ID_EVENTO: Final = "EVT"
_LITERAL_ID_PEDIDO: Final = "PRE"
_LITERAL_CHAVE: Final = "NFS"
_EVENTO_CANCELAMENTO: Final = "101101"
_EVENTO_SUBSTITUICAO: Final = "105102"
_CODIGOS_SUPORTADOS: Final = frozenset({_EVENTO_CANCELAMENTO, _EVENTO_SUBSTITUICAO})
_DESCRICAO_SUBSTITUICAO: Final = "Cancelamento de NFS-e por Substituição"
_CAMPO_SUBSTITUTA: Final = "chSubstituta"
_LARGURA_CODIGO_EVENTO: Final = 6
_LARGURA_SEQ_EVENTO: Final = 3
_LARGURA_CNPJ: Final = 14
_LARGURA_MAXIMA_NDFSE: Final = 13
_LARGURA_MAXIMA_VERPLIC: Final = 20
_EVENTO_DO_PEDIDO: Final = re.compile(rf"e[0-9]{{{_LARGURA_CODIGO_EVENTO}}}")
_DECLARACAO_XML: Final = re.compile(r"^\s*<\?xml[^?]*\?>\s*")


# --------------------------------------------------------------------------- exceções
# Nenhuma carrega ``codigo``: o pedido já passou por ``codec``/``xsd``/``rules`` antes deste
# módulo, e os códigos oficiais da concatenação (``E1802``/``E1827``) não estão nos 39 do
# contrato — alcançar uma destas é inconsistência interna, nunca se forja um ``E####``.


class LeiauteEventoNaoSuportado(ValueError):
    """O ``@versao`` de entrada não é um leiaute que o simulador gera (ausente, ``1.03``…)."""

    def __init__(self, versao: str) -> None:
        self.versao = versao
        super().__init__(
            "geração de evento não suportada para @versao="
            f"{versao!r} (leiautes gerados: {'/'.join(sorted(_VERSOES_DE_EVENTO))})"
        )


class EventoNaoSuportado(ValueError):
    """O ``choice`` do pedido traz um tipo que o simulador não gera (notas §5.3)."""

    def __init__(self, codigo_evento: str) -> None:
        self.codigo_evento = codigo_evento
        super().__init__(
            f"evento {codigo_evento} não é gerado pelo simulador "
            f"(gerados: {'/'.join(sorted(_CODIGOS_SUPORTADOS))})"
        )


class PedidoIncompativel(ValueError):
    """O ``pedRegEvento`` não carrega o que o leiaute do ``evento`` exige."""

    def __init__(self, motivo: str) -> None:
        self.motivo = motivo
        super().__init__(
            f"pedido de registro de evento inadequado ao leiaute: {motivo}"
        )


class DpsInaptaParaSubstituicao(ValueError):
    """A DPS não declara a substituição, a chave substituída não cabe no leiaute, ou a
    substituta é de leiaute diferente do ``@versao`` da DPS."""

    def __init__(self, motivo: str) -> None:
        self.motivo = motivo
        super().__init__(f"DPS sem o que o evento de substituição exige: {motivo}")


class IdPedidoDivergente(ValueError):
    """``infPedReg/@Id`` ≠ ``PRE`` + chave + código — a concatenação de ``E1802``/``E1827``."""

    def __init__(self, recebido: str, esperado: str) -> None:
        self.recebido = recebido
        self.esperado = esperado
        super().__init__(
            f"Id do pedido {recebido!r} diverge da concatenação {esperado!r}"
        )


# ------------------------------------------------------------------------ validadores
def _exigir_texto(valor: str, campo: str, largura_maxima: int) -> None:
    if not isinstance(valor, str) or not valor.strip():
        raise ValueError(f"{campo} deve ser texto não vazio")
    if len(valor) > largura_maxima:
        raise ValueError(f"{campo} deve ter no máximo {largura_maxima} posições")


def _exigir_digitos(valor: str, largura: int, campo: str) -> None:
    if len(valor) != largura or not valor.isdigit():
        raise ValueError(f"{campo} deve ter {largura} posições numéricas")


def _exigir_enumeracao(valor: str, permitidos: frozenset[str], campo: str) -> None:
    if valor not in permitidos:
        raise ValueError(
            f"{campo} deve ser um de {sorted(permitidos)}, recebido {valor!r}"
        )


def _exigir_sequencial(valor: int, campo: str, largura: int) -> None:
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise TypeError(f"{campo} deve ser int, recebido {type(valor).__name__}")
    if valor < 1 or len(str(valor)) > largura:
        raise ValueError(f"{campo} deve estar entre 1 e {'9' * largura}")


def _exigir_fuso_de_saida(instant: datetime, campo: str) -> None:
    """``TSDateTimeUTC`` exige TZD numérico de hora inteira — não aceita ``Z`` nem meia hora."""
    if not isinstance(instant, datetime):
        raise TypeError(f"{campo} deve ser datetime, recebido {type(instant).__name__}")
    deslocamento = instant.utcoffset()
    if deslocamento is None:
        raise ValueError(f"{campo} precisa de fuso horário (o leiaute exige TZD)")
    segundos = deslocamento.total_seconds()
    if segundos % 3600 or not -11 * 3600 <= segundos <= 12 * 3600:
        raise ValueError(
            f"{campo} precisa de fuso inteiro entre -11:00 e +12:00 (pattern TSDateTimeUTC)"
        )


# ----------------------------------------------------------------------- entradas frozen
@dataclass(frozen=True)
class InfosEvento:
    """O que o simulador gera em ``infEvento`` — nada disto vem do ``pedRegEvento``.

    Montado pelo composition root a partir de ``Settings`` (``ver_aplic``), do instante injetado
    (``processado_em``), do NSU do evento (``numero_dfse``) e do sequencial por (chave, tipo) que
    ``EventoQueryPort.por_tipo_seq`` permite calcular (T03/T09).
    """

    ver_aplic: str
    numero_dfse: int
    processado_em: datetime
    num_seq_evento: int
    ambiente_gerador: str = _AMBIENTE_SEFIN

    def __post_init__(self) -> None:
        _exigir_texto(self.ver_aplic, "ver_aplic", _LARGURA_MAXIMA_VERPLIC)
        _exigir_sequencial(self.numero_dfse, "numero_dfse", _LARGURA_MAXIMA_NDFSE)
        _exigir_fuso_de_saida(self.processado_em, "processado_em")
        _exigir_sequencial(self.num_seq_evento, "num_seq_evento", _LARGURA_SEQ_EVENTO)
        _exigir_enumeracao(
            self.ambiente_gerador, _AMBIENTES_GERADORES, "ambiente_gerador"
        )


@dataclass(frozen=True)
class InfosSubstituicao:
    """O que falta para o ``pedRegEvento`` de ``105102`` ser do próprio simulador.

    ``chave_substituta`` é a NFS-e recém-emitida; ``cnpj_autor`` é o CNPJ do município emissor,
    exigido como autor nos eventos do fisco (Anexo II 1.01, `RN EVENTO_PED.REG.EVENTO`!D19).
    ``evento`` traz o instante único (``dhEvento`` = ``dhProc``) e o ``verAplic`` compartilhados
    com o ``evento``. O leiaute da substituta precisa ser o mesmo ``@versao`` da DPS; a coerência
    é conferida por :func:`construir_pedido_substituicao` (AD-5).
    """

    evento: InfosEvento
    chave_substituta: Chave
    cnpj_autor: str

    def __post_init__(self) -> None:
        if not isinstance(self.evento, InfosEvento):
            raise TypeError("evento deve ser InfosEvento")
        if not isinstance(self.chave_substituta, Chave):
            raise TypeError("chave_substituta deve ser ids.Chave")
        _exigir_digitos(self.cnpj_autor, _LARGURA_CNPJ, "cnpj_autor")


# ------------------------------------------------------------------------------ builders
def construir_evento(pedido_xml: str, infos: InfosEvento) -> str:
    """Monta o texto do ``evento`` (sem assinar) sobre o ``pedRegEvento`` recebido.

    O ``@versao`` é herdado do pedido e o ``infEvento/@Id`` é a concatenação do Id do pedido sem
    o literal ``PRE`` com o ``nSeqEvento``; os demais campos vêm de ``infos``.
    """
    raiz = _raiz_do_pedido(pedido_xml)
    versao = _versao_de_evento(raiz)
    leiaute = _LEIAUTE_POR_VERSAO[versao]
    inf = _filho_obrigatorio(raiz, "infPedReg")
    codigo = _codigo_do_evento(inf)
    chave = _conferir_evento(inf, codigo, leiaute)
    sequencial = _sequencial_formatado(infos.num_seq_evento)
    conteudo = (
        _folha("verAplic", infos.ver_aplic)
        + _folha("ambGer", infos.ambiente_gerador)
        + _folha("nSeqEvento", sequencial)
        + _folha("dhProc", _instante_formatado(infos.processado_em))
        + _folha("nDFSe", str(infos.numero_dfse))
        + _pedido_embutido(pedido_xml)
    )
    identificador = _corpo_do_id_do_pedido(inf, chave, codigo) + sequencial
    return (
        f'<evento xmlns="{_NAMESPACE}" versao="{versao}">'
        f'<infEvento Id="{_LITERAL_ID_EVENTO}{identificador}">{conteudo}</infEvento>'
        "</evento>"
    )


def construir_pedido_substituicao(dps_xml: str, infos: InfosSubstituicao) -> str:
    """Autora o ``pedRegEvento`` do ``105102`` que uma DPS com ``subst`` dispara.

    Devolve texto pronto para :func:`construir_evento`: ``chNFSe`` é a chave substituída da DPS
    (contra quem o evento é registrado) e ``chSubstituta`` é a NFS-e recém-emitida.
    """
    raiz = _raiz_da_dps(dps_xml)
    versao = _versao_de_evento(raiz)
    leiaute = _LEIAUTE_POR_VERSAO[versao]
    if infos.chave_substituta.leiaute is not leiaute:
        raise DpsInaptaParaSubstituicao(
            f"chave substituta de leiaute {infos.chave_substituta.leiaute.value}"
            f" não cabe em evento {leiaute.value} (DPS @versao={versao!r})"
        )
    subst = _filho_da_dps(_filho_da_dps(raiz, "infDPS"), "subst")
    substituida = _chave_substituida(subst, leiaute)
    identificador = f"{_LITERAL_ID_PEDIDO}{substituida}{_EVENTO_SUBSTITUICAO}"
    conteudo = (
        _folha("tpAmb", _AMBIENTE_SEFIN)
        + _folha("verAplic", infos.evento.ver_aplic)
        + _folha("dhEvento", _instante_formatado(infos.evento.processado_em))
        + _folha("CNPJAutor", infos.cnpj_autor)
        + _folha("chNFSe", substituida)
        + _grupo("e105102", _conteudo_105102(subst, infos))
    )
    return (
        f'<pedRegEvento xmlns="{_NAMESPACE}" versao="{versao}">'
        f'<infPedReg Id="{identificador}">{conteudo}</infPedReg>'
        "</pedRegEvento>"
    )


def _conteudo_105102(subst: ElementTree.Element, infos: InfosSubstituicao) -> str:
    """``xDesc`` literal do ``TE105102``; ``cMotivo``/``xMotivo`` copiados de ``infDPS/subst``."""
    return (
        _folha("xDesc", _DESCRICAO_SUBSTITUICAO)
        + _folha("cMotivo", _texto_da_dps(subst, "cMotivo"))
        + _folha("xMotivo", _texto(subst, "xMotivo"))
        + _folha(_CAMPO_SUBSTITUTA, _posicoes_da_chave(infos.chave_substituta))
    )


# ------------------------------------------------------------------------- conferências
def _codigo_do_evento(inf: ElementTree.Element) -> str:
    """O ``choice`` de 16 eventos do leiaute: ``e101101`` → ``101101``.

    Só ``101101`` e ``105102`` são gerados (notas §5.3); os demais levantam
    :class:`EventoNaoSuportado` em vez de forjar um código.
    """
    for filho in inf:
        casado = _EVENTO_DO_PEDIDO.fullmatch(_local(filho))
        if casado is not None:
            codigo = casado.group(0)[1:]
            if codigo not in _CODIGOS_SUPORTADOS:
                raise EventoNaoSuportado(codigo)
            return codigo
    raise PedidoIncompativel("nenhum elemento e<6 dígitos> do choice")


def _conferir_evento(inf: ElementTree.Element, codigo: str, leiaute: Leiaute) -> str:
    """Confere ``chNFSe`` — e a ``chSubstituta`` do grupo ``e105102`` — e devolve as 50 posições."""
    chave = _texto_obrigatorio(inf, "chNFSe")
    if not Chave.cabe_no_leiaute(chave, leiaute):
        raise PedidoIncompativel(
            f"chNFSe com {len(chave)} posições fora de TSChaveNFSe no leiaute {leiaute.value}"
        )
    if codigo == _EVENTO_SUBSTITUICAO:
        grupo = _filho_obrigatorio(inf, f"e{_EVENTO_SUBSTITUICAO}")
        substituta = _texto_obrigatorio(grupo, _CAMPO_SUBSTITUTA)
        if not Chave.cabe_no_leiaute(substituta, leiaute):
            raise PedidoIncompativel(
                f"{_CAMPO_SUBSTITUTA} fora de TSChaveNFSe no leiaute {leiaute.value}"
            )
    return chave


def _corpo_do_id_do_pedido(inf: ElementTree.Element, chave: str, codigo: str) -> str:
    """Confere ``PRE`` + chave + código e devolve as 56 posições que o Id do evento herda."""
    identificador = _atributo_obrigatorio(inf, "Id")
    esperado = f"{_LITERAL_ID_PEDIDO}{chave}{codigo}"
    if identificador != esperado:
        raise IdPedidoDivergente(identificador, esperado)
    return f"{chave}{codigo}"


def _chave_substituida(subst: ElementTree.Element, leiaute: Leiaute) -> str:
    """As 50 posições de ``subst/chSubstda``: forma no leiaute da DPS e DV via ``ids``.

    Numérica com DV inválido é ``E0042`` (:meth:`Chave.parse_substituida`); alfanumérica 1.02
    tem a forma aceita e o DV fica não verificável (lacuna), sem valor forjado.
    """
    texto = _texto_da_dps(subst, "chSubstda")
    if not Chave.cabe_no_leiaute(texto, leiaute):
        raise DpsInaptaParaSubstituicao(
            f"chSubstda com {len(texto)} posições fora de TSChaveNFSe no leiaute {leiaute.value}"
        )
    Chave.parse_substituida(f"{_LITERAL_CHAVE}{texto}", leiaute)
    return texto


def _posicoes_da_chave(chave: Chave) -> str:
    """O ``Id`` da NFS-e sem o literal ``NFS`` — as 50 posições que o leiaute do evento usa."""
    return chave.valor.removeprefix(_LITERAL_CHAVE)


def _sequencial_formatado(num_seq_evento: int) -> str:
    """``nSeqEvento`` em 3 posições com zeros à esquerda (``TSNum3Dig`` + `LEIAUTE`!H8)."""
    return f"{num_seq_evento:0{_LARGURA_SEQ_EVENTO}d}"


def _instante_formatado(instant: datetime) -> str:
    com_fuso = instant.strftime("%Y-%m-%dT%H:%M:%S%z")
    return f"{com_fuso[:-2]}:{com_fuso[-2:]}"


def _pedido_embutido(pedido_xml: str) -> str:
    """O pedido como recebido (assinatura do autor preservada), sem a declaração ``<?xml>``."""
    return _DECLARACAO_XML.sub("", pedido_xml, count=1).strip()


# ------------------------------------------------------------------------------- escrita
def _folha(nome: str, valor: str | None) -> str:
    if valor is None:
        return ""
    return f"<{nome}>{escape(valor)}</{nome}>"


def _grupo(nome: str, conteudo: str) -> str:
    return f"<{nome}>{conteudo}</{nome}>"


# ----------------------------------------------------------------- leitura do documento
def _local(elemento: ElementTree.Element) -> str:
    return elemento.tag.rpartition("}")[2]


def _filho(pai: ElementTree.Element, nome: str) -> ElementTree.Element | None:
    """Primeiro filho de ``nome``, ignorando o namespace (o leiaute usa namespace padrão)."""
    return next((filho for filho in pai if _local(filho) == nome), None)


def _filho_obrigatorio(pai: ElementTree.Element, nome: str) -> ElementTree.Element:
    filho = _filho(pai, nome)
    if filho is None:
        raise PedidoIncompativel(nome)
    return filho


def _filho_da_dps(pai: ElementTree.Element, nome: str) -> ElementTree.Element:
    filho = _filho(pai, nome)
    if filho is None:
        raise DpsInaptaParaSubstituicao(nome)
    return filho


def _texto(pai: ElementTree.Element, nome: str) -> str | None:
    """Texto aparado nas bordas; espaços internos são conteúdo (``xMotivo``)."""
    filho = _filho(pai, nome)
    if filho is None or filho.text is None:
        return None
    return filho.text.strip()


def _texto_obrigatorio(pai: ElementTree.Element, nome: str) -> str:
    valor = _texto(pai, nome)
    if not valor:
        raise PedidoIncompativel(nome)
    return valor


def _texto_da_dps(pai: ElementTree.Element, nome: str) -> str:
    valor = _texto(pai, nome)
    if not valor:
        raise DpsInaptaParaSubstituicao(nome)
    return valor


def _atributo_obrigatorio(elemento: ElementTree.Element, nome: str) -> str:
    valor = (elemento.get(nome) or "").strip()
    if not valor:
        raise PedidoIncompativel(f"@{nome} ausente em {_local(elemento)}")
    return valor


def _raiz_do_pedido(xml: str) -> ElementTree.Element:
    raiz = ElementTree.fromstring(xml)
    if _local(raiz) != "pedRegEvento":
        raise PedidoIncompativel(f"raiz {raiz.tag!r} não é pedRegEvento")
    return raiz


def _raiz_da_dps(xml: str) -> ElementTree.Element:
    raiz = ElementTree.fromstring(xml)
    if _local(raiz) != "DPS":
        raise DpsInaptaParaSubstituicao(f"raiz {raiz.tag!r} não é DPS")
    return raiz


def _versao_de_evento(raiz: ElementTree.Element) -> str:
    versao = (raiz.get("versao") or "").strip()
    if versao not in _VERSOES_DE_EVENTO:
        raise LeiauteEventoNaoSuportado(versao)
    return versao
