"""Testes unitários da identificação do transmissor (`api/deps.py`).

Cobrem o que a tarefa exige: o ator saindo do ``otherName`` OID ``2.16.76.1.3.3`` nos dois
encodings ASN.1 e nos dois tamanhos de documento; certificado ausente, sem OID e que não é PEM
virando ``E1209`` na Sefin e ``E2210`` no ADN; a estratégia ``--no-mtls`` inferindo o ator do
documento transportado sem remapear erro do core; e o boundary (``deps`` não conhece framework
nem ``ssl``, e o core não importa a borda).

Os certificados vêm de ``certs/generate.py`` com documentos sintéticos — nunca documento fiscal
real (lição do harness). Validade não é conferida de propósito: um certificado vencido continua
tendo ator, que é o contrato do simulador (design 005 §1.8).
"""

from __future__ import annotations

import ast
import itertools
from collections.abc import Callable, Mapping
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Final, Literal, cast

import pytest

import nfse_sandbox
from nfse_sandbox.api import deps, models
from nfse_sandbox.certs.generate import (
    ConfiguracaoCertificado,
    DocumentoCertificado,
    MaterialCertificado,
    gerar_autoridade_certificadora,
    gerar_certificado_cliente,
    gerar_certificado_servidor,
)
from nfse_sandbox.certs.inspect import CertificadoSemCnpjCpf, CodificacaoDocumento
from nfse_sandbox.core.rules import Ator
from nfse_sandbox.errors import (
    CATALOGO,
    BaseResposta,
    ContextoErro,
    RespostaErro,
    traduzir_erro,
)

pytestmark = pytest.mark.unit

# Janela larga (lição do harness: certificado de teste não pode depender do relógio).
VALIDO_DE = datetime(2020, 1, 1, tzinfo=timezone.utc)
VALIDO_ATE = datetime(2100, 1, 1, tzinfo=timezone.utc)
VALIDO_DE_VENCIDO = datetime(2000, 1, 1, tzinfo=timezone.utc)
VALIDO_ATE_VENCIDO = datetime(2001, 1, 1, tzinfo=timezone.utc)

CNPJ = "11222333000181"
CPF = "11122233344"
PAYLOAD = "dps-em-gzip-base64"
NAO_E_PEM = b"isto nao e um certificado"
MOTIVO = "nenhum certificado de cliente foi apresentado"
VERSAO_APLICATIVO = "simulador-1.0"
AGORA = datetime(2026, 12, 12, 9, 30, 15, tzinfo=timezone(timedelta(hours=-3)))

_CASOS_DOCUMENTO: Final[tuple[tuple[str, Literal["CNPJ", "CPF"], str], ...]] = (
    ("cnpj", "CNPJ", CNPJ),
    ("cpf", "CPF", CPF),
)
_CHAVES_ASN1: Final[tuple[str, ...]] = tuple(
    f"{nome}-{codificacao.value}"
    for codificacao in CodificacaoDocumento
    for nome, _, _ in _CASOS_DOCUMENTO
)
# §1.8: ``E1209`` é exclusivo da Sefin (403 emitir / 401 consultar e evento) e a família do ADN
# começa em ``E2210``, que a tabela oficial do swagger dá como 400 também para a ausência.
_CODIGOS_POR_CONTEXTO: Final[tuple[tuple[ContextoErro, str], ...]] = (
    (ContextoErro.EMISSAO, "E1209"),
    (ContextoErro.CONSULTA, "E1209"),
    (ContextoErro.EVENTO, "E1209"),
    (ContextoErro.ADN, "E2210"),
)


# ------------------------------------------------------------------------------- certificados
@pytest.fixture(scope="module")
def ca() -> MaterialCertificado:
    return gerar_autoridade_certificadora(
        ConfiguracaoCertificado("CA de teste", VALIDO_DE, VALIDO_ATE, 1)
    )


@pytest.fixture(scope="module")
def pem(ca: MaterialCertificado) -> dict[str, bytes]:
    """PEMs dos casos que a borda distingue, gerados uma única vez para o módulo."""
    seriais = itertools.count(2)
    gerados: dict[str, bytes] = {}
    for codificacao in CodificacaoDocumento:
        for nome, tipo, documento in _CASOS_DOCUMENTO:
            config = ConfiguracaoCertificado(
                f"Cliente {nome} {codificacao.value}",
                VALIDO_DE,
                VALIDO_ATE,
                next(seriais),
            )
            gerados[f"{nome}-{codificacao.value}"] = gerar_certificado_cliente(
                config, ca, DocumentoCertificado(tipo, documento, codificacao)
            ).certificado_pem
    gerados["sem-oid"] = gerar_certificado_servidor(
        ConfiguracaoCertificado(
            "Servidor de teste", VALIDO_DE, VALIDO_ATE, next(seriais)
        ),
        ca,
    ).certificado_pem
    gerados["vencido"] = gerar_certificado_cliente(
        ConfiguracaoCertificado(
            "Cliente vencido", VALIDO_DE_VENCIDO, VALIDO_ATE_VENCIDO, next(seriais)
        ),
        ca,
        DocumentoCertificado("CNPJ", CNPJ),
    ).certificado_pem
    return gerados


# ------------------------------------------------------------------------------------ fakes
class _TitularFake:
    """Projeção do core sob controle do teste: devolve o documento combinado e anota o payload."""

    def __init__(self, documento: str) -> None:
        self.documento = documento
        self.recebidos: list[str] = []

    def __call__(self, payload: str) -> str:
        self.recebidos.append(payload)
        return self.documento


class _RejeicaoDoCore(ValueError):
    """Exceção com ``codigo`` do catálogo: prova que a estratégia não engole erro de payload."""

    codigo = "E1225"


def _base(contexto: ContextoErro) -> BaseResposta:
    return BaseResposta(
        contexto=contexto, versao_aplicativo=VERSAO_APLICATIVO, agora=AGORA
    )


def _resolver(
    estrategia: deps.EstrategiaDeAtor, credencial: deps.CredencialDeTransmissao
) -> Ator:
    """Uso do port: a conformação das estratégias é conferida pelo ``ty``, não por ``isinstance``."""
    return estrategia.ator(credencial)


def _mensagem_da_resposta(resposta: RespostaErro) -> dict[str, Any]:
    """Primeira mensagem do corpo com as chaves normalizadas em minúsculo.

    A Sefin escreve ``codigo``/``descricao``/``complemento`` e o ADN ``Codigo``/``Descricao``/
    ``Complemento``; aqui se confere conteúdo — o casing literal é de ``test_models.py``.
    """
    corpo = dict(resposta.corpo)
    if "erros" in corpo:
        bruta = corpo["erros"][0]
    elif "erro" in corpo:
        bruta = corpo["erro"]
    else:
        bruta = corpo["Erros"][0]
    return {str(chave).lower(): valor for chave, valor in bruta.items()}


# ------------------------------------------------------------------- certificado do escopo ASGI
def test_certificado_do_cliente_devolve_o_pem_do_escopo() -> None:
    assert deps.certificado_do_cliente({"client_cert": NAO_E_PEM}) == NAO_E_PEM


def test_certificado_do_cliente_converte_texto_para_bytes() -> None:
    assert deps.certificado_do_cliente({"client_cert": "PEM"}) == b"PEM"


@pytest.mark.parametrize(
    "escopo",
    [{}, {"client_cert": None}, {"client_cert": b""}],
    ids=["chave-ausente", "nulo", "vazio"],
)
def test_certificado_do_cliente_sem_certificado_e_none(
    escopo: Mapping[str, object],
) -> None:
    assert deps.certificado_do_cliente(escopo) is None


def test_certificado_do_cliente_recusa_valor_que_nao_e_pem() -> None:
    with pytest.raises(ValueError, match="deve ser PEM"):
        deps.certificado_do_cliente({"client_cert": {"subject": ()}})


# --------------------------------------------------------------------------- AtorDoCertificado
@pytest.mark.parametrize("chave", _CHAVES_ASN1)
def test_ator_do_certificado_extrai_o_documento_do_oid(
    pem: dict[str, bytes], chave: str
) -> None:
    ator = _resolver(
        deps.AtorDoCertificado(),
        deps.CredencialDeTransmissao(ContextoErro.EMISSAO, pem[chave]),
    )
    _, _, esperado = next(
        caso for caso in _CASOS_DOCUMENTO if chave.startswith(caso[0])
    )
    assert ator == Ator(esperado)
    assert len(ator.documento) in (11, 14)


def test_ator_do_certificado_nao_confere_validade(pem: dict[str, bytes]) -> None:
    ator = deps.AtorDoCertificado().ator(
        deps.CredencialDeTransmissao(ContextoErro.CONSULTA, pem["vencido"])
    )
    assert ator == Ator(CNPJ)


def test_ator_do_certificado_preserva_o_motivo_da_inspecao(
    pem: dict[str, bytes],
) -> None:
    with pytest.raises(deps.AtorNaoIdentificado) as capturado:
        deps.AtorDoCertificado().ator(
            deps.CredencialDeTransmissao(ContextoErro.CONSULTA, pem["sem-oid"])
        )
    assert isinstance(capturado.value.__cause__, CertificadoSemCnpjCpf)
    assert "2.16.76.1.3.3" in capturado.value.motivo


@pytest.mark.parametrize("contexto,codigo", _CODIGOS_POR_CONTEXTO)
@pytest.mark.parametrize(
    "situacao",
    ["ausente", "sem-oid", "nao-e-pem"],
    ids=["sem cert", "sem OID", "PEM inválido"],
)
def test_certificado_inutil_levanta_pelo_codigo_da_familia(
    pem: dict[str, bytes], contexto: ContextoErro, codigo: str, situacao: str
) -> None:
    certificado = {
        "ausente": None,
        "sem-oid": pem["sem-oid"],
        "nao-e-pem": NAO_E_PEM,
    }[situacao]
    with pytest.raises(deps.AtorNaoIdentificado) as capturado:
        deps.AtorDoCertificado().ator(
            deps.CredencialDeTransmissao(contexto, certificado)
        )
    assert capturado.value.codigo == codigo
    assert capturado.value.contexto is contexto
    assert capturado.value.motivo


# --------------------------------------------------------------------------------- AtorDaDps
def test_ator_da_dps_infer_o_titular_do_payload() -> None:
    titular = _TitularFake(CNPJ)
    ator = deps.AtorDaDps(titular).ator(
        deps.CredencialDeTransmissao(ContextoErro.EMISSAO, payload=PAYLOAD)
    )
    assert ator == Ator(CNPJ)
    assert titular.recebidos == [PAYLOAD]


def test_ator_da_dps_ignora_o_certificado_apresentado(pem: dict[str, bytes]) -> None:
    ator = deps.AtorDaDps(_TitularFake(CPF)).ator(
        deps.CredencialDeTransmissao(
            ContextoErro.EMISSAO, pem["cnpj-IA5String"], PAYLOAD
        )
    )
    assert ator == Ator(CPF)


@pytest.mark.parametrize("contexto,codigo", _CODIGOS_POR_CONTEXTO)
def test_ator_da_dps_em_rota_sem_corpo_nao_identifica(
    contexto: ContextoErro, codigo: str
) -> None:
    with pytest.raises(deps.AtorNaoIdentificado) as capturado:
        deps.AtorDaDps(_TitularFake(CNPJ)).ator(deps.CredencialDeTransmissao(contexto))
    assert capturado.value.codigo == codigo


def test_ator_da_dps_sem_corpo_usa_o_emissor_configurado() -> None:
    emissor = Ator(CNPJ)
    ator = deps.AtorDaDps(_TitularFake(CPF), emissor).ator(
        deps.CredencialDeTransmissao(ContextoErro.CONSULTA)
    )
    assert ator is emissor


def test_ator_da_dps_com_corpo_ignora_o_emissor_configurado() -> None:
    ator = deps.AtorDaDps(_TitularFake(CPF), Ator(CNPJ)).ator(
        deps.CredencialDeTransmissao(ContextoErro.EMISSAO, payload=PAYLOAD)
    )
    assert ator == Ator(CPF)


def test_ator_da_dps_valida_o_emissor_configurado() -> None:
    with pytest.raises(TypeError, match="emissor"):
        deps.AtorDaDps(_TitularFake(CNPJ), cast("Any", "não é Ator"))


def test_ator_da_dps_nao_remapeia_erro_do_core() -> None:
    def titular(_payload: str) -> str:
        raise _RejeicaoDoCore("Falha na decodificação da base 64 da área de dados")

    with pytest.raises(_RejeicaoDoCore) as capturado:
        deps.AtorDaDps(titular).ator(
            deps.CredencialDeTransmissao(ContextoErro.EMISSAO, payload=PAYLOAD)
        )
    resposta = traduzir_erro(capturado.value, _base(ContextoErro.EMISSAO))
    assert resposta.status == 400
    assert _mensagem_da_resposta(resposta)["codigo"] == "E1225"


def test_ator_da_dps_exige_callable() -> None:
    with pytest.raises(ValueError, match="callable"):
        deps.AtorDaDps(cast("Callable[[str], str]", "não é callable"))


# --------------------------------------------------------------------------------------- port
def test_as_duas_estrategias_satisfazem_a_port(pem: dict[str, bytes]) -> None:
    do_certificado = _resolver(
        deps.AtorDoCertificado(),
        deps.CredencialDeTransmissao(ContextoErro.CONSULTA, pem["cnpj-IA5String"]),
    )
    da_dps = _resolver(
        deps.AtorDaDps(_TitularFake(CPF)),
        deps.CredencialDeTransmissao(ContextoErro.CONSULTA, payload=PAYLOAD),
    )
    assert (do_certificado, da_dps) == (Ator(CNPJ), Ator(CPF))


# ------------------------------------------------------------------------------- credencial
def test_credencial_recusa_certificado_que_nao_e_bytes() -> None:
    with pytest.raises(TypeError, match="bytes"):
        deps.CredencialDeTransmissao(
            ContextoErro.EMISSAO, certificado=cast("bytes", "pem como texto")
        )


@pytest.mark.parametrize("payload", ["", "   "], ids=["vazio", "so-espacos"])
def test_credencial_recusa_payload_em_branco(payload: str) -> None:
    with pytest.raises(ValueError, match="payload"):
        deps.CredencialDeTransmissao(ContextoErro.EMISSAO, payload=payload)


def test_credencial_recusa_contexto_que_nao_e_do_catalogo() -> None:
    with pytest.raises(ValueError, match="contexto"):
        deps.CredencialDeTransmissao(cast("ContextoErro", "emissao"))


# --------------------------------------------------------- tradução pelo catálogo (errors.py)
@pytest.mark.parametrize(
    ("contexto", "codigo", "status", "shape"),
    [
        (ContextoErro.EMISSAO, "E1209", 403, "NFSePostResponseErro"),
        (ContextoErro.CONSULTA, "E1209", 401, "ResponseErro"),
        (ContextoErro.EVENTO, "E1209", 401, "ResponseErro"),
        (ContextoErro.ADN, "E2210", 400, "LoteDistribuicaoNSUResponseConsulta"),
    ],
)
def test_falha_de_ator_sai_pelo_caminho_unico_de_traducao(
    contexto: ContextoErro, codigo: str, status: int, shape: str
) -> None:
    """Um único caminho no router: a falha de ator é mais um ``codigo`` do catálogo."""
    resposta = traduzir_erro(
        deps.AtorNaoIdentificado(contexto, MOTIVO), _base(contexto)
    )
    assert resposta.status == status
    mensagem = _mensagem_da_resposta(resposta)
    assert mensagem["codigo"] == codigo
    assert mensagem["descricao"] == CATALOGO[codigo].descricao
    assert mensagem["complemento"] == MOTIVO
    getattr(models, shape).model_validate(dict(resposta.corpo))


# --------------------------------------------------------------------------------- boundary
def _arquivos_fonte() -> dict[str, Path]:
    raiz = Path(nfse_sandbox.__file__).resolve().parent
    return {
        caminho.relative_to(raiz).as_posix(): caminho
        for caminho in sorted(raiz.rglob("*.py"))
    }


def _importes(caminho: Path) -> set[str]:
    arvore = ast.parse(caminho.read_text(encoding="utf-8"))
    nomes: set[str] = set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            nomes.update(alias.name for alias in no.names)
        elif isinstance(no, ast.ImportFrom) and no.level == 0 and no.module:
            nomes.add(no.module)
    return nomes


def test_deps_importa_apenas_stdlib_e_tres_modulos_do_repo() -> None:
    """Sem FastAPI, pydantic, ``ssl`` ou ``cryptography``: cadeia e validade não são daqui."""
    arquivos = _arquivos_fonte()
    assert _importes(arquivos["api/deps.py"]) == {
        "__future__",
        "collections.abc",
        "dataclasses",
        "types",
        "typing",
        "nfse_sandbox.certs.inspect",
        "nfse_sandbox.core.rules",
        "nfse_sandbox.errors",
    }


def test_core_nao_importa_a_borda_do_ator() -> None:
    importados = {
        rel
        for rel, caminho in _arquivos_fonte().items()
        if rel.startswith("core/")
        and any(nome.startswith("nfse_sandbox.api") for nome in _importes(caminho))
    }
    assert importados == set()
