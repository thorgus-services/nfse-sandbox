"""Testes de integração da persistência SQLite (core/store.py)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import pytest

from nfse_sandbox.core.ids import Chave, IdDps, Leiaute
from nfse_sandbox.core.ports import (
    DpsCommandPort,
    DpsQueryPort,
    EventoCommandPort,
    EventoQueryPort,
    NfseCommandPort,
    NfseQueryPort,
    NsuCommandPort,
    NsuQueryPort,
    RegistroDps,
    RegistroEvento,
    RegistroNfse,
)
from nfse_sandbox.core.store import (
    RegistroAusente,
    RepositorioDpsSqlite,
    RepositorioEventoSqlite,
    RepositorioNfseSqlite,
    SequenciaNsuSqlite,
    conectar,
    criar_esquema,
)

pytestmark = pytest.mark.integration

# Vetores sintéticos anonimizados (mesmos de test_ports.py): sem dado fiscal real.
CHAVE = Chave.parse(
    "NFS35503081200000000000000000000000000126120000000029", Leiaute.V1_01
)
CHAVE_102 = Chave.parse(
    "NFS355030812" + "12ABC340001991" + "0" * 22 + "A1B2" + "0", Leiaute.V1_02
)
ID_DPS = IdDps.parse("DPS" + "3550308" + "2" + "0" * 14 + "0" * 20, Leiaute.V1_01)
ID_DPS_102 = IdDps.parse(
    "DPS" + "3550308" + "2" + "12ABC340001991" + "0" * 20, Leiaute.V1_02
)
DH_EMISSAO = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
INSCRICAO = "35503081000199"


def _nfse(
    chave: Chave = CHAVE,
    id_dps: IdDps = ID_DPS,
    versao: str = "1.01",
) -> RegistroNfse:
    return RegistroNfse(
        chave=chave,
        id_dps=id_dps,
        versao=versao,
        xml=f"<NFSe>{chave.valor}</NFSe>",
        dh_emissao=DH_EMISSAO,
    )


def _dps() -> RegistroDps:
    return RegistroDps(id_dps=ID_DPS, versao="1.01", xml="<DPS/>")


def _evento(nsu: int, chave: Chave = CHAVE) -> RegistroEvento:
    return RegistroEvento(
        nsu=nsu,
        chave_ref=chave,
        codigo_evento="101101",
        xml=f"<evento nsu='{nsu}'/>",
    )


@pytest.fixture
def conexao(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    banco = conectar(tmp_path / "nfse.db")
    criar_esquema(banco)
    try:
        yield banco
    finally:
        banco.close()


def test_nfse_persistida_e_consultada_por_chave(conexao: sqlite3.Connection) -> None:
    comando: NfseCommandPort = RepositorioNfseSqlite(conexao)
    consulta: NfseQueryPort = RepositorioNfseSqlite(conexao)
    registro = _nfse()

    assert comando.persistir(registro) is None
    assert consulta.por_chave(CHAVE) == registro
    assert consulta.existe(CHAVE) is True
    assert consulta.por_chave(CHAVE_102) is None
    assert consulta.existe(CHAVE_102) is False


@pytest.mark.parametrize("versao", ["1.00", "1.01"])
def test_nfse_com_versao_100_ou_101_reconstroi_leiaute_101(
    conexao: sqlite3.Connection, versao: str
) -> None:
    registro = _nfse(versao=versao)
    RepositorioNfseSqlite(conexao).persistir(registro)

    assert RepositorioNfseSqlite(conexao).por_chave(CHAVE) == registro


def test_nfse_102_alfanumerica_preserva_leiaute_ao_reler(
    conexao: sqlite3.Connection,
) -> None:
    registro = _nfse(chave=CHAVE_102, id_dps=ID_DPS_102, versao="1.02")
    RepositorioNfseSqlite(conexao).persistir(registro)

    recuperado = RepositorioNfseSqlite(conexao).por_chave(CHAVE_102)
    assert recuperado == registro
    assert recuperado is not None
    assert recuperado.chave.leiaute is Leiaute.V1_02
    assert recuperado.id_dps.leiaute is Leiaute.V1_02


def test_dps_persistida_vinculada_e_consultada(conexao: sqlite3.Connection) -> None:
    RepositorioNfseSqlite(conexao).persistir(_nfse())
    comando: DpsCommandPort = RepositorioDpsSqlite(conexao)
    consulta: DpsQueryPort = RepositorioDpsSqlite(conexao)
    registro = _dps()

    assert comando.persistir(registro) is None
    assert consulta.por_id(ID_DPS) == registro
    assert comando.vincular_chave(ID_DPS, CHAVE) is None

    vinculado = consulta.por_id(ID_DPS)
    assert vinculado is not None
    assert vinculado.chave == CHAVE
    assert consulta.por_id(ID_DPS_102) is None


def test_vincular_chave_de_dps_inexistente_falha_alto(
    conexao: sqlite3.Connection,
) -> None:
    with pytest.raises(RegistroAusente) as erro:
        RepositorioDpsSqlite(conexao).vincular_chave(ID_DPS, CHAVE)

    assert erro.value.tabela == "dps"


def test_eventos_persistidos_e_consultados_por_nfse_e_nsu_em_ordem(
    conexao: sqlite3.Connection,
) -> None:
    RepositorioNfseSqlite(conexao).persistir(_nfse())
    comando: EventoCommandPort = RepositorioEventoSqlite(conexao)
    consulta: EventoQueryPort = RepositorioEventoSqlite(conexao)
    segundo = _evento(2)
    primeiro = _evento(1)

    assert comando.persistir(segundo) is None
    assert comando.persistir(primeiro) is None
    assert consulta.por_nfse(CHAVE) == (primeiro, segundo)
    assert consulta.por_nfse(CHAVE_102) == ()
    assert consulta.por_nsu(2) == segundo
    assert consulta.por_nsu(99) is None


def test_evento_102_reconstroi_leiaute_da_chave_referenciada(
    conexao: sqlite3.Connection,
) -> None:
    RepositorioNfseSqlite(conexao).persistir(
        _nfse(chave=CHAVE_102, id_dps=ID_DPS_102, versao="1.02")
    )
    registro = _evento(1, chave=CHAVE_102)
    RepositorioEventoSqlite(conexao).persistir(registro)

    recuperado = RepositorioEventoSqlite(conexao).por_nsu(1)
    assert recuperado == registro
    assert recuperado is not None
    assert recuperado.chave_ref.leiaute is Leiaute.V1_02


def test_consultas_nao_alteram_estado(conexao: sqlite3.Connection) -> None:
    antes = conexao.total_changes

    RepositorioNfseSqlite(conexao).por_chave(CHAVE)
    RepositorioNfseSqlite(conexao).existe(CHAVE)
    RepositorioDpsSqlite(conexao).por_id(ID_DPS)
    RepositorioEventoSqlite(conexao).por_nfse(CHAVE)
    RepositorioEventoSqlite(conexao).por_nsu(1)
    SequenciaNsuSqlite(conexao).nsu_atual(INSCRICAO)

    assert conexao.total_changes == antes


def test_nsu_monotonico_por_inscricao_sobrevive_a_reinicio(tmp_path: Path) -> None:
    caminho = tmp_path / "nfse.db"
    with closing(conectar(caminho)) as banco:
        criar_esquema(banco)
        comando: NsuCommandPort = SequenciaNsuSqlite(banco)
        consulta: NsuQueryPort = SequenciaNsuSqlite(banco)
        assert consulta.nsu_atual(INSCRICAO) == 0
        assert comando.proximo_nsu(INSCRICAO) == 1
        assert comando.proximo_nsu(INSCRICAO) == 2
        assert consulta.nsu_atual(INSCRICAO) == 2

    with closing(conectar(caminho)) as banco:
        criar_esquema(banco)
        consulta = SequenciaNsuSqlite(banco)
        comando = SequenciaNsuSqlite(banco)
        assert consulta.nsu_atual(INSCRICAO) == 2
        assert comando.proximo_nsu(INSCRICAO) == 3
        assert consulta.nsu_atual(INSCRICAO) == 3
        assert consulta.nsu_atual("35503081000198") == 0


def test_criar_esquema_e_idempotente_e_preserva_linhas(
    conexao: sqlite3.Connection,
) -> None:
    RepositorioNfseSqlite(conexao).persistir(_nfse())

    criar_esquema(conexao)
    criar_esquema(conexao)

    assert RepositorioNfseSqlite(conexao).por_chave(CHAVE) == _nfse()
    tabelas = {
        linha[0]
        for linha in conexao.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        )
    }
    assert {"nfse", "dps", "evento", "nsu"} <= tabelas


def test_recriacao_suportada_quando_o_arquivo_e_apagado(tmp_path: Path) -> None:
    caminho = tmp_path / "nfse.db"
    with closing(conectar(caminho)) as banco:
        criar_esquema(banco)
        RepositorioNfseSqlite(banco).persistir(_nfse())

    caminho.unlink()

    with closing(conectar(caminho)) as novo:
        criar_esquema(novo)
        assert RepositorioNfseSqlite(novo).existe(CHAVE) is False
        RepositorioNfseSqlite(novo).persistir(_nfse())
        assert RepositorioNfseSqlite(novo).existe(CHAVE) is True