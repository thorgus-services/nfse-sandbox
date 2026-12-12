"""Router da parametrização municipal — as seis consultas read-only do ADN (design §1.10/§2.5).

O contrato declara estas rotas com 200/400/404 e **sem** `E####`: cada schema é um
`ResultadoConsulta*` com `mensagem` para os desfechos negativos. Por isso este módulo não usa
`errors.traduzir_erro` (o catálogo é de `E####`) nem `errors.resposta_sem_codigo` (exclusivo da
Sefin): a borda valida forma/competência → consulta as estruturas frozen → monta o corpo.

Separação de responsabilidades:

- **carga** (`carregar_parametrizacao`) acontece **uma vez**, no composition root (T15). Este
  módulo é o dono do shape de `data/parametrizacao.json` porque o dataset é `snake_case` e
  `api/models.py` só reproduz o casing do contrato; nenhum handler lê disco;
- **estruturas frozen** (`Vigencia`, `ParametrizacaoDoMunicipio`, ...) não são pydantic — o
  `core` continua livre de framework e o T15 reusa `CenarioDeRegra` para montar o
  `rules.ParametrizacaoMunicipal` (prazo/limite já em `timedelta`/`Decimal`-equivalente);
- **router fino**: os 6 handlers só resolvem município/competência, delegam a um `_consultar_*`
  e serializam o `ResultadoConsulta*` com `exclude_none` (o corpo do contrato não declara
  `required`; campo sem valor documentado — como `tipoReducaoBC` — fica ausente, nunca `null`
  num `$ref`).

O router já sai com o prefixo `/parametrizacao` (como o do ADN com `/contribuintes`).

Design: ``specs/005-api/design.md`` §1.1, §1.10, §2.5 e §3.7.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from importlib import resources
from types import MappingProxyType
from typing import Any, Final, TypeAlias

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from nfse_sandbox.api import models
from nfse_sandbox.errors import formatar_instante

__all__ = [
    "DependenciasParametrizacao",
    "ParametrizacaoDoMunicipio",
    "Parametrizacoes",
    "carregar_parametrizacao",
    "criar_router",
]

_LARGURA_IBGE_CODIGO_MUNICIPIO: Final = 7
_LARGURA_NUMERO_BENEFICIO: Final = 14
# O leiaute exige TZD e o dataset usa -03:00 em todas as vigências; uma competência sem fuso
# (`yyyy-MM-dd`, aceita pelo contrato) é interpretada nesse mesmo fuso.
_FUSO_DO_LEIAUTE: Final = timezone(timedelta(hours=-3))

_Resposta: TypeAlias = (
    models.ResultadoConsultaConfiguracoesConvenio
    | models.ResultadoConsultaAliquotas
    | models.ResultadoConsultaRegimesEspeciais
    | models.ResultadoConsultaRetencoes
    | models.ResultadoConsultaBeneficio
)
_FabricaDeResposta: TypeAlias = Callable[..., _Resposta]


# --------------------------------------------------------------------- estruturas do dataset
def _exigir_texto(valor: str, campo: str) -> None:
    if not isinstance(valor, str) or not valor.strip():
        raise ValueError(f"{campo} deve ser texto não vazio")


def _exigir_instante(valor: datetime, campo: str) -> None:
    if not isinstance(valor, datetime):
        raise TypeError(f"{campo} deve ser datetime, recebido {type(valor).__name__}")
    if valor.tzinfo is None or valor.tzinfo.utcoffset(valor) is None:
        raise ValueError(f"{campo} precisa de fuso horário (o leiaute exige TZD)")


@dataclass(frozen=True)
class Vigencia:
    """Intervalo ``[inicio, fim)`` — ``fim`` nulo é a vigência aberta do dataset."""

    inicio: datetime
    fim: datetime | None = None

    def __post_init__(self) -> None:
        _exigir_instante(self.inicio, "inicio")
        if self.fim is not None:
            _exigir_instante(self.fim, "fim")
            if self.fim <= self.inicio:
                raise ValueError("fim deve ser posterior a inicio")

    def vigente(self, instante: datetime) -> bool:
        """O instante pertence à vigência (fim exclusivo, como em `test_carga`)."""
        return self.inicio <= instante and (self.fim is None or instante < self.fim)


@dataclass(frozen=True)
class Convenio:
    """Os seis parâmetros do convênio municipal, com os enumerados do contrato."""

    tipo_convenio: models.TipoConvenio
    aderente_ambiente_nacional: models.TipoSimNao
    aderente_emissor_nacional: models.TipoSimNao
    situacao_emissao_padrao_contribuintes_rfb: (
        models.TipoSituacaoEmissaoPadraoContribuintesRFB
    )
    aderente_man: models.TipoSimNao
    permite_aproveitamento_de_creditos: bool | None = None


@dataclass(frozen=True)
class CenarioDeRegra:
    """Os substitutos de cadastro que `core/rules.py` consome (design §1.5)."""

    estabelecimento_no_municipio: bool
    informacoes_complementares_no_cnc: bool
    prazo_cancelamento_dias: int | None = None
    limite_valor_cancelamento: Decimal | None = None


@dataclass(frozen=True)
class AliquotaParametrizada:
    """Uma vigência de alíquota para um código de tributação nacional."""

    codigo_servico: str
    incidencia: str
    aliquota: Decimal
    vigencia: Vigencia

    def __post_init__(self) -> None:
        _exigir_texto(self.codigo_servico, "codigo_servico")
        _exigir_texto(self.incidencia, "incidencia")
        if not isinstance(self.aliquota, Decimal) or self.aliquota < 0:
            raise ValueError("aliquota deve ser Decimal não negativo")


@dataclass(frozen=True)
class RegimeEspecialParametrizado:
    """Uma vigência de regime especial (`codigo_regime` é o `TSRegEspTrib` oficial)."""

    codigo_servico: str
    codigo_regime: str
    situacao: models.TipoConfiguracaoRegimeEspecial
    vigencia: Vigencia
    observacoes: str | None = None

    def __post_init__(self) -> None:
        _exigir_texto(self.codigo_servico, "codigo_servico")
        _exigir_texto(self.codigo_regime, "codigo_regime")


@dataclass(frozen=True)
class RetencaoServicoParametrizado:
    """Vigências de retenção de um código completo de serviço."""

    codigo_completo: str
    historico: tuple[Vigencia, ...]

    def __post_init__(self) -> None:
        _exigir_texto(self.codigo_completo, "codigo_completo")
        object.__setattr__(self, "historico", tuple(self.historico))
        if not self.historico:
            raise ValueError("servico retido precisa de ao menos uma vigência")


@dataclass(frozen=True)
class RetencaoMunicipalParametrizada:
    """Uma norma de retenção municipal e os serviços que ela alcança."""

    descricao: str
    vigencia: Vigencia
    tipos_retencao: tuple[models.TipoRetencaoISSQN, ...]
    servicos: tuple[RetencaoServicoParametrizado, ...] = ()

    def __post_init__(self) -> None:
        _exigir_texto(self.descricao, "descricao")
        object.__setattr__(self, "tipos_retencao", tuple(self.tipos_retencao))
        object.__setattr__(self, "servicos", tuple(self.servicos))


@dataclass(frozen=True)
class ArtigoSextoParametrizado:
    """A retenção do artigo 6º e seu histórico de vigências."""

    habilitado: bool
    historico: tuple[Vigencia, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "historico", tuple(self.historico))


@dataclass(frozen=True)
class RetencoesParametrizadas:
    """O bloco `retencoes` do município."""

    artigo_sexto: ArtigoSextoParametrizado
    municipais: tuple[RetencaoMunicipalParametrizada, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "municipais", tuple(self.municipais))


@dataclass(frozen=True)
class BeneficioServicoParametrizado:
    """Vigência de um serviço alcançado por um benefício."""

    codigo_servico: str
    vigencia: Vigencia

    def __post_init__(self) -> None:
        _exigir_texto(self.codigo_servico, "codigo_servico")


@dataclass(frozen=True)
class BeneficioParametrizado:
    """Um benefício municipal (`numero_beneficio` segue `TSNumBeneficioMunicipal`)."""

    numero_beneficio: str
    descricao: str
    tipo_beneficio: models.TipoBeneficioMunicipal
    vigencia: Vigencia
    tipo_reducao_bc: models.TipoReducaoBaseDeCalculo | None = None
    reducao_percentual_bc: Decimal | None = None
    aliquota_diferenciada: Decimal | None = None
    restrito_ao_municipio: bool | None = None
    servicos: tuple[BeneficioServicoParametrizado, ...] = ()

    def __post_init__(self) -> None:
        _exigir_texto(self.numero_beneficio, "numero_beneficio")
        _exigir_texto(self.descricao, "descricao")
        object.__setattr__(self, "servicos", tuple(self.servicos))


@dataclass(frozen=True)
class ParametrizacaoDoMunicipio:
    """Tudo o que o município parametriza: consulta read-only e cenários das regras."""

    municipio: str
    convenio: Convenio
    cenario: CenarioDeRegra
    retencoes: RetencoesParametrizadas
    aliquotas: tuple[AliquotaParametrizada, ...] = ()
    regimes_especiais: tuple[RegimeEspecialParametrizado, ...] = ()
    beneficios: tuple[BeneficioParametrizado, ...] = ()

    def __post_init__(self) -> None:
        if (
            not self.municipio.isdigit()
            or len(self.municipio) != _LARGURA_IBGE_CODIGO_MUNICIPIO
        ):
            raise ValueError("municipio deve ser o código IBGE de 7 dígitos")
        object.__setattr__(self, "aliquotas", tuple(self.aliquotas))
        object.__setattr__(self, "regimes_especiais", tuple(self.regimes_especiais))
        object.__setattr__(self, "beneficios", tuple(self.beneficios))


@dataclass(frozen=True)
class Parametrizacoes:
    """O dataset inteiro, indexado pelo código IBGE do município."""

    por_municipio: Mapping[str, ParametrizacaoDoMunicipio]

    def __post_init__(self) -> None:
        mapa = dict(self.por_municipio)
        for codigo, municipio in mapa.items():
            if codigo != municipio.municipio:
                raise ValueError(
                    f"chave {codigo} não corresponde ao município {municipio.municipio}"
                )
        object.__setattr__(self, "por_municipio", MappingProxyType(mapa))

    def obter(self, codigo: str) -> ParametrizacaoDoMunicipio | None:
        """Município parametrizado ou ``None`` (o 404 «sem parametrização»)."""
        return self.por_municipio.get(codigo)


# ------------------------------------------------------------------------------- carga (root)
def _instante(texto: str) -> datetime:
    return datetime.fromisoformat(texto)


def _instante_ou_nulo(texto: str | None) -> datetime | None:
    return None if texto is None else _instante(texto)


def _decimal(texto: str) -> Decimal:
    return Decimal(texto)


def _decimal_ou_nulo(texto: str | None) -> Decimal | None:
    return None if texto is None else _decimal(texto)


def _vigencia(registro: Mapping[str, Any]) -> Vigencia:
    return Vigencia(
        inicio=_instante(registro["data_inicio_vigencia"]),
        fim=_instante_ou_nulo(registro["data_fim_vigencia"]),
    )


def _ler_convenio(registro: Mapping[str, Any]) -> Convenio:
    return Convenio(
        tipo_convenio=registro["tipo_convenio"],
        aderente_ambiente_nacional=registro["aderente_ambiente_nacional"],
        aderente_emissor_nacional=registro["aderente_emissor_nacional"],
        situacao_emissao_padrao_contribuintes_rfb=registro[
            "situacao_emissao_padrao_contribuintes_rfb"
        ],
        aderente_man=registro["aderente_man"],
        permite_aproveitamento_de_creditos=registro[
            "permite_aproveitamento_de_creditos"
        ],
    )


def _ler_cenario(registro: Mapping[str, Any]) -> CenarioDeRegra:
    return CenarioDeRegra(
        estabelecimento_no_municipio=registro["estabelecimento_no_municipio"],
        informacoes_complementares_no_cnc=registro["informacoes_complementares_no_cnc"],
        prazo_cancelamento_dias=registro["prazo_cancelamento_dias"],
        limite_valor_cancelamento=_decimal_ou_nulo(
            registro["limite_valor_cancelamento"]
        ),
    )


def _ler_aliquota(registro: Mapping[str, Any]) -> AliquotaParametrizada:
    return AliquotaParametrizada(
        codigo_servico=registro["codigo_servico"],
        incidencia=registro["incidencia"],
        aliquota=_decimal(registro["aliquota"]),
        vigencia=_vigencia(registro),
    )


def _ler_regime(registro: Mapping[str, Any]) -> RegimeEspecialParametrizado:
    return RegimeEspecialParametrizado(
        codigo_servico=registro["codigo_servico"],
        codigo_regime=registro["codigo_regime"],
        situacao=registro["situacao"],
        vigencia=_vigencia(registro),
        observacoes=registro["observacoes"],
    )


def _ler_servico_retencao(
    registro: Mapping[str, Any],
) -> RetencaoServicoParametrizado:
    return RetencaoServicoParametrizado(
        codigo_completo=registro["codigo_completo"],
        historico=tuple(_vigencia(item) for item in registro["historico"]),
    )


def _ler_retencao(registro: Mapping[str, Any]) -> RetencaoMunicipalParametrizada:
    return RetencaoMunicipalParametrizada(
        descricao=registro["descricao"],
        vigencia=_vigencia(registro),
        tipos_retencao=tuple(registro["tipos_retencao"]),
        servicos=tuple(_ler_servico_retencao(item) for item in registro["servicos"]),
    )


def _ler_retencoes(registro: Mapping[str, Any]) -> RetencoesParametrizadas:
    return RetencoesParametrizadas(
        artigo_sexto=ArtigoSextoParametrizado(
            habilitado=registro["artigo_sexto"]["habilitado"],
            historico=tuple(
                _vigencia(item) for item in registro["artigo_sexto"]["historico"]
            ),
        ),
        municipais=tuple(_ler_retencao(item) for item in registro["municipais"]),
    )


def _ler_beneficio_servico(
    registro: Mapping[str, Any],
) -> BeneficioServicoParametrizado:
    return BeneficioServicoParametrizado(
        codigo_servico=registro["codigo_servico"],
        vigencia=_vigencia(registro),
    )


def _ler_beneficio(registro: Mapping[str, Any]) -> BeneficioParametrizado:
    return BeneficioParametrizado(
        numero_beneficio=registro["numero_beneficio"],
        descricao=registro["descricao"],
        tipo_beneficio=registro["tipo_beneficio"],
        tipo_reducao_bc=registro["tipo_reducao_bc"],
        reducao_percentual_bc=_decimal_ou_nulo(registro["reducao_percentual_bc"]),
        aliquota_diferenciada=_decimal_ou_nulo(registro["aliquota_diferenciada"]),
        restrito_ao_municipio=registro["restrito_ao_municipio"],
        vigencia=_vigencia(registro),
        servicos=tuple(_ler_beneficio_servico(item) for item in registro["servicos"]),
    )


def _ler_municipio(registro: Mapping[str, Any]) -> ParametrizacaoDoMunicipio:
    return ParametrizacaoDoMunicipio(
        municipio=registro["codigo_municipio"],
        convenio=_ler_convenio(registro["convenio"]),
        cenario=_ler_cenario(registro["cenarios_de_regra"]),
        retencoes=_ler_retencoes(registro["retencoes"]),
        aliquotas=tuple(_ler_aliquota(item) for item in registro["aliquotas"]),
        regimes_especiais=tuple(
            _ler_regime(item) for item in registro["regimes_especiais"]
        ),
        beneficios=tuple(_ler_beneficio(item) for item in registro["beneficios"]),
    )


def carregar_parametrizacao() -> Parametrizacoes:
    """Lê `data/parametrizacao.json` uma única vez, no composition root (design §1.10)."""
    recurso = resources.files("nfse_sandbox").joinpath("data", "parametrizacao.json")
    try:
        dados = json.loads(recurso.read_text(encoding="utf-8"))
    except FileNotFoundError as erro:  # pragma: no cover - dataset empacotado
        raise RuntimeError(
            "dataset data/parametrizacao.json ausente do pacote"
        ) from erro
    municipios: dict[str, ParametrizacaoDoMunicipio] = {}
    for registro in dados["parametrizacoes"]:
        municipio = _ler_municipio(registro)
        if municipio.municipio in municipios:
            raise ValueError(
                f"município {municipio.municipio} parametrizado duas vezes"
            )
        municipios[municipio.municipio] = municipio
    return Parametrizacoes(municipios)


# ------------------------------------------------------------------ consulta (read-only, pura)
def _inicio(vigencia: Vigencia) -> str:
    return formatar_instante(vigencia.inicio)


def _fim(vigencia: Vigencia) -> str | None:
    return None if vigencia.fim is None else formatar_instante(vigencia.fim)


def _modelo_convenio(convenio: Convenio) -> models.ParametrosConfiguracaoConvenio:
    return models.ParametrosConfiguracaoConvenio(
        tipoConvenioDeserializationSetter=convenio.tipo_convenio,
        aderenteAmbienteNacional=convenio.aderente_ambiente_nacional,
        aderenteEmissorNacional=convenio.aderente_emissor_nacional,
        situacaoEmissaoPadraoContribuintesRFB=convenio.situacao_emissao_padrao_contribuintes_rfb,
        aderenteMAN=convenio.aderente_man,
        permiteAproveitametoDeCreditos=convenio.permite_aproveitamento_de_creditos,
    )


def _modelo_aliquota(item: AliquotaParametrizada) -> models.Aliquota:
    return models.Aliquota(
        Incidencia=item.incidencia,
        Aliq=float(item.aliquota),
        DtIni=_inicio(item.vigencia),
        DtFim=_fim(item.vigencia),
    )


def _modelo_regime(item: RegimeEspecialParametrizado) -> models.RegimeEspecial:
    return models.RegimeEspecial(
        situacao=item.situacao,
        dataInicio=_inicio(item.vigencia),
        dataFim=_fim(item.vigencia),
        observacoes=item.observacoes,
    )


def _modelo_retencao(
    item: RetencaoMunicipalParametrizada, instante: datetime
) -> models.RetencaoMunicipal:
    servicos = [
        models.RetencaoMunicipalPorCodigoServico(
            codigoCompleto=servico.codigo_completo,
            historico=[
                models.RetencaoMunicipalServico(
                    dataInicioVigencia=_inicio(vigencia),
                    dataFimVigencia=_fim(vigencia),
                )
                for vigencia in servico.historico
                if vigencia.vigente(instante)
            ],
        )
        for servico in item.servicos
        if any(vigencia.vigente(instante) for vigencia in servico.historico)
    ]
    return models.RetencaoMunicipal(
        descricao=item.descricao,
        dataInicioVigencia=_inicio(item.vigencia),
        dataFimVigencia=_fim(item.vigencia),
        tiposRetencao=list(item.tipos_retencao),
        servicos=servicos,
    )


def _modelo_retencoes(
    retencoes: RetencoesParametrizadas, instante: datetime
) -> models.Retencoes:
    artigo = models.RetencoesArtigoSexto(
        habilitado=retencoes.artigo_sexto.habilitado,
        historico=[
            models.RetencaoArtigoSexto(
                dataInicioVigencia=_inicio(vigencia),
                dataFimVigencia=_fim(vigencia),
            )
            for vigencia in retencoes.artigo_sexto.historico
            if vigencia.vigente(instante)
        ],
    )
    municipais = [
        _modelo_retencao(item, instante)
        for item in retencoes.municipais
        if item.vigencia.vigente(instante)
    ]
    return models.Retencoes(artigoSexto=artigo, retencoesMunicipais=municipais)


def _modelo_beneficio(
    item: BeneficioParametrizado, instante: datetime
) -> models.Beneficio:
    servicos = [
        models.BeneficioServico(
            codigoServico=servico.codigo_servico,
            dataInicioVigencia=_inicio(servico.vigencia),
            dataFimVigencia=_fim(servico.vigencia),
        )
        for servico in item.servicos
        if servico.vigencia.vigente(instante)
    ]
    return models.Beneficio(
        codigoBeneficio=item.numero_beneficio,
        descricao=item.descricao,
        dataInicioVigencia=_inicio(item.vigencia),
        dataFimVigencia=_fim(item.vigencia),
        tipoBeneficio=item.tipo_beneficio,
        tipoReducaoBC=item.tipo_reducao_bc,
        reducaoPercentualBC=(
            None
            if item.reducao_percentual_bc is None
            else float(item.reducao_percentual_bc)
        ),
        aliquotaDiferenciada=(
            None
            if item.aliquota_diferenciada is None
            else float(item.aliquota_diferenciada)
        ),
        restritoAoMunicipio=item.restrito_ao_municipio,
        servicos=servicos,
    )


# ----------------------------------------------------------------------------------- recusas
class _ConsultaRecusada(Exception):
    """400 (forma inválida) ou 404 (sem parametrização) — estas rotas não têm `E####`."""

    def __init__(self, status: int, mensagem: str) -> None:
        self.status = status
        self.mensagem = mensagem
        super().__init__(mensagem)


def _municipio(
    parametrizacoes: Parametrizacoes, codigo: int
) -> ParametrizacaoDoMunicipio:
    """Município do path: 7 dígitos (400) e presença no dataset (404)."""
    if not 1_000_000 <= codigo <= 9_999_999:
        raise _ConsultaRecusada(400, "codigoMunicipio deve ter 7 dígitos")
    municipio = parametrizacoes.obter(str(codigo))
    if municipio is None:
        raise _ConsultaRecusada(404, f"município {codigo} sem parametrização")
    return municipio


def _competencia(texto: str) -> datetime:
    """Competência do path: forma do contrato (400) e fuso do leiaute quando ausente."""
    try:
        if not models.competencia_permitida(texto):
            raise ValueError(texto)
        instante = datetime.fromisoformat(texto)
    except ValueError as erro:
        raise _ConsultaRecusada(400, f"competência inválida: {texto}") from erro
    if instante.tzinfo is None:
        return instante.replace(tzinfo=_FUSO_DO_LEIAUTE)
    return instante


def _consultar_aliquota(
    municipio: ParametrizacaoDoMunicipio, codigo_servico: str, instante: datetime
) -> models.ResultadoConsultaAliquotas:
    itens = [
        item
        for item in municipio.aliquotas
        if item.codigo_servico == codigo_servico and item.vigencia.vigente(instante)
    ]
    if not itens:
        raise _ConsultaRecusada(
            404,
            f"serviço {codigo_servico} sem alíquota vigente no município "
            f"{municipio.municipio}",
        )
    return models.ResultadoConsultaAliquotas(
        aliquotas={codigo_servico: [_modelo_aliquota(item) for item in itens]}
    )


def _consultar_historico(
    municipio: ParametrizacaoDoMunicipio, codigo_servico: str
) -> models.ResultadoConsultaAliquotas:
    itens = [
        item for item in municipio.aliquotas if item.codigo_servico == codigo_servico
    ]
    if not itens:
        raise _ConsultaRecusada(
            404,
            f"serviço {codigo_servico} sem parametrização no município "
            f"{municipio.municipio}",
        )
    return models.ResultadoConsultaAliquotas(
        aliquotas={codigo_servico: [_modelo_aliquota(item) for item in itens]}
    )


def _consultar_regimes(
    municipio: ParametrizacaoDoMunicipio, codigo_servico: str, instante: datetime
) -> models.ResultadoConsultaRegimesEspeciais:
    itens = [
        item
        for item in municipio.regimes_especiais
        if item.codigo_servico == codigo_servico and item.vigencia.vigente(instante)
    ]
    if not itens:
        raise _ConsultaRecusada(
            404,
            f"serviço {codigo_servico} sem regime especial vigente no município "
            f"{municipio.municipio}",
        )
    por_regime: dict[str, list[models.RegimeEspecial]] = {}
    for item in itens:
        por_regime.setdefault(item.codigo_regime, []).append(_modelo_regime(item))
    return models.ResultadoConsultaRegimesEspeciais(
        regimesEspeciais={codigo_servico: por_regime}
    )


def _consultar_retencoes(
    municipio: ParametrizacaoDoMunicipio, instante: datetime
) -> models.ResultadoConsultaRetencoes:
    return models.ResultadoConsultaRetencoes(
        retencoes=_modelo_retencoes(municipio.retencoes, instante)
    )


def _consultar_beneficio(
    municipio: ParametrizacaoDoMunicipio, numero: str, instante: datetime
) -> models.ResultadoConsultaBeneficio:
    if len(numero) != _LARGURA_NUMERO_BENEFICIO or not numero.isdigit():
        raise _ConsultaRecusada(400, "numeroBeneficio deve ter 14 dígitos")
    item = next(
        (
            beneficio
            for beneficio in municipio.beneficios
            if beneficio.numero_beneficio == numero
            and beneficio.vigencia.vigente(instante)
        ),
        None,
    )
    if item is None:
        raise _ConsultaRecusada(
            404,
            f"benefício {numero} sem parametrização no município {municipio.municipio}",
        )
    return models.ResultadoConsultaBeneficio(
        beneficio=_modelo_beneficio(item, instante)
    )


# ------------------------------------------------------------------------------------ borda
def _corpo(resposta: _Resposta) -> JSONResponse:
    """Schema do contrato já no JSON: campos sem valor documentado ficam ausentes."""
    return JSONResponse(status_code=200, content=resposta.model_dump(exclude_none=True))


def _erro(fabrica: _FabricaDeResposta, recusa: _ConsultaRecusada) -> JSONResponse:
    corpo = fabrica(mensagem=recusa.mensagem)
    return JSONResponse(
        status_code=recusa.status, content=corpo.model_dump(exclude_none=True)
    )


# ----------------------------------------------------------------------------------- router
def _registrar_convenio(router: APIRouter, deps: DependenciasParametrizacao) -> None:
    @router.get("/{codigoMunicipio}/convenio")
    def convenio(codigoMunicipio: int) -> JSONResponse:
        try:
            municipio = _municipio(deps.parametrizacoes, codigoMunicipio)
        except _ConsultaRecusada as recusa:
            return _erro(models.ResultadoConsultaConfiguracoesConvenio, recusa)
        return _corpo(
            models.ResultadoConsultaConfiguracoesConvenio(
                parametrosConvenio=_modelo_convenio(municipio.convenio)
            )
        )


def _registrar_aliquota(router: APIRouter, deps: DependenciasParametrizacao) -> None:
    @router.get("/{codigoMunicipio}/{codigoServico}/{competencia}/aliquota")
    def aliquota(
        codigoMunicipio: int, codigoServico: str, competencia: str
    ) -> JSONResponse:
        try:
            municipio = _municipio(deps.parametrizacoes, codigoMunicipio)
            resposta = _consultar_aliquota(
                municipio, codigoServico, _competencia(competencia)
            )
        except _ConsultaRecusada as recusa:
            return _erro(models.ResultadoConsultaAliquotas, recusa)
        return _corpo(resposta)


def _registrar_historico(router: APIRouter, deps: DependenciasParametrizacao) -> None:
    @router.get("/{codigoMunicipio}/{codigoServico}/historicoaliquotas")
    def historicoaliquotas(codigoMunicipio: int, codigoServico: str) -> JSONResponse:
        try:
            municipio = _municipio(deps.parametrizacoes, codigoMunicipio)
            resposta = _consultar_historico(municipio, codigoServico)
        except _ConsultaRecusada as recusa:
            return _erro(models.ResultadoConsultaAliquotas, recusa)
        return _corpo(resposta)


def _registrar_regimes(router: APIRouter, deps: DependenciasParametrizacao) -> None:
    @router.get("/{codigoMunicipio}/{codigoServico}/{competencia}/regimes_especiais")
    def regimes_especiais(
        codigoMunicipio: int, codigoServico: str, competencia: str
    ) -> JSONResponse:
        try:
            municipio = _municipio(deps.parametrizacoes, codigoMunicipio)
            resposta = _consultar_regimes(
                municipio, codigoServico, _competencia(competencia)
            )
        except _ConsultaRecusada as recusa:
            return _erro(models.ResultadoConsultaRegimesEspeciais, recusa)
        return _corpo(resposta)


def _registrar_retencoes(router: APIRouter, deps: DependenciasParametrizacao) -> None:
    @router.get("/{codigoMunicipio}/{competencia}/retencoes")
    def retencoes(codigoMunicipio: int, competencia: str) -> JSONResponse:
        try:
            municipio = _municipio(deps.parametrizacoes, codigoMunicipio)
            resposta = _consultar_retencoes(municipio, _competencia(competencia))
        except _ConsultaRecusada as recusa:
            return _erro(models.ResultadoConsultaRetencoes, recusa)
        return _corpo(resposta)


def _registrar_beneficio(router: APIRouter, deps: DependenciasParametrizacao) -> None:
    @router.get("/{codigoMunicipio}/{numeroBeneficio}/{competencia}/beneficio")
    def beneficio(
        codigoMunicipio: int, numeroBeneficio: str, competencia: str
    ) -> JSONResponse:
        try:
            municipio = _municipio(deps.parametrizacoes, codigoMunicipio)
            resposta = _consultar_beneficio(
                municipio, numeroBeneficio, _competencia(competencia)
            )
        except _ConsultaRecusada as recusa:
            return _erro(models.ResultadoConsultaBeneficio, recusa)
        return _corpo(resposta)


@dataclass(frozen=True)
class DependenciasParametrizacao:
    """O dataset já carregado pelo composition root; o router nunca lê disco."""

    parametrizacoes: Parametrizacoes

    def __post_init__(self) -> None:
        if not isinstance(self.parametrizacoes, Parametrizacoes):
            raise TypeError("parametrizacoes deve ser Parametrizacoes")


def criar_router(deps: DependenciasParametrizacao) -> APIRouter:
    """As seis consultas read-only, com o prefixo ``/parametrizacao`` já aplicado."""
    router = APIRouter(prefix="/parametrizacao")
    _registrar_convenio(router, deps)
    _registrar_aliquota(router, deps)
    _registrar_historico(router, deps)
    _registrar_regimes(router, deps)
    _registrar_retencoes(router, deps)
    _registrar_beneficio(router, deps)
    return router
