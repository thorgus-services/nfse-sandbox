"""Teste do cross-check ``xmllint`` do corpus (``scripts/xmllint_check.sh``).

O script valida ``examples/{dps,nfse,eventos}/*.xml`` com o libxml2 de sistema contra os
XSD de ``docs/official/xsd/`` — caminho independente do resolver em memória de
``core/xsd.py``. O 1.01 é validado contra uma cópia temporária com o patch de
``TSSerieDPS``; este teste garante que o corpus commitado continua íntegro.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Final

import pytest

pytestmark = pytest.mark.integration

_RAIZ: Final = Path(__file__).resolve().parents[3]
_SCRIPT: Final = _RAIZ / "scripts" / "xmllint_check.sh"
_LIMITE: Final = 120


def test_xmllint_valida_corpus_commitado(tmp_path: Path) -> None:
    resultado = subprocess.run(
        ["bash", str(_SCRIPT)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=_LIMITE,
        check=False,
    )
    assert resultado.returncode == 0, resultado.stderr + resultado.stdout
    exemplos = _RAIZ / "examples"
    total = sum(
        len(list((exemplos / tipo).glob("*.xml")))
        for tipo in ("dps", "nfse", "eventos")
    )
    assert resultado.stdout.strip() == f"ok: {total} arquivos validados pelo xmllint"
