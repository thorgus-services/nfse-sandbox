"""Gera os certificados de teste do simulador: CA, e-CNPJ, servidor e e-CPF opcional.

Adapter de borda (AD-1): só orquestra ``nfse_sandbox.certs.generate`` e grava os PEM
em ``--certs-dir`` com os nomes que ``__main__.py``/``create_app`` esperam
(``ca.crt``/``ca.key``, ``emitente.*``, ``servidor.*`` e, com ``--cpf``, ``tomador.*``).
A validade é fixa (2020–2100 UTC) porque o signxml confere ``notBefore``/``notAfter``
mesmo sem validar cadeia. O CLI valida só a forma do documento (14/11 dígitos), não
o DV (AD-6) — use os fictícios do README (``11222333000181`` / ``12345678909``).

Uso: ``uv run scripts/gen_certs.py --cnpj 11222333000181 [--cpf 12345678909]``.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Final

from nfse_sandbox.certs.generate import (
    ConfiguracaoCertificado,
    DocumentoCertificado,
    MaterialCertificado,
    gerar_autoridade_certificadora,
    gerar_certificado_cliente,
    gerar_certificado_servidor,
)

_RAIZ: Final = Path(__file__).resolve().parents[1]
_VALIDO_DE: Final = datetime(2020, 1, 1, tzinfo=timezone.utc)
_VALIDO_ATE: Final = datetime(2100, 1, 1, tzinfo=timezone.utc)


def _documento_de(tamanho: int, rotulo: str) -> Callable[[str], str]:
    """Validador de argparse: só forma (dígitos + tamanho); erro sai 2 antes de gerar."""

    def validar(valor: str) -> str:
        if len(valor) != tamanho or not valor.isdigit():
            raise argparse.ArgumentTypeError(
                f"{rotulo} deve ter exatamente {tamanho} dígitos"
            )
        return valor

    return validar


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gen_certs",
        description=(
            "Gera os certificados de teste do simulador "
            "(CA, emitente e-CNPJ, servidor e tomador e-CPF opcional)."
        ),
    )
    parser.add_argument(
        "--cnpj",
        required=True,
        type=_documento_de(14, "CNPJ"),
        help="CNPJ do emitente (14 dígitos, sem pontuação)",
    )
    parser.add_argument(
        "--cpf",
        type=_documento_de(11, "CPF"),
        default=None,
        help="CPF do tomador (11 dígitos, sem pontuação; opcional)",
    )
    parser.add_argument(
        "--certs-dir",
        type=Path,
        default=_RAIZ / "certs",
        help="diretório de saída (padrão: <raiz>/certs)",
    )
    return parser


def _configuracao(nome: str) -> ConfiguracaoCertificado:
    return ConfiguracaoCertificado(nome, _VALIDO_DE, _VALIDO_ATE)


def _gravar(certs_dir: Path, nome: str, material: MaterialCertificado) -> None:
    (certs_dir / f"{nome}.crt").write_bytes(material.certificado_pem)
    (certs_dir / f"{nome}.key").write_bytes(material.chave_privada_pem)


def principal(argv: list[str] | None = None) -> None:
    argumentos = _parser().parse_args(argv)
    certs_dir: Path = argumentos.certs_dir
    certs_dir.mkdir(parents=True, exist_ok=True)
    ca = gerar_autoridade_certificadora(_configuracao("CA de teste do simulador"))
    _gravar(certs_dir, "ca", ca)
    emitente = gerar_certificado_cliente(
        _configuracao("Emitente de teste"),
        ca,
        DocumentoCertificado("CNPJ", argumentos.cnpj),
    )
    _gravar(certs_dir, "emitente", emitente)
    servidor = gerar_certificado_servidor(_configuracao("Servidor de teste"), ca)
    _gravar(certs_dir, "servidor", servidor)
    if argumentos.cpf is not None:
        tomador = gerar_certificado_cliente(
            _configuracao("Tomador de teste"),
            ca,
            DocumentoCertificado("CPF", argumentos.cpf),
        )
        _gravar(certs_dir, "tomador", tomador)


if __name__ == "__main__":
    principal()
