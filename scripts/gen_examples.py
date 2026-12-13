"""Regenera o corpus de exemplos commitado em ``examples/`` (DPS, NFS-e, eventos, requests).

Adapter de borda (AD-1): compõe a stack existente — certificados de teste via
``certs/generate.py``, simulador em processo via ``create_app`` + ``TestClient`` (AD-2, sem
servidor HTTP vivo) e XML/transporte/identificadores só via ``core.signature``/``core.codec``/
``core.ids``/``core.xsd``. A bancada é efêmera (``tempfile``): nada de ``certs/`` ou ``var/``
do repositório é lido ou escrito.

A sequência de emissão é fixa (AD-3: emitente único ``11222333000181``, município ``3550308``,
``nDPS`` distintos) e as datas são fixas no passado (AD-5), o que torna os ``requests/*.json``
replayáveis numa instância nova. O corpus cobre os dois leiautes — quatro DPS 1.01, uma DPS 1.02
numérica (AD-3 do baseline: o CNPJ alfanumérico não tem DV escrito e é rejeitado na emissão) e a
variante de Emissor Web (DPS 1.01 **sem** ``ds:Signature``, commitada só como DPS — AD-4).
Os dois eventos do corpus — o ``105102`` da substituição e o ``101101`` do cancelamento — são
**pedidos** por ``pedRegEvento`` assinado: a emissão de uma DPS com ``subst`` não gera o ``105102``
sozinha porque ``EmitirNfse._conferir_substituicao`` só liga esse fluxo quando
``Operacao.autor_evento_fiscal`` está configurado, e o composition root não o configura
(``config.Settings`` não tem o campo). Qualquer resposta fora do esperado aborta com o corpo no
stderr e exit 1 — sem retry e sem fallback.

Uso: ``uv run scripts/gen_examples.py`` (ou ``--out <dir>`` para um diretório alternativo).
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from collections.abc import Callable, Generator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

from fastapi.testclient import TestClient

from nfse_sandbox.app import create_app
from nfse_sandbox.certs.generate import (
    ConfiguracaoCertificado,
    DocumentoCertificado,
    MaterialCertificado,
    gerar_autoridade_certificadora,
    gerar_certificado_cliente,
    gerar_certificado_servidor,
)
from nfse_sandbox.config import CONFIG_DSIG_DPS, Settings
from nfse_sandbox.core import codec, ids
from nfse_sandbox.core.signature import assinar
from nfse_sandbox.core.xsd import ValidadoresXml, carregar_validadores

_RAIZ: Final = Path(__file__).resolve().parents[1]
_EXEMPLOS: Final = _RAIZ / "examples"
_DIR_101: Final = _RAIZ / "docs" / "official" / "xsd" / "1.01"
_DIR_102: Final = _RAIZ / "docs" / "official" / "xsd" / "1.02"
_BASE_SEFIN: Final = "/SefinNacional"
_LITERAL_CHAVE: Final = "NFS"

_NAMESPACE: Final = "http://www.sped.fazenda.gov.br/nfse"
_VERSAO_DPS: Final = "1.01"
_VERSAO_DPS_102: Final = "1.02"
_CNPJ: Final = "11222333000181"
_CPF_TOMADOR: Final = "12345678909"
_MUNICIPIO: Final = "3550308"
_SERIE: Final = 1
_TIPO_INSCRICAO_CNPJ: Final = "2"
_DHEMI: Final = "2026-12-01T12:00:00-03:00"
_DCOMPETENCIA: Final = "2026-12-01"
_CODIGO_SERVICO: Final = "010101"
_DESCRICAO_SERVICO: Final = "Servico sintetico de exemplo"
_VALOR_SERVICO: Final = "1000.00"
_ALIQUOTA: Final = "5.00"
_VER_APLIC_DPS: Final = "CONTRIBUINTE-1.0"
_VER_APLICATIVO: Final = "simulador-1.0"
_PORTA: Final = 8000
_VALIDO_DE: Final = datetime(2020, 1, 1, tzinfo=timezone.utc)
_VALIDO_ATE: Final = datetime(2100, 1, 1, tzinfo=timezone.utc)

# Eventos do corpus (design §3): os dois são pedidos por pedRegEvento assinado pelo emitente.
_CODIGO_SUBSTITUICAO: Final = "105102"
_CODIGO_CANCELAMENTO: Final = "101101"
_X_DESC_SUBSTITUICAO: Final = "Cancelamento de NFS-e por Substituição"
_X_DESC_CANCELAMENTO: Final = "Cancelamento de NFS-e"
_MOTIVO_SUBSTITUICAO: Final = "99"
_X_MOTIVO_SUBSTITUICAO: Final = "Substituicao sintetica de exemplo"
_MOTIVO_CANCELAMENTO: Final = "1"
_X_MOTIVO_CANCELAMENTO: Final = "Erro na emissao da NFS-e de teste"
_DHEVENTO_PEDIDO: Final = "2026-12-02T09:00:00-03:00"
_LITERAL_ID_PEDIDO: Final = "PRE"
_CAMPO_DO_EVENTO: Final = "eventoXmlGZipB64"
_CAMPO_DO_PEDIDO: Final = "pedidoRegistroEventoXmlGZipB64"

# Os dois cenários sem NFS-e: a DPS 1.02 numérica (#5) e a variante Emissor Web (#6).
_NUMERO_102: Final = 500
_NUMERO_SEM_ASSINATURA: Final = 100
_DPS_SEM_ASSINATURA: Final = "dps-101-sem-assinatura.xml"
_IBSCBS: Final = (
    "<IBSCBS><valores><trib><CST>000</CST>"
    "<cClassTrib>000000</cClassTrib></trib></valores></IBSCBS>"
)

# O autor do pedido de evento é localizado em ``infPedReg``, não no ``prest`` da DPS.
_CONFIG_DSIG_PEDIDO: Final = replace(
    CONFIG_DSIG_DPS, caminho_emitente=("infPedReg", "CNPJAutor")
)


class FalhaDeGeracao(RuntimeError):
    """A bancada respondeu fora do contrato — o corpus parcial não deve ser usado."""


# ------------------------------------------------------------------------------- templates
@dataclass(frozen=True)
class _Conteudo:
    """O que varia entre as DPSs 1.01 do corpus (o resto é o emitente único do AD-3)."""

    numero: int
    op_simp_nac: str = "1"
    aliquota: str | None = _ALIQUOTA
    tomador_cpf: str | None = None
    substituida: str | None = None


def _id_dps(numero: int) -> str:
    """``DPS`` + Cód.Mun.Emi.(7) + Tp.Inscr.(1) + inscrição(14) + série(5) + nDPS(15)."""
    return f"DPS{_MUNICIPIO}{_TIPO_INSCRICAO_CNPJ}{_CNPJ}{_SERIE:05d}{numero:015d}"


def _subst(substituida: str | None) -> str:
    """``infDPS/subst`` (depois de ``cLocEmi``, antes de ``prest``); o ``105102`` copia o motivo."""
    if substituida is None:
        return ""
    return (
        f"<subst><chSubstda>{substituida}</chSubstda>"
        f"<cMotivo>{_MOTIVO_SUBSTITUICAO}</cMotivo>"
        f"<xMotivo>{_X_MOTIVO_SUBSTITUICAO}</xMotivo></subst>"
    )


def _tomador(cpf: str | None) -> str:
    if cpf is None:
        return ""
    return f"<toma><CPF>{cpf}</CPF><xNome>Tomador de teste</xNome></toma>"


def _tributos(aliquota: str | None) -> str:
    """``tribMun`` declarado; sem ``pAliq`` o ``E0625`` nem entra em avaliação."""
    declarada = "" if aliquota is None else f"<pAliq>{aliquota}</pAliq>"
    return (
        "<trib><tribMun><tribISSQN>1</tribISSQN><tpRetISSQN>1</tpRetISSQN>"
        f"{declarada}</tribMun><totTrib><indTotTrib>0</indTotTrib></totTrib></trib>"
    )


def _dps(conteudo: _Conteudo) -> str:
    """DPS 1.01 do emitente único, na ordem de ``TCInfDPS`` e com datas fixas (AD-5)."""
    return (
        f'<DPS xmlns="{_NAMESPACE}" versao="{_VERSAO_DPS}">'
        f'<infDPS Id="{_id_dps(conteudo.numero)}">'
        "<tpAmb>2</tpAmb>"
        f"<dhEmi>{_DHEMI}</dhEmi>"
        f"<verAplic>{_VER_APLIC_DPS}</verAplic>"
        f"<serie>{_SERIE}</serie>"
        f"<nDPS>{conteudo.numero}</nDPS>"
        f"<dCompet>{_DCOMPETENCIA}</dCompet>"
        "<tpEmit>1</tpEmit>"
        f"<cLocEmi>{_MUNICIPIO}</cLocEmi>"
        f"{_subst(conteudo.substituida)}"
        f"<prest><CNPJ>{_CNPJ}</CNPJ><regTrib>"
        f"<opSimpNac>{conteudo.op_simp_nac}</opSimpNac><regEspTrib>0</regEspTrib>"
        "</regTrib></prest>"
        f"{_tomador(conteudo.tomador_cpf)}"
        f"<serv><locPrest><cLocPrestacao>{_MUNICIPIO}</cLocPrestacao></locPrest>"
        f"<cServ><cTribNac>{_CODIGO_SERVICO}</cTribNac>"
        f"<xDescServ>{_DESCRICAO_SERVICO}</xDescServ></cServ></serv>"
        f"<valores><vServPrest><vServ>{_VALOR_SERVICO}</vServ></vServPrest>"
        f"{_tributos(conteudo.aliquota)}</valores>"
        "</infDPS></DPS>"
    )


def _regime_normal(_emitidas: Mapping[str, str]) -> str:
    """#1 — regime normal com a alíquota parametrizada declarada na DPS."""
    return _dps(_Conteudo(100))


def _mei_simples(_emitidas: Mapping[str, str]) -> str:
    """#2 — MEI optante pelo Simples Nacional, sem ``pAliq``."""
    return _dps(_Conteudo(200, op_simp_nac="2", aliquota=None))


def _tomador_cpf(_emitidas: Mapping[str, str]) -> str:
    """#3 — mesmo regime, com o tomador identificado pelo e-CPF fictício."""
    return _dps(_Conteudo(300, tomador_cpf=_CPF_TOMADOR))


def _substituicao(emitidas: Mapping[str, str]) -> str:
    """#4 — substitui a #1: ``E0042`` só passa porque a nota substituída já foi distribuída."""
    return _dps(_Conteudo(400, substituida=emitidas["regime-normal"]))


def _numerica_102(_emitidas: Mapping[str, str]) -> str:
    """#5 — DPS 1.02 numérica: ``finNFSe``/``indDest`` exigidos e ``IBSCBS`` declarado.

    O CNPJ é o numérico do AD-3 (o alfanumérico não tem regra de DV escrita e é rejeitado na
    emissão); o ``IBSCBS`` mínimo é preservado pela DPS embutida na NFS-e 1.02.
    """
    return (
        f'<DPS xmlns="{_NAMESPACE}" versao="{_VERSAO_DPS_102}">'
        f'<infDPS Id="{_id_dps(_NUMERO_102)}">'
        "<tpAmb>2</tpAmb>"
        f"<dhEmi>{_DHEMI}</dhEmi>"
        f"<verAplic>{_VER_APLIC_DPS}</verAplic>"
        f"<serie>{_SERIE}</serie>"
        f"<nDPS>{_NUMERO_102}</nDPS>"
        f"<dCompet>{_DCOMPETENCIA}</dCompet>"
        "<tpEmit>1</tpEmit>"
        "<finNFSe>0</finNFSe>"
        f"<cLocEmi>{_MUNICIPIO}</cLocEmi>"
        f"<prest><CNPJ>{_CNPJ}</CNPJ><regTrib>"
        "<opSimpNac>1</opSimpNac><regEspTrib>0</regEspTrib>"
        "</regTrib></prest>"
        "<indDest>0</indDest>"
        f"<serv><locPrest><cLocPrestacao>{_MUNICIPIO}</cLocPrestacao></locPrest>"
        f"<cServ><cTribNac>{_CODIGO_SERVICO}</cTribNac>"
        f"<xDescServ>{_DESCRICAO_SERVICO}</xDescServ></cServ></serv>"
        f"<valores><vServPrest><vServ>{_VALOR_SERVICO}</vServ></vServPrest>"
        f"{_tributos(None)}</valores>"
        f"{_IBSCBS}"
        "</infDPS></DPS>"
    )


def _pedido(codigo: str, chave: str, grupo: str) -> str:
    """``pedRegEvento`` 1.01: ``infPedReg/@Id`` = ``PRE`` + chave(50) + código(6) (Anexo II)."""
    return (
        f'<pedRegEvento xmlns="{_NAMESPACE}" versao="{_VERSAO_DPS}">'
        f'<infPedReg Id="{_LITERAL_ID_PEDIDO}{chave}{codigo}">'
        "<tpAmb>2</tpAmb>"
        f"<verAplic>{_VER_APLIC_DPS}</verAplic>"
        f"<dhEvento>{_DHEVENTO_PEDIDO}</dhEvento>"
        f"<CNPJAutor>{_CNPJ}</CNPJAutor>"
        f"<chNFSe>{chave}</chNFSe>"
        f"<e{codigo}>{grupo}</e{codigo}>"
        "</infPedReg></pedRegEvento>"
    )


def _pedido_substituicao(emitidas: Mapping[str, str]) -> tuple[str, str]:
    """``105102`` contra a #1, vinculado à #4 — os mesmos ``cMotivo``/``xMotivo`` da DPS."""
    substituida = emitidas["regime-normal"]
    grupo = (
        f"<xDesc>{_X_DESC_SUBSTITUICAO}</xDesc>"
        f"<cMotivo>{_MOTIVO_SUBSTITUICAO}</cMotivo>"
        f"<xMotivo>{_X_MOTIVO_SUBSTITUICAO}</xMotivo>"
        f"<chSubstituta>{emitidas['substituicao']}</chSubstituta>"
    )
    return substituida, _pedido(_CODIGO_SUBSTITUICAO, substituida, grupo)


def _pedido_de_cancelamento(emitidas: Mapping[str, str]) -> tuple[str, str]:
    """``101101`` sobre a #2 — a #1 já tem o cancelamento pelo ``105102`` da substituição."""
    cancelada = emitidas["mei-simples"]
    grupo = (
        f"<xDesc>{_X_DESC_CANCELAMENTO}</xDesc>"
        f"<cMotivo>{_MOTIVO_CANCELAMENTO}</cMotivo>"
        f"<xMotivo>{_X_MOTIVO_CANCELAMENTO}</xMotivo>"
    )
    return cancelada, _pedido(_CODIGO_CANCELAMENTO, cancelada, grupo)


# ------------------------------------------------------------------------------- emissões
@dataclass(frozen=True)
class _Emissao:
    """Um cenário da sequência: rótulo, leiaute, nomes de artefato e template da DPS."""

    rotulo: str
    leiaute: ids.Leiaute
    dps: str
    nfse: str
    request: str
    montar: Callable[[Mapping[str, str]], str]


_EMISSOES: Final = (
    _Emissao(
        "regime-normal",
        ids.Leiaute.V1_01,
        "dps-101-regime-normal.xml",
        "nfse-101-regime-normal.xml",
        "emissao.json",
        _regime_normal,
    ),
    _Emissao(
        "mei-simples",
        ids.Leiaute.V1_01,
        "dps-101-mei-simples.xml",
        "nfse-101-mei-simples.xml",
        "emissao-mei-simples.json",
        _mei_simples,
    ),
    _Emissao(
        "tomador-cpf",
        ids.Leiaute.V1_01,
        "dps-101-tomador-cpf.xml",
        "nfse-101-tomador-cpf.xml",
        "emissao-tomador-cpf.json",
        _tomador_cpf,
    ),
    _Emissao(
        "substituicao",
        ids.Leiaute.V1_01,
        "dps-101-substituicao.xml",
        "nfse-101-substituicao.xml",
        "emissao-substituicao.json",
        _substituicao,
    ),
    _Emissao(
        "numerica-102",
        ids.Leiaute.V1_02,
        "dps-102-numerica.xml",
        "nfse-102-numerica.xml",
        "emissao-102.json",
        _numerica_102,
    ),
)


@dataclass(frozen=True)
class _Evento:
    """Um evento do corpus: código, nomes de artefato e o template do ``pedRegEvento``.

    ``montar`` devolve ``(chave da rota, pedido)`` — a rota tem de mirar a mesma ``chNFSe`` do
    pedido, ou o core responde ``PedidoForaDaRota``.
    """

    codigo: str
    pedido: str
    evento: str
    request: str
    montar: Callable[[Mapping[str, str]], tuple[str, str]]


_EVENTOS: Final = (
    _Evento(
        _CODIGO_SUBSTITUICAO,
        "pedido-substituicao-105102.xml",
        "evento-substituicao-105102.xml",
        "substituicao.json",
        _pedido_substituicao,
    ),
    _Evento(
        _CODIGO_CANCELAMENTO,
        "pedido-cancelamento-101101.xml",
        "evento-cancelamento-101101.xml",
        "cancelamento.json",
        _pedido_de_cancelamento,
    ),
)


@dataclass(frozen=True)
class _Gerador:
    """A bancada em mãos: cliente em processo, material de assinatura e destino."""

    cliente: TestClient
    emitente: MaterialCertificado
    validadores: ValidadoresXml
    saida: Path

    def executar(self) -> None:
        """A sequência fixa de emissões (AD-3), a variante Emissor Web e os dois eventos."""
        emitidas: dict[str, str] = {}
        for emissao in _EMISSOES:
            emitidas[emissao.rotulo] = self.emitir(emissao, emitidas)
        self.publicar_sem_assinatura()
        for evento in _EVENTOS:
            self.registrar(evento, emitidas)

    def emitir(self, emissao: _Emissao, emitidas: Mapping[str, str]) -> str:
        """Assina, valida no XSD, emite e grava o trio ``dps``/``nfse``/``request``."""
        dps = assinar(emissao.montar(emitidas), self.emitente, CONFIG_DSIG_DPS)
        self.validadores.validar(dps)
        payload = codec.codificar(dps)
        corpo = _esperar(
            self.cliente.post(f"{_BASE_SEFIN}/nfse", json={"dpsXmlGZipB64": payload}),
            201,
            f"emissao {emissao.rotulo}",
        )
        nfse = codec.decodificar(corpo["nfseXmlGZipB64"])
        self.validadores.validar(nfse)
        posicoes = _conferir_chave(corpo["chaveAcesso"], emissao)
        self._gravar("dps", emissao.dps, dps)
        self._gravar("nfse", emissao.nfse, nfse)
        self._gravar("requests", emissao.request, _json({"dpsXmlGZipB64": payload}))
        return posicoes

    def registrar(self, evento: _Evento, emitidas: Mapping[str, str]) -> None:
        """Assina, valida e POST o ``pedRegEvento``; grava o trio pedido/evento/request."""
        chave, texto = evento.montar(emitidas)
        pedido = assinar(texto, self.emitente, _CONFIG_DSIG_PEDIDO)
        self.validadores.validar(pedido)
        payload = codec.codificar(pedido)
        corpo = _esperar(
            self.cliente.post(
                f"{_BASE_SEFIN}/nfse/{chave}/eventos",
                json={_CAMPO_DO_PEDIDO: payload},
            ),
            201,
            f"evento {evento.codigo}",
        )
        self._gravar("eventos", evento.pedido, pedido)
        self._gravar("eventos", evento.evento, self._evento(corpo))
        self._gravar("requests", evento.request, _json({_CAMPO_DO_PEDIDO: payload}))

    def publicar_sem_assinatura(self) -> None:
        """AD-4: a variante de Emissor Web é DPS-only — sem NFS-e e sem request JSON."""
        dps = _dps(_Conteudo(_NUMERO_SEM_ASSINATURA))
        self.validadores.validar(dps)
        self._gravar("dps", _DPS_SEM_ASSINATURA, dps)

    def _evento(self, corpo: Mapping[str, str]) -> str:
        """O ``eventoXmlGZipB64`` da resposta, decodificado e conferido no XSD do leiaute."""
        evento = codec.decodificar(corpo[_CAMPO_DO_EVENTO])
        self.validadores.validar(evento)
        return evento

    def _gravar(self, pasta: str, nome: str, conteudo: str) -> None:
        destino = self.saida / pasta
        destino.mkdir(parents=True, exist_ok=True)
        (destino / nome).write_text(conteudo, encoding="utf-8")


def _conferir_chave(posicoes: str, emissao: _Emissao) -> str:
    """Confere o DV pelo ``core/ids`` — nunca o placeholder do contrato OpenAPI."""
    ids.Chave.parse(f"{_LITERAL_CHAVE}{posicoes}", emissao.leiaute)
    return posicoes


def _esperar(resposta: Any, status: int, rotulo: str) -> dict[str, str]:
    if resposta.status_code != status:
        raise FalhaDeGeracao(
            f"{rotulo}: esperava {status}, veio {resposta.status_code} — "
            f"{resposta.text}"
        )
    return resposta.json()


def _json(corpo: Mapping[str, str]) -> str:
    return json.dumps(corpo, indent=2, ensure_ascii=False) + "\n"


# --------------------------------------------------------------------------------- bancada
def _configuracao(nome: str) -> ConfiguracaoCertificado:
    return ConfiguracaoCertificado(nome, _VALIDO_DE, _VALIDO_ATE)


def _gravar_pem(certs_dir: Path, nome: str, material: MaterialCertificado) -> None:
    (certs_dir / f"{nome}.crt").write_bytes(material.certificado_pem)
    (certs_dir / f"{nome}.key").write_bytes(material.chave_privada_pem)


def _certs_efimeros(certs_dir: Path) -> MaterialCertificado:
    """CA + emitente e-CNPJ + servidor; o par do emitente assina e atende o ``create_app``."""
    ca = gerar_autoridade_certificadora(_configuracao("CA de teste do simulador"))
    emitente = gerar_certificado_cliente(
        _configuracao("Emitente de teste"),
        ca,
        DocumentoCertificado("CNPJ", _CNPJ),
    )
    servidor = gerar_certificado_servidor(_configuracao("Servidor de teste"), ca)
    for nome, material in (
        ("ca", ca),
        ("emitente", emitente),
        ("servidor", servidor),
    ):
        _gravar_pem(certs_dir, nome, material)
    return emitente


@contextmanager
def _bancada(saida: Path) -> Generator[_Gerador]:
    """SQLite e certificados temporários, montados ``--no-mtls`` (o ator vem do payload)."""
    with tempfile.TemporaryDirectory(prefix="nfse-exemplos-") as bruto:
        base = Path(bruto)
        certs_dir = base / "certs"
        certs_dir.mkdir()
        settings = Settings(
            porta=_PORTA,
            db_path=base / "simulador.db",
            certs_dir=certs_dir,
            xsd_dir_101=_DIR_101,
            xsd_dir_102=_DIR_102,
            modo_mtls=False,
            aceita_dps_sem_assinatura=False,
            versao_aplicativo=_VER_APLICATIVO,
        )
        emitente = _certs_efimeros(certs_dir)
        validadores = carregar_validadores(_DIR_101, _DIR_102)
        with TestClient(create_app(settings)) as cliente:
            yield _Gerador(cliente, emitente, validadores, saida)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gen_examples",
        description=(
            "Regenera o corpus de exemplos do simulador "
            "(DPS assinadas, NFS-e emitidas e requests do contrato)."
        ),
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=_EXEMPLOS,
        help="diretório de saída (padrão: <raiz>/examples)",
    )
    return parser


def principal(argv: list[str] | None = None) -> int:
    saida: Path = _parser().parse_args(argv).out
    try:
        with _bancada(saida) as gerador:
            gerador.executar()
    except FalhaDeGeracao as erro:
        sys.stderr.write(f"{erro}\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
