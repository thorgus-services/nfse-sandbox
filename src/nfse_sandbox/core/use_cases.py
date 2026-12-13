"""Orquestração CQS dos casos de uso do simulador — comandos devolvem ID/status, consultas DTO.

Este é o único ponto do core que conhece a **sequência** de uma operação: receber o payload,
validar esquema e assinatura, projetar os fatos, aplicar as regras do catálogo, gerar o
documento fiscal, assiná-lo, revalidá-lo e persistir com NSU da inscrição do emitente. Nenhuma
condição de regra vive aqui — ``core/rules.py`` decide e levanta; os colaboradores (``codec``,
``xsd``, ``signature``, os builders e o ``store``) entram **injetados** como campos de dataclass
frozen ``Dependencias*`` (design 005 §1.2/§1.3), o que também respeita ``PLR0913``/``PLR0915``.

Contratos que a borda depende (``specs/005-api/design.md`` §2.2–§2.4, §3.8):

- **nenhuma escrita antes das regras**: ``tpAmb=1`` (``E0006``), a chave substituída (``E0042``)
  e a re-emissão da mesma DPS (``E0014``) rejeitam com o banco intacto;
- **idempotência**: a DPS é gravada já vinculada à chave gerada, então a segunda tentativa cai em
  ``E0014`` antes de alocar NSU — a sequência não ganha buraco;
- **distribuição funde** NFS-e e eventos da inscrição por NSU crescente, com ``nsu > nsu_apos``
  exclusivo (ADN ``/contribuintes/DFe/{NSU}``) e limite derivado de ``lote``;
- **consultas não criam estado** nem inferem leiaute da forma da string: só 1.01 é emitido
  (§1.9), então as chaves de rota são interpretadas nesse leiaute.

O core não captura exceção — ``errors.py`` traduz na borda. As exceções daqui são de dois tipos:
rejeições do catálogo que **não são regra de conteúdo** (NSU fora da sequência distribuída,
chave ``subst`` sem nota) e quebras de precondição do shell, sem ``codigo`` de propósito — a
borda devolve a mensagem descritiva, porque o contrato não declara ``E####`` para elas (§1.9).

``nDFSe`` do documento gerado é o NSU da inscrição: o simulador numera a nota com a mesma
sequência que distribui no ADN (design §1.4), e o ``Cód.Num.`` de 9 posições da chave vem de
callable injetado porque o core não sorteia (notas §3.1).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from types import MappingProxyType
from typing import Final

from nfse_sandbox.core.eventos import InfosEvento, InfosSubstituicao
from nfse_sandbox.core.ids import (
    Chave,
    IdDps,
    LacunaDvNaoDocumentada,
    Leiaute,
    calcular_dv,
)
from nfse_sandbox.core.nfse import EnderecoEmitente, InfosEmissao
from nfse_sandbox.core.ports import (
    DpsCommandPort,
    DpsQueryPort,
    EventoCommandPort,
    EventoQueryPort,
    NfseCommandPort,
    NfseQueryPort,
    NsuCommandPort,
    NsuQueryPort,
    RegistroDps,
    RegistroEvento,
    RegistroInvalido,
    RegistroNfse,
)
from nfse_sandbox.core.rules import (
    Ator,
    CenarioEmissao,
    CenarioEvento,
    FatosDps,
    FatosPedidoEvento,
    InscricaoAutorizada,
    NfseInexistenteParaEvento,
    ParametrizacaoMunicipal,
    RejeicaoDeRegra,
)

__all__ = [
    "ChaveDeRotaInvalida",
    "ChaveSubstituidaInexistente",
    "ConsultaDeDFe",
    "ConsultaDeDps",
    "ConsultaDeEventos",
    "ConsultaDeNfse",
    "ConsultaPorChave",
    "DependenciasConsulta",
    "DependenciasEmissao",
    "DependenciasEvento",
    "DocumentoDistribuido",
    "DistribuirDFe",
    "DistribuirPorChave",
    "DtoDpsConsultada",
    "DtoEventoConsultado",
    "DtoEventoRegistrado",
    "DtoNfseConsultada",
    "DtoNfseEmitida",
    "EmitirNfse",
    "FichaEmitente",
    "ListarEventos",
    "LoteDistribuido",
    "NenhumDFeParaOProcessamento",
    "NenhumDocumentoParaChave",
    "NsuDistribuicaoInvalido",
    "NsuInexistente",
    "ObterNfse",
    "Operacao",
    "PedidoDeEmissao",
    "PedidoDeEvento",
    "PedidoForaDaRota",
    "Plataforma",
    "RegistrarEvento",
    "Resposta",
    "Regras",
]

# --------------------------------------------------------------- posições da chave
# 1.01: Cód.Mun.(7) Amb.Ger.(1) Tp.Inscr.(1) Inscrição(14) Nº NFS-e(13) AnoMes(4) Cód.Num.(9)
#       + DV (notas §3.1).
# 1.02: as mesmas 40 posições iniciais + Série da DPS(5) + Cód.Aleat.(4) + DV (design 006 AD-2).
# O Ambiente é o do simulador e o tail é injetado porque o core sorteia na borda, nunca aqui.
_AMBIENTE_SEFIN: Final = "2"
_LARGURA_INSCRICAO: Final = 14
_LARGURA_NUMERO_NFSE: Final = 13
_LARGURA_SERIE: Final = 5
_LARGURA_CODIGO_ALEATORIO: Final = 4
_LARGURA_CODIGO_NUMERICO: Final = 9
_LARGURA_CODIGO_EVENTO: Final = 6
_LARGURA_CHAVE: Final = 50
# Alfabeto do ``Cód.Aleat.`` 1.02 (``TSIdNFSe``: ``[0-9A-Z]{4}``), nunca ``str.isalnum()``.
_ALFABETO_CODIGO_ALEATORIO: Final = frozenset("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ")
# Um ciclo de 11 códigos consecutivos cobre todos os restos do módulo 11 do DV; 32 tentativas
# deixam folga para códigos que não variem de um em um (gerador da borda/teste).
_TENTATIVAS_CODIGO_NUMERICO: Final = 32
_LITERAL_CHAVE: Final = "NFS"
_MASCARA_ANO_MES: Final = "%y%m"
# Único leiaute gerado pelo simulador: 1.02 é validado e não emitido (design §1.9); 1.00 é
# validado pelo pacote 1.01, então o ``@versao`` literal continua indo na coluna ``versao``.
_LEIAUTE_DE_ORIGEM: Final = Leiaute.V1_01
_LEIAUTE_POR_VERSAO: Final[Mapping[str, Leiaute]] = MappingProxyType(
    {"1.00": _LEIAUTE_DE_ORIGEM, "1.01": _LEIAUTE_DE_ORIGEM, "1.02": Leiaute.V1_02}
)
# ``TipoDocumentoRequisicao`` (Contrato:1097) e ``TipoEvento`` (Contrato:1106) dos documentos que
# o simulador gera — os únicos ``choice`` que ``core/eventos.py`` constrói (T07).
_TIPO_DOCUMENTO_NFSE: Final = "NFSE"
_TIPO_DOCUMENTO_EVENTO: Final = "EVENTO"
_TIPO_EVENTO_POR_CODIGO: Final[Mapping[str, str]] = MappingProxyType(
    {"101101": "CANCELAMENTO", "105102": "CANCELAMENTO_POR_SUBSTITUICAO"}
)
# ``StatusProcessamento`` de lote localizado (Contrato:1091). As ausências viram exceção com o
# ``E####`` próprio: o ADN não tem status sem código (``errors.py:resposta_sem_codigo``).
_STATUS_LOTE: Final = "DOCUMENTOS_LOCALIZADOS"
_EVENTO_DE_SUBSTITUICAO: Final = "105102"
# ``TipoConsultaDistribuicao`` (Contrato:1549) da consulta por chave, cujo corpo não tem o campo.
_CONSULTA_DE_CHAVE: Final = "InscricaoCertificado"

# ------------------------------------------------------------------------------- exceções


class NsuDistribuicaoInvalido(ValueError):
    """NSU pedido fora do domínio da rota ``/contribuintes/DFe/{NSU}`` (int64 não negativo)."""

    def __init__(self, nsu: object) -> None:
        self.nsu = nsu
        super().__init__(f"NSU {nsu!r} precisa ser um inteiro não negativo")


class NsuInexistente(RejeicaoDeRegra):
    """E2230 — não existe documento fiscal da inscrição com o NSU informado (Contrato:535)."""

    codigo = "E2230"

    def __init__(self, nsu: int, atual: int) -> None:
        self.nsu = nsu
        self.atual = atual
        super().__init__(
            f"nenhum DF-e com NSU {nsu} na inscrição (último distribuído: {atual})"
        )


class NenhumDFeParaOProcessamento(RejeicaoDeRegra):
    """E2220 — nada a partir do NSU, embora a inscrição já tenha documentos (Contrato:533)."""

    codigo = "E2220"

    def __init__(self, nsu: int, atual: int) -> None:
        self.nsu = nsu
        self.atual = atual
        super().__init__(
            f"nenhum DF-e da inscrição a partir do NSU {nsu} (último distribuído: {atual})"
        )


class NenhumDocumentoParaChave(RejeicaoDeRegra):
    """E2240 — nenhum documento localizado para a chave de acesso informada (Contrato:602)."""

    codigo = "E2240"

    def __init__(self, chave: str) -> None:
        self.chave = chave
        super().__init__(f"nenhum documento localizado para a chave {chave}")


class ChaveSubstituidaInexistente(RejeicaoDeRegra):
    """E0042 — a ``chSubstda`` da DPS não localiza DF-e distribuído (Contrato:128).

    Reaproveita o ``E0042`` (chave substituída inválida) porque a *emissão* não declara
    ``E1831`` — no contexto de evento o código é ``E1831`` e quem decide é ``rules.conferir_evento``.
    """

    codigo = "E0042"

    def __init__(self, chave: str) -> None:
        self.chave = chave
        super().__init__(f"chave substituída {chave} não referencia DF-e distribuído")


class ChaveDeRotaInvalida(ValueError):
    """Chave de rota fora das formas aceitas (status sem ``E####`` no contrato).

    Aceitas: as ``_LARGURA_CHAVE`` posições numéricas do leiaute de origem (DV conferido) e a
    mesma largura na forma 1.02 com letras (DV não verificável).
    """

    def __init__(self, chave: str) -> None:
        self.chave = chave
        super().__init__(
            f"chave {chave!r} fora das {_LARGURA_CHAVE} posições das formas 1.01/1.02 do leiaute"
        )


class PedidoForaDaRota(ValueError):
    """O ``chNFSe`` do pedido não é a chave da rota (``Eventos_Post`` não declara ``E####``)."""

    def __init__(self, chave_da_rota: str, chave_do_pedido: str) -> None:
        self.chave_da_rota = chave_da_rota
        self.chave_do_pedido = chave_do_pedido
        super().__init__(
            f"chNFSe {chave_do_pedido} do pedido difere da chave {chave_da_rota} da rota"
        )


# --------------------------------------------------------------------------- validação
def _exigir_texto(valor: str, campo: str) -> None:
    if not isinstance(valor, str) or not valor:
        raise RegistroInvalido(campo, "deve ser texto não vazio")


def _exigir_instante(valor: datetime, campo: str) -> None:
    if not isinstance(valor, datetime) or valor.tzinfo is None:
        raise RegistroInvalido(campo, "deve ser datetime com fuso horário")


def _exigir_positivo(valor: int, campo: str) -> None:
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < 1:
        raise RegistroInvalido(campo, "deve ser inteiro positivo")


def _exigir_digitos(valor: str, campo: str, largura: int) -> None:
    if not isinstance(valor, str) or not valor.isdigit() or len(valor) != largura:
        raise RegistroInvalido(
            campo, f"precisa de {largura} posições numéricas, recebido {valor!r}"
        )


def _exigir_codigo_aleatorio(valor: str, campo: str) -> None:
    """``Cód.Aleat.`` 1.02: exatamente 4 posições do alfabeto ``[0-9A-Z]``."""
    if (
        not isinstance(valor, str)
        or len(valor) != _LARGURA_CODIGO_ALEATORIO
        or any(caractere not in _ALFABETO_CODIGO_ALEATORIO for caractere in valor)
    ):
        raise RegistroInvalido(
            campo,
            f"precisa de {_LARGURA_CODIGO_ALEATORIO} posições [0-9A-Z], recebido {valor!r}",
        )


def _eh_chave_de_leiaute(valor: str) -> bool:
    return isinstance(valor, str) and valor.isdigit() and len(valor) == _LARGURA_CHAVE


# ------------------------------------------------------------------ entrada injetada (frozen)
@dataclass(frozen=True)
class Plataforma:
    """Configuração do processamento: o trecho de ``Settings`` que os use cases enxergam."""

    ver_aplic: str
    tamanho_maximo_do_lote: int

    def __post_init__(self) -> None:
        _exigir_texto(self.ver_aplic, "ver_aplic")
        _exigir_positivo(self.tamanho_maximo_do_lote, "tamanho_maximo_do_lote")


@dataclass(frozen=True)
class FichaEmitente:
    """Cadastro do emitente e descrições de ``data/`` que o ``infNFSe`` exige (design §1.10).

    Quem monta é o composition root. A alíquota entra como texto porque ``nfse._grupo_valores``
    só escreve o trio do ``E1289`` quando ela é informada; ``municipio_incidencia`` é o par de
    ``ParametrizacaoMunicipal.municipio`` (a parametrização do ISS é lida do município de
    incidência, enquanto a alíquota de referência do ``E0625`` é a do emissor).
    """

    nome: str
    endereco: EnderecoEmitente
    descricao_municipio_emissor: str
    descricao_local_prestacao: str
    descricao_tributacao_nacional: str
    aliquota_aplicada: str | None = None
    tipo_beneficio: str | None = None
    municipio_incidencia: str | None = None
    descricao_local_incidencia: str | None = None
    descricao_tributacao_municipal: str | None = None
    descricao_nbs: str | None = None
    observacoes: str | None = None

    def __post_init__(self) -> None:
        for campo in (
            "nome",
            "descricao_municipio_emissor",
            "descricao_local_prestacao",
            "descricao_tributacao_nacional",
        ):
            _exigir_texto(getattr(self, campo), campo)
        if not isinstance(self.endereco, EnderecoEmitente):
            raise RegistroInvalido("endereco", "deve ser nfse.EnderecoEmitente")
        if self.aliquota_aplicada is not None:
            _decimal(self.aliquota_aplicada)
        if self.municipio_incidencia is not None:
            _exigir_digitos(self.municipio_incidencia, "municipio_incidencia", 7)


@dataclass(frozen=True)
class Operacao:
    """Instante e códigos geradores de uma operação — relógio e entropia vêm sempre da borda.

    ``codigo_numerico_da_chave`` devolve as 9 posições do ``Cód.Num.`` da chave 1.01/1.00 e
    ``codigo_aleatorio_da_chave`` as 4 posições do ``Cód.Aleat.`` 1.02 (notas §3.1, design 006
    AD-2); a forma de cada um é conferida em :func:`_corpo_da_chave`, no uso, porque o core não
    sorteia. ``autor_evento_fiscal`` é o ``CNPJAutor`` do ``105102`` que a emissão com ``subst``
    encadeia; ``None`` (o padrão) desliga esse fluxo — nenhuma fonte do corpus dá o CNPJ do
    município.
    """

    agora: datetime
    plataforma: Plataforma
    codigo_numerico_da_chave: Callable[[], str]
    codigo_aleatorio_da_chave: Callable[[], str]
    ficha_do_emitente: Callable[[FatosDps], FichaEmitente]
    autor_evento_fiscal: str | None = None

    def __post_init__(self) -> None:
        _exigir_instante(self.agora, "agora")
        if not isinstance(self.plataforma, Plataforma):
            raise RegistroInvalido("plataforma", "deve ser Plataforma")
        if not callable(self.codigo_aleatorio_da_chave):
            raise RegistroInvalido("codigo_aleatorio_da_chave", "deve ser um callable")
        if not callable(self.ficha_do_emitente):
            raise RegistroInvalido("ficha_do_emitente", "deve ser um callable")
        if self.autor_evento_fiscal is not None:
            _exigir_digitos(self.autor_evento_fiscal, "autor_evento_fiscal", 14)

    def leiaute_de(self, versao: str | None) -> Leiaute:
        """Leiaute do documento a partir do ``@versao`` — entrada explícita, nunca inferida."""
        if versao is None:
            return _LEIAUTE_DE_ORIGEM
        try:
            return _LEIAUTE_POR_VERSAO[versao]
        except KeyError:
            raise RegistroInvalido("versao", f"desconhecida: {versao!r}") from None

    def id_dps_de(self, valor: str, versao: str | None = None) -> IdDps:
        """``Id`` da DPS no leiaute do documento; rota sem versão usa o leiaute de origem."""
        return IdDps(valor, self.leiaute_de(versao))


@dataclass(frozen=True)
class Regras:
    """Projeções, conferências e builders injetados como callables (design §1.3).

    Cada campo é a função do módulo dono, ligada pelo composition root: ``parametrizacao`` resolve
    o município em ``data/`` já carregado, ``exigir_leiaute_de_emissao`` é o gate de §1.9 e os
    ``construir_*`` são os builders de ``core/nfse.py`` e ``core/eventos.py``. A chave substituída
    vem projetada em ``FatosDps.chave_substituida`` e é conferida por ``ids.Chave.parse_substituida``
    porque validar identificador é do value object, não de uma regra de conteúdo.
    """

    fatos_da_dps: Callable[[str], FatosDps]
    fatos_do_pedido: Callable[[str], FatosPedidoEvento]
    conferir_emissao: Callable[[FatosDps, CenarioEmissao], None]
    conferir_evento: Callable[[FatosPedidoEvento, Ator, CenarioEvento], None]
    conferir_proporcao: Callable[[str], None]
    parametrizacao: Callable[[str], ParametrizacaoMunicipal]
    exigir_leiaute_de_emissao: Callable[[str], None]
    construir_nfse: Callable[[str, str, InfosEmissao], str]
    construir_evento: Callable[[str, InfosEvento], str]
    construir_pedido_substituicao: Callable[[str, InfosSubstituicao], str]
    autorizar_distribuicao: Callable[
        [Ator, str | None, str | None], InscricaoAutorizada
    ]
    conferir_referencia_da_chave: Callable[[Ator, str], None]
    conferir_titularidade: Callable[[Ator, str], None]


@dataclass(frozen=True)
class Resposta:
    """Codec e assinatura dos documentos que a borda recebe ou devolve (design §1.6).

    ``verificar_dps``/``verificar_pedido`` carregam cada um sua flag (``Settings.
    aceita_dps_sem_assinatura``) e seu ``ConfigXmlDsig``; ``assinar_nfse``/``assinar_evento`` são
    os dois caminhos de emitente diferentes — quem escolhe é o root, nunca este módulo.
    """

    decodificar: Callable[[str], str]
    codificar: Callable[[str], str]
    validar_xml: Callable[[str], None]
    verificar_dps: Callable[[str], None]
    verificar_pedido: Callable[[str], None]
    assinar_nfse: Callable[[str], str]
    assinar_evento: Callable[[str], str]


@dataclass(frozen=True)
class DependenciasEmissao:
    """Tudo que :class:`EmitirNfse` precisa — callables e ports já ligados pelo root."""

    respostas: Resposta
    regras: Regras
    operacao: Operacao
    nfse_comando: NfseCommandPort
    nfse_consulta: NfseQueryPort
    dps_comando: DpsCommandPort
    dps_consulta: DpsQueryPort
    evento_comando: EventoCommandPort
    evento_consulta: EventoQueryPort
    nsu_comando: NsuCommandPort


@dataclass(frozen=True)
class DependenciasEvento:
    """Tudo que :class:`RegistrarEvento` precisa; a NFS-e de referência é apenas lida."""

    respostas: Resposta
    regras: Regras
    operacao: Operacao
    nfse_consulta: NfseQueryPort
    evento_comando: EventoCommandPort
    evento_consulta: EventoQueryPort
    nsu_comando: NsuCommandPort


@dataclass(frozen=True)
class DependenciasConsulta:
    """Somente consultas e o codec de saída: nenhuma escrita é alcançável daqui (CQS)."""

    respostas: Resposta
    regras: Regras
    operacao: Operacao
    nfse_consulta: NfseQueryPort
    dps_consulta: DpsQueryPort
    evento_consulta: EventoQueryPort
    nsu_consulta: NsuQueryPort


# ------------------------------------------------------------------------------- DTOs
def _conferir_codigo_evento_conhecido(valor: str) -> None:
    """Só os tipos que o simulador armazena têm ``TipoEvento`` (Contrato:1106)."""
    _exigir_digitos(valor, "codigo_evento", _LARGURA_CODIGO_EVENTO)
    if valor not in _TIPO_EVENTO_POR_CODIGO:
        raise RegistroInvalido(
            "codigo_evento", f"sem TipoEvento correspondente no contrato: {valor!r}"
        )


def _decimal(valor: str | None) -> Decimal | None:
    """Texto do leiaute em ``Decimal``; a forma é validada na borda (``FichaEmitente``)."""
    if valor is None:
        return None
    try:
        return Decimal(valor)
    except ArithmeticError as erro:
        raise RegistroInvalido(
            "aliquota_aplicada", f"não é número decimal: {valor!r}"
        ) from erro


def _posicoes_da_chave(chave: Chave) -> str:
    """As 50 posições que o contrato chama de chave de acesso: o ``Id`` sem o literal ``NFS``."""
    return chave.valor.removeprefix(_LITERAL_CHAVE)


def _chave_de_rota(valor: str) -> Chave:
    """Chave de rota: numérica no leiaute de origem (DV conferido) ou forma 1.02 com letras.

    DV inválido na forma numérica levanta ``ChaveDivergente`` (``E1263``). Letras são
    inequívocas da forma 1.02 (``Chave.cabe_no_leiaute``) e o DV não é verificável — a chave
    sai com ``dv_verificado=False``, sem forjar o mapeamento alfanumérico. Qualquer outra
    forma levanta ``ChaveDeRotaInvalida``.
    """
    if _eh_chave_de_leiaute(valor):
        return Chave(f"{_LITERAL_CHAVE}{valor}", _LEIAUTE_DE_ORIGEM)
    if Chave.cabe_no_leiaute(valor, Leiaute.V1_02):
        return Chave(f"{_LITERAL_CHAVE}{valor}", Leiaute.V1_02)
    raise ChaveDeRotaInvalida(valor)


@dataclass(frozen=True)
class DtoEventoRegistrado:
    """Saída do comando de evento: identificadores, status e o XML já codificado."""

    nsu: int
    chave: str
    codigo_evento: str
    num_seq_evento: int
    evento_xml: str
    processado_em: datetime

    def __post_init__(self) -> None:
        _exigir_digitos(self.chave, "chave", _LARGURA_CHAVE)
        _exigir_texto(self.evento_xml, "evento_xml")
        _conferir_codigo_evento_conhecido(self.codigo_evento)
        _exigir_positivo(self.nsu, "nsu")
        _exigir_positivo(self.num_seq_evento, "num_seq_evento")
        _exigir_instante(self.processado_em, "processado_em")


@dataclass(frozen=True)
class DtoNfseEmitida:
    """Saída do comando de emissão (``NFSePostResponseSucesso`` sem os campos fixos da borda)."""

    chave: str
    id_dps: str
    nsu: int
    nfse_xml: str
    processado_em: datetime
    evento_substituicao: DtoEventoRegistrado | None = None

    def __post_init__(self) -> None:
        _exigir_digitos(self.chave, "chave", _LARGURA_CHAVE)
        _exigir_texto(self.id_dps, "id_dps")
        _exigir_texto(self.nfse_xml, "nfse_xml")
        _exigir_positivo(self.nsu, "nsu")
        _exigir_instante(self.processado_em, "processado_em")
        if self.evento_substituicao is not None and not isinstance(
            self.evento_substituicao, DtoEventoRegistrado
        ):
            raise RegistroInvalido(
                "evento_substituicao", "deve ser DtoEventoRegistrado"
            )


@dataclass(frozen=True)
class DtoNfseConsultada:
    """NFS-e localizada; ``inscricao`` é a dona do documento (base da autorização da borda)."""

    chave: str
    versao: str
    nsu: int
    inscricao: str
    id_dps: str
    nfse_xml: str
    dh_emissao: datetime

    def __post_init__(self) -> None:
        _exigir_digitos(self.chave, "chave", _LARGURA_CHAVE)
        _exigir_texto(self.versao, "versao")
        _exigir_texto(self.inscricao, "inscricao")
        _exigir_texto(self.id_dps, "id_dps")
        _exigir_texto(self.nfse_xml, "nfse_xml")
        _exigir_positivo(self.nsu, "nsu")
        _exigir_instante(self.dh_emissao, "dh_emissao")


@dataclass(frozen=True)
class DtoDpsConsultada:
    """DPS conhecida pelo simulador; ``chave`` nula é o 404 de ``consultar_dps``."""

    id_dps: str
    versao: str
    chave: str | None

    def __post_init__(self) -> None:
        _exigir_texto(self.id_dps, "id_dps")
        _exigir_texto(self.versao, "versao")


@dataclass(frozen=True)
class DtoEventoConsultado:
    """Evento localizado (``consultar_evento``) já codificado para a borda."""

    nsu: int
    chave: str
    codigo_evento: str
    tipo_evento: str | None
    num_seq_evento: int
    evento_xml: str

    def __post_init__(self) -> None:
        _exigir_digitos(self.chave, "chave", _LARGURA_CHAVE)
        _exigir_texto(self.evento_xml, "evento_xml")
        _conferir_codigo_evento_conhecido(self.codigo_evento)
        _exigir_positivo(self.nsu, "nsu")
        _exigir_positivo(self.num_seq_evento, "num_seq_evento")


@dataclass(frozen=True)
class DocumentoDistribuido:
    """Linha de ``LoteDFe``: um documento da inscrição, no NSU em que foi distribuído."""

    nsu: int
    chave: str
    tipo_documento: str
    arquivo_xml: str
    gerado_em: datetime | None
    tipo_evento: str | None = None

    def __post_init__(self) -> None:
        _exigir_digitos(self.chave, "chave", _LARGURA_CHAVE)
        _exigir_texto(self.arquivo_xml, "arquivo_xml")
        _exigir_positivo(self.nsu, "nsu")
        permitidos = (_TIPO_DOCUMENTO_NFSE, _TIPO_DOCUMENTO_EVENTO)
        if self.tipo_documento not in permitidos:
            raise RegistroInvalido("tipo_documento", f"deve ser um de {permitidos}")
        if self.tipo_documento == _TIPO_DOCUMENTO_EVENTO:
            if self.tipo_evento not in _TIPO_EVENTO_POR_CODIGO.values():
                raise RegistroInvalido(
                    "tipo_evento",
                    f"obrigatório e conhecido em EVENTO: {self.tipo_evento!r}",
                )
        elif self.tipo_evento is not None:
            raise RegistroInvalido("tipo_evento", "só existe em documento EVENTO")


@dataclass(frozen=True)
class LoteDistribuido:
    """Lote do ADN já autorizado: o ``TipoConsulta`` que autorizou e os documentos em ordem."""

    tipo_consulta: str
    status_processamento: str
    documentos: tuple[DocumentoDistribuido, ...]

    def __post_init__(self) -> None:
        _exigir_texto(self.tipo_consulta, "tipo_consulta")
        if self.status_processamento != _STATUS_LOTE:
            raise RegistroInvalido(
                "status_processamento", f"lote localizado é sempre {_STATUS_LOTE}"
            )
        self._conferir_ordenacao()

    def _conferir_ordenacao(self) -> None:
        """O lote é o merge dos dois agregados: NSU crescente e sem repetição."""
        sequencia = tuple(documento.nsu for documento in self.documentos)
        if sequencia != tuple(sorted(sequencia)) or len(set(sequencia)) != len(
            sequencia
        ):
            raise RegistroInvalido(
                "documentos", "precisam de NSU crescente e único dentro do lote"
            )


# ------------------------------------------------------------- insumos internos do pipeline
@dataclass(frozen=True)
class _Recebido:
    """DPS decodificada e projetada — estado depois de esquema, assinatura e projeção."""

    xml: str
    fatos: FatosDps
    id_dps: IdDps
    previa: RegistroDps | None


@dataclass(frozen=True)
class _RecebidoPedido:
    """``pedRegEvento`` decodificado, validado e projetado — nada de escrita ainda."""

    pedido_xml: str
    fatos: FatosPedidoEvento


@dataclass(frozen=True)
class _Emitida:
    """NFS-e assinada e revalidada, com a DPS de origem que fica vinculada a ela."""

    registro: RegistroNfse
    xml: str
    dps_xml: str

    @property
    def chave(self) -> Chave:
        return self.registro.chave

    @property
    def nsu(self) -> int:
        return self.registro.nsu


@dataclass(frozen=True)
class _Gerado:
    """O par assinado de uma emissão: a nota e, se a DPS substitui, o ``105102``."""

    nfse: _Emitida
    substituicao: EventoRegistrado | None


@dataclass(frozen=True)
class EventoRegistrado:
    """Evento pronto para o store e para o DTO, com o NSU que o identifica na inscrição."""

    registro: RegistroEvento
    xml: str
    nsu: int


@dataclass(frozen=True)
class _PedidoDeEvento:
    """O que o encadeador recebe: pedido pronto, referência da nota, tipo e sequencial."""

    pedido: str
    chave_ref: Chave
    codigo_evento: str
    inscricao: str
    num_seq_evento: int


@dataclass(frozen=True)
class PedidoDeEmissao:
    """Comando ``emitir_nfse``: payload da DPS e o ator do certificado (design §1.8)."""

    payload: str
    ator: Ator

    def __post_init__(self) -> None:
        _exigir_texto(self.payload, "payload")
        if not isinstance(self.ator, Ator):
            raise RegistroInvalido("ator", "deve ser rules.Ator")


@dataclass(frozen=True)
class PedidoDeEvento:
    """Comando ``registrar_evento``: chave da rota, payload do pedido e o ator."""

    chave_acesso: str
    payload: str
    ator: Ator

    def __post_init__(self) -> None:
        _exigir_texto(self.chave_acesso, "chave_acesso")
        _exigir_texto(self.payload, "payload")
        if not isinstance(self.ator, Ator):
            raise RegistroInvalido("ator", "deve ser rules.Ator")


@dataclass(frozen=True)
class ConsultaDeNfse:
    """Consulta ``consultar_nfse`` pela chave de acesso."""

    chave_acesso: str
    ator: Ator

    def __post_init__(self) -> None:
        _exigir_texto(self.chave_acesso, "chave_acesso")
        if not isinstance(self.ator, Ator):
            raise RegistroInvalido("ator", "deve ser rules.Ator")


@dataclass(frozen=True)
class ConsultaDeDps:
    """Consulta ``consultar_dps``/``verificar_dps`` pelo ``Id`` da DPS."""

    id_dps: str
    ator: Ator

    def __post_init__(self) -> None:
        _exigir_texto(self.id_dps, "id_dps")
        if not isinstance(self.ator, Ator):
            raise RegistroInvalido("ator", "deve ser rules.Ator")


@dataclass(frozen=True)
class ConsultaDeEventos:
    """Consulta ``consultar_evento``: chave, tipo e ``nSeqEvento`` do sequencial por tipo.

    ``codigo_evento`` aceita qualquer ``TipoEvento`` do contrato (inclusive os que o simulador
    nunca armazena, como ``467201``): a consulta devolve lote vazio, que a borda traduz em 404.
    """

    chave_acesso: str
    ator: Ator
    codigo_evento: str | None = None
    num_seq_evento: int | None = None

    def __post_init__(self) -> None:
        _exigir_texto(self.chave_acesso, "chave_acesso")
        if not isinstance(self.ator, Ator):
            raise RegistroInvalido("ator", "deve ser rules.Ator")
        if self.codigo_evento is not None:
            _exigir_digitos(self.codigo_evento, "codigo_evento", _LARGURA_CODIGO_EVENTO)


@dataclass(frozen=True)
class ConsultaDeDFe:
    """Consulta ``distribuir_dfe_por_nsu``: NSU exclusivo, lote e parâmetros de inscrição.

    ``nsu=0`` é o "do início" do ADN (``nsu > 0`` é sempre verdadeiro para a sequência, que começa
    em 1); negativo não é int64 válido da rota.
    """

    nsu: int
    ator: Ator
    lote: bool = True
    cnpj_consulta: str | None = None
    cpf_consulta: str | None = None

    def __post_init__(self) -> None:
        if isinstance(self.nsu, bool) or not isinstance(self.nsu, int) or self.nsu < 0:
            raise NsuDistribuicaoInvalido(self.nsu)
        if not isinstance(self.ator, Ator):
            raise RegistroInvalido("ator", "deve ser rules.Ator")


@dataclass(frozen=True)
class ConsultaPorChave:
    """Consulta ``distribuir_eventos_por_chave``: a nota e os eventos dela, de uma vez."""

    chave_acesso: str
    ator: Ator

    def __post_init__(self) -> None:
        _exigir_texto(self.chave_acesso, "chave_acesso")
        if not isinstance(self.ator, Ator):
            raise RegistroInvalido("ator", "deve ser rules.Ator")


# ---------------------------------------------------------------------------------- builders
def _corpo_da_chave(fatos: FatosDps, nsu: int, operacao: Operacao) -> str:
    """As 49 posições do corpo: município e inscrição do **emitente**, número = NSU distribuído.

    O tail depende do leiaute do ``@versao`` (design 006 AD-2): 1.01/1.00 fecha com o
    ``Cód.Num.`` de 9 posições; 1.02 acrescenta a ``Série da DPS`` (5) e fecha com o
    ``Cód.Aleat.`` de 4 posições. Nos dois casos o código vem da borda e é **repetido até o DV
    ser computável**: o módulo 11 oficial tem restos sem clamp documentado (notas §3.2), então um
    código fixo ou sorteado uma única vez deixaria ~3/11 dos NSUs sem chave. Corpo com letras
    (``LacunaMapeamentoAlfanumerico``) propaga — não forjamos o DV alfanumérico (AD-3).
    """
    prefixo = "".join(
        (
            fatos.municipio_emissor,
            _AMBIENTE_SEFIN,
            fatos.tipo_inscricao_emitente or "",
            fatos.documento_emitente.zfill(_LARGURA_INSCRICAO),
            str(nsu).zfill(_LARGURA_NUMERO_NFSE),
            operacao.agora.strftime(_MASCARA_ANO_MES),
        )
    )
    if operacao.leiaute_de(fatos.versao) is Leiaute.V1_02:
        return _corpo_do_leiaute_102(
            prefixo + fatos.serie.zfill(_LARGURA_SERIE), operacao
        )
    return _corpo_do_leiaute_101(prefixo, operacao)


def _corpo_do_leiaute_101(prefixo: str, operacao: Operacao) -> str:
    """Tail 1.01/1.00: ``Cód.Num.`` de 9 posições repetido até o DV módulo 11 fechar."""
    for _ in range(_TENTATIVAS_CODIGO_NUMERICO):
        codigo = operacao.codigo_numerico_da_chave()
        _exigir_digitos(codigo, "codigo_numerico_da_chave", _LARGURA_CODIGO_NUMERICO)
        corpo = prefixo + codigo
        try:
            calcular_dv(corpo)
        except LacunaDvNaoDocumentada:
            continue
        return corpo
    raise RegistroInvalido(
        "codigo_numerico_da_chave",
        f"nenhum dos {_TENTATIVAS_CODIGO_NUMERICO} códigos gerados tem DV computável",
    )


def _corpo_do_leiaute_102(prefixo: str, operacao: Operacao) -> str:
    """Tail 1.02: ``Cód.Aleat.`` de 4 posições repetido até o DV módulo 11 fechar.

    Só captura :class:`LacunaDvNaoDocumentada`; um corpo com letras levanta
    :class:`LacunaMapeamentoAlfanumerico`, que propaga como rejeição (AD-3).
    """
    for _ in range(_TENTATIVAS_CODIGO_NUMERICO):
        codigo = operacao.codigo_aleatorio_da_chave()
        _exigir_codigo_aleatorio(codigo, "codigo_aleatorio_da_chave")
        corpo = prefixo + codigo
        try:
            calcular_dv(corpo)
        except LacunaDvNaoDocumentada:
            continue
        return corpo
    raise RegistroInvalido(
        "codigo_aleatorio_da_chave",
        f"nenhum dos {_TENTATIVAS_CODIGO_NUMERICO} códigos gerados tem DV computável",
    )


def _infos_de_emissao(
    ficha: FichaEmitente, nsu: int, operacao: Operacao
) -> InfosEmissao:
    """``infNFSe``: cadastro/descrições da ficha + NSU como ``nDFSe`` + instante injetado."""
    return InfosEmissao(
        numero_dfse=nsu,
        processado_em=operacao.agora,
        ver_aplic=operacao.plataforma.ver_aplic,
        nome_emitente=ficha.nome,
        endereco_emitente=ficha.endereco,
        descricao_municipio_emissor=ficha.descricao_municipio_emissor,
        descricao_local_prestacao=ficha.descricao_local_prestacao,
        descricao_tributacao_nacional=ficha.descricao_tributacao_nacional,
        aliquota_aplicada=_decimal(ficha.aliquota_aplicada),
        tipo_beneficio=ficha.tipo_beneficio,
        municipio_incidencia=ficha.municipio_incidencia,
        descricao_local_incidencia=ficha.descricao_local_incidencia,
        descricao_tributacao_municipal=ficha.descricao_tributacao_municipal,
        descricao_nbs=ficha.descricao_nbs,
        observacoes=ficha.observacoes,
    )


def _infos_de_evento(nsu: int, num_seq_evento: int, operacao: Operacao) -> InfosEvento:
    """``infEvento`` do simulador: o NSU da inscrição é o ``nDFSe`` do evento."""
    return InfosEvento(
        ver_aplic=operacao.plataforma.ver_aplic,
        numero_dfse=nsu,
        processado_em=operacao.agora,
        num_seq_evento=num_seq_evento,
    )


def _dto_evento(
    registro: RegistroEvento, codificar: Callable[[str], str]
) -> DtoEventoConsultado:
    return DtoEventoConsultado(
        nsu=registro.nsu,
        chave=_posicoes_da_chave(registro.chave_ref),
        codigo_evento=registro.codigo_evento,
        tipo_evento=_TIPO_EVENTO_POR_CODIGO.get(registro.codigo_evento),
        num_seq_evento=registro.num_seq_evento,
        evento_xml=codificar(registro.xml),
    )


def _dto_evento_registrado(
    evento: EventoRegistrado, operacao: Operacao, codificar: Callable[[str], str]
) -> DtoEventoRegistrado:
    return DtoEventoRegistrado(
        nsu=evento.registro.nsu,
        chave=_posicoes_da_chave(evento.registro.chave_ref),
        codigo_evento=evento.registro.codigo_evento,
        num_seq_evento=evento.registro.num_seq_evento,
        evento_xml=codificar(evento.xml),
        processado_em=operacao.agora,
    )


def _documento_da_nfse(
    registro: RegistroNfse, codificar: Callable[[str], str]
) -> DocumentoDistribuido:
    return DocumentoDistribuido(
        nsu=registro.nsu,
        chave=_posicoes_da_chave(registro.chave),
        tipo_documento=_TIPO_DOCUMENTO_NFSE,
        arquivo_xml=codificar(registro.xml),
        gerado_em=registro.dh_emissao,
    )


def _documento_do_evento(
    registro: RegistroEvento, codificar: Callable[[str], str]
) -> DocumentoDistribuido:
    """``DataHoraGeracao`` do evento fica nula: a tabela ``evento`` não persiste instante (T03)."""
    return DocumentoDistribuido(
        nsu=registro.nsu,
        chave=_posicoes_da_chave(registro.chave_ref),
        tipo_documento=_TIPO_DOCUMENTO_EVENTO,
        arquivo_xml=codificar(registro.xml),
        gerado_em=None,
        tipo_evento=_TIPO_EVENTO_POR_CODIGO.get(registro.codigo_evento),
    )


def _limite_do_lote(lote: bool, tamanho_maximo: int) -> int:
    """``lote=false`` é "apenas um documento"; ``lote=true`` é "até o tamanho máximo do lote"."""
    return tamanho_maximo if lote else 1


# ------------------------------------------------------------- encadeador comum dos eventos
class _EncadeadorDeEvento:
    """O trecho igual dos dois fluxos que geram um ``evento`` (emissão com ``subst`` e registro).

    Aloca o NSU **da inscrição do emitente** — nunca a do ``CNPJAutor`` — e calcula o
    ``nSeqEvento`` seguinte do par (chave, tipo), que é ``UNIQUE`` no store e por isso não pode
    ser fixo em ``1``.
    """

    def __init__(self, deps: DependenciasEmissao | DependenciasEvento) -> None:
        self._deps = deps

    def proximo_nsu(self, inscricao: str) -> int:
        return self._deps.nsu_comando.proximo_nsu(inscricao)

    def proximo_seq(self, chave: Chave, codigo_evento: str) -> int:
        """`nSeqEvento` sequencial por (chave, tipo) — consultado, nunca chutado."""
        existentes = self._deps.evento_consulta.por_nfse(chave)
        sequenciais = (
            registro.num_seq_evento
            for registro in existentes
            if registro.codigo_evento == codigo_evento
        )
        return max(sequenciais, default=0) + 1

    def gerar(self, pedido: _PedidoDeEvento, nsu: int) -> EventoRegistrado:
        """``evento`` assinado pelo simulador e revalidado; nenhuma escrita acontece aqui."""
        deps = self._deps
        infos = _infos_de_evento(nsu, pedido.num_seq_evento, deps.operacao)
        gerado = deps.regras.construir_evento(pedido.pedido, infos)
        assinado = deps.respostas.assinar_evento(gerado)
        deps.respostas.validar_xml(assinado)
        return EventoRegistrado(
            nsu=nsu,
            xml=assinado,
            registro=RegistroEvento(
                nsu=nsu,
                chave_ref=pedido.chave_ref,
                codigo_evento=pedido.codigo_evento,
                xml=assinado,
                inscricao=pedido.inscricao,
                num_seq_evento=pedido.num_seq_evento,
            ),
        )


# ---------------------------------------------------------------------------------- comandos
class EmitirNfse:
    """Comando síncrono DPS → NFS-e, encadeando o ``105102`` quando a DPS traz ``subst``."""

    def __init__(self, deps: DependenciasEmissao) -> None:
        self._deps = deps
        self._eventos = _EncadeadorDeEvento(deps)

    def executar(self, pedido: PedidoDeEmissao) -> DtoNfseEmitida:
        recebida = self._receber(pedido.payload)
        substituida = self._conferir(recebida)
        gerado = self._gerar(recebida, substituida)
        self._persistir(gerado)
        return self._dto(recebida, gerado)

    # ------------------------------------------------------------------ recepção e regras
    def _receber(self, payload: str) -> _Recebido:
        """Decodifica, valida esquema e assinatura e projeta a DPS — sem tocar no banco."""
        deps = self._deps
        xml = deps.respostas.decodificar(payload)
        deps.respostas.validar_xml(xml)
        deps.respostas.verificar_dps(xml)
        fatos = deps.regras.fatos_da_dps(xml)
        return _Recebido(
            xml=xml,
            fatos=fatos,
            id_dps=deps.operacao.id_dps_de(fatos.id_dps, fatos.versao),
            previa=self._dps_previa(fatos.id_dps, fatos.versao),
        )

    def _dps_previa(self, identificador: str, versao: str) -> RegistroDps | None:
        return self._deps.dps_consulta.por_id(
            self._deps.operacao.id_dps_de(identificador, versao)
        )

    def _conferir(self, recebida: _Recebido) -> Chave | None:
        """Regras do catálogo e a nota substituída: tudo decide antes de qualquer escrita."""
        deps = self._deps
        ja_emitida = recebida.previa is not None and recebida.previa.chave is not None
        cena = CenarioEmissao(
            deps.operacao.agora,
            deps.regras.parametrizacao(recebida.fatos.municipio_emissor),
            ja_emitida,
        )
        deps.regras.conferir_emissao(recebida.fatos, cena)
        deps.regras.exigir_leiaute_de_emissao(recebida.fatos.versao)
        return self._conferir_substituicao(recebida)

    def _conferir_substituicao(self, recebida: _Recebido) -> Chave | None:
        """``subst`` exige ``chSubstda`` com DV válido e nota já distribuída (``E0042``).

        ``Chave.parse_substituida`` converte forma e DV inválidos em ``E0042`` — o código que a
        emissão declara para a chave substituída (``errors.py``). Sem ``autor_evento_fiscal``
        configurado o fluxo fica desligado: o leiaute exige um ``CNPJAutor`` de município e
        nenhuma fonte do corpus fornece um (design §1.6).
        """
        deps = self._deps
        posicoes = recebida.fatos.chave_substituida
        if posicoes is None or deps.operacao.autor_evento_fiscal is None:
            return None
        substituida = Chave.parse_substituida(
            f"{_LITERAL_CHAVE}{posicoes}",
            deps.operacao.leiaute_de(recebida.fatos.versao),
        )
        if deps.nfse_consulta.por_chave(substituida) is None:
            raise ChaveSubstituidaInexistente(posicoes)
        return substituida

    # ------------------------------------------------------------------------ geração
    def _gerar(self, recebida: _Recebido, substituida: Chave | None) -> _Gerado:
        nfse = self._gerar_nfse(recebida)
        return _Gerado(
            nfse=nfse, substituicao=self._gerar_substituicao(substituida, nfse)
        )

    def _gerar_nfse(self, recebida: _Recebido) -> _Emitida:
        deps = self._deps
        operacao = deps.operacao
        inscricao = self._inscricao_do_emitente(recebida.fatos)
        nsu = self._eventos.proximo_nsu(inscricao)
        corpo = _corpo_da_chave(recebida.fatos, nsu, operacao)
        chave = Chave.build(corpo, operacao.leiaute_de(recebida.fatos.versao))
        ficha = operacao.ficha_do_emitente(recebida.fatos)
        gerada = deps.regras.construir_nfse(
            recebida.xml, corpo, _infos_de_emissao(ficha, nsu, operacao)
        )
        deps.regras.conferir_proporcao(gerada)
        assinada = deps.respostas.assinar_nfse(gerada)
        deps.respostas.validar_xml(assinada)
        return _Emitida(
            registro=RegistroNfse(
                chave=chave,
                id_dps=recebida.id_dps,
                versao=recebida.fatos.versao,
                xml=assinada,
                dh_emissao=recebida.fatos.dh_emi,
                inscricao=inscricao,
                nsu=nsu,
            ),
            xml=assinada,
            dps_xml=recebida.xml,
        )

    def _gerar_substituicao(
        self, substituida: Chave | None, nfse: _Emitida
    ) -> EventoRegistrado | None:
        """Autora o ``105102`` do fisco sobre a nota substituída e o numera com o NSU seguinte."""
        deps = self._deps
        if substituida is None:
            return None
        codigo = _EVENTO_DE_SUBSTITUICAO
        sequencial = self._eventos.proximo_seq(substituida, codigo)
        pedido = deps.regras.construir_pedido_substituicao(
            nfse.dps_xml, self._infos_substituicao(nfse, sequencial)
        )
        dados = _PedidoDeEvento(
            pedido=pedido,
            chave_ref=substituida,
            codigo_evento=codigo,
            inscricao=nfse.registro.inscricao,
            num_seq_evento=sequencial,
        )
        return self._eventos.gerar(dados, self._eventos.proximo_nsu(dados.inscricao))

    def _infos_substituicao(self, nfse: _Emitida, sequencial: int) -> InfosSubstituicao:
        """O ``105102`` é numerado com o NSU da nota nova e aponta para a nota nova."""
        deps = self._deps
        return InfosSubstituicao(
            evento=_infos_de_evento(nfse.nsu, sequencial, deps.operacao),
            chave_substituta=nfse.chave,
            cnpj_autor=str(deps.operacao.autor_evento_fiscal),
        )

    def _inscricao_do_emitente(self, fatos: FatosDps) -> str:
        if fatos.tipo_inscricao_emitente is None:
            raise RegistroInvalido(
                "tipo_inscricao_emitente", "o emitente precisa de CNPJ ou CPF"
            )
        return fatos.documento_emitente.zfill(_LARGURA_INSCRICAO)

    # ----------------------------------------------------------------------- persistência
    def _persistir(self, gerado: _Gerado) -> None:
        """Nota e DPS vinculadas; o evento só entra depois de a nota existir (FK do store)."""
        deps = self._deps
        deps.nfse_comando.persistir(gerado.nfse.registro)
        self._gravar_dps(gerado)
        if gerado.substituicao is not None:
            deps.evento_comando.persistir(gerado.substituicao.registro)

    def _gravar_dps(self, gerado: _Gerado) -> None:
        """A DPS já nasce vinculada à chave: é a consulta que responde o ``E0014`` na re-emissão."""
        registro = gerado.nfse.registro
        self._deps.dps_comando.persistir(
            RegistroDps(
                id_dps=registro.id_dps,
                versao=registro.versao,
                xml=gerado.nfse.dps_xml,
                chave=registro.chave,
            )
        )

    # ------------------------------------------------------------------------------ DTO
    def _dto(self, recebida: _Recebido, gerado: _Gerado) -> DtoNfseEmitida:
        deps = self._deps
        substituicao = gerado.substituicao
        return DtoNfseEmitida(
            chave=_posicoes_da_chave(gerado.nfse.chave),
            id_dps=recebida.fatos.id_dps,
            nsu=gerado.nfse.nsu,
            nfse_xml=deps.respostas.codificar(gerado.nfse.xml),
            processado_em=deps.operacao.agora,
            evento_substituicao=(
                None
                if substituicao is None
                else _dto_evento_registrado(
                    substituicao, deps.operacao, deps.respostas.codificar
                )
            ),
        )


class RegistrarEvento:
    """Comando ``registrar_evento``: ``pedRegEvento`` → ``evento`` assinado e persistido."""

    def __init__(self, deps: DependenciasEvento) -> None:
        self._deps = deps
        self._eventos = _EncadeadorDeEvento(deps)

    def executar(self, pedido: PedidoDeEvento) -> DtoEventoRegistrado:
        deps = self._deps
        recebido = self._receber(pedido)
        nota = self._conferir(pedido, recebido)
        dados = self._dados_de_geracao(recebido, nota)
        gerado = self._eventos.gerar(dados, self._eventos.proximo_nsu(dados.inscricao))
        deps.evento_comando.persistir(gerado.registro)
        return _dto_evento_registrado(gerado, deps.operacao, deps.respostas.codificar)

    def _receber(self, pedido: PedidoDeEvento) -> _RecebidoPedido:
        """Decodifica, valida o esquema do pedido e o liga à chave da rota."""
        deps = self._deps
        xml = deps.respostas.decodificar(pedido.payload)
        deps.respostas.validar_xml(xml)
        fatos = deps.regras.fatos_do_pedido(xml)
        if fatos.chave_nfse != pedido.chave_acesso:
            raise PedidoForaDaRota(pedido.chave_acesso, fatos.chave_nfse)
        return _RecebidoPedido(pedido_xml=xml, fatos=fatos)

    def _conferir(
        self, pedido: PedidoDeEvento, recebido: _RecebidoPedido
    ) -> RegistroNfse:
        """``E1831`` → titularidade → ``E0812``/``E0822``/``E0823`` → assinatura do autor."""
        deps = self._deps
        nota = deps.nfse_consulta.por_chave(_chave_de_rota(pedido.chave_acesso))
        if nota is None:
            raise NfseInexistenteParaEvento(recebido.fatos.chave_nfse)
        deps.regras.conferir_titularidade(pedido.ator, nota.inscricao)
        deps.regras.conferir_evento(recebido.fatos, pedido.ator, self._cenario(nota))
        deps.respostas.verificar_pedido(recebido.pedido_xml)
        return nota

    def _cenario(self, nota: RegistroNfse) -> CenarioEvento:
        deps = self._deps
        return CenarioEvento(
            deps.operacao.agora,
            deps.regras.parametrizacao(nota.chave.municipio),
            nota.xml,
        )

    def _dados_de_geracao(
        self, recebido: _RecebidoPedido, nota: RegistroNfse
    ) -> _PedidoDeEvento:
        """A referência é a chave persistida (leiaute conhecido), não a string da rota."""
        return _PedidoDeEvento(
            pedido=recebido.pedido_xml,
            chave_ref=nota.chave,
            codigo_evento=recebido.fatos.codigo_evento,
            inscricao=nota.inscricao,
            num_seq_evento=self._eventos.proximo_seq(
                nota.chave, recebido.fatos.codigo_evento
            ),
        )


# ---------------------------------------------------------------------------------- consultas
class ObterNfse:
    """Consulta ``consultar_nfse``: a NFS-e localizada ou ``None`` (404 na borda)."""

    def __init__(self, deps: DependenciasConsulta) -> None:
        self._deps = deps

    def executar(self, consulta: ConsultaDeNfse) -> DtoNfseConsultada | None:
        deps = self._deps
        nota = deps.nfse_consulta.por_chave(_chave_de_rota(consulta.chave_acesso))
        if nota is None:
            return None
        deps.regras.conferir_titularidade(consulta.ator, nota.inscricao)
        return _dto_nfse(nota, deps.respostas.codificar)


def _dto_nfse(
    registro: RegistroNfse, codificar: Callable[[str], str]
) -> DtoNfseConsultada:
    return DtoNfseConsultada(
        chave=_posicoes_da_chave(registro.chave),
        versao=registro.versao,
        nsu=registro.nsu,
        inscricao=registro.inscricao,
        id_dps=registro.id_dps.valor,
        nfse_xml=codificar(registro.xml),
        dh_emissao=registro.dh_emissao,
    )


class ConsultarDps:
    """Consulta ``consultar_dps`` (autorizada) e ``verificar_dps`` (sem corpo, sem restrição)."""

    def __init__(self, deps: DependenciasConsulta) -> None:
        self._deps = deps

    def executar(self, consulta: ConsultaDeDps) -> DtoDpsConsultada | None:
        deps = self._deps
        registro = deps.dps_consulta.por_id(deps.operacao.id_dps_de(consulta.id_dps))
        if registro is None or registro.chave is None:
            return None
        self._conferir_acesso(registro, consulta.ator)
        return DtoDpsConsultada(
            id_dps=registro.id_dps.valor,
            versao=registro.versao,
            chave=None
            if registro.chave is None
            else _posicoes_da_chave(registro.chave),
        )

    def existe(self, consulta: ConsultaDeDps) -> bool:
        """``HEAD``: "atende qualquer titular de certificado; não devolve a chave" (Contrato:236)."""
        identificador = self._deps.operacao.id_dps_de(consulta.id_dps)
        return self._deps.dps_consulta.por_id(identificador) is not None

    def _conferir_acesso(self, registro: RegistroDps, ator: Ator) -> None:
        """Só o prestador da NFS-e obtém a chave (Contrato:205–207)."""
        if registro.chave is None:
            return
        nota = self._deps.nfse_consulta.por_chave(registro.chave)
        if nota is not None:
            self._deps.regras.conferir_titularidade(ator, nota.inscricao)


class ListarEventos:
    """Consulta ``consultar_evento``: os eventos da nota, filtrados por tipo e sequencial."""

    def __init__(self, deps: DependenciasConsulta) -> None:
        self._deps = deps

    def executar(self, consulta: ConsultaDeEventos) -> tuple[DtoEventoConsultado, ...]:
        deps = self._deps
        nota = deps.nfse_consulta.por_chave(_chave_de_rota(consulta.chave_acesso))
        if nota is None:
            return ()
        deps.regras.conferir_titularidade(consulta.ator, nota.inscricao)
        eventos = deps.evento_consulta.por_nfse(nota.chave)
        selecionados = _selecionar(eventos, consulta)
        return tuple(_dto_evento(r, deps.respostas.codificar) for r in selecionados)


def _selecionar(
    eventos: tuple[RegistroEvento, ...], consulta: ConsultaDeEventos
) -> tuple[RegistroEvento, ...]:
    if consulta.codigo_evento is None:
        return eventos
    return tuple(
        registro
        for registro in eventos
        if registro.codigo_evento == consulta.codigo_evento
        and (
            consulta.num_seq_evento is None
            or registro.num_seq_evento == consulta.num_seq_evento
        )
    )


class DistribuirDFe:
    """Consulta ``distribuir_dfe_por_nsu``: lote fundido de NFS-e e eventos da inscrição."""

    def __init__(self, deps: DependenciasConsulta) -> None:
        self._deps = deps

    def executar(self, consulta: ConsultaDeDFe) -> LoteDistribuido:
        deps = self._deps
        autorizada = deps.regras.autorizar_distribuicao(
            consulta.ator, consulta.cnpj_consulta, consulta.cpf_consulta
        )
        limite = _limite_do_lote(
            consulta.lote, deps.operacao.plataforma.tamanho_maximo_do_lote
        )
        atual = deps.nsu_consulta.nsu_atual(autorizada.inscricao)
        self._conferir_nsu(consulta.nsu, atual)
        documentos = self._fundir(autorizada.inscricao, consulta.nsu, limite)
        if not documentos:
            raise NenhumDFeParaOProcessamento(consulta.nsu, atual)
        return LoteDistribuido(autorizada.tipo_consulta, _STATUS_LOTE, documentos)

    def _conferir_nsu(self, nsu: int, atual: int) -> None:
        """NSU acima do último distribuído é o ``E2230``; igual a ele é lote vazio (``E2220``)."""
        if nsu > atual:
            raise NsuInexistente(nsu, atual)

    def _fundir(
        self, inscricao: str, nsu_apos: int, limite: int
    ) -> tuple[DocumentoDistribuido, ...]:
        deps = self._deps
        codificar = deps.respostas.codificar
        notas = tuple(
            _documento_da_nfse(registro, codificar)
            for registro in deps.nfse_consulta.por_inscricao(
                inscricao, nsu_apos, limite
            )
        )
        eventos = tuple(
            _documento_do_evento(registro, codificar)
            for registro in deps.evento_consulta.por_inscricao(
                inscricao, nsu_apos, limite
            )
        )
        return tuple(sorted([*notas, *eventos], key=lambda d: d.nsu))[:limite]


class DistribuirPorChave:
    """Consulta ``distribuir_eventos_por_chave``: a nota e os eventos dela, ordenados por NSU."""

    def __init__(self, deps: DependenciasConsulta) -> None:
        self._deps = deps

    def executar(self, consulta: ConsultaPorChave) -> LoteDistribuido:
        deps = self._deps
        chave = _chave_de_rota(consulta.chave_acesso)
        nota = deps.nfse_consulta.por_chave(chave)
        if nota is None:
            raise NenhumDocumentoParaChave(consulta.chave_acesso)
        deps.regras.conferir_referencia_da_chave(consulta.ator, nota.inscricao)
        codificar = deps.respostas.codificar
        documentos = tuple(
            sorted(
                [
                    _documento_da_nfse(nota, codificar),
                    *(
                        _documento_do_evento(r, codificar)
                        for r in deps.evento_consulta.por_nfse(chave)
                    ),
                ],
                key=lambda documento: documento.nsu,
            )
        )
        return LoteDistribuido(_CONSULTA_DE_CHAVE, _STATUS_LOTE, documentos)
