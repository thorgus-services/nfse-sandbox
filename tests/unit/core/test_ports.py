"""Contract tests dos ports CQS e dos registros frozen (core/ports.py)."""

from dataclasses import FrozenInstanceError
from datetime import UTC, datetime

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
    RegistroNsu,
)

pytestmark = pytest.mark.unit

# Corpo sintético anonimizado (49 posições) com resto 2 → DV 9 (feature T01).
CHAVE = Chave.parse(
    "NFS35503081200000000000000000000000000126120000000029", Leiaute.V1_01
)
ID_DPS = IdDps.parse("DPS" + "3550308" + "2" + "0" * 14 + "0" * 20, Leiaute.V1_01)
# Leiaute 1.02 com letras: DV não verificável, serve como chave distinta.
OUTRA_CHAVE = Chave.parse(
    "NFS355030812" + "12ABC340001991" + "0" * 22 + "A1B2" + "0", Leiaute.V1_02
)
DH_EMISSAO = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
INSCRICAO = "35503081000199"
OUTRA_INSCRICAO = "12345678000190"


def _chave_variantes(posicao: int, digito: str) -> Chave:
    """Chave 1.01 distinta com DV válido: troca uma posição numérica do corpo."""
    corpo = CHAVE.corpo
    return Chave.build(corpo[:posicao] + digito + corpo[posicao + 1 :], Leiaute.V1_01)


# Mesma inscrição, NFS-e diferentes (a sequência de NSU é por inscrição).
CHAVE_2 = _chave_variantes(40, "7")
CHAVE_3 = _chave_variantes(40, "8")


def _registro_nfse(
    chave: Chave = CHAVE,
    inscricao: str = INSCRICAO,
    nsu: int = 1,
) -> RegistroNfse:
    return RegistroNfse(
        chave=chave,
        id_dps=ID_DPS,
        versao="1.01",
        xml="<NFSe/>",
        dh_emissao=DH_EMISSAO,
        inscricao=inscricao,
        nsu=nsu,
    )


def _registro_dps() -> RegistroDps:
    return RegistroDps(id_dps=ID_DPS, versao="1.01", xml="<DPS/>")


def _registro_evento(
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


class InMemoryNfseRepository:
    """Fake escrito à mão: implementa comando e consulta de NFS-e."""

    def __init__(self) -> None:
        self._registros: dict[str, RegistroNfse] = {}

    def persistir(self, registro: RegistroNfse) -> None:
        self._registros[registro.chave.valor] = registro

    def por_chave(self, chave: Chave) -> RegistroNfse | None:
        return self._registros.get(chave.valor)

    def existe(self, chave: Chave) -> bool:
        return chave.valor in self._registros

    def por_inscricao(
        self, inscricao: str, nsu_apos: int, limite: int
    ) -> tuple[RegistroNfse, ...]:
        selecionados = [
            registro
            for registro in self._registros.values()
            if registro.inscricao == inscricao and registro.nsu > nsu_apos
        ]
        return tuple(sorted(selecionados, key=lambda r: r.nsu)[:limite])


class InMemoryDpsRepository:
    """Fake escrito à mão: implementa comando e consulta de DPS."""

    def __init__(self) -> None:
        self._registros: dict[str, RegistroDps] = {}

    def persistir(self, registro: RegistroDps) -> None:
        self._registros[registro.id_dps.valor] = registro

    def vincular_chave(self, id_dps: IdDps, chave: Chave) -> None:
        atual = self._registros[id_dps.valor]
        self._registros[id_dps.valor] = RegistroDps(
            id_dps=atual.id_dps,
            versao=atual.versao,
            xml=atual.xml,
            chave=chave,
        )

    def por_id(self, id_dps: IdDps) -> RegistroDps | None:
        return self._registros.get(id_dps.valor)


class InMemoryEventoRepository:
    """Fake escrito à mão: implementa comando e consulta de eventos."""

    def __init__(self) -> None:
        self._registros: list[RegistroEvento] = []

    def persistir(self, registro: RegistroEvento) -> None:
        self._registros.append(registro)

    def por_nfse(self, chave: Chave) -> tuple[RegistroEvento, ...]:
        selecionados = (r for r in self._registros if r.chave_ref == chave)
        return tuple(sorted(selecionados, key=lambda r: r.nsu))

    def por_nsu(self, nsu: int) -> RegistroEvento | None:
        return next((r for r in self._registros if r.nsu == nsu), None)

    def por_inscricao(
        self, inscricao: str, nsu_apos: int, limite: int
    ) -> tuple[RegistroEvento, ...]:
        selecionados = [
            registro
            for registro in self._registros
            if registro.inscricao == inscricao and registro.nsu > nsu_apos
        ]
        return tuple(sorted(selecionados, key=lambda r: r.nsu)[:limite])

    def por_tipo_seq(
        self, chave: Chave, codigo_evento: str, num_seq_evento: int
    ) -> RegistroEvento | None:
        return next(
            (
                registro
                for registro in self._registros
                if registro.chave_ref == chave
                and registro.codigo_evento == codigo_evento
                and registro.num_seq_evento == num_seq_evento
            ),
            None,
        )


class InMemoryNsuRepository:
    """Fake escrito à mão: sequência monotônica de NSU por inscrição."""

    def __init__(self) -> None:
        self._valores: dict[str, int] = {}

    def proximo_nsu(self, inscricao: str) -> int:
        valor = self._valores.get(inscricao, 0) + 1
        self._valores[inscricao] = valor
        return valor

    def nsu_atual(self, inscricao: str) -> int:
        return self._valores.get(inscricao, 0)


def test_nfse_command_e_query_persistem_e_consultam():
    repositorio = InMemoryNfseRepository()
    comando: NfseCommandPort = repositorio
    consulta: NfseQueryPort = repositorio
    registro = _registro_nfse()

    assert comando.persistir(registro) is None
    assert consulta.por_chave(CHAVE) == registro
    assert consulta.existe(CHAVE) is True
    assert consulta.por_chave(OUTRA_CHAVE) is None
    assert consulta.existe(OUTRA_CHAVE) is False


def test_nfse_query_por_inscricao_devolve_do_nsu_em_diante_em_ordem():
    repositorio = InMemoryNfseRepository()
    comando: NfseCommandPort = repositorio
    consulta: NfseQueryPort = repositorio
    primeiro = _registro_nfse(CHAVE, nsu=1)
    segundo = _registro_nfse(CHAVE_2, nsu=2)
    terceiro = _registro_nfse(CHAVE_3, nsu=3)

    comando.persistir(terceiro)
    comando.persistir(primeiro)
    comando.persistir(segundo)

    assert consulta.por_inscricao(INSCRICAO, 0, 10) == (primeiro, segundo, terceiro)
    assert consulta.por_inscricao(INSCRICAO, 1, 10) == (segundo, terceiro)
    assert consulta.por_inscricao(INSCRICAO, 3, 10) == ()


def test_nfse_query_por_inscricao_limita_o_lote_e_exclui_outra_inscricao():
    repositorio = InMemoryNfseRepository()
    comando: NfseCommandPort = repositorio
    consulta: NfseQueryPort = repositorio
    primeiro = _registro_nfse(CHAVE, nsu=1)
    segundo = _registro_nfse(CHAVE_2, nsu=2)
    comando.persistir(primeiro)
    comando.persistir(segundo)
    comando.persistir(_registro_nfse(OUTRA_CHAVE, OUTRA_INSCRICAO, 1))

    assert consulta.por_inscricao(INSCRICAO, 0, 1) == (primeiro,)
    assert consulta.por_inscricao(OUTRA_INSCRICAO, 0, 10) == (
        _registro_nfse(OUTRA_CHAVE, OUTRA_INSCRICAO, 1),
    )
    assert consulta.por_inscricao("98765432000111", 0, 10) == ()


def test_nfse_query_nao_grava_registro():
    repositorio = InMemoryNfseRepository()
    consulta: NfseQueryPort = repositorio

    assert consulta.por_chave(CHAVE) is None
    assert consulta.por_chave(CHAVE) is None
    assert consulta.existe(CHAVE) is False
    assert consulta.por_inscricao(INSCRICAO, 0, 10) == ()


def test_dps_command_e_query_persistem_e_vinculam_chave():
    repositorio = InMemoryDpsRepository()
    comando: DpsCommandPort = repositorio
    consulta: DpsQueryPort = repositorio

    assert comando.persistir(_registro_dps()) is None
    assert consulta.por_id(ID_DPS) == _registro_dps()
    sem_chave = consulta.por_id(ID_DPS)
    assert sem_chave is not None
    assert sem_chave.chave is None

    assert comando.vincular_chave(ID_DPS, CHAVE) is None
    vinculado = consulta.por_id(ID_DPS)
    assert vinculado is not None
    assert vinculado.chave == CHAVE


def test_evento_command_e_query_persistem_e_consultam_por_nfse_e_nsu():
    repositorio = InMemoryEventoRepository()
    comando: EventoCommandPort = repositorio
    consulta: EventoQueryPort = repositorio
    primeiro = _registro_evento(1)
    segundo = _registro_evento(2)

    assert comando.persistir(primeiro) is None
    assert comando.persistir(segundo) is None
    assert consulta.por_nfse(CHAVE) == (primeiro, segundo)
    assert consulta.por_nfse(OUTRA_CHAVE) == ()
    assert consulta.por_nsu(2) == segundo
    assert consulta.por_nsu(99) is None


def test_evento_query_por_inscricao_devolve_do_nsu_em_diante_em_ordem():
    repositorio = InMemoryEventoRepository()
    comando: EventoCommandPort = repositorio
    consulta: EventoQueryPort = repositorio
    primeiro = _registro_evento(1)
    segundo = _registro_evento(2, chave=CHAVE_2)
    terceiro = _registro_evento(3, chave=CHAVE_3)

    comando.persistir(terceiro)
    comando.persistir(primeiro)
    comando.persistir(segundo)

    assert consulta.por_inscricao(INSCRICAO, 1, 10) == (segundo, terceiro)
    assert consulta.por_inscricao(INSCRICAO, 0, 2) == (primeiro, segundo)
    assert consulta.por_inscricao(OUTRA_INSCRICAO, 0, 10) == ()


def test_evento_query_por_tipo_seq_filtra_por_chave_tipo_e_sequencial():
    repositorio = InMemoryEventoRepository()
    comando: EventoCommandPort = repositorio
    consulta: EventoQueryPort = repositorio
    cancelamento = _registro_evento(2, num_seq_evento=1)
    outro_seq = _registro_evento(3, num_seq_evento=2)
    outro_tipo = _registro_evento(4, codigo_evento="105102", num_seq_evento=1)

    comando.persistir(cancelamento)
    comando.persistir(outro_seq)
    comando.persistir(outro_tipo)

    assert consulta.por_tipo_seq(CHAVE, "101101", 1) == cancelamento
    assert consulta.por_tipo_seq(CHAVE, "101101", 2) == outro_seq
    assert consulta.por_tipo_seq(CHAVE, "105102", 1) == outro_tipo
    assert consulta.por_tipo_seq(CHAVE, "101101", 9) is None
    assert consulta.por_tipo_seq(CHAVE_2, "101101", 1) is None


def test_evento_query_nao_grava_registro():
    repositorio = InMemoryEventoRepository()
    consulta: EventoQueryPort = repositorio

    assert consulta.por_nfse(CHAVE) == ()
    assert consulta.por_nsu(1) is None
    assert consulta.por_inscricao(INSCRICAO, 0, 10) == ()
    assert consulta.por_tipo_seq(CHAVE, "101101", 1) is None
    assert consulta.por_nfse(CHAVE) == ()


def test_nsu_de_evento_nao_identifica_globalmente_a_linha():
    repositorio = InMemoryEventoRepository()
    comando: EventoCommandPort = repositorio
    consulta: EventoQueryPort = repositorio
    meu = _registro_evento(1, inscricao=INSCRICAO)
    do_vizinho = _registro_evento(1, chave=OUTRA_CHAVE, inscricao=OUTRA_INSCRICAO)

    assert meu != do_vizinho
    assert comando.persistir(meu) is None
    assert comando.persistir(do_vizinho) is None
    assert consulta.por_inscricao(INSCRICAO, 0, 10) == (meu,)
    assert consulta.por_inscricao(OUTRA_INSCRICAO, 0, 10) == (do_vizinho,)


def test_nsu_command_e_query_alocam_de_forma_monotonica_por_inscricao():
    repositorio = InMemoryNsuRepository()
    comando: NsuCommandPort = repositorio
    consulta: NsuQueryPort = repositorio
    inscricao = INSCRICAO
    outra = OUTRA_INSCRICAO

    assert consulta.nsu_atual(inscricao) == 0
    assert comando.proximo_nsu(inscricao) == 1
    assert comando.proximo_nsu(inscricao) == 2
    assert consulta.nsu_atual(inscricao) == 2
    assert consulta.nsu_atual(outra) == 0


def test_nsu_query_nao_aloca_nsu():
    repositorio = InMemoryNsuRepository()
    consulta: NsuQueryPort = repositorio

    assert consulta.nsu_atual(INSCRICAO) == 0
    assert consulta.nsu_atual(INSCRICAO) == 0


def test_registros_reutilizam_value_objects_de_ids():
    registro = _registro_nfse()

    assert isinstance(registro.chave, Chave)
    assert isinstance(registro.id_dps, IdDps)
    assert isinstance(_registro_evento(1).chave_ref, Chave)


def test_registro_nfse_rejeita_xml_vazio():
    with pytest.raises(RegistroInvalido) as erro:
        RegistroNfse(
            chave=CHAVE,
            id_dps=ID_DPS,
            versao="1.01",
            xml="  ",
            dh_emissao=DH_EMISSAO,
            inscricao=INSCRICAO,
            nsu=1,
        )
    assert erro.value.campo == "xml"


@pytest.mark.parametrize("inscricao", ["", "   ", None])
def test_registro_nfse_rejeita_inscricao_vazia(inscricao: str) -> None:
    with pytest.raises(RegistroInvalido) as erro:
        _registro_nfse(inscricao=inscricao)  # type: ignore[arg-type]
    assert erro.value.campo == "inscricao"


@pytest.mark.parametrize("nsu", [0, -1])
def test_registro_nfse_rejeita_nsu_nao_positivo(nsu: int) -> None:
    with pytest.raises(RegistroInvalido) as erro:
        _registro_nfse(nsu=nsu)
    assert erro.value.campo == "nsu"


def test_registro_evento_rejeita_nsu_nao_positivo():
    with pytest.raises(RegistroInvalido) as erro:
        _registro_evento(0)
    assert erro.value.campo == "nsu"


@pytest.mark.parametrize("num_seq_evento", [0, -1])
def test_registro_evento_rejeita_num_seq_evento_nao_positivo(
    num_seq_evento: int,
) -> None:
    # 1.01/1.02 tiposEventos.xsd: "nSeqEvento = 001" para evento único.
    with pytest.raises(RegistroInvalido) as erro:
        _registro_evento(1, num_seq_evento=num_seq_evento)
    assert erro.value.campo == "num_seq_evento"


def test_registro_evento_rejeita_inscricao_vazia():
    with pytest.raises(RegistroInvalido) as erro:
        _registro_evento(1, inscricao="")
    assert erro.value.campo == "inscricao"


def test_registro_evento_rejeita_codigo_evento_vazio():
    with pytest.raises(RegistroInvalido) as erro:
        _registro_evento(1, codigo_evento=" ")
    assert erro.value.campo == "codigo_evento"


def test_registro_nsu_rejeita_valor_negativo():
    with pytest.raises(RegistroInvalido) as erro:
        RegistroNsu(inscricao=INSCRICAO, valor=-1)
    assert erro.value.campo == "valor"


def test_registros_sao_imutaveis():
    registro = _registro_nfse()
    evento = _registro_evento(1)
    campo_xml = "xml"
    campo_versao = "versao"
    campo_nsu = "nsu"
    campo_seq = "num_seq_evento"

    with pytest.raises(FrozenInstanceError):
        setattr(registro, campo_xml, "<outro/>")
    with pytest.raises(FrozenInstanceError):
        setattr(_registro_dps(), campo_versao, "1.02")
    with pytest.raises(FrozenInstanceError):
        setattr(registro, campo_nsu, 99)
    with pytest.raises(FrozenInstanceError):
        setattr(evento, campo_seq, 99)
