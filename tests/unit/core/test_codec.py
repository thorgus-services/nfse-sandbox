"""Testes unitários do codec de payload gzip+base64 (core/codec.py)."""

import base64
import gzip

import pytest

from nfse_sandbox.core.codec import (
    PayloadInvalido,
    PrefixoNamespaceInvalido,
    XmlForaDeUtf8,
    XmlMalformado,
    decodificar,
)

pytestmark = pytest.mark.unit

XML_101 = (
    '<DPS xmlns="http://www.sped.fazenda.gov.br/nfse" versao="1.01">'
    "<serie>1</serie>"
    "</DPS>"
)

# XMLDSig usa legitimamente o prefixo sancionado ``ds:``.
XML_COM_DS = (
    '<DPS xmlns="http://www.sped.fazenda.gov.br/nfse" versao="1.01">'
    "<serie>1</serie>"
    '<ds:Signature xmlns:ds="http://www.w3.org/2000/09/xmldsig#">'
    "<ds:SignedInfo/>"
    "</ds:Signature>"
    "</DPS>"
)

XML_COM_PREFIXO_NAO_SANCIONADO = (
    '<ns1:DPS xmlns:ns1="http://www.sped.fazenda.gov.br/nfse" versao="1.01">'
    "<ns1:serie>1</ns1:serie>"
    "</ns1:DPS>"
)


def _payload(xml: str) -> str:
    return base64.b64encode(gzip.compress(xml.encode("utf-8"))).decode("ascii")


def test_decodificar_roundtrip_devolve_o_xml():
    assert decodificar(_payload(XML_101)) == XML_101


def test_decodificar_aceita_base64_com_quebras_de_linha():
    payload = _payload(XML_101)
    line_wrapped = "\n".join(
        payload[inicio : inicio + 64] for inicio in range(0, len(payload), 64)
    )
    assert decodificar(line_wrapped) == XML_101


def test_decodificar_aceita_prefixo_ds_do_xmldsig():
    assert decodificar(_payload(XML_COM_DS)) == XML_COM_DS


def test_base64_invalido_carrega_e1225():
    with pytest.raises(PayloadInvalido) as erro:
        decodificar("*** não é base64 ***")
    assert erro.value.codigo == "E1225"
    assert erro.value.etapa == "base64"


def test_gzip_invalido_carrega_e1225():
    nao_comprimido = base64.b64encode(b"isto nao e gzip").decode("ascii")
    with pytest.raises(PayloadInvalido) as erro:
        decodificar(nao_comprimido)
    assert erro.value.codigo == "E1225"
    assert erro.value.etapa == "gzip"


def test_payload_vazio_carrega_e1225():
    with pytest.raises(PayloadInvalido) as erro:
        decodificar("")
    assert erro.value.codigo == "E1225"
    assert erro.value.etapa == "gzip"


def test_bytes_fora_de_utf8_carregam_e1229():
    invalido = base64.b64encode(gzip.compress(b"\xff\xfe\x00")).decode("ascii")
    with pytest.raises(XmlForaDeUtf8) as erro:
        decodificar(invalido)
    assert erro.value.codigo == "E1229"


def test_xml_malformado_carrega_e1226():
    malformado = _payload("<DPS><serie></DPS>")
    with pytest.raises(XmlMalformado) as erro:
        decodificar(malformado)
    assert erro.value.codigo == "E1226"


def test_prefixo_de_namespace_nao_sancionado_carrega_e1228():
    with pytest.raises(PrefixoNamespaceInvalido) as erro:
        decodificar(_payload(XML_COM_PREFIXO_NAO_SANCIONADO))
    assert erro.value.codigo == "E1228"
    assert erro.value.prefixos == ("ns1",)