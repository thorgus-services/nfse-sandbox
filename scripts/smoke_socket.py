"""Smoke mTLS/``--no-mtls`` sobre socket real — uvicorn + TLS + protocolo do simulador.

O ``TestClient`` de ``tests/integration/test_app.py`` injeta o PEM do cliente à mão e nunca
abre socket; ``scripts/gen_examples.py`` também roda em processo. Este smoke fecha a lacuna
do caminho de produção: uvicorn num processo separado, certificados reais de
``certs/generate.py`` num diretório temporário e as opções de ``__main__.opcoes_do_servidor``
— ``ssl_cert_reqs=OPTIONAL`` e :class:`nfse_sandbox.tls.H11ProtocolComCertificado`, que
publica ``scope["client_cert"]`` (o uvicorn 0.56.0 não o faz sozinho).

Cenários (todos sobre HTTPS/HTTP real, nunca ``TestClient``):

1. mTLS com ``emitente.crt``/``emitente.key`` → ``POST /SefinNacional/nfse`` 201 com
   ``tipoAmbiente == 2``;
2. **sem** certificado de cliente → Sefin responde ``E1209`` (403 na emissão) e o ADN
   responde ``E2210`` (400), sempre JSON — o handshake ``OPTIONAL`` não pode falhar;
3. ``--no-mtls`` + DPS assinada → 201 (o ator é inferido do payload).

A DPS é assinada aqui mesmo (``core.signature.assinar`` + ``core.codec.codificar``) com a
chave do emitente gerada para o cenário: os ``examples/requests/*.json`` são snapshots de
chave efêmera e não verificam contra estes certificados.

Uso: ``uv run scripts/smoke_socket.py`` (sai 0 quando os três cenários conferem).
"""

from __future__ import annotations

import multiprocessing
import socket
import sys
import tempfile
import time
from collections.abc import Generator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

import httpx
import uvicorn

from nfse_sandbox import __main__ as cli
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
from nfse_sandbox.core import codec
from nfse_sandbox.core.signature import assinar

__all__ = ["FalhaDeSmoke", "principal"]

_RAIZ: Final = Path(__file__).resolve().parents[1]
_DIR_101: Final = _RAIZ / "docs" / "official" / "xsd" / "1.01"
_DIR_102: Final = _RAIZ / "docs" / "official" / "xsd" / "1.02"

_NAMESPACE: Final = "http://www.sped.fazenda.gov.br/nfse"
_CNPJ: Final = "11222333000181"
_MUNICIPIO: Final = "3550308"
_VERSAO_APLICATIVO: Final = "simulador-1.0"
_VALIDO_DE: Final = datetime(2020, 1, 1, tzinfo=timezone.utc)
_VALIDO_ATE: Final = datetime(2100, 1, 1, tzinfo=timezone.utc)

_ESPERA_MAXIMA: Final = 30.0
_TIMEOUT_HTTP: Final = 10.0


class FalhaDeSmoke(RuntimeError):
    """Um cenário respondeu fora do contrato — o smoke não pode ser considerado verde."""


# ------------------------------------------------------------------------------- certificados
def _configuracao(nome: str) -> ConfiguracaoCertificado:
    return ConfiguracaoCertificado(nome, _VALIDO_DE, _VALIDO_ATE)


def _gravar_pem(certs_dir: Path, nome: str, material: MaterialCertificado) -> None:
    (certs_dir / f"{nome}.crt").write_bytes(material.certificado_pem)
    (certs_dir / f"{nome}.key").write_bytes(material.chave_privada_pem)


def _gerar_certs(base: Path) -> Path:
    """CA + emitente e-CNPJ + servidor, com os nomes que ``create_app``/``opcoes`` esperam."""
    certs_dir = base / "certs"
    certs_dir.mkdir()
    autoridade = gerar_autoridade_certificadora(_configuracao("CA de smoke"))
    emitente = gerar_certificado_cliente(
        _configuracao("Emitente de smoke"),
        autoridade,
        DocumentoCertificado("CNPJ", _CNPJ),
    )
    servidor = gerar_certificado_servidor(
        _configuracao("Servidor de smoke"), autoridade
    )
    for nome, material in (
        ("ca", autoridade),
        ("emitente", emitente),
        ("servidor", servidor),
    ):
        _gravar_pem(certs_dir, nome, material)
    return certs_dir


def _material_do_emitente(certs_dir: Path) -> MaterialCertificado:
    """Lê o par gravado em disco: é contra ele que o servidor verifica a assinatura."""
    return MaterialCertificado(
        certificado_pem=(certs_dir / "emitente.crt").read_bytes(),
        chave_privada_pem=(certs_dir / "emitente.key").read_bytes(),
    )


# ----------------------------------------------------------------------------------- servidor
def _settings(base: Path, porta: int, *, modo_mtls: bool) -> Settings:
    return Settings(
        porta=porta,
        db_path=base / "simulador.db",
        certs_dir=base / "certs",
        xsd_dir_101=_DIR_101,
        xsd_dir_102=_DIR_102,
        modo_mtls=modo_mtls,
        aceita_dps_sem_assinatura=False,
        versao_aplicativo=_VERSAO_APLICATIVO,
    )


def _porta_livre() -> int:
    """Porta efêmera do SO; a corrida entre fechar e o uvicorn abrir é coberta pela espera."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as soquete:
        soquete.bind(("127.0.0.1", 0))
        return int(soquete.getsockname()[1])


def _servir(settings: Settings) -> None:
    """Processo filho: uvicorn com as opções TLS que a CLI usa em produção."""
    opcoes = cli.opcoes_do_servidor(settings)
    opcoes["log_level"] = "warning"
    uvicorn.run(create_app(settings), **opcoes)


def _esperar(processo: Any, url: str) -> None:
    """Espera o servidor aceitar HTTP: qualquer resposta (mesmo 400) prova app + TLS de pé."""
    limite = time.monotonic() + _ESPERA_MAXIMA
    while time.monotonic() < limite:
        if processo.exitcode is not None:
            raise FalhaDeSmoke(
                f"uvicorn terminou durante a subida (exit {processo.exitcode})"
            )
        try:
            httpx.get(f"{url}/contribuintes/DFe/0", verify=False, timeout=1.0)
            return
        except httpx.HTTPError:
            time.sleep(0.1)
    raise FalhaDeSmoke(f"uvicorn não respondeu em {_ESPERA_MAXIMA:.0f}s em {url}")


def _encerrar(processo: Any) -> None:
    processo.terminate()
    processo.join(timeout=_TIMEOUT_HTTP)
    if processo.is_alive():
        processo.kill()
        processo.join(timeout=_TIMEOUT_HTTP)


@contextmanager
def _servidor(
    base: Path, *, modo_mtls: bool
) -> Generator[tuple[str, Path], None, None]:
    """Sobe o uvicorn em subprocesso e entrega ``(base_url, certs_dir)``; derruba ao sair."""
    certs_dir = _gerar_certs(base)
    porta = _porta_livre()
    processo = multiprocessing.get_context("spawn").Process(
        target=_servir, args=(_settings(base, porta, modo_mtls=modo_mtls),), daemon=True
    )
    processo.start()
    url = f"{'https' if modo_mtls else 'http'}://127.0.0.1:{porta}"
    try:
        _esperar(processo, url)
        yield url, certs_dir
    finally:
        _encerrar(processo)


# ------------------------------------------------------------------------------- documentos
def _id_dps(numero: int) -> str:
    return f"DPS{_MUNICIPIO}2{_CNPJ}00001{numero:015d}"


def _dps_xml() -> str:
    """DPS 1.01 fresca do emitente sintético, na ordem de ``TCInfDPS``."""
    return (
        f'<DPS xmlns="{_NAMESPACE}" versao="1.01">'
        f'<infDPS Id="{_id_dps(100)}">'
        "<tpAmb>2</tpAmb>"
        "<dhEmi>2026-12-01T12:00:00-03:00</dhEmi>"
        "<verAplic>SMOKE-1.0</verAplic>"
        "<serie>1</serie>"
        "<nDPS>100</nDPS>"
        "<dCompet>2026-12-01</dCompet>"
        "<tpEmit>1</tpEmit>"
        f"<cLocEmi>{_MUNICIPIO}</cLocEmi>"
        f"<prest><CNPJ>{_CNPJ}</CNPJ>"
        "<regTrib><opSimpNac>1</opSimpNac><regEspTrib>0</regEspTrib></regTrib>"
        "</prest>"
        f"<serv><locPrest><cLocPrestacao>{_MUNICIPIO}</cLocPrestacao></locPrest>"
        "<cServ><cTribNac>010101</cTribNac>"
        "<xDescServ>Servico sintetico de smoke</xDescServ></cServ></serv>"
        "<valores><vServPrest><vServ>100.00</vServ></vServPrest>"
        "<trib><tribMun><tribISSQN>1</tribISSQN><tpRetISSQN>1</tpRetISSQN></tribMun>"
        "<totTrib><indTotTrib>0</indTotTrib></totTrib></trib></valores>"
        "</infDPS></DPS>"
    )


def _payload(material: MaterialCertificado) -> str:
    return codec.codificar(assinar(_dps_xml(), material, CONFIG_DSIG_DPS))


# -------------------------------------------------------------------------------- respostas
def _json(resposta: Any, status: int, rotulo: str) -> dict[str, Any]:
    if resposta.status_code != status:
        raise FalhaDeSmoke(
            f"{rotulo}: esperava {status}, veio {resposta.status_code} — {resposta.text}"
        )
    tipo = resposta.headers.get("content-type", "")
    if "application/json" not in tipo:
        raise FalhaDeSmoke(f"{rotulo}: resposta não é JSON — content-type {tipo!r}")
    return dict(resposta.json())


def _conferir_sem_certificado(cliente: httpx.Client, url: str, payload: str) -> None:
    emissao = _json(
        cliente.post(f"{url}/SefinNacional/nfse", json={"dpsXmlGZipB64": payload}),
        403,
        "emissão sem certificado",
    )
    codigo = emissao["erros"][0]["codigo"]
    if codigo != "E1209":
        raise FalhaDeSmoke(f"emissão sem certificado: esperava E1209, veio {codigo}")
    adn = _json(
        cliente.get(f"{url}/contribuintes/DFe/0"), 400, "distribuição sem certificado"
    )
    codigo_adn = adn["Erros"][0]["Codigo"]
    if codigo_adn != "E2210":
        raise FalhaDeSmoke(
            f"distribuição sem certificado: esperava E2210, veio {codigo_adn}"
        )


def _conferir_mtls(url: str, certs_dir: Path) -> None:
    payload = _payload(_material_do_emitente(certs_dir))
    with httpx.Client(verify=False, timeout=_TIMEOUT_HTTP) as sem_certificado:
        _conferir_sem_certificado(sem_certificado, url, payload)
    with httpx.Client(
        verify=False,
        cert=(str(certs_dir / "emitente.crt"), str(certs_dir / "emitente.key")),
        timeout=_TIMEOUT_HTTP,
    ) as cliente:
        emissao = _json(
            cliente.post(f"{url}/SefinNacional/nfse", json={"dpsXmlGZipB64": payload}),
            201,
            "emissão mTLS",
        )
        if emissao["tipoAmbiente"] != 2:
            raise FalhaDeSmoke(
                f"emissão mTLS: esperava tipoAmbiente 2, veio {emissao['tipoAmbiente']}"
            )


def _conferir_sem_mtls(url: str, certs_dir: Path) -> None:
    payload = _payload(_material_do_emitente(certs_dir))
    with httpx.Client(timeout=_TIMEOUT_HTTP) as cliente:
        emissao = _json(
            cliente.post(f"{url}/SefinNacional/nfse", json={"dpsXmlGZipB64": payload}),
            201,
            "emissão --no-mtls",
        )
        if emissao["tipoAmbiente"] != 2:
            raise FalhaDeSmoke(
                f"emissão --no-mtls: esperava tipoAmbiente 2, veio {emissao['tipoAmbiente']}"
            )


# ----------------------------------------------------------------------------------- execução
def _executar() -> None:
    with tempfile.TemporaryDirectory(prefix="nfse-smoke-") as bruto:
        base = Path(bruto)
        com_tls = base / "mtls"
        com_tls.mkdir()
        with _servidor(com_tls, modo_mtls=True) as (url, certs_dir):
            _conferir_mtls(url, certs_dir)
        sys.stdout.write("ok: mTLS real (emissão 201, E1209/E2210 sem certificado)\n")
        sem_tls = base / "sem-mtls"
        sem_tls.mkdir()
        with _servidor(sem_tls, modo_mtls=False) as (url, certs_dir):
            _conferir_sem_mtls(url, certs_dir)
        sys.stdout.write("ok: --no-mtls (emissão 201 sobre HTTP puro)\n")


def principal() -> int:
    try:
        _executar()
    except FalhaDeSmoke as erro:
        sys.stderr.write(f"{erro}\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
