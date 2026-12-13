"""Auditoria rastreável do catálogo `E####`: código implementado × raiser × teste.

A tabela curada abaixo é a fonte da rastreabilidade: cada código do contrato que o
simulador **implementa** aponta para a classe de exceção que o levanta (`módulo.classe`).
O teste guarda três invariantes:

1. a tabela cobre exatamente `errors.CODIGOS_CONTRATO` menos as duas entradas que existem
   apenas no catálogo (`E2246`/`E2247`, DV de CNPJ/CPF sem algoritmo oficial);
2. cada raiser existe em `nfse_sandbox` e o seu `.codigo` coincide com a chave da tabela;
3. cada raiser é exercitado por pelo menos um teste do repositório (fora deste arquivo).

`E999` não é exceção de domínio: é o fallback sintetizado por
`errors._resposta_interna` quando o código não tem tradução no contexto; a tabela o
registra sem raiser e a guarda (3) procura o código no teste que o exercita.
"""

from __future__ import annotations

import re
from pathlib import Path
from types import MappingProxyType
from typing import Final

import pytest

from nfse_sandbox.api import deps
from nfse_sandbox.certs import inspect
from nfse_sandbox.core import codec, ids, rules, signature, use_cases, xsd
from nfse_sandbox.errors import CODIGOS_CONTRATO, ContextoErro

pytestmark = pytest.mark.unit

# Códigos presentes no contrato que não têm regra no simulador: o DV de CNPJ/CPF não tem
# algoritmo oficial documentado, então não existe raiser (ver `core/rules.py`).
SEM_RAISER: Final = frozenset({"E2246", "E2247"})


def _ator(contexto: ContextoErro) -> deps.AtorNaoIdentificado:
    """O `codigo` de `AtorNaoIdentificado` é de instância: depende do contexto (Sefin × ADN)."""
    return deps.AtorNaoIdentificado(contexto, "auditoria")


# `codigo -> raisers`. Mais de um quando o mesmo fato é levantado em pontos distintos
# (formato do Id na DPS × concatenação; chave substituída na DPS × distribuição;
# certificado inspecionado × ator da borda).
_RAISERS: Final = MappingProxyType(
    {
        # core/rules.py — regras de negócio
        "E0004": (rules.DpsIdDivergenteDaConcatenacao, ids.IdDpsInvalido),
        "E0006": (rules.AmbienteDivergente,),
        "E0008": (rules.EmissaoPosteriorAoProcessamento,),
        "E0014": (rules.ConjuntoJaEmitido,),
        "E0015": (rules.CompetenciaPosteriorAEmissao,),
        "E0042": (use_cases.ChaveSubstituidaInexistente, ids.ChaveSubstituidaInvalida),
        "E0084": (rules.EmitenteSemEstabelecimentoNoMunicipio,),
        "E0112": (rules.PrestadorIdentificadoPorNif,),
        "E0120": (rules.InscricaoMunicipalSemComplemento,),
        "E0121": (rules.NomePrestadorInformado,),
        "E0128": (rules.EnderecoPrestadorInformado,),
        "E0625": (rules.AliquotaNaoPermitidaNoSimples,),
        "E0812": (rules.AutorEventoDiferenteDoCertificado,),
        "E0822": (rules.PrazoCancelamentoExpirado,),
        "E0823": (rules.ValorAcimaDoLimiteDeCancelamento,),
        "E1289": (rules.ProporcaoIssqnInconsistente,),
        "E1831": (rules.NfseInexistenteParaEvento,),
        "E2241": (rules.ChaveNaoReferenciaSolicitante,),
        "E2243": (rules.CnpjBaseDivergente,),
        "E2244": (rules.CnpjECpfNaConsulta,),
        "E2245": (rules.ProcuracaoInexistente,),
        "E9996": (rules.EmissaoPorTomadorOuIntermediario,),
        # core/codec.py — área de dados compactada
        "E1225": (codec.PayloadInvalido,),
        "E1226": (codec.XmlMalformado,),
        "E1228": (codec.PrefixoNamespaceInvalido,),
        "E1229": (codec.XmlForaDeUtf8,),
        # core/signature.py — XMLDSig
        "E0714": (signature.AssinaturaInvalida,),
        "E0717": (signature.AssinaturaAusente,),
        "E0718": (signature.AssinanteDivergente,),
        # core/xsd.py — validação de esquema
        "E1235": (xsd.SchemaInvalido,),
        # core/ids.py — identificadores
        "E1263": (ids.ChaveDivergente,),
        # core/use_cases.py — distribuição ADN
        "E2220": (use_cases.NenhumDFeParaOProcessamento,),
        "E2230": (use_cases.NsuInexistente,),
        "E2240": (use_cases.NenhumDocumentoParaChave,),
        # borda — certificado do transmissor
        "E1209": (inspect.CertificadoSemCnpjCpf, _ator(ContextoErro.EMISSAO)),
        "E2210": (_ator(ContextoErro.ADN),),
        # fallback sintetizado por errors._resposta_interna (não é exceção de domínio)
        "E999": (),
    }
)

_RAIZ_TESTES: Final = Path(__file__).resolve().parents[1]


def _codigo_do_raiser(raiser: object) -> str | None:
    return getattr(raiser, "codigo", None)


def _modulo_do_raiser(raiser: object) -> str:
    return raiser.__module__ if isinstance(raiser, type) else type(raiser).__module__


def _fontes_de_teste() -> dict[str, str]:
    """Fontes dos testes do repositório, excluindo este arquivo (ele cita todos os nomes)."""
    proprio = Path(__file__).resolve()
    return {
        caminho.relative_to(_RAIZ_TESTES).as_posix(): caminho.read_text(
            encoding="utf-8"
        )
        for caminho in sorted(_RAIZ_TESTES.rglob("test_*.py"))
        if caminho.resolve() != proprio
    }


def test_tabela_cobre_exatamente_os_codigos_implementados():
    implementados = CODIGOS_CONTRATO - SEM_RAISER
    assert set(_RAISERS) == implementados
    assert SEM_RAISER <= CODIGOS_CONTRATO


def test_cada_raiser_existe_e_carrega_o_codigo_da_tabela():
    for codigo, raisers in _RAISERS.items():
        if codigo == "E999":
            assert raisers == (), "E999 é fallback sintetizado, não exceção de domínio"
            continue
        assert raisers, codigo
        for raiser in raisers:
            assert _modulo_do_raiser(raiser).startswith("nfse_sandbox."), raiser
            assert _codigo_do_raiser(raiser) == codigo, (codigo, raiser)


def _exercitado(nome: str, fonte: str) -> bool:
    """O teste cita o raiser num `pytest.raises(...)` ou o constrói diretamente."""
    return bool(
        re.search(rf"pytest\.raises\(\s*(?:\w+\.)*{nome}\b", fonte)
        or re.search(rf"\b{nome}\(", fonte)
    )


def test_cada_codigo_implementado_e_exercitado_por_algum_teste():
    fontes = _fontes_de_teste()
    assert fontes, "nenhum teste encontrado para a auditoria"
    for codigo, raisers in _RAISERS.items():
        if codigo == "E999":
            assert any('"E999"' in fonte for fonte in fontes.values()), codigo
            continue
        for raiser in raisers:
            nome = (
                raiser.__name__ if isinstance(raiser, type) else type(raiser).__name__
            )
            assert any(_exercitado(nome, fonte) for fonte in fontes.values()), (
                codigo,
                nome,
            )
