"""Persistência SQLite do simulador — único módulo com ``sqlite3``.

Implementa os ports CQS de ``core/ports.py`` sobre um banco SQLite real. Cada
agregado tem o seu repositório (leitura e escrita separadas por método, nunca
por um port misto): NFS-e, DPS, evento e a sequência de NSU por inscrição. Os
registros ``Registro*`` (frozen) são convertidos para colunas primitivas
TEXT/INTEGER e reconstruídos ao ler; ``Chave``/``IdDps`` recuperam o leiaute
pelo ``versao`` da linha, nunca pela forma da string.

``proximo_nsu`` é uma única instrução ``INSERT ... ON CONFLICT ... RETURNING``
(atômica e monotônica por inscrição), portanto sobrevive a reinícios. As
conexões abrem em modo autocommit (``isolation_level=None``) e com chaves
estrangeiras ativas: DPS só se vincula a uma NFS-e existente e evento sempre
referencia uma NFS-e persistida.

Design: ``specs/004-core/design.md`` §1.5 e §3.5.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Final

from nfse_sandbox.core.ids import Chave, IdDps, Leiaute
from nfse_sandbox.core.ports import (
    RegistroDps,
    RegistroEvento,
    RegistroInvalido,
    RegistroNfse,
)

_ESQUEMA: Final = """
CREATE TABLE IF NOT EXISTS nfse (
    chave TEXT PRIMARY KEY,
    id_dps TEXT NOT NULL,
    versao TEXT NOT NULL,
    xml TEXT NOT NULL,
    dh_emissao TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dps (
    id_dps TEXT PRIMARY KEY,
    versao TEXT NOT NULL,
    xml TEXT NOT NULL,
    chave TEXT REFERENCES nfse (chave)
);

CREATE TABLE IF NOT EXISTS evento (
    nsu INTEGER PRIMARY KEY,
    chave_ref TEXT NOT NULL REFERENCES nfse (chave),
    codigo_evento TEXT NOT NULL,
    xml TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS nsu (
    inscricao TEXT PRIMARY KEY,
    valor INTEGER NOT NULL
);
"""

_LEIAUTE_POR_VERSAO: Final = {
    "1.00": Leiaute.V1_01,
    "1.01": Leiaute.V1_01,
    "1.02": Leiaute.V1_02,
}

_LEIAUTE_EVENTO: Final = """
SELECT e.nsu, e.chave_ref, e.codigo_evento, e.xml, n.versao
FROM evento AS e
LEFT JOIN nfse AS n ON n.chave = e.chave_ref
"""


class RegistroAusente(LookupError):
    """Escrita apontou para um registro que não está persistido."""

    def __init__(self, tabela: str, identificador: str) -> None:
        self.tabela = tabela
        self.identificador = identificador
        super().__init__(f"Registro ausente em {tabela}: {identificador!r}")


def conectar(caminho: str | Path) -> sqlite3.Connection:
    """Abre (ou cria) o banco em modo autocommit, com FKs ativas."""
    conexao = sqlite3.connect(caminho, isolation_level=None)
    conexao.execute("PRAGMA foreign_keys = ON")
    return conexao


def criar_esquema(conexao: sqlite3.Connection) -> None:
    """Cria as tabelas do simulador; idempotente e preserva linhas existentes."""
    conexao.executescript(_ESQUEMA)


def _leiaute_da_versao(versao: str) -> Leiaute:
    try:
        return _LEIAUTE_POR_VERSAO[versao]
    except KeyError:
        raise RegistroInvalido(
            "versao", f"armazenada desconhecida: {versao!r}"
        ) from None


def _nfse_da_linha(linha: tuple[Any, ...]) -> RegistroNfse:
    chave, id_dps, versao, xml, dh_emissao = linha
    leiaute = _leiaute_da_versao(versao)
    return RegistroNfse(
        chave=Chave.parse(chave, leiaute),
        id_dps=IdDps.parse(id_dps, leiaute),
        versao=versao,
        xml=xml,
        dh_emissao=datetime.fromisoformat(dh_emissao),
    )


def _dps_da_linha(linha: tuple[Any, ...]) -> RegistroDps:
    id_dps, versao, xml, chave = linha
    return RegistroDps(
        id_dps=IdDps.parse(id_dps, _leiaute_da_versao(versao)),
        versao=versao,
        xml=xml,
        chave=(
            None
            if chave is None
            else Chave.parse(chave, _leiaute_da_versao(versao))
        ),
    )


def _evento_da_linha(linha: tuple[Any, ...]) -> RegistroEvento:
    nsu, chave_ref, codigo_evento, xml, versao = linha
    if versao is None:
        raise RegistroAusente("nfse", chave_ref)
    return RegistroEvento(
        nsu=nsu,
        chave_ref=Chave.parse(chave_ref, _leiaute_da_versao(versao)),
        codigo_evento=codigo_evento,
        xml=xml,
    )


class RepositorioNfseSqlite:
    """NFS-e emitidas: comando de escrita + consultas por chave."""

    def __init__(self, conexao: sqlite3.Connection) -> None:
        self._conexao = conexao

    def persistir(self, registro: RegistroNfse) -> None:
        self._conexao.execute(
            "INSERT INTO nfse (chave, id_dps, versao, xml, dh_emissao) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                registro.chave.valor,
                registro.id_dps.valor,
                registro.versao,
                registro.xml,
                registro.dh_emissao.isoformat(),
            ),
        )

    def por_chave(self, chave: Chave) -> RegistroNfse | None:
        linha = self._conexao.execute(
            "SELECT chave, id_dps, versao, xml, dh_emissao "
            "FROM nfse WHERE chave = ?",
            (chave.valor,),
        ).fetchone()
        return None if linha is None else _nfse_da_linha(linha)

    def existe(self, chave: Chave) -> bool:
        linha = self._conexao.execute(
            "SELECT 1 FROM nfse WHERE chave = ?", (chave.valor,)
        ).fetchone()
        return linha is not None


class RepositorioDpsSqlite:
    """DPS recebidas: escrita, vinculação à NFS-e e consulta por Id."""

    def __init__(self, conexao: sqlite3.Connection) -> None:
        self._conexao = conexao

    def persistir(self, registro: RegistroDps) -> None:
        self._conexao.execute(
            "INSERT INTO dps (id_dps, versao, xml, chave) VALUES (?, ?, ?, ?)",
            (
                registro.id_dps.valor,
                registro.versao,
                registro.xml,
                None if registro.chave is None else registro.chave.valor,
            ),
        )

    def vincular_chave(self, id_dps: IdDps, chave: Chave) -> None:
        cursor = self._conexao.execute(
            "UPDATE dps SET chave = ? WHERE id_dps = ?",
            (chave.valor, id_dps.valor),
        )
        if cursor.rowcount == 0:
            raise RegistroAusente("dps", id_dps.valor)

    def por_id(self, id_dps: IdDps) -> RegistroDps | None:
        linha = self._conexao.execute(
            "SELECT id_dps, versao, xml, chave FROM dps WHERE id_dps = ?",
            (id_dps.valor,),
        ).fetchone()
        return None if linha is None else _dps_da_linha(linha)


class RepositorioEventoSqlite:
    """Eventos fiscais: escrita e consultas por NFS-e de referência ou NSU."""

    def __init__(self, conexao: sqlite3.Connection) -> None:
        self._conexao = conexao

    def persistir(self, registro: RegistroEvento) -> None:
        self._conexao.execute(
            "INSERT INTO evento (nsu, chave_ref, codigo_evento, xml) "
            "VALUES (?, ?, ?, ?)",
            (
                registro.nsu,
                registro.chave_ref.valor,
                registro.codigo_evento,
                registro.xml,
            ),
        )

    def por_nfse(self, chave: Chave) -> tuple[RegistroEvento, ...]:
        linhas = self._conexao.execute(
            f"{_LEIAUTE_EVENTO} WHERE e.chave_ref = ? ORDER BY e.nsu",
            (chave.valor,),
        ).fetchall()
        return tuple(_evento_da_linha(linha) for linha in linhas)

    def por_nsu(self, nsu: int) -> RegistroEvento | None:
        linha = self._conexao.execute(
            f"{_LEIAUTE_EVENTO} WHERE e.nsu = ?", (nsu,)
        ).fetchone()
        return None if linha is None else _evento_da_linha(linha)


class SequenciaNsuSqlite:
    """NSU por inscrição: alocação atômica e consulta sem efeito colateral."""

    def __init__(self, conexao: sqlite3.Connection) -> None:
        self._conexao = conexao

    def proximo_nsu(self, inscricao: str) -> int:
        if not inscricao.strip():
            raise RegistroInvalido("inscricao", "deve ser texto não vazio")
        linha = self._conexao.execute(
            "INSERT INTO nsu (inscricao, valor) VALUES (?, 1) "
            "ON CONFLICT (inscricao) DO UPDATE SET valor = valor + 1 "
            "RETURNING valor",
            (inscricao,),
        ).fetchone()
        assert linha is not None
        return int(linha[0])

    def nsu_atual(self, inscricao: str) -> int:
        linha = self._conexao.execute(
            "SELECT valor FROM nsu WHERE inscricao = ?", (inscricao,)
        ).fetchone()
        return 0 if linha is None else int(linha[0])