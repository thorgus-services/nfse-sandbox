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
CHAVE = Chave.parse("NFS35503081200000000000000000000000000126120000000029", Leiaute.V1_01)
ID_DPS = IdDps.parse("DPS" + "3550308" + "2" + "0" * 14 + "0" * 20, Leiaute.V1_01)
# Leiaute 1.02 com letras: DV não verificável, serve como chave distinta.
OUTRA_CHAVE = Chave.parse(
    "NFS355030812" + "12ABC340001991" + "0" * 22 + "A1B2" + "0", Leiaute.V1_02
)
DH_EMISSAO = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)


def _registro_nfse(chave: Chave = CHAVE) -> RegistroNfse:
    return RegistroNfse(
        chave=chave,
        id_dps=ID_DPS,
        versao="1.01",
        xml="<NFSe/>",
        dh_emissao=DH_EMISSAO,
    )


def _registro_dps() -> RegistroDps:
    return RegistroDps(id_dps=ID_DPS, versao="1.01", xml="<DPS/>")


def _registro_evento(nsu: int, chave: Chave = CHAVE) -> RegistroEvento:
    return RegistroEvento(
        nsu=nsu, chave_ref=chave, codigo_evento="101101", xml="<evento/>"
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
        return tuple(r for r in self._registros if r.chave_ref == chave)

    def por_nsu(self, nsu: int) -> RegistroEvento | None:
        return next((r for r in self._registros if r.nsu == nsu), None)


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


def test_nfse_query_nao_grava_registro():
    repositorio = InMemoryNfseRepository()
    consulta: NfseQueryPort = repositorio

    assert consulta.por_chave(CHAVE) is None
    assert consulta.por_chave(CHAVE) is None
    assert consulta.existe(CHAVE) is False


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


def test_evento_query_nao_grava_registro():
    repositorio = InMemoryEventoRepository()
    consulta: EventoQueryPort = repositorio

    assert consulta.por_nfse(CHAVE) == ()
    assert consulta.por_nsu(1) is None
    assert consulta.por_nfse(CHAVE) == ()


def test_nsu_command_e_query_alocam_de_forma_monotonica_por_inscricao():
    repositorio = InMemoryNsuRepository()
    comando: NsuCommandPort = repositorio
    consulta: NsuQueryPort = repositorio
    inscricao = "35503081000199"
    outra = "35503081000198"

    assert consulta.nsu_atual(inscricao) == 0
    assert comando.proximo_nsu(inscricao) == 1
    assert comando.proximo_nsu(inscricao) == 2
    assert consulta.nsu_atual(inscricao) == 2
    assert consulta.nsu_atual(outra) == 0


def test_nsu_query_nao_aloca_nsu():
    repositorio = InMemoryNsuRepository()
    consulta: NsuQueryPort = repositorio

    assert consulta.nsu_atual("35503081000199") == 0
    assert consulta.nsu_atual("35503081000199") == 0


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
        )
    assert erro.value.campo == "xml"


def test_registro_evento_rejeita_nsu_negativo():
    with pytest.raises(RegistroInvalido) as erro:
        _registro_evento(-1)
    assert erro.value.campo == "nsu"


def test_registro_nsu_rejeita_valor_negativo():
    with pytest.raises(RegistroInvalido) as erro:
        RegistroNsu(inscricao="35503081000199", valor=-1)
    assert erro.value.campo == "valor"


def test_registros_sao_imutaveis():
    registro = _registro_nfse()
    campo_xml = "xml"
    campo_versao = "versao"

    with pytest.raises(FrozenInstanceError):
        setattr(registro, campo_xml, "<outro/>")
    with pytest.raises(FrozenInstanceError):
        setattr(_registro_dps(), campo_versao, "1.02")