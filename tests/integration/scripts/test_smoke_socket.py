"""Teste de integração do smoke de socket real (``scripts/smoke_socket.py``).

O script sobe uvicorn em subprocesso (TLS real, ``--no-mtls`` e o protocolo
``H11ProtocolComCertificado``) e assina uma DPS própria; exercitá-lo como processo é a
única forma de provar o caminho de produção sem ``TestClient``. Marcado ``slow`` porque
gera certificados RSA e sobe dois servidores.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Final

import pytest

pytestmark = [pytest.mark.integration, pytest.mark.slow]

_RAIZ: Final = Path(__file__).resolve().parents[3]
_SCRIPT: Final = _RAIZ / "scripts" / "smoke_socket.py"
_LIMITE: Final = 300


def test_smoke_socket_confere_mtls_no_mtls_e_certificado_ausente(
    tmp_path: Path,
) -> None:
    resultado = subprocess.run(
        [sys.executable, str(_SCRIPT)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=_LIMITE,
        check=False,
    )
    assert resultado.returncode == 0, resultado.stderr + resultado.stdout
    assert resultado.stdout.count("ok:") == 2, resultado.stdout
