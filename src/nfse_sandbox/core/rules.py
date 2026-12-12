"""Regras determinísticas `E####` do fluxo do contribuinte — stdlib puro.

O módulo projeta do XML (com ``xml.etree``) os campos que cada regra consulta e **levanta**
a exceção de domínio correspondente ao código do contrato. Nada aqui captura exceção de
regra (nem as suas, nem as de outra camada): ``core/use_cases.py`` orquestra e ``errors.py``
traduz. Nada aqui lê disco, relógio ou ambiente — a parametrização municipal e o instante de
processamento entram congelados no cenário.

Ordem de verificação (determinística: a mesma entrada rejeita sempre com o mesmo código):
ambiente e datas → emitente da DPS → identificação → cadastro municipal → tributação →
unicidade. Nas regras de evento: existência da NFS-e → autor → prazo → valor.

Fontes das condições (planilhas em ``docs/official/anexos-layout/``, inspecionadas célula a
célula; a coluna ``D`` é a condição, ``H`` o código, ``I`` a mensagem do catálogo):

======================  ==========================================================  =======================================
Código                  Condição (resumo da fonte)                                  Fonte
======================  ==========================================================  =======================================
``E0006``               ``tpAmb`` diverge do ambiente de recebimento                Anexo I 1.02 ``RN DPS_NFS-e 1.02``!D157
``E0008``               ``dhEmi`` posterior ao processamento (``dhProc``)            Anexo I 1.02!D158
``E0015``               ``dCompet`` posterior a ``dhEmi``                            Anexo I 1.02!D164
``E9996``               ``tpEmit`` = 2 ou 3 (tomador/intermediário)                  Anexo I 1.01 ``RN DPS_NFS-e``!D157
``E0112``               ``tpEmit`` = 1 com ``prest/NIF``                             Anexo I 1.02!D215
``E0121``               ``tpEmit`` = 1 com ``prest/xNome``                           Anexo I 1.02!D225
``E0128``               ``tpEmit`` = 1 com ``prest/end``                             Anexo I 1.02!D229
``E0004``               Id DPS ≠ concatenação (inclusive tpInscr × inscrição)        Anexo I 1.02!D156
``E0084``               emitente sem estabelecimento/domicílio no município          Anexo I 1.02!D209 (cenário configurável)
``E0120``               ``IM`` sem informações complementares no CNC                 Anexo I 1.02!D223 (cenário configurável)
``E0625``               ``pAliq`` com as cinco condições simultâneas                 Anexo I 1.02!D573
``E1289``               ``vISSQN ≠ vBC × pAliqAplic``                                Anexo I 1.02!D64 (``NFSe/infNFSe/valores``)
``E0014``               já existe NFS-e para série/número/município/emitente         Anexo I 1.02!D162 (resposta da consulta)
``E1831``               NFS-e indicada no pedido não existe no ADN                   Anexo II 1.02 ``RN EVENTO_PED.REG.EVENTO``!D31
``E0812``               autor do pedido ≠ base do CNPJ do certificado                Anexo II 1.02!D27 ("Verificar apenas o CNPJ base")
``E0822``               cancelamento fora do prazo do município                      Anexo II 1.02!D33 (cenário configurável)
``E0823``               cancelamento acima do valor permitido pelo município         Anexo II 1.02!D34 (cenário configurável)
``E2241``               chave de acesso não referencia o solicitante                 Contrato:604; SwaggerADN (tabela de erros)
``E2243``               ``cnpjConsulta`` sem o mesmo CNPJ base do certificado        Contrato:539; SwaggerADN (tabela de erros)
``E2244``               ``cnpjConsulta`` e ``cpfConsulta`` juntos                    Contrato:541; SwaggerADN (tabela de erros)
``E2245``               inscrição de terceiro sem procuração                         Contrato:543; SwaggerADN (tabela de erros)
======================  ==========================================================  =======================================

Leituras de simulação (a fonte nomeia a regra sem fixar o parâmetro, então o código decide e
registra onde decidiu):

- ``E0084``/``E0120``/``E0822``/``E0823`` dependem de cadastros (CNPJ/RFB, CNC NFS-e) e da
  parametrização municipal que o simulador não modela como dataset próprio: viram bandeiras e
  limites congelados em :class:`ParametrizacaoMunicipal`, resolvidos pelo chamador a partir de
  ``data/parametrizacao.json`` (design 005 §1.5 e §1.10).
- ``E0822``: o prazo corre sobre ``infNFSe/dhProc`` ("Data/Hora da validação da DPS e geração
  da NFS-e", ``tiposComplexos_v1.01.xsd``) comparado ao instante injetado; a fonte só diz
  "fora do prazo limite ... conforme parametrização do município emissor".
- ``E0823``: "valor da NFS-e a ser cancelada" é lido como ``infNFSe/valores/vLiq``.
- ``E1289``: o arredondamento do produto (meio para cima, 2 casas) não tem fonte; os campos
  ``TSDec15V2``/``TSDec1V2`` admitem casa decimal ausente. O trio mora em ``infNFSe/valores``,
  não na DPS 1.01 — por isso ``validar_emissao`` só o avalia quando o documento o carrega e
  :func:`conferir_proporcao_issqn_do_documento` existe para a NFS-e gerada.
- ``E0812``: a fonte só trata CNPJ. Com ``CPFAutor`` exige-se igualdade exata — 11 posições não
  têm base de 8 para comparar.
- ``E0625`` lê a aderência do convênio do município emissor: o dataset curado não modela
  divergência entre município emissor e de incidência.
- Autorização de consulta (``E2241``/``E2243``/``E2245``): a fonte fixa *"mesmo CNPJ base"* e
  *"exige procuração"*, mas o simulador não tem dataset de procuração (design 005 §1.4) — toda
  consulta autorizada pela base de 8 posições de CNPJ é aceita como ``CnpjBase`` e o ``CPF`` é
  comparado por igualdade exata, porque 11 posições não têm base.
- ``E2246``/``E2247`` (DV do CNPJ/CPF informado na consulta) **não são implementados**: nenhuma
  fonte do corpus define o algoritmo desses DVs (as notas §3.2 só validam empiricamente o DV da
  chave). Levantar ``codigo`` sem fonte seria forjar regra, então a forma da inscrição é o que se
  compara.
- Acesso a documento já localizado na Sefin ("o titular do certificado não é ator da NFS-e")
  não tem ``codigo`` no contrato — só status 403/401 com texto próprio
  (``SwaggerSefin:NFSe_Get``/``:Eventos_Get``). Por isso :class:`AcessoDeTerceiro` carrega a
  rejeição **sem** ``codigo`` e cabe à borda escolher o status.
"""

from __future__ import annotations

import xml.etree.ElementTree as ElementTree
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from types import MappingProxyType
from typing import Final

from nfse_sandbox.core.ids import IdDps, Leiaute

# --------------------------------------------------------------- literais do leiaute (XSD)
_AMBIENTE_HOMOLOGACAO: Final = "2"
_TP_EMIT_PRESTADOR: Final = "1"
_TP_EMIT_NAO_SUPORTADOS: Final = frozenset({"2", "3"})
_IDENT_CNPJ: Final = "CNPJ"
_IDENT_CPF: Final = "CPF"
_IDENT_NIF: Final = "NIF"
_IDENTIFICACOES_PESSOA: Final[Mapping[str, str]] = MappingProxyType(
    {
        _IDENT_CNPJ: _IDENT_CNPJ,
        _IDENT_CPF: _IDENT_CPF,
        _IDENT_NIF: _IDENT_NIF,
        "cNaoNIF": "cNaoNIF",
    }
)
_TIPO_INSCRICAO: Final[Mapping[str, str]] = MappingProxyType(
    {_IDENT_CNPJ: "2", _IDENT_CPF: "1"}
)
_AUTOR_EVENTO: Final[Mapping[str, str]] = MappingProxyType(
    {"CNPJAutor": _IDENT_CNPJ, "CPFAutor": _IDENT_CPF}
)
_GRUPO_EMITENTE: Final[Mapping[str, str]] = MappingProxyType(
    {_TP_EMIT_PRESTADOR: "prest", "2": "toma", "3": "interm"}
)
_LITERAL_ID_DPS: Final = "DPS"
_LARGURA_CNPJ: Final = 14
_LARGURA_CPF: Final = 11
_LARGURA_INSCRICAO: Final = 14
_LARGURA_SERIE: Final = 5
_LARGURA_NUMERO_DPS: Final = 15
_LARGURA_BASE_CNPJ: Final = 8

# --------------------------- valores nomados nas anotações dos tipos simples (XSD 1.01)
_SN_MEI: Final = "2"
_SN_ME_EPP: Final = "3"
_REGIME_APURACAO_SN: Final = "1"
_RETISSQN_NAO_RETIDO: Final = "1"
_BM_ISENCAO: Final = "1"
_BM_ALIQUOTA_DIFERENCIADA: Final = "4"
# Exceção do E0084 (Anexo I 1.02!D209): MEI/ME-EPP com estes códigos de tributação nacional.
_CODIGOS_TRIBUTACAO_ISENTOS: Final = frozenset(
    {"990201", "990301", "990302", "990303", "990304", "990305", "990401", "990501"}
)
# Cancelamento (Anexo II, `TIPO EVENTOS DE NFSe`): os únicos tipos com prazo e valor
# parametrizados — e os únicos que o simulador gera.
_CODIGOS_CANCELAMENTO: Final = frozenset({"101101", "105102"})
# ``TipoConsultaDistribuicao`` (Contrato:1549): como a consulta do ADN foi autorizada.
# ``Procuracao`` não é produzido — o simulador não modela procuração (design 005 §1.4).
_CONSULTA_CERTIFICADO: Final = "InscricaoCertificado"
_CONSULTA_CNPJ_BASE: Final = "CnpjBase"

_CEM: Final = Decimal(100)
_CENTAVO: Final = Decimal("0.01")

_LEIAUTE_POR_VERSAO: Final[Mapping[str, Leiaute]] = MappingProxyType(
    {"1.00": Leiaute.V1_01, "1.01": Leiaute.V1_01, "1.02": Leiaute.V1_02}
)


# ------------------------------------------------------------------- exceções sem código
# Campo obrigatório do leiaute ausente num documento que já passou por ``xsd.validar`` é bug
# interno do simulador, não rejeição do cliente: vira 500 na borda, nunca um código forjado.


class DocumentoInconsistente(ValueError):
    """Campo obrigatório do leiaute ausente — só alcançável se o XSD foi pulado."""

    def __init__(self, motivo: str) -> None:
        self.motivo = motivo
        super().__init__(f"Documento sem campo obrigatório do leiaute: {motivo}")


# ------------------------------------------------------------------ exceções do catálogo
class RejeicaoDeRegra(ValueError):
    """Exceção de domínio do catálogo; ``codigo`` é o `E####` traduzido por ``errors.py``."""

    codigo: str

    def __init__(self, motivo: str) -> None:
        self.motivo = motivo
        super().__init__(motivo)


class AmbienteDivergente(RejeicaoDeRegra):
    """E0006 — o ambiente da DPS diverge do ambiente de recebimento."""

    codigo = "E0006"

    def __init__(self, tp_amb: str) -> None:
        self.tp_amb = tp_amb
        super().__init__(
            f"tpAmb={tp_amb} diverge do ambiente {_AMBIENTE_HOMOLOGACAO} do simulador"
        )


class EmissaoPosteriorAoProcessamento(RejeicaoDeRegra):
    """E0008 — ``dhEmi`` posterior ao instante de processamento."""

    codigo = "E0008"

    def __init__(self, dh_emi: datetime, processado_em: datetime) -> None:
        self.dh_emi = dh_emi
        self.processado_em = processado_em
        super().__init__(
            f"dhEmi {dh_emi.isoformat()} é posterior a {processado_em.isoformat()}"
        )


class CompetenciaPosteriorAEmissao(RejeicaoDeRegra):
    """E0015 — ``dCompet`` posterior a ``dhEmi``."""

    codigo = "E0015"

    def __init__(self, competencia: date, emissao: date) -> None:
        self.competencia = competencia
        self.emissao = emissao
        super().__init__(f"competência {competencia} é posterior à emissão {emissao}")


class EmissaoPorTomadorOuIntermediario(RejeicaoDeRegra):
    """E9996 — emissão por tomador/intermediário não suportada neste emissor."""

    codigo = "E9996"

    def __init__(self, tp_emit: str) -> None:
        self.tp_emit = tp_emit
        super().__init__(
            f"tpEmit={tp_emit} (tomador/intermediário) sem emissão suportada pelo simulador"
        )


class PrestadorIdentificadoPorNif(RejeicaoDeRegra):
    """E0112 — prestador emitente identificado pelo NIF."""

    codigo = "E0112"

    def __init__(self, nif: str) -> None:
        self.nif = nif
        super().__init__(f"prestador emitente informado por NIF {nif}")


class NomePrestadorInformado(RejeicaoDeRegra):
    """E0121 — nome/razão social do prestador quando ele próprio é o emitente."""

    codigo = "E0121"

    def __init__(self, nome: str) -> None:
        self.nome = nome
        super().__init__(f"prestador emitente informou xNome {nome!r}")


class EnderecoPrestadorInformado(RejeicaoDeRegra):
    """E0128 — endereço do prestador quando ele próprio é o emitente."""

    codigo = "E0128"

    def __init__(self) -> None:
        super().__init__("prestador emitente informou o grupo de endereço")


class DpsIdDivergenteDaConcatenacao(RejeicaoDeRegra):
    """E0004 — o Id da DPS difere da concatenação dos campos correspondentes."""

    codigo = "E0004"

    def __init__(self, id_dps: str, esperado: str | None) -> None:
        self.id_dps = id_dps
        self.esperado = esperado
        if esperado is None:
            super().__init__(
                f"Id DPS {id_dps} sem concatenação possível: emitente sem CNPJ/CPF"
            )
        else:
            super().__init__(f"Id DPS {id_dps} difere da concatenação {esperado}")


class EmitenteSemEstabelecimentoNoMunicipio(RejeicaoDeRegra):
    """E0084 — emitente sem estabelecimento/domicílio no município emissor."""

    codigo = "E0084"

    def __init__(self, inscricao: str, municipio: str) -> None:
        self.inscricao = inscricao
        self.municipio = municipio
        super().__init__(
            f"CNPJ {inscricao} sem estabelecimento ou domicílio no município {municipio}"
        )


class InscricaoMunicipalSemComplemento(RejeicaoDeRegra):
    """E0120 — ``IM`` informado sem informações complementares registradas no CNC."""

    codigo = "E0120"

    def __init__(self, im: str, municipio: str) -> None:
        self.im = im
        self.municipio = municipio
        super().__init__(
            f"IM {im} informado sem registro complementar no CNC de {municipio}"
        )


class AliquotaNaoPermitidaNoSimples(RejeicaoDeRegra):
    """E0625 — ``pAliq`` com ME/EPP do Simples, sem retenção e sem benefício restritivo."""

    codigo = "E0625"

    def __init__(self, aliquota: Decimal) -> None:
        self.aliquota = aliquota
        super().__init__(
            f"alíquota {aliquota} informada para ME/EPP do Simples sem retenção de ISSQN"
        )


class ProporcaoIssqnInconsistente(RejeicaoDeRegra):
    """E1289 — ``vISSQN`` difere de ``vBC × pAliqAplic``."""

    codigo = "E1289"

    def __init__(self, v_issqn: Decimal, esperado: Decimal) -> None:
        self.v_issqn = v_issqn
        self.esperado = esperado
        super().__init__(f"vISSQN {v_issqn} difere de vBC × pAliqAplic = {esperado}")


class ConjuntoJaEmitido(RejeicaoDeRegra):
    """E0014 — já existe NFS-e para o conjunto série/número/município/emitente."""

    codigo = "E0014"

    def __init__(self, fatos: FatosDps) -> None:
        self.conjunto = (
            fatos.serie,
            fatos.numero_dps,
            fatos.municipio_emissor,
            fatos.documento_emitente,
        )
        super().__init__(
            f"já existe NFS-e para série {fatos.serie}, número {fatos.numero_dps}, "
            f"município {fatos.municipio_emissor}, emitente {fatos.documento_emitente}"
        )


class NfseInexistenteParaEvento(RejeicaoDeRegra):
    """E1831 — a NFS-e indicada no pedido não existe no ADN."""

    codigo = "E1831"

    def __init__(self, chave: str) -> None:
        self.chave = chave
        super().__init__(f"NFS-e {chave} não localizada no ambiente")


class AutorEventoDiferenteDoCertificado(RejeicaoDeRegra):
    """E0812 — o autor do pedido não corresponde ao titular do certificado."""

    codigo = "E0812"

    def __init__(self, autor: str, certificado: str) -> None:
        self.autor = autor
        self.certificado = certificado
        super().__init__(
            f"autor do pedido {autor} não corresponde à base do certificado {certificado}"
        )


class PrazoCancelamentoExpirado(RejeicaoDeRegra):
    """E0822 — cancelamento fora do prazo parametrizado pelo município emissor."""

    codigo = "E0822"

    def __init__(
        self, processada_em: datetime, prazo: timedelta, agora: datetime
    ) -> None:
        self.processada_em = processada_em
        self.prazo = prazo
        self.agora = agora
        super().__init__(
            f"NFS-e processada em {processada_em.isoformat()} com prazo de "
            f"{prazo.days} dias expirado em {agora.isoformat()}"
        )


class ValorAcimaDoLimiteDeCancelamento(RejeicaoDeRegra):
    """E0823 — valor da NFS-e acima do limite parametrizado para cancelamento."""

    codigo = "E0823"

    def __init__(self, valor: Decimal, limite: Decimal) -> None:
        self.valor = valor
        self.limite = limite
        super().__init__(
            f"valor da NFS-e {valor} acima do limite {limite} para cancelamento"
        )


class CnpjECpfNaConsulta(RejeicaoDeRegra):
    """E2244 — os dois parâmetros de consulta informados juntos (Contrato:541)."""

    codigo = "E2244"

    def __init__(self) -> None:
        super().__init__(
            "somente um dos campos cnpjConsulta ou cpfConsulta deve ser preenchido"
        )


class CnpjBaseDivergente(RejeicaoDeRegra):
    """E2243 — o CNPJ consultado não tem a base do contribuinte solicitante (Contrato:539)."""

    codigo = "E2243"

    def __init__(self, cnpj_consulta: str, inscricao: str) -> None:
        self.cnpj_consulta = cnpj_consulta
        self.inscricao = inscricao
        super().__init__(
            f"CNPJ consultado {cnpj_consulta} não tem a base de {inscricao}"
        )


class ProcuracaoInexistente(RejeicaoDeRegra):
    """E2245 — consulta a inscrição de terceiro sem procuração registrada (Contrato:543)."""

    codigo = "E2245"

    def __init__(self, inscricao_consultada: str, inscricao: str) -> None:
        self.inscricao_consultada = inscricao_consultada
        self.inscricao = inscricao
        super().__init__(
            f"não há procuração da inscrição {inscricao_consultada} "
            f"para a inscrição {inscricao}"
        )


class ChaveNaoReferenciaSolicitante(RejeicaoDeRegra):
    """E2241 — a chave consultada não referencia o contribuinte solicitante (Contrato:604)."""

    codigo = "E2241"

    def __init__(self, inscricao: str, documento: str) -> None:
        self.inscricao = inscricao
        self.documento = documento
        super().__init__(
            f"a inscrição da NFS-e {inscricao} não referencia o solicitante {documento}"
        )


class AcessoDeTerceiro(ValueError):
    """Titular do certificado que consulta não é ator do documento localizado.

    Sem ``codigo`` de propósito: a Sefin declara o status (403 na NFS-e, 401 nos eventos) e o
    texto oficial, mas nenhum ``E####`` (``SwaggerSefin:NFSe_Get``/``:Eventos_Get``) — a borda
    traduz com ``errors.resposta_sem_codigo``.
    """

    def __init__(self, inscricao: str, documento: str) -> None:
        self.inscricao = inscricao
        self.documento = documento
        super().__init__(
            f"o documento é da inscrição {inscricao} e o certificado é de {documento}"
        )


# ------------------------------------------------------------------------- entradas frozen
def _exigir_texto(valor: str, campo: str) -> None:
    if not isinstance(valor, str) or not valor.strip():
        raise ValueError(f"{campo} deve ser texto não vazio")


def _exigir_instante(valor: datetime, campo: str) -> None:
    if not isinstance(valor, datetime):
        raise TypeError(f"{campo} deve ser datetime, recebido {type(valor).__name__}")
    if valor.tzinfo is None or valor.tzinfo.utcoffset(valor) is None:
        raise ValueError(f"{campo} precisa de fuso horário (o leiaute exige TZD)")


@dataclass(frozen=True)
class Ator:
    """Inscrição federal do titular do certificado que transmite a operação."""

    documento: str

    def __post_init__(self) -> None:
        _exigir_texto(self.documento, "documento")
        if len(self.documento) not in (_LARGURA_CPF, _LARGURA_CNPJ):
            raise ValueError(
                f"documento deve ter {_LARGURA_CPF} (CPF) ou {_LARGURA_CNPJ} (CNPJ) "
                f"posições, tem {len(self.documento)}"
            )

    @property
    def base(self) -> str:
        """Base do CNPJ (8 primeiras posições); o CPF não tem base — vale inteiro."""
        if len(self.documento) == _LARGURA_CNPJ:
            return self.documento[:_LARGURA_BASE_CNPJ]
        return self.documento


@dataclass(frozen=True)
class ParametrizacaoMunicipal:
    """Parametrização do município emissor, já carregada em memória pelo composition root.

    As bandeiras de cadastro substituem os datasets que o simulador não modela (CNPJ/RFB e CNC
    NFS-e): quem monta o cenário escolhe o cenário de rejeição (``E0084``/``E0120``).
    ``tipos_beneficio`` mapeia o ``nBM`` informado na DPS ao tipo do benefício parametrizado
    pelo município (``TBMISSQN``: 1 isenção, 2/3 redução de BC, 4 alíquota diferenciada).
    """

    municipio: str
    convenio_aderente_ambiente_nacional: bool = True
    estabelecimento_no_municipio: bool = True
    informacoes_complementares_no_cnc: bool = True
    tipos_beneficio: Mapping[str, str] = MappingProxyType({})
    prazo_cancelamento: timedelta | None = None
    limite_valor_cancelamento: Decimal | None = None

    def __post_init__(self) -> None:
        _exigir_texto(self.municipio, "municipio")
        object.__setattr__(
            self, "tipos_beneficio", MappingProxyType(dict(self.tipos_beneficio))
        )
        if self.prazo_cancelamento is not None and self.prazo_cancelamento < timedelta(
            0
        ):
            raise ValueError("prazo_cancelamento não pode ser negativo")
        if (
            self.limite_valor_cancelamento is not None
            and self.limite_valor_cancelamento < Decimal(0)
        ):
            raise ValueError("limite_valor_cancelamento não pode ser negativo")


@dataclass(frozen=True)
class CenarioEmissao:
    """O que a borda injeta na avaliação das regras de emissão."""

    agora: datetime
    parametrizacao: ParametrizacaoMunicipal
    conjunto_ja_emitido: bool = False

    def __post_init__(self) -> None:
        _exigir_instante(self.agora, "agora")


@dataclass(frozen=True)
class CenarioEvento:
    """Pedido de evento contra a NFS-e persistida (``nfse_xml`` ausente = inexistente)."""

    agora: datetime
    parametrizacao: ParametrizacaoMunicipal
    nfse_xml: str | None = None

    def __post_init__(self) -> None:
        _exigir_instante(self.agora, "agora")


@dataclass(frozen=True)
class ValoresIssqn:
    """Trio ``vBC``/``pAliqAplic``/``vISSQN`` do grupo ``valores`` do documento."""

    base_calculo: Decimal
    aliquota_aplicada: Decimal
    valor_issqn: Decimal

    def __post_init__(self) -> None:
        for nome, valor in (
            ("vBC", self.base_calculo),
            ("pAliqAplic", self.aliquota_aplicada),
            ("vISSQN", self.valor_issqn),
        ):
            if not isinstance(valor, Decimal):
                raise TypeError(
                    f"{nome} deve ser Decimal, recebido {type(valor).__name__}"
                )
            if valor < 0:
                raise ValueError(f"{nome} não pode ser negativo")

    def conferir_proporcao(self) -> None:
        """E1289 — ``vISSQN`` deve ser igual a ``vBC × pAliqAplic`` (Anexo I 1.02!D64)."""
        esperado = (self.base_calculo * self.aliquota_aplicada / _CEM).quantize(
            _CENTAVO, rounding=ROUND_HALF_UP
        )
        if self.valor_issqn != esperado:
            raise ProporcaoIssqnInconsistente(self.valor_issqn, esperado)


# ----------------------------------------------------------------------------- projeções
@dataclass(frozen=True)
class FatosDps:
    """Campos da DPS que as regras consultam — projeção do documento, não o documento.

    ``chave_substituida`` é o único campo lido pela orquestração e não por uma regra: a DPS com
    ``infDPS/subst`` faz o simulador emitir também o evento ``105102`` (design 005 §1.6). É texto
    bruto de ``chSubstda`` — a conferência de DV pertence a ``core/ids.py``, que a faz em
    ``E0042``.
    """

    versao: str
    id_dps: str
    tp_amb: str
    dh_emi: datetime
    serie: str
    numero_dps: str
    competencia: date
    tp_emit: str
    municipio_emissor: str
    codigo_tributacao_nacional: str | None
    identificacao_prestador: str
    documento_prestador: str
    tipo_inscricao_emitente: str | None
    documento_emitente: str
    nif_informado: bool
    nome_prestador: str | None
    endereco_prestador_informado: bool
    inscricao_municipal: str | None
    op_simp_nac: str
    regime_apuracao_sn: str | None
    tipo_retencao_issqn: str | None
    aliquota: Decimal | None
    beneficio_numero: str | None
    valores_issqn: ValoresIssqn | None
    chave_substituida: str | None = None


@dataclass(frozen=True)
class FatosPedidoEvento:
    """Campos do ``pedRegEvento`` que as regras de evento consultam."""

    versao: str
    tipo_autor: str
    documento_autor: str
    chave_nfse: str
    codigo_evento: str

    @property
    def eh_cancelamento(self) -> bool:
        return self.codigo_evento in _CODIGOS_CANCELAMENTO


@dataclass(frozen=True)
class _NfseDoEvento:
    """Data de processamento e valor líquido da NFS-e persistida."""

    processada_em: datetime
    valor: Decimal

    def __post_init__(self) -> None:
        _exigir_instante(self.processada_em, "processada_em")


# --------------------------------------------------------------------------------- parsing
def _local(elemento: ElementTree.Element) -> str:
    return elemento.tag.rpartition("}")[2]


def _filho(pai: ElementTree.Element, nome: str) -> ElementTree.Element | None:
    """Primeiro filho de ``nome``, ignorando o namespace (o leiaute usa namespace padrão)."""
    return next((filho for filho in pai if _local(filho) == nome), None)


def _filho_obrigatorio(pai: ElementTree.Element, nome: str) -> ElementTree.Element:
    filho = _filho(pai, nome)
    if filho is None:
        raise DocumentoInconsistente(nome)
    return filho


def _texto(pai: ElementTree.Element, nome: str) -> str | None:
    """Texto do filho, aparado nas bordas — espaços internos são conteúdo (``xNome``)."""
    filho = _filho(pai, nome)
    if filho is None or filho.text is None:
        return None
    return filho.text.strip()


def _texto_obrigatorio(pai: ElementTree.Element, nome: str) -> str:
    valor = _texto(pai, nome)
    if not valor:
        raise DocumentoInconsistente(nome)
    return valor


def _atributo_obrigatorio(elemento: ElementTree.Element, nome: str) -> str:
    valor = elemento.get(nome)
    if not valor:
        raise DocumentoInconsistente(f"@{nome}")
    return valor


def _raiz_do_documento(xml: str) -> ElementTree.Element:
    raiz = ElementTree.fromstring(xml)
    _atributo_obrigatorio(raiz, "versao")
    return raiz


def _leiaute_da_versao(versao: str) -> Leiaute:
    leiaute = _LEIAUTE_POR_VERSAO.get(versao)
    if leiaute is None:
        raise DocumentoInconsistente(f"@versao {versao!r} sem leiaute conhecido")
    return leiaute


def _decimal(pai: ElementTree.Element, nome: str) -> Decimal | None:
    valor = _texto(pai, nome)
    return None if valor is None else Decimal(valor)


def _instante(pai: ElementTree.Element, nome: str) -> datetime:
    instant = datetime.fromisoformat(_texto_obrigatorio(pai, nome))
    if instant.tzinfo is None or instant.tzinfo.utcoffset(instant) is None:
        raise DocumentoInconsistente(f"{nome} sem fuso (TZD)")
    return instant


def _dia(pai: ElementTree.Element, nome: str) -> date:
    # ``TSData`` é ``AAAA-MM-DD`` pelo pattern de ``tiposSimples_v1.01.xsd:131``, embora a
    # documentação do grupo em ``TCInfDPS`` escreva "AAAAMMDD".
    return date.fromisoformat(_texto_obrigatorio(pai, nome))


def _identificacao_pessoa(
    grupo: ElementTree.Element, nomes: Mapping[str, str] = _IDENTIFICACOES_PESSOA
) -> tuple[str, str]:
    """``(tipo, valor)`` do ``choice`` de identificação do grupo da pessoa."""
    for filho in grupo:
        nome = _local(filho)
        if nome in nomes:
            return nomes[nome], _texto_obrigatorio(grupo, nome)
    raise DocumentoInconsistente("|".join(sorted(nomes)))


def _grupo_do_emitente(inf: ElementTree.Element, tp_emit: str) -> ElementTree.Element:
    nome = _GRUPO_EMITENTE.get(tp_emit, _GRUPO_EMITENTE[_TP_EMIT_PRESTADOR])
    return _filho_obrigatorio(inf, nome)


def _grupo_valores_issqn(elemento: ElementTree.Element) -> ElementTree.Element | None:
    """O ``valores`` que carrega o trio do ISSQN (``TCValoresNFSe``), não o do IBS/CBS."""
    for candidato in elemento.iter():
        if _local(candidato) != "valores":
            continue
        if (
            _filho(candidato, "vBC") is not None
            and _filho(candidato, "pAliqAplic") is not None
        ):
            return candidato
    return None


def _valores_issqn(valores: ElementTree.Element | None) -> ValoresIssqn | None:
    """Trio ``vBC``/``pAliqAplic``/``vISSQN``; incompleto = regra não avaliável."""
    if valores is None:
        return None
    base = _decimal(valores, "vBC")
    aliquota = _decimal(valores, "pAliqAplic")
    issqn = _decimal(valores, "vISSQN")
    if base is None or aliquota is None or issqn is None:
        return None
    return ValoresIssqn(base, aliquota, issqn)


def fatos_da_dps(xml: str) -> FatosDps:
    """Projeta a DPS em :class:`FatosDps`; exige XML bem-formado (o XSD veio antes)."""
    raiz = _raiz_do_documento(xml)
    inf = _filho_obrigatorio(raiz, "infDPS")
    prest = _filho_obrigatorio(inf, "prest")
    serv = _filho_obrigatorio(inf, "serv")
    valores = _filho(inf, "valores")
    trib = _filho_obrigatorio(valores, "trib") if valores is not None else None
    trib_mun = _filho(trib, "tribMun") if trib is not None else None
    reg_trib = _filho_obrigatorio(prest, "regTrib")
    tp_emit = _texto_obrigatorio(inf, "tpEmit")
    tipo_prestador, documento_prestador = _identificacao_pessoa(prest)
    emitente = _grupo_do_emitente(inf, tp_emit)
    tipo_emitente, documento_emitente = _identificacao_pessoa(emitente)
    bm = _filho(trib_mun, "BM") if trib_mun is not None else None
    return FatosDps(
        versao=_atributo_obrigatorio(raiz, "versao"),
        id_dps=_atributo_obrigatorio(inf, "Id"),
        tp_amb=_texto_obrigatorio(inf, "tpAmb"),
        dh_emi=_instante(inf, "dhEmi"),
        serie=_texto_obrigatorio(inf, "serie"),
        numero_dps=_texto_obrigatorio(inf, "nDPS"),
        competencia=_dia(inf, "dCompet"),
        tp_emit=tp_emit,
        municipio_emissor=_texto_obrigatorio(inf, "cLocEmi"),
        codigo_tributacao_nacional=_texto(
            _filho_obrigatorio(serv, "cServ"), "cTribNac"
        ),
        identificacao_prestador=tipo_prestador,
        documento_prestador=documento_prestador,
        tipo_inscricao_emitente=_TIPO_INSCRICAO.get(tipo_emitente),
        documento_emitente=documento_emitente,
        nif_informado=_texto(prest, _IDENT_NIF) is not None,
        nome_prestador=_texto(prest, "xNome"),
        endereco_prestador_informado=_filho(prest, "end") is not None,
        inscricao_municipal=_texto(prest, "IM"),
        op_simp_nac=_texto_obrigatorio(reg_trib, "opSimpNac"),
        regime_apuracao_sn=_texto(reg_trib, "regApTribSN"),
        tipo_retencao_issqn=_texto(trib_mun, "tpRetISSQN")
        if trib_mun is not None
        else None,
        aliquota=_decimal(trib_mun, "pAliq") if trib_mun is not None else None,
        beneficio_numero=_texto(bm, "nBM") if bm is not None else None,
        valores_issqn=_valores_issqn(_grupo_valores_issqn(raiz)),
        chave_substituida=_chave_substituida_da_dps(inf),
    )


def _chave_substituida_da_dps(inf: ElementTree.Element) -> str | None:
    """``infDPS/subst/chSubstda`` como texto, sem conferir DV — a conferência é de ``ids``."""
    subst = _filho(inf, "subst")
    return None if subst is None else _texto(subst, "chSubstda")


def fatos_do_pedido_evento(xml: str) -> FatosPedidoEvento:
    """Projeta o ``pedRegEvento``; autor e tipo do evento vêm dos ``choice`` do leiaute."""
    raiz = _raiz_do_documento(xml)
    inf = _filho_obrigatorio(raiz, "infPedReg")
    tipo_autor, documento_autor = _identificacao_pessoa(inf, _AUTOR_EVENTO)
    return FatosPedidoEvento(
        versao=_atributo_obrigatorio(raiz, "versao"),
        tipo_autor=tipo_autor,
        documento_autor=documento_autor,
        chave_nfse=_texto_obrigatorio(inf, "chNFSe"),
        codigo_evento=_codigo_evento_do_pedido(inf),
    )


def _codigo_evento_do_pedido(inf: ElementTree.Element) -> str:
    """O ``choice`` de 16 eventos do leiaute: ``e101101`` → ``101101``."""
    for filho in inf:
        nome = _local(filho)
        if nome.startswith("e") and nome[1:].isdigit():
            return nome[1:]
    raise DocumentoInconsistente("e101101|e105102|...")


def _nfse_do_evento(xml: str) -> _NfseDoEvento:
    """``infNFSe/dhProc`` e ``infNFSe/valores/vLiq`` — o que as regras de evento leem."""
    raiz = _raiz_do_documento(xml)
    inf = _filho_obrigatorio(raiz, "infNFSe")
    valor = _decimal(_filho_obrigatorio(inf, "valores"), "vLiq")
    if valor is None:
        raise DocumentoInconsistente("vLiq")
    return _NfseDoEvento(_instante(inf, "dhProc"), valor)


# ------------------------------------------------------------------------ regras de emissão
def validar_emissao(dps_xml: str, cena: CenarioEmissao) -> None:
    """Aplica as regras de emissão do catálogo sobre a DPS em texto."""
    conferir_emissao(fatos_da_dps(dps_xml), cena)


def conferir_emissao(fatos: FatosDps, cena: CenarioEmissao) -> None:
    """Levanta a primeira rejeição do catálogo; nunca captura (design 005 §3.3)."""
    _conferir_ambiente_e_datas(fatos, cena)
    _conferir_emitente(fatos)
    _conferir_identificacao(fatos)
    _conferir_cadastro_municipal(fatos, cena)
    _conferir_tributacao(fatos, cena)
    _conferir_unicidade(fatos, cena)


def _conferir_ambiente_e_datas(fatos: FatosDps, cena: CenarioEmissao) -> None:
    """E0006, E0008 e E0015 — o ``agora`` injetado faz o papel de ``dhProc``."""
    if fatos.tp_amb != _AMBIENTE_HOMOLOGACAO:
        raise AmbienteDivergente(fatos.tp_amb)
    if fatos.dh_emi > cena.agora:
        raise EmissaoPosteriorAoProcessamento(fatos.dh_emi, cena.agora)
    if fatos.competencia > fatos.dh_emi.date():
        raise CompetenciaPosteriorAEmissao(fatos.competencia, fatos.dh_emi.date())


def _conferir_emitente(fatos: FatosDps) -> None:
    """E9996, E0112, E0121 e E0128.

    ``TSEmitenteDPS`` enumera 1/2/3 (validado por ``E1235``), então, rejeitados 2 e 3, o resto
    do bloco já só roda com o prestador emitindo.
    """
    if fatos.tp_emit in _TP_EMIT_NAO_SUPORTADOS:
        raise EmissaoPorTomadorOuIntermediario(fatos.tp_emit)
    if fatos.nif_informado:
        raise PrestadorIdentificadoPorNif(fatos.documento_prestador)
    if fatos.nome_prestador is not None:
        raise NomePrestadorInformado(fatos.nome_prestador)
    if fatos.endereco_prestador_informado:
        raise EnderecoPrestadorInformado()


def _concatenacao_esperada(fatos: FatosDps) -> str | None:
    """``DPS`` + Cód.Mun.Emi.(7) + Tp.Inscr.(1) + Inscrição(14) + Série(5) + Núm.DPS(15)."""
    if fatos.tipo_inscricao_emitente is None:
        return None
    if len(fatos.documento_emitente) not in (_LARGURA_CPF, _LARGURA_CNPJ):
        return None
    return "".join(
        (
            _LITERAL_ID_DPS,
            fatos.municipio_emissor,
            fatos.tipo_inscricao_emitente,
            fatos.documento_emitente.zfill(_LARGURA_INSCRICAO),
            fatos.serie.zfill(_LARGURA_SERIE),
            fatos.numero_dps.zfill(_LARGURA_NUMERO_DPS),
        )
    )


def _conferir_identificacao(fatos: FatosDps) -> None:
    """E0004 — forma do Id (``ids.IdDps``, também ``E0004``) e concatenação dos campos."""
    IdDps.parse(fatos.id_dps, _leiaute_da_versao(fatos.versao))
    esperado = _concatenacao_esperada(fatos)
    if esperado is None or fatos.id_dps != esperado:
        raise DpsIdDivergenteDaConcatenacao(fatos.id_dps, esperado)


def _dispensado_de_cadastro(fatos: FatosDps) -> bool:
    """Exceção do E0084: MEI/ME-EPP com código de tributação nacional da lista (Anexo I!D209)."""
    return (
        fatos.op_simp_nac in (_SN_MEI, _SN_ME_EPP)
        and fatos.codigo_tributacao_nacional in _CODIGOS_TRIBUTACAO_ISENTOS
    )


def _conferir_cadastro_municipal(fatos: FatosDps, cena: CenarioEmissao) -> None:
    """E0084 e E0120 — cenários configuráveis lidos da parametrização injetada.

    As duas condições citam ``tpEmit = 1``; o bloco já roda depois de ``E9996``, que
    rejeita tomador/intermediário, então o emitente só pode ser o prestador.
    """
    cadastro = cena.parametrizacao
    if (
        fatos.identificacao_prestador == _IDENT_CNPJ
        and not _dispensado_de_cadastro(fatos)
        and not cadastro.estabelecimento_no_municipio
    ):
        raise EmitenteSemEstabelecimentoNoMunicipio(
            fatos.documento_prestador, fatos.municipio_emissor
        )
    if (
        fatos.inscricao_municipal is not None
        and not cadastro.informacoes_complementares_no_cnc
    ):
        raise InscricaoMunicipalSemComplemento(
            fatos.inscricao_municipal, fatos.municipio_emissor
        )


def _beneficio_restritivo(fatos: FatosDps, cena: CenarioEmissao) -> bool:
    """Benefício que afasta E0625: isenção ou alíquota diferenciada (``TBMISSQN``)."""
    if fatos.beneficio_numero is None:
        return False
    tipo = cena.parametrizacao.tipos_beneficio.get(fatos.beneficio_numero)
    return tipo in (_BM_ISENCAO, _BM_ALIQUOTA_DIFERENCIADA)


def _aliquota_vedada(fatos: FatosDps, cena: CenarioEmissao) -> bool:
    """As cinco condições simultâneas do E0625 (Anexo I 1.02!D573)."""
    if (
        fatos.op_simp_nac != _SN_ME_EPP
        or fatos.regime_apuracao_sn != _REGIME_APURACAO_SN
    ):
        return False
    if fatos.tipo_retencao_issqn != _RETISSQN_NAO_RETIDO:
        return False
    if not cena.parametrizacao.convenio_aderente_ambiente_nacional:
        return False
    return not _beneficio_restritivo(fatos, cena)


def _conferir_tributacao(fatos: FatosDps, cena: CenarioEmissao) -> None:
    """E0625 e E1289 — alíquota vedada e coerência aritmética do ISSQN."""
    if fatos.aliquota is not None and _aliquota_vedada(fatos, cena):
        raise AliquotaNaoPermitidaNoSimples(fatos.aliquota)
    if fatos.valores_issqn is not None:
        fatos.valores_issqn.conferir_proporcao()


def conferir_proporcao_issqn_do_documento(xml: str) -> None:
    """E1289 sobre qualquer documento que carregue o trio (a NFS-e gerada, não a DPS 1.01)."""
    valores = _valores_issqn(_grupo_valores_issqn(_raiz_do_documento(xml)))
    if valores is not None:
        valores.conferir_proporcao()


def _conferir_unicidade(fatos: FatosDps, cena: CenarioEmissao) -> None:
    """E0014 — a existência vem da consulta do use case, resolvida no conjunto da DPS."""
    if cena.conjunto_ja_emitido:
        raise ConjuntoJaEmitido(fatos)


# -------------------------------------------------------------------------- regras de evento
def validar_evento(pedido_xml: str, ator: Ator, cena: CenarioEvento) -> None:
    """Aplica as regras de evento do catálogo sobre o ``pedRegEvento`` em texto."""
    conferir_evento(fatos_do_pedido_evento(pedido_xml), ator, cena)


def conferir_evento(fatos: FatosPedidoEvento, ator: Ator, cena: CenarioEvento) -> None:
    """Levanta a primeira rejeição: E1831 → E0812 → E0822 → E0823."""
    if cena.nfse_xml is None:
        raise NfseInexistenteParaEvento(fatos.chave_nfse)
    if not _autor_corresponde_ao_certificado(fatos, ator):
        raise AutorEventoDiferenteDoCertificado(fatos.documento_autor, ator.documento)
    if not fatos.eh_cancelamento:
        return
    nfse = _nfse_do_evento(cena.nfse_xml)
    _conferir_prazo_cancelamento(nfse, cena)
    _conferir_valor_cancelamento(nfse, cena)


def _autor_corresponde_ao_certificado(fatos: FatosPedidoEvento, ator: Ator) -> bool:
    """E0812 — CNPJ comparado pela base de 8 posições; CPF, pela igualdade exata."""
    autor = Ator(fatos.documento_autor)
    if len(autor.documento) != len(ator.documento):
        return False
    return autor.base == ator.base


def _conferir_prazo_cancelamento(nfse: _NfseDoEvento, cena: CenarioEvento) -> None:
    """E0822 — sem prazo parametrizado, não há limite a violar."""
    prazo = cena.parametrizacao.prazo_cancelamento
    if prazo is None or cena.agora - nfse.processada_em <= prazo:
        return
    raise PrazoCancelamentoExpirado(nfse.processada_em, prazo, cena.agora)


def _conferir_valor_cancelamento(nfse: _NfseDoEvento, cena: CenarioEvento) -> None:
    """E0823 — sem limite parametrizado, qualquer valor é cancelável."""
    limite = cena.parametrizacao.limite_valor_cancelamento
    if limite is None or nfse.valor <= limite:
        return
    raise ValorAcimaDoLimiteDeCancelamento(nfse.valor, limite)


# ------------------------------------------------------------------ autorização de consulta
def _mesmo_contribuinte(documento: str, ator: Ator) -> bool:
    """Base de 8 posições para CNPJ, igualdade exata para CPF (a mesma leitura do ``E0812``)."""
    if len(documento) != len(ator.documento):
        return False
    if len(documento) == _LARGURA_CNPJ:
        return documento[:_LARGURA_BASE_CNPJ] == ator.base
    return documento == ator.documento


@dataclass(frozen=True)
class InscricaoAutorizada:
    """Inscrição cuja sequência de NSU o ADN pode ler, e o ``TipoConsulta`` que a autoriza."""

    inscricao: str
    tipo_consulta: str

    def __post_init__(self) -> None:
        _exigir_texto(self.inscricao, "inscricao")
        permitidos = (_CONSULTA_CERTIFICADO, _CONSULTA_CNPJ_BASE)
        if self.tipo_consulta not in permitidos:
            raise ValueError(
                f"tipo_consulta de distribuição inesperado: {self.tipo_consulta!r}"
            )


def autorizar_distribuicao(
    ator: Ator, cnpj_consulta: str | None, cpf_consulta: str | None
) -> InscricaoAutorizada:
    """Resolve a inscrição consultada pelo ADN (Contrato:437–457).

    Sem parâmetro de consulta vale o titular do certificado; com CNPJ de mesma base vale o
    estabelecimento consultado (``CnpjBase``); inscrição de terceiro exigiria procuração, que o
    simulador não modela — ``Procuracao`` nunca é devolvido como ``tipo_consulta``.
    """
    if cnpj_consulta is not None and cpf_consulta is not None:
        raise CnpjECpfNaConsulta()
    if cnpj_consulta is not None:
        return _autorizar_por_cnpj(ator, cnpj_consulta)
    if cpf_consulta is not None:
        return _autorizar_por_cpf(ator, cpf_consulta)
    return InscricaoAutorizada(ator.documento, _CONSULTA_CERTIFICADO)


def _autorizar_por_cnpj(ator: Ator, cnpj_consulta: str) -> InscricaoAutorizada:
    if cnpj_consulta == ator.documento:
        return InscricaoAutorizada(cnpj_consulta, _CONSULTA_CERTIFICADO)
    if not _mesmo_contribuinte(cnpj_consulta, ator):
        raise CnpjBaseDivergente(cnpj_consulta, ator.documento)
    return InscricaoAutorizada(cnpj_consulta, _CONSULTA_CNPJ_BASE)


def _autorizar_por_cpf(ator: Ator, cpf_consulta: str) -> InscricaoAutorizada:
    if not _mesmo_contribuinte(cpf_consulta, ator):
        raise ProcuracaoInexistente(cpf_consulta, ator.documento)
    return InscricaoAutorizada(cpf_consulta, _CONSULTA_CERTIFICADO)


def conferir_referencia_da_chave(ator: Ator, inscricao: str) -> None:
    """E2241 — a distribuição por chave só entrega nota que referencia o solicitante."""
    if not _mesmo_contribuinte(inscricao, ator):
        raise ChaveNaoReferenciaSolicitante(inscricao, ator.documento)


def conferir_titularidade_da_consulta(ator: Ator, inscricao: str) -> None:
    """Acesso Sefin a documento alheio — rejeição sem ``codigo`` do catálogo (403/401)."""
    if not _mesmo_contribuinte(inscricao, ator):
        raise AcessoDeTerceiro(inscricao, ator.documento)
