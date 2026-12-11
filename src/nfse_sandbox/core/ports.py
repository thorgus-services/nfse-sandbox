"""Ports CQS de persistência do core e registros de troca imutáveis — stdlib puro.

Os ports são abstrações de propriedade do core (``typing.Protocol``) que
``core/store.py`` implementa. Leitura e escrita nunca compartilham o mesmo port
(CQS): comandos alteram estado e devolvem apenas IDs/status; consultas são
isentas de efeito colateral. Cada agregado (NFS-e, DPS, evento, NSU) tem o seu
par de ports.

Os registros ``Registro*`` são dataclasses congeladas de troca: carregam os
value objects de ``core/ids.py`` e campos primitivos que o store converte para
colunas SQLite. As entidades ricas e seus builders são da feature seguinte;
quando chegarem, muda só o mapeamento, não estes ports.

Design: ``specs/004-core/design.md`` §1.3 e §3.5.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from nfse_sandbox.core.ids import Chave, IdDps


class RegistroInvalido(ValueError):
    """Registro de troca com campo fora do contrato mínimo esperado."""

    def __init__(self, campo: str, motivo: str) -> None:
        self.campo = campo
        self.motivo = motivo
        super().__init__(f"Registro inválido: {campo} {motivo}")


def _exigir_texto(valor: str, campo: str) -> None:
    if not isinstance(valor, str) or not valor.strip():
        raise RegistroInvalido(campo, "deve ser texto não vazio")


def _exigir_inteiro_nao_negativo(valor: int, campo: str) -> None:
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < 0:
        raise RegistroInvalido(campo, "deve ser inteiro não negativo")


@dataclass(frozen=True)
class RegistroNfse:
    """Linha da tabela ``nfse``: chave de acesso, DPS de origem e XML emitido."""

    chave: Chave
    id_dps: IdDps
    versao: str
    xml: str
    dh_emissao: datetime

    def __post_init__(self) -> None:
        _exigir_texto(self.versao, "versao")
        _exigir_texto(self.xml, "xml")
        if not isinstance(self.dh_emissao, datetime):
            raise RegistroInvalido("dh_emissao", "deve ser datetime")


@dataclass(frozen=True)
class RegistroDps:
    """Linha da tabela ``dps``; a chave só existe depois da emissão da NFS-e."""

    id_dps: IdDps
    versao: str
    xml: str
    chave: Chave | None = None

    def __post_init__(self) -> None:
        _exigir_texto(self.versao, "versao")
        _exigir_texto(self.xml, "xml")


@dataclass(frozen=True)
class RegistroEvento:
    """Linha da tabela ``evento``, identificada pelo NSU da distribuição."""

    nsu: int
    chave_ref: Chave
    codigo_evento: str
    xml: str

    def __post_init__(self) -> None:
        _exigir_inteiro_nao_negativo(self.nsu, "nsu")
        _exigir_texto(self.codigo_evento, "codigo_evento")
        _exigir_texto(self.xml, "xml")


@dataclass(frozen=True)
class RegistroNsu:
    """Linha da tabela ``nsu``: último NSU distribuído por inscrição."""

    inscricao: str
    valor: int

    def __post_init__(self) -> None:
        _exigir_texto(self.inscricao, "inscricao")
        _exigir_inteiro_nao_negativo(self.valor, "valor")


class NfseCommandPort(Protocol):
    """Escrita de NFS-e emitidas."""

    def persistir(self, registro: RegistroNfse) -> None: ...


class NfseQueryPort(Protocol):
    """Leitura de NFS-e emitidas, por chave de acesso."""

    def por_chave(self, chave: Chave) -> RegistroNfse | None: ...

    def existe(self, chave: Chave) -> bool: ...


class DpsCommandPort(Protocol):
    """Escrita de DPS; ``vincular_chave`` liga a DPS à NFS-e gerada."""

    def persistir(self, registro: RegistroDps) -> None: ...

    def vincular_chave(self, id_dps: IdDps, chave: Chave) -> None: ...


class DpsQueryPort(Protocol):
    """Leitura de DPS, por Id DPS."""

    def por_id(self, id_dps: IdDps) -> RegistroDps | None: ...


class EventoCommandPort(Protocol):
    """Escrita de eventos fiscais."""

    def persistir(self, registro: RegistroEvento) -> None: ...


class EventoQueryPort(Protocol):
    """Leitura de eventos, por NFS-e de referência ou por NSU."""

    def por_nfse(self, chave: Chave) -> tuple[RegistroEvento, ...]: ...

    def por_nsu(self, nsu: int) -> RegistroEvento | None: ...


class NsuCommandPort(Protocol):
    """Alocação atômica do próximo NSU da distribuição por inscrição.

    Devolve o NSU alocado (identificador), nunca dado de domínio computado.
    """

    def proximo_nsu(self, inscricao: str) -> int: ...


class NsuQueryPort(Protocol):
    """Consulta do último NSU distribuído por inscrição, sem alocar o próximo."""

    def nsu_atual(self, inscricao: str) -> int: ...