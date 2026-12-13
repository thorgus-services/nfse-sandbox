"""Testes do corpus commitado em ``examples/`` — só parse e XSD, sem RSA.

O gerador (``scripts/gen_examples.py``) já é provado em
``tests/integration/scripts/test_gen_examples.py``; aqui o alvo é o material versionado que o
usuário reproduz. Por isso nenhuma bancada é montada: cada XML é lido do disco e validado pelo
pacote XSD escolhido no ``@versao`` da raiz (``core.xsd``), e os ``requests/`` são decodificados
com ``core.codec``.

A validação cruzada prova que os pacotes são mutuamente exclusivos: uma NFS-e 1.02 é rejeitada
pelo pacote 1.01 e uma 1.01 pelo 1.02 (o ``TVerNFSe`` de cada pacote só aceita a própria
versão). Nunca se comparam bytes de assinatura nem timestamps: o ``nfse/``/``eventos/`` são
snapshots de uma bancada com RSA efêmero (AD-5), e o que é determinístico — chaves, Ids e o
``requests/`` — é o que estas asserções cobrem.
"""

from __future__ import annotations

import json
import xml.etree.ElementTree as ElementTree
from pathlib import Path
from typing import Final

import pytest
from lxml import etree  # type: ignore  # lxml 6 não publica stubs (sem py.typed)

from nfse_sandbox.core import codec, ids
from nfse_sandbox.core.xsd import ValidadoresXml, carregar_validadores

pytestmark = pytest.mark.integration

_RAIZ: Final = Path(__file__).resolve().parents[3]
_EXEMPLOS: Final = _RAIZ / "examples"
_DIR_101: Final = _RAIZ / "docs" / "official" / "xsd" / "1.01"
_DIR_102: Final = _RAIZ / "docs" / "official" / "xsd" / "1.02"
_NS: Final = "{http://www.sped.fazenda.gov.br/nfse}"
_LITERAL_CHAVE: Final = "NFS"
_MUNICIPIO: Final = "3550308"
_NUM_SEQ_EVENTO: Final = "001"

# Corpus em dps/: (arquivo, leiaute).
_DPS: Final = (
    ("dps-101-regime-normal.xml", ids.Leiaute.V1_01),
    ("dps-101-mei-simples.xml", ids.Leiaute.V1_01),
    ("dps-101-tomador-cpf.xml", ids.Leiaute.V1_01),
    ("dps-101-substituicao.xml", ids.Leiaute.V1_01),
    ("dps-102-numerica.xml", ids.Leiaute.V1_02),
    ("dps-101-sem-assinatura.xml", ids.Leiaute.V1_01),
)
# Corpus em nfse/: (arquivo, leiaute). O índice 0 é a nota substituída; o 1 é a cancelada.
_NFSE: Final = (
    ("nfse-101-regime-normal.xml", ids.Leiaute.V1_01),
    ("nfse-101-mei-simples.xml", ids.Leiaute.V1_01),
    ("nfse-101-tomador-cpf.xml", ids.Leiaute.V1_01),
    ("nfse-101-substituicao.xml", ids.Leiaute.V1_01),
    ("nfse-102-numerica.xml", ids.Leiaute.V1_02),
)
# Eventos: (arquivo, literal do Id, código, NFS-e referenciada).
_EVENTOS: Final = (
    ("pedido-substituicao-105102.xml", "PRE", "105102", 0),
    ("evento-substituicao-105102.xml", "EVT", "105102", 0),
    ("pedido-cancelamento-101101.xml", "PRE", "101101", 1),
    ("evento-cancelamento-101101.xml", "EVT", "101101", 1),
)
# Requests: (arquivo, chave do corpo, diretório do XML equivalente, XML equivalente).
_REQUESTS: Final = (
    ("emissao.json", "dpsXmlGZipB64", "dps", "dps-101-regime-normal.xml"),
    ("emissao-mei-simples.json", "dpsXmlGZipB64", "dps", "dps-101-mei-simples.xml"),
    ("emissao-tomador-cpf.json", "dpsXmlGZipB64", "dps", "dps-101-tomador-cpf.xml"),
    (
        "emissao-substituicao.json",
        "dpsXmlGZipB64",
        "dps",
        "dps-101-substituicao.xml",
    ),
    ("emissao-102.json", "dpsXmlGZipB64", "dps", "dps-102-numerica.xml"),
    (
        "substituicao.json",
        "pedidoRegistroEventoXmlGZipB64",
        "eventos",
        "pedido-substituicao-105102.xml",
    ),
    (
        "cancelamento.json",
        "pedidoRegistroEventoXmlGZipB64",
        "eventos",
        "pedido-cancelamento-101101.xml",
    ),
)
_TODOS_OS_XML: Final = (
    *(f"dps/{nome}" for nome, _ in _DPS),
    *(f"nfse/{nome}" for nome, _ in _NFSE),
    *(f"eventos/{nome}" for nome, _, _, _ in _EVENTOS),
)


@pytest.fixture(scope="module")
def validadores() -> ValidadoresXml:
    return carregar_validadores(_DIR_101, _DIR_102)


def _ler(*partes: str) -> str:
    return _EXEMPLOS.joinpath(*partes).read_text(encoding="utf-8")


def _raiz(xml: str) -> ElementTree.Element:
    return ElementTree.fromstring(xml)


def _elemento(xml: str, *caminho: str) -> ElementTree.Element:
    alvo = _raiz(xml)
    for parte in caminho:
        achado = alvo.find(f"{_NS}{parte}")
        assert achado is not None, f"elemento {parte!r} ausente em {'/'.join(caminho)}"
        alvo = achado
    return alvo


def _texto(xml: str, *caminho: str) -> str:
    return (_elemento(xml, *caminho).text or "").strip()


def _atributo(xml: str, nome: str, *caminho: str) -> str:
    alvo = _elemento(xml, *caminho) if caminho else _raiz(xml)
    valor = alvo.get(nome)
    assert valor is not None, (
        f"atributo {nome!r} ausente em {'/'.join(caminho) or 'raiz'}"
    )
    return valor


def _chave_da_nfse(arquivo: str) -> str:
    """O ``infNFSe/@Id`` inteiro (literal ``NFS`` + 50 posições) da nota do corpus."""
    return _atributo(_ler("nfse", arquivo), "Id", "infNFSe")


def _posicoes(chave: str) -> str:
    return chave.removeprefix(_LITERAL_CHAVE)


def _esquema(pacote: str) -> etree.XMLSchema:
    diretorio = _DIR_101 if pacote == "1.01" else _DIR_102
    return etree.XMLSchema(etree.parse(str(diretorio / f"NFSe_v{pacote}.xsd")))


# ------------------------------------------------------------------------------------ árvore
def test_corpus_commitado_tem_exatamente_a_arvore_documentada() -> None:
    esperado = {
        "dps": [nome for nome, _ in _DPS],
        "nfse": [nome for nome, _ in _NFSE],
        "eventos": [nome for nome, _, _, _ in _EVENTOS],
        "requests": [nome for nome, _, _, _ in _REQUESTS],
    }
    for sub, nomes in esperado.items():
        encontrados = sorted(p.name for p in (_EXEMPLOS / sub).iterdir())
        assert encontrados == sorted(nomes), f"árvore divergente em {sub}/"
    assert (_EXEMPLOS / "README.md").is_file()


# --------------------------------------------------------------------------------------- XSD
@pytest.mark.parametrize("arquivo", _TODOS_OS_XML)
def test_todo_xml_valida_no_pacote_escolhido_pela_versao(
    validadores: ValidadoresXml, arquivo: str
) -> None:
    validadores.validar(_ler(*arquivo.split("/")))


@pytest.mark.parametrize(
    ("pacote", "arquivo"),
    [
        ("1.01", "nfse-102-numerica.xml"),
        ("1.02", "nfse-101-regime-normal.xml"),
    ],
)
def test_validacao_cruzada_reprova_os_dois_sentidos(pacote: str, arquivo: str) -> None:
    """O ``TVerNFSe`` de cada pacote rejeita a versão do outro — os pacotes se excluem."""
    documento = etree.parse(str(_EXEMPLOS / "nfse" / arquivo))
    esquema = _esquema(pacote)
    assert not esquema.validate(documento)
    assert any("attribute 'versao'" in erro.message for erro in esquema.error_log)


# ------------------------------------------------------------------------------------- Ids
@pytest.mark.parametrize(("arquivo", "leiaute"), _NFSE)
def test_chave_da_nfse_parseia_com_dv_conferido(
    arquivo: str, leiaute: ids.Leiaute
) -> None:
    chave = ids.Chave.parse(_chave_da_nfse(arquivo), leiaute)
    assert chave.dv_verificado
    assert chave.municipio == _MUNICIPIO


@pytest.mark.parametrize(("arquivo", "leiaute"), _DPS)
def test_id_da_dps_parseia_no_leiaute_do_documento(
    arquivo: str, leiaute: ids.Leiaute
) -> None:
    xml = _ler("dps", arquivo)
    identificador = ids.IdDps.parse(_atributo(xml, "Id", "infDPS"), leiaute)
    assert identificador.valor == _atributo(xml, "Id", "infDPS")


@pytest.mark.parametrize(("arquivo", "literal", "codigo", "referenciada"), _EVENTOS)
def test_ids_de_evento_embutem_a_chave_da_nota_referenciada(
    arquivo: str, literal: str, codigo: str, referenciada: int
) -> None:
    posicoes = _posicoes(_chave_da_nfse(_NFSE[referenciada][0]))
    xml = _ler("eventos", arquivo)
    if literal == "PRE":
        identificador = _atributo(xml, "Id", "infPedReg")
        chave_citada = _texto(xml, "infPedReg", "chNFSe")
        esperado = f"{literal}{posicoes}{codigo}"
    else:
        identificador = _atributo(xml, "Id", "infEvento")
        chave_citada = _texto(xml, "infEvento", "pedRegEvento", "infPedReg", "chNFSe")
        esperado = f"{literal}{posicoes}{codigo}{_NUM_SEQ_EVENTO}"
    assert identificador == esperado
    assert chave_citada == posicoes
    assert ids.Chave.parse(f"{_LITERAL_CHAVE}{posicoes}", ids.Leiaute.V1_01)


# ---------------------------------------------------------------------------------- requests
@pytest.mark.parametrize(("arquivo", "campo", "sub", "xml_equivalente"), _REQUESTS)
def test_cada_request_decodifica_para_o_xml_do_corpus(
    arquivo: str, campo: str, sub: str, xml_equivalente: str
) -> None:
    corpo = json.loads(_ler("requests", arquivo))
    assert list(corpo) == [campo]
    assert codec.decodificar(corpo[campo]) == _ler(sub, xml_equivalente)
