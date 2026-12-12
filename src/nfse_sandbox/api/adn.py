"""Router do ADN — distribuição de DF-e por NSU e por chave (design §2.4).

O ADN não tem status sem código: as duas operações declaram apenas 400/404 além do 200, e toda
rejeição é um `E####` (`errors.traduzir_erro`). Por isso este router é ainda mais fino que o da
Sefin — não há interceptação de exceção sem código, nem uma tradução por operação:

- **um ``agora`` por requisição**: ``BaseResposta`` publica ``DataHoraProcessamento``, então o
  handler é reconstruído com ``replace`` sobre o ``Operacao`` frozen, exatamente como em
  ``api/sefin.py``;
- **erro não catalogado vira ``E999`` (400)** — o fallback oficial do ADN (design §1.7). Entram
  aí o NSU negativo (``NsuDistribuicaoInvalido``, sem código) e a chave fora do padrão/DV
  divergente (``ChaveDeRotaInvalida``/``ChaveDivergente``, códigos da Sefin): nenhum código do
  ADN é forjado para eles;
- **o ator é o titular do certificado** (mTLS) — ausência de certificado ou de CNPJ/CPF é
  ``E2210`` (400), a família do ADN em ``api/deps.py``; a autorização em si (``E2243``/
  ``E2244``/``E2245``) é regra do core (``rules.autorizar_distribuicao``).

O router já sai com o prefixo ``/contribuintes`` (ao contrário do Sefin, que é montado duas
vezes pelo root); o composition root o inclui sem prefixo adicional.

Design: ``specs/005-api/design.md`` §1.7, §1.8, §2.4, §3.1 e §3.5.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Annotated, Final, TypeAlias

from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import JSONResponse

from nfse_sandbox.api import models
from nfse_sandbox.api.deps import (
    CredencialDeTransmissao,
    EstrategiaDeAtor,
    certificado_do_cliente,
)
from nfse_sandbox.core.use_cases import (
    ConsultaDeDFe,
    ConsultaPorChave,
    DependenciasConsulta,
    DistribuirDFe,
    DistribuirPorChave,
    Operacao,
)
from nfse_sandbox.errors import BaseResposta, ContextoErro, RespostaErro, traduzir_erro

__all__ = ["DependenciasAdn", "criar_router"]

_ADN: Final = ContextoErro.ADN

_CorpoDeSucesso: TypeAlias = (
    models.LoteDistribuicaoNSUResponseConsulta | models.LoteDistribuicaoNSUResponse
)


@dataclass(frozen=True)
class DependenciasAdn:
    """Tudo que o router do ADN consome, montado uma vez pelo composition root.

    ``consulta`` entra crua: o handler reconstrói o caso de uso só para trocar
    ``Operacao.agora`` (frozen), sem duplicar a composição de ports e callables.
    ``estrategia`` é ``AtorDoCertificado`` (mTLS) ou ``AtorDaDps`` (``--no-mtls``); no ADN o
    ``--no-mtls`` usa o titular de ``emitente.crt`` como ator, porque as consultas não têm
    payload de onde inferir o transmissor.
    """

    consulta: DependenciasConsulta
    estrategia: EstrategiaDeAtor
    relogio: Callable[[], datetime]
    versao_aplicativo: str

    def __post_init__(self) -> None:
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
def _operacao(deps: DependenciasConsulta, agora: datetime) -> Operacao:
    """A mesma ``Operacao`` do core, com o instante único da requisição."""
    return replace(deps.operacao, agora=agora)


def _distribuidor(deps: DependenciasAdn, agora: datetime) -> DistribuirDFe:
    return DistribuirDFe(
        replace(deps.consulta, operacao=_operacao(deps.consulta, agora))
    )


def _distribuidor_por_chave(
    deps: DependenciasAdn, agora: datetime
) -> DistribuirPorChave:
    return DistribuirPorChave(
        replace(deps.consulta, operacao=_operacao(deps.consulta, agora))
    )


# ------------------------------------------------------------------------------- borda/erro
def _credencial(request: Request) -> CredencialDeTransmissao:
    """Rotas do ADN não têm corpo: só o certificado identifica o solicitante."""
    return CredencialDeTransmissao(_ADN, certificado_do_cliente(request.scope))


def _base(deps: DependenciasAdn, agora: datetime) -> BaseResposta:
    return BaseResposta(
        contexto=_ADN, versao_aplicativo=deps.versao_aplicativo, agora=agora
    )


def _resposta(resposta: RespostaErro) -> JSONResponse:
    return JSONResponse(status_code=resposta.status, content=dict(resposta.corpo))


def _corpo(status: int, modelo: _CorpoDeSucesso) -> JSONResponse:
    """Schema pydantic de sucesso já no JSON do contrato (PascalCase + HOMOLOGACAO)."""
    return JSONResponse(status_code=status, content=modelo.model_dump())


# ----------------------------------------------------------------------------------- router
def _registrar_distribuicao_por_nsu(router: APIRouter, deps: DependenciasAdn) -> None:
    @router.get("/DFe/{NSU}")
    def distribuir_dfe_por_nsu(
        request: Request,
        NSU: int,
        parametros: Annotated[models.ConsultaDistribuicaoNSU, Query()],
    ) -> Response:
        agora = deps.relogio()
        base = _base(deps, agora)
        try:
            ator = deps.estrategia.ator(_credencial(request))
            lote = _distribuidor(deps, agora).executar(
                ConsultaDeDFe(
                    NSU,
                    ator,
                    parametros.lote,
                    parametros.cnpjConsulta,
                    parametros.cpfConsulta,
                )
            )
        except Exception as erro:
            return _resposta(traduzir_erro(erro, base))
        return _corpo(200, models.resposta_de_distribuicao_por_nsu(lote, base))


def _registrar_distribuicao_por_chave(router: APIRouter, deps: DependenciasAdn) -> None:
    @router.get("/NFSe/{ChaveAcesso}/Eventos")
    def distribuir_eventos_por_chave(request: Request, ChaveAcesso: str) -> Response:
        agora = deps.relogio()
        base = _base(deps, agora)
        try:
            ator = deps.estrategia.ator(_credencial(request))
            lote = _distribuidor_por_chave(deps, agora).executar(
                ConsultaPorChave(ChaveAcesso, ator)
            )
        except Exception as erro:
            return _resposta(traduzir_erro(erro, base))
        return _corpo(200, models.resposta_de_distribuicao_por_chave(lote, base))


def criar_router(deps: DependenciasAdn) -> APIRouter:
    """As duas operações do ADN, com o prefixo ``/contribuintes`` já aplicado."""
    router = APIRouter(prefix="/contribuintes")
    _registrar_distribuicao_por_nsu(router, deps)
    _registrar_distribuicao_por_chave(router, deps)
    return router
