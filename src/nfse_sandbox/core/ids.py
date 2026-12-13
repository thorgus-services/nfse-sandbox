"""Value objects de identificação da NFS-e — stdlib puro, sem I/O.

Fontes normativas:
- XSD 1.01/1.02, tipos simples `TSIdNFSe` e `TSIdDPS` (`docs/official/xsd/`).
- `docs/notas-implementacao.md` §3.1 (composição), §3.2 (DV) e §3.3/§3.4 (códigos e vetores).
- `docs/baseline.md` §3.1 (leiautes 1.01 e 1.02).

O leiaute é sempre entrada explícita: a forma da string não o identifica — uma chave
1.02 só de dígitos é indistinguível de uma 1.01 (baseline §3.1).
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType
from typing import Final

_LITERAL_CHAVE = "NFS"
_LITERAL_ID_DPS = "DPS"
_TAMANHO_CORPO_CHAVE = 49
_MODULO_DV = 11
_ULTIMO_PESO = 9
# Posições 1–7 do corpo: Cód.Mun.IBGE do emitente (notas §3.1, `RN DPS_NFS-e`!D7).
_POSICOES_MUNICIPIO = slice(0, 7)
# Restos sem tratamento documentado (notas §3.2); nenhum clamp é inventado.
_RESTOS_LACUNA = frozenset({0, 1, 10})


class Leiaute(Enum):
    """Leiaute da chave/Id DPS; selecionado pelo `@versao` do documento."""

    V1_01 = "1.01"
    V1_02 = "1.02"


# ``@versao`` do documento → leiaute de validação/forma da chave. ``1.00`` valida no pacote
# 1.01 (design 005 §1.9). Fonte única da tradução, antes repetida em rules/use_cases/eventos/store.
LEIAUTE_POR_VERSAO: Final[Mapping[str, Leiaute]] = MappingProxyType(
    {"1.00": Leiaute.V1_01, "1.01": Leiaute.V1_01, "1.02": Leiaute.V1_02}
)


_FORMATOS_CHAVE = {
    Leiaute.V1_01: re.compile(r"NFS[0-9]{50}"),
    Leiaute.V1_02: re.compile(r"NFS[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9]"),
}
_FORMATOS_ID_DPS = {
    Leiaute.V1_01: re.compile(r"DPS[0-9]{42}"),
    Leiaute.V1_02: re.compile(r"DPS[0-9]{7}(?:1[0-9]{14}|2[0-9A-Z]{14})[0-9]{20}"),
}


class IdDpsInvalido(ValueError):
    """E0004 — Id da DPS fora do formato (DPS + 42 posições)."""

    codigo: str = "E0004"

    def __init__(self, valor: str, leiaute: Leiaute) -> None:
        self.valor = valor
        self.leiaute = leiaute
        super().__init__(f"Id DPS {valor!r} fora do formato do leiaute {leiaute.value}")


class ChaveDivergente(ValueError):
    """E1263 — identificador diferente da concatenação (inclusive DV)."""

    codigo: str = "E1263"

    def __init__(self, valor: str, motivo: str) -> None:
        self.valor = valor
        self.motivo = motivo
        super().__init__(f"Chave {valor!r} divergente: {motivo}")


class ChaveSubstituidaInvalida(ValueError):
    """E0042 — chave substituída inválida (verificação de DV)."""

    codigo: str = "E0042"

    def __init__(self, valor: str) -> None:
        self.valor = valor
        super().__init__(f"Chave substituída {valor!r} com DV inválido")


class LacunaDvNaoDocumentada(ValueError):
    """Lacuna oficial: resto 0, 1 ou 10 do módulo 11 sem clamp documentado (notas §3.2)."""

    def __init__(self, resto: int) -> None:
        self.resto = resto
        super().__init__(
            f"Lacuna oficial: DV com resto {resto} não tem tratamento documentado"
        )


class LacunaMapeamentoAlfanumerico(ValueError):
    """Lacuna oficial: mapeamento alfanumérico→numérico do DV 1.02 não documentado."""

    def __init__(self, corpo: str) -> None:
        self.corpo = corpo
        super().__init__(
            "Lacuna oficial: mapeamento alfanumérico→numérico do DV não documentado"
        )


def _exigir_leiaute(leiaute: Leiaute) -> None:
    if not isinstance(leiaute, Leiaute):
        raise TypeError(f"leiaute deve ser Leiaute, recebido {type(leiaute).__name__}")


def calcular_dv(corpo: str) -> int:
    """Calcula o DV módulo 11 sobre as 49 posições numéricas do corpo da chave.

    Pesos 2..9 cíclicos da direita para a esquerda e ``DV = 11 - resto``
    (notas §3.2). Restos 0, 1 e 10 não têm clamp documentado e levantam
    :class:`LacunaDvNaoDocumentada` em vez de inventar um valor. Corpos com
    letras (1.02) levantam :class:`LacunaMapeamentoAlfanumerico`.
    """
    if len(corpo) != _TAMANHO_CORPO_CHAVE:
        raise ChaveDivergente(
            corpo, f"corpo deve ter {_TAMANHO_CORPO_CHAVE} posições, tem {len(corpo)}"
        )
    if not corpo.isdigit():
        raise LacunaMapeamentoAlfanumerico(corpo)
    soma = 0
    peso = 2
    for caractere in reversed(corpo):
        soma += int(caractere) * peso
        peso = 2 if peso == _ULTIMO_PESO else peso + 1
    resto = soma % _MODULO_DV
    if resto in _RESTOS_LACUNA:
        raise LacunaDvNaoDocumentada(resto)
    return _MODULO_DV - resto


@dataclass(frozen=True)
class Chave:
    """Chave de acesso: literal ``NFS`` + 50 posições no leiaute informado."""

    valor: str
    leiaute: Leiaute

    def __post_init__(self) -> None:
        _exigir_leiaute(self.leiaute)
        if not _FORMATOS_CHAVE[self.leiaute].fullmatch(self.valor):
            raise ChaveDivergente(
                self.valor, f"forma incompatível com o leiaute {self.leiaute.value}"
            )
        # Com letras (1.02) o DV não é verificável: mapeamento oficial ausente.
        if self.corpo.isdigit():
            self._conferir_dv()

    def _conferir_dv(self) -> None:
        dv_esperado = calcular_dv(self.corpo)
        if int(self.valor[-1]) != dv_esperado:
            raise ChaveDivergente(
                self.valor, f"DV {self.valor[-1]} difere do calculado {dv_esperado}"
            )

    @classmethod
    def parse(cls, valor: str, leiaute: Leiaute) -> Chave:
        """Interpreta uma chave já formada no leiaute informado."""
        return cls(valor=valor, leiaute=leiaute)

    @classmethod
    def parse_substituida(cls, valor: str, leiaute: Leiaute) -> Chave:
        """Interpreta a chave substituída; DV inválido é rejeitado como ``E0042``."""
        try:
            return cls.parse(valor, leiaute)
        except ChaveDivergente as erro:
            raise ChaveSubstituidaInvalida(valor) from erro

    @classmethod
    def build(cls, corpo: str, leiaute: Leiaute) -> Chave:
        """Monta a chave a partir das 49 posições do corpo (sem ``NFS`` e sem DV)."""
        _exigir_leiaute(leiaute)
        provisoria = f"{_LITERAL_CHAVE}{corpo}0"
        if not _FORMATOS_CHAVE[leiaute].fullmatch(provisoria):
            raise ChaveDivergente(
                provisoria, f"forma incompatível com o leiaute {leiaute.value}"
            )
        return cls(
            valor=f"{_LITERAL_CHAVE}{corpo}{calcular_dv(corpo)}", leiaute=leiaute
        )

    @classmethod
    def cabe_no_leiaute(cls, posicoes: str, leiaute: Leiaute) -> bool:
        """Diz apenas se ``posicoes`` têm a forma do leiaute — sem conferir DV.

        Usado por quem já recebe o ``@versao`` como entrada explícita: a forma é
        verificada aqui, mas aceitá-la não valida o DV nem levanta exceção — a
        verificação continua nos value objects. O que não for ``str`` não cabe.
        """
        _exigir_leiaute(leiaute)
        if not isinstance(posicoes, str):
            return False
        return (
            _FORMATOS_CHAVE[leiaute].fullmatch(f"{_LITERAL_CHAVE}{posicoes}")
            is not None
        )

    @property
    def corpo(self) -> str:
        """As 49 posições entre o literal ``NFS`` e o DV."""
        return self.valor[len(_LITERAL_CHAVE) : -1]

    @property
    def municipio(self) -> str:
        """As 7 posições do município emissor — o ``cLocEmi`` embutido na chave (notas §3.1)."""
        return self.corpo[_POSICOES_MUNICIPIO]

    @property
    def dv_verificado(self) -> bool:
        """Falso quando o DV não pôde ser conferido (letras 1.02 — lacuna)."""
        return self.corpo.isdigit()


@dataclass(frozen=True)
class IdDps:
    """Identificador da DPS: literal ``DPS`` + 42 posições no leiaute informado."""

    valor: str
    leiaute: Leiaute

    def __post_init__(self) -> None:
        _exigir_leiaute(self.leiaute)
        if not _FORMATOS_ID_DPS[self.leiaute].fullmatch(self.valor):
            raise IdDpsInvalido(self.valor, self.leiaute)

    @classmethod
    def parse(cls, valor: str, leiaute: Leiaute) -> IdDps:
        """Interpreta um Id DPS já formado no leiaute informado."""
        return cls(valor=valor, leiaute=leiaute)

    @classmethod
    def build(cls, corpo: str, leiaute: Leiaute) -> IdDps:
        """Monta o Id DPS a partir das 42 posições do corpo (sem ``DPS``)."""
        return cls(valor=f"{_LITERAL_ID_DPS}{corpo}", leiaute=leiaute)

    @property
    def corpo(self) -> str:
        """As 42 posições após o literal ``DPS``."""
        return self.valor[len(_LITERAL_ID_DPS) :]
