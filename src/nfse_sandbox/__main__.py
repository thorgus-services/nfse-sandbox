"""CLI do simulador: interpreta as flags, monta ``Settings`` e sobe o uvicorn.

O root da aplicação é :func:`nfse_sandbox.app.create_app`; esta camada só faz o que é
inevitavelmente de processo: parser ``--port --db --reset --no-mtls --certs-dir``, criação do
diretório do banco, apagamento do arquivo no ``--reset`` e as opções TLS do servidor.

No modo mTLS o handshake usa ``ssl_cert_reqs=OPTIONAL`` (sem certificado de cliente não há
falha de TLS, só a resposta JSON ``E1209``/``E2210``) e o protocolo HTTP é
:class:`nfse_sandbox.tls.H11ProtocolComCertificado`, que publica o PEM do cliente no escopo
ASGI — o uvicorn 0.56.0 não o faz sozinho. Os arquivos vêm de ``--certs-dir``:
``servidor.crt``/``servidor.key`` (handshake), ``ca.crt`` quando existir, e o material de
assinatura lido pelo ``create_app``.

Design: ``specs/005-api/design.md`` §1.8 e §3.6.
"""

from __future__ import annotations

import argparse
import ssl
from pathlib import Path
from typing import Any, Final

import uvicorn

from nfse_sandbox.app import create_app
from nfse_sandbox.config import Settings

__all__ = ["apagar_banco", "opcoes_do_servidor", "principal", "settings_da_cli"]

_RAIZ: Final = Path(__file__).resolve().parents[2]
_ARQUIVO_SERVIDOR_CERTIFICADO: Final = "servidor.crt"
_ARQUIVO_SERVIDOR_CHAVE: Final = "servidor.key"
_ARQUIVO_CA: Final = "ca.crt"
_ARQUIVO_BANCO_PADRAO: Final = "simulador.db"
_ARQUIVO_PROTOCOLO_MTLS: Final = "nfse_sandbox.tls:H11ProtocolComCertificado"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nfse-sandbox",
        description="Simulador (não oficial) da API da NFS-e Nacional — homologação.",
    )
    parser.add_argument("--port", type=int, default=8000, help="porta HTTP/HTTPS")
    parser.add_argument(
        "--db",
        type=Path,
        default=_RAIZ / "var" / _ARQUIVO_BANCO_PADRAO,
        help="caminho do SQLite (padrão: var/simulador.db)",
    )
    parser.add_argument(
        "--reset", action="store_true", help="apaga o banco antes de recriar o esquema"
    )
    parser.add_argument(
        "--no-mtls",
        action="store_true",
        help="HTTP puro, sem certificado de cliente (modo de desenvolvimento)",
    )
    parser.add_argument(
        "--certs-dir",
        type=Path,
        default=_RAIZ / "certs",
        help="diretório dos certificados e do material de assinatura",
    )
    return parser


def apagar_banco(db_path: Path) -> None:
    """Remove o banco (e os artefatos do WAL) para o ``--reset`` recriar do zero."""
    for sufixo in ("", "-wal", "-shm"):
        arquivo = db_path.with_name(db_path.name + sufixo)
        if arquivo.is_file():
            arquivo.unlink()


def settings_da_cli(argumentos: argparse.Namespace) -> Settings:
    """``Namespace`` da CLI → ``Settings``; cria o diretório do banco e aplica o ``--reset``."""
    db_path = argumentos.db.resolve()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if argumentos.reset:
        apagar_banco(db_path)
    return Settings(
        porta=argumentos.port,
        db_path=db_path,
        certs_dir=argumentos.certs_dir.resolve(),
        xsd_dir_101=_RAIZ / "docs" / "official" / "xsd" / "1.01",
        xsd_dir_102=_RAIZ / "docs" / "official" / "xsd" / "1.02",
        modo_mtls=not argumentos.no_mtls,
        aceita_dps_sem_assinatura=False,
    )


def opcoes_do_servidor(settings: Settings) -> dict[str, Any]:
    """Opções do ``uvicorn`` para o modo configurado (HTTP puro ou HTTPS ``OPTIONAL``)."""
    opcoes: dict[str, Any] = {
        "host": "127.0.0.1",
        "port": settings.porta,
        "log_level": "info",
    }
    if not settings.modo_mtls:
        return opcoes
    opcoes.update(
        ssl_certfile=str(settings.certs_dir / _ARQUIVO_SERVIDOR_CERTIFICADO),
        ssl_keyfile=str(settings.certs_dir / _ARQUIVO_SERVIDOR_CHAVE),
        ssl_cert_reqs=ssl.CERT_OPTIONAL,
        http=_ARQUIVO_PROTOCOLO_MTLS,
    )
    ca = settings.certs_dir / _ARQUIVO_CA
    if ca.is_file():
        opcoes["ssl_ca_certs"] = str(ca)
    return opcoes


def principal(argv: list[str] | None = None) -> None:
    """Entrada do ``python -m nfse_sandbox``."""
    settings = settings_da_cli(_parser().parse_args(argv))
    uvicorn.run(create_app(settings), **opcoes_do_servidor(settings))


if __name__ == "__main__":
    principal()
