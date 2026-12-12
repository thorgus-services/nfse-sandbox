"""Composition root do simulador — o único ponto que instancia infraestrutura.

``create_app(settings)`` abre o SQLite, cria o esquema, carrega os validadores XSD e os
datasets, monta o material de assinatura, os callables do core e os handlers, e injeta tudo
explicitamente nos três routers (design §1.2). Nada aqui é procurado em tempo de execução:
handlers e adaptadores viajam por valor em dataclasses frozen, então não há service locator nem
estado global.

Decisões que só existem nesta camada:

- **um único ``Operacao`` por app**, com ``agora`` substituído por requisição nos routers; os
  tails da chave (``Cód.Num.`` 1.01 e ``Cód.Aleat.`` 1.02) vêm de contadores determinísticos (o
  core repete a chamada até o DV ser computável — a lacuna oficial do módulo 11 não é inventada);
- **material de assinatura do simulator** lido de ``certs_dir`` (``emitente.crt``/``emitente.key``),
  o mesmo par que o README usa como cliente mTLS;
- **``check_same_thread=False``** na conexão: os handlers síncronos do FastAPI rodam no threadpool
  do Starlette, não no thread do startup (nota do T12);
- **``--no-mtls``** infere o ator do payload nos comandos e usa o titular de ``emitente.crt``
  nas consultas sem corpo — o modo de desenvolvimento também lê o que emitiu;
- **tradução global de ``RequestValidationError``**: o 422 cru do FastAPI não é corpo do contrato;
  o handler monta o shape da família da rota (Sefin/ADN/parametrização) via ``errors.py``.

Design: ``specs/005-api/design.md`` §1.2, §1.8, §1.9, §2 e §3.6.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from functools import partial
from importlib import resources
from itertools import count
from pathlib import Path
from typing import Any, Final
from xml.etree import ElementTree

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from nfse_sandbox.api import adn, parametrizacao, sefin
from nfse_sandbox.api.deps import AtorDaDps, AtorDoCertificado, EstrategiaDeAtor
from nfse_sandbox.certs.generate import MaterialCertificado
from nfse_sandbox.certs.inspect import inspecionar_titular
from nfse_sandbox.config import ConfiguracaoInvalida, Settings
from nfse_sandbox.core import codec, rules, store
from nfse_sandbox.core.eventos import construir_evento, construir_pedido_substituicao
from nfse_sandbox.core.nfse import (
    EnderecoEmitente,
    construir_nfse,
    exigir_leiaute_de_emissao,
)
from nfse_sandbox.core.signature import assinar, verificar
from nfse_sandbox.core.use_cases import (
    DependenciasConsulta,
    DependenciasEmissao,
    DependenciasEvento,
    FichaEmitente,
    Operacao,
    Plataforma,
    Regras,
    Resposta,
)
from nfse_sandbox.core.xsd import ValidadoresXml, carregar_validadores
from nfse_sandbox.errors import (
    BaseResposta,
    ContextoErro,
    MotivoSemCodigo,
    resposta_sem_codigo,
    traduzir_erro,
)

__all__ = [
    "ARQUIVO_EMITENTE_CERTIFICADO",
    "ARQUIVO_EMITENTE_CHAVE",
    "TAMANHO_MAXIMO_DO_LOTE",
    "create_app",
]

ARQUIVO_EMITENTE_CERTIFICADO: Final = "emitente.crt"
ARQUIVO_EMITENTE_CHAVE: Final = "emitente.key"
# Nem o contrato nem o swagger do ADN fixam o tamanho do lote; 50 é a escolha do simulador.
TAMANHO_MAXIMO_DO_LOTE: Final = 50

_BASE_SEFIN: Final = "/SefinNacional"
_BASE_SEFIN_ALTERNATIVA: Final = "/API/SefinNacional"
_PREFIXO_PARAMETRIZACAO: Final = "/parametrizacao"
_FUSO: Final = timezone(timedelta(hours=-3))
_MODULO_CODIGO: Final = 10**9
_MODULO_CODIGO_ALEATORIO: Final = 10**4
_CEP_DO_SIMULADOR: Final = "01001000"

_UF_POR_CODIGO_ESTADO: Final[Mapping[str, str]] = {
    "11": "RO",
    "12": "AC",
    "13": "AM",
    "14": "RR",
    "15": "PA",
    "16": "AP",
    "17": "TO",
    "21": "MA",
    "22": "PI",
    "23": "CE",
    "24": "RN",
    "25": "PB",
    "26": "PE",
    "27": "AL",
    "28": "SE",
    "29": "BA",
    "31": "MG",
    "32": "ES",
    "33": "RJ",
    "35": "SP",
    "41": "PR",
    "42": "SC",
    "43": "RS",
    "50": "MS",
    "51": "MT",
    "52": "GO",
    "53": "DF",
}


@dataclass(frozen=True)
class _Catalogo:
    """Descrições de ``data/`` usadas no ``infNFSe`` e o dataset de parametrização."""

    municipios: Mapping[str, str]
    servicos: Mapping[str, str]
    parametrizacoes: parametrizacao.Parametrizacoes


@dataclass(frozen=True)
class _Adaptadores:
    """Ports e callables já ligados — o que os três contratos de dependência consomem."""

    respostas: Resposta
    regras: Regras
    operacao: Operacao
    estrategia: EstrategiaDeAtor
    nfse: store.RepositorioNfseSqlite
    dps: store.RepositorioDpsSqlite
    evento: store.RepositorioEventoSqlite
    sequencia: store.SequenciaNsuSqlite


@dataclass(frozen=True)
class _Dependencias:
    """Os três parâmetros-objeto dos routers, montados uma única vez."""

    sefin: sefin.DependenciasSefin
    adn: adn.DependenciasAdn
    parametrizacao: parametrizacao.DependenciasParametrizacao


# ----------------------------------------------------------------------------------- relógio
def _agora() -> datetime:
    """Instante da operação no fuso do leiaute (UTC-3), como o contrato datilografa."""
    return datetime.now(_FUSO)


def _gerador_de_codigos() -> Callable[[], str]:
    """``Cód.Num.`` de 9 posições (1.01); o core repete a chamada até o DV ser computável."""
    sequencia = count()
    return lambda: f"{next(sequencia) % _MODULO_CODIGO:09d}"


def _gerador_de_codigos_aleatorios() -> Callable[[], str]:
    """``Cód.Aleat.`` de 4 posições (1.02); numérico é subconjunto válido de ``[0-9A-Z]``."""
    sequencia = count()
    return lambda: f"{next(sequencia) % _MODULO_CODIGO_ALEATORIO:04d}"


# ------------------------------------------------------------------------------------ data/
def _ler_dataset(nome: str) -> Mapping[str, Any]:
    recurso = resources.files("nfse_sandbox").joinpath("data", f"{nome}.json")
    return json.loads(recurso.read_text(encoding="utf-8"))


def _descricao_municipio(registro: Mapping[str, Any]) -> str:
    uf = _UF_POR_CODIGO_ESTADO.get(registro["codigo_ibge"][:2], "")
    return f"{registro['nome']}/{uf}" if uf else registro["nome"]


def _carregar_catalogo(
    parametrizacoes: parametrizacao.Parametrizacoes,
) -> _Catalogo:
    municipios = {
        registro["codigo_ibge"]: _descricao_municipio(registro)
        for registro in _ler_dataset("municipios")["municipios"]
    }
    servicos: dict[str, str] = {}
    dados = _ler_dataset("servicos")
    for registro in (*dados["servicos"], *dados["codigos_sem_lista"]):
        if registro.get("descricao"):
            servicos[registro["c_trib_nac"]] = registro["descricao"]
    return _Catalogo(municipios, servicos, parametrizacoes)


# ------------------------------------------------------------------------------- ficha/dados
def _beneficio_do_fatos(
    fatos: rules.FatosDps, parametrizacoes: parametrizacao.Parametrizacoes
) -> parametrizacao.BeneficioParametrizado | None:
    if fatos.beneficio_numero is None:
        return None
    municipio = parametrizacoes.obter(fatos.municipio_emissor)
    if municipio is None:
        return None
    return next(
        (
            beneficio
            for beneficio in municipio.beneficios
            if beneficio.numero_beneficio == fatos.beneficio_numero
        ),
        None,
    )


def _ficha_do_emitente(fatos: rules.FatosDps, *, catalogo: _Catalogo) -> FichaEmitente:
    """Cadastro simulado do emitente a partir da DPS e das descrições de ``data/``."""
    municipio = catalogo.municipios.get(
        fatos.municipio_emissor, fatos.municipio_emissor
    )
    beneficio = _beneficio_do_fatos(fatos, catalogo.parametrizacoes)
    codigo_servico = fatos.codigo_tributacao_nacional or "sem código"
    return FichaEmitente(
        nome=f"Emitente {fatos.documento_emitente}",
        endereco=EnderecoEmitente(
            logradouro="Rua do Simulador",
            numero="100",
            bairro="Centro",
            uf=_UF_POR_CODIGO_ESTADO.get(fatos.municipio_emissor[:2], "SP"),
            cep=_CEP_DO_SIMULADOR,
        ),
        descricao_municipio_emissor=municipio,
        descricao_local_prestacao=municipio,
        descricao_tributacao_nacional=catalogo.servicos.get(
            fatos.codigo_tributacao_nacional or "", f"Serviço {codigo_servico}"
        ),
        aliquota_aplicada=None if fatos.aliquota is None else str(fatos.aliquota),
        tipo_beneficio=None if beneficio is None else str(beneficio.tipo_beneficio),
        municipio_incidencia=(
            fatos.municipio_emissor if beneficio is not None else None
        ),
    )


# ---------------------------------------------------------------------------------- ator
def _titular_do_payload(payload: str) -> str:
    """``--no-mtls``: emitente da DPS ou autor do ``pedRegEvento``, pelo elemento raiz."""
    xml = codec.decodificar(payload)
    raiz = ElementTree.fromstring(xml).tag.rsplit("}", 1)[-1]
    if raiz == "pedRegEvento":
        return rules.fatos_do_pedido_evento(xml).documento_autor
    return rules.fatos_da_dps(xml).documento_emitente


def _estrategia(settings: Settings, material: MaterialCertificado) -> EstrategiaDeAtor:
    if settings.modo_mtls:
        return AtorDoCertificado()
    emissor = rules.Ator(inspecionar_titular(material.certificado_pem).documento)
    return AtorDaDps(_titular_do_payload, emissor)


# ------------------------------------------------------------------------- adaptadores core
def _material_do_simulador(certs_dir: Path) -> MaterialCertificado:
    certificado = certs_dir / ARQUIVO_EMITENTE_CERTIFICADO
    chave = certs_dir / ARQUIVO_EMITENTE_CHAVE
    for arquivo in (certificado, chave):
        if not arquivo.is_file():
            raise ConfiguracaoInvalida(
                "certs_dir", f"material de assinatura ausente: {arquivo}"
            )
    return MaterialCertificado(
        certificado_pem=certificado.read_bytes(),
        chave_privada_pem=chave.read_bytes(),
    )


def _respostas(
    settings: Settings, validadores: ValidadoresXml, material: MaterialCertificado
) -> Resposta:
    config_pedido = replace(settings.dsig, caminho_emitente=("infPedReg", "CNPJAutor"))
    config_nfse = replace(settings.dsig, caminho_emitente=("infNFSe", "emit", "CNPJ"))
    config_evento = replace(
        settings.dsig,
        caminho_emitente=("infEvento", "pedRegEvento", "infPedReg", "CNPJAutor"),
    )
    return Resposta(
        decodificar=codec.decodificar,
        codificar=codec.codificar,
        validar_xml=validadores.validar,
        verificar_dps=partial(
            verificar,
            config=settings.dsig,
            aceita_dps_sem_assinatura=settings.aceita_dps_sem_assinatura,
        ),
        verificar_pedido=partial(
            verificar,
            config=config_pedido,
            aceita_dps_sem_assinatura=settings.aceita_dps_sem_assinatura,
        ),
        assinar_nfse=lambda xml: assinar(xml, material, config_nfse),
        assinar_evento=lambda xml: assinar(xml, material, config_evento),
    )


def _parametrizacao_municipal(
    parametrizacoes: parametrizacao.Parametrizacoes, municipio: str
) -> rules.ParametrizacaoMunicipal:
    """Converte o dataset no que as regras enxergam; município ausente usa os padrões."""
    parametrizado = parametrizacoes.obter(municipio)
    if parametrizado is None:
        return rules.ParametrizacaoMunicipal(municipio=municipio)
    cenario = parametrizado.cenario
    return rules.ParametrizacaoMunicipal(
        municipio=municipio,
        convenio_aderente_ambiente_nacional=(
            parametrizado.convenio.aderente_ambiente_nacional == 1
        ),
        estabelecimento_no_municipio=cenario.estabelecimento_no_municipio,
        informacoes_complementares_no_cnc=cenario.informacoes_complementares_no_cnc,
        tipos_beneficio={
            beneficio.numero_beneficio: str(beneficio.tipo_beneficio)
            for beneficio in parametrizado.beneficios
        },
        prazo_cancelamento=(
            None
            if cenario.prazo_cancelamento_dias is None
            else timedelta(days=cenario.prazo_cancelamento_dias)
        ),
        limite_valor_cancelamento=cenario.limite_valor_cancelamento,
    )


def _regras(parametrizacoes: parametrizacao.Parametrizacoes) -> Regras:
    return Regras(
        fatos_da_dps=rules.fatos_da_dps,
        fatos_do_pedido=rules.fatos_do_pedido_evento,
        conferir_emissao=rules.conferir_emissao,
        conferir_evento=rules.conferir_evento,
        conferir_proporcao=rules.conferir_proporcao_issqn_do_documento,
        parametrizacao=partial(_parametrizacao_municipal, parametrizacoes),
        exigir_leiaute_de_emissao=exigir_leiaute_de_emissao,
        construir_nfse=construir_nfse,
        construir_evento=construir_evento,
        construir_pedido_substituicao=construir_pedido_substituicao,
        autorizar_distribuicao=rules.autorizar_distribuicao,
        conferir_referencia_da_chave=rules.conferir_referencia_da_chave,
        conferir_titularidade=rules.conferir_titularidade_da_consulta,
    )


def _operacao(settings: Settings, catalogo: _Catalogo) -> Operacao:
    return Operacao(
        agora=_agora(),
        plataforma=Plataforma(settings.versao_aplicativo, TAMANHO_MAXIMO_DO_LOTE),
        codigo_numerico_da_chave=_gerador_de_codigos(),
        codigo_aleatorio_da_chave=_gerador_de_codigos_aleatorios(),
        ficha_do_emitente=partial(_ficha_do_emitente, catalogo=catalogo),
    )


# ------------------------------------------------------------------------------- composição
def _adaptadores(settings: Settings, conexao: Any, catalogo: _Catalogo) -> _Adaptadores:
    validadores = carregar_validadores(settings.xsd_dir_101, settings.xsd_dir_102)
    material = _material_do_simulador(settings.certs_dir)
    return _Adaptadores(
        respostas=_respostas(settings, validadores, material),
        regras=_regras(catalogo.parametrizacoes),
        operacao=_operacao(settings, catalogo),
        estrategia=_estrategia(settings, material),
        nfse=store.RepositorioNfseSqlite(conexao),
        dps=store.RepositorioDpsSqlite(conexao),
        evento=store.RepositorioEventoSqlite(conexao),
        sequencia=store.SequenciaNsuSqlite(conexao),
    )


def _deps_sefin(
    adaptadores: _Adaptadores, settings: Settings
) -> sefin.DependenciasSefin:
    a = adaptadores
    return sefin.DependenciasSefin(
        emissao=DependenciasEmissao(
            respostas=a.respostas,
            regras=a.regras,
            operacao=a.operacao,
            nfse_comando=a.nfse,
            nfse_consulta=a.nfse,
            dps_comando=a.dps,
            dps_consulta=a.dps,
            evento_comando=a.evento,
            evento_consulta=a.evento,
            nsu_comando=a.sequencia,
        ),
        evento=DependenciasEvento(
            respostas=a.respostas,
            regras=a.regras,
            operacao=a.operacao,
            nfse_consulta=a.nfse,
            evento_comando=a.evento,
            evento_consulta=a.evento,
            nsu_comando=a.sequencia,
        ),
        consulta=DependenciasConsulta(
            respostas=a.respostas,
            regras=a.regras,
            operacao=a.operacao,
            nfse_consulta=a.nfse,
            dps_consulta=a.dps,
            evento_consulta=a.evento,
            nsu_consulta=a.sequencia,
        ),
        estrategia=a.estrategia,
        relogio=_agora,
        versao_aplicativo=settings.versao_aplicativo,
    )


def _deps_adn(adaptadores: _Adaptadores, settings: Settings) -> adn.DependenciasAdn:
    a = adaptadores
    return adn.DependenciasAdn(
        consulta=DependenciasConsulta(
            respostas=a.respostas,
            regras=a.regras,
            operacao=a.operacao,
            nfse_consulta=a.nfse,
            dps_consulta=a.dps,
            evento_consulta=a.evento,
            nsu_consulta=a.sequencia,
        ),
        estrategia=a.estrategia,
        relogio=_agora,
        versao_aplicativo=settings.versao_aplicativo,
    )


def _dependencias(settings: Settings, conexao: Any) -> _Dependencias:
    parametrizacoes = parametrizacao.carregar_parametrizacao()
    catalogo = _carregar_catalogo(parametrizacoes)
    adaptadores = _adaptadores(settings, conexao, catalogo)
    return _Dependencias(
        sefin=_deps_sefin(adaptadores, settings),
        adn=_deps_adn(adaptadores, settings),
        parametrizacao=parametrizacao.DependenciasParametrizacao(parametrizacoes),
    )


# ------------------------------------------------------------------------- validação global
def _contexto_da_validacao(caminho: str, metodo: str) -> ContextoErro:
    if caminho.startswith("/contribuintes"):
        return ContextoErro.ADN
    if "/eventos" in caminho:
        return ContextoErro.EVENTO
    if metodo == "POST" and caminho.endswith("/nfse"):
        return ContextoErro.EMISSAO
    return ContextoErro.CONSULTA


def _motivo_da_validacao(caminho: str, metodo: str) -> MotivoSemCodigo:
    contexto = _contexto_da_validacao(caminho, metodo)
    if contexto is ContextoErro.EVENTO:
        return (
            MotivoSemCodigo.EVENTO_POST_INVALIDO
            if metodo == "POST"
            else MotivoSemCodigo.REGRA_DE_NEGOCIO_EVENTO
        )
    if contexto is ContextoErro.EMISSAO:
        return MotivoSemCodigo.EMISSAO_INVALIDA
    return MotivoSemCodigo.CHAVE_FORA_DO_PADRAO


def _validacao_invalida(
    request: Request, exc: Exception, *, settings: Settings
) -> JSONResponse:
    """422 cru do FastAPI → corpo do contrato (família da rota; parametrização = ``mensagem``)."""
    caminho = request.url.path
    if caminho.startswith(_PREFIXO_PARAMETRIZACAO):
        return JSONResponse(
            status_code=400, content={"mensagem": "Requisição inválida."}
        )
    base = BaseResposta(
        contexto=_contexto_da_validacao(caminho, request.method),
        versao_aplicativo=settings.versao_aplicativo,
        agora=_agora(),
    )
    if base.contexto is ContextoErro.ADN:
        resposta = traduzir_erro(exc, base)
    else:
        resposta = resposta_sem_codigo(
            exc, _motivo_da_validacao(caminho, request.method), base
        )
    return JSONResponse(status_code=resposta.status, content=dict(resposta.corpo))


# ------------------------------------------------------------------------------- aplicação
@asynccontextmanager
async def _vida_da_aplicacao(_app: FastAPI, *, conexao: Any) -> Any:
    yield
    conexao.close()


def _montar(app: FastAPI, dependencias: _Dependencias) -> None:
    router = sefin.criar_router(dependencias.sefin)
    app.include_router(router, prefix=_BASE_SEFIN)
    app.include_router(router, prefix=_BASE_SEFIN_ALTERNATIVA)
    app.include_router(adn.criar_router(dependencias.adn))
    app.include_router(parametrizacao.criar_router(dependencias.parametrizacao))


def create_app(settings: Settings) -> FastAPI:
    """Aplica a configuração em uma aplicação FastAPI pronta, sem dependências escondidas."""
    settings.exigir_recursos()
    conexao = store.conectar(settings.db_path, mesma_thread=False)
    store.criar_esquema(conexao)
    app = FastAPI(
        title="nfse-sandbox",
        version=settings.versao_aplicativo,
        lifespan=partial(_vida_da_aplicacao, conexao=conexao),
    )
    _montar(app, _dependencias(settings, conexao))
    app.add_exception_handler(
        RequestValidationError,
        partial(_validacao_invalida, settings=settings),
    )
    return app
