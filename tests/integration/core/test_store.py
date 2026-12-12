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
    RegistroInvalido,
    RegistroNfse,
)
from nfse_sandbox.core.store import (
    EsquemaDesatualizado,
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
OUTRA_INSCRICAO = "12345678000190"

# Esquema entregue pela 004: sem nsu/inscricao na NFS-e e com nsu como PK global.
_ESQUEMA_004 = """
CREATE TABLE nfse (
    chave TEXT PRIMARY KEY,
    id_dps TEXT NOT NULL,
    versao TEXT NOT NULL,
    xml TEXT NOT NULL,
    dh_emissao TEXT NOT NULL
);
CREATE TABLE evento (
    nsu INTEGER PRIMARY KEY,
    chave_ref TEXT NOT NULL,
    codigo_evento TEXT NOT NULL,
    xml TEXT NOT NULL
);
"""


def _chave_variantes(posicao: int, digito: str) -> Chave:
    """Chave 1.01 distinta com DV válido: troca uma posição numérica do corpo."""
    corpo = CHAVE.corpo
    return Chave.build(corpo[:posicao] + digito + corpo[posicao + 1 :], Leiaute.V1_01)


CHAVE_2 = _chave_variantes(40, "7")
CHAVE_3 = _chave_variantes(40, "8")


def _nfse(
    chave: Chave = CHAVE,
    id_dps: IdDps = ID_DPS,
    versao: str = "1.01",
    inscricao: str = INSCRICAO,
    nsu: int = 1,
) -> RegistroNfse:
    return RegistroNfse(
        chave=chave,
        id_dps=id_dps,
        versao=versao,
        xml=f"<NFSe>{chave.valor}</NFSe>",
        dh_emissao=DH_EMISSAO,
        inscricao=inscricao,
        nsu=nsu,
    )


def _dps() -> RegistroDps:
    return RegistroDps(id_dps=ID_DPS, versao="1.01", xml="<DPS/>")


def _evento(
    nsu: int,
    chave: Chave = CHAVE,
    inscricao: str = INSCRICAO,
    num_seq_evento: int = 1,
    codigo_evento: str = "101101",
) -> RegistroEvento:
    return RegistroEvento(
        nsu=nsu,
        chave_ref=chave,
        codigo_evento=codigo_evento,
        xml=f"<evento nsu='{nsu}'/>",
        inscricao=inscricao,
        num_seq_evento=num_seq_evento,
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


def test_nfse_preserva_inscricao_e_nsu_entre_reaberturas(tmp_path: Path) -> None:
    caminho = tmp_path / "nfse.db"
    registro = _nfse(CHAVE_2, nsu=7)
    with closing(conectar(caminho)) as banco:
        criar_esquema(banco)
        RepositorioNfseSqlite(banco).persistir(registro)

    with closing(conectar(caminho)) as banco:
        criar_esquema(banco)
        recuperado = RepositorioNfseSqlite(banco).por_chave(CHAVE_2)

    assert recuperado == registro
    assert recuperado is not None
    assert (recuperado.inscricao, recuperado.nsu) == (INSCRICAO, 7)


def test_nfse_por_inscricao_devolve_do_nsu_em_diante_em_ordem(
    conexao: sqlite3.Connection,
) -> None:
    comando: NfseCommandPort = RepositorioNfseSqlite(conexao)
    consulta: NfseQueryPort = RepositorioNfseSqlite(conexao)
    primeiro = _nfse(CHAVE, nsu=1)
    segundo = _nfse(CHAVE_2, nsu=2)
    terceiro = _nfse(CHAVE_3, nsu=3)

    comando.persistir(terceiro)
    comando.persistir(primeiro)
    comando.persistir(segundo)

    assert consulta.por_inscricao(INSCRICAO, 0, 10) == (primeiro, segundo, terceiro)
    assert consulta.por_inscricao(INSCRICAO, 1, 10) == (segundo, terceiro)
    assert consulta.por_inscricao(INSCRICAO, 3, 10) == ()


def test_nfse_por_inscricao_limita_o_lote_e_exclui_outra_inscricao(
    conexao: sqlite3.Connection,
) -> None:
    comando: NfseCommandPort = RepositorioNfseSqlite(conexao)
    consulta: NfseQueryPort = RepositorioNfseSqlite(conexao)
    meu = _nfse(CHAVE, nsu=1)
    do_vizinho = _nfse(
        CHAVE_2,
        IdDps.parse(ID_DPS.valor[:-1] + "7", Leiaute.V1_01),
        nsu=1,
        inscricao=OUTRA_INSCRICAO,
    )

    comando.persistir(meu)
    comando.persistir(do_vizinho)

    assert consulta.por_inscricao(INSCRICAO, 0, 1) == (meu,)
    assert consulta.por_inscricao(OUTRA_INSCRICAO, 0, 10) == (do_vizinho,)
    assert consulta.por_inscricao("98765432000111", 0, 10) == ()


@pytest.mark.parametrize(("nsu_apos", "limite"), [(0, 0), (0, -1), (-1, 10)])
def test_nfse_por_inscricao_rejeita_parametros_de_lote_invalidos(
    conexao: sqlite3.Connection, nsu_apos: int, limite: int
) -> None:
    with pytest.raises(RegistroInvalido):
        RepositorioNfseSqlite(conexao).por_inscricao(INSCRICAO, nsu_apos, limite)


def test_nfse_por_inscricao_rejeita_inscricao_vazia(
    conexao: sqlite3.Connection,
) -> None:
    with pytest.raises(RegistroInvalido) as erro:
        RepositorioNfseSqlite(conexao).por_inscricao("  ", 0, 10)

    assert erro.value.campo == "inscricao"


def test_nfse_nsu_nao_se_repete_na_mesma_inscricao(
    conexao: sqlite3.Connection,
) -> None:
    comando: NfseCommandPort = RepositorioNfseSqlite(conexao)
    comando.persistir(_nfse(CHAVE, nsu=1))

    with pytest.raises(sqlite3.IntegrityError):
        comando.persistir(_nfse(CHAVE_2, nsu=1))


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
    segundo = _evento(2, num_seq_evento=2)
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


def test_evento_por_inscricao_devolve_do_nsu_em_diante_em_ordem(
    conexao: sqlite3.Connection,
) -> None:
    RepositorioNfseSqlite(conexao).persistir(_nfse(CHAVE))
    RepositorioNfseSqlite(conexao).persistir(_nfse(CHAVE_2, nsu=2))
    RepositorioNfseSqlite(conexao).persistir(_nfse(CHAVE_3, nsu=3))
    comando: EventoCommandPort = RepositorioEventoSqlite(conexao)
    consulta: EventoQueryPort = RepositorioEventoSqlite(conexao)
    primeiro = _evento(1)
    segundo = _evento(2, chave=CHAVE_2)
    terceiro = _evento(3, chave=CHAVE_3)

    comando.persistir(terceiro)
    comando.persistir(primeiro)
    comando.persistir(segundo)

    assert consulta.por_inscricao(INSCRICAO, 1, 10) == (segundo, terceiro)
    assert consulta.por_inscricao(INSCRICAO, 0, 2) == (primeiro, segundo)
    assert consulta.por_inscricao(OUTRA_INSCRICAO, 0, 10) == ()


def test_evento_por_inscricao_rejeita_parametros_de_lote_invalidos(
    conexao: sqlite3.Connection,
) -> None:
    with pytest.raises(RegistroInvalido):
        RepositorioEventoSqlite(conexao).por_inscricao(INSCRICAO, 0, 0)


def test_evento_por_tipo_seq_filtra_por_chave_tipo_e_sequencial(
    conexao: sqlite3.Connection,
) -> None:
    RepositorioNfseSqlite(conexao).persistir(_nfse())
    comando: EventoCommandPort = RepositorioEventoSqlite(conexao)
    consulta: EventoQueryPort = RepositorioEventoSqlite(conexao)
    cancelamento = _evento(1)
    reemissao = _evento(2, num_seq_evento=2)
    substituicao = _evento(3, codigo_evento="105102")

    comando.persistir(cancelamento)
    comando.persistir(reemissao)
    comando.persistir(substituicao)

    assert consulta.por_tipo_seq(CHAVE, "101101", 1) == cancelamento
    assert consulta.por_tipo_seq(CHAVE, "101101", 2) == reemissao
    assert consulta.por_tipo_seq(CHAVE, "105102", 1) == substituicao
    assert consulta.por_tipo_seq(CHAVE, "101101", 9) is None
    assert consulta.por_tipo_seq(CHAVE_2, "101101", 1) is None


def test_evento_nao_se_confunde_entre_inscricoes_com_o_mesmo_nsu(
    conexao: sqlite3.Connection,
) -> None:
    RepositorioNfseSqlite(conexao).persistir(_nfse(CHAVE, nsu=1))
    RepositorioNfseSqlite(conexao).persistir(
        _nfse(
            CHAVE_2,
            IdDps.parse(ID_DPS.valor[:-1] + "7", Leiaute.V1_01),
            nsu=1,
            inscricao=OUTRA_INSCRICAO,
        )
    )
    comando: EventoCommandPort = RepositorioEventoSqlite(conexao)
    consulta: EventoQueryPort = RepositorioEventoSqlite(conexao)
    meu = _evento(1)
    do_vizinho = _evento(1, chave=CHAVE_2, inscricao=OUTRA_INSCRICAO)

    assert comando.persistir(meu) is None
    assert comando.persistir(do_vizinho) is None
    assert consulta.por_inscricao(INSCRICAO, 0, 10) == (meu,)
    assert consulta.por_inscricao(OUTRA_INSCRICAO, 0, 10) == (do_vizinho,)
    # Sem a inscrição, o NSU não identifica a linha: devolve o evento mais antigo.
    assert consulta.por_nsu(1) == meu


def test_evento_nico_por_inscricao_e_nsu(conexao: sqlite3.Connection) -> None:
    RepositorioNfseSqlite(conexao).persistir(_nfse(CHAVE))
    RepositorioNfseSqlite(conexao).persistir(_nfse(CHAVE_2, nsu=2))
    comando: EventoCommandPort = RepositorioEventoSqlite(conexao)
    comando.persistir(_evento(1))

    with pytest.raises(sqlite3.IntegrityError):
        comando.persistir(_evento(1, chave=CHAVE_2))


def test_evento_nico_por_chave_tipo_e_sequencial(conexao: sqlite3.Connection) -> None:
    # tiposEventos.xsd: nSeqEvento é o "sequencial do evento para o mesmo tipo".
    RepositorioNfseSqlite(conexao).persistir(_nfse(CHAVE))
    comando: EventoCommandPort = RepositorioEventoSqlite(conexao)
    comando.persistir(_evento(1))

    with pytest.raises(sqlite3.IntegrityError):
        comando.persistir(_evento(2))


def test_evento_de_inscricao_diversa_da_nfse_referenciada_falha_alto(
    conexao: sqlite3.Connection,
) -> None:
    RepositorioNfseSqlite(conexao).persistir(_nfse(CHAVE))

    with pytest.raises(RegistroInvalido) as erro:
        RepositorioEventoSqlite(conexao).persistir(
            _evento(1, inscricao=OUTRA_INSCRICAO)
        )

    assert erro.value.campo == "inscricao"


def test_evento_de_nfse_inexistente_falha_alto(conexao: sqlite3.Connection) -> None:
    with pytest.raises(RegistroAusente) as erro:
        RepositorioEventoSqlite(conexao).persistir(_evento(1))

    assert erro.value.tabela == "nfse"


def test_consultas_nao_alteram_estado(conexao: sqlite3.Connection) -> None:
    antes = conexao.total_changes

    RepositorioNfseSqlite(conexao).por_chave(CHAVE)
    RepositorioNfseSqlite(conexao).existe(CHAVE)
    RepositorioNfseSqlite(conexao).por_inscricao(INSCRICAO, 0, 10)
    RepositorioDpsSqlite(conexao).por_id(ID_DPS)
    RepositorioEventoSqlite(conexao).por_nfse(CHAVE)
    RepositorioEventoSqlite(conexao).por_nsu(1)
    RepositorioEventoSqlite(conexao).por_inscricao(INSCRICAO, 0, 10)
    RepositorioEventoSqlite(conexao).por_tipo_seq(CHAVE, "101101", 1)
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
        assert consulta.nsu_atual(OUTRA_INSCRICAO) == 0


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


def test_criar_esquema_em_banco_da_versao_anterior_falha_alto(
    tmp_path: Path,
) -> None:
    caminho = tmp_path / "nfse-004.db"
    with closing(conectar(caminho)) as banco:
        banco.executescript(_ESQUEMA_004)

    with (
        closing(conectar(caminho)) as banco,
        pytest.raises(EsquemaDesatualizado) as erro,
    ):
        criar_esquema(banco)

    assert erro.value.versao_esperada > erro.value.versao_encontrada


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
