"""Testes de integração do gerador de certificados de teste (scripts/gen_certs.py).

O script é exercitado como processo real (subprocess com ``cwd=tmp_path``), sem tocar
os certificados/banco do repositório; a compatibilidade dos nomes com o composition
root é provada montando ``create_app`` sobre o diretório gerado (sem servidor vivo).
Documentos fictícios com DV válido; nenhum dado fiscal real.
"""

from __future__ import annotations

import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Final

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nfse_sandbox.app import create_app
from nfse_sandbox.certs.inspect import TitularCertificado, inspecionar_titular
from nfse_sandbox.config import Settings

pytestmark = pytest.mark.integration

_RAIZ: Final = Path(__file__).resolve().parents[3]
_SCRIPT: Final = _RAIZ / "scripts" / "gen_certs.py"
_CNPJ: Final = "11222333000181"
_CPF: Final = "12345678909"
_VALIDO_DE: Final = datetime(2020, 1, 1, tzinfo=timezone.utc)
_VALIDO_ATE: Final = datetime(2100, 1, 1, tzinfo=timezone.utc)
_SEM_CPF: Final = ("ca", "emitente", "servidor")
_COM_CPF: Final = (*_SEM_CPF, "tomador")


def _executar(tmp_path: Path, *extras: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(_SCRIPT),
            "--certs-dir",
            str(tmp_path / "certs"),
            *extras,
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )


def _arquivos(certs_dir: Path) -> list[str]:
    return sorted(p.name for p in certs_dir.iterdir())


def _esperados(nomes: tuple[str, ...]) -> list[str]:
    return sorted(f"{nome}.{ext}" for nome in nomes for ext in ("crt", "key"))


def test_gen_certs_com_cnpj_gera_seis_arquivos_pem(tmp_path: Path) -> None:
    resultado = _executar(tmp_path, "--cnpj", _CNPJ)
    assert resultado.returncode == 0, resultado.stderr
    certs_dir = tmp_path / "certs"
    assert _arquivos(certs_dir) == _esperados(_SEM_CPF)
    for nome in _SEM_CPF:
        x509.load_pem_x509_certificate((certs_dir / f"{nome}.crt").read_bytes())
        serialization.load_pem_private_key(
            (certs_dir / f"{nome}.key").read_bytes(), password=None
        )


def test_gen_certs_com_cpf_gera_oito_arquivos_pem(tmp_path: Path) -> None:
    resultado = _executar(tmp_path, "--cnpj", _CNPJ, "--cpf", _CPF)
    assert resultado.returncode == 0, resultado.stderr
    assert _arquivos(tmp_path / "certs") == _esperados(_COM_CPF)


def test_gen_certs_titulares_conferem_com_documentos_informados(
    tmp_path: Path,
) -> None:
    resultado = _executar(tmp_path, "--cnpj", _CNPJ, "--cpf", _CPF)
    assert resultado.returncode == 0, resultado.stderr
    certs_dir = tmp_path / "certs"
    emitente = inspecionar_titular((certs_dir / "emitente.crt").read_bytes())
    assert emitente == TitularCertificado(tipo="CNPJ", documento=_CNPJ)
    tomador = inspecionar_titular((certs_dir / "tomador.crt").read_bytes())
    assert tomador == TitularCertificado(tipo="CPF", documento=_CPF)


def test_gen_certs_validade_fixa_2020_2100_utc(tmp_path: Path) -> None:
    resultado = _executar(tmp_path, "--cnpj", _CNPJ, "--cpf", _CPF)
    assert resultado.returncode == 0, resultado.stderr
    for arquivo in sorted((tmp_path / "certs").glob("*.crt")):
        cert = x509.load_pem_x509_certificate(arquivo.read_bytes())
        assert cert.not_valid_before_utc == _VALIDO_DE, arquivo.name
        assert cert.not_valid_after_utc == _VALIDO_ATE, arquivo.name


@pytest.mark.parametrize(
    "cnpj",
    ["1122233300018", "112223330001811", "1122233300018a", "11.222.333/0001-81"],
)
def test_gen_certs_cnpj_malformado_sai_2_sem_arquivos(
    tmp_path: Path, cnpj: str
) -> None:
    resultado = _executar(tmp_path, "--cnpj", cnpj)
    assert resultado.returncode == 2
    certs_dir = tmp_path / "certs"
    assert not certs_dir.exists() or not any(certs_dir.iterdir())


@pytest.mark.parametrize("cpf", ["1234567890", "123456789099", "1234567890a"])
def test_gen_certs_cpf_malformado_sai_2_sem_arquivos(tmp_path: Path, cpf: str) -> None:
    resultado = _executar(tmp_path, "--cnpj", _CNPJ, "--cpf", cpf)
    assert resultado.returncode == 2
    certs_dir = tmp_path / "certs"
    assert not certs_dir.exists() or not any(certs_dir.iterdir())


def test_gen_certs_reexecucao_sobrescreve_com_exit_0(tmp_path: Path) -> None:
    primeira = _executar(tmp_path, "--cnpj", _CNPJ, "--cpf", _CPF)
    assert primeira.returncode == 0, primeira.stderr
    certs_dir = tmp_path / "certs"
    anterior = (certs_dir / "emitente.crt").read_bytes()
    segunda = _executar(tmp_path, "--cnpj", _CNPJ, "--cpf", _CPF)
    assert segunda.returncode == 0, segunda.stderr
    assert _arquivos(certs_dir) == _esperados(_COM_CPF)
    assert (certs_dir / "emitente.crt").read_bytes() != anterior
    titular = inspecionar_titular((certs_dir / "emitente.crt").read_bytes())
    assert titular == TitularCertificado(tipo="CNPJ", documento=_CNPJ)


@pytest.mark.parametrize("modo_mtls", [True, False])
def test_create_app_monta_com_certificados_gerados(
    tmp_path: Path, modo_mtls: bool
) -> None:
    resultado = _executar(tmp_path, "--cnpj", _CNPJ, "--cpf", _CPF)
    assert resultado.returncode == 0, resultado.stderr
    (tmp_path / "var").mkdir()
    settings = Settings(
        porta=8000,
        db_path=tmp_path / "var" / "simulador.db",
        certs_dir=tmp_path / "certs",
        xsd_dir_101=_RAIZ / "docs" / "official" / "xsd" / "1.01",
        xsd_dir_102=_RAIZ / "docs" / "official" / "xsd" / "1.02",
        modo_mtls=modo_mtls,
        aceita_dps_sem_assinatura=False,
        versao_aplicativo="simulador-1.0",
    )
    app = create_app(settings)
    assert isinstance(app, FastAPI)
    with TestClient(app):
        pass
