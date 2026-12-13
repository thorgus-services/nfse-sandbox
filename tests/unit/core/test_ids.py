"""Testes unitários dos value objects de identificação (core/ids.py)."""

from dataclasses import FrozenInstanceError

import pytest

from nfse_sandbox.core.ids import (
    Chave,
    ChaveDivergente,
    ChaveSubstituidaInvalida,
    IdDps,
    IdDpsInvalido,
    LacunaDvNaoDocumentada,
    LacunaMapeamentoAlfanumerico,
    Leiaute,
    calcular_dv,
)

pytestmark = pytest.mark.unit

# Corpos sintéticos anonimizados (49 posições): inscrição federal zerada.
# Cada um difere apenas no código numérico final para fixar o resto do módulo 11.
CORPO_REST0 = "3550308120000000000000000000000000012612000000001"
CORPO_REST1 = "3550308120000000000000000000000000012612000000007"
CORPO_REST10 = "3550308120000000000000000000000000012612000000006"
CORPO_DV9 = "3550308120000000000000000000000000012612000000002"
CHAVE_DV9 = f"NFS{CORPO_DV9}9"

# Placeholder do contrato (docs/notas-implementacao.md §3.4): DV inválido.
CHAVE_PLACEHOLDER = "NFS25075072211222333000181000000000000126111234567890"

# Leiaute 1.02: inscrição e código aleatório admitem letras.
CHAVE_102_ALFANUMERICA = "NFS355030812" + "12ABC340001991" + "0" * 22 + "A1B2" + "0"

# Vetores de forma (50 posições sem o literal), um por variante de leiaute.
POSICOES_50_DIGITOS = "35503082211222333000181000000000010026121234567896"
POSICOES_50_ALFANUMERICAS = "355030822AB2223330001810000000000100261200001ABCD1"

CORPO_ID_DPS_101 = "3550308" + "2" + "0" * 14 + "0" * 20
CORPO_ID_DPS_102 = "3550308" + "2" + "12ABC340001991" + "0" * 20


def test_dv_numerico_vetor_sintetico_resto_2_devolve_9():
    assert calcular_dv(CORPO_DV9) == 9


def test_build_e_parse_da_chave_101():
    chave = Chave.build(CORPO_DV9, Leiaute.V1_01)
    assert chave.valor == CHAVE_DV9
    assert chave.corpo == CORPO_DV9
    assert chave.dv_verificado is True
    assert Chave.parse(CHAVE_DV9, Leiaute.V1_01) == chave


def test_chave_e_imutavel():
    chave = Chave.parse(CHAVE_DV9, Leiaute.V1_01)
    atributo = "valor"
    with pytest.raises(FrozenInstanceError):
        setattr(chave, atributo, "outra chave")


def test_id_dps_fora_do_formato_carrega_e0004():
    with pytest.raises(IdDpsInvalido) as erro:
        IdDps.parse("DPS123", Leiaute.V1_01)
    assert erro.value.codigo == "E0004"


def test_chave_fora_do_formato_carrega_e1263():
    with pytest.raises(ChaveDivergente) as erro:
        Chave.parse("NFS123", Leiaute.V1_01)
    assert erro.value.codigo == "E1263"


def test_chave_com_dv_divergente_carrega_e1263():
    with pytest.raises(ChaveDivergente) as erro:
        Chave.parse(CHAVE_PLACEHOLDER, Leiaute.V1_01)
    assert erro.value.codigo == "E1263"


def test_chave_substituida_com_dv_invalido_carrega_e0042():
    with pytest.raises(ChaveSubstituidaInvalida) as erro:
        Chave.parse_substituida(CHAVE_PLACEHOLDER, Leiaute.V1_01)
    assert erro.value.codigo == "E0042"


def test_chave_102_alfanumerica_e_rejeitada_no_leiaute_101():
    with pytest.raises(ChaveDivergente):
        Chave.parse(CHAVE_102_ALFANUMERICA, Leiaute.V1_01)


def test_forma_nao_identifica_leiaute_102_numerica_aceita_nos_dois():
    # Uma chave 1.02 só de dígitos satisfaz a regex 1.01; só o leiaute explícito a distingue.
    chave_102 = Chave.parse(CHAVE_DV9, Leiaute.V1_02)
    chave_101 = Chave.parse(CHAVE_DV9, Leiaute.V1_01)
    assert chave_102.leiaute is Leiaute.V1_02
    assert chave_101.leiaute is Leiaute.V1_01


def test_id_dps_102_alfanumerico_aceito_e_rejeitado_no_101():
    id_dps = IdDps.parse(f"DPS{CORPO_ID_DPS_102}", Leiaute.V1_02)
    assert id_dps.corpo == CORPO_ID_DPS_102
    with pytest.raises(IdDpsInvalido):
        IdDps.parse(f"DPS{CORPO_ID_DPS_102}", Leiaute.V1_01)


def test_build_id_dps_prefixa_literal_e_valida():
    id_dps = IdDps.build(CORPO_ID_DPS_101, Leiaute.V1_01)
    assert id_dps.valor == f"DPS{CORPO_ID_DPS_101}"
    assert IdDps.parse(id_dps.valor, Leiaute.V1_01) == id_dps


@pytest.mark.parametrize(
    ("corpo", "resto"),
    [(CORPO_REST0, 0), (CORPO_REST1, 1), (CORPO_REST10, 10)],
)
def test_lacuna_oficial_dv_com_resto_sem_clamp(corpo, resto):
    """Restos 0/1/10 não têm clamp documentado — declarados, nunca inventados."""
    with pytest.raises(LacunaDvNaoDocumentada) as erro:
        calcular_dv(corpo)
    assert erro.value.resto == resto


def test_lacuna_oficial_mapeamento_alfanumerico_do_dv():
    with pytest.raises(LacunaMapeamentoAlfanumerico):
        calcular_dv("1" * 48 + "A")


def test_chave_102_alfanumerica_e_aceita_sem_verificar_dv():
    chave = Chave.parse(CHAVE_102_ALFANUMERICA, Leiaute.V1_02)
    assert chave.dv_verificado is False


def test_build_chave_102_com_letras_nao_inventa_dv():
    corpo = "355030812" + "12ABC340001991" + "0" * 22 + "A1B2"
    with pytest.raises(LacunaMapeamentoAlfanumerico):
        Chave.build(corpo, Leiaute.V1_02)


def test_municipio_sao_as_sete_primeiras_posicoes_do_corpo():
    """A distribuição e as regras de evento resolvem a parametrização por essas posições."""
    chave = Chave.build("355030812" + "0" * 40, Leiaute.V1_01)

    assert chave.municipio == "3550308"
    assert chave.corpo.startswith(chave.municipio)


def test_municipio_de_chave_102_vem_do_mesmo_bloco():
    """A chave 1.02 também começa no Cód.Mun., mesmo com o DV não verificável."""
    chave = Chave.parse(CHAVE_102_ALFANUMERICA, Leiaute.V1_02)

    assert chave.municipio == CHAVE_102_ALFANUMERICA.removeprefix("NFS")[:7]


def test_cabe_no_leiaute_aceita_a_forma_numerica_nos_dois_leiautes():
    """Uma chave numérica de 50 posições satisfaz 1.01 e 1.02."""
    assert Chave.cabe_no_leiaute(POSICOES_50_DIGITOS, Leiaute.V1_01) is True
    assert Chave.cabe_no_leiaute(POSICOES_50_DIGITOS, Leiaute.V1_02) is True


def test_cabe_no_leiaute_so_aceita_letras_no_leiaute_102():
    assert Chave.cabe_no_leiaute(POSICOES_50_ALFANUMERICAS, Leiaute.V1_02) is True
    assert Chave.cabe_no_leiaute(POSICOES_50_ALFANUMERICAS, Leiaute.V1_01) is False


def test_cabe_no_leiaute_nao_confere_o_dv():
    """Somente forma: o DV segue sendo responsabilidade do value object."""
    posicoes = CHAVE_PLACEHOLDER.removeprefix("NFS")

    assert Chave.cabe_no_leiaute(posicoes, Leiaute.V1_01) is True
    with pytest.raises(ChaveDivergente):
        Chave.parse(CHAVE_PLACEHOLDER, Leiaute.V1_01)


@pytest.mark.parametrize(
    ("posicoes", "leiaute"),
    [
        ("", Leiaute.V1_02),
        (POSICOES_50_DIGITOS[:-1], Leiaute.V1_01),
        (POSICOES_50_DIGITOS + "0", Leiaute.V1_01),
        (POSICOES_50_ALFANUMERICAS.lower(), Leiaute.V1_02),
        (None, Leiaute.V1_02),
    ],
)
def test_cabe_no_leiaute_recusa_qualquer_coisa_fora_da_forma(posicoes, leiaute):
    assert Chave.cabe_no_leiaute(posicoes, leiaute) is False
