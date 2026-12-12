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

Design: ``specs/004-core/design.md`` §1.3 e §3.5; a extensão de distribuição
(NSU por inscrição na NFS-e/evento e ``nSeqEvento``) vem de ``specs/005-api/design.md``
§1.4 e §3.2.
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


def _exigir_inteiro_positivo(valor: int, campo: str) -> None:
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < 1:
        raise RegistroInvalido(campo, "deve ser inteiro positivo")


@dataclass(frozen=True)
class RegistroNfse:
    """Linha da tabela ``nfse``: chave, DPS de origem, XML e o NSU distribuído.

    ``inscricao`` é o documento do **emitente** — a chave da sequência de NSU da
    distribuição ADN, que é por inscrição e não global (``UNIQUE`` no store).
    """

    chave: Chave
    id_dps: IdDps
    versao: str
    xml: str
    dh_emissao: datetime
    inscricao: str
    nsu: int

    def __post_init__(self) -> None:
        _exigir_texto(self.versao, "versao")
        _exigir_texto(self.xml, "xml")
        if not isinstance(self.dh_emissao, datetime):
            raise RegistroInvalido("dh_emissao", "deve ser datetime")
        _exigir_texto(self.inscricao, "inscricao")
        _exigir_inteiro_positivo(self.nsu, "nsu")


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
    """Linha da tabela ``evento`` (PK surrogate ``id`` não exposta ao core).

    ``nsu`` é o NSU **da inscrição** do emitente, portanto não identifica a linha
    sozinho; ``num_seq_evento`` é o ``nSeqEvento`` do leiaute — o sequencial do
    evento para o mesmo tipo na mesma NFS-e (``tiposEventos.xsd``).
    """

    nsu: int
    chave_ref: Chave
    codigo_evento: str
    xml: str
    inscricao: str
    num_seq_evento: int

    def __post_init__(self) -> None:
        _exigir_inteiro_positivo(self.nsu, "nsu")
        _exigir_texto(self.codigo_evento, "codigo_evento")
        _exigir_texto(self.xml, "xml")
        _exigir_texto(self.inscricao, "inscricao")
        _exigir_inteiro_positivo(self.num_seq_evento, "num_seq_evento")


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
    """Leitura de NFS-e emitidas, por chave de acesso ou para a distribuição."""

    def por_chave(self, chave: Chave) -> RegistroNfse | None: ...

    def existe(self, chave: Chave) -> bool: ...

    def por_inscricao(
        self, inscricao: str, nsu_apos: int, limite: int
    ) -> tuple[RegistroNfse, ...]:
        """NFS-e da inscrição com ``nsu > nsu_apos``, em ordem de NSU (lote ≤ limite)."""
        ...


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
    """Leitura de eventos, por NFS-e de referência, por NSU ou por tipo/sequencial."""

    def por_nfse(self, chave: Chave) -> tuple[RegistroEvento, ...]: ...

    def por_nsu(self, nsu: int) -> RegistroEvento | None:
        """Evento mais antigo (menor ``id``) com aquele NSU, de qualquer inscrição.

        Como o NSU é por inscrição, a distribuição usa ``por_inscricao``; este
        atalho da 004 só responde quando o número basta para identificar a linha.
        """
        ...

    def por_inscricao(
        self, inscricao: str, nsu_apos: int, limite: int
    ) -> tuple[RegistroEvento, ...]:
        """Eventos da inscrição com ``nsu > nsu_apos``, em ordem de NSU (lote ≤ limite)."""
        ...

    def por_tipo_seq(
        self, chave: Chave, codigo_evento: str, num_seq_evento: int
    ) -> RegistroEvento | None:
        """Evento do ``consultar_evento``: chave + tipo + ``nSeqEvento``."""
        ...


class NsuCommandPort(Protocol):
    """Alocação atômica do próximo NSU da distribuição por inscrição.

    Devolve o NSU alocado (identificador), nunca dado de domínio computado.
    """

    def proximo_nsu(self, inscricao: str) -> int: ...


class NsuQueryPort(Protocol):
    """Consulta do último NSU distribuído por inscrição, sem alocar o próximo."""

    def nsu_atual(self, inscricao: str) -> int: ...
