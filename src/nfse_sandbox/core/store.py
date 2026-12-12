"""Persistência SQLite do simulador — único módulo com ``sqlite3``.

Implementa os ports CQS de ``core/ports.py`` sobre um banco SQLite real. Cada
agregado tem o seu repositório (leitura e escrita separadas por método, nunca
por um port misto): NFS-e, DPS, evento e a sequência de NSU por inscrição. Os
registros ``Registro*`` (frozen) são convertidos para colunas primitivas
TEXT/INTEGER e reconstruídos ao ler; ``Chave``/``IdDps`` recuperam o leiaute
pelo ``versao`` da linha, nunca pela forma da string.

A distribuição ADN é por inscrição, então ``nfse.inscricao``/``nsu`` e
``evento.inscricao``/``nsu`` existem para o lote ordenado e o ``evento`` ganha PK
surrogate ``id``: o NSU deixou de ser global e só é único **dentro** da inscrição
(``UNIQUE (inscricao, nsu)``). O ``nSeqEvento`` do leiaute é o sequencial do
evento para o mesmo tipo na mesma NFS-e, logo ``UNIQUE (chave_ref,
codigo_evento, num_seq_evento)``.

``proximo_nsu`` é uma única instrução ``INSERT ... ON CONFLICT ... RETURNING``
(atômica e monotônica por inscrição), portanto sobrevive a reinícios. As
conexões abrem em modo autocommit (``isolation_level=None``) e com chaves
estrangeiras ativas: DPS só se vincula a uma NFS-e existente e evento sempre
referencia uma NFS-e persistida da **mesma** inscrição.

Design: ``specs/004-core/design.md`` §1.5 e §3.5; extensão de distribuição em
``specs/005-api/design.md`` §1.4 e §3.2.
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

# 1 = esquema da 004 (nsu global no evento, sem inscrição/sequencial de evento).
_VERSAO_ESQUEMA: Final = 2

_ESQUEMA: Final = """
CREATE TABLE IF NOT EXISTS nfse (
    chave TEXT PRIMARY KEY,
    id_dps TEXT NOT NULL,
    versao TEXT NOT NULL,
    xml TEXT NOT NULL,
    dh_emissao TEXT NOT NULL,
    inscricao TEXT NOT NULL,
    nsu INTEGER NOT NULL,
    UNIQUE (inscricao, nsu)
);

CREATE TABLE IF NOT EXISTS dps (
    id_dps TEXT PRIMARY KEY,
    versao TEXT NOT NULL,
    xml TEXT NOT NULL,
    chave TEXT REFERENCES nfse (chave)
);

CREATE TABLE IF NOT EXISTS evento (
    id INTEGER PRIMARY KEY,
    nsu INTEGER NOT NULL,
    chave_ref TEXT NOT NULL REFERENCES nfse (chave),
    codigo_evento TEXT NOT NULL,
    xml TEXT NOT NULL,
    inscricao TEXT NOT NULL,
    num_seq_evento INTEGER NOT NULL,
    UNIQUE (inscricao, nsu),
    UNIQUE (chave_ref, codigo_evento, num_seq_evento)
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

_SEL_NFSE: Final = (
    "SELECT chave, id_dps, versao, xml, dh_emissao, inscricao, nsu FROM nfse"
)

_LEIAUTE_EVENTO: Final = """
SELECT e.nsu, e.chave_ref, e.codigo_evento, e.xml, e.inscricao, e.num_seq_evento,
       n.versao
FROM evento AS e
LEFT JOIN nfse AS n ON n.chave = e.chave_ref
"""


class RegistroAusente(LookupError):
    """Escrita apontou para um registro que não está persistido."""

    def __init__(self, tabela: str, identificador: str) -> None:
        self.tabela = tabela
        self.identificador = identificador
        super().__init__(f"Registro ausente em {tabela}: {identificador!r}")


class EsquemaDesatualizado(RuntimeError):
    """Banco escrito por versão anterior do simulador: recrie com ``--reset``."""

    def __init__(self, versao_encontrada: int, versao_esperada: int) -> None:
        self.versao_encontrada = versao_encontrada
        self.versao_esperada = versao_esperada
        super().__init__(
            f"Esquema do banco na versão {versao_encontrada}, esperada "
            f"{versao_esperada}: apague o arquivo ou rode com --reset"
        )


def conectar(
    caminho: str | Path, *, mesma_thread: bool = True
) -> sqlite3.Connection:
    """Abre (ou cria) o banco em modo autocommit, com FKs ativas.

    ``mesma_thread=False`` é o que o composition root usa: o FastAPI executa os
    handlers síncronos no threadpool do Starlette, e a conexão criada no startup
    seria recusada pelo ``check_same_thread`` padrão do ``sqlite3``.
    """
    conexao = sqlite3.connect(
        caminho, isolation_level=None, check_same_thread=mesma_thread
    )
    conexao.execute("PRAGMA foreign_keys = ON")
    return conexao


def criar_esquema(conexao: sqlite3.Connection) -> None:
    """Cria as tabelas do simulador; idempotente e preserva linhas existentes."""
    versao = int(conexao.execute("PRAGMA user_version").fetchone()[0])
    legada = (
        conexao.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'nfse'"
        ).fetchone()
        is not None
    )
    if legada and versao != _VERSAO_ESQUEMA:
        raise EsquemaDesatualizado(versao, _VERSAO_ESQUEMA)
    conexao.executescript(_ESQUEMA)
    if versao != _VERSAO_ESQUEMA:
        conexao.execute(f"PRAGMA user_version = {_VERSAO_ESQUEMA}")


def _exigir_inscricao(inscricao: str) -> None:
    if not isinstance(inscricao, str) or not inscricao.strip():
        raise RegistroInvalido("inscricao", "deve ser texto não vazio")


def _exigir_lote(inscricao: str, nsu_apos: int, limite: int) -> None:
    """Valida o filtro de distribuição: NSU exclusivo e lote finito."""
    _exigir_inscricao(inscricao)
    if isinstance(nsu_apos, bool) or nsu_apos < 0:
        raise RegistroInvalido("nsu_apos", "deve ser inteiro não negativo")
    if isinstance(limite, bool) or limite < 1:
        raise RegistroInvalido("limite", "deve ser inteiro positivo")


def _leiaute_da_versao(versao: str) -> Leiaute:
    try:
        return _LEIAUTE_POR_VERSAO[versao]
    except KeyError:
        raise RegistroInvalido(
            "versao", f"armazenada desconhecida: {versao!r}"
        ) from None


def _nfse_da_linha(linha: tuple[Any, ...]) -> RegistroNfse:
    chave, id_dps, versao, xml, dh_emissao, inscricao, nsu = linha
    leiaute = _leiaute_da_versao(versao)
    return RegistroNfse(
        chave=Chave.parse(chave, leiaute),
        id_dps=IdDps.parse(id_dps, leiaute),
        versao=versao,
        xml=xml,
        dh_emissao=datetime.fromisoformat(dh_emissao),
        inscricao=inscricao,
        nsu=int(nsu),
    )


def _dps_da_linha(linha: tuple[Any, ...]) -> RegistroDps:
    id_dps, versao, xml, chave = linha
    return RegistroDps(
        id_dps=IdDps.parse(id_dps, _leiaute_da_versao(versao)),
        versao=versao,
        xml=xml,
        chave=(
            None if chave is None else Chave.parse(chave, _leiaute_da_versao(versao))
        ),
    )


def _evento_da_linha(linha: tuple[Any, ...]) -> RegistroEvento:
    nsu, chave_ref, codigo_evento, xml, inscricao, num_seq_evento, versao = linha
    if versao is None:
        raise RegistroAusente("nfse", chave_ref)
    return RegistroEvento(
        nsu=int(nsu),
        chave_ref=Chave.parse(chave_ref, _leiaute_da_versao(versao)),
        codigo_evento=codigo_evento,
        xml=xml,
        inscricao=inscricao,
        num_seq_evento=int(num_seq_evento),
    )


class RepositorioNfseSqlite:
    """NFS-e emitidas: comando de escrita + consultas por chave e por inscrição."""

    def __init__(self, conexao: sqlite3.Connection) -> None:
        self._conexao = conexao

    def persistir(self, registro: RegistroNfse) -> None:
        self._conexao.execute(
            "INSERT INTO nfse (chave, id_dps, versao, xml, dh_emissao, "
            "inscricao, nsu) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                registro.chave.valor,
                registro.id_dps.valor,
                registro.versao,
                registro.xml,
                registro.dh_emissao.isoformat(),
                registro.inscricao,
                registro.nsu,
            ),
        )

    def por_chave(self, chave: Chave) -> RegistroNfse | None:
        linha = self._conexao.execute(
            f"{_SEL_NFSE} WHERE chave = ?", (chave.valor,)
        ).fetchone()
        return None if linha is None else _nfse_da_linha(linha)

    def existe(self, chave: Chave) -> bool:
        linha = self._conexao.execute(
            "SELECT 1 FROM nfse WHERE chave = ?", (chave.valor,)
        ).fetchone()
        return linha is not None

    def por_inscricao(
        self, inscricao: str, nsu_apos: int, limite: int
    ) -> tuple[RegistroNfse, ...]:
        _exigir_lote(inscricao, nsu_apos, limite)
        linhas = self._conexao.execute(
            f"{_SEL_NFSE} WHERE inscricao = ? AND nsu > ? ORDER BY nsu LIMIT ?",
            (inscricao, nsu_apos, limite),
        ).fetchall()
        return tuple(_nfse_da_linha(linha) for linha in linhas)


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
    """Eventos: escrita amarrada à inscrição da NFS-e e consultas de leitura."""

    def __init__(self, conexao: sqlite3.Connection) -> None:
        self._conexao = conexao

    def persistir(self, registro: RegistroEvento) -> None:
        linha = self._conexao.execute(
            "SELECT inscricao FROM nfse WHERE chave = ?",
            (registro.chave_ref.valor,),
        ).fetchone()
        if linha is None:
            raise RegistroAusente("nfse", registro.chave_ref.valor)
        if linha[0] != registro.inscricao:
            raise RegistroInvalido(
                "inscricao", "deve ser a inscrição da NFS-e referenciada"
            )
        self._conexao.execute(
            "INSERT INTO evento (nsu, chave_ref, codigo_evento, xml, inscricao, "
            "num_seq_evento) VALUES (?, ?, ?, ?, ?, ?)",
            (
                registro.nsu,
                registro.chave_ref.valor,
                registro.codigo_evento,
                registro.xml,
                registro.inscricao,
                registro.num_seq_evento,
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
            f"{_LEIAUTE_EVENTO} WHERE e.nsu = ? ORDER BY e.id LIMIT 1", (nsu,)
        ).fetchone()
        return None if linha is None else _evento_da_linha(linha)

    def por_inscricao(
        self, inscricao: str, nsu_apos: int, limite: int
    ) -> tuple[RegistroEvento, ...]:
        _exigir_lote(inscricao, nsu_apos, limite)
        linhas = self._conexao.execute(
            f"{_LEIAUTE_EVENTO} WHERE e.inscricao = ? AND e.nsu > ? "
            "ORDER BY e.nsu LIMIT ?",
            (inscricao, nsu_apos, limite),
        ).fetchall()
        return tuple(_evento_da_linha(linha) for linha in linhas)

    def por_tipo_seq(
        self, chave: Chave, codigo_evento: str, num_seq_evento: int
    ) -> RegistroEvento | None:
        linha = self._conexao.execute(
            f"{_LEIAUTE_EVENTO} WHERE e.chave_ref = ? AND e.codigo_evento = ? "
            "AND e.num_seq_evento = ?",
            (chave.valor, codigo_evento, num_seq_evento),
        ).fetchone()
        return None if linha is None else _evento_da_linha(linha)


class SequenciaNsuSqlite:
    """NSU por inscrição: alocação atômica e consulta sem efeito colateral."""

    def __init__(self, conexao: sqlite3.Connection) -> None:
        self._conexao = conexao

    def proximo_nsu(self, inscricao: str) -> int:
        _exigir_inscricao(inscricao)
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
