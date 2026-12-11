"""Testes de integração da validação XSD dual (core/xsd.py)."""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

import pytest

from nfse_sandbox.core.xsd import (
    PatchXsdInesperado,
    SchemaInvalido,
    ValidadoresXml,
    carregar_validadores,
)

pytestmark = pytest.mark.integration

_RAIZ_REPOSITORIO = Path(__file__).resolve().parents[3]
_DIR_101 = _RAIZ_REPOSITORIO / "docs" / "official" / "xsd" / "1.01"
_DIR_102 = _RAIZ_REPOSITORIO / "docs" / "official" / "xsd" / "1.02"
_NAMESPACE = "http://www.sped.fazenda.gov.br/nfse"
_PADRAO_DEFEITUOSO = 'value="^0{0,4}\\d{1,5}$"'
_ARQUIVO_TIPOS_SIMPLES_101 = "tiposSimples_v1.01.xsd"


@pytest.fixture(scope="module")
def validadores() -> ValidadoresXml:
    return carregar_validadores(_DIR_101, _DIR_102)


def _id_dps(serie: str) -> str:
    return f"DPS3550308{'1'}{'0' * 14}{int(serie):05d}{1:015d}"


def _dps(versao: str | None = None, serie: str = "1") -> str:
    atributo = f' versao="{versao}"' if versao is not None else ""
    fin_nfse = "<finNFSe>0</finNFSe>" if versao == "1.02" else ""
    ind_dest = "<indDest>0</indDest>" if versao == "1.02" else ""
    return (
        f'<DPS xmlns="{_NAMESPACE}"{atributo}>'
        f'<infDPS Id="{_id_dps(serie)}">'
        "<tpAmb>2</tpAmb>"
        "<dhEmi>2026-01-01T00:00:00-03:00</dhEmi>"
        "<verAplic>1.0</verAplic>"
        f"<serie>{serie}</serie>"
        "<nDPS>1</nDPS>"
        "<dCompet>2026-01-01</dCompet>"
        "<tpEmit>1</tpEmit>"
        f"{fin_nfse}"
        "<cLocEmi>3550308</cLocEmi>"
        "<prest><CNPJ>00000000000000</CNPJ>"
        "<regTrib><opSimpNac>1</opSimpNac><regEspTrib>0</regEspTrib></regTrib>"
        "</prest>"
        f"{ind_dest}"
        "<serv><locPrest><cLocPrestacao>3550308</cLocPrestacao></locPrest>"
        "<cServ><cTribNac>010101</cTribNac>"
        "<xDescServ>Servico sintetico de exemplo</xDescServ></cServ></serv>"
        "<valores><vServPrest><vServ>100.00</vServ></vServPrest>"
        "<trib><tribMun><tribISSQN>1</tribISSQN>"
        "<tpRetISSQN>1</tpRetISSQN></tribMun>"
        "<totTrib><indTotTrib>0</indTotTrib></totTrib></trib></valores>"
        "</infDPS></DPS>"
    )


def _checksums_dos_xsds() -> dict[str, str]:
    return {
        str(caminho.relative_to(_RAIZ_REPOSITORIO)): hashlib.sha256(
            caminho.read_bytes()
        ).hexdigest()
        for diretorio in (_DIR_101, _DIR_102)
        for caminho in sorted(diretorio.iterdir())
    }


def test_validar_dps_1_01_aceita_serie_sem_zeros_a_esquerda(validadores):
    validadores.validar(_dps("1.01", serie="99999"))


def test_validar_dps_1_00_usa_pacote_1_01(validadores):
    validadores.validar(_dps("1.00", serie="99999"))


def test_validar_dps_1_02_aceita_serie_valida(validadores):
    validadores.validar(_dps("1.02", serie="1"))


def test_validar_dps_1_02_rejeita_serie_99999(validadores):
    with pytest.raises(SchemaInvalido) as erro:
        validadores.validar(_dps("1.02", serie="99999"))
    assert erro.value.codigo == "E1235"


@pytest.mark.parametrize("versao", [None, "9.99"])
def test_validar_versao_ausente_ou_desconhecida_carrega_e1235(
    validadores, versao
):
    with pytest.raises(SchemaInvalido) as erro:
        validadores.validar(_dps(versao))
    assert erro.value.codigo == "E1235"


def test_validar_documento_invalido_carrega_e1235(validadores):
    invalido = _dps("1.01").replace("00000000000000", "CNPJ-INVALIDO")
    with pytest.raises(SchemaInvalido) as erro:
        validadores.validar(invalido)
    assert erro.value.codigo == "E1235"


def test_validar_elemento_raiz_sem_schema_carrega_e1235(validadores):
    with pytest.raises(SchemaInvalido) as erro:
        validadores.validar(f'<Outro xmlns="{_NAMESPACE}" versao="1.01"/>')
    assert erro.value.codigo == "E1235"


def test_carregamento_e_validacao_nao_alteram_bytes_dos_xsds():
    antes = _checksums_dos_xsds()
    validadores = carregar_validadores(_DIR_101, _DIR_102)
    validadores.validar(_dps("1.01", serie="99999"))
    validadores.validar(_dps("1.02"))
    assert _checksums_dos_xsds() == antes
    tipos_simples = (_DIR_101 / _ARQUIVO_TIPOS_SIMPLES_101).read_text(
        encoding="utf-8"
    )
    assert _PADRAO_DEFEITUOSO in tipos_simples


def test_patch_divergente_falha_alto(tmp_path):
    copia = tmp_path / "1.01"
    shutil.copytree(_DIR_101, copia)
    tipos_simples = copia / _ARQUIVO_TIPOS_SIMPLES_101
    tipos_simples.write_text(
        tipos_simples.read_text(encoding="utf-8").replace(
            "^0{0,4}\\d{1,5}$", "0{0,4}[0-9]{1,5}"
        ),
        encoding="utf-8",
    )
    with pytest.raises(PatchXsdInesperado) as erro:
        carregar_validadores(copia, _DIR_102)
    assert erro.value.ocorrencias == 0