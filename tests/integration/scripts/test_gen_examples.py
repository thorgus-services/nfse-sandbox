"""Testes de integração do gerador de exemplos (scripts/gen_examples.py).

O script roda como processo real, com `cwd` e `--out` em diretórios temporários vazios — sem
`certs/`/`var/` pré-existentes, então nem o banco nem os certificados do repositório são
tocados. A bancada é efêmera (RSA novo a cada execução), então o corpus é produzido **uma
única vez** por módulo e as asserções são estruturais: árvore de artefatos, XSD do leiaute,
DV da chave, `@versao` herdada, shape do request e equivalência `codec` ↔ XML de `dps/` ou
de `eventos/pedido-*`. Os dois eventos (`105102` e `101101`) vêm de um `pedRegEvento` assinado
porque a emissão com `subst` não gera o `105102` sozinha — `Operacao.autor_evento_fiscal` não é
ligado pelo composition root. O replay dos requests numa instância nova prova que as chaves são
reproduzíveis. Nunca se comparam bytes de assinatura nem timestamps (AD-5). Documentos fictícios.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import xml.etree.ElementTree as ElementTree
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from httpx import Response

from nfse_sandbox.app import create_app
from nfse_sandbox.certs.generate import (
    ConfiguracaoCertificado,
    MaterialCertificado,
    gerar_autoridade_certificadora,
)
from nfse_sandbox.config import Settings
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
_BASE_SEFIN: Final = "/SefinNacional"
_LITERAL_CHAVE: Final = "NFS"
_CODIGO_SUBSTITUICAO: Final = "105102"
_CODIGO_CANCELAMENTO: Final = "101101"
_NUM_SEQ_EVENTO: Final = "001"
_DHEVENTO_PEDIDO: Final = "2026-12-02T09:00:00-03:00"
_MOTIVO_SUBSTITUICAO: Final = "99"
_X_MOTIVO_SUBSTITUICAO: Final = "Substituicao sintetica de exemplo"
_MOTIVO_CANCELAMENTO: Final = "1"
_X_MOTIVO_CANCELAMENTO: Final = "Erro na emissao da NFS-e de teste"
_VALIDO_DE: Final = datetime(2020, 1, 1, tzinfo=timezone.utc)
_VALIDO_ATE: Final = datetime(2100, 1, 1, tzinfo=timezone.utc)

# Trânsito de emissão desta fase: (nDPS, dps/, nfse/, requests/).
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
    (
        400,
        "dps-101-substituicao.xml",
        "nfse-101-substituicao.xml",
        "emissao-substituicao.json",
    ),
    (500, "dps-102-numerica.xml", "nfse-102-numerica.xml", "emissao-102.json"),
)
_DPS: Final = tuple(e[1] for e in _EMISSOES)
_NFSE: Final = tuple(e[2] for e in _EMISSOES)
_REQUESTS_DE_EMISSAO: Final = tuple(e[3] for e in _EMISSOES)
_PARES_DE_EMISSAO: Final = tuple((d, r) for _, d, _, r in _EMISSOES)
_DPS_101: Final = _DPS[:4]
_NFSE_101: Final = _NFSE[:4]
_DPS_102: Final = _DPS[4]
_NFSE_102: Final = _NFSE[4]
_DPS_SEM_ASSINATURA: Final = "dps-101-sem-assinatura.xml"
_TODAS_AS_DPS: Final = (*_DPS, _DPS_SEM_ASSINATURA)
_NFSE_COM_VERSAO: Final = tuple((n, "1.01") for n in _NFSE_101) + ((_NFSE_102, "1.02"),)
_NFSE_COM_LEIAUTE: Final = tuple((n, ids.Leiaute.V1_01) for n in _NFSE_101) + (
    (_NFSE_102, ids.Leiaute.V1_02),
)

# Eventos: (código, pedido em eventos/, evento em eventos/, request).
_EVENTOS: Final = (
    (
        _CODIGO_SUBSTITUICAO,
        "pedido-substituicao-105102.xml",
        "evento-substituicao-105102.xml",
        "substituicao.json",
    ),
    (
        _CODIGO_CANCELAMENTO,
        "pedido-cancelamento-101101.xml",
        "evento-cancelamento-101101.xml",
        "cancelamento.json",
    ),
)
_PEDIDOS: Final = tuple(e[1] for e in _EVENTOS)
_EVENTOS_XML: Final = tuple(e[2] for e in _EVENTOS)
_REQUESTS_DE_EVENTO: Final = tuple(e[3] for e in _EVENTOS)
_PARES_DE_EVENTO: Final = tuple((p, r) for _, p, _, r in _EVENTOS)
_PEDIDO_SUBSTITUICAO: Final = _PEDIDOS[0]
_PEDIDO_CANCELAMENTO: Final = _PEDIDOS[1]
_EVENTO_SUBSTITUICAO: Final = _EVENTOS_XML[0]
_EVENTO_CANCELAMENTO: Final = _EVENTOS_XML[1]
_SUBSTITUICAO_DPS: Final = _DPS[3]
_SUBSTITUICAO_NFSE: Final = _NFSE[3]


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
    return [_nomes(saida / sub) for sub in ("dps", "eventos", "nfse", "requests")]


def _esperado() -> list[list[str]]:
    return [
        sorted(_TODAS_AS_DPS),
        sorted((*_PEDIDOS, *_EVENTOS_XML)),
        sorted(_NFSE),
        sorted((*_REQUESTS_DE_EMISSAO, *_REQUESTS_DE_EVENTO)),
    ]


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
    """`find` a partir do elemento raiz (que é o próprio `DPS`/`NFSe`/`evento`/`pedRegEvento`)."""
    alvo = "/".join(f"{_NS}{parte}" for parte in caminho)
    return _raiz(xml).find(alvo)


def _texto(xml: str, *caminho: str) -> str | None:
    achado = _elemento(xml, *caminho)
    return None if achado is None else (achado.text or "").strip()


def _atributo(xml: str, nome: str, *caminho: str) -> str:
    alvo = _elemento(xml, *caminho) if caminho else _raiz(xml)
    assert alvo is not None, f"{'/'.join(caminho) or 'raiz'} ausente"
    return alvo.get(nome) or ""


def _raiz(xml: str) -> ElementTree.Element:
    return ElementTree.fromstring(xml)


def _assinado(xml: str) -> bool:
    return _raiz(xml).find(f"{_XMLDSIG}Signature") is not None


def _chave_da_nfse(xml: str) -> str:
    return _atributo(xml, "Id", "infNFSe")


def _posicoes_da_nfse(saida: Path, arquivo: str) -> str:
    """As 50 posições da chave (o `Id` da NFS-e sem o literal `NFS`), como a rota as recebe."""
    return _chave_da_nfse(_ler(saida, "nfse", arquivo)).removeprefix(_LITERAL_CHAVE)


# ------------------------------------------------------------------------------------- árvore
def test_gen_examples_grava_dps_eventos_nfse_e_requests(gerado: _Execucao) -> None:
    assert _nomes(gerado.saida) == ["dps", "eventos", "nfse", "requests"]
    assert _arvore(gerado.saida) == _esperado()


def test_gen_examples_nao_escreve_no_diretorio_de_trabalho(gerado: _Execucao) -> None:
    assert not gerado.trabalho.exists() or _nomes(gerado.trabalho) == []


# ------------------------------------------------------------------------------- DPSs 1.01
@pytest.mark.parametrize("arquivo", _DPS_101)
def test_cada_dps_101_e_assinada_e_valida_no_xsd_101(
    gerado: _Execucao, validadores: ValidadoresXml, arquivo: str
) -> None:
    xml = _ler(gerado.saida, "dps", arquivo)
    assert _assinado(xml)
    validadores.validar(xml)


def test_dps_102_e_assinada_e_valida_so_no_pacote_102(
    gerado: _Execucao, validadores: ValidadoresXml
) -> None:
    """A 1.02 numérica traz o que o pacote novo exige: ``finNFSe``/``indDest``/``IBSCBS``."""
    xml = _ler(gerado.saida, "dps", _DPS_102)
    assert _assinado(xml)
    validadores.validar(xml)
    assert _atributo(xml, "versao") == "1.02"
    assert _texto(xml, "infDPS", "finNFSe") == "0"
    assert _texto(xml, "infDPS", "indDest") == "0"
    assert _elemento(xml, "infDPS", "IBSCBS", "valores", "trib", "CST") is not None


def test_dps_sem_assinatura_e_variante_101_sem_ds_signature(
    gerado: _Execucao, validadores: ValidadoresXml
) -> None:
    """AD-4: o cenário Emissor Web é a DPS da #1 sem ``ds:Signature`` (DPS-only)."""
    xml = _ler(gerado.saida, "dps", _DPS_SEM_ASSINATURA)
    assert not _assinado(xml)
    validadores.validar(xml)
    assert _atributo(xml, "versao") == "1.01"
    assert (
        _atributo(xml, "Id", "infDPS") == f"DPS{_MUNICIPIO}2{_CNPJ}{_SERIE}{100:015d}"
    )


@pytest.mark.parametrize(("numero", "arquivo"), [(n, d) for n, d, _, _ in _EMISSOES])
def test_cada_dps_tem_o_id_da_concatenacao_oficial(
    gerado: _Execucao, numero: int, arquivo: str
) -> None:
    xml = _ler(gerado.saida, "dps", arquivo)
    assert _atributo(xml, "Id", "infDPS") == (
        f"DPS{_MUNICIPIO}2{_CNPJ}{_SERIE}{numero:015d}"
    )
    assert _texto(xml, "infDPS", "nDPS") == str(numero)


@pytest.mark.parametrize("arquivo", _TODAS_AS_DPS)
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
    xml = _ler(gerado.saida, "dps", _DPS[0])
    assert _texto(xml, "infDPS", "prest", "regTrib", "opSimpNac") == "1"
    assert _texto(xml, "infDPS", "valores", "trib", "tribMun", "pAliq") == _ALIQUOTA


def test_dps_mei_simples_omite_a_aliquota_para_evitar_e0625(gerado: _Execucao) -> None:
    xml = _ler(gerado.saida, "dps", _DPS[1])
    assert _texto(xml, "infDPS", "prest", "regTrib", "opSimpNac") == "2"
    assert _texto(xml, "infDPS", "valores", "trib", "tribMun", "pAliq") is None


def test_dps_tomador_cpf_carrega_o_tomador_ficticio(gerado: _Execucao) -> None:
    xml = _ler(gerado.saida, "dps", _DPS[2])
    assert _texto(xml, "infDPS", "toma", "CPF") == _CPF_TOMADOR


def test_dps_de_substituicao_referencia_a_chave_da_nfse_um(gerado: _Execucao) -> None:
    """`E0042` exige nota já distribuída: a `chSubstda` é a chave da NFS-e #1 do corpus."""
    xml = _ler(gerado.saida, "dps", _SUBSTITUICAO_DPS)
    substituida = _posicoes_da_nfse(gerado.saida, _NFSE[0])
    assert _texto(xml, "infDPS", "subst", "chSubstda") == substituida
    assert ids.Chave.parse(f"{_LITERAL_CHAVE}{substituida}", ids.Leiaute.V1_01)


def test_dps_de_substituicao_declara_o_motivo_do_evento(gerado: _Execucao) -> None:
    """O pedido do `105102` repete o `cMotivo`/`xMotivo` que a DPS declara em `subst`."""
    xml = _ler(gerado.saida, "dps", _SUBSTITUICAO_DPS)
    assert _texto(xml, "infDPS", "subst", "cMotivo") == _MOTIVO_SUBSTITUICAO
    assert _texto(xml, "infDPS", "subst", "xMotivo") == _X_MOTIVO_SUBSTITUICAO


# ------------------------------------------------------------------------------------- NF-e
@pytest.mark.parametrize(("arquivo", "versao"), _NFSE_COM_VERSAO)
def test_cada_nfse_valida_no_xsd_e_herda_a_versao(
    gerado: _Execucao, validadores: ValidadoresXml, arquivo: str, versao: str
) -> None:
    xml = _ler(gerado.saida, "nfse", arquivo)
    validadores.validar(xml)
    assert _raiz(xml).tag == f"{_NS}NFSe"
    assert _atributo(xml, "versao") == versao


@pytest.mark.parametrize(("arquivo", "leiaute"), _NFSE_COM_LEIAUTE)
def test_id_da_nfse_e_chave_com_dv_conferido_pelo_core(
    gerado: _Execucao, arquivo: str, leiaute: ids.Leiaute
) -> None:
    chave = ids.Chave.parse(
        _chave_da_nfse(_ler(gerado.saida, "nfse", arquivo)), leiaute
    )
    assert chave.dv_verificado
    assert chave.municipio == _MUNICIPIO


@pytest.mark.parametrize("arquivo", _NFSE)
def test_nfse_embutira_a_dps_assinada_que_a_gerou(
    gerado: _Execucao, arquivo: str
) -> None:
    xml = _ler(gerado.saida, "nfse", arquivo)
    assert _elemento(xml, "infNFSe", "DPS", "infDPS") is not None
    assert _texto(xml, "infNFSe", "DPS", "infDPS", "prest", "CNPJ") == _CNPJ


# ------------------------------------------------------------------------------ pedidos
@pytest.mark.parametrize(("arquivo", "codigo"), [(p, c) for c, p, _, _ in _EVENTOS])
def test_cada_pedido_de_evento_e_assinado_valida_e_aponta_para_a_nota(
    gerado: _Execucao, validadores: ValidadoresXml, arquivo: str, codigo: str
) -> None:
    xml = _ler(gerado.saida, "eventos", arquivo)
    validadores.validar(xml)
    assert _raiz(xml).tag == f"{_NS}pedRegEvento"
    assert _atributo(xml, "versao") == "1.01"
    assert _assinado(xml)
    alvo = _posicoes_da_nfse(
        gerado.saida, _NFSE[0 if codigo == _CODIGO_SUBSTITUICAO else 1]
    )
    assert _atributo(xml, "Id", "infPedReg") == f"PRE{alvo}{codigo}"
    assert _texto(xml, "infPedReg", "chNFSe") == alvo
    assert _texto(xml, "infPedReg", "tpAmb") == "2"
    assert _texto(xml, "infPedReg", "CNPJAutor") == _CNPJ
    assert _texto(xml, "infPedReg", "dhEvento") == _DHEVENTO_PEDIDO


def test_pedido_de_substituicao_vincula_a_nfse_quatro(gerado: _Execucao) -> None:
    xml = _ler(gerado.saida, "eventos", _PEDIDO_SUBSTITUICAO)
    grupo = ("infPedReg", f"e{_CODIGO_SUBSTITUICAO}")
    assert _texto(xml, *grupo, "xDesc") == "Cancelamento de NFS-e por Substituição"
    assert _texto(xml, *grupo, "cMotivo") == _MOTIVO_SUBSTITUICAO
    assert _texto(xml, *grupo, "xMotivo") == _X_MOTIVO_SUBSTITUICAO
    assert _texto(xml, *grupo, "chSubstituta") == _posicoes_da_nfse(
        gerado.saida, _SUBSTITUICAO_NFSE
    )


def test_pedido_de_cancelamento_mira_a_nfse_dois_com_motivo_valido(
    gerado: _Execucao,
) -> None:
    """A #1 já caiu pelo `105102`, então o `101101` recai sobre a #2 (AD-3 de 008)."""
    xml = _ler(gerado.saida, "eventos", _PEDIDO_CANCELAMENTO)
    grupo = ("infPedReg", f"e{_CODIGO_CANCELAMENTO}")
    assert _texto(xml, *grupo, "xDesc") == "Cancelamento de NFS-e"
    assert _texto(xml, *grupo, "cMotivo") == _MOTIVO_CANCELAMENTO
    assert _texto(xml, *grupo, "xMotivo") == _X_MOTIVO_CANCELAMENTO
    assert _texto(xml, *grupo, "chSubstituta") is None


# ---------------------------------------------------------------------------- eventos do fisco
@pytest.mark.parametrize(
    ("codigo", "arquivo", "posicao"),
    [
        (_CODIGO_SUBSTITUICAO, _EVENTO_SUBSTITUICAO, 0),
        (_CODIGO_CANCELAMENTO, _EVENTO_CANCELAMENTO, 1),
    ],
)
def test_cada_evento_valida_no_xsd_e_carrega_a_concatenacao_oficial(
    gerado: _Execucao,
    validadores: ValidadoresXml,
    codigo: str,
    arquivo: str,
    posicao: int,
) -> None:
    xml = _ler(gerado.saida, "eventos", arquivo)
    validadores.validar(xml)
    assert _raiz(xml).tag == f"{_NS}evento"
    assert _atributo(xml, "versao") == "1.01"
    assert _assinado(xml)
    alvo = _posicoes_da_nfse(gerado.saida, _NFSE[posicao])
    assert _atributo(xml, "Id", "infEvento") == (f"EVT{alvo}{codigo}{_NUM_SEQ_EVENTO}")
    assert _texto(xml, "infEvento", "nSeqEvento") == _NUM_SEQ_EVENTO
    assert _texto(xml, "infEvento", "ambGer") == "2"
    assert _texto(xml, "infEvento", "verAplic") == "simulador-1.0"


def test_evento_de_substituicao_embutira_o_pedido_que_o_autorou(
    gerado: _Execucao,
) -> None:
    xml = _ler(gerado.saida, "eventos", _EVENTO_SUBSTITUICAO)
    embutido = ("infEvento", "pedRegEvento", "infPedReg")
    assert _texto(xml, *embutido, "chNFSe") == _posicoes_da_nfse(gerado.saida, _NFSE[0])
    assert _texto(
        xml, *embutido, f"e{_CODIGO_SUBSTITUICAO}", "chSubstituta"
    ) == _posicoes_da_nfse(gerado.saida, _SUBSTITUICAO_NFSE)


# ---------------------------------------------------------------------------------- requests
@pytest.mark.parametrize(("dps", "corpo_do_request"), _PARES_DE_EMISSAO)
def test_cada_request_de_emissao_tem_so_a_dps_e_decodifica_para_o_xml_de_dps(
    gerado: _Execucao, dps: str, corpo_do_request: str
) -> None:
    corpo = json.loads(_ler(gerado.saida, "requests", corpo_do_request))
    assert list(corpo) == ["dpsXmlGZipB64"]
    assert codec.decodificar(corpo["dpsXmlGZipB64"]) == _ler(gerado.saida, "dps", dps)


@pytest.mark.parametrize(("pedido", "corpo_do_request"), _PARES_DE_EVENTO)
def test_cada_request_de_evento_decodifica_para_o_pedido(
    gerado: _Execucao, pedido: str, corpo_do_request: str
) -> None:
    corpo = json.loads(_ler(gerado.saida, "requests", corpo_do_request))
    assert list(corpo) == ["pedidoRegistroEventoXmlGZipB64"]
    assert codec.decodificar(corpo["pedidoRegistroEventoXmlGZipB64"]) == _ler(
        gerado.saida, "eventos", pedido
    )


# ------------------------------------------------------------------------------------ replay
@dataclass(frozen=True)
class _Replay:
    """O que a instância nova respondeu ao corpus, na ordem que o examples/README.md vai ter."""

    statuses: tuple[int, ...]
    chaves: tuple[str, ...]
    status_do_evento: int
    evento: str


_ORDEM_DE_REPLAY: Final = (*_REQUESTS_DE_EMISSAO, *_REQUESTS_DE_EVENTO)
_PEDIDO_DO_REQUEST: Final = dict(zip(_REQUESTS_DE_EVENTO, _PEDIDOS, strict=True))


@pytest.fixture(scope="module")
def replay(
    script: ModuleType, gerado: _Execucao, tmp_path_factory: pytest.TempPathFactory
) -> _Replay:
    """Repete os requests do corpus numa bancada `create_app` zerada (AD-5: replayável).

    A ordem é a de dependência do corpus: #1 a #4 (a substituição precisa da #1 emitida), o
    `105102` contra a #1 e só então o cancelamento da #2. O custo dos certificados efêmeros
    fica no setup do módulo.
    """
    saida = tmp_path_factory.mktemp("replay")
    with script._bancada(saida) as bancada:
        respostas = [
            _repetir(bancada.cliente, gerado.saida, nome) for nome in _ORDEM_DE_REPLAY
        ]
        consulta = bancada.cliente.get(
            f"{_BASE_SEFIN}/nfse/{_posicoes_da_nfse(gerado.saida, _NFSE[0])}"
            f"/eventos/{_CODIGO_SUBSTITUICAO}/1"
        )
        return _Replay(
            statuses=tuple(r.status_code for r in respostas),
            chaves=tuple(_chave_acesso(r) for r in respostas[: len(_EMISSOES)]),
            status_do_evento=consulta.status_code,
            evento=_evento_decodificado(consulta),
        )


def _request_do_corpus(saida: Path, nome: str) -> dict[str, str]:
    corpo: dict[str, str] = json.loads(
        (saida / "requests" / nome).read_text(encoding="utf-8")
    )
    return corpo


def _repetir(cliente: TestClient, saida: Path, nome: str) -> Response:
    """Reproduz um request do corpus na rota que o contrato lhe dá (emissão × evento)."""
    corpo = _request_do_corpus(saida, nome)
    if "dpsXmlGZipB64" in corpo:
        return cliente.post(f"{_BASE_SEFIN}/nfse", json=corpo)
    pedido = _ler(saida, "eventos", _PEDIDO_DO_REQUEST[nome])
    return cliente.post(
        f"{_BASE_SEFIN}/nfse/{_texto(pedido, 'infPedReg', 'chNFSe')}/eventos",
        json=corpo,
    )


def _chave_acesso(resposta: Response) -> str:
    return str(resposta.json().get("chaveAcesso") or "")


def _evento_decodificado(resposta: Response) -> str:
    if resposta.status_code != 200:
        return ""
    return codec.decodificar(resposta.json()["eventoXmlGZipB64"])


def test_replay_na_instancia_nova_aceita_a_ordem_do_corpus(replay: _Replay) -> None:
    assert replay.statuses == (201,) * len(_ORDEM_DE_REPLAY)


def test_replay_na_instancia_nova_reproduz_as_chaves_do_corpus(
    replay: _Replay, gerado: _Execucao
) -> None:
    assert replay.chaves == tuple(
        _posicoes_da_nfse(gerado.saida, arquivo) for arquivo in _NFSE
    )


def test_replay_na_instancia_nova_deixa_ler_o_evento_de_substituicao(
    replay: _Replay, gerado: _Execucao, validadores: ValidadoresXml
) -> None:
    assert replay.status_do_evento == 200
    validadores.validar(replay.evento)
    assert _texto(
        replay.evento, "infEvento", "pedRegEvento", "infPedReg", "chNFSe"
    ) == _posicoes_da_nfse(gerado.saida, _NFSE[0])


# ------------------------------------------------------------------------------- fail-fast
@pytest.fixture(scope="module")
def script() -> ModuleType:
    """O script carregado em processo, para o teste que troca só o transporte HTTP."""
    especificacao = importlib.util.spec_from_file_location("gen_examples", _SCRIPT)
    assert especificacao is not None and especificacao.loader is not None
    modulo = importlib.util.module_from_spec(especificacao)
    assert modulo is not None
    especificacao.loader.exec_module(modulo)
    return modulo


@pytest.fixture(scope="module")
def assinante() -> MaterialCertificado:
    """Material de assinatura bastando para o `assinar` do script — nada é verificado aqui."""
    return gerar_autoridade_certificadora(
        ConfiguracaoCertificado("CA sintetica", _VALIDO_DE, _VALIDO_ATE)
    )


def _app_que_recusa_a_emissao() -> FastAPI:
    app = FastAPI()

    @app.post(f"{_BASE_SEFIN}/nfse")
    def recusar() -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content={
                "erros": [{"codigo": "E0014", "descricao": "Conjunto ja emitido"}]
            },
        )

    return app


@contextmanager
def _bancada_recusada(
    script: ModuleType,
    destino: Path,
    assinante: MaterialCertificado,
    validadores: ValidadoresXml,
) -> Generator[Any]:
    """A bancada real de assinatura/validação, com o transporte respondendo fora do contrato."""
    yield script._Gerador(
        TestClient(_app_que_recusa_a_emissao()), assinante, validadores, destino
    )


def test_resposta_fora_do_contrato_aborta_com_exit_um_sem_corpus_parcial(
    script: ModuleType,
    assinante: MaterialCertificado,
    validadores: ValidadoresXml,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Fail-fast (AD-3): resposta ≠ esperada → corpo no stderr, exit 1 e nada gravado."""
    saida = tmp_path / "incompleto"
    monkeypatch.setattr(
        script,
        "_bancada",
        lambda destino: _bancada_recusada(script, destino, assinante, validadores),
    )
    assert script.principal(["--out", str(saida)]) == 1
    erro = capsys.readouterr().err
    assert "esperava 201, veio 400" in erro
    assert "E0014" in erro
    assert not saida.exists()


# ------------------------------------------------------------------------ emissor web
def _dps_sem_assinatura(script: ModuleType) -> str:
    """A DPS da #1 sem assinatura — o mesmo conteúdo de `dps-101-sem-assinatura.xml`."""
    return script._dps(script._Conteudo(100))


@contextmanager
def _bancada_do_aceite(
    script: ModuleType, base: Path, *, aceita: bool
) -> Generator[TestClient]:
    """`create_app` real com o aceite de DPS sem assinatura ligado/desligado (AD-4)."""
    certs_dir = base / "certs"
    certs_dir.mkdir(parents=True)
    script._certs_efimeros(certs_dir)
    settings = Settings(
        porta=8000,
        db_path=base / "simulador.db",
        certs_dir=certs_dir,
        xsd_dir_101=_DIR_101,
        xsd_dir_102=_DIR_102,
        modo_mtls=False,
        aceita_dps_sem_assinatura=aceita,
        versao_aplicativo="simulador-1.0",
    )
    with TestClient(create_app(settings)) as cliente:
        yield cliente


def test_emissao_sem_assinatura_devolve_e0717_com_o_aceite_desligado(
    script: ModuleType, tmp_path: Path
) -> None:
    with _bancada_do_aceite(script, tmp_path / "recusa", aceita=False) as cliente:
        resposta = cliente.post(
            f"{_BASE_SEFIN}/nfse",
            json={"dpsXmlGZipB64": codec.codificar(_dps_sem_assinatura(script))},
        )
    assert resposta.status_code == 400
    assert [erro["codigo"] for erro in resposta.json()["erros"]] == ["E0717"]


def test_emissao_sem_assinatura_e_aceita_com_o_aceite_ligado(
    script: ModuleType, tmp_path: Path
) -> None:
    with _bancada_do_aceite(script, tmp_path / "aceite", aceita=True) as cliente:
        resposta = cliente.post(
            f"{_BASE_SEFIN}/nfse",
            json={"dpsXmlGZipB64": codec.codificar(_dps_sem_assinatura(script))},
        )
    assert resposta.status_code == 201
    chave = f"{_LITERAL_CHAVE}{resposta.json()['chaveAcesso']}"
    assert ids.Chave.parse(chave, ids.Leiaute.V1_01).dv_verificado


# ------------------------------------------------------------------------------ idempotência
def test_gen_examples_reexecuta_no_mesmo_destino_com_exit_zero(
    gerado: _Execucao,
) -> None:
    """Idempotência de execução, não de bytes (AD-5): a segunda passada sobrescreve e sai 0."""
    assert gerado.codigos == (0, 0)
    assert _arvore(gerado.saida) == _esperado()
    assert ids.Chave.parse(
        _chave_da_nfse(_ler(gerado.saida, "nfse", _NFSE[0])), ids.Leiaute.V1_01
    ).dv_verificado
