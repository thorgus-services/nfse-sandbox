"""Router da Sefin Nacional — as seis operações do contribuinte emissor (design §1.1/§2.2).

O router é um *shell*: valida o corpo/path com ``api/models.py``, identifica o transmissor com
``api/deps.py``, chama o caso de uso do core e traduz o desfecho com ``errors.py``. Nenhuma regra
de negócio mora aqui; as únicas decisões são de borda:

- **um ``agora`` por requisição**: os handlers do core carregam ``Operacao`` frozen com o
  instante, então cada chamada reconstrói o handler com o valor de :attr:`DependenciasSefin.relogio`
  — o mesmo instante que o ``BaseResposta`` publica em ``dataHoraProcessamento``;
- **status sem código** (``errors.resposta_sem_codigo``): chave/Id fora do padrão, DV divergente,
  documento inexistente e acesso de terceiro não têm ``E####`` no contrato; a carga do core vira
  ``complemento`` e nenhum código é forjado. As exceções com código fora do contexto caem em 500
  (decisão de T09), por isso são interceptadas aqui antes da tradução genérica;
- **``atende qualquer titular``**: o ``HEAD`` da DPS não revela a chave e não autoriza por
  titularidade (``ConsultarDps.existe``), mas continua exigindo certificado (``mtls`` do contrato).

O mesmo router é montado em ``/SefinNacional`` **e** ``/API/SefinNacional`` pelo composition root
(T15); os caminhos aqui são relativos para que a dupla montagem não duplique string de rota.

Design: ``specs/005-api/design.md`` §1.1, §1.7, §1.8, §2.2, §2.3 e §3.8.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Annotated, Final, TypeAlias

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse

from nfse_sandbox.api import models
from nfse_sandbox.api.deps import (
    CredencialDeTransmissao,
    EstrategiaDeAtor,
    certificado_do_cliente,
)
from nfse_sandbox.core.ids import (
    ChaveDivergente,
    IdDpsInvalido,
    LacunaMapeamentoAlfanumerico,
)
from nfse_sandbox.core.nfse import LeiauteEmissaoNaoSuportado
from nfse_sandbox.core.rules import AcessoDeTerceiro, Ator
from nfse_sandbox.core.use_cases import (
    ChaveDeRotaInvalida,
    ConsultaDeDps,
    ConsultaDeEventos,
    ConsultaDeNfse,
    ConsultarDps,
    DependenciasConsulta,
    DependenciasEmissao,
    DependenciasEvento,
    EmitirNfse,
    ListarEventos,
    ObterNfse,
    Operacao,
    PedidoDeEmissao,
    PedidoDeEvento,
    PedidoForaDaRota,
    RegistrarEvento,
)
from nfse_sandbox.errors import (
    BaseResposta,
    ContextoErro,
    MotivoSemCodigo,
    RespostaErro,
    resposta_sem_codigo,
    traduzir_erro,
)

__all__ = ["DependenciasSefin", "criar_router"]

_EMISSAO: Final = ContextoErro.EMISSAO
_CONSULTA: Final = ContextoErro.CONSULTA
_EVENTO: Final = ContextoErro.EVENTO

_CorpoDeSucesso: TypeAlias = (
    models.NFSePostResponseSucesso
    | models.NFSeGetResponseSucesso
    | models.DpsGetResponse
    | models.EventosPostResponseSucesso
)


@dataclass(frozen=True)
class DependenciasSefin:
    """Tudo que o router Sefin consome, montado uma vez pelo composition root (design §1.2).

    Os três parâmetros-objeto do core entram **cruamente**: o router reconstrói o handler de cada
    requisição só para trocar ``Operacao.agora`` (frozen), sem duplicar a composição de ports e
    callables. ``estrategia`` é ``AtorDoCertificado`` (mTLS) ou ``AtorDaDps`` (``--no-mtls``); a
    escolha é do root, nunca da rota.
    """

    emissao: DependenciasEmissao
    evento: DependenciasEvento
    consulta: DependenciasConsulta
    estrategia: EstrategiaDeAtor
    relogio: Callable[[], datetime]
    versao_aplicativo: str

    def __post_init__(self) -> None:
        if not isinstance(self.emissao, DependenciasEmissao):
            raise TypeError("emissao deve ser DependenciasEmissao")
        if not isinstance(self.evento, DependenciasEvento):
            raise TypeError("evento deve ser DependenciasEvento")
        if not isinstance(self.consulta, DependenciasConsulta):
            raise TypeError("consulta deve ser DependenciasConsulta")
        if not callable(self.relogio):
            raise TypeError("relogio deve ser um callable")
        if (
            not isinstance(self.versao_aplicativo, str)
            or not self.versao_aplicativo.strip()
        ):
            raise ValueError("versao_aplicativo nao pode ser vazia")


# ------------------------------------------------------------------ handlers no instante da vez
def _operacao(
    deps: DependenciasEmissao | DependenciasEvento | DependenciasConsulta,
    agora: datetime,
) -> Operacao:
    """A mesma ``Operacao`` do core, com o instante único da requisição."""
    return replace(deps.operacao, agora=agora)


def _emissor(deps: DependenciasSefin, agora: datetime) -> EmitirNfse:
    return EmitirNfse(replace(deps.emissao, operacao=_operacao(deps.emissao, agora)))


def _registrador(deps: DependenciasSefin, agora: datetime) -> RegistrarEvento:
    return RegistrarEvento(replace(deps.evento, operacao=_operacao(deps.evento, agora)))


def _obter(deps: DependenciasSefin, agora: datetime) -> ObterNfse:
    return ObterNfse(replace(deps.consulta, operacao=_operacao(deps.consulta, agora)))


def _consultar_dps(deps: DependenciasSefin, agora: datetime) -> ConsultarDps:
    return ConsultarDps(
        replace(deps.consulta, operacao=_operacao(deps.consulta, agora))
    )


def _listar(deps: DependenciasSefin, agora: datetime) -> ListarEventos:
    return ListarEventos(
        replace(deps.consulta, operacao=_operacao(deps.consulta, agora))
    )


# ------------------------------------------------------------------------------- borda/erro
def _credencial(
    request: Request, contexto: ContextoErro, payload: str | None = None
) -> CredencialDeTransmissao:
    return CredencialDeTransmissao(
        contexto, certificado_do_cliente(request.scope), payload
    )


def _ator(deps: DependenciasSefin, request: Request, contexto: ContextoErro) -> Ator:
    return deps.estrategia.ator(_credencial(request, contexto))


def _base(
    deps: DependenciasSefin, contexto: ContextoErro, agora: datetime
) -> BaseResposta:
    return BaseResposta(
        contexto=contexto, versao_aplicativo=deps.versao_aplicativo, agora=agora
    )


def _resposta(resposta: RespostaErro) -> JSONResponse:
    return JSONResponse(status_code=resposta.status, content=dict(resposta.corpo))


def _corpo(status: int, modelo: _CorpoDeSucesso) -> JSONResponse:
    """Schema pydantic de sucesso já no JSON do contrato (sem bytes/enums pendentes)."""
    return JSONResponse(status_code=status, content=modelo.model_dump())


def _erro_de_emissao(erro: Exception, base: BaseResposta) -> RespostaErro:
    """``NFSe_Post`` declara 400 sem código para emissão que o simulador recusa (§1.9).

    Dois casos, ambos sem ``E####``: leiaute que o simulador não emite e corpo 1.02 com letras
    (CNPJ alfanumérico), cujo DV não tem mapeamento escrito — não forjamos o dígito (AD-3).
    """
    if isinstance(erro, LeiauteEmissaoNaoSuportado):
        return resposta_sem_codigo(erro, MotivoSemCodigo.LEIAUTE_NAO_SUPORTADO, base)
    if isinstance(erro, LacunaMapeamentoAlfanumerico):
        return resposta_sem_codigo(erro, MotivoSemCodigo.EMISSAO_INVALIDA, base)
    return traduzir_erro(erro, base)


def _erro_de_consulta_nfse(erro: Exception, base: BaseResposta) -> RespostaErro:
    """Mapeia a carga do core para os status que ``NFSe_Get`` declara."""
    if isinstance(erro, ChaveDeRotaInvalida):
        return resposta_sem_codigo(erro, MotivoSemCodigo.CHAVE_FORA_DO_PADRAO, base)
    if isinstance(erro, ChaveDivergente):
        return resposta_sem_codigo(erro, MotivoSemCodigo.CHAVE_NAO_ENCONTRADA, base)
    if isinstance(erro, AcessoDeTerceiro):
        return resposta_sem_codigo(erro, MotivoSemCodigo.CONSULTA_NAO_PERMITIDA, base)
    return traduzir_erro(erro, base)


def _erro_de_dps(erro: Exception, base: BaseResposta) -> RespostaErro:
    """``Dps_Get``/``Dps_Head`` declaram 400 e 404, sem 403: terceiro não vê a chave (404)."""
    if isinstance(erro, IdDpsInvalido):
        return resposta_sem_codigo(erro, MotivoSemCodigo.ID_DPS_INVALIDO, base)
    if isinstance(erro, AcessoDeTerceiro):
        return resposta_sem_codigo(erro, MotivoSemCodigo.DPS_NAO_GERADA, base)
    return traduzir_erro(erro, base)


def _erro_de_evento(erro: Exception, base: BaseResposta) -> RespostaErro:
    """``Eventos_Get`` declara 401/404/422; ``Eventos_Post`` acrescenta o 400 (ver abaixo)."""
    if isinstance(erro, ChaveDeRotaInvalida):
        return resposta_sem_codigo(erro, MotivoSemCodigo.REGRA_DE_NEGOCIO_EVENTO, base)
    if isinstance(erro, ChaveDivergente):
        return resposta_sem_codigo(erro, MotivoSemCodigo.CHAVE_NAO_ENCONTRADA, base)
    if isinstance(erro, PedidoForaDaRota):
        return resposta_sem_codigo(erro, MotivoSemCodigo.REGRA_DE_NEGOCIO_EVENTO, base)
    if isinstance(erro, AcessoDeTerceiro):
        return resposta_sem_codigo(erro, MotivoSemCodigo.SEM_PERMISSAO_EVENTOS, base)
    return traduzir_erro(erro, base)


def _erro_de_evento_escrita(erro: Exception, base: BaseResposta) -> RespostaErro:
    """No ``POST`` a chave malformada/divergente tem 400 (``CHAVE_FORA_DO_PADRAO``) declarado."""
    if isinstance(erro, (ChaveDeRotaInvalida, ChaveDivergente)):
        return resposta_sem_codigo(erro, MotivoSemCodigo.CHAVE_FORA_DO_PADRAO, base)
    return _erro_de_evento(erro, base)


# ------------------------------------------------------------------------ caminho do evento
@dataclass(frozen=True)
class _RotaDeEvento:
    """Os três parâmetros de caminho de ``consultar_evento`` (Contrato:301)."""

    chave_acesso: str
    tipo_evento: models.CodigoEventoDeRota
    num_seq_evento: int


def _rota_de_evento(
    chaveAcesso: str,
    tipoEvento: models.CodigoEventoDeRotaPath,
    numSeqEvento: int,
) -> _RotaDeEvento:
    """``Depends`` só para agrupar o caminho (``max-args=3``); tradução e ator ficam na rota."""
    return _RotaDeEvento(chaveAcesso, tipoEvento, numSeqEvento)


# ----------------------------------------------------------------------------------- router
def _registrar_emissao(router: APIRouter, deps: DependenciasSefin) -> None:
    @router.post("/nfse", status_code=201)
    def emitir_nfse(request: Request, corpo: models.NFSePostRequest) -> Response:
        agora = deps.relogio()
        base = _base(deps, _EMISSAO, agora)
        payload = corpo.dpsXmlGZipB64
        try:
            ator = deps.estrategia.ator(_credencial(request, _EMISSAO, payload))
            emitida = _emissor(deps, agora).executar(PedidoDeEmissao(payload, ator))
        except Exception as erro:
            return _resposta(_erro_de_emissao(erro, base))
        return _corpo(201, models.resposta_de_emissao(emitida, base))


def _registrar_consulta_nfse(router: APIRouter, deps: DependenciasSefin) -> None:
    @router.get("/nfse/{chaveAcesso}")
    def consultar_nfse(request: Request, chaveAcesso: str) -> Response:
        agora = deps.relogio()
        base = _base(deps, _CONSULTA, agora)
        try:
            ator = _ator(deps, request, _CONSULTA)
            consultada = _obter(deps, agora).executar(ConsultaDeNfse(chaveAcesso, ator))
        except Exception as erro:
            return _resposta(_erro_de_consulta_nfse(erro, base))
        if consultada is None:
            return _resposta(
                resposta_sem_codigo(None, MotivoSemCodigo.CHAVE_NAO_ENCONTRADA, base)
            )
        return _corpo(200, models.resposta_de_consulta_nfse(consultada, base))


def _registrar_consulta_dps(router: APIRouter, deps: DependenciasSefin) -> None:
    @router.get("/dps/{id}")
    def consultar_dps(request: Request, id: str) -> Response:
        agora = deps.relogio()
        base = _base(deps, _CONSULTA, agora)
        try:
            ator = _ator(deps, request, _CONSULTA)
            consultada = _consultar_dps(deps, agora).executar(ConsultaDeDps(id, ator))
        except Exception as erro:
            return _resposta(_erro_de_dps(erro, base))
        if consultada is None:
            return _resposta(
                resposta_sem_codigo(None, MotivoSemCodigo.DPS_NAO_GERADA, base)
            )
        return _corpo(200, models.resposta_de_consulta_dps(consultada, base))


def _registrar_verificacao_dps(router: APIRouter, deps: DependenciasSefin) -> None:
    @router.head("/dps/{id}")
    def verificar_dps(request: Request, id: str) -> Response:
        agora = deps.relogio()
        base = _base(deps, _CONSULTA, agora)
        try:
            ator = _ator(deps, request, _CONSULTA)
            existe = _consultar_dps(deps, agora).existe(ConsultaDeDps(id, ator))
        except Exception as erro:
            return Response(status_code=_erro_de_dps(erro, base).status)
        if not existe:
            return Response(
                status_code=resposta_sem_codigo(
                    None, MotivoSemCodigo.DPS_NAO_ENCONTRADO, base
                ).status
            )
        return Response(status_code=200)


def _registrar_evento(router: APIRouter, deps: DependenciasSefin) -> None:
    @router.post("/nfse/{chaveAcesso}/eventos", status_code=201)
    def registrar_evento(
        request: Request, chaveAcesso: str, corpo: models.EventosPostRequest
    ) -> Response:
        agora = deps.relogio()
        base = _base(deps, _EVENTO, agora)
        payload = corpo.pedidoRegistroEventoXmlGZipB64
        try:
            ator = deps.estrategia.ator(_credencial(request, _EVENTO, payload))
            registro = _registrador(deps, agora).executar(
                PedidoDeEvento(chaveAcesso, payload, ator)
            )
        except Exception as erro:
            return _resposta(_erro_de_evento_escrita(erro, base))
        return _corpo(201, models.resposta_de_evento(registro, base))


def _registrar_consulta_de_evento(router: APIRouter, deps: DependenciasSefin) -> None:
    @router.get("/nfse/{chaveAcesso}/eventos/{tipoEvento}/{numSeqEvento}")
    def consultar_evento(
        request: Request,
        rota: Annotated[_RotaDeEvento, Depends(_rota_de_evento)],
    ) -> Response:
        agora = deps.relogio()
        base = _base(deps, _EVENTO, agora)
        try:
            ator = _ator(deps, request, _EVENTO)
            eventos = _listar(deps, agora).executar(
                ConsultaDeEventos(
                    rota.chave_acesso,
                    ator,
                    str(rota.tipo_evento),
                    rota.num_seq_evento,
                )
            )
        except Exception as erro:
            return _resposta(_erro_de_evento(erro, base))
        if not eventos:
            return _resposta(
                resposta_sem_codigo(None, MotivoSemCodigo.EVENTO_NAO_ENCONTRADO, base)
            )
        return _corpo(200, models.resposta_de_evento(eventos[0], base))


def criar_router(deps: DependenciasSefin) -> APIRouter:
    """As seis operações do contrato, com caminhos relativos à base da Sefin."""
    router = APIRouter()
    _registrar_emissao(router, deps)
    _registrar_consulta_nfse(router, deps)
    _registrar_consulta_dps(router, deps)
    _registrar_verificacao_dps(router, deps)
    _registrar_evento(router, deps)
    _registrar_consulta_de_evento(router, deps)
    return router
