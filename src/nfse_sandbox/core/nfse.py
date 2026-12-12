"""Builder da NFS-e (leiautes 1.01/1.00 e 1.02) a partir da DPS — stdlib puro, sem assinar.

O módulo monta o documento ``NFSe`` (``infNFSe`` + a DPS recebida embutida) que
``core/use_cases.py`` assina em seguida com o adaptador injetado: aqui não entram ``signxml`` nem
``lxml`` — a saída é texto determinístico e bem-formado.

Fontes do leiaute (``docs/official/xsd/1.01/``):

========================  ==========================================================
Coisa                     Onde
========================  ==========================================================
Raiz ``NFSe/@versao``     ``NFSe_v1.01.xsd``:10 + ``TVerNFSe`` (``tiposSimples``:3)
Sequência de ``infNFSe``  ``tiposComplexos_v1.01.xsd`` ``TCNFSe``:6, ``TCInfNFSe``:14
Formação do ``@Id``       ``tiposSimples_v1.01.xsd`` ``TSIdNFSe``:31–43; notas §3.1
``emit`` / ``valores``    ``tiposComplexos_v1.01.xsd`` ``TCEmitente``:160, ``TCValoresNFSe``:219
Enums de saída            ``TStat``:1292, ``TSAmbGeradorNFSe``:71, ``TSTipoEmissao``,
                          ``TSProcEmissao``, ``TBMISSQN``:1274, ``TSNNFSe``:1320, ``TSNDFSe``:1330
Padrões numéricos e data  ``TSDec15V2``:1432, ``TSDec1V2``:1441, ``TSDateTimeUTC``:140
========================  ==========================================================

O caminho 1.02 segue o pacote ``docs/official/xsd/1.02/``: ``TCInfNFSe`` ganha
``verCalcIBSCBS`` (após ``ambGer``) e ``emitRepres`` (entre ``emit`` e ``valores`` —
``tiposComplexos_v1.02.xsd``:82,137), e ``TCValoresNFSe`` troca o ``vCalcDR`` por
``vCalcAjusteBCISSQN`` (``tiposComplexos_v1.02.xsd``:253), lido de ``valores/vAjusteBC``
(``TCInfoAjusteBC``:1918).

Fórmulas de ``infNFSe/valores`` (anotações de ``TCValoresNFSe`` no mesmo XSD):

- ``vBC = vServ − descIncond − (vDR|vCalcDR) − (vRedBCBM|vCalcBM)`` no 1.01; no 1.02 o par
  de dedução dá lugar a ``(vAjusteBCISSQN|vCalcAjusteBCISSQN)``
- ``vISSQN = vBC × pAliqAplic / 100`` — meio para cima em 2 casas, a mesma convenção de
  ``rules.ValoresIssqn.conferir_proporcao``, que é quem confere o ``E1289`` no documento gerado.
- ``vTotalRet = Σ(vRetCP + vRetIRRF + vRetCSLL) + vISSQN`` quando o ISSQN é retido.
- ``vLiq = vServ − descCond − descIncond − retidos``

Decisões de simulação (onde a norma não fixa, o código decide e registra onde decidiu):

- **``@versao`` tem uma única fonte: a DPS.** O builder não recebe versão à parte — herda o
  literal (``1.00``→``1.00``, ``1.01``→``1.01``, ``1.02``→``1.02``) e seleciona pela versão o
  leiaute da chave e o ramo de ``valores`` (design 006 AD-1/AD-5). Versão desconhecida levanta
  :class:`LeiauteEmissaoNaoSuportado` **sem rebaixar**: o contrato não tem ``E####`` para isso,
  a exceção é deliberadamente **sem** ``codigo`` e a borda devolve a mensagem descritiva.
- **O que entra pelo ``chave`` do plano é o corpo, não a chave pronta.** As 49 posições sem o
  literal ``NFS`` e sem o DV vêm de quem aloca o ``nNFSe`` e sorteia o ``Cód.Num.`` (módulo puro
  não usa aleatoriedade); o DV é calculado aqui, reusando
  :meth:`nfse_sandbox.core.ids.Chave.build`.
- **O ``@Id`` é a autoridade do documento.** ``nNFSe``, ``ambGer`` e o ``cMun`` do endereço do
  emitente saem do corpo da chave, e o corpo é conferido contra a DPS (município, tipo e valor da
  inscrição, AnoMes) — a invariante que o Anexo I cobra como ``E1263`` (``RN DPS_NFS-e``!D7/H7).
  Divergência é bug de quem compôs o corpo: :class:`ChaveDivergenteDaDps`, sem código forjado.
- **``emit/xNome`` e ``emit/enderNac`` não vêm da DPS.** ``TCInfDPS``:744 restringe ``prest`` (o
  endereço é o ``E0128``, o nome é o ``E0121``), mas o ``TCEmitente`` da NFS-e os exige: chegam em
  :class:`InfosEmissao`, resolvidos do cadastro municipal pelo use case.
- **A DPS é embutida como recebida.** ``xml.etree`` regravaria prefixos e ordem de atributos, o
  que quebraria a ``ds:Signature`` do cliente sobre ``infDPS``; o texto original é inserido
  literal, só sem a declaração ``<?xml …?>`` (que não pode aparecer dentro de outro documento).
- **A saída não tem declaração ``<?xml>``.** ``signature.assinar`` recebe ``str`` e o ``lxml``
  recusa ``str`` com declaração de encoding («Unicode strings with encoding declaration are not
  supported»); como a assinatura é o passo seguinte do fluxo (design 005 §2.2) e a serialização do
  assinador também é declaration-free, o builder produz ``<NFSe …>`` direto.
- ``pAliqAplic`` é a alíquota **parametrizada pelo município**, não o ``pAliq`` declarado na DPS
  (é a divergência que o ``E0625`` vigia); ``aliquota_aplicada=None`` omite o trio
  ``vBC``/``pAliqAplic``/``vISSQN`` — sem ele o ``E1289`` não é avaliável.
- ``tpBM`` vem de ``tipo_beneficio`` (parametrização); ausente, é derivado da forma do ``BM`` da
  DPS (``pRedBCBM``→2 redução de BC em %, ``vRedBCBM``→3 redução em R$).
- ``AnoMes`` é ``AAMM`` da **emissão**: os 4 dígitos ``2612`` do crítico de
  ``docs/notas-implementacao.md`` §7.1 (emissão em 02/12/2026, competência 30/11/2026) só
  decompõem nessa ordem.
- ``valores`` 1.02: ``vCalcAjusteBCISSQN`` substitui ``vCalcDR`` e lê ``vAjusteBC`` (direto,
  percentual sobre ``vServ`` ou soma de ``documentos/docAjusteBC/vAjusteAplic``); a aritmética
  do ISSQN é a mesma do 1.01 (design 006 AD-5).
- O grupo ``IBSCBS`` da NFS-e e o ``verCalcIBSCBS`` da calculadora nacional não são gerados
  (RTC/IBS-CBS é roadmap — ``docs/baseline.md`` §6.4, design 006 AD-4); ``verCalcIBSCBS`` e
  ``emitRepres`` só saem quando :class:`InfosEmissao` os carrega.
- ``processado_em`` é formatado com fuso numérico de hora inteira (``TSDateTimeUTC`` não aceita
  ``Z``) e sem fração de segundo.

Atenção a quem chama: :meth:`nfse_sandbox.core.ids.Chave.build` levanta
:class:`~nfse_sandbox.core.ids.LacunaDvNaoDocumentada` nos corpos cujo resto do módulo 11 é 0, 1
ou 10 (~3 em cada 11). Quem compõe o ``Cód.Num.`` precisa escolher um corpo com DV documentado,
ou a emissão falha de jeito não determinístico.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ElementTree
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Final
from xml.sax.saxutils import escape

from nfse_sandbox.core.ids import Chave, Leiaute

_NAMESPACE: Final = "http://www.sped.fazenda.gov.br/nfse"
_VERSOES_DE_EMISSAO: Final = frozenset({"1.00", "1.01", "1.02"})
_LEIAUTE_DE_EMISSAO_POR_VERSAO: Final = {
    "1.00": Leiaute.V1_01,
    "1.01": Leiaute.V1_01,
    "1.02": Leiaute.V1_02,
}
_AMBIENTE_SEFIN: Final = "2"
_TIPO_INSCRICAO: Final = {"CNPJ": "2", "CPF": "1"}
_TIPO_BENEFICIO_POR_CAMPO: Final = {"pRedBCBM": "2", "vRedBCBM": "3"}
_ISSQN_RETIDO: Final = frozenset({"2", "3"})
_RETENCOES_FERAIS: Final = ("vRetCP", "vRetIRRF", "vRetCSLL")
_ESTATUTOS: Final = frozenset({"100", "102", "103", "107"})
_TIPOS_EMISSAO: Final = frozenset({"1", "2"})
_PROCESSOS_EMISSAO: Final = frozenset({"1", "2", "3"})
_TIPOS_BENEFICIO: Final = frozenset({"1", "2", "3", "4"})
_INDICADORES_REPRESENTACAO: Final = frozenset({"1", "2", "3"})
_LARGURA_MUNICIPIO: Final = 7
_LARGURA_INSCRICAO: Final = 14
_LARGURA_CEP: Final = 8
_LARGURA_UF: Final = 2
_LARGURA_CPF: Final = 11
_ALFABETO_CNPJ: Final = frozenset("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ")
_LARGURA_MAXIMA_SEQUENCIAL: Final = 13
_ZERO: Final = Decimal(0)
_CENTAVO: Final = Decimal("0.01")
_CEM: Final = Decimal(100)
_LIMITE_MONETARIO: Final = Decimal(10) ** 15
_LIMITE_ALIQUOTA: Final = Decimal(10)

# Posições dentro das 49 do corpo (``TSIdNFSe``: Cód.Mun.(7) Amb.(1) Tp.Inscr.(1) Inscrição(14)
# No.NFS-e(13) AnoMes(4) Cód.Num.(9)).
_CORPO_MUNICIPIO: Final = slice(0, 7)
_CORPO_AMBIENTE: Final = 7
_CORPO_TIPO_INSCRICAO: Final = 8
_CORPO_INSCRICAO: Final = slice(9, 23)
_CORPO_NUMERO_NFSE: Final = slice(23, 36)
_CORPO_ANO_MES: Final = slice(36, 40)

_DECLARACAO_XML: Final = re.compile(r"^\s*<\?xml[^?]*\?>\s*")


# --------------------------------------------------------------------------- exceções
# Nenhuma carrega ``codigo``: a DPS já passou por ``codec``/``xsd``/``rules`` antes deste módulo,
# então alcançar uma destas é inconsistência interna — nunca se forja um ``E####`` na saída.


class LeiauteEmissaoNaoSuportado(ValueError):
    """O ``@versao`` da DPS não é um leiaute que o simulador emite (desconhecido)."""

    def __init__(self, versao: str) -> None:
        self.versao = versao
        super().__init__(
            "emissão de NFS-e não suportada para DPS com @versao="
            f"{versao!r} (leiautes emitidos: {'/'.join(sorted(_VERSOES_DE_EMISSAO))})"
        )


class DpsInaptaParaEmissao(ValueError):
    """A DPS não carrega o que o leiaute da NFS-e exige (raiz, grupo ou identificação)."""

    def __init__(self, motivo: str) -> None:
        self.motivo = motivo
        super().__init__(f"DPS sem o que o leiaute da NFS-e exige: {motivo}")


class ChaveDivergenteDaDps(ValueError):
    """Corpo da chave ≠ concatenação dos campos da DPS — a invariante cobrada pelo ``E1263``."""

    def __init__(self, campo: str) -> None:
        self.campo = campo
        super().__init__(f"corpo da chave divergente da DPS em {campo}")


class SaidaForaDoLeiaute(ValueError):
    """Valor calculado fora do pattern do XSD (negativo, acima do máximo, alíquota ≥ 10)."""

    def __init__(self, campo: str, valor: Decimal) -> None:
        self.campo = campo
        self.valor = valor
        super().__init__(f"{campo}={valor} não cabe no leiaute da NFS-e")


# ------------------------------------------------------------------------ validadores
def _exigir_texto(valor: str, campo: str) -> None:
    if not isinstance(valor, str) or not valor.strip():
        raise ValueError(f"{campo} deve ser texto não vazio")


def _exigir_enumeracao(
    valor: str | None, permitidos: frozenset[str], campo: str
) -> None:
    if valor is not None and valor not in permitidos:
        raise ValueError(
            f"{campo} deve ser um de {sorted(permitidos)}, recebido {valor!r}"
        )


def _exigir_digitos(valor: str, largura: int, campo: str) -> None:
    if len(valor) != largura or not valor.isdigit():
        raise ValueError(f"{campo} deve ter {largura} posições numéricas")


def _exigir_cnpj(valor: str, campo: str = "cnpj") -> None:
    """``TSCNPJ`` 1.02: 14 posições ``[0-9A-Z]`` (aceita o CNPJ alfanumérico tipo C)."""
    if (
        not isinstance(valor, str)
        or len(valor) != _LARGURA_INSCRICAO
        or not all(caractere in _ALFABETO_CNPJ for caractere in valor)
    ):
        raise ValueError(f"{campo} deve ter {_LARGURA_INSCRICAO} posições [0-9A-Z]")


def _exigir_cpf(valor: str, campo: str = "cpf") -> None:
    """``TSCPF``: 11 posições numéricas."""
    if not isinstance(valor, str) or len(valor) != _LARGURA_CPF or not valor.isdigit():
        raise ValueError(f"{campo} deve ter {_LARGURA_CPF} posições numéricas")


def _exigir_uf(valor: str) -> None:
    if len(valor) != _LARGURA_UF or not valor.isalpha() or not valor.isupper():
        raise ValueError(f"uf deve ter 2 letras maiúsculas, recebido {valor!r}")


def _exigir_sequencial(valor: int, campo: str) -> None:
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise TypeError(f"{campo} deve ser int, recebido {type(valor).__name__}")
    if valor < 1 or len(str(valor)) > _LARGURA_MAXIMA_SEQUENCIAL:
        raise ValueError(
            f"{campo} deve estar entre 1 e {'9' * _LARGURA_MAXIMA_SEQUENCIAL}"
        )


def _exigir_fuso_de_saida(instant: datetime, campo: str) -> None:
    """``TSDateTimeUTC`` exige TZD numérico de hora inteira — não aceita ``Z`` nem meia hora."""
    if not isinstance(instant, datetime):
        raise TypeError(f"{campo} deve ser datetime, recebido {type(instant).__name__}")
    deslocamento = instant.utcoffset()
    if deslocamento is None:
        raise ValueError(f"{campo} precisa de fuso horário (o leiaute exige TZD)")
    segundos = deslocamento.total_seconds()
    if segundos % 3600 or not -11 * 3600 <= segundos <= 12 * 3600:
        raise ValueError(
            f"{campo} precisa de fuso inteiro entre -11:00 e +12:00 (pattern TSDateTimeUTC)"
        )


def _exigir_aliquota(valor: Decimal) -> None:
    if not isinstance(valor, Decimal):
        raise TypeError(
            f"aliquota_aplicada deve ser Decimal, recebido {type(valor).__name__}"
        )
    if valor < _ZERO or valor >= _LIMITE_ALIQUOTA:
        raise ValueError("aliquota_aplicada deve ser ≥ 0 e menor que 10 (TSDec1V2)")


# ----------------------------------------------------------------------- entradas frozen
@dataclass(frozen=True)
class EnderecoEmitente:
    """``infNFSe/emit/enderNac`` — endereço nacional do emitente, tomado do cadastro municipal."""

    logradouro: str
    numero: str
    bairro: str
    uf: str
    cep: str
    complemento: str | None = None

    def __post_init__(self) -> None:
        for campo in ("logradouro", "numero", "bairro"):
            _exigir_texto(getattr(self, campo), campo)
        _exigir_uf(self.uf)
        _exigir_digitos(self.cep, _LARGURA_CEP, "cep")


@dataclass(frozen=True)
class EmitenteRepresentante:
    """``infNFSe/emitRepres`` (``TCEmitRepres``): indicador + exatamente um CNPJ/CPF."""

    ind_representacao: str
    cnpj: str | None = None
    cpf: str | None = None

    def __post_init__(self) -> None:
        _exigir_enumeracao(
            self.ind_representacao, _INDICADORES_REPRESENTACAO, "ind_representacao"
        )
        if (self.cnpj is None) == (self.cpf is None):
            raise ValueError("emitRepres exige exatamente um entre cnpj e cpf")
        if self.cnpj is not None:
            _exigir_cnpj(self.cnpj)
        if self.cpf is not None:
            _exigir_cpf(self.cpf)


@dataclass(frozen=True)
class InfosEmissao:
    """O que o simulador gera ou resolve de cadastro/dataset para montar o ``infNFSe``.

    Nada aqui depende de assinar a NFS-e: o objeto é montado pelo composition root a partir de
    ``Settings`` (``ver_aplic``), do instante injetado (``processado_em``), do NSU convertido em
    ``numero_dfse`` pelo store e das descrições resolvidas de ``data/``.
    """

    numero_dfse: int
    processado_em: datetime
    ver_aplic: str
    nome_emitente: str
    endereco_emitente: EnderecoEmitente
    descricao_municipio_emissor: str
    descricao_local_prestacao: str
    descricao_tributacao_nacional: str
    aliquota_aplicada: Decimal | None = None
    situacao: str = "100"
    tipo_emissao: str = "1"
    processo_emissao: str | None = None
    nome_fantasia: str | None = None
    descricao_tributacao_municipal: str | None = None
    descricao_nbs: str | None = None
    municipio_incidencia: str | None = None
    descricao_local_incidencia: str | None = None
    tipo_beneficio: str | None = None
    observacoes: str | None = None
    ver_calc_ibscbs: str | None = None
    emitente_representante: EmitenteRepresentante | None = None

    def __post_init__(self) -> None:
        self._conferir_identificacao()
        self._conferir_opcionais()

    def _conferir_identificacao(self) -> None:
        _exigir_sequencial(self.numero_dfse, "numero_dfse")
        _exigir_fuso_de_saida(self.processado_em, "processado_em")
        _exigir_texto(self.ver_aplic, "ver_aplic")
        _exigir_texto(self.nome_emitente, "nome_emitente")
        for campo in (
            "descricao_municipio_emissor",
            "descricao_local_prestacao",
            "descricao_tributacao_nacional",
        ):
            _exigir_texto(getattr(self, campo), campo)
        if not isinstance(self.endereco_emitente, EnderecoEmitente):
            raise TypeError("endereco_emitente deve ser EnderecoEmitente")

    def _conferir_opcionais(self) -> None:
        _exigir_enumeracao(self.situacao, _ESTATUTOS, "situacao")
        _exigir_enumeracao(self.tipo_emissao, _TIPOS_EMISSAO, "tipo_emissao")
        _exigir_enumeracao(
            self.processo_emissao, _PROCESSOS_EMISSAO, "processo_emissao"
        )
        _exigir_enumeracao(self.tipo_beneficio, _TIPOS_BENEFICIO, "tipo_beneficio")
        if self.municipio_incidencia is not None:
            _exigir_digitos(
                self.municipio_incidencia, _LARGURA_MUNICIPIO, "municipio_incidencia"
            )
        if self.aliquota_aplicada is not None:
            _exigir_aliquota(self.aliquota_aplicada)
        if self.ver_calc_ibscbs is not None:
            _exigir_texto(self.ver_calc_ibscbs, "ver_calc_ibscbs")
        if self.emitente_representante is not None and not isinstance(
            self.emitente_representante, EmitenteRepresentante
        ):
            raise TypeError("emitente_representante deve ser EmitenteRepresentante")


# -------------------------------------------------------------------------- construção
def exigir_leiaute_de_emissao(versao: str) -> None:
    """Rejeita o leiaute que o simulador não emite (versão desconhecida).

    A borda também o consulta antes de alocar NSU: sem essa porta, uma versão desconhecida só
    falharia dentro de :func:`construir_nfse`, depois de a sequência de distribuição já ter
    consumido um número.
    """
    if versao not in _VERSOES_DE_EMISSAO:
        raise LeiauteEmissaoNaoSuportado(versao)


def construir_nfse(dps_xml: str, corpo_chave: str, infos: InfosEmissao) -> str:
    """Monta o texto da ``NFSe`` (sem assinar) a partir da DPS e do que a borda gera.

    ``corpo_chave`` são as 49 posições sem o literal ``NFS`` e sem o DV; a NFS-e resultante herda
    o ``@versao`` da DPS e traz a DPS recebida embutida como último filho de ``infNFSe``. A
    versão também seleciona o leiaute da chave e a forma do grupo ``valores`` (1.02 troca
    ``vCalcDR`` por ``vCalcAjusteBCISSQN``).
    """
    raiz = _raiz_da_dps(dps_xml)
    versao = _versao_de_emissao(raiz)
    inf = _filho_obrigatorio(raiz, "infDPS")
    chave = Chave.build(corpo_chave, _LEIAUTE_DE_EMISSAO_POR_VERSAO[versao])
    _conferir_concatenacao(chave, inf)
    corpo = chave.corpo
    conteudo = (
        _cabecalho(corpo, infos, versao)
        + _grupo_emitente(inf, corpo, infos)
        + _grupo_representante(infos)
        + _grupo_valores(inf, infos, versao)
        + _folha("xOutInf", infos.observacoes)
        + _dps_embutida(dps_xml)
    )
    return (
        f'<NFSe xmlns="{_NAMESPACE}" versao="{versao}">'
        f'<infNFSe Id="{chave.valor}">{conteudo}</infNFSe>'
        "</NFSe>"
    )


def _cabecalho(corpo: str, infos: InfosEmissao, versao: str) -> str:
    """Os campos escalares de ``infNFSe``, na sequência exata de ``TCInfNFSe``.

    ``verCalcIBSCBS`` só existe no 1.02 (``TCInfNFSe``): fora dele o campo seria inválido mesmo
    que :class:`InfosEmissao` o carregue.
    """
    return "".join(
        (
            _folha("xLocEmi", infos.descricao_municipio_emissor),
            _folha("xLocPrestacao", infos.descricao_local_prestacao),
            _folha("nNFSe", _numero_da_chave(corpo)),
            _folha("cLocIncid", infos.municipio_incidencia),
            _folha("xLocIncid", infos.descricao_local_incidencia),
            _folha("xTribNac", infos.descricao_tributacao_nacional),
            _folha("xTribMun", infos.descricao_tributacao_municipal),
            _folha("xNBS", infos.descricao_nbs),
            _folha("verAplic", infos.ver_aplic),
            _folha("ambGer", corpo[_CORPO_AMBIENTE]),
            _folha(
                "verCalcIBSCBS",
                infos.ver_calc_ibscbs if versao == "1.02" else None,
            ),
            _folha("tpEmis", infos.tipo_emissao),
            _folha("procEmi", infos.processo_emissao),
            _folha("cStat", infos.situacao),
            _folha("dhProc", _instante_formatado(infos.processado_em)),
            _folha("nDFSe", str(infos.numero_dfse)),
        )
    )


def _grupo_emitente(inf: ElementTree.Element, corpo: str, infos: InfosEmissao) -> str:
    """``emit``: identidade e contato vêm do ``prest``; nome e endereço são do cadastro."""
    prest = _filho_obrigatorio(inf, "prest")
    tipo, documento = _identificacao_prestador(prest)
    endereco = infos.endereco_emitente
    return _grupo(
        "emit",
        _folha(tipo, documento)
        + _folha("IM", _texto(prest, "IM"))
        + _folha("xNome", infos.nome_emitente)
        + _folha("xFant", infos.nome_fantasia)
        + _grupo(
            "enderNac",
            _folha("xLgr", endereco.logradouro)
            + _folha("nro", endereco.numero)
            + _folha("xCpl", endereco.complemento)
            + _folha("xBairro", endereco.bairro)
            + _folha("cMun", corpo[_CORPO_MUNICIPIO])
            + _folha("UF", endereco.uf)
            + _folha("CEP", endereco.cep),
        )
        + _folha("fone", _texto(prest, "fone"))
        + _folha("email", _texto(prest, "email")),
    )


def _grupo_representante(infos: InfosEmissao) -> str:
    """``emitRepres`` (``TCEmitRepres``): indicador e o CNPJ/CPF escolhido, quando informados."""
    representante = infos.emitente_representante
    if representante is None:
        return ""
    return _grupo(
        "emitRepres",
        _folha("indRepresentacao", representante.ind_representacao)
        + _folha("CNPJ", representante.cnpj)
        + _folha("CPF", representante.cpf),
    )


def _grupo_valores(inf: ElementTree.Element, infos: InfosEmissao, versao: str) -> str:
    """``valores`` (``TCValoresNFSe``): o trio do ISSQN e o líquido, calculados sobre a DPS.

    1.02 troca a dedução/redução ``vDedRed``/``vCalcDR`` pelo ajuste de base
    ``vAjusteBC``/``vCalcAjusteBCISSQN``; a aritmética do ISSQN não muda (design 006 AD-5).
    """
    valores = _filho_obrigatorio(inf, "valores")
    trib = _filho_obrigatorio(valores, "trib")
    trib_mun = _filho(trib, "tribMun")
    servico = _decimal_obrigatorio(_filho_obrigatorio(valores, "vServPrest"), "vServ")
    incondicionado, condicionado = _descontos(valores)
    ajuste, campo_ajuste = _ajuste_da_versao(valores, servico, versao)
    reducao, tipo_beneficio = _beneficio_municipal(
        trib_mun, servico - incondicionado - ajuste, infos
    )
    base = _arredondar(servico - incondicionado - ajuste - reducao)
    _conferir_monetario(base, "vBC")
    issqn = (
        None
        if infos.aliquota_aplicada is None
        else _issqn(base, infos.aliquota_aplicada)
    )
    retido = _retencao(trib, trib_mun, issqn)
    liquido = _arredondar(servico - incondicionado - condicionado - retido)
    com_issqn = issqn is not None
    return _grupo(
        "valores",
        _campo_monetario(campo_ajuste, ajuste or None)
        + _folha("tpBM", tipo_beneficio)
        + _campo_monetario("vCalcBM", reducao or None)
        + _campo_monetario("vBC", base if com_issqn else None)
        + _campo_percentual(
            "pAliqAplic", infos.aliquota_aplicada if com_issqn else None
        )
        + _campo_monetario("vISSQN", issqn)
        + _campo_monetario("vTotalRet", retido or None)
        + _folha("vLiq", _monetario(liquido, "vLiq")),
    )


def _numero_da_chave(corpo: str) -> str:
    """``nNFSe`` são as posições 24–36 da chave sem os zeros à esquerda (``TSNNFSe``)."""
    numero = int(corpo[_CORPO_NUMERO_NFSE])
    if numero < 1:
        raise ChaveDivergenteDaDps("No.NFS-e (TSNNFSe começa em [1-9])")
    return str(numero)


def _instante_formatado(instant: datetime) -> str:
    com_fuso = instant.strftime("%Y-%m-%dT%H:%M:%S%z")
    return f"{com_fuso[:-2]}:{com_fuso[-2:]}"


def _dps_embutida(dps_xml: str) -> str:
    """A DPS como recebida (assinatura do cliente preservada), sem a declaração ``<?xml>``."""
    return _DECLARACAO_XML.sub("", dps_xml, count=1).strip()


# ------------------------------------------------------------------------ conferências
def _conferir_concatenacao(chave: Chave, inf: ElementTree.Element) -> None:
    """Confere o corpo da chave contra a DPS — a invariante que o ``E1263`` cobra (!D7/H7)."""
    corpo = chave.corpo
    prest = _filho_obrigatorio(inf, "prest")
    tipo, documento = _identificacao_prestador(prest)
    _exigir_igual(
        corpo[_CORPO_MUNICIPIO], _texto_obrigatorio(inf, "cLocEmi"), "Cód.Mun.Emi."
    )
    _exigir_igual(
        corpo[_CORPO_AMBIENTE],
        _AMBIENTE_SEFIN,
        "Amb.Ger. (o simulador é a Sefin Nacional)",
    )
    _exigir_igual(
        corpo[_CORPO_TIPO_INSCRICAO], _TIPO_INSCRICAO[tipo], "Tp.Inscr.Federal"
    )
    _exigir_igual(
        corpo[_CORPO_INSCRICAO],
        documento.zfill(_LARGURA_INSCRICAO),
        "Inscrição Federal",
    )
    _exigir_igual(
        corpo[_CORPO_ANO_MES],
        _instante_da_dps(inf, "dhEmi").strftime("%y%m"),
        "AnoMes Emis.",
    )


def _exigir_igual(valor: str, esperado: str, campo: str) -> None:
    if valor != esperado:
        raise ChaveDivergenteDaDps(f"{campo} ({valor!r} ≠ {esperado!r})")


# ------------------------------------------------------------------------- aritmética
def _descontos(valores: ElementTree.Element) -> tuple[Decimal, Decimal]:
    """``(vDescIncond, vDescCond)`` da DPS — só o incondicionado entra na base de cálculo."""
    grupo = _filho(valores, "vDescCondIncond")
    return (
        _decimal(grupo, "vDescIncond") or _ZERO,
        _decimal(grupo, "vDescCond") or _ZERO,
    )


def _deducao(valores: ElementTree.Element, servico: Decimal) -> Decimal:
    """``vCalcDR``: ``vDR`` direto, ``pDR`` sobre o serviço, ou a soma dos ``docDedRed``."""
    grupo = _filho(valores, "vDedRed")
    if grupo is None:
        return _ZERO
    direto = _decimal(grupo, "vDR")
    if direto is not None:
        return direto
    percentual = _decimal(grupo, "pDR")
    if percentual is not None:
        return _arredondar(servico * percentual / _CEM)
    documentos = _filho(grupo, "documentos")
    if documentos is None:
        return _ZERO
    return sum(
        (
            _decimal(doc, "vDeducaoReducao") or _ZERO
            for doc in _filhos(documentos, "docDedRed")
        ),
        _ZERO,
    )


def _ajuste_da_versao(
    valores: ElementTree.Element, servico: Decimal, versao: str
) -> tuple[Decimal, str]:
    """``(valor, nome do campo)``: 1.02 lê ``vAjusteBC``; 1.01/1.00 lê ``vDedRed``."""
    if versao == "1.02":
        return _ajuste_issqn(valores, servico), "vCalcAjusteBCISSQN"
    return _deducao(valores, servico), "vCalcDR"


def _ajuste_issqn(valores: ElementTree.Element, servico: Decimal) -> Decimal:
    """``vCalcAjusteBCISSQN`` 1.02: ``vAjusteBCISSQN``, ``pAjusteBCISSQN`` % ou soma dos documentos.

    Correlato 1.02 de :func:`_deducao` (``vDedRed``/``vCalcDR``): ``TCInfoAjusteBC`` escolhe
    entre ``pAjusteBCISSQN``/``vAjusteBCISSQN`` e admite ``documentos/docAjusteBC``.
    """
    grupo = _filho(valores, "vAjusteBC")
    if grupo is None:
        return _ZERO
    direto = _decimal(grupo, "vAjusteBCISSQN")
    if direto is not None:
        return direto
    percentual = _decimal(grupo, "pAjusteBCISSQN")
    if percentual is not None:
        return _arredondar(servico * percentual / _CEM)
    documentos = _filho(grupo, "documentos")
    if documentos is None:
        return _ZERO
    return sum(
        (
            _decimal(doc, "vAjusteAplic") or _ZERO
            for doc in _filhos(documentos, "docAjusteBC")
        ),
        _ZERO,
    )


def _beneficio_municipal(
    trib_mun: ElementTree.Element | None, base_bruta: Decimal, infos: InfosEmissao
) -> tuple[Decimal, str | None]:
    """``(vCalcBM, tpBM)`` — sem ``BM`` na DPS não há benefício; o tipo pode ser parametrizado."""
    bm = _filho(trib_mun, "BM")
    if bm is None:
        return _ZERO, None
    direto = _decimal(bm, "vRedBCBM")
    if direto is not None:
        return direto, infos.tipo_beneficio or _TIPO_BENEFICIO_POR_CAMPO["vRedBCBM"]
    percentual = _decimal(bm, "pRedBCBM")
    if percentual is not None:
        return (
            _arredondar(base_bruta * percentual / _CEM),
            infos.tipo_beneficio or _TIPO_BENEFICIO_POR_CAMPO["pRedBCBM"],
        )
    return _ZERO, infos.tipo_beneficio


def _issqn(base: Decimal, aliquota: Decimal) -> Decimal:
    """``vISSQN = vBC × pAliqAplic / 100`` — igual ao esperado que o ``E1289`` confere."""
    return _arredondar(base * aliquota / _CEM)


def _retencao(
    trib: ElementTree.Element,
    trib_mun: ElementTree.Element | None,
    issqn: Decimal | None,
) -> Decimal:
    """``vTotalRet``: as retenções federais da DPS mais o ISSQN quando ele é retido."""
    federais = _filho(trib, "tribFed")
    total = sum(
        (_decimal(federais, campo) or _ZERO for campo in _RETENCOES_FERAIS),
        _ZERO,
    )
    if issqn is not None and _texto(trib_mun, "tpRetISSQN") in _ISSQN_RETIDO:
        return total + issqn
    return total


def _arredondar(valor: Decimal) -> Decimal:
    return valor.quantize(_CENTAVO, rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------------------- escrita
def _conferir_monetario(valor: Decimal, campo: str) -> None:
    if valor < _ZERO or valor >= _LIMITE_MONETARIO:
        raise SaidaForaDoLeiaute(campo, valor)


def _monetario(valor: Decimal, campo: str) -> str:
    _conferir_monetario(valor, campo)
    return f"{_arredondar(valor):.2f}"


def _percentual(valor: Decimal, campo: str) -> str:
    if valor < _ZERO or valor >= _LIMITE_ALIQUOTA:
        raise SaidaForaDoLeiaute(campo, valor)
    return f"{_arredondar(valor):.2f}"


def _campo_monetario(nome: str, valor: Decimal | None) -> str:
    """Campo ``TSDec15V2`` opcional: omitido quando ``None``, sempre conferido quando emitido."""
    if valor is None:
        return ""
    return _folha(nome, _monetario(valor, nome))


def _campo_percentual(nome: str, valor: Decimal | None) -> str:
    if valor is None:
        return ""
    return _folha(nome, _percentual(valor, nome))


def _folha(nome: str, valor: str | None) -> str:
    if valor is None:
        return ""
    return f"<{nome}>{escape(valor)}</{nome}>"


def _grupo(nome: str, conteudo: str) -> str:
    return f"<{nome}>{conteudo}</{nome}>"


# ----------------------------------------------------------------- leitura da DPS
def _local(elemento: ElementTree.Element) -> str:
    return elemento.tag.rpartition("}")[2]


def _filho(pai: ElementTree.Element | None, nome: str) -> ElementTree.Element | None:
    """Primeiro filho de ``nome``, ignorando o namespace (o leiaute usa namespace padrão)."""
    if pai is None:
        return None
    return next((filho for filho in pai if _local(filho) == nome), None)


def _filhos(pai: ElementTree.Element, nome: str) -> list[ElementTree.Element]:
    return [filho for filho in pai if _local(filho) == nome]


def _filho_obrigatorio(
    pai: ElementTree.Element | None, nome: str
) -> ElementTree.Element:
    filho = _filho(pai, nome)
    if filho is None:
        raise DpsInaptaParaEmissao(nome)
    return filho


def _texto(pai: ElementTree.Element | None, nome: str) -> str | None:
    """Texto aparado nas bordas; espaços internos são conteúdo (``xNome``)."""
    filho = _filho(pai, nome)
    if filho is None or filho.text is None:
        return None
    return filho.text.strip()


def _texto_obrigatorio(pai: ElementTree.Element, nome: str) -> str:
    valor = _texto(pai, nome)
    if not valor:
        raise DpsInaptaParaEmissao(nome)
    return valor


def _decimal(pai: ElementTree.Element | None, nome: str) -> Decimal | None:
    valor = _texto(pai, nome)
    return None if valor is None else Decimal(valor)


def _decimal_obrigatorio(pai: ElementTree.Element, nome: str) -> Decimal:
    valor = _decimal(pai, nome)
    if valor is None:
        raise DpsInaptaParaEmissao(nome)
    return valor


def _instante_da_dps(inf: ElementTree.Element, nome: str) -> datetime:
    return datetime.fromisoformat(_texto_obrigatorio(inf, nome))


def _identificacao_prestador(prest: ElementTree.Element) -> tuple[str, str]:
    """``(CNPJ|CPF, documento)`` do prestador — o ``TCEmitente`` da NFS-e só admite os dois."""
    for nome in _TIPO_INSCRICAO:
        documento = _texto(prest, nome)
        if documento is not None:
            return nome, documento
    raise DpsInaptaParaEmissao("CNPJ|CPF")


def _raiz_da_dps(dps_xml: str) -> ElementTree.Element:
    raiz = ElementTree.fromstring(dps_xml)
    if _local(raiz) != "DPS":
        raise DpsInaptaParaEmissao(f"raiz {raiz.tag!r} não é DPS")
    return raiz


def _versao_de_emissao(raiz: ElementTree.Element) -> str:
    versao = (raiz.get("versao") or "").strip()
    exigir_leiaute_de_emissao(versao)
    return versao
