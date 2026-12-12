"""Catálogo `E####` do contrato e tradutor único de exceção de domínio → resposta.

Fontes (todas locais, verificadas):
- `docs/nfse-nacional-simulador.openapi.yaml` — os 39 códigos dos blocos `x-simulador-erros`
  (`emitir_nfse` Contrato:105–153, `registrar_evento` 291–300, `distribuir_dfe_por_nsu`
  533–550, `distribuir_eventos_por_chave` 602–605), os status declarados por operação e os
  shapes de corpo `NFSePostResponseErro` (942), `ResponseErro` (1026) e
  `LoteDistribuicaoNSUResponseConsulta` (1557).
- `docs/official/anexos-layout/1.02/anexo_i-*.xlsx` e `anexo-ii-*.xlsx` — a **mensagem
  oficial** de cada código (coluna à direita do código): `RN_RECEP_DPS!G*`,
  `RN DPS_NFS-e 1.02!I*`, `RN_RECEP_PED.REG.EVENTO!G*`, `RN EVENTO_PED.REG.EVENTO!I*`.
  `E9996` só existe no Anexo I **1.01** (`RN DPS_NFS-e!I157`): foi retirado dos anexos 1.02
  e permanece como código do simulador.
- `docs/official/swagger/adn-contribuinte.json` (`info.description`) — tabela oficial de
  mensagens da distribuição (`E22xx`/`E999` com HTTP e descrição).
- `docs/official/swagger/sefin-nacional.json` — textos oficiais dos status que o contrato
  declara **sem** código `E####` (consultas de NFS-e/DPS/evento).

`descricao` é sempre o texto oficial da fonte citada em `fonte`; o contrato entra como
citação secundária. A tabela código × contexto é **explícita**: não há status padrão — um
código fora do catálogo, ou num contexto em que o contrato não o declara, vira erro interno
(500 na Sefin preservando o código; `E999` no ADN). Os status sem código saem por
`resposta_sem_codigo`, que nunca forja um `E####`.

Módulo-raiz da borda: importado apenas por `api/` (nunca por `core/`). Não conhece FastAPI
nem pydantic, não lê relógio nem ambiente — o instante e a versão do aplicativo entram em
`BaseResposta` — e não contém regra de negócio: é tabela de tradução e montagem de corpo.
`cabecalho_sefin`/`cabecalho_adn` são públicos porque `api/models.py` os usa nas respostas de
sucesso: assim sucesso e erro montam o mesmo cabeçalho a partir de uma única fonte.
"""

from __future__ import annotations

import enum
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType
from typing import Any, Final

# --------------------------------------------------------------------------- contextos


class ContextoErro(enum.StrEnum):
    """Família de operações cuja resposta o shell está montando."""

    EMISSAO = "emissao"
    CONSULTA = "consulta"
    EVENTO = "evento"
    ADN = "adn"


class FormaCorpo(enum.StrEnum):
    """Shape de corpo do contrato que cada contexto responde."""

    SEFIN_ERROS = "erros"
    SEFIN_ERRO = "erro"
    ADN_LOTE = "Erros"


_FORMA_POR_CONTEXTO: Final[Mapping[ContextoErro, FormaCorpo]] = MappingProxyType(
    {
        ContextoErro.EMISSAO: FormaCorpo.SEFIN_ERROS,
        ContextoErro.CONSULTA: FormaCorpo.SEFIN_ERRO,
        ContextoErro.EVENTO: FormaCorpo.SEFIN_ERRO,
        ContextoErro.ADN: FormaCorpo.ADN_LOTE,
    }
)

# Status que o contrato declara por contexto (Contrato:63–100 emitir, 170–199/216–249
# consultar NFS-e, 276–299 consultar DPS/HEAD, 349–371 consultar evento, 291–300 evento,
# 429–550 ADN/NSU, 567–600 ADN/chave). A tabela não pode inventar status fora daqui.
_STATUS_DECLARADOS: Final[Mapping[ContextoErro, frozenset[int]]] = MappingProxyType(
    {
        ContextoErro.EMISSAO: frozenset({400, 403, 500}),
        ContextoErro.CONSULTA: frozenset({400, 401, 403, 404}),
        ContextoErro.EVENTO: frozenset({400, 401, 404, 422}),
        ContextoErro.ADN: frozenset({400, 404}),
    }
)

# ------------------------------------------------------------------- constantes do contrato

# Ambiente travado em homologação: `tipoAmbiente=2` (Contrato:957), `HOMOLOGACAO` (1086).
_TIPO_AMBIENTE_SEFIN: Final = 2
_TIPO_AMBIENTE_ADN: Final = "HOMOLOGACAO"

# "Nas rejeições o valor padrão é InscricaoCertificado" (Contrato:1549).
_TIPO_CONSULTA_PADRAO_ADN: Final = "InscricaoCertificado"

# `StatusProcessamento` do lote do ADN para cada HTTP da tabela (Contrato:1091).
_STATUS_PROCESSAMENTO_ADN: Final[Mapping[int, str]] = MappingProxyType(
    {400: "REJEICAO", 404: "NENHUM_DOCUMENTO_LOCALIZADO"}
)

# Fallback de código/contexto não declarado: nunca remapeado — erro interno do ambiente.
_STATUS_INTERNO_SEFIN: Final = 500
_STATUS_INTERNO_ADN: Final = 400
_CODIGO_NAO_TRATADO_ADN: Final = "E999"

_PADRAO_CODIGO: Final = re.compile(r"E[0-9]{3,4}")

# ----------------------------------------------------------------------- tipos de tradução


@dataclass(frozen=True)
class TraducaoErro:
    """Como um código se materializa num contexto: status HTTP + shape de corpo."""

    status: int
    forma: FormaCorpo

    def __post_init__(self) -> None:
        if not 400 <= self.status <= 599:
            raise ValueError(f"status HTTP de erro fora de 4xx/5xx: {self.status}")


@dataclass(frozen=True)
class ErroCatalogado:
    """Código do contrato: descrição oficial, fonte citada e tradução por contexto."""

    codigo: str
    descricao: str
    fonte: str
    traducoes: Mapping[ContextoErro, TraducaoErro]

    def __post_init__(self) -> None:
        if not _PADRAO_CODIGO.fullmatch(self.codigo):
            raise ValueError(
                f"codigo fora do padrao E#### do contrato: {self.codigo!r}"
            )
        if not self.descricao.strip():
            raise ValueError("descricao do catalogo nao pode ser vazia")
        if not self.fonte.strip():
            raise ValueError("fonte da descricao nao pode ser vazia")
        if not self.traducoes:
            raise ValueError(f"codigo {self.codigo} sem nenhum contexto traduzido")
        _validar_traducoes(self.codigo, self.traducoes)

    def traducao_do(self, contexto: ContextoErro) -> TraducaoErro | None:
        """Par declarado para o contexto; `None` quando o contrato não o prevê ali."""
        return self.traducoes.get(contexto)


def _validar_traducoes(
    codigo: str, traducoes: Mapping[ContextoErro, TraducaoErro]
) -> None:
    for contexto, traducao in traducoes.items():
        esperada = _FORMA_POR_CONTEXTO[contexto]
        if traducao.forma is not esperada:
            raise ValueError(
                f"{codigo}/{contexto}: forma {traducao.forma} espera {esperada}"
            )
        if traducao.status not in _STATUS_DECLARADOS[contexto]:
            raise ValueError(
                f"{codigo}/{contexto}: status {traducao.status} nao declarado no contrato"
            )


# --------------------------------------------------------------------------------- catálogo

_EMISSAO = ContextoErro.EMISSAO
_CONSULTA = ContextoErro.CONSULTA
_EVENTO = ContextoErro.EVENTO
_ADN = ContextoErro.ADN

# (codigo, descricao oficial, fonte, contextos -> status) — os 39 códigos do contrato.
# Os códigos de recepção valem para emissão e evento porque o Anexo II repete a mesma
# tabela em `RN_RECEP_PED.REG.EVENTO`; `E0718` não tem linha no Anexo II, logo só emissão.
_ENTRADAS: Final[tuple[tuple[str, str, str, Mapping[ContextoErro, int]], ...]] = (
    (
        "E1209",
        "Certificado de Transmissão sem CNPJ ou CPF.",
        "Contrato:105; Anexo I!RN_RECEP_DPS!G9; Anexo II!RN_RECEP_PED.REG.EVENTO!G9",
        {_EMISSAO: 403, _CONSULTA: 401, _EVENTO: 401},
    ),
    (
        "E1225",
        "Falha na decodificação da base 64 da área de dados",
        "Contrato:108; Anexo I!RN_RECEP_DPS!G11; Anexo II!RN_RECEP_PED.REG.EVENTO!G11",
        {_EMISSAO: 400, _EVENTO: 400},
    ),
    (
        "E1226",
        "Estrutura descompactada mal formada.",
        "Contrato:110; Anexo I!RN_RECEP_DPS!G12; Anexo II!RN_RECEP_PED.REG.EVENTO!G12",
        {_EMISSAO: 400, _EVENTO: 400},
    ),
    (
        "E1228",
        "Uso de prefixo de namespace não permitido na área de dados descompactada.",
        "Contrato:112; Anexo I!RN_RECEP_DPS!G15; Anexo II!RN_RECEP_PED.REG.EVENTO!G15",
        {_EMISSAO: 400, _EVENTO: 400},
    ),
    (
        "E1229",
        "XML não está utilizando codificação UTF8.",
        "Contrato:114; Anexo I!RN_RECEP_DPS!G16; Anexo II!RN_RECEP_PED.REG.EVENTO!G16",
        {_EMISSAO: 400, _EVENTO: 400},
    ),
    (
        "E1235",
        "Falha no esquema XML do DF-e.",
        "Contrato:116; Anexo I!RN_RECEP_DPS!G17; Anexo II!RN_RECEP_PED.REG.EVENTO!G17",
        {_EMISSAO: 400, _EVENTO: 400},
    ),
    (
        "E0714",
        "Arquivo enviado com erro na assinatura.",
        "Contrato:118,299; Anexo I!RN DPS_NFS-e 1.02!I688; "
        "Anexo II!RN EVENTO_PED.REG.EVENTO!I110",
        {_EMISSAO: 400, _EVENTO: 400},
    ),
    (
        "E0717",
        "A assinatura é obrigatória quando for enviado para o Web Service.",
        "Contrato:120; Anexo I!RN DPS_NFS-e 1.02!I691; "
        "Anexo II!RN EVENTO_PED.REG.EVENTO!I113",
        {_EMISSAO: 400, _EVENTO: 400},
    ),
    (
        "E0718",
        "A assinatura deve ser feita com o certificado digital do emitente da DPS ou "
        "possuir uma representação concedida pelo emitente.",
        "Contrato:122; Anexo I!RN DPS_NFS-e 1.02!I692",
        {_EMISSAO: 400},
    ),
    (
        "E0004",
        "Conteúdo do identificador informado na DPS difere da concatenação dos campos "
        "correspondentes.",
        "Contrato:124; Anexo I!RN DPS_NFS-e 1.02!I156",
        {_EMISSAO: 400},
    ),
    (
        "E1263",
        "Conteúdo informado no identificador da NFS-e difere da concatenação dos campos "
        "correspondentes que formam o identificador.",
        "Contrato:126; Anexo I!RN DPS_NFS-e 1.02!I7",
        {_EMISSAO: 400},
    ),
    (
        "E0042",
        "Chave de NFS-e a ser substituída é inválida.",
        "Contrato:128; Anexo I!RN DPS_NFS-e 1.02!I183",
        {_EMISSAO: 400},
    ),
    (
        "E0014",
        "Conjunto de Série, Número, Código do Município Emissor e CNPJ/CPF informado nesta "
        "DPS já existe em uma NFS-e gerada a partir de uma DPS enviada anteriormente.",
        "Contrato:130; Anexo I!RN DPS_NFS-e 1.02!I162",
        {_EMISSAO: 400},
    ),
    (
        "E0006",
        "Ambiente informado diverge do ambiente de recebimento para o qual o emitente "
        "enviou a DPS.",
        "Contrato:132; Anexo I!RN DPS_NFS-e 1.02!I157",
        {_EMISSAO: 400},
    ),
    (
        "E0008",
        "A data e hora de emissão da DPS deve ser anterior ou igual à data do seu "
        "processamento (dhProc) pelo Sistema Nacional NFS-e.",
        "Contrato:134; Anexo I!RN DPS_NFS-e 1.02!I158",
        {_EMISSAO: 400},
    ),
    (
        "E0015",
        "A data de competência informada na DPS não pode ser posterior à data de emissão "
        "(dhEmi) da DPS.",
        "Contrato:136; Anexo I!RN DPS_NFS-e 1.02!I164",
        {_EMISSAO: 400},
    ),
    (
        "E0112",
        "O prestador de serviço, quando emitente da DPS, não pode ser identificado pelo NIF.",
        "Contrato:138; Anexo I!RN DPS_NFS-e 1.02!I215",
        {_EMISSAO: 400},
    ),
    (
        "E0121",
        "O nome ou razão social do prestador não pode ser informado quando o emitente da "
        "DPS for o próprio prestador.",
        "Contrato:140; Anexo I!RN DPS_NFS-e 1.02!I225",
        {_EMISSAO: 400},
    ),
    (
        "E0128",
        "O endereço do prestador do serviço não deve ser informado na DPS quando o próprio "
        "prestador for o emitente da DPS.",
        "Contrato:142; Anexo I!RN DPS_NFS-e 1.02!I229",
        {_EMISSAO: 400},
    ),
    (
        "E0625",
        "Não é permitido informar alíquota quando não há indicação de retenção do ISSQN "
        "(tpRetISSQN = 1) para o prestador de serviço ME/EPP (opSimpNac = 3) na data de "
        "competência informada na DPS, com apuração do ISSQN pelo simples nacional "
        "(regApTribISSQN = 1), sem benefício municipal ou, se houver, seja diferente de "
        "isenção ou alíquota diferenciada, cujo município de incidência esteja Ativo no "
        "Sistema Nacional NFS-e.",
        "Contrato:144; Anexo I!RN DPS_NFS-e 1.02!I573",
        {_EMISSAO: 400},
    ),
    (
        "E0084",
        "CNPJ do emitente prestador não possui estabelecimento ou domicílio em um município "
        "correspondente ao município emissor, na data de competência informada na DPS, "
        "conforme cadastros CNPJ e CNC NFS-e.",
        "Contrato:146; Anexo I!RN DPS_NFS-e 1.02!I209",
        {_EMISSAO: 400},
    ),
    (
        "E0120",
        "IM do prestador não deve ser informado, pois não existem informações complementares "
        "registradas no CNC NFS-e do município emissor informado na DPS.",
        "Contrato:148; Anexo I!RN DPS_NFS-e 1.02!I223",
        {_EMISSAO: 400},
    ),
    (
        "E1289",
        "O produto do valor da base de cálculo pela alíquota aplicada, ambos informados na "
        "NFS-e compartilhada, não está de acordo com o resultado cálculado pelo sistema "
        "(vBC x pAliAplic).",
        "Contrato:150; Anexo I!RN DPS_NFS-e 1.02!I64",
        {_EMISSAO: 400},
    ),
    (
        "E9996",
        "Nesta versão da aplicação, não é permitida a emissão de NFS-e pelo tomador ou "
        "intermediário.",
        "Contrato:152; Anexo I 1.01!RN DPS_NFS-e!I157 (código ausente dos anexos 1.02)",
        {_EMISSAO: 400},
    ),
    (
        "E1831",
        "O pedido de registro de evento não pode ser validado pois a NFS-e indicada não "
        "existe no Ambiente de Dados Nacional NFS-e.",
        "Contrato:291; Anexo II!RN EVENTO_PED.REG.EVENTO!I31",
        {_EVENTO: 400},
    ),
    (
        "E0812",
        "O CNPJ do autor do pedido de registro de evento não corresponde à base do CNPJ "
        "informada no certificado digital da assinatura do pedido.",
        "Contrato:293; Anexo II!RN EVENTO_PED.REG.EVENTO!I27",
        {_EVENTO: 401},
    ),
    (
        "E0822",
        "O prazo para o cancelamento da NFS-e expirou, conforme parametrização do município "
        "emissor da NFS-e.",
        "Contrato:295; Anexo II!RN EVENTO_PED.REG.EVENTO!I33",
        {_EVENTO: 400},
    ),
    (
        "E0823",
        "Valor da NFS-e a ser cancelada acima do permitido, conforme parametrização do "
        "município emissor da NFS-e.",
        "Contrato:297; Anexo II!RN EVENTO_PED.REG.EVENTO!I34",
        {_EVENTO: 400},
    ),
    (
        "E2210",
        "Certificado de transmissão inválido.",
        "Contrato:537; SwaggerADN (tabela de erros)",
        {_ADN: 400},
    ),
    (
        "E2220",
        "Nenhum documento localizado - não existem documentos fiscais para o contribuinte "
        "a partir do NSU informado.",
        "Contrato:533; SwaggerADN (tabela de erros)",
        {_ADN: 404},
    ),
    (
        "E2230",
        "Nenhum documento localizado - não existe documento fiscal para o contribuinte com "
        "o NSU informado.",
        "Contrato:535; SwaggerADN (tabela de erros)",
        {_ADN: 404},
    ),
    (
        "E2240",
        "Nenhum documento localizado - não existem documentos fiscais para a chave de "
        "acesso informada.",
        "Contrato:602; SwaggerADN (tabela de erros)",
        {_ADN: 404},
    ),
    (
        "E2241",
        "Chave de acesso da NFS-e não referencia o contribuinte solicitante e por isso não "
        "pode ser compartilhada.",
        "Contrato:604; SwaggerADN (tabela de erros)",
        {_ADN: 404},
    ),
    (
        "E2243",
        "O CNPJ informado na consulta deve ter o mesmo CNPJ base do contribuinte solicitante.",
        "Contrato:539; SwaggerADN (tabela de erros)",
        {_ADN: 400},
    ),
    (
        "E2244",
        "Somente um dos campos cnpjConsulta ou cpfConsulta deve ser preenchido.",
        "Contrato:541; SwaggerADN (tabela de erros)",
        {_ADN: 400},
    ),
    (
        "E2245",
        "Não há procuração da inscrição {0} para a inscrição {1}.",
        "Contrato:543; SwaggerADN (tabela de erros)",
        {_ADN: 400},
    ),
    (
        "E2246",
        "O CNPJ informado na consulta é inválido (dígito verificador).",
        "Contrato:545; SwaggerADN (tabela de erros)",
        {_ADN: 400},
    ),
    (
        "E2247",
        "O CPF informado na consulta é inválido (dígito verificador).",
        "Contrato:547; SwaggerADN (tabela de erros)",
        {_ADN: 400},
    ),
    (
        "E999",
        "Falha não tratada. A descrição traz um identificador para acionamento do suporte.",
        "Contrato:549; SwaggerADN (tabela de erros)",
        {_ADN: _STATUS_INTERNO_ADN},
    ),
)


def _montar_catalogo(
    entradas: tuple[tuple[str, str, str, Mapping[ContextoErro, int]], ...],
) -> Mapping[str, ErroCatalogado]:
    montado: dict[str, ErroCatalogado] = {}
    for codigo, descricao, fonte, contextos in entradas:
        traducoes = {
            contexto: TraducaoErro(status, _FORMA_POR_CONTEXTO[contexto])
            for contexto, status in contextos.items()
        }
        montado[codigo] = ErroCatalogado(
            codigo=codigo,
            descricao=descricao,
            fonte=fonte,
            traducoes=MappingProxyType(traducoes),
        )
    return MappingProxyType(montado)


CATALOGO: Final[Mapping[str, ErroCatalogado]] = _montar_catalogo(_ENTRADAS)
CODIGOS_CONTRATO: Final[frozenset[str]] = frozenset(CATALOGO)


# -------------------------------------------------------------------------------- resposta


@dataclass(frozen=True)
class RespostaErro:
    """Pronta para `JSONResponse(status_code=status, content=corpo)` no router."""

    status: int
    corpo: Mapping[str, Any]


def formatar_instante(instante: datetime) -> str:
    """Como o contrato renderiza um instante: ISO-8601 com precisão de segundos.

    Única autoridade de formatação de tempo da borda — `dataHoraProcessamento`/
    `DataHoraProcessamento` e o `DataHoraGeracao` do lote do ADN saem iguais porque todos
    passam por aqui (a rendered string evita que o pydantic reformat em microsegundos).
    """
    return instante.isoformat(timespec="seconds")


@dataclass(frozen=True)
class BaseResposta:
    """O que o shell injeta na tradução: contexto da operação e campos fixos do corpo."""

    contexto: ContextoErro
    versao_aplicativo: str
    agora: datetime
    id_dps: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.contexto, ContextoErro):
            raise ValueError(f"contexto de erro desconhecido: {self.contexto!r}")
        if not self.versao_aplicativo.strip():
            raise ValueError("versao_aplicativo nao pode ser vazio")
        if self.agora.tzinfo is None or self.agora.tzinfo.utcoffset(self.agora) is None:
            raise ValueError(
                "agora precisa de fuso: o contrato declara date-time com offset"
            )

    def data_hora_processamento(self) -> str:
        return formatar_instante(self.agora)


@dataclass(frozen=True)
class _Mensagem:
    """Linha de `MensagemProcessamento` (Sefin) / `MensagemProcessamentoAdn` (ADN)."""

    codigo: str | None
    descricao: str
    complemento: str

    def em_camel(self) -> dict[str, Any]:
        corpo: dict[str, Any] = {
            "descricao": self.descricao,
            "complemento": self.complemento,
        }
        if self.codigo is not None:
            return {"codigo": self.codigo, **corpo}
        return corpo

    def em_pascal(self) -> dict[str, Any]:
        return {
            "Codigo": self.codigo,
            "Descricao": self.descricao,
            "Complemento": self.complemento,
        }


def cabecalho_sefin(base: BaseResposta) -> dict[str, Any]:
    """As três chaves fixas de todo corpo Sefin (Contrato:906,942,970,999,1026,1060)."""
    return {
        "tipoAmbiente": _TIPO_AMBIENTE_SEFIN,
        "versaoAplicativo": base.versao_aplicativo,
        "dataHoraProcessamento": base.data_hora_processamento(),
    }


def cabecalho_adn(base: BaseResposta) -> dict[str, Any]:
    """As três chaves fixas de todo corpo do ADN, em `PascalCase` (Contrato:1171,1557)."""
    return {
        "TipoAmbiente": _TIPO_AMBIENTE_ADN,
        "VersaoAplicativo": base.versao_aplicativo,
        "DataHoraProcessamento": base.data_hora_processamento(),
    }


def _corpo_erros(
    base: BaseResposta, status: int, mensagens: tuple[_Mensagem, ...]
) -> dict[str, Any]:
    """`NFSePostResponseErro` (Contrato:942): erros em lista, `idDPS` quando conhecido."""
    corpo = cabecalho_sefin(base)
    if base.id_dps:
        corpo["idDPS"] = base.id_dps
    corpo["erros"] = [mensagem.em_camel() for mensagem in mensagens]
    return corpo


def _corpo_erro(
    base: BaseResposta, status: int, mensagens: tuple[_Mensagem, ...]
) -> dict[str, Any]:
    """`ResponseErro` (Contrato:1026): um único erro, como objeto."""
    corpo = cabecalho_sefin(base)
    corpo["erro"] = mensagens[0].em_camel()
    return corpo


def _corpo_lote(
    base: BaseResposta, status: int, mensagens: tuple[_Mensagem, ...]
) -> dict[str, Any]:
    """`LoteDistribuicaoNSUResponseConsulta` (Contrato:1557) em rejeição ou lote vazio."""
    return {
        "TipoConsulta": _TIPO_CONSULTA_PADRAO_ADN,
        "StatusProcessamento": _STATUS_PROCESSAMENTO_ADN[status],
        "Alertas": [],
        "Erros": [mensagem.em_pascal() for mensagem in mensagens],
        **cabecalho_adn(base),
    }


_CONSTRUTORES: Final[Mapping[FormaCorpo, Any]] = MappingProxyType(
    {
        FormaCorpo.SEFIN_ERROS: _corpo_erros,
        FormaCorpo.SEFIN_ERRO: _corpo_erro,
        FormaCorpo.ADN_LOTE: _corpo_lote,
    }
)


# ------------------------------------------------------------------------------ tradução


def traduzir_erro(erro: BaseException, base: BaseResposta) -> RespostaErro:
    """Traduzir exceção de domínio na resposta do contrato (único ponto que o faz).

    O core só carrega o `codigo`: a `descricao` é o texto oficial do catálogo e o texto
    levantado pelo core vai em `complemento`. Código fora dos 39 — ou num contexto em que o
    contrato não o declara — não é remapeado: 500 na Sefin preservando o código original
    (Contrato:98) e `E999` no ADN, o código oficial de falha não tratada.
    """
    codigo = getattr(erro, "codigo", None)
    entrada = CATALOGO.get(codigo) if isinstance(codigo, str) else None
    if entrada is None:
        return _resposta_interna(
            erro, codigo if isinstance(codigo, str) else None, base
        )
    traducao = entrada.traducao_do(base.contexto)
    if traducao is None:
        return _resposta_interna(erro, entrada.codigo, base)
    mensagem = _Mensagem(entrada.codigo, entrada.descricao, str(erro))
    corpo = _CONSTRUTORES[traducao.forma](base, traducao.status, (mensagem,))
    return RespostaErro(status=traducao.status, corpo=corpo)


def _resposta_interna(
    erro: BaseException, codigo: str | None, base: BaseResposta
) -> RespostaErro:
    """Sem tradução declarada: 500 na Sefin preservando o código; `E999` no ADN."""
    descricao = str(erro) or type(erro).__name__
    forma = _FORMA_POR_CONTEXTO[base.contexto]
    if base.contexto is ContextoErro.ADN:
        nao_tratado = CATALOGO[_CODIGO_NAO_TRATADO_ADN]
        mensagem = _Mensagem(nao_tratado.codigo, nao_tratado.descricao, descricao)
        corpo = _CONSTRUTORES[forma](base, _STATUS_INTERNO_ADN, (mensagem,))
        return RespostaErro(status=_STATUS_INTERNO_ADN, corpo=corpo)
    mensagem = _Mensagem(codigo, descricao, type(erro).__name__)
    corpo = _CONSTRUTORES[forma](base, _STATUS_INTERNO_SEFIN, (mensagem,))
    return RespostaErro(status=_STATUS_INTERNO_SEFIN, corpo=corpo)


# ------------------------------------------------- status do contrato sem código E####


class MotivoSemCodigo(enum.StrEnum):
    """Situações cujo status o contrato declara sem nenhum código `E####`."""

    CHAVE_FORA_DO_PADRAO = "chave_fora_do_padrao"
    CERTIFICADO_AUSENTE = "certificado_ausente"
    CONSULTA_NAO_PERMITIDA = "consulta_nao_permitida"
    CHAVE_NAO_ENCONTRADA = "chave_nao_encontrada"
    ID_DPS_INVALIDO = "id_dps_invalido"
    DPS_NAO_GERADA = "dps_nao_gerada"
    DPS_NAO_ENCONTRADO = "dps_nao_encontrado"
    SEM_PERMISSAO_EVENTOS = "sem_permissao_eventos"
    EVENTO_NAO_ENCONTRADO = "evento_nao_encontrado"
    REGRA_DE_NEGOCIO_EVENTO = "regra_de_negocio_evento"
    EMISSAO_INVALIDA = "emissao_invalida"
    EVENTO_POST_INVALIDO = "evento_post_invalido"
    LEIAUTE_NAO_SUPORTADO = "leiaute_nao_suportado"


@dataclass(frozen=True)
class SituacaoSemCodigo:
    """Status + texto oficial de uma resposta que não tem código no contrato."""

    status: int
    descricao: str
    fonte: str


# Textos oficiais de `docs/official/swagger/sefin-nacional.json` (por operationId).
SEM_CODIGO: Final[Mapping[MotivoSemCodigo, SituacaoSemCodigo]] = MappingProxyType(
    {
        MotivoSemCodigo.CHAVE_FORA_DO_PADRAO: SituacaoSemCodigo(
            400,
            "A chave de acesso consultada deve conter 50 números.",
            "SwaggerSefin:NFSe_Get",
        ),
        MotivoSemCodigo.CERTIFICADO_AUSENTE: SituacaoSemCodigo(
            401,
            "Não foi possível obter o certificado de cliente.",
            "SwaggerSefin:NFSe_Get",
        ),
        MotivoSemCodigo.CONSULTA_NAO_PERMITIDA: SituacaoSemCodigo(
            403,
            "Consulta desta NFS-e não é permitida para este usuário.",
            "SwaggerSefin:NFSe_Get",
        ),
        MotivoSemCodigo.CHAVE_NAO_ENCONTRADA: SituacaoSemCodigo(
            404, "Chave de acesso não encontrada.", "SwaggerSefin:NFSe_Get"
        ),
        MotivoSemCodigo.ID_DPS_INVALIDO: SituacaoSemCodigo(
            400, "Identificador de DPS inválido", "SwaggerSefin:Dps_Get"
        ),
        MotivoSemCodigo.DPS_NAO_GERADA: SituacaoSemCodigo(
            404,
            "Não foi gerada uma NFS-e com o identificador de DPS informado",
            "SwaggerSefin:Dps_Get",
        ),
        MotivoSemCodigo.DPS_NAO_ENCONTRADO: SituacaoSemCodigo(
            404, "Identificador do DPS não encontrado", "SwaggerSefin:Dps_Head"
        ),
        MotivoSemCodigo.SEM_PERMISSAO_EVENTOS: SituacaoSemCodigo(
            401,
            "Usuário não tem permissão para acessar os eventos",
            "SwaggerSefin:Eventos_Get",
        ),
        MotivoSemCodigo.EVENTO_NAO_ENCONTRADO: SituacaoSemCodigo(
            404, "Nenhum evento encontrado para a NFS-e", "SwaggerSefin:Eventos_Get"
        ),
        MotivoSemCodigo.REGRA_DE_NEGOCIO_EVENTO: SituacaoSemCodigo(
            422,
            "A requisição violou alguma regra de negócio",
            "SwaggerSefin:Eventos_Get",
        ),
        MotivoSemCodigo.EMISSAO_INVALIDA: SituacaoSemCodigo(
            400, "Não foi possível criar a NFS-e", "SwaggerSefin:NFSe_Post"
        ),
        MotivoSemCodigo.EVENTO_POST_INVALIDO: SituacaoSemCodigo(
            400,
            "Não foi possível registrar o pedido de evento de NFS-e por violar alguma "
            "regra de negócio",
            "SwaggerSefin:Eventos_Post",
        ),
        MotivoSemCodigo.LEIAUTE_NAO_SUPORTADO: SituacaoSemCodigo(
            400, "Não foi possível criar a NFS-e", "SwaggerSefin:NFSe_Post"
        ),
    }
)


def resposta_sem_codigo(
    erro: BaseException | None, motivo: MotivoSemCodigo, base: BaseResposta
) -> RespostaErro:
    """Resposta de um status que o contrato declara sem código `E####`.

    O texto é o oficial do swagger Sefin e **nenhum código é forjado** (a chave `codigo` é
    omitida, o que o schema permite). O detalhe levantado pelo core, se houver, vai em
    `complemento`. O ADN não tem status sem código: ali tudo passa por `traduzir_erro`.
    """
    if base.contexto is ContextoErro.ADN:
        raise ValueError("ADN nao tem status sem codigo E####: use traduzir_erro")
    situacao = SEM_CODIGO[motivo]
    if situacao.status not in _STATUS_DECLARADOS[base.contexto]:
        raise ValueError(
            f"status {situacao.status} de {motivo} nao declarado para {base.contexto}"
        )
    complemento = str(erro) if erro is not None else ""
    mensagem = _Mensagem(None, situacao.descricao, complemento)
    forma = _FORMA_POR_CONTEXTO[base.contexto]
    corpo = _CONSTRUTORES[forma](base, situacao.status, (mensagem,))
    return RespostaErro(status=situacao.status, corpo=corpo)
