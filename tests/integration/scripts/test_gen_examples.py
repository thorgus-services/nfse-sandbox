"""Testes de integração do gerador de exemplos (scripts/gen_examples.py).

O script roda como processo real, com `cwd` e `--out` em diretórios temporários vazios — sem
`certs/`/`var/` pré-existentes, então nem o banco nem os certificados do repositório são
tocados. A bancada é efêmera (RSA novo a cada execução), então o corpus é produzido **uma
única vez** por módulo e as asserções são estruturais: árvore de artefatos, XSD do leiaute,
DV da chave, `@versao` herdada, shape do request e equivalência `codec` ↔ XML de `dps/`.
Nunca se comparam bytes de assinatura nem timestamps (AD-5). Documentos fictícios.
"""

from __future__ import annotations

import json
import subprocess
import sys
import xml.etree.ElementTree as ElementTree
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pytest

from nfse_sandbox.core import codec, ids
from nfse_sandbox.core.xsd import ValidadoresXml, carregar_validadores

pytestmark = pytest.mark.integration

_RAIZ: Final = Path(__file__).resolve().parents[3]
_SCRIPT: Final = _RAIZ / "scripts" / "gen_examples.py"
_DIR_101: Final = _RAIZ / "docs" / "official" / "xsd" / "1.01"
_DIR_102: Final = _RAIZ / "docs" / "official" / "xsd" / "1.02"
_NS: Final = "{http://www.sped.fazenda.gov.br/nfse}"
_XMLDSIG: Final = "{http://www.w3.org/2000/09/xmldsig#}"
_MUNICIPIO: Final = "3550308"
_CNPJ: Final = "11222333000181"
_CPF_TOMADOR: Final = "12345678909"
_SERIE: Final = "00001"
_ALIQUOTA: Final = "5.00"

# Trânsito desta fase: (nDPS, arquivo em dps/, arquivo em nfse/, arquivo em requests/).
_EMISSOES: Final = (
    (100, "dps-101-regime-normal.xml", "nfse-101-regime-normal.xml", "emissao.json"),
    (
        200,
        "dps-101-mei-simples.xml",
        "nfse-101-mei-simples.xml",
        "emissao-mei-simples.json",
    ),
    (
        300,
        "dps-101-tomador-cpf.xml",
        "nfse-101-tomador-cpf.xml",
        "emissao-tomador-cpf.json",
    ),
)
_DPS: Final = tuple(e[1] for e in _EMISSOES)
_NFSE: Final = tuple(e[2] for e in _EMISSOES)
_REQUESTS: Final = tuple(e[3] for e in _EMISSOES)
_PARES_DE_REQUEST: Final = tuple((d, r) for _, d, _, r in _EMISSOES)


@dataclass(frozen=True)
class _Execucao:
    saida: Path
    trabalho: Path
    codigos: tuple[int, ...]


def _executar(trabalho: Path, saida: Path) -> subprocess.CompletedProcess[str]:
    trabalho.mkdir(parents=True, exist_ok=True)
    return subprocess.run(
        [sys.executable, str(_SCRIPT), "--out", str(saida)],
        cwd=trabalho,
        capture_output=True,
        text=True,
        check=False,
    )


def _nomes(dir_: Path) -> list[str]:
    return sorted(p.name for p in dir_.iterdir())


def _arvore(saida: Path) -> list[list[str]]:
    return [_nomes(saida / sub) for sub in ("dps", "nfse", "requests")]


def _esperado() -> list[list[str]]:
    return [sorted(_DPS), sorted(_NFSE), sorted(_REQUESTS)]


@pytest.fixture(scope="module")
def gerado(tmp_path_factory: pytest.TempPathFactory) -> _Execucao:
    """Executa o script duas vezes no mesmo destino (reexecução sobrescreve, AD-5).

    O corpus lido pelas asserções abaixo é o da segunda execução; o custo do RSA efêmero fica
    no setup do módulo, então nenhum teste individual passa de 1 s (design §4).
    """
    base = tmp_path_factory.mktemp("gen-examples")
    saida, trabalho = base / "exemplos", base / "trabalho"
    primeira = _executar(trabalho, saida)
    segunda = _executar(trabalho, saida)
    assert primeira.returncode == 0, primeira.stderr
    assert segunda.returncode == 0, segunda.stderr
    return _Execucao(saida, trabalho, (primeira.returncode, segunda.returncode))


@pytest.fixture(scope="module")
def validadores() -> ValidadoresXml:
    return carregar_validadores(_DIR_101, _DIR_102)


def _ler(saida: Path, *partes: str) -> str:
    return saida.joinpath(*partes).read_text(encoding="utf-8")


def _elemento(xml: str, *caminho: str) -> ElementTree.Element | None:
    """`find` a partir do elemento raiz (que é o próprio `DPS`/`NFSe`)."""
    alvo = "/".join(f"{_NS}{parte}" for parte in caminho)
    return ElementTree.fromstring(xml).find(alvo)


def _texto(xml: str, *caminho: str) -> str | None:
    achado = _elemento(xml, *caminho)
    return None if achado is None else (achado.text or "").strip()


def _chave_da_nfse(xml: str) -> str:
    inf = _elemento(xml, "infNFSe")
    assert inf is not None, "a NFS-e não traz infNFSe"
    return inf.get("Id") or ""


# ------------------------------------------------------------------------------------- árvore
def test_gen_examples_grava_dps_nfse_e_requests(gerado: _Execucao) -> None:
    assert _nomes(gerado.saida) == ["dps", "nfse", "requests"]
    assert _arvore(gerado.saida) == _esperado()


def test_gen_examples_nao_escreve_no_diretorio_de_trabalho(gerado: _Execucao) -> None:
    assert not gerado.trabalho.exists() or _nomes(gerado.trabalho) == []


# ------------------------------------------------------------------------------- DPSs 1.01
@pytest.mark.parametrize("arquivo", _DPS)
def test_cada_dps_e_assinada_e_valida_no_xsd_101(
    gerado: _Execucao, validadores: ValidadoresXml, arquivo: str
) -> None:
    xml = _ler(gerado.saida, "dps", arquivo)
    assert ElementTree.fromstring(xml).find(f"{_XMLDSIG}Signature") is not None
    validadores.validar(xml)


@pytest.mark.parametrize(("numero", "arquivo"), [(n, d) for n, d, _, _ in _EMISSOES])
def test_cada_dps_tem_o_id_da_concatenacao_oficial(
    gerado: _Execucao, numero: int, arquivo: str
) -> None:
    xml = _ler(gerado.saida, "dps", arquivo)
    inf = _elemento(xml, "infDPS")
    assert inf is not None
    assert inf.get("Id") == f"DPS{_MUNICIPIO}2{_CNPJ}{_SERIE}{numero:015d}"
    assert _texto(xml, "infDPS", "nDPS") == str(numero)


@pytest.mark.parametrize("arquivo", _DPS)
def test_cada_dps_fixa_emitente_municipio_datas_e_ambiente(
    gerado: _Execucao, arquivo: str
) -> None:
    xml = _ler(gerado.saida, "dps", arquivo)
    assert _texto(xml, "infDPS", "serie") == "1"
    assert _texto(xml, "infDPS", "tpAmb") == "2"
    assert _texto(xml, "infDPS", "dhEmi") == "2026-12-01T12:00:00-03:00"
    assert _texto(xml, "infDPS", "dCompet") == "2026-12-01"
    assert _texto(xml, "infDPS", "cLocEmi") == _MUNICIPIO
    assert _texto(xml, "infDPS", "prest", "CNPJ") == _CNPJ
    assert _texto(xml, "infDPS", "serv", "locPrest", "cLocPrestacao") == _MUNICIPIO


def test_dps_regime_normal_declarara_aliquota_parametrizada(gerado: _Execucao) -> None:
    xml = _ler(gerado.saida, "dps", "dps-101-regime-normal.xml")
    assert _texto(xml, "infDPS", "prest", "regTrib", "opSimpNac") == "1"
    assert _texto(xml, "infDPS", "valores", "trib", "tribMun", "pAliq") == _ALIQUOTA


def test_dps_mei_simples_omite_a_aliquota_para_evitar_e0625(gerado: _Execucao) -> None:
    xml = _ler(gerado.saida, "dps", "dps-101-mei-simples.xml")
    assert _texto(xml, "infDPS", "prest", "regTrib", "opSimpNac") == "2"
    assert _texto(xml, "infDPS", "valores", "trib", "tribMun", "pAliq") is None


def test_dps_tomador_cpf_carrega_o_tomador_ficticio(gerado: _Execucao) -> None:
    xml = _ler(gerado.saida, "dps", "dps-101-tomador-cpf.xml")
    assert _texto(xml, "infDPS", "toma", "CPF") == _CPF_TOMADOR


# ------------------------------------------------------------------------------------- NF-e
@pytest.mark.parametrize("arquivo", _NFSE)
def test_cada_nfse_valida_no_xsd_e_herda_a_versao(
    gerado: _Execucao, validadores: ValidadoresXml, arquivo: str
) -> None:
    xml = _ler(gerado.saida, "nfse", arquivo)
    validadores.validar(xml)
    raiz = ElementTree.fromstring(xml)
    assert raiz.tag == f"{_NS}NFSe"
    assert raiz.get("versao") == "1.01"


@pytest.mark.parametrize("arquivo", _NFSE)
def test_id_da_nfse_e_chave_com_dv_conferido_pelo_core(
    gerado: _Execucao, arquivo: str
) -> None:
    xml = _ler(gerado.saida, "nfse", arquivo)
    chave = ids.Chave.parse(_chave_da_nfse(xml), ids.Leiaute.V1_01)
    assert chave.dv_verificado
    assert chave.municipio == _MUNICIPIO


@pytest.mark.parametrize("arquivo", _NFSE)
def test_nfse_embutira_a_dps_assinada_que_a_gerou(
    gerado: _Execucao, arquivo: str
) -> None:
    xml = _ler(gerado.saida, "nfse", arquivo)
    embutida = _elemento(xml, "infNFSe", "DPS", "infDPS")
    assert embutida is not None
    assert _texto(xml, "infNFSe", "DPS", "infDPS", "prest", "CNPJ") == _CNPJ


# ---------------------------------------------------------------------------------- requests
@pytest.mark.parametrize(("dps", "corpo_do_request"), _PARES_DE_REQUEST)
def test_cada_request_tem_so_a_dps_e_decodifica_para_o_xml_de_dps(
    gerado: _Execucao, dps: str, corpo_do_request: str
) -> None:
    corpo = json.loads(_ler(gerado.saida, "requests", corpo_do_request))
    assert list(corpo) == ["dpsXmlGZipB64"]
    assert codec.decodificar(corpo["dpsXmlGZipB64"]) == _ler(gerado.saida, "dps", dps)


# ------------------------------------------------------------------------------ idempotência
def test_gen_examples_reexecuta_no_mesmo_destino_com_exit_zero(
    gerado: _Execucao,
) -> None:
    """Idempotência de execução, não de bytes (AD-5): a segunda passada sobrescreve e sai 0."""
    assert gerado.codigos == (0, 0)
    assert _arvore(gerado.saida) == _esperado()
    chave = _chave_da_nfse(_ler(gerado.saida, "nfse", _NFSE[0]))
    assert ids.Chave.parse(chave, ids.Leiaute.V1_01).dv_verificado
