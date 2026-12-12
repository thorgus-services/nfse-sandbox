"""Testes unitários dos schemas pydantic do contrato (`api/models.py`).

Cobrem o que a tarefa exige: o casing literal de cada shape (Sefin `camelCase`, ADN `PascalCase`,
parametrização com os dois misturados), a (de)serialização de entrada com 422 para payload
inválido, os conversores DTO → corpo de resposta e o fato de pydantic existir **só** aqui.
Os nomes esperados são transcritos de `docs/nfse-nacional-simulador.openapi.yaml` conferida contra
`docs/official/swagger/` — a tabela é a fonte de verdade do byte, não a saída do pydantic.
"""

from __future__ import annotations

import ast
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal, get_args, get_origin

import pytest
from pydantic import BaseModel, TypeAdapter, ValidationError

import nfse_sandbox
from nfse_sandbox.api import models
from nfse_sandbox.core.use_cases import (
    DocumentoDistribuido,
    DtoDpsConsultada,
    DtoEventoConsultado,
    DtoEventoRegistrado,
    DtoNfseConsultada,
    DtoNfseEmitida,
    LoteDistribuido,
)
from nfse_sandbox.errors import (
    CATALOGO,
    SEM_CODIGO,
    BaseResposta,
    ContextoErro,
    MotivoSemCodigo,
    resposta_sem_codigo,
    traduzir_erro,
)

pytestmark = pytest.mark.unit

FUSO = timezone(timedelta(hours=-3))
AGORA = datetime(2026, 12, 12, 10, 17, 12, tzinfo=FUSO)
ISO_AGORA = "2026-12-12T10:17:12-03:00"
VERSAO_APLICATIVO = "simulador-1.0"

# Dados sintéticos: o simulador nunca manipula documento fiscal real (lição do harness).
CHAVE = "3" * 50
ID_DPS = "DPS" + "1" * 42
INSCRICAO = "11222333000181"
ENVELOPE = "H4sIAAAAAAAAADLyK8rNV7JSMtKBkQsAPYwZMAoEAAA="


# ------------------------------------------------------------------------------- fábricas
def _base(contexto: ContextoErro = ContextoErro.EMISSAO) -> BaseResposta:
    return BaseResposta(
        contexto=contexto, versao_aplicativo=VERSAO_APLICATIVO, agora=AGORA
    )


def _emitida() -> DtoNfseEmitida:
    return DtoNfseEmitida(
        chave=CHAVE,
        id_dps=ID_DPS,
        nsu=7,
        nfse_xml=ENVELOPE,
        processado_em=AGORA,
    )


def _registrado() -> DtoEventoRegistrado:
    return DtoEventoRegistrado(
        nsu=8,
        chave=CHAVE,
        codigo_evento="101101",
        num_seq_evento=1,
        evento_xml=ENVELOPE,
        processado_em=AGORA,
    )


def _consultado() -> DtoEventoConsultado:
    return DtoEventoConsultado(
        nsu=8,
        chave=CHAVE,
        codigo_evento="101101",
        tipo_evento="CANCELAMENTO",
        num_seq_evento=1,
        evento_xml=ENVELOPE,
    )


def _nfse_consultada() -> DtoNfseConsultada:
    return DtoNfseConsultada(
        chave=CHAVE,
        versao="1.01",
        nsu=7,
        inscricao=INSCRICAO,
        id_dps=ID_DPS,
        nfse_xml=ENVELOPE,
        dh_emissao=AGORA,
    )


def _lote() -> LoteDistribuido:
    return LoteDistribuido(
        "InscricaoCertificado",
        "DOCUMENTOS_LOCALIZADOS",
        (
            DocumentoDistribuido(
                nsu=7,
                chave=CHAVE,
                tipo_documento="NFSE",
                arquivo_xml=ENVELOPE,
                gerado_em=AGORA,
            ),
            DocumentoDistribuido(
                nsu=8,
                chave=CHAVE,
                tipo_documento="EVENTO",
                arquivo_xml=ENVELOPE,
                gerado_em=None,
                tipo_evento="CANCELAMENTO",
            ),
        ),
    )


# ------------------------------------------------------------------- nomes de campo do contrato
_CABECALHO_SEFIN = {"tipoAmbiente", "versaoAplicativo", "dataHoraProcessamento"}
_CABECALHO_ADN = {"TipoAmbiente", "VersaoAplicativo", "DataHoraProcessamento"}

# (schema, nomes literais declarados no contrato) — transcritos do OpenAPI do simulador.
_SHAPES: tuple[tuple[type[BaseModel], set[str]], ...] = (
    # Entrada (Sefin).
    (models.NFSePostRequest, {"dpsXmlGZipB64"}),
    (models.EventosPostRequest, {"pedidoRegistroEventoXmlGZipB64"}),
    # Entrada (ADN): só os query params; o `NSU` é caminho e não entra no modelo.
    (models.ConsultaDistribuicaoNSU, {"cnpjConsulta", "cpfConsulta", "lote"}),
    # Saída (Sefin, camelCase).
    (models.MensagemProcessamento, {"codigo", "descricao", "complemento"}),
    (
        models.NFSePostResponseSucesso,
        _CABECALHO_SEFIN | {"idDps", "chaveAcesso", "nfseXmlGZipB64", "alertas"},
    ),
    (models.NFSePostResponseErro, _CABECALHO_SEFIN | {"idDPS", "erros"}),
    (
        models.NFSeGetResponseSucesso,
        _CABECALHO_SEFIN | {"chaveAcesso", "nfseXmlGZipB64"},
    ),
    (models.DpsGetResponse, _CABECALHO_SEFIN | {"idDps", "chaveAcesso"}),
    (models.ResponseErro, _CABECALHO_SEFIN | {"erro"}),
    (models.EventosPostResponseSucesso, _CABECALHO_SEFIN | {"eventoXmlGZipB64"}),
    # Saída (ADN, PascalCase).
    (models.MensagemProcessamentoAdn, {"Codigo", "Descricao", "Complemento"}),
    (
        models.DistribuicaoNSU,
        {
            "NSU",
            "ChaveAcesso",
            "TipoDocumento",
            "TipoEvento",
            "ArquivoXml",
            "DataHoraGeracao",
        },
    ),
    (
        models.LoteDistribuicaoNSUResponse,
        _CABECALHO_ADN | {"StatusProcessamento", "LoteDFe", "Alertas", "Erros"},
    ),
    (
        models.LoteDistribuicaoNSUResponseConsulta,
        _CABECALHO_ADN
        | {"StatusProcessamento", "LoteDFe", "Alertas", "Erros", "TipoConsulta"},
    ),
    # Parametrização: camelCase no topo, PascalCase em `Aliquota`, grafia oficial preservada.
    (
        models.ParametrosConfiguracaoConvenio,
        {
            "tipoConvenioDeserializationSetter",
            "aderenteAmbienteNacional",
            "aderenteEmissorNacional",
            "situacaoEmissaoPadraoContribuintesRFB",
            "aderenteMAN",
            "permiteAproveitametoDeCreditos",
        },
    ),
    (
        models.ResultadoConsultaConfiguracoesConvenio,
        {"mensagem", "parametrosConvenio"},
    ),
    (models.Aliquota, {"Incidencia", "Aliq", "DtIni", "DtFim"}),
    (models.ResultadoConsultaAliquotas, {"mensagem", "aliquotas"}),
    (models.RegimeEspecial, {"situacao", "dataInicio", "dataFim", "observacoes"}),
    (models.ResultadoConsultaRegimesEspeciais, {"mensagem", "regimesEspeciais"}),
    (models.RetencaoArtigoSexto, {"dataInicioVigencia", "dataFimVigencia"}),
    (models.RetencoesArtigoSexto, {"habilitado", "historico"}),
    (models.RetencaoMunicipalServico, {"dataInicioVigencia", "dataFimVigencia"}),
    (models.RetencaoMunicipalPorCodigoServico, {"codigoCompleto", "historico"}),
    (
        models.RetencaoMunicipal,
        {
            "descricao",
            "dataInicioVigencia",
            "dataFimVigencia",
            "tiposRetencao",
            "servicos",
        },
    ),
    (models.Retencoes, {"artigoSexto", "retencoesMunicipais"}),
    (models.ResultadoConsultaRetencoes, {"mensagem", "retencoes"}),
    (
        models.BeneficioServico,
        {"codigoServico", "dataInicioVigencia", "dataFimVigencia"},
    ),
    (
        models.BeneficioInscricao,
        {"tipoInscricao", "inscricao", "dataInicioVigencia", "dataFimVigencia"},
    ),
    (
        models.Beneficio,
        {
            "codigoBeneficio",
            "descricao",
            "dataInicioVigencia",
            "dataFimVigencia",
            "tipoBeneficio",
            "tipoReducaoBC",
            "reducaoPercentualBC",
            "aliquotaDiferenciada",
            "restritoAoMunicipio",
            "servicos",
            "contribuintes",
        },
    ),
    (models.ResultadoConsultaBeneficio, {"mensagem", "beneficio"}),
)


@pytest.mark.parametrize(("shape", "chaves"), _SHAPES)
def test_nome_de_campo_e_a_grafia_literal_do_contrato(
    shape: type[BaseModel], chaves: set[str]
) -> None:
    assert set(shape.model_fields) == chaves


def test_toda_classe_de_schema_esta_na_tabela_de_nomes() -> None:
    """Nada de schema novo escapando da conferência de casing."""
    declarados = {shape.__name__ for shape, _ in _SHAPES}
    publicos = {
        nome
        for nome, valor in vars(models).items()
        if isinstance(valor, type)
        and issubclass(valor, BaseModel)
        and valor.__module__ == models.__name__
        and not nome.startswith("_")
    }
    assert publicos == declarados


def test_erro_sefin_grava_idDPS_e_sucesso_idDps() -> None:
    """A troca de grafia do swagger oficial é reproduzida, não unificada."""
    erros = models.NFSePostResponseErro.model_validate(
        {
            "tipoAmbiente": 2,
            "versaoAplicativo": VERSAO_APLICATIVO,
            "dataHoraProcessamento": ISO_AGORA,
            "idDPS": ID_DPS,
            "erros": [
                {"codigo": "E0014", "descricao": "Já existe NFS-e.", "complemento": ""}
            ],
        }
    )
    assert "idDPS" in erros.model_dump_json()
    assert json.loads(erros.model_dump_json())["idDPS"] == ID_DPS
    sucesso = models.resposta_de_emissao(_emitida(), _base()).model_dump_json()
    assert '"idDps"' in sucesso and '"idDPS"' not in sucesso


# ------------------------------------------------------------------------ forma da entrada


def test_entrada_exige_o_envelope_como_string() -> None:
    assert models.NFSePostRequest(dpsXmlGZipB64=ENVELOPE).dpsXmlGZipB64 == ENVELOPE
    assert (
        models.EventosPostRequest(
            pedidoRegistroEventoXmlGZipB64=ENVELOPE
        ).pedidoRegistroEventoXmlGZipB64
        == ENVELOPE
    )


@pytest.mark.parametrize(
    "payload",
    [
        {},  # campo obrigatório ausente
        {"dpsXmlGZipB64": None},
        {"dpsXmlGZipB64": 123},
        {"dpsXmlGZipB64": ["<DPS/>"]},
        {"dpsXmlGZipB64": ENVELOPE, "idDps": "DPS1"},  # chave fora do schema
    ],
    ids=["vazio", "nulo", "numero", "lista", "extra"],
)
def test_entrada_invalida_vira_erro_de_validacao_422(payload: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        models.NFSePostRequest.model_validate(payload)


def test_entrada_nao_valida_o_conteudo_do_envelope() -> None:
    """Base64/gzip/XSD são do core (`E1225`–`E1235`): a borda não antecipa regra com 422."""
    assert models.NFSePostRequest(dpsXmlGZipB64="isto nao e gzip")


# ------------------------------------------------------------------------- enums do contrato


def test_enum_de_rota_tem_os_dezoito_codigos_oficiais() -> None:
    adaptador = TypeAdapter(models.CodigoEventoDeRota)
    codigos = {101101, 101103, 105102, 105104, 105105, 202201, 202205, 203202, 203206}
    codigos |= {204203, 204207, 205204, 205208, 305101, 305102, 305103, 467201, 907201}
    assert len(codigos) == 18
    for codigo in codigos:
        adaptador.validate_python(codigo)
    with pytest.raises(ValidationError):
        adaptador.validate_python(101102)


def test_enum_de_evento_do_adn_tem_os_dezoito_nomes() -> None:
    nomes = set(get_args(models.TipoEvento))
    assert len(nomes) == 18
    assert {"CANCELAMENTO", "CANCELAMENTO_POR_SUBSTITUICAO"} <= nomes
    assert "CANCELAMENTO_CONSUMERO" not in nomes


@pytest.mark.parametrize(
    ("campo", "valor"),
    [
        ("StatusProcessamento", "SUCESSO"),
        ("TipoConsulta", "InscricaoTerceiro"),
        ("TipoAmbiente", "2"),
    ],
)
def test_valor_fora_do_enum_do_lote_e_rejeitado(campo: str, valor: Any) -> None:
    corpo: dict[str, Any] = {
        "StatusProcessamento": "REJEICAO",
        "TipoAmbiente": "HOMOLOGACAO",
        "DataHoraProcessamento": ISO_AGORA,
        "TipoConsulta": "InscricaoCertificado",
    }
    corpo[campo] = valor
    with pytest.raises(ValidationError):
        models.LoteDistribuicaoNSUResponseConsulta.model_validate(corpo)


@pytest.mark.parametrize(
    ("campo", "valor"),
    [
        ("TipoDocumento", "NOTA"),
        ("TipoDocumento", "NFE"),
        ("TipoEvento", "CANCELAMENTO_CONSUMERO"),
        ("TipoEvento", "101101"),
    ],
)
def test_valor_fora_do_enum_da_linha_do_lote_e_rejeitado(
    campo: str, valor: Any
) -> None:
    linha: dict[str, Any] = {
        "NSU": 1,
        "ChaveAcesso": CHAVE,
        "TipoDocumento": "NFSE",
        "ArquivoXml": ENVELOPE,
    }
    linha[campo] = valor
    with pytest.raises(ValidationError):
        models.DistribuicaoNSU.model_validate(linha)


def test_alias_de_enum_sao_os_schemas_de_enum_nomeados_do_contrato() -> None:
    """Nem um enum do contrato sem alias, nem um alias com valor fora da fonte."""
    aliases = {
        nome
        for nome, valor in vars(models).items()
        if get_origin(valor) is Literal and not nome.startswith("_")
    }
    assert aliases == {
        "AmbienteSefin",
        "CodigoEventoDeRota",
        "StatusProcessamentoDistribuicao",
        "TipoBeneficioMunicipal",
        "TipoConfiguracaoRegimeEspecial",
        "TipoConvenio",
        "TipoDocumentoRequisicao",
        "TipoEvento",
        "TipoAmbiente",
        "TipoInscricao",
        "TipoReducaoBaseDeCalculo",
        "TipoRetencaoISSQN",
        "TipoSimNao",
        "TipoSituacaoEmissaoPadraoContribuintesRFB",
        "TipoConsultaDistribuicao",
    }


def test_adn_aceita_a_forma_minima_de_lote_vazio() -> None:
    """Rejeições do ADN não trazem `LoteDFe`/`Alertas`/`Erros` preenchidos (Contrato:1557)."""
    corpo = models.LoteDistribuicaoNSUResponseConsulta.model_validate(
        {
            "StatusProcessamento": "NENHUM_DOCUMENTO_LOCALIZADO",
            "TipoAmbiente": "HOMOLOGACAO",
            "DataHoraProcessamento": ISO_AGORA,
            "TipoConsulta": "InscricaoCertificado",
        }
    )
    assert corpo.LoteDFe is None and corpo.Erros is None


def test_campos_obrigatorios_do_shape_sefin_nao_podem_faltar() -> None:
    sem_cabecalho = {"idDps": ID_DPS, "chaveAcesso": CHAVE, "nfseXmlGZipB64": ENVELOPE}
    with pytest.raises(ValidationError):
        models.NFSePostResponseSucesso.model_validate(sem_cabecalho)
    with pytest.raises(ValidationError):
        models.ResponseErro.model_validate(
            {"tipoAmbiente": 2, "versaoAplicativo": VERSAO_APLICATIVO}
        )


def test_ambiente_sefin_traz_homologacao_e_rejeita_fora_do_enum() -> None:
    corpo = models.resposta_de_emissao(_emitida(), _base()).model_dump()
    assert corpo["tipoAmbiente"] == 2
    with pytest.raises(ValidationError):
        models.NFSeGetResponseSucesso.model_validate(
            {
                "tipoAmbiente": 3,
                "versaoAplicativo": VERSAO_APLICATIVO,
                "dataHoraProcessamento": ISO_AGORA,
                "chaveAcesso": CHAVE,
                "nfseXmlGZipB64": ENVELOPE,
            }
        )


def test_modelo_de_resposta_e_imutavel() -> None:
    emitida = models.resposta_de_emissao(_emitida(), _base())
    campo = "chaveAcesso"  # atribuir direto é read-only no ty; `setattr` com literal é B010 no ruff
    with pytest.raises(ValidationError):
        setattr(emitida, campo, "9" * 50)


# ---------------------------------------------------------------- DTO -> corpo da resposta


def test_resposta_de_emissao_preserva_o_envelope_e_o_cabecalho() -> None:
    corpo = models.resposta_de_emissao(_emitida(), _base()).model_dump()
    assert list(corpo) == [
        "tipoAmbiente",
        "versaoAplicativo",
        "dataHoraProcessamento",
        "idDps",
        "chaveAcesso",
        "nfseXmlGZipB64",
        "alertas",
    ]
    assert corpo["dataHoraProcessamento"] == ISO_AGORA
    assert corpo["nfseXmlGZipB64"] == ENVELOPE
    assert corpo["alertas"] == []


def test_resposta_de_evento_e_compartilhada_por_registro_e_consulta() -> None:
    do_registro = models.resposta_de_evento(_registrado(), _base(ContextoErro.EVENTO))
    da_consulta = models.resposta_de_evento(_consultado(), _base(ContextoErro.CONSULTA))
    assert do_registro.model_dump() == da_consulta.model_dump()
    assert set(do_registro.model_dump()) == _CABECALHO_SEFIN | {"eventoXmlGZipB64"}


def test_resposta_de_consulta_nfse_expoe_so_a_chave_e_o_xml() -> None:
    corpo = models.resposta_de_consulta_nfse(_nfse_consultada(), _base()).model_dump()
    assert corpo["chaveAcesso"] == CHAVE
    assert corpo["nfseXmlGZipB64"] == ENVELOPE
    assert set(corpo) == _CABECALHO_SEFIN | {"chaveAcesso", "nfseXmlGZipB64"}


def test_dps_sem_chave_nao_gera_corpo_e_a_rota_responde_404() -> None:
    with pytest.raises(ValidationError):
        models.resposta_de_consulta_dps(
            DtoDpsConsultada(id_dps=ID_DPS, versao="1.01", chave=None), _base()
        )


def test_resposta_de_consulta_dps_devolve_a_chave_vinculada() -> None:
    corpo = models.resposta_de_consulta_dps(
        DtoDpsConsultada(id_dps=ID_DPS, versao="1.01", chave=CHAVE), _base()
    ).model_dump()
    assert corpo == {
        "tipoAmbiente": 2,
        "versaoAplicativo": VERSAO_APLICATIVO,
        "dataHoraProcessamento": ISO_AGORA,
        "idDps": ID_DPS,
        "chaveAcesso": CHAVE,
    }


def test_lote_do_adn_funde_nfse_e_evento_em_pascal_case() -> None:
    corpo = models.resposta_de_distribuicao_por_nsu(
        _lote(), _base(ContextoErro.ADN)
    ).model_dump()
    assert set(corpo) == _CABECALHO_ADN | {
        "StatusProcessamento",
        "LoteDFe",
        "Alertas",
        "Erros",
        "TipoConsulta",
    }
    assert corpo["TipoAmbiente"] == "HOMOLOGACAO"
    assert corpo["TipoConsulta"] == "InscricaoCertificado"
    assert corpo["StatusProcessamento"] == "DOCUMENTOS_LOCALIZADOS"
    assert [linha["NSU"] for linha in corpo["LoteDFe"]] == [7, 8]
    nota, evento = corpo["LoteDFe"]
    assert nota["TipoDocumento"] == "NFSE" and nota["DataHoraGeracao"] == ISO_AGORA
    assert nota["TipoEvento"] is None
    assert evento["TipoDocumento"] == "EVENTO"
    assert evento["TipoEvento"] == "CANCELAMENTO"
    assert (
        evento["DataHoraGeracao"] is None
    )  # a tabela evento não persiste instante (T03)


def test_lote_por_chave_nao_tem_tipo_consulta() -> None:
    """O shape de `distribuir_eventos_por_chave` (Contrato:1171) não declara `TipoConsulta`."""
    corpo = models.resposta_de_distribuicao_por_chave(_lote(), _base(ContextoErro.ADN))
    assert "TipoConsulta" not in corpo.model_dump()
    assert corpo.LoteDFe is not None and len(corpo.LoteDFe) == 2


# ------------------------------------------------- convergência com os corpos de errors.py


def _rejeicao(codigo: str) -> Exception:
    class _Rejeicao(Exception):
        def __init__(self) -> None:
            super().__init__(f"detalhe do core para {codigo}")
            self.codigo = codigo

    return _Rejeicao()


_SHAPE_DO_CONTEXTO: dict[ContextoErro, type[BaseModel]] = {
    ContextoErro.EMISSAO: models.NFSePostResponseErro,
    ContextoErro.CONSULTA: models.ResponseErro,
    ContextoErro.EVENTO: models.ResponseErro,
    ContextoErro.ADN: models.LoteDistribuicaoNSUResponseConsulta,
}

_CASOS_TRADUZIVEIS = [
    (contexto, codigo)
    for codigo, entrada in CATALOGO.items()
    for contexto in entrada.traducoes
]


@pytest.mark.parametrize(("contexto", "codigo"), _CASOS_TRADUZIVEIS)
def test_corpo_de_erro_do_catalogo_valida_no_schema_do_contrato(
    contexto: ContextoErro, codigo: str
) -> None:
    """`errors.py` e `api/models.py` descrevem o mesmo corpo: um dos dois desvia, quebra."""
    resposta = traduzir_erro(_rejeicao(codigo), _base(contexto))
    corpo = dict(resposta.corpo)
    _SHAPE_DO_CONTEXTO[contexto].model_validate(corpo)
    if contexto is not ContextoErro.ADN:
        assert not _tem_nulo(corpo), (contexto, codigo, corpo)


def _tem_nulo(corpo: Any) -> bool:
    if corpo is None:
        return True
    if isinstance(corpo, dict):
        return any(_tem_nulo(valor) for valor in corpo.values())
    if isinstance(corpo, list):
        return any(_tem_nulo(valor) for valor in corpo)
    return False


_CONSULTA = ContextoErro.CONSULTA
_EVENTO = ContextoErro.EVENTO
_EMISSAO = ContextoErro.EMISSAO

# Contexto em que cada status sem código é declarado (Contrato:170–199/216–249/276–299/349–371).
_MOTIVOS = (
    (MotivoSemCodigo.CHAVE_FORA_DO_PADRAO, _CONSULTA),
    (MotivoSemCodigo.CERTIFICADO_AUSENTE, _CONSULTA),
    (MotivoSemCodigo.CONSULTA_NAO_PERMITIDA, _CONSULTA),
    (MotivoSemCodigo.CHAVE_NAO_ENCONTRADA, _CONSULTA),
    (MotivoSemCodigo.ID_DPS_INVALIDO, _CONSULTA),
    (MotivoSemCodigo.DPS_NAO_GERADA, _CONSULTA),
    (MotivoSemCodigo.DPS_NAO_ENCONTRADO, _CONSULTA),
    (MotivoSemCodigo.SEM_PERMISSAO_EVENTOS, _EVENTO),
    (MotivoSemCodigo.EVENTO_NAO_ENCONTRADO, _EVENTO),
    (MotivoSemCodigo.REGRA_DE_NEGOCIO_EVENTO, _EVENTO),
    (MotivoSemCodigo.EVENTO_POST_INVALIDO, _EVENTO),
    (MotivoSemCodigo.EMISSAO_INVALIDA, _EMISSAO),
    (MotivoSemCodigo.LEIAUTE_NAO_SUPORTADO, _EMISSAO),
)


def test_todos_os_motivos_sem_codigo_tem_contexto_testado() -> None:
    assert {motivo for motivo, _ in _MOTIVOS} == set(MotivoSemCodigo)


@pytest.mark.parametrize(("motivo", "contexto"), _MOTIVOS)
def test_status_sem_codigo_omite_codigo_e_valida_no_schema(
    motivo: MotivoSemCodigo, contexto: ContextoErro
) -> None:
    resposta = resposta_sem_codigo(ValueError("detalhe"), motivo, _base(contexto))
    if contexto is _EMISSAO:
        emissao = models.NFSePostResponseErro.model_validate(dict(resposta.corpo))
        mensagem = emissao.erros[0]
        assert "codigo" not in dict(resposta.corpo)["erros"][0]
    else:
        erro = models.ResponseErro.model_validate(dict(resposta.corpo))
        mensagem = erro.erro
        assert "codigo" not in dict(resposta.corpo)["erro"]
    assert mensagem.codigo is None
    assert mensagem.descricao == SEM_CODIGO[motivo].descricao
    assert mensagem.complemento == "detalhe"


# ---------------------------------------------------------------------------------- borda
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


def test_pydantic_existe_apenas_em_api_models() -> None:
    usadores = {
        rel
        for rel, caminho in _arquivos_fonte().items()
        if any(nome.split(".")[0] == "pydantic" for nome in _importes(caminho))
    }
    assert usadores == {"api/models.py"}


def test_core_nao_importa_a_borda() -> None:
    importados = {
        rel
        for rel, caminho in _arquivos_fonte().items()
        if rel.startswith("core/")
        and any(nome.startswith("nfse_sandbox.api") for nome in _importes(caminho))
    }
    assert importados == set()


# ------------------------------------------------------------------------ rota parametrizada


@pytest.mark.parametrize(
    "competencia",
    [
        "2026-12-01",
        "2026-12-01T10:17:12",
        "2026-12-01T10:17:12-03:00",
        "2026-12-01T10:17Z",
    ],
)
def test_competencia_aceita_date_time_oficial_e_data_simples(competencia: str) -> None:
    assert models.competencia_permitida(competencia)


@pytest.mark.parametrize("competencia", ["2026-12", "01/12/2026", "", "20261201"])
def test_competencia_fora_do_contrato_e_recusada(competencia: str) -> None:
    assert not models.competencia_permitida(competencia)
