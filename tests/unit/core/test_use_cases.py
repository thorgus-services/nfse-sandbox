"""Testes unitários da orquestração CQS (core/use_cases.py).

São dublês **só** os colaboradores que precisam de material externo — codec (bytes), XSD
(``lxml`` + arquivos), assinatura (``signxml`` + certificados) — e o banco. As regras, os value
objects e os builders são os módulos reais: ``rules``/``ids``/``nfse``/``eventos`` são core puro
e stubá-los deixaria o teste sem valor (``.harness/rules/testing.md``). Assim a chave gerada é
conferida contra a concatenação da DPS de verdade e cada ``E####`` chega pelo caminho real.

Cobrem a task T09: emissão feliz, cada etapa do pipeline propagando o próprio código, ``tpAmb=1``
rejeitado **antes** de qualquer escrita, ``subst`` encadeando o ``105102`` com NSUs consecutivos,
registro de evento com ``nSeqEvento`` por (chave, tipo), consultas sem efeito colateral e a
distribuição fundindo NFS-e + eventos por NSU da inscrição.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import FrozenInstanceError, dataclass, replace
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from nfse_sandbox.core import eventos as eventos_modulo
from nfse_sandbox.core import nfse as nfse_modulo
from nfse_sandbox.core import rules
from nfse_sandbox.core import use_cases as use_cases_modulo
from nfse_sandbox.core.codec import PayloadInvalido, XmlMalformado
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
from nfse_sandbox.core.ports import (
    RegistroDps,
    RegistroEvento,
    RegistroInvalido,
    RegistroNfse,
)
from nfse_sandbox.core.rules import (
    AcessoDeTerceiro,
    AmbienteDivergente,
    Ator,
    AutorEventoDiferenteDoCertificado,
    ChaveNaoReferenciaSolicitante,
    CnpjBaseDivergente,
    CnpjECpfNaConsulta,
    ConjuntoJaEmitido,
    NfseInexistenteParaEvento,
    ParametrizacaoMunicipal,
    ProcuracaoInexistente,
)
from nfse_sandbox.core.signature import AssinaturaAusente, AssinaturaInvalida
from nfse_sandbox.core.use_cases import (
    ChaveDeRotaInvalida,
    ChaveSubstituidaInexistente,
    ConsultaDeDFe,
    ConsultaDeDps,
    ConsultaDeEventos,
    ConsultaDeNfse,
    ConsultaPorChave,
    ConsultarDps,
    DependenciasConsulta,
    DependenciasEmissao,
    DependenciasEvento,
    DistribuirDFe,
    DistribuirPorChave,
    DocumentoDistribuido,
    DtoEventoRegistrado,
    DtoNfseEmitida,
    EmitirNfse,
    FichaEmitente,
    ListarEventos,
    LoteDistribuido,
    NenhumDFeParaOProcessamento,
    NenhumDocumentoParaChave,
    NsuDistribuicaoInvalido,
    NsuInexistente,
    ObterNfse,
    Operacao,
    PedidoDeEmissao,
    PedidoDeEvento,
    PedidoForaDaRota,
    Plataforma,
    RegistrarEvento,
    Regras,
    Resposta,
)
from nfse_sandbox.core.xsd import SchemaInvalido

pytestmark = pytest.mark.unit

# ----------------------------------------------------------------------------- cena base
_NS = 'xmlns="http://www.sped.fazenda.gov.br/nfse"'
_MUN = "3550308"
_CNPJ = "11222333000181"
_CNPJ_ALFANUMERICO = "12ABC34501DE35"
_CNPJ_FILIAL = "11222333000199"
_CNPJ_TOMADOR = "99887766000155"
_CNPJ_AUTOR_FISCAL = "33333333000199"
_CPF = "12345678901"
_CPF_OUTRO = "12345678902"
_FUSO = timezone(timedelta(hours=-3))
_AGORA = datetime(2026, 12, 5, 12, 0, 0, tzinfo=_FUSO)
_VER_APLIC = "SIMULADOR-0.1.0"
# 50 posições na forma 1.02: 9 numéricas + 14 [0-9A-Z] + 22 numéricas + 4 [0-9A-Z] + DV.
_CHAVE_ALFANUMERICA_102 = "355030822AB2223330001810000000000100261200001ABCD1"


def _corpo(
    numero: int,
    *,
    municipio: str = _MUN,
    inscricao: str = _CNPJ,
    tipo_inscricao: str = "2",
    codigo: str = "000000002",
    ano_mes: str = "2612",
) -> str:
    """As 49 posições do corpo da chave no leiaute 1.01 (notas §3.1)."""
    return (
        municipio
        + "2"
        + tipo_inscricao
        + inscricao.zfill(14)
        + str(numero).zfill(13)
        + ano_mes
        + codigo
    )


def _chave_valida(numero: int, **mudanca: Any) -> Chave:
    """Chave 1.01 com DV computável: varre o ``Cód.Num.`` até ``ids`` aceitar."""
    for tentativa in range(1, 80):
        corpo = _corpo(numero, codigo=f"{tentativa:09d}", **mudanca)
        try:
            return Chave.build(corpo, Leiaute.V1_01)
        except ValueError:
            continue
    raise AssertionError(f"sem Cód.Num. com DV válido para o número {numero}")


def _chave_de_rota(numero: int, **mudanca: Any) -> str:
    """As 50 posições que o contrato chama de ``chaveAcesso`` (corpo + DV)."""
    return _chave_valida(numero, **mudanca).valor.removeprefix("NFS")


def _dv_computavel(corpo: str) -> bool:
    """Verdadeiro quando ``ids.calcular_dv`` fecha (fora da lacuna oficial 0/1/10)."""
    try:
        calcular_dv(corpo)
    except LacunaDvNaoDocumentada:
        return False
    return True


# ``Cód.Num.`` (9 posições) com DV módulo 11 computável, por NSU da inscrição base. Com um
# código fixo, parte dos NSUs cai na lacuna oficial (resto 0/1/10) de ``ids.calcular_dv`` —
# motivo pelo qual a borda entrega um código novo a cada emissão
# (``Operacao.codigo_numerico_da_chave``).
def _codigo_para(nsu: int) -> str:
    for tentativa in range(1, 80):
        codigo = f"{tentativa:09d}"
        try:
            Chave.build(_corpo(nsu, codigo=codigo), Leiaute.V1_01)
        except ValueError:
            continue
        return codigo
    raise AssertionError(f"sem Cód.Num. com DV válido para o NSU {nsu}")


_CODIGOS_POR_NSU = tuple(_codigo_para(nsu) for nsu in range(1, 25))


def _id_dps(numero: str = "100", serie: str = "1", **mudanca: Any) -> str:
    municipio = mudanca.get("municipio", _MUN)
    inscricao = mudanca.get("inscricao_prestador", _CNPJ)
    tipo = "2" if mudanca.get("tipo_identificacao", "CNPJ") == "CNPJ" else "1"
    return (
        f"DPS{municipio}{tipo}{inscricao.zfill(14)}{serie.zfill(5)}{numero.zfill(15)}"
    )


def _dps(
    *,
    tp_amb: str = "2",
    numero: str = "100",
    serie: str = "1",
    municipio: str = _MUN,
    inscricao_prestador: str = _CNPJ,
    tipo_identificacao: str = "CNPJ",
    tp_emit: str = "1",
    im: str | None = None,
    substituindo: str | None = None,
    versao: str = "1.01",
) -> str:
    """DPS 1.01 pelos olhos das regras: só os grupos que ``rules.fatos_da_dps`` consulta."""
    identificador = _id_dps(
        numero,
        serie,
        municipio=municipio,
        inscricao_prestador=inscricao_prestador,
        tipo_identificacao=tipo_identificacao,
    )
    prest = f"<{tipo_identificacao}>{inscricao_prestador}</{tipo_identificacao}>"
    if im is not None:
        prest += f"<IM>{im}</IM>"
    prest += "<regTrib><opSimpNac>1</opSimpNac><regEspTrib>0</regEspTrib></regTrib>"
    subst = (
        ""
        if substituindo is None
        else f"<subst><chSubstda>{substituindo}</chSubstda><cMotivo>01</cMotivo>"
        "<xMotivo>Erro na prestação</xMotivo></subst>"
    )
    return (
        f'<DPS {_NS} versao="{versao}">'
        f'<infDPS Id="{identificador}">'
        f"<tpAmb>{tp_amb}</tpAmb>"
        "<dhEmi>2026-12-01T12:00:00-03:00</dhEmi>"
        f"<verAplic>{_VER_APLIC}</verAplic>"
        f"<serie>{serie}</serie>"
        f"<nDPS>{numero}</nDPS>"
        "<dCompet>2026-12-01</dCompet>"
        f"<tpEmit>{tp_emit}</tpEmit>"
        f"<cLocEmi>{municipio}</cLocEmi>"
        f"<prest>{prest}</prest>"
        f"<toma><CNPJ>{_CNPJ_TOMADOR}</CNPJ><xNome>Tomador de teste</xNome></toma>"
        f"<serv><locPrest><cLocPrestacao>{municipio}</cLocPrestacao></locPrest>"
        "<cServ><cTribNac>010101</cTribNac><xDescServ>Serviço de teste</xDescServ>"
        "</cServ></serv>"
        "<valores><vServPrest><vServ>1000.00</vServ></vServPrest>"
        "<trib><tribMun><tribISSQN>1</tribISSQN><tpRetISSQN>1</tpRetISSQN>"
        "<pAliq>2.00</pAliq></tribMun></trib></valores>"
        f"{subst}"
        "</infDPS></DPS>"
    )


def _pedido(chave: str, codigo: str = "101101", autor: str = _CNPJ) -> str:
    """``pedRegEvento`` com ``Id`` = ``PRE`` + chave + código, como o leiaute exige."""
    grupo = (
        "<e101101><cMotivo>1</cMotivo><xMotivo>Erro</xMotivo></e101101>"
        if codigo == "101101"
        else f"<e{codigo}><xDesc>Cancelamento de NFS-e por Substituição</xDesc>"
        f"<cMotivo>01</cMotivo><chSubstituta>{_chave_de_rota(900)}</chSubstituta>"
        "</e105102>"
    )
    return (
        f'<pedRegEvento {_NS} versao="1.01">'
        f'<infPedReg Id="PRE{chave}{codigo}">'
        "<tpAmb>2</tpAmb>"
        f"<verAplic>{_VER_APLIC}</verAplic>"
        "<dhEvento>2026-12-04T10:00:00-03:00</dhEvento>"
        f"<CNPJAutor>{autor}</CNPJAutor>"
        f"<chNFSe>{chave}</chNFSe>"
        f"{grupo}"
        "</infPedReg></pedRegEvento>"
    )


def _endereco() -> nfse_modulo.EnderecoEmitente:
    return nfse_modulo.EnderecoEmitente(
        logradouro="Rua de Teste",
        numero="100",
        bairro="Centro",
        uf="SP",
        cep="01001000",
    )


def _ficha(**mudanca: Any) -> FichaEmitente:
    base: dict[str, Any] = {
        "nome": "CONTRIBUINTE SIMULADO",
        "endereco": _endereco(),
        "descricao_municipio_emissor": "SAO PAULO",
        "descricao_local_prestacao": "SAO PAULO",
        "descricao_tributacao_nacional": "Serviços de fiscalização",
        "aliquota_aplicada": "2.00",
    }
    base.update(mudanca)
    return FichaEmitente(**base)


# ------------------------------------------------------------------ fakes à mão dos ports
class Banco:
    """Estado compartilhado dos repositórios; ``escritas`` é o rastro de efeito colateral."""

    def __init__(self) -> None:
        self.nfses: dict[str, RegistroNfse] = {}
        self.dps: dict[str, RegistroDps] = {}
        self.eventos: list[RegistroEvento] = []
        self.nsu: dict[str, int] = {}
        self.escritas: list[str] = []

    def aloca_nsu(self, inscricao: str) -> int:
        self.nsu[inscricao] = atual = self.nsu.get(inscricao, 0) + 1
        return atual


class RepoNfse:
    def __init__(self, banco: Banco) -> None:
        self._banco = banco

    def persistir(self, registro: RegistroNfse) -> None:
        if not self._unicos(registro):
            raise RegistroInvalido("nsu", f"repetido na inscrição {registro.inscricao}")
        self._banco.escritas.append("nfse.persistir")
        self._banco.nfses[registro.chave.valor] = registro

    def _unicos(self, registro: RegistroNfse) -> bool:
        return all(
            (outro.inscricao, outro.nsu) != (registro.inscricao, registro.nsu)
            for outro in self._banco.nfses.values()
        )

    def por_chave(self, chave: Chave) -> RegistroNfse | None:
        return self._banco.nfses.get(chave.valor)

    def existe(self, chave: Chave) -> bool:
        return chave.valor in self._banco.nfses

    def por_inscricao(
        self, inscricao: str, nsu_apos: int, limite: int
    ) -> tuple[RegistroNfse, ...]:
        selecionadas = [
            registro
            for registro in self._banco.nfses.values()
            if registro.inscricao == inscricao and registro.nsu > nsu_apos
        ]
        return tuple(sorted(selecionadas, key=lambda r: r.nsu)[:limite])


class RepoDps:
    def __init__(self, banco: Banco) -> None:
        self._banco = banco

    def persistir(self, registro: RegistroDps) -> None:
        self._banco.escritas.append("dps.persistir")
        self._banco.dps[registro.id_dps.valor] = registro

    def vincular_chave(self, id_dps: IdDps, chave: Chave) -> None:
        self._banco.escritas.append("dps.vincular")
        atual = self._banco.dps[id_dps.valor]
        self._banco.dps[id_dps.valor] = RegistroDps(
            id_dps=atual.id_dps, versao=atual.versao, xml=atual.xml, chave=chave
        )

    def por_id(self, id_dps: IdDps) -> RegistroDps | None:
        return self._banco.dps.get(id_dps.valor)


class RepoEvento:
    def __init__(self, banco: Banco) -> None:
        self._banco = banco

    def persistir(self, registro: RegistroEvento) -> None:
        self._banco.escritas.append("evento.persistir")
        self._banco.eventos.append(registro)

    def por_nfse(self, chave: Chave) -> tuple[RegistroEvento, ...]:
        return tuple(
            sorted(
                (e for e in self._banco.eventos if e.chave_ref == chave),
                key=lambda e: e.nsu,
            )
        )

    def por_nsu(self, nsu: int) -> RegistroEvento | None:
        return next((e for e in self._banco.eventos if e.nsu == nsu), None)

    def por_inscricao(
        self, inscricao: str, nsu_apos: int, limite: int
    ) -> tuple[RegistroEvento, ...]:
        selecionados = [
            e
            for e in self._banco.eventos
            if e.inscricao == inscricao and e.nsu > nsu_apos
        ]
        return tuple(sorted(selecionados, key=lambda e: e.nsu)[:limite])

    def por_tipo_seq(
        self, chave: Chave, codigo_evento: str, num_seq_evento: int
    ) -> RegistroEvento | None:
        return next(
            (
                e
                for e in self._banco.eventos
                if e.chave_ref == chave
                and e.codigo_evento == codigo_evento
                and e.num_seq_evento == num_seq_evento
            ),
            None,
        )


class SeqNsu:
    def __init__(self, banco: Banco) -> None:
        self._banco = banco

    def proximo_nsu(self, inscricao: str) -> int:
        self._banco.escritas.append("nsu.proximo")
        return self._banco.aloca_nsu(inscricao)

    def nsu_atual(self, inscricao: str) -> int:
        return self._banco.nsu.get(inscricao, 0)


# ------------------------------------------------------- dublês de codec/xsd/assinatura
class Adaptadores:
    """Codec, XSD e assinatura como fakes à mão; builders e regras são os módulos reais."""

    def __init__(self, dps_xml: str) -> None:
        self.dps_xml = dps_xml
        self.pedido_xml = ""
        self.chamadas: list[str] = []
        self.erros: dict[str, BaseException] = {}
        self.municipios_lidos: list[str] = []
        self.cadastro = ParametrizacaoMunicipal(municipio=_MUN)

    def falhar(self, etapa: str, erro: BaseException) -> None:
        self.erros[etapa] = erro

    def _passo(self, nome: str, resultado: str = "") -> str:
        self.chamadas.append(nome)
        if nome in self.erros:
            raise self.erros[nome]
        return resultado

    def respostas(self) -> Resposta:
        return Resposta(
            decodificar=self._decodificar,
            codificar=lambda xml: self._passo("codificar", f"B64({xml[:16]})"),
            validar_xml=self._validar,
            verificar_dps=self._verificar_dps,
            verificar_pedido=self._verificar_pedido,
            assinar_nfse=lambda xml: self._assinar("nfse", xml),
            assinar_evento=lambda xml: self._assinar("evento", xml),
        )

    def _assinar(self, documento: str, xml: str) -> str:
        """Comentário depois da raiz: o texto continua XML válido para as regras seguintes."""
        self._passo(f"assinar_{documento}")
        return f"{xml}\n<!-- assinado: {documento} -->"

    def _decodificar(self, payload: str) -> str:
        return self._passo("decodificar", self.pedido_xml or self.dps_xml)

    def _validar(self, xml: str) -> None:
        self._passo("validar_xml")
        raizes = ("<DPS", "<NFSe", "<pedRegEvento", "<evento")
        if not any(raiz in xml for raiz in raizes):
            raise AssertionError(
                f"validar_xml sem documento reconhecível: {xml[:40]!r}"
            )

    def _verificar_dps(self, xml: str) -> None:
        self._passo("verificar_dps")
        if "<DPS" not in xml:
            raise AssertionError("verificar_dps fora da DPS")

    def _verificar_pedido(self, xml: str) -> None:
        self._passo("verificar_pedido")
        if "pedRegEvento" not in xml:
            raise AssertionError("verificar_pedido fora do pedRegEvento")

    def parametrizacao(self, municipio: str) -> ParametrizacaoMunicipal:
        self.municipios_lidos.append(municipio)
        return replace(self.cadastro, municipio=municipio)

    def regras(self) -> Regras:
        """Regras, value objects e builders reais; só o dataset resolve por aqui."""
        return Regras(
            fatos_da_dps=rules.fatos_da_dps,
            fatos_do_pedido=rules.fatos_do_pedido_evento,
            conferir_emissao=rules.conferir_emissao,
            conferir_evento=rules.conferir_evento,
            conferir_proporcao=rules.conferir_proporcao_issqn_do_documento,
            parametrizacao=self.parametrizacao,
            exigir_leiaute_de_emissao=nfse_modulo.exigir_leiaute_de_emissao,
            construir_nfse=nfse_modulo.construir_nfse,
            construir_evento=eventos_modulo.construir_evento,
            construir_pedido_substituicao=eventos_modulo.construir_pedido_substituicao,
            autorizar_distribuicao=rules.autorizar_distribuicao,
            conferir_referencia_da_chave=rules.conferir_referencia_da_chave,
            conferir_titularidade=rules.conferir_titularidade_da_consulta,
        )


def _gerador_de_codigo(banco: Banco) -> Callable[[], str]:
    """Alinha o ``Cód.Num.`` ao NSU que acabou de ser alocado (a lacuna de DV é por número)."""

    def gerar() -> str:
        return _CODIGOS_POR_NSU[banco.nsu.get(_CNPJ, 1) - 1]

    return gerar


def _gerador_de_codigo_aleatorio() -> Callable[[], str]:
    """``Cód.Aleat.`` de 4 posições variando a cada chamada (o core repete até o DV fechar)."""
    sequencia = iter(range(10**4))
    return lambda: f"{next(sequencia):04d}"


def _operacao(
    banco: Banco,
    *,
    autor_evento_fiscal: str | None = _CNPJ_AUTOR_FISCAL,
    tamanho_lote: int = 10,
    agora: datetime = _AGORA,
    ficha_do_emitente: Callable[[Any], FichaEmitente] | None = None,
    codigo_aleatorio_da_chave: Callable[[], str] | None = None,
) -> Operacao:
    return Operacao(
        agora=agora,
        plataforma=Plataforma(_VER_APLIC, tamanho_lote),
        codigo_numerico_da_chave=_gerador_de_codigo(banco),
        codigo_aleatorio_da_chave=(
            codigo_aleatorio_da_chave or _gerador_de_codigo_aleatorio()
        ),
        ficha_do_emitente=ficha_do_emitente or (lambda fatos: _ficha()),
        autor_evento_fiscal=autor_evento_fiscal,
    )


@dataclass
class Cenario:
    """Ports e dublês prontos para montar handlers, como o composition root fará (T15)."""

    adaptadores: Adaptadores
    banco: Banco
    operacao: Operacao

    def emissao(self) -> EmitirNfse:
        a = self.adaptadores
        return EmitirNfse(
            DependenciasEmissao(
                respostas=a.respostas(),
                regras=a.regras(),
                operacao=self.operacao,
                nfse_comando=RepoNfse(self.banco),
                nfse_consulta=RepoNfse(self.banco),
                dps_comando=RepoDps(self.banco),
                dps_consulta=RepoDps(self.banco),
                evento_comando=RepoEvento(self.banco),
                evento_consulta=RepoEvento(self.banco),
                nsu_comando=SeqNsu(self.banco),
            )
        )

    def evento(self) -> RegistrarEvento:
        a = self.adaptadores
        return RegistrarEvento(
            DependenciasEvento(
                respostas=a.respostas(),
                regras=a.regras(),
                operacao=self.operacao,
                nfse_consulta=RepoNfse(self.banco),
                evento_comando=RepoEvento(self.banco),
                evento_consulta=RepoEvento(self.banco),
                nsu_comando=SeqNsu(self.banco),
            )
        )

    def consulta(self) -> DependenciasConsulta:
        a = self.adaptadores
        return DependenciasConsulta(
            respostas=a.respostas(),
            regras=a.regras(),
            operacao=self.operacao,
            nfse_consulta=RepoNfse(self.banco),
            dps_consulta=RepoDps(self.banco),
            evento_consulta=RepoEvento(self.banco),
            nsu_consulta=SeqNsu(self.banco),
        )


def _cenario(dps_xml: str = "", **mudanca: Any) -> Cenario:
    xml = _dps() if dps_xml == "" else dps_xml
    banco = Banco()
    return Cenario(Adaptadores(xml), banco, _operacao(banco, **mudanca))


def _emitir(cenario: Cenario) -> DtoNfseEmitida:
    cenario.adaptadores.pedido_xml = ""
    return cenario.emissao().executar(PedidoDeEmissao("PAYLOAD", Ator(_CNPJ)))


def _semear_nota(cenario: Cenario, numero: int, inscricao: str = _CNPJ) -> RegistroNfse:
    """NFS-e já emitida e distribuída, gravada direto no dublê de banco."""
    nsu = cenario.banco.aloca_nsu(inscricao)
    registro = RegistroNfse(
        chave=_chave_valida(numero, inscricao=inscricao),
        id_dps=IdDps(_id_dps(numero=str(numero)), Leiaute.V1_01),
        versao="1.01",
        xml="<NFSe/>",
        dh_emissao=_AGORA,
        inscricao=inscricao,
        nsu=nsu,
    )
    cenario.banco.nfses[registro.chave.valor] = registro
    return registro


def _emitida(cenario: Cenario) -> RegistroNfse:
    """Rodou a emissão; devolve o registro persistido (nota 1 da inscrição)."""
    _emitir(cenario)
    return next(iter(cenario.banco.nfses.values()))


def _chave_emitida(cenario: Cenario) -> str:
    """Emite e limpa o rastro de escrita: os testes seguintes só veem o próprio efeito."""
    chave = _emitida(cenario).chave.valor.removeprefix("NFS")
    cenario.banco.escritas.clear()
    return chave


def _registrar(
    cenario: Cenario,
    chave: str,
    autor: str = _CNPJ,
    ator: str = _CNPJ,
    codigo: str = "101101",
) -> DtoEventoRegistrado:
    """Pedido de ``autor`` transmitido pelo certificado de ``ator`` — só o E0812 os distingue."""
    cenario.adaptadores.pedido_xml = _pedido(chave, codigo=codigo, autor=autor)
    return cenario.evento().executar(PedidoDeEvento(chave, "PAYLOAD", Ator(ator)))


# ------------------------------------------------------------------------ emissão: feliz
def test_emissao_feliz_persiste_nfse_dps_e_devolve_dto() -> None:
    cenario = _cenario()
    dto = _emitir(cenario)

    assert isinstance(dto, DtoNfseEmitida)
    assert dto.nsu == 1
    assert dto.id_dps == _id_dps()
    assert len(dto.chave) == 50 and dto.chave.isdigit()
    assert dto.nfse_xml.startswith("B64(")
    assert dto.evento_substituicao is None
    assert dto.processado_em == _AGORA
    assert cenario.banco.escritas == ["nsu.proximo", "nfse.persistir", "dps.persistir"]
    assert cenario.adaptadores.chamadas == [
        "decodificar",
        "validar_xml",
        "verificar_dps",
        "assinar_nfse",
        "validar_xml",
        "codificar",
    ]


def test_emissao_usa_a_chave_real_do_builder_e_a_inscricao_do_emitente() -> None:
    cenario = _cenario()
    dto = _emitir(cenario)
    registro = cenario.banco.nfses[f"NFS{dto.chave}"]

    assert registro.inscricao == _CNPJ
    assert registro.chave.corpo.startswith(f"{_MUN}22{_CNPJ}")
    assert registro.chave.dv_verificado
    assert registro.versao == "1.01"
    assert registro.dh_emissao == datetime.fromisoformat("2026-12-01T12:00:00-03:00")
    assert cenario.adaptadores.municipios_lidos == [_MUN]


def test_dps_persistida_fica_vinculada_a_chave_e_a_dps_original() -> None:
    cenario = _cenario()
    dto = _emitir(cenario)
    dps = cenario.banco.dps[_id_dps()]

    assert dps.chave == Chave.build(_corpo(1, codigo="000000002"), Leiaute.V1_01)
    assert dps.xml == _dps()
    assert dps.versao == "1.01"
    assert dps.chave is not None and dps.chave.valor == f"NFS{dto.chave}"


def test_nfse_persistida_e_assinada_e_o_trio_do_e1289_consistente() -> None:
    cenario = _cenario()
    registro = _emitida(cenario)

    assert registro.xml.startswith(f"<NFSe {_NS}")
    assert "assinado: nfse" in registro.xml
    rules.conferir_proporcao_issqn_do_documento(registro.xml)
    assert "<pAliqAplic>2.00</pAliqAplic>" in registro.xml


def test_infos_de_emissao_sao_montadas_a_partir_da_ficha_do_root() -> None:
    ficha = _ficha(
        observacoes="observação do município",
        municipio_incidencia="3550308",
        descricao_local_incidencia="Incidência no município",
    )
    cenario = _cenario(ficha_do_emitente=lambda fatos: ficha)

    registro = _emitida(cenario)

    assert "CONTRIBUINTE SIMULADO" in registro.xml
    assert "SAO PAULO" in registro.xml
    assert "observação do município" in registro.xml
    assert "<cLocIncid>3550308</cLocIncid>" in registro.xml
    assert "<xLocIncid>Incidência no município</xLocIncid>" in registro.xml


def test_comando_devolve_apenas_primitivos_nunca_entidades() -> None:
    cenario = _cenario()
    dto = _emitir(cenario)
    valores = list(vars(dto).values())

    assert not any(
        isinstance(valor, (RegistroNfse, RegistroDps, RegistroEvento))
        for valor in valores
    )
    assert all(v is None or isinstance(v, (str, int, datetime)) for v in valores)


# ----------------------------------------------------------------- emissão: gates de regra
def test_tpamb_producao_rejeita_antes_de_persistir_qualquer_coisa() -> None:
    cenario = _cenario(_dps(tp_amb="1"))

    with pytest.raises(AmbienteDivergente) as erro:
        _emitir(cenario)

    assert erro.value.codigo == "E0006"
    assert cenario.banco.escritas == []
    assert cenario.banco.nsu == {}
    assert cenario.adaptadores.chamadas == [
        "decodificar",
        "validar_xml",
        "verificar_dps",
    ]


def test_im_sem_complemento_no_cnc_rejeita_antes_de_persistir() -> None:
    cenario = _cenario(_dps(im="12345"))
    cenario.adaptadores.cadastro = replace(
        cenario.adaptadores.cadastro, informacoes_complementares_no_cnc=False
    )

    with pytest.raises(rules.InscricaoMunicipalSemComplemento) as erro:
        _emitir(cenario)

    assert erro.value.codigo == "E0120"
    assert cenario.banco.escritas == []


def test_cadastro_municipal_desligado_rejeita_e0084_antes_de_persistir() -> None:
    cenario = _cenario()
    cenario.adaptadores.cadastro = replace(
        cenario.adaptadores.cadastro, estabelecimento_no_municipio=False
    )

    with pytest.raises(rules.EmitenteSemEstabelecimentoNoMunicipio) as erro:
        _emitir(cenario)

    assert erro.value.codigo == "E0084"
    assert cenario.banco.escritas == []


@pytest.mark.parametrize(
    ("etapa", "erro", "esperado"),
    [
        ("decodificar", PayloadInvalido("base64", "payload"), "E1225"),
        ("decodificar", XmlMalformado("xml"), "E1226"),
        ("validar_xml", SchemaInvalido("xsd"), "E1235"),
        ("verificar_dps", AssinaturaInvalida("digest"), "E0714"),
        ("verificar_dps", AssinaturaAusente("sem assinatura"), "E0717"),
    ],
)
def test_cada_erro_de_recepcao_propaga_o_codigo_sem_escrever(
    etapa: str, erro: BaseException, esperado: str
) -> None:
    cenario = _cenario()
    cenario.adaptadores.falhar(etapa, erro)

    with pytest.raises(BaseException) as levantado:
        _emitir(cenario)

    assert levantado.value is not None
    assert getattr(levantado.value, "codigo", None) == esperado
    assert cenario.banco.escritas == []


def test_reemissao_da_mesma_dps_cai_em_e0014_sem_alocar_nsu() -> None:
    cenario = _cenario()
    _emitir(cenario)
    cenario.banco.escritas.clear()
    cenario.adaptadores.chamadas.clear()

    with pytest.raises(ConjuntoJaEmitido) as erro:
        _emitir(cenario)

    assert erro.value.codigo == "E0014"
    assert cenario.banco.escritas == []
    assert cenario.banco.nsu == {_CNPJ: 1}
    assert "decodificar" in cenario.adaptadores.chamadas


def test_persistencia_propaga_o_codigo_de_regra_antes_de_qualquer_escrita() -> None:
    """A ordem do pipeline é o contrato: recepção → regras → geração → escrita."""
    cenario = _cenario(_dps(tp_emit="2"))

    with pytest.raises(rules.EmissaoPorTomadorOuIntermediario) as erro:
        _emitir(cenario)

    assert erro.value.codigo == "E9996"
    assert cenario.banco.escritas == []
    assert cenario.adaptadores.chamadas == [
        "decodificar",
        "validar_xml",
        "verificar_dps",
    ]


def test_emissao_de_102_persiste_nfse_e_dps_com_versao_literal() -> None:
    cenario = _cenario(_dps(versao="1.02"))

    emitida = _emitir(cenario)

    registro = next(iter(cenario.banco.nfses.values()))
    dps = next(iter(cenario.banco.dps.values()))
    assert registro.versao == "1.02"
    assert dps.versao == "1.02"
    assert 'versao="1.02"' in registro.xml
    assert 'versao="1.02"' in dps.xml
    assert Chave.parse(f"NFS{emitida.chave}", Leiaute.V1_02).dv_verificado


def test_emissao_de_102_com_cnpj_alfanumerico_rejeita_sem_persistir() -> None:
    cenario = _cenario(_dps(versao="1.02", inscricao_prestador=_CNPJ_ALFANUMERICO))

    with pytest.raises(LacunaMapeamentoAlfanumerico):
        _emitir(cenario)

    assert cenario.banco.nfses == {}
    assert cenario.banco.dps == {}


def test_id_dps_fora_do_formato_propaga_e0004_antes_de_escrever() -> None:
    cenario = _cenario(_dps().replace(_id_dps(), "DPS123"))

    with pytest.raises(IdDpsInvalido) as erro:
        _emitir(cenario)

    assert erro.value.codigo == "E0004"
    assert cenario.banco.escritas == []


def test_id_dps_divergente_da_concatenacao_propaga_e0004() -> None:
    divergente = f"DPS{'9' * 42}"
    cenario = _cenario(_dps().replace(_id_dps(), divergente))

    with pytest.raises(rules.DpsIdDivergenteDaConcatenacao) as erro:
        _emitir(cenario)

    assert erro.value.codigo == "E0004"
    assert cenario.banco.escritas == []


# ------------------------------------------------------------- emissão: substituição (105102)
def test_emissao_com_subst_encadeia_evento_com_nsus_consecutivos() -> None:
    substituida = _chave_de_rota(900)
    cenario = _cenario(_dps(substituindo=substituida))
    _semear_nota(cenario, 900)
    cenario.banco.escritas.clear()

    dto = _emitir(cenario)
    evento = dto.evento_substituicao

    assert evento is not None
    assert evento.codigo_evento == "105102"
    assert dto.nsu == 2
    assert evento.nsu == 3
    assert evento.chave == substituida
    assert evento.num_seq_evento == 1
    assert [r.nsu for r in cenario.banco.eventos] == [3]
    assert cenario.banco.escritas == [
        "nsu.proximo",
        "nsu.proximo",
        "nfse.persistir",
        "dps.persistir",
        "evento.persistir",
    ]


def test_evento_de_substituicao_numero_o_documento_com_o_mesmo_nsu_persistido() -> None:
    cenario = _cenario(_dps(substituindo=_chave_de_rota(900)))
    _semear_nota(cenario, 900)

    dto = _emitir(cenario)
    registro = cenario.banco.eventos[0]

    assert dto.evento_substituicao is not None
    assert registro.nsu == dto.evento_substituicao.nsu
    assert f"<nDFSe>{registro.nsu}</nDFSe>" in registro.xml
    assert registro.inscricao == _CNPJ
    assert registro.chave_ref.valor == f"NFS{_chave_de_rota(900)}"
    assert registro.codigo_evento == "105102"


def test_segundo_105102_sobre_a_mesma_nota_incrementa_o_seq() -> None:
    substituida = _chave_de_rota(900)
    cenario = _cenario(_dps(substituindo=substituida, numero="100"))
    _semear_nota(cenario, 900)
    primeiro = _emitir(cenario)
    cenario.adaptadores.dps_xml = _dps(substituindo=substituida, numero="200")

    segundo = _emitir(cenario)

    assert primeiro.evento_substituicao is not None
    assert segundo.evento_substituicao is not None
    assert primeiro.evento_substituicao.num_seq_evento == 1
    assert segundo.evento_substituicao.num_seq_evento == 2
    assert segundo.evento_substituicao.nsu > primeiro.evento_substituicao.nsu


def test_substituicao_de_chave_inexistente_levanta_e0042_sem_escrever() -> None:
    cenario = _cenario(_dps(substituindo=_chave_de_rota(900)))

    with pytest.raises(ChaveSubstituidaInexistente) as erro:
        _emitir(cenario)

    assert erro.value.codigo == "E0042"
    assert cenario.banco.escritas == []
    assert cenario.banco.nsu == {}


def test_chave_substituida_com_dv_invalido_propaga_e0042() -> None:
    valido = _chave_de_rota(900)
    trocado = f"{valido[:-1]}{'9' if valido[-1] != '9' else '8'}"
    cenario = _cenario(_dps(substituindo=trocado))

    with pytest.raises(ChaveSubstituidaInvalida) as erro:
        _emitir(cenario)

    assert erro.value.codigo == "E0042"
    assert cenario.banco.escritas == []


def test_sem_autor_de_evento_configurado_a_subst_nao_gera_evento() -> None:
    """Nenhuma fonte do corpus dá o CNPJ do município: o fluxo fica desligado, documentado."""
    cenario = _cenario(_dps(substituindo=_chave_de_rota(900)), autor_evento_fiscal=None)
    _semear_nota(cenario, 900)

    dto = _emitir(cenario)

    assert dto.evento_substituicao is None
    assert cenario.banco.eventos == []
    assert dto.nsu == 2


# ------------------------------------------------------------------------- registrar evento
def test_registrar_evento_persiste_com_nsu_e_primeiro_seq() -> None:
    cenario = _cenario()
    nota = _emitida(cenario)
    chave = nota.chave.valor.removeprefix("NFS")
    cenario.banco.escritas.clear()
    cenario.adaptadores.chamadas.clear()

    dto = _registrar(cenario, chave)

    assert isinstance(dto, DtoEventoRegistrado)
    assert dto.codigo_evento == "101101"
    assert dto.num_seq_evento == 1
    assert dto.nsu == nota.nsu + 1
    assert dto.chave == chave
    assert dto.evento_xml.startswith("B64(")
    assert cenario.banco.escritas == ["nsu.proximo", "evento.persistir"]
    assert cenario.adaptadores.chamadas == [
        "decodificar",
        "validar_xml",
        "verificar_pedido",
        "assinar_evento",
        "validar_xml",
        "codificar",
    ]


def test_evento_lhe_o_municipio_da_chave_para_a_parametrizacao() -> None:
    cenario = _cenario()
    chave = _emitida(cenario).chave.valor.removeprefix("NFS")
    cenario.adaptadores.municipios_lidos.clear()

    _registrar(cenario, chave)

    assert cenario.adaptadores.municipios_lidos == [_MUN]


def test_segundo_evento_do_mesmo_tipo_incrementa_o_seq() -> None:
    cenario = _cenario()
    chave = _chave_emitida(cenario)

    primeiro = _registrar(cenario, chave)
    segundo = _registrar(cenario, chave)

    assert (primeiro.num_seq_evento, segundo.num_seq_evento) == (1, 2)
    assert segundo.nsu == primeiro.nsu + 1


def test_evento_de_tipo_diferente_tem_sequencial_proprio() -> None:
    cenario = _cenario()
    chave = _chave_emitida(cenario)
    _registrar(cenario, chave)

    outro = _registrar(cenario, chave, codigo="105102")

    assert outro.num_seq_evento == 1
    assert outro.codigo_evento == "105102"


def test_evento_para_nfse_inexistente_levanta_e1831_sem_escrever() -> None:
    cenario = _cenario()

    with pytest.raises(NfseInexistenteParaEvento) as erro:
        _registrar(cenario, _chave_de_rota(700))

    assert erro.value.codigo == "E1831"
    assert cenario.banco.escritas == []


def test_evento_de_rota_102_inexistente_levanta_e1831_sem_escrever() -> None:
    cenario = _cenario()

    with pytest.raises(NfseInexistenteParaEvento) as erro:
        _registrar(cenario, _CHAVE_ALFANUMERICA_102)

    assert erro.value.codigo == "E1831"
    assert cenario.banco.escritas == []


def test_autor_diferente_do_certificado_levanta_e0812() -> None:
    cenario = _cenario()
    chave = _chave_emitida(cenario)

    with pytest.raises(AutorEventoDiferenteDoCertificado) as erro:
        _registrar(cenario, chave, autor=_CNPJ_TOMADOR)

    assert erro.value.codigo == "E0812"
    assert cenario.banco.escritas == []


def test_pedido_apontando_para_outra_chave_e_rejeitado_antes_de_escrever() -> None:
    cenario = _cenario()
    nota = _emitida(cenario)
    chave_da_rota = nota.chave.valor.removeprefix("NFS")
    cenario.banco.escritas.clear()
    cenario.adaptadores.pedido_xml = _pedido(_chave_de_rota(700))

    with pytest.raises(PedidoForaDaRota) as erro:
        cenario.evento().executar(PedidoDeEvento(chave_da_rota, "PAYLOAD", Ator(_CNPJ)))

    assert erro.value.chave_da_rota == chave_da_rota
    assert cenario.banco.escritas == []


def test_transmitter_terceiro_nao_registra_evento() -> None:
    cenario = _cenario()
    chave = _chave_emitida(cenario)
    cenario.adaptadores.pedido_xml = _pedido(chave, autor=_CNPJ)

    with pytest.raises(AcessoDeTerceiro):
        cenario.evento().executar(PedidoDeEvento(chave, "PAYLOAD", Ator(_CNPJ_TOMADOR)))
    assert cenario.banco.eventos == []


def test_assinatura_do_pedido_e_conferida_e_propaga_e0714() -> None:
    cenario = _cenario()
    chave = _chave_emitida(cenario)
    cenario.adaptadores.falhar("verificar_pedido", AssinaturaInvalida("digest"))

    with pytest.raises(AssinaturaInvalida) as erro:
        _registrar(cenario, chave)

    assert erro.value.codigo == "E0714"
    assert cenario.banco.escritas == []


def test_pedido_com_esquema_invalido_propaga_e1235() -> None:
    cenario = _cenario()
    chave = _chave_emitida(cenario)
    cenario.adaptadores.falhar("validar_xml", SchemaInvalido("xsd"))

    with pytest.raises(SchemaInvalido) as erro:
        _registrar(cenario, chave)

    assert erro.value.codigo == "E1235"
    assert cenario.banco.escritas == []


# ------------------------------------------------------------------------ chave de rota
def test_chave_de_rota_numerica_usa_o_leiaute_de_origem() -> None:
    chave = use_cases_modulo._chave_de_rota(_chave_de_rota(700))

    assert chave.leiaute is Leiaute.V1_01
    assert chave.dv_verificado is True


def test_chave_de_rota_aceita_forma_102_alfanumerica_sem_verificar_dv() -> None:
    chave = use_cases_modulo._chave_de_rota(_CHAVE_ALFANUMERICA_102)

    assert chave.leiaute is Leiaute.V1_02
    assert chave.valor == f"NFS{_CHAVE_ALFANUMERICA_102}"
    assert chave.dv_verificado is False


def test_chave_de_rota_numerica_com_dv_divergente_segue_e1263() -> None:
    valida = _chave_de_rota(700)
    divergente = f"{valida[:-1]}{(int(valida[-1]) + 1) % 10}"

    with pytest.raises(ChaveDivergente) as erro:
        use_cases_modulo._chave_de_rota(divergente)

    assert erro.value.codigo == "E1263"


@pytest.mark.parametrize(
    "invalida",
    [
        _CHAVE_ALFANUMERICA_102[:-1],
        "355030822ab2223330001810000000000100261200001abcd1",
        "123",
    ],
)
def test_chave_de_rota_rejeita_formas_fora_dos_leiautes(invalida: str) -> None:
    with pytest.raises(ChaveDeRotaInvalida):
        use_cases_modulo._chave_de_rota(invalida)


# --------------------------------------------------------------------------------- consultas
def test_obter_nfse_devolve_dto_codificado_do_documento_persistido() -> None:
    cenario = _cenario()
    nota = _emitida(cenario)
    cenario.banco.escritas.clear()

    dto = ObterNfse(cenario.consulta()).executar(
        ConsultaDeNfse(nota.chave.valor.removeprefix("NFS"), Ator(_CNPJ))
    )

    assert dto is not None
    assert dto.chave == nota.chave.valor.removeprefix("NFS")
    assert dto.nsu == nota.nsu
    assert dto.inscricao == _CNPJ
    assert dto.id_dps == nota.id_dps.valor
    assert dto.versao == "1.01"
    assert dto.nfse_xml.startswith("B64(")
    assert dto.dh_emissao == nota.dh_emissao


def test_obter_nfse_sem_correspondencia_devolve_none_sem_escrever() -> None:
    cenario = _cenario()
    _emitida(cenario)
    cenario.banco.escritas.clear()

    dto = ObterNfse(cenario.consulta()).executar(
        ConsultaDeNfse(_chave_de_rota(700), Ator(_CNPJ))
    )

    assert dto is None
    assert cenario.banco.escritas == []


def test_obter_nfse_de_terceiro_levanta_acesso_de_terceiro() -> None:
    cenario = _cenario()
    nota = _emitida(cenario)

    with pytest.raises(AcessoDeTerceiro):
        ObterNfse(cenario.consulta()).executar(
            ConsultaDeNfse(nota.chave.valor.removeprefix("NFS"), Ator(_CNPJ_TOMADOR))
        )


def test_consulta_com_chave_fora_das_cinquenta_posicoes_levanta_erro_de_rota() -> None:
    cenario = _cenario()

    with pytest.raises(ChaveDeRotaInvalida):
        ObterNfse(cenario.consulta()).executar(ConsultaDeNfse("12345", Ator(_CNPJ)))


def test_consultar_dps_devolve_a_chave_e_existe_nao_restringe_titular() -> None:
    cenario = _cenario()
    _emitida(cenario)
    handler = ConsultarDpsDe(cenario)
    id_dps = _id_dps()

    assert handler.consultar(id_dps, _CNPJ).chave == _chave_de_rota(1)
    assert handler.existe(id_dps, _CNPJ_TOMADOR) is True
    assert handler.consultar(_id_dps(numero="999"), _CNPJ) is None


class ConsultarDpsDe:
    """Atalho de teste: ``consultar_dps`` (autorizada) e ``verificar_dps`` (sem corpo)."""

    def __init__(self, cenario: Cenario) -> None:
        self._handler = ConsultarDps(cenario.consulta())

    def consultar(self, id_dps: str, documento: str) -> Any:
        return self._handler.executar(ConsultaDeDps(id_dps, Ator(documento)))

    def existe(self, id_dps: str, documento: str) -> bool:
        return self._handler.existe(ConsultaDeDps(id_dps, Ator(documento)))


def test_consultar_dps_de_terceiro_levanta_acesso_de_terceiro() -> None:
    cenario = _cenario()
    _emitida(cenario)

    with pytest.raises(AcessoDeTerceiro):
        ConsultarDpsDe(cenario).consultar(_id_dps(), _CNPJ_TOMADOR)


def test_listar_eventos_devolve_vazio_para_chave_inexistente() -> None:
    cenario = _cenario()

    assert (
        ListarEventos(cenario.consulta()).executar(
            ConsultaDeEventos(_chave_de_rota(700), Ator(_CNPJ))
        )
        == ()
    )


def test_listar_eventos_filtra_por_tipo_e_sequencial() -> None:
    cenario = _cenario()
    chave = _chave_emitida(cenario)
    _registrar(cenario, chave)
    _registrar(cenario, chave)
    handler = ListarEventos(cenario.consulta())

    todos = handler.executar(ConsultaDeEventos(chave, Ator(_CNPJ)))
    segundo = handler.executar(ConsultaDeEventos(chave, Ator(_CNPJ), "101101", 2))
    nunca_armazenado = handler.executar(ConsultaDeEventos(chave, Ator(_CNPJ), "467201"))

    assert [e.num_seq_evento for e in todos] == [1, 2]
    assert [e.num_seq_evento for e in segundo] == [2]
    assert nunca_armazenado == ()
    assert todos[0].tipo_evento == "CANCELAMENTO"
    assert todos[0].chave == chave


def test_consultas_nao_tem_efeito_colateral() -> None:
    cenario = _cenario()
    chave = _chave_emitida(cenario)
    _registrar(cenario, chave)
    cenario.banco.escritas.clear()
    consulta = cenario.consulta()

    ObterNfse(consulta).executar(ConsultaDeNfse(chave, Ator(_CNPJ)))
    ListarEventos(consulta).executar(ConsultaDeEventos(chave, Ator(_CNPJ)))
    ConsultarDpsDe(cenario).consultar(_id_dps(), _CNPJ)
    DistribuirDFe(consulta).executar(ConsultaDeDFe(0, Ator(_CNPJ)))
    DistribuirPorChave(consulta).executar(ConsultaPorChave(chave, Ator(_CNPJ)))

    assert cenario.banco.escritas == []
    assert cenario.banco.nsu == {_CNPJ: 2}


# ------------------------------------------------------------------------------ distribuição
def test_distribuicao_funde_nfse_e_eventos_por_nsu_crescente() -> None:
    cenario = _cenario()
    nota = _emitida(cenario)
    chave = nota.chave.valor.removeprefix("NFS")
    _registrar(cenario, chave)
    cenario.adaptadores.dps_xml = _dps(numero="200")
    segunda = _emitir(cenario)

    lote = DistribuirDFe(cenario.consulta()).executar(ConsultaDeDFe(0, Ator(_CNPJ)))

    assert [d.nsu for d in lote.documentos] == [1, 2, 3]
    assert [d.tipo_documento for d in lote.documentos] == ["NFSE", "EVENTO", "NFSE"]
    assert lote.documentos[0].chave == chave
    assert lote.documentos[2].chave == segunda.chave
    assert lote.tipo_consulta == "InscricaoCertificado"
    assert lote.status_processamento == "DOCUMENTOS_LOCALIZADOS"
    assert lote.documentos[1].gerado_em is None


def test_distribuicao_e_exclusiva_no_nsu_informado() -> None:
    cenario = _cenario()
    _emitida(cenario)
    _semear_nota(cenario, 20)

    lote = DistribuirDFe(cenario.consulta()).executar(ConsultaDeDFe(1, Ator(_CNPJ)))

    assert [d.nsu for d in lote.documentos] == [2]


def test_lote_false_devolve_apenas_um_documento() -> None:
    cenario = _cenario()
    _emitida(cenario)
    _semear_nota(cenario, 20)

    lote = DistribuirDFe(cenario.consulta()).executar(
        ConsultaDeDFe(0, Ator(_CNPJ), lote=False)
    )

    assert [d.nsu for d in lote.documentos] == [1]


def test_tamanho_maximo_do_lote_limita_o_merge() -> None:
    cenario = _cenario(tamanho_lote=2)
    _emitida(cenario)
    _semear_nota(cenario, 20)
    _semear_nota(cenario, 21)

    lote = DistribuirDFe(cenario.consulta()).executar(ConsultaDeDFe(0, Ator(_CNPJ)))

    assert [d.nsu for d in lote.documentos] == [1, 2]


def test_nsu_acima_da_sequencia_distribuida_levanta_e2230() -> None:
    cenario = _cenario()
    _emitida(cenario)

    with pytest.raises(NsuInexistente) as erro:
        DistribuirDFe(cenario.consulta()).executar(ConsultaDeDFe(5, Ator(_CNPJ)))

    assert erro.value.codigo == "E2230"
    assert erro.value.atual == 1


def test_nsu_igual_ao_ultimo_distribuido_levanta_e2220() -> None:
    cenario = _cenario()
    _emitida(cenario)

    with pytest.raises(NenhumDFeParaOProcessamento) as erro:
        DistribuirDFe(cenario.consulta()).executar(ConsultaDeDFe(1, Ator(_CNPJ)))

    assert erro.value.codigo == "E2220"


@pytest.mark.parametrize("nsu", [-1, -10])
def test_nsu_invalido_nunca_chega_ao_banco(nsu: int) -> None:
    cenario = _cenario()
    _chave_emitida(cenario)

    with pytest.raises(NsuDistribuicaoInvalido):
        DistribuirDFe(cenario.consulta()).executar(ConsultaDeDFe(nsu, Ator(_CNPJ)))

    assert cenario.banco.escritas == []


def test_nsu_zero_e_o_do_inicio_da_sequencia() -> None:
    cenario = _cenario()
    chave = _chave_emitida(cenario)

    lote = DistribuirDFe(cenario.consulta()).executar(ConsultaDeDFe(0, Ator(_CNPJ)))

    assert [d.nsu for d in lote.documentos] == [1]
    assert lote.documentos[0].chave == chave


def test_inscricao_de_mesma_base_consulta_o_estabelecimento_informado() -> None:
    cenario = _cenario()
    _semear_nota(cenario, 30, inscricao=_CNPJ_FILIAL)
    _semear_nota(cenario, 40)

    lote = DistribuirDFe(cenario.consulta()).executar(
        ConsultaDeDFe(0, Ator(_CNPJ), cnpj_consulta=_CNPJ_FILIAL)
    )

    assert lote.tipo_consulta == "CnpjBase"
    assert [d.nsu for d in lote.documentos] == [1]
    assert lote.documentos[0].chave.startswith(_MUN)


def test_cnpj_e_cpf_juntos_levanta_e2244() -> None:
    cenario = _cenario()
    _emitida(cenario)

    with pytest.raises(CnpjECpfNaConsulta) as erro:
        DistribuirDFe(cenario.consulta()).executar(
            ConsultaDeDFe(0, Ator(_CNPJ), cnpj_consulta=_CNPJ_FILIAL, cpf_consulta=_CPF)
        )

    assert erro.value.codigo == "E2244"


def test_cnpj_de_base_diferente_levanta_e2243() -> None:
    cenario = _cenario()
    _emitida(cenario)

    with pytest.raises(CnpjBaseDivergente) as erro:
        DistribuirDFe(cenario.consulta()).executar(
            ConsultaDeDFe(0, Ator(_CNPJ), cnpj_consulta=_CNPJ_TOMADOR)
        )

    assert erro.value.codigo == "E2243"


def test_cpf_de_terceiro_sem_procuracao_levanta_e2245() -> None:
    cenario = _cenario()
    _emitida(cenario)

    with pytest.raises(ProcuracaoInexistente) as erro:
        DistribuirDFe(cenario.consulta()).executar(
            ConsultaDeDFe(0, Ator(_CNPJ), cpf_consulta=_CPF_OUTRO)
        )

    assert erro.value.codigo == "E2245"


def test_distribuicao_por_chave_entrega_nota_e_eventos_em_ordem() -> None:
    cenario = _cenario()
    chave = _chave_emitida(cenario)
    _registrar(cenario, chave)

    lote = DistribuirPorChave(cenario.consulta()).executar(
        ConsultaPorChave(chave, Ator(_CNPJ))
    )

    assert [d.tipo_documento for d in lote.documentos] == ["NFSE", "EVENTO"]
    assert [d.nsu for d in lote.documentos] == [1, 2]
    assert lote.documentos[1].tipo_evento == "CANCELAMENTO"
    assert all(d.chave == chave for d in lote.documentos)


def test_distribuicao_por_chave_desconhecida_levanta_e2240() -> None:
    cenario = _cenario()

    with pytest.raises(NenhumDocumentoParaChave) as erro:
        DistribuirPorChave(cenario.consulta()).executar(
            ConsultaPorChave(_chave_de_rota(700), Ator(_CNPJ))
        )

    assert erro.value.codigo == "E2240"


def test_distribuicao_por_chave_de_terceiro_levanta_e2241() -> None:
    cenario = _cenario()
    chave = _chave_emitida(cenario)

    with pytest.raises(ChaveNaoReferenciaSolicitante) as erro:
        DistribuirPorChave(cenario.consulta()).executar(
            ConsultaPorChave(chave, Ator(_CNPJ_TOMADOR))
        )

    assert erro.value.codigo == "E2241"


# ------------------------------------------------------------ invariantes dos objetos frozen
def test_dto_de_emissao_exige_chave_de_cinquenta_posicoes() -> None:
    with pytest.raises(RegistroInvalido):
        DtoNfseEmitida("123", _id_dps(), 1, "xml", _AGORA)


def test_lote_distribuido_recusa_nsu_fora_de_ordem() -> None:
    primeiro = DocumentoDistribuido(1, _chave_de_rota(1), "NFSE", "B64", _AGORA)
    segundo = DocumentoDistribuido(2, _chave_de_rota(1), "NFSE", "B64", _AGORA)

    with pytest.raises(RegistroInvalido):
        LoteDistribuido(
            "InscricaoCertificado", "DOCUMENTOS_LOCALIZADOS", (segundo, primeiro)
        )


def test_documento_distribuido_recusa_tipo_evento_em_nfse() -> None:
    with pytest.raises(RegistroInvalido):
        DocumentoDistribuido(
            1, _chave_de_rota(1), "NFSE", "B64", _AGORA, "CANCELAMENTO"
        )


def test_documento_distribuido_exige_tipo_evento_em_evento() -> None:
    dto = DocumentoDistribuido(
        1, _chave_de_rota(1), "EVENTO", "B64", None, "CANCELAMENTO"
    )

    assert dto.gerado_em is None
    with pytest.raises(RegistroInvalido):
        DocumentoDistribuido(1, _chave_de_rota(1), "EVENTO", "B64", None)


def test_dependencias_e_dtos_sao_congelados() -> None:
    cenario = _cenario()
    nota = _emitida(cenario)
    dto = ObterNfse(cenario.consulta()).executar(
        ConsultaDeNfse(nota.chave.valor.removeprefix("NFS"), Ator(_CNPJ))
    )

    assert dto is not None
    campo_nsu = "nsu"
    campo_ver_aplic = "ver_aplic"
    with pytest.raises(FrozenInstanceError):
        setattr(dto, campo_nsu, 9)
    with pytest.raises(FrozenInstanceError):
        setattr(cenario.operacao.plataforma, campo_ver_aplic, "x")


def test_operacao_valida_codigo_numerico_e_plataforma() -> None:
    cenario = _cenario()
    cenario.operacao = replace(cenario.operacao, codigo_numerico_da_chave=lambda: "abc")

    with pytest.raises(RegistroInvalido):
        _emitir(cenario)
    with pytest.raises(RegistroInvalido):
        Plataforma(_VER_APLIC, 0)
    with pytest.raises(RegistroInvalido):
        _operacao(cenario.banco, autor_evento_fiscal="123")
    with pytest.raises(RegistroInvalido):
        Operacao(
            agora=_AGORA.replace(tzinfo=None),
            plataforma=Plataforma(_VER_APLIC, 10),
            codigo_numerico_da_chave=_gerador_de_codigo(cenario.banco),
            codigo_aleatorio_da_chave=_gerador_de_codigo_aleatorio(),
            ficha_do_emitente=lambda fatos: _ficha(),
        )


def test_ficha_do_emitente_valida_endereco_e_aliquota() -> None:
    endereco_invalido: Any = "Rua de Teste"

    with pytest.raises(RegistroInvalido):
        _ficha(nome="")
    with pytest.raises(RegistroInvalido):
        _ficha(aliquota_aplicada="duas por cento")
    with pytest.raises(RegistroInvalido):
        _ficha(municipio_incidencia="35503")
    with pytest.raises(RegistroInvalido):
        _ficha(endereco=endereco_invalido)


def test_leiaute_da_versao_e_entrada_explicita() -> None:
    operacao = _cenario().operacao

    assert operacao.leiaute_de("1.00") is Leiaute.V1_01
    assert operacao.leiaute_de(None) is Leiaute.V1_01
    assert operacao.leiaute_de("1.02") is Leiaute.V1_02
    with pytest.raises(RegistroInvalido):
        operacao.leiaute_de("9.99")


def test_lacuna_oficial_de_dv_nao_e_silenciada_pela_orquestracao() -> None:
    """Sem ``Cód.Num.`` variando, o NSU 2 da inscrição cai na lacuna documentada de ``ids``."""
    with pytest.raises(LacunaDvNaoDocumentada):
        Chave.build(_corpo(2, codigo="123456789"), Leiaute.V1_01)


def test_codigo_numerico_e_repetido_ate_o_dv_ser_computavel() -> None:
    """A borda entrega códigos novos; a orquestração consome até um deles fechar o DV."""
    lacuna: str | None = None
    valido: str | None = None
    for sufixo in range(100):
        codigo = f"{sufixo:09d}"
        try:
            Chave.build(_corpo(1, codigo=codigo), Leiaute.V1_01)
        except LacunaDvNaoDocumentada:
            lacuna = lacuna or codigo
        except ValueError:
            continue
        else:
            valido = valido or codigo
        if lacuna is not None and valido is not None:
            break
    assert lacuna is not None and valido is not None
    codigos = [lacuna, valido]
    cenario = _cenario()
    cenario.operacao = replace(
        cenario.operacao, codigo_numerico_da_chave=lambda: codigos.pop(0)
    )

    emitida = _emitir(cenario)

    assert emitida.nsu == 1
    assert codigos == []
    assert Chave.parse(f"NFS{emitida.chave}", Leiaute.V1_01).dv_verificado


def test_corpo_da_chave_102_concatena_serie_e_codigo_aleatorio() -> None:
    """Tail 1.02 = Série da DPS (5) + Cód.Aleat. (4), sem o Cód.Num. de 9 (design 006 AD-2)."""
    fatos = rules.fatos_da_dps(_dps(serie="7", versao="1.02"))
    prefixo = (
        f"{_MUN}2" + "2" + _CNPJ + "0000000000001" + _AGORA.strftime("%y%m") + "00007"
    )
    codigo = next(
        candidato
        for candidato in (f"{numero:04d}" for numero in range(10**4))
        if _dv_computavel(prefixo + candidato)
    )
    operacao = replace(_operacao(Banco()), codigo_aleatorio_da_chave=lambda: codigo)

    corpo = use_cases_modulo._corpo_da_chave(fatos, 1, operacao)

    assert corpo == prefixo + codigo
    assert len(corpo) == 49


def test_corpo_da_chave_102_com_cnpj_alfanumerico_propaga_a_lacuna() -> None:
    """Corpo com letras não forja DV: ``LacunaMapeamentoAlfanumerico`` propaga (AD-3)."""
    fatos = rules.fatos_da_dps(
        _dps(inscricao_prestador=_CNPJ_ALFANUMERICO, versao="1.02")
    )
    operacao = replace(_operacao(Banco()), codigo_aleatorio_da_chave=lambda: "0000")

    with pytest.raises(LacunaMapeamentoAlfanumerico):
        use_cases_modulo._corpo_da_chave(fatos, 1, operacao)


def test_operacao_recusa_codigo_aleatorio_com_forma_invalida() -> None:
    fatos = rules.fatos_da_dps(_dps(serie="1", versao="1.02"))

    for invalido in ("ABC", "ABCDE", "ABC!", "abcd"):
        operacao = replace(
            _operacao(Banco()), codigo_aleatorio_da_chave=lambda c=invalido: c
        )
        with pytest.raises(RegistroInvalido):
            use_cases_modulo._corpo_da_chave(fatos, 1, operacao)


def test_operacao_recusa_codigo_aleatorio_que_nao_e_callable() -> None:
    nao_callable: Any = "0000"

    with pytest.raises(RegistroInvalido):
        replace(_operacao(Banco()), codigo_aleatorio_da_chave=nao_callable)


def test_pedido_de_emissao_exige_payload_e_ator() -> None:
    ator_invalido: Any = "11222333000181"

    with pytest.raises(RegistroInvalido):
        PedidoDeEmissao("", Ator(_CNPJ))
    with pytest.raises(RegistroInvalido):
        PedidoDeEmissao("PAYLOAD", ator_invalido)
