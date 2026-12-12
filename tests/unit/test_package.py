"""Smoke test do esqueleto do pacote (fase 1 — sem código de negócio)."""

import pytest

import nfse_sandbox


@pytest.mark.unit
def test_version_exposta():
    assert nfse_sandbox.__version__ == "0.1.0"
