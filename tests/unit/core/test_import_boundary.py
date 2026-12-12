"""Boundary de importação: faz valer a tabela de pureza da arquitetura.

Fonte: `.harness/rules/architecture.md` ("Canonical layout and module purity").
O teste lê o código-fonte com ``ast`` — nenhum módulo é importado durante a
varredura, então cada regra fica verificada estaticamente e sem efeito
colateral. A pureza não depende de convenção: criar o import proibido quebra o
teste.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

import nfse_sandbox

RAIZ_PACOTE = Path(nfse_sandbox.__file__).resolve().parent
NOME_PACOTE = RAIZ_PACOTE.name

pytestmark = pytest.mark.unit

# Layout canônico: módulo fora destes nomes viola a arquitetura.
_MODULOS_RAIZ = frozenset({"__init__", "__main__", "app", "config", "errors", "tls"})
_MODULOS_CORE = frozenset(
    {
        "__init__",
        "codec",
        "eventos",
        "ids",
        "nfse",
        "ports",
        "rules",
        "signature",
        "store",
        "use_cases",
        "xsd",
    }
)
_MODULOS_API = frozenset(
    {"__init__", "adn", "deps", "models", "parametrizacao", "sefin"}
)
_MODULOS_CERTS = frozenset({"__init__", "generate", "inspect"})

# Stdlib puro: sem I/O, sem import dinâmico e sem terceiros.
_MODULOS_PUROS = (
    "core/__init__.py",
    "core/ids.py",
    "core/codec.py",
    "core/ports.py",
    "core/rules.py",
    "core/nfse.py",
    "core/eventos.py",
    # Os orquestradores também não tocam disco nem banco: tudo entra injetado (design §1.3).
    "core/use_cases.py",
)
_IMPORTS_PROIBIDOS_EM_PUROS = frozenset(
    {
        "http",
        "importlib",
        "os",
        "pathlib",
        "shutil",
        "socket",
        "sqlite3",
        "subprocess",
        "tempfile",
        "urllib",
    }
)

# Dependência exclusiva: raiz do import -> arquivos que podem usá-la.
_EXCLUSIVOS: tuple[tuple[str, frozenset[str]], ...] = (
    ("sqlite3", frozenset({"core/store.py"})),
    ("lxml", frozenset({"core/xsd.py"})),
    ("signxml", frozenset({"core/signature.py"})),
    ("cryptography", frozenset({"certs/generate.py", "certs/inspect.py"})),
    ("pydantic", frozenset({"api/models.py"})),
    (
        "fastapi",
        frozenset({"api/adn.py", "api/parametrizacao.py", "api/sefin.py", "app.py"}),
    ),
    ("uvicorn", frozenset({"__main__.py", "tls.py"})),
)

# A camada core não depende da borda nem de frameworks.
_FRAMEWORKS_PROIBIDOS = frozenset({"fastapi", "pydantic", "starlette", "uvicorn"})
_MODULOS_DE_BORDA = frozenset(
    {
        f"{NOME_PACOTE}.api",
        f"{NOME_PACOTE}.app",
        f"{NOME_PACOTE}.__main__",
        f"{NOME_PACOTE}.tls",
    }
)


def _modulos() -> dict[str, Path]:
    return {
        caminho.relative_to(RAIZ_PACOTE).as_posix(): caminho
        for caminho in sorted(RAIZ_PACOTE.rglob("*.py"))
    }


def _pacote_do_arquivo(caminho: Path) -> list[str]:
    partes = [NOME_PACOTE, *caminho.relative_to(RAIZ_PACOTE).with_suffix("").parts]
    if caminho.name != "__init__.py":
        partes.pop()
    return partes


def _nome_do_from(caminho: Path, no: ast.ImportFrom) -> str:
    if no.level == 0:
        return no.module or ""
    base = _pacote_do_arquivo(caminho)
    if no.level > 1:
        base = base[: len(base) - (no.level - 1)]
    sufixo = no.module.split(".") if no.module else []
    return ".".join([*base, *sufixo])


def _importacoes(caminho: Path) -> set[str]:
    arvore = ast.parse(caminho.read_text(encoding="utf-8"))
    nomes: set[str] = set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            nomes.update(alias.name for alias in no.names)
        elif isinstance(no, ast.ImportFrom):
            nomes.add(_nome_do_from(caminho, no))
    return nomes


def _raiz(nome: str) -> str:
    return nome.split(".")[0]


def _arquivos_que_importam(raiz: str) -> set[str]:
    return {
        rel
        for rel, caminho in _modulos().items()
        if any(_raiz(nome) == raiz for nome in _importacoes(caminho))
    }


def _permitido(rel: str) -> bool:
    partes = Path(rel).with_suffix("").parts
    if len(partes) == 1:
        return partes[0] in _MODULOS_RAIZ
    if partes[0] == "api":
        return len(partes) == 2 and partes[1] in _MODULOS_API
    if partes[0] == "core":
        return len(partes) == 2 and partes[1] in _MODULOS_CORE
    if partes[0] == "certs":
        return len(partes) == 2 and partes[1] in _MODULOS_CERTS
    return False


def test_nenhum_modulo_fora_da_whitelist():
    fora = sorted(rel for rel in _modulos() if not _permitido(rel))
    assert fora == []


def test_modulos_puros_importam_apenas_stdlib():
    modulos = _modulos()
    for rel in _MODULOS_PUROS:
        for nome in _importacoes(modulos[rel]):
            raiz = _raiz(nome)
            assert raiz not in _IMPORTS_PROIBIDOS_EM_PUROS, (rel, nome)
            if raiz == NOME_PACOTE:
                assert nome.startswith(f"{NOME_PACOTE}.core"), (rel, nome)
            else:
                assert raiz in sys.stdlib_module_names, (rel, nome)


@pytest.mark.parametrize(("pacote", "esperado"), _EXCLUSIVOS)
def test_dependencia_exclusiva(pacote: str, esperado: frozenset[str]):
    assert _arquivos_que_importam(pacote) == esperado


def test_core_nao_importa_borda_nem_frameworks():
    for rel, caminho in _modulos().items():
        if not rel.startswith("core/"):
            continue
        for nome in _importacoes(caminho):
            assert _raiz(nome) not in _FRAMEWORKS_PROIBIDOS, (rel, nome)
            assert nome not in _MODULOS_DE_BORDA, (rel, nome)
            assert not any(
                nome.startswith(f"{borda}.") for borda in _MODULOS_DE_BORDA
            ), (rel, nome)


def test_analise_estatica_nao_pode_ser_burlada_por_import_dinamico():
    for rel, caminho in _modulos().items():
        arvore = ast.parse(caminho.read_text(encoding="utf-8"))
        for no in ast.walk(arvore):
            if isinstance(no, ast.Name):
                assert no.id != "__import__", rel
            elif isinstance(no, ast.Attribute):
                alvo = no.value
                assert not (
                    isinstance(alvo, ast.Name)
                    and alvo.id == "importlib"
                    and no.attr == "import_module"
                ), rel
