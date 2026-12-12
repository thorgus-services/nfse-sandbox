"""Schemas pydantic do contrato — o único lugar onde pydantic existe.

Espelha `docs/nfse-nacional-simulador.openapi.yaml` (os números de linha citados são do bloco
`components`) conferido contra os swaggers oficiais em `docs/official/swagger/`:
`sefin-nacional.json` (`definitions`), `adn-contribuinte.json` (`components.schemas`) e
`adn-parametros-municiapais.json`. As três fontes concordam no casing, nos `required` e na
nulidade de cada campo — inclusive as excentricidades que **não** se corrigem porque o contrato é
a especificação do que o simulador deve responder: `idDps` no sucesso × `idDPS` no erro,
`Aliquota` em `PascalCase` dentro de um corpo `camelCase`, `permiteAproveitametoDeCreditos` e
`tipoConvenioDeserializationSetter` com a grafia oficial.

Decisões de borda (e o porquê):

- **Nomes literais, não `snake_case` + alias.** Os campos são declarados com a grafia do contrato,
  então `model_dump()` devolve o corpo exato sem depender de `by_alias` e o OpenAPI gerado pelo
  FastAPI publica os schemas com os nomes oficiais.
- **`format: byte` é *string* no JSON** (`dpsXmlGZipB64`, `nfseXmlGZipB64`, `ArquivoXml`). Um campo
  `bytes` faria o pydantic decodificar o base64 e o payload gzip deixaria de ser o que o core
  recebe — `core/codec.py` é o dono de decodificar (e de levantar `E1225`/`E1226`).
- **Nenhuma regex ou faixa inventada.** O contrato declara `chaveAcesso`/`id`/`NSU` sem `pattern`
  (a forma é validada no core: `use_cases._chave_de_rota`, `ids.IdDps`) porque o status dessas
  rejeições é **400/404 traduzido por `errors.py`**, não o 422 do pydantic. Onde o contrato declara
  enum (`tipoEvento` de 18 valores em `consultar_evento`, cujo 422 está no contrato), a
  validação é de schema e vive aqui.
- **Instantes como texto** já no formato do contrato (`errors.formatar_instante`): um campo
  `datetime` renderizaria microsegundos e divergiria dos exemplos oficiais.
- **O que o DTO tem e o corpo não tem fica fora** (`nsu`/`inscricao`/`versao` da consulta de NFS-e,
  `evento_substituicao` da emissão): o shape do contrato é a fronteira, não o estado do core.
- Campos que o contrato declara nulos e o DTO não preenche saem como `null` — é o que o swagger
  oficial permite (`nullable: true`); a ausência de `codigo` nos status sem código é responsabilidade
  de `errors.py`, que monta o corpo de erro como dicionário.
"""

from __future__ import annotations

import re
from typing import Annotated, Any, Final, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict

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
    BaseResposta,
    cabecalho_adn,
    cabecalho_sefin,
    formatar_instante,
)

# ------------------------------------------------------------------- enums do contrato
# `Literal` em vez de `Enum`: os valores são exatamente os declarados, sem nomes próprios para
# significados que o corpus não documenta (vários `Tipo*` dizem "semântica não documentada").

# `tipoAmbiente` é o inteiro `enum: [1, 2]` (1 = Produção, 2 = Homologação, Contrato:906) — o
# `TipoAmbiente` textual do ADN (Contrato:1086) é outro tipo, e os dois coexistem no contrato.
AmbienteSefin = Literal[1, 2]
TipoAmbiente = Literal["PRODUCAO", "HOMOLOGACAO"]  # Contrato:1086
# Apelido interno: o campo do ADN se chama exatamente `TipoAmbiente`, e como o pydantic resolve as
# anotações no namespace da classe, o alias seria ofuscado pelo próprio campo.
_AmbienteAdn = TipoAmbiente
StatusProcessamentoDistribuicao = Literal[
    "REJEICAO", "NENHUM_DOCUMENTO_LOCALIZADO", "DOCUMENTOS_LOCALIZADOS"
]  # Contrato:1091
TipoDocumentoRequisicao = Literal[
    "NENHUM", "DPS", "PEDIDO_REGISTRO_EVENTO", "NFSE", "EVENTO", "CNC"
]  # Contrato:1097
TipoEvento = Literal[
    "CANCELAMENTO",
    "SOLICITACAO_CANCELAMENTO_ANALISE_FISCAL",
    "CANCELAMENTO_POR_SUBSTITUICAO",
    "CANCELAMENTO_DEFERIDO_ANALISE_FISCAL",
    "CANCELAMENTO_INDEFERIDO_ANALISE_FISCAL",
    "CONFIRMACAO_PRESTADOR",
    "REJEICAO_PRESTADOR",
    "CONFIRMACAO_TOMADOR",
    "REJEICAO_TOMADOR",
    "CONFIRMACAO_INTERMEDIARIO",
    "REJEICAO_INTERMEDIARIO",
    "CONFIRMACAO_TACITA",
    "ANULACAO_REJEICAO",
    "CANCELAMENTO_POR_OFICIO",
    "BLOQUEIO_POR_OFICIO",
    "DESBLOQUEIO_POR_OFICIO",
    "INCLUSAO_NFSE_DAN",
    "TRIBUTOS_NFSE_RECOLHIDOS",
]  # Contrato:1106 (18 nomes; o pareamento com os códigos numéricos não está no corpus)
_EventoAdn = TipoEvento  # mesmo motivo de `_AmbienteAdn`: colide com o nome do campo
# Como a consulta foi autorizada; "nas rejeições o valor padrão é InscricaoCertificado" (1549).
TipoConsultaDistribuicao = Literal["InscricaoCertificado", "CnpjBase", "Procuracao"]
TipoSimNao = Literal[0, 1, -1]  # Contrato:1203
TipoSituacaoEmissaoPadraoContribuintesRFB = Literal[0, 1, -1]  # Contrato:1211
TipoConvenio = Literal[1, 2]  # Contrato:1219
TipoInscricao = Literal[0, 1, 2, 3, 4]  # Contrato:1226
TipoBeneficioMunicipal = Literal[1, 2, 3, 4]  # Contrato:1236
TipoReducaoBaseDeCalculo = Literal[1, 2]  # Contrato:1245
TipoConfiguracaoRegimeEspecial = Literal[1, 2, 3]  # Contrato:1252
TipoRetencaoISSQN = Literal[0, 1, 2, 3]  # Contrato:1260
# `consultar_evento` declara `tipoEvento` com estes 18 códigos e o 422 para violação de schema.
CodigoEventoDeRota = Literal[
    101101,
    101103,
    105102,
    105104,
    105105,
    202201,
    202205,
    203202,
    203206,
    204203,
    204207,
    205204,
    205208,
    305101,
    305102,
    305103,
    467201,
    907201,
]
# Path param chega como texto: o `Literal` do pydantic compara valor (não converte "101101"),
# então o `int` entra antes da validação do enum — é o tipo que a rota Sefin declara.
CodigoEventoDeRotaPath = Annotated[CodigoEventoDeRota, BeforeValidator(int)]

# -------------------------------------------------------------------------------------------- base


class _Contrato(BaseModel):
    """Corpo exatamente como o schema nomeado: sem chave extra, imutável, casing literal."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class _CabecalhoSefin(_Contrato):
    """As três chaves fixas de todo corpo Sefin, montadas por `errors.cabecalho_sefin`."""

    tipoAmbiente: AmbienteSefin
    versaoAplicativo: str
    dataHoraProcessamento: str


# ---------------------------------------------------------------------------- entrada (Sefin)


class NFSePostRequest(_Contrato):
    """`NFSePostRequest` (Contrato:897): a DPS em gzip+base64, obrigatória e como texto."""

    dpsXmlGZipB64: str


class EventosPostRequest(_Contrato):
    """`EventosPostRequest` (Contrato:1050): o `pedRegEvento` em gzip+base64."""

    pedidoRegistroEventoXmlGZipB64: str


# ------------------------------------------------------------------------ saída (Sefin, camel)


class MensagemProcessamento(_Contrato):
    """`MensagemProcessamento` (Contrato:886).

    O contrato não declara `required`, e `errors.py` **omite** `codigo` quando o status não tem
    código no contrato (`resposta_sem_codigo`) — nunca emite `null` para as três.
    """

    codigo: str | None = None
    descricao: str | None = None
    complemento: str | None = None


class NFSePostResponseSucesso(_CabecalhoSefin):
    """`NFSePostResponseSucesso` (Contrato:906) — 201 de `emitir_nfse`."""

    idDps: str
    chaveAcesso: str
    nfseXmlGZipB64: str
    alertas: list[MensagemProcessamento] | None = None


class NFSePostResponseErro(_CabecalhoSefin):
    """`NFSePostResponseErro` (Contrato:942) — 400/403/500 de `emitir_nfse`, erros em lista.

    `idDPS` com `DPS` em maiúsculas é a grafia oficial deste shape; o de sucesso é `idDps`.
    """

    idDPS: str | None = None
    erros: list[MensagemProcessamento]


class NFSeGetResponseSucesso(_CabecalhoSefin):
    """`NFSeGetResponseSucesso` (Contrato:970) — 200 de `consultar_nfse`."""

    chaveAcesso: str
    nfseXmlGZipB64: str


class DpsGetResponse(_CabecalhoSefin):
    """`DpsGetResponse` (Contrato:999) — 200 de `consultar_dps`; `HEAD` não tem corpo."""

    idDps: str
    chaveAcesso: str


class ResponseErro(_CabecalhoSefin):
    """`ResponseErro` (Contrato:1026) — erro único das consultas e do registro de evento."""

    erro: MensagemProcessamento


class EventosPostResponseSucesso(_CabecalhoSefin):
    """`EventosPostResponseSucesso` (Contrato:1060) — 201 de `registrar_evento` e 200 de `consultar_evento`."""

    eventoXmlGZipB64: str


# --------------------------------------------------------------------- saída (ADN, PascalCase)


class MensagemProcessamentoAdn(_Contrato):
    """`MensagemProcessamentoAdn` (Contrato:1127); o swagger oficial nomeia `MensagemProcessamento`."""

    Codigo: str | None = None
    Descricao: str | None = None
    Complemento: str | None = None


# ---------------------------------------------------------- entrada (ADN, parâmetros de query)


class ConsultaDistribuicaoNSU(_Contrato):
    """Os três query params de `distribuir_dfe_por_nsu` (Contrato:429–457).

    O `NSU` é parâmetro de caminho e fica fora do modelo. Agrupar os outros três é o que
    mantém o handler dentro do limite de argumentos do ruff (`PLR0913`); o FastAPI publica
    cada campo como um query param próprio no OpenAPI. `lote=false` é "apenas um documento"
    (Contrato:455); `cnpjConsulta` e `cpfConsulta` juntos são `E2244`.
    """

    cnpjConsulta: str | None = None
    cpfConsulta: str | None = None
    lote: bool = True


class DistribuicaoNSU(_Contrato):
    """`DistribuicaoNSU` (Contrato:1143) — uma linha de `LoteDFe`."""

    NSU: int | None = None
    ChaveAcesso: str | None = None
    TipoDocumento: TipoDocumentoRequisicao
    TipoEvento: _EventoAdn | None = None
    ArquivoXml: str | None = None
    DataHoraGeracao: str | None = None


class LoteDistribuicaoNSUResponse(_Contrato):
    """`LoteDistribuicaoNSUResponse` (Contrato:1171) — corpo de `distribuir_eventos_por_chave`.

    Herdar é o que garante que os dois shapes do ADN não divergem; `TipoConsulta` só existe no
    shape de consulta (`Contrato:1557`), então a ordem das chaves no JSON difere do exemplo do
    contrato — ordem de chave não é semântica em JSON.
    """

    StatusProcessamento: StatusProcessamentoDistribuicao
    LoteDFe: list[DistribuicaoNSU] | None = None
    Alertas: list[MensagemProcessamentoAdn] | None = None
    Erros: list[MensagemProcessamentoAdn] | None = None
    TipoAmbiente: _AmbienteAdn
    VersaoAplicativo: str | None = None
    DataHoraProcessamento: str


class LoteDistribuicaoNSUResponseConsulta(LoteDistribuicaoNSUResponse):
    """`LoteDistribuicaoNSUResponseConsulta` (Contrato:1557) — corpo de `distribuir_dfe_por_nsu`."""

    TipoConsulta: TipoConsultaDistribuicao


# --------------------------------------------------------- saída (parametrização, casing misto)


class ParametrosConfiguracaoConvenio(_Contrato):
    """`ParametrosConfiguracaoConvenio` (Contrato:1269) — grafia oficial preservada."""

    tipoConvenioDeserializationSetter: TipoConvenio
    aderenteAmbienteNacional: TipoSimNao
    aderenteEmissorNacional: TipoSimNao
    situacaoEmissaoPadraoContribuintesRFB: TipoSituacaoEmissaoPadraoContribuintesRFB
    aderenteMAN: TipoSimNao
    permiteAproveitametoDeCreditos: bool | None = None


class ResultadoConsultaConfiguracoesConvenio(_Contrato):
    """`ResultadoConsultaConfiguracoesConvenio` (Contrato:1286) — shape único para 200/400/404."""

    mensagem: str | None = None
    parametrosConvenio: ParametrosConfiguracaoConvenio | None = None


class Aliquota(_Contrato):
    """`Aliquota` (Contrato:1295) — `PascalCase` dentro do corpo `camelCase` de `aliquotas` (1315)."""

    Incidencia: str | None = None
    Aliq: float | None = None
    DtIni: str
    DtFim: str | None = None


class ResultadoConsultaAliquotas(_Contrato):
    """`ResultadoConsultaAliquotas` (Contrato:1315) — mapa código do serviço → alíquotas."""

    mensagem: str | None = None
    aliquotas: dict[str, list[Aliquota]] | None = None


class RegimeEspecial(_Contrato):
    """`RegimeEspecial` (Contrato:1331) — uma vigência de regime especial de tributação."""

    situacao: TipoConfiguracaoRegimeEspecial
    dataInicio: str
    dataFim: str | None = None
    observacoes: str | None = None


class ResultadoConsultaRegimesEspeciais(_Contrato):
    """`ResultadoConsultaRegimesEspeciais` (Contrato:1348) — serviço → regime → vigências."""

    mensagem: str | None = None
    regimesEspeciais: dict[str, dict[str, list[RegimeEspecial]]] | None = None


class RetencaoArtigoSexto(_Contrato):
    """`RetencaoArtigoSexto` (Contrato:1366) — vigência da retenção do artigo 6º."""

    dataInicioVigencia: str
    dataFimVigencia: str | None = None


class RetencoesArtigoSexto(_Contrato):
    """`RetencoesArtigoSexto` (Contrato:1377)."""

    habilitado: bool
    historico: list[RetencaoArtigoSexto] | None = None


class RetencaoMunicipalServico(_Contrato):
    """`RetencaoMunicipalServico` (Contrato:1388) — vigência por serviço (shape do artigo 6º)."""

    dataInicioVigencia: str
    dataFimVigencia: str | None = None


class RetencaoMunicipalPorCodigoServico(_Contrato):
    """`RetencaoMunicipalPorCodigoServico` (Contrato:1399)."""

    codigoCompleto: str | None = None
    historico: list[RetencaoMunicipalServico] | None = None


class RetencaoMunicipal(_Contrato):
    """`RetencaoMunicipal` (Contrato:1412)."""

    descricao: str | None = None
    dataInicioVigencia: str
    dataFimVigencia: str | None = None
    tiposRetencao: list[TipoRetencaoISSQN] | None = None
    servicos: list[RetencaoMunicipalPorCodigoServico] | None = None


class Retencoes(_Contrato):
    """`Retencoes` (Contrato:1439)."""

    artigoSexto: RetencoesArtigoSexto | None = None
    retencoesMunicipais: list[RetencaoMunicipal] | None = None


class ResultadoConsultaRetencoes(_Contrato):
    """`ResultadoConsultaRetencoes` (Contrato:1450)."""

    mensagem: str | None = None
    retencoes: Retencoes | None = None


class BeneficioServico(_Contrato):
    """`BeneficioServico` (Contrato:1459)."""

    codigoServico: str | None = None
    dataInicioVigencia: str
    dataFimVigencia: str | None = None


class BeneficioInscricao(_Contrato):
    """`BeneficioInscricao` (Contrato:1474)."""

    tipoInscricao: TipoInscricao
    inscricao: str | None = None
    dataInicioVigencia: str
    dataFimVigencia: str | None = None


class Beneficio(_Contrato):
    """`Beneficio` (Contrato:1491).

    `tipoReducaoBC` fica nulo quando o benefício não é redução de base de cálculo (isenção ou
    alíquota diferenciada), que é o caso de todo o dataset: nem o contrato do simulador nem o
    swagger oficial declaram `required`, e a semântica dos valores 1|2 não está documentada.
    A rota de parametrização omite a chave (`exclude_none`) para não emitir `null` num `$ref`.
    """

    codigoBeneficio: str | None = None
    descricao: str | None = None
    dataInicioVigencia: str
    dataFimVigencia: str | None = None
    tipoBeneficio: TipoBeneficioMunicipal
    tipoReducaoBC: TipoReducaoBaseDeCalculo | None = None
    reducaoPercentualBC: float | None = None
    aliquotaDiferenciada: float | None = None
    restritoAoMunicipio: bool | None = None
    servicos: list[BeneficioServico] | None = None
    contribuintes: list[BeneficioInscricao] | None = None


class ResultadoConsultaBeneficio(_Contrato):
    """`ResultadoConsultaBeneficio` (Contrato:1540)."""

    mensagem: str | None = None
    beneficio: Beneficio | None = None


# ------------------------------------------------------------------- validação de rota declarada

# `competencia` das rotas de parametrização: o swagger oficial declara `date-time` e o contrato do
# simulador acrescenta a data simples (`yyyy-MM-dd`), que os testes e clientes usam.
_PADRAO_COMPETENCIA: Final = re.compile(
    r"\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2})?)?"
)


def competencia_permitida(valor: str) -> bool:
    """Forma aceita pela rota para `competencia` — nada além do que o contrato declara."""
    return _PADRAO_COMPETENCIA.fullmatch(valor) is not None


# ------------------------------------------------------------- DTO do core -> shape do contrato


def resposta_de_emissao(
    emitida: DtoNfseEmitida, base: BaseResposta
) -> NFSePostResponseSucesso:
    """201 de `emitir_nfse` a partir do DTO do comando (Contrato:906).

    O `evento_substituicao` do DTO não tem campo no corpo: o contrato anuncia apenas a NFS-e
    gerada; o `105102` da DPS com `subst` é lido depois pela distribuição do ADN.
    """
    return NFSePostResponseSucesso.model_validate(
        {
            **cabecalho_sefin(base),
            "idDps": emitida.id_dps,
            "chaveAcesso": emitida.chave,
            "nfseXmlGZipB64": emitida.nfse_xml,
            "alertas": [],
        }
    )


def resposta_de_evento(
    evento: DtoEventoRegistrado | DtoEventoConsultado, base: BaseResposta
) -> EventosPostResponseSucesso:
    """`EventosPostResponseSucesso` (Contrato:1060) compartilhado por 201 e pelo 200 da consulta.

    NSU, chave e sequencial ficam de fora porque o shape do contrato só carrega o envelope do
    evento — os identificadores já estão na rota e no XML.
    """
    return EventosPostResponseSucesso.model_validate(
        {**cabecalho_sefin(base), "eventoXmlGZipB64": evento.evento_xml}
    )


def resposta_de_consulta_nfse(
    consultada: DtoNfseConsultada, base: BaseResposta
) -> NFSeGetResponseSucesso:
    """200 de `consultar_nfse` (Contrato:970); `nsu`/`inscricao`/`versao` não têm campo no corpo."""
    return NFSeGetResponseSucesso.model_validate(
        {
            **cabecalho_sefin(base),
            "chaveAcesso": consultada.chave,
            "nfseXmlGZipB64": consultada.nfse_xml,
        }
    )


def resposta_de_consulta_dps(
    consultada: DtoDpsConsultada, base: BaseResposta
) -> DpsGetResponse:
    """200 de `consultar_dps` (Contrato:999).

    DPS conhecida sem chave (`chave is None`) **não** é corpo possível: `chaveAcesso` é obrigatório
    e não-nulo, então a rota responde 404 (`MotivoSemCodigo.DPS_NAO_GERADA`) antes de converter.
    """
    return DpsGetResponse.model_validate(
        {
            **cabecalho_sefin(base),
            "idDps": consultada.id_dps,
            "chaveAcesso": consultada.chave,
        }
    )


def _corpo_do_lote(lote: LoteDistribuido, base: BaseResposta) -> dict[str, Any]:
    """As chaves comuns dos dois shapes do ADN, com o lote na ordem de NSU do core."""
    return {
        "StatusProcessamento": lote.status_processamento,
        "LoteDFe": [_linha_do_lote(documento) for documento in lote.documentos],
        "Alertas": [],
        **cabecalho_adn(base),
    }


def _linha_do_lote(documento: DocumentoDistribuido) -> DistribuicaoNSU:
    return DistribuicaoNSU.model_validate(
        {
            "NSU": documento.nsu,
            "ChaveAcesso": documento.chave,
            "TipoDocumento": documento.tipo_documento,
            "TipoEvento": documento.tipo_evento,
            "ArquivoXml": documento.arquivo_xml,
            "DataHoraGeracao": (
                None
                if documento.gerado_em is None
                else formatar_instante(documento.gerado_em)
            ),
        }
    )


def resposta_de_distribuicao_por_nsu(
    lote: LoteDistribuido, base: BaseResposta
) -> LoteDistribuicaoNSUResponseConsulta:
    """200 de `distribuir_dfe_por_nsu` (Contrato:1557) — o lote fundido e a forma que autorizou."""
    return LoteDistribuicaoNSUResponseConsulta.model_validate(
        {**_corpo_do_lote(lote, base), "TipoConsulta": lote.tipo_consulta}
    )


def resposta_de_distribuicao_por_chave(
    lote: LoteDistribuido, base: BaseResposta
) -> LoteDistribuicaoNSUResponse:
    """200 de `distribuir_eventos_por_chave` (Contrato:1171), cujo shape não tem `TipoConsulta`."""
    return LoteDistribuicaoNSUResponse.model_validate(_corpo_do_lote(lote, base))
