"""Boundary de importação da borda: ``api → core`` unidirecional.

Complementa ``tests/unit/core/test_import_boundary.py`` olhando de fora para
dentro: os módulos de ``api/`` só podem depender de stdlib, FastAPI/pydantic e
das camadas internas permitidas (``core``, ``certs``, ``errors``, ``config``),
nunca do composition root (``app``, ``__main__``, ``tls``) nem de infraestrutura
que pertence aos adaptadores (``sqlite3``, ``lxml``, ``signxml``,
``cryptography``, ``uvicorn``).

Como o teste do core, a varredura é estática (``ast``): nenhum módulo é
importado durante a análise e criar o import proibido quebra o teste.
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

# Terceiros que a borda pode usar diretamente (pydantic só em models.py).
_TERCEIROS_PERMITIDOS = frozenset({"fastapi", "pydantic"})
_CAMADAS_INTERNAS = frozenset({"api", "certs", "config", "core", "errors"})
_MODULOS_DO_ROOT = frozenset({"app", "__main__", "tls"})
_INFRAESTRUTURA_DE_ADAPTADOR = frozenset(
    {"cryptography", "lxml", "signxml", "sqlite3", "uvicorn"}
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


def _camada_interna(nome: str) -> str | None:
    prefixo = f"{NOME_PACOTE}."
    if not nome.startswith(prefixo):
        return None
    return nome[len(prefixo) :].split(".")[0]


def _modulos_da_api() -> dict[str, Path]:
    return {
        rel: caminho for rel, caminho in _modulos().items() if rel.startswith("api/")
    }


def test_api_importa_apenas_stdlib_borda_e_camadas_internas():
    for rel, caminho in _modulos_da_api().items():
        for nome in _importacoes(caminho):
            camada = _camada_interna(nome)
            if camada is not None:
                assert camada in _CAMADAS_INTERNAS, (rel, nome)
            else:
                raiz = _raiz(nome)
                assert (
                    raiz in sys.stdlib_module_names or raiz in _TERCEIROS_PERMITIDOS
                ), (
                    rel,
                    nome,
                )


def test_api_nao_importa_o_composition_root():
    for rel, caminho in _modulos_da_api().items():
        for nome in _importacoes(caminho):
            assert _camada_interna(nome) not in _MODULOS_DO_ROOT, (rel, nome)


def test_api_nao_importa_infraestrutura_de_adaptador():
    for rel, caminho in _modulos_da_api().items():
        for nome in _importacoes(caminho):
            assert _raiz(nome) not in _INFRAESTRUTURA_DE_ADAPTADOR, (rel, nome)


def test_pydantic_existe_apenas_em_api_models():
    usadores = {
        rel
        for rel, caminho in _modulos().items()
        if any(_raiz(nome) == "pydantic" for nome in _importacoes(caminho))
    }
    assert usadores == {"api/models.py"}
