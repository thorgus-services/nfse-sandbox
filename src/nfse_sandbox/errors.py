"""Catálogo `E####` do contrato e tradutor único de exceção de domínio → resposta.

Fontes:
- `docs/nfse-nacional-simulador.openapi.yaml` — os 39 códigos dos blocos
  `x-simulador-erros` (`emitir_nfse` Contrato:105–153, `registrar_evento` 291–300,
  `distribuir_dfe_por_nsu` 533–550, `distribuir_eventos_por_chave` 602–605) e os shapes
  de corpo `NFSePostResponseErro` (942), `ResponseErro` (1026) e
  `LoteDistribuicaoNSUResponseConsulta` (1557).
- `docs/official/swagger/adn-contribuinte.json` — `info.description`: a tabela oficial de
  mensagens da distribuição (`E22xx`/`E999` com HTTP e descrição). Como o contrato do
  simulador só traz paráfrase desses códigos, neles a `descricao` é o texto oficial.
- `docs/official/anexos-layout/1.02/anexo_i-*.xlsx` — coordenadas verificadas da regra
  (`RN_RECEP_DPS`/`RN DPS_NFS-e 1.02`, coluna do código).

Regra de origem da `descricao`: Sefin = texto do contrato (`Contrato:<linha>`); ADN = texto
do swagger oficial, com a linha do contrato citada junto.

Módulo-raiz da borda: importado apenas por `api/` (nunca por `core/`). Não conhece FastAPI
nem pydantic, não lê relógio nem ambiente — o instante e a versão do aplicativo entram em
`BaseResposta` — e não contém regra de negócio: é tabela de tradução e montagem de corpo.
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

# Sem par declarado no contexto, o contrato classifica o código como rejeição (400).
_STATUS_PADRAO: Final[Mapping[ContextoErro, int]] = MappingProxyType(
    dict.fromkeys(ContextoErro, 400)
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

# Fallback de código fora dos 39: nunca remapeado — vira erro interno do ambiente.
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
    """Código do contrato: descrição, fonte citada e tradução por contexto."""

    codigo: str
    descricao: str
    fonte: str
    traducoes: Mapping[ContextoErro, TraducaoErro]

    def __post_init__(self) -> None:
        if not _PADRAO_CODIGO.fullmatch(self.codigo):
            raise ValueError(f"codigo fora do padrao E#### do contrato: {self.codigo!r}")
        if not self.descricao.strip():
            raise ValueError("descricao do catalogo nao pode ser vazia")
        if not self.fonte.strip():
            raise ValueError("fonte da descricao nao pode ser vazia")
        if not self.traducoes:
            raise ValueError(f"codigo {self.codigo} sem nenhum contexto traduzido")
        for contexto, traducao in self.traducoes.items():
            esperada = _FORMA_POR_CONTEXTO[contexto]
            if traducao.forma is not esperada:
                raise ValueError(
                    f"{self.codigo}/{contexto}: forma {traducao.forma} espera {esperada}"
                )

    def traducao_do(self, contexto: ContextoErro) -> TraducaoErro:
        """Par declarado para o contexto, ou o padrão de rejeição dele."""
        return self.traducoes.get(contexto) or _TRADUCAO_PADRAO[contexto]


_TRADUCAO_PADRAO: Final[Mapping[ContextoErro, TraducaoErro]] = MappingProxyType(
    {
        contexto: TraducaoErro(_STATUS_PADRAO[contexto], _FORMA_POR_CONTEXTO[contexto])
        for contexto in ContextoErro
    }
)

# --------------------------------------------------------------------------------- catálogo

_EMISSAO = ContextoErro.EMISSAO
_CONSULTA = ContextoErro.CONSULTA
_EVENTO = ContextoErro.EVENTO
_ADN = ContextoErro.ADN

# (codigo, descricao, fonte, contextos -> status) — os 39 códigos, na ordem do contrato.
_ENTRADAS: Final[tuple[tuple[str, str, str, Mapping[ContextoErro, int]], ...]] = (
    (
        "E1209",
        "Certificado sem CNPJ/CPF na extensão OID 2.16.76.1.3.3 "
        "(única verificação de certificado mantida).",
        "Contrato:105; Anexo I!RN_RECEP_DPS!F9",
        {_EMISSAO: 403, _CONSULTA: 401, _EVENTO: 401},
    ),
    (
        "E1225",
        "Falha ao descompactar gzip/base64.",
        "Contrato:108",
        {_EMISSAO: 400},
    ),
    (
        "E1226",
        "XML malformado.",
        "Contrato:110",
        {_EMISSAO: 400},
    ),
    (
        "E1228",
        "Uso de prefixo de namespace no XML.",
        "Contrato:112",
        {_EMISSAO: 400},
    ),
    (
        "E1229",
        "XML não está em UTF-8.",
        "Contrato:114",
        {_EMISSAO: 400},
    ),
    (
        "E1235",
        "XML inválido contra o XSD (DPS_v1.01, pacote NT 009).",
        "Contrato:116",
        {_EMISSAO: 400},
    ),
    (
        "E0714",
        "Assinatura XML inválida (integridade, Reference, digest).",
        "Contrato:118,299",
        {_EMISSAO: 400, _EVENTO: 400},
    ),
    (
        "E0717",
        "Assinatura ausente (configurável: o Emissor Web envia DPS sem assinatura).",
        "Contrato:120",
        {_EMISSAO: 400},
    ),
    (
        "E0718",
        "Assinante diferente do emitente.",
        "Contrato:122",
        {_EMISSAO: 400},
    ),
    (
        "E0004",
        "Id da DPS fora do formato (DPS + 42 posições no leiaute informado).",
        "Contrato:124; Anexo I!RN DPS_NFS-e 1.02!H156",
        {_EMISSAO: 400},
    ),
    (
        "E1263",
        "Identificador (Id/chave) diverge da concatenação, inclusive DV.",
        "Contrato:126; Anexo I!RN DPS_NFS-e 1.02!H7",
        {_EMISSAO: 400},
    ),
    (
        "E0042",
        "Chave substituída (subst) com DV inválido.",
        "Contrato:128; Anexo I!RN DPS_NFS-e 1.02!H183",
        {_EMISSAO: 400},
    ),
    (
        "E0014",
        "Já existe NFS-e para município/emitente/série/número da DPS.",
        "Contrato:130; Anexo I!RN DPS_NFS-e 1.02!H162",
        {_EMISSAO: 400},
    ),
    (
        "E0006",
        "tpAmb diferente do ambiente do simulador.",
        "Contrato:132; Anexo I!RN DPS_NFS-e 1.02!H157",
        {_EMISSAO: 400},
    ),
    (
        "E0008",
        "dhEmi posterior ao momento do processamento.",
        "Contrato:134",
        {_EMISSAO: 400},
    ),
    (
        "E0015",
        "Data de competência posterior à data de emissão.",
        "Contrato:136",
        {_EMISSAO: 400},
    ),
    (
        "E0112",
        "tpEmit=1 com dados de endereço/NIF do prestador.",
        "Contrato:138",
        {_EMISSAO: 400},
    ),
    (
        "E0121",
        "tpEmit=1 com nome do prestador informado.",
        "Contrato:140",
        {_EMISSAO: 400},
    ),
    (
        "E0128",
        "tpEmit=1 com endereço do prestador informado.",
        "Contrato:142",
        {_EMISSAO: 400},
    ),
    (
        "E0625",
        "Alíquota informada para prestador ME/EPP optante do Simples sem retenção.",
        "Contrato:144",
        {_EMISSAO: 400},
    ),
    (
        "E0084",
        "Emitente não encontrado no CNC do município (cenário configurável).",
        "Contrato:146",
        {_EMISSAO: 400},
    ),
    (
        "E0120",
        "Emitente com cadastro municipal incompatível (cenário configurável).",
        "Contrato:148",
        {_EMISSAO: 400},
    ),
    (
        "E1289",
        "vISSQN diferente de vBC x alíquota.",
        "Contrato:150; Anexo I!RN DPS_NFS-e 1.02!H64",
        {_EMISSAO: 400},
    ),
    (
        "E9996",
        "tpEmit 2 ou 3 (emissão por tomador/intermediário) não suportada neste emissor.",
        "Contrato:152",
        {_EMISSAO: 400},
    ),
    (
        "E1831",
        "NFS-e vinculada não existe.",
        "Contrato:291",
        {_EVENTO: 400},
    ),
    (
        "E0812",
        "CNPJAutor/CPFAutor diferente do titular do certificado.",
        "Contrato:293",
        {_EVENTO: 401},
    ),
    (
        "E0822",
        "Prazo de cancelamento excedido (parametrização do município).",
        "Contrato:295",
        {_EVENTO: 400},
    ),
    (
        "E0823",
        "Valor acima do limite para cancelamento (parametrização do município).",
        "Contrato:297",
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
        "Nenhum documento localizado - não existem documentos fiscais para o "
        "contribuinte a partir do NSU informado.",
        "Contrato:533; SwaggerADN (tabela de erros)",
        {_ADN: 404},
    ),
    (
        "E2230",
        "Nenhum documento localizado - não existe documento fiscal para o "
        "contribuinte com o NSU informado.",
        "Contrato:535; SwaggerADN (tabela de erros)",
        {_ADN: 404},
    ),
    (
        "E2240",
        "Nenhum documento localizado - não existem documentos fiscais para a "
        "chave de acesso informada.",
        "Contrato:602; SwaggerADN (tabela de erros)",
        {_ADN: 404},
    ),
    (
        "E2241",
        "Chave de acesso da NFS-e não referencia o contribuinte solicitante "
        "e por isso não pode ser compartilhada.",
        "Contrato:604; SwaggerADN (tabela de erros)",
        {_ADN: 404},
    ),
    (
        "E2243",
        "O CNPJ informado na consulta deve ter o mesmo CNPJ base do contribuinte "
        "solicitante.",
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
            raise ValueError("agora precisa de fuso: o contrato declara date-time com offset")

    def data_hora_processamento(self) -> str:
        return self.agora.isoformat(timespec="seconds")


@dataclass(frozen=True)
class _Mensagem:
    """Linha de `MensagemProcessamento` (Sefin) / `MensagemProcessamentoAdn` (ADN)."""

    codigo: str | None
    descricao: str
    complemento: str

    def em_camel(self) -> dict[str, Any]:
        corpo: dict[str, Any] = {"descricao": self.descricao, "complemento": self.complemento}
        if self.codigo is not None:
            return {"codigo": self.codigo, **corpo}
        return corpo

    def em_pascal(self) -> dict[str, Any]:
        return {
            "Codigo": self.codigo,
            "Descricao": self.descricao,
            "Complemento": self.complemento,
        }


def _cabecalho_sefin(base: BaseResposta) -> dict[str, Any]:
    return {
        "tipoAmbiente": _TIPO_AMBIENTE_SEFIN,
        "versaoAplicativo": base.versao_aplicativo,
        "dataHoraProcessamento": base.data_hora_processamento(),
    }


def _corpo_erros(
    base: BaseResposta, status: int, mensagens: tuple[_Mensagem, ...]
) -> dict[str, Any]:
    """`NFSePostResponseErro` (Contrato:942): erros em lista, `idDPS` quando conhecido."""
    corpo = _cabecalho_sefin(base)
    if base.id_dps:
        corpo["idDPS"] = base.id_dps
    corpo["erros"] = [mensagem.em_camel() for mensagem in mensagens]
    return corpo


def _corpo_erro(
    base: BaseResposta, status: int, mensagens: tuple[_Mensagem, ...]
) -> dict[str, Any]:
    """`ResponseErro` (Contrato:1026): um único erro, como objeto."""
    corpo = _cabecalho_sefin(base)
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
        "TipoAmbiente": _TIPO_AMBIENTE_ADN,
        "VersaoAplicativo": base.versao_aplicativo,
        "DataHoraProcessamento": base.data_hora_processamento(),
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

    O core só carrega o `codigo`: a `descricao` vem do catálogo e o texto levantado pelo
    core vai em `complemento`. Código fora dos 39 não é remapeado — a Sefin responde 500
    (Contrato:98) preservando o código original, e o ADN usa o `E999` oficial de falha não
    tratada.
    """
    codigo = getattr(erro, "codigo", None)
    entrada = CATALOGO.get(codigo) if isinstance(codigo, str) else None
    if entrada is None:
        return _resposta_interna(erro, codigo if isinstance(codigo, str) else None, base)
    traducao = entrada.traducao_do(base.contexto)
    mensagem = _Mensagem(entrada.codigo, entrada.descricao, str(erro))
    corpo = _CONSTRUTORES[traducao.forma](base, traducao.status, (mensagem,))
    return RespostaErro(status=traducao.status, corpo=corpo)


def _resposta_interna(
    erro: BaseException, codigo: str | None, base: BaseResposta
) -> RespostaErro:
    """Sem catálogo: 500 na Sefin preservando o código; `E999` no ADN."""
    descricao = str(erro) or type(erro).__name__
    if base.contexto is ContextoErro.ADN:
        nao_tratado = CATALOGO[_CODIGO_NAO_TRATADO_ADN]
        mensagem = _Mensagem(nao_tratado.codigo, nao_tratado.descricao, descricao)
        corpo = _CONSTRUTORES[FormaCorpo.ADN_LOTE](base, _STATUS_INTERNO_ADN, (mensagem,))
        return RespostaErro(status=_STATUS_INTERNO_ADN, corpo=corpo)
    traducao = _TRADUCAO_PADRAO[base.contexto]
    mensagem = _Mensagem(codigo, descricao, type(erro).__name__)
    corpo = _CONSTRUTORES[traducao.forma](base, _STATUS_INTERNO_SEFIN, (mensagem,))
    return RespostaErro(status=_STATUS_INTERNO_SEFIN, corpo=corpo)
