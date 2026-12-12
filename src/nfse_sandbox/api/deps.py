"""Identificação do transmissor na borda — o ``Ator`` que todo handler recebe (design §1.8).

Só a borda sabe *quem* transmite: o core recebe :class:`core.rules.Ator` já resolvido e não
conhece TLS, escopo ASGI nem certificado. Duas estratégias cobrem os modos do servidor, e a
escolha entre elas é do composition root (T15), nunca deste módulo:

- :class:`AtorDoCertificado` (mTLS): o documento vem do ``otherName`` OID ``2.16.76.1.3.3`` do
  certificado de cliente, por :func:`certs.inspect.inspecionar_titular`. Cadeia e validade não
  são conferidas — o contrato pede apenas a presença de CNPJ/CPF (descrição geral do OpenAPI;
  ``E1209``), e o servidor sobe com ``ssl_cert_reqs=OPTIONAL``, então a ausência do certificado
  é decisão de borda, jamais falha de handshake (§1.8).
- :class:`AtorDaDps` (``--no-mtls``): sem certificado, o ator é o titular do documento que a
  própria rota transporta — o emitente da DPS na emissão, o autor do ``pedRegEvento`` no evento.
  Como consultas não têm corpo, elas caem no **emissor configurado no simulador** (o titular de
  ``emitente.crt``), para que o modo de desenvolvimento também consiga ler o que emitiu.

Quando não há ator utilizável, o **código** depende da família da rota (§1.8: ``E1209`` é
exclusivo da Sefin e a família do ADN é ``E2210``–``E2214``, que cobre o certificado ausente
também). É a única decisão de catálogo que a borda toma sozinha; a materialização em status e
corpo continua exclusiva de ``errors.traduzir_erro``, para que o router tenha **um** caminho de
resposta. O motivo levantado por :mod:`certs.inspect` segue no texto da exceção, que
``errors.py`` escreve em ``complemento``.

Nenhum framework aqui: :func:`certificado_do_cliente` recebe o escopo ASGI e as estratégias
recebem uma :class:`CredencialDeTransmissao` frozen, então o router chama tudo dentro do próprio
``try`` — sem ``Depends`` escondendo a tradução e sem handler global de exceção.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final, Protocol

from nfse_sandbox.certs.inspect import inspecionar_titular
from nfse_sandbox.core.rules import Ator
from nfse_sandbox.errors import ContextoErro

__all__ = [
    "AtorDaDps",
    "AtorDoCertificado",
    "AtorNaoIdentificado",
    "CredencialDeTransmissao",
    "EstrategiaDeAtor",
    "certificado_do_cliente",
]

# Chave do escopo ASGI que traz o PEM do certificado apresentado pelo cliente. O uvicorn 0.56.0
# não a preenche (não expõe o par da conexão): quem sobe o servidor é que precisa escrevê-la no
# escopo — ver ``specs/005-api/design.md`` §1.8 e o ciclo T15.
_CHAVE_CERTIFICADO: Final = "client_cert"

# §1.8: certificado inválido ou ausente na Sefin é ``E1209`` ("Certificado de Transmissão sem
# CNPJ ou CPF" — o ausente também não tem); no ADN é ``E2210`` ("Certificado de transmissão
# inválido"), que a tabela do swagger ADN dá como 400 para as duas situações. Os pares abaixo
# existem em ``errors.CATALOGO``: E1209 → 403/401/401, E2210 → 400.
_CODIGO_DE_ATOR: Final[Mapping[ContextoErro, str]] = MappingProxyType(
    {
        ContextoErro.ADN: "E2210",
        ContextoErro.CONSULTA: "E1209",
        ContextoErro.EMISSAO: "E1209",
        ContextoErro.EVENTO: "E1209",
    }
)


class AtorNaoIdentificado(ValueError):
    """A borda não tem um transmissor utilizável para o contexto em que foi chamada.

    Carrega o ``codigo`` do catálogo para que ``errors.traduzir_erro`` decida status e corpo — o
    ``codigo`` é instância e não classe justamente porque muda com o contexto (Sefin × ADN).
    """

    def __init__(self, contexto: ContextoErro, motivo: str) -> None:
        self.codigo = _CODIGO_DE_ATOR[contexto]
        self.contexto = contexto
        self.motivo = motivo
        super().__init__(motivo)


@dataclass(frozen=True)
class CredencialDeTransmissao:
    """O que a borda sabe de quem transmite: a família da rota, o PEM do cliente e o payload.

    Quem monta é o router, a partir de :func:`certificado_do_cliente` e do corpo já validado por
    ``api/models.py``; as estratégias leem e não escrevem.
    """

    contexto: ContextoErro
    certificado: bytes | None = None
    payload: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.contexto, ContextoErro):
            raise ValueError(f"contexto de erro desconhecido: {self.contexto!r}")
        if self.certificado is not None and not isinstance(self.certificado, bytes):
            raise TypeError("certificado deve ser o PEM em bytes")
        if self.payload is not None and (
            not isinstance(self.payload, str) or not self.payload.strip()
        ):
            raise ValueError("payload deve ser texto não vazio")


class EstrategiaDeAtor(Protocol):
    """Port da borda para "quem transmite" — as duas estratégias abaixo o satisfazem."""

    def ator(self, credencial: CredencialDeTransmissao) -> Ator: ...


@dataclass(frozen=True)
class AtorDoCertificado:
    """mTLS: o ator é o CNPJ/CPF do ``otherName`` OID 2.16.76.1.3.3 do certificado do cliente."""

    def ator(self, credencial: CredencialDeTransmissao) -> Ator:
        if credencial.certificado is None:
            raise AtorNaoIdentificado(
                credencial.contexto, "nenhum certificado de cliente foi apresentado"
            )
        try:
            titular = inspecionar_titular(credencial.certificado)
        except ValueError as erro:
            # ``CertificadoSemCnpjCpf`` traz ``codigo = "E1209"`` da inspeção; a borda re-assina
            # pelo código da família (no ADN o mesmo fato é ``E2210``) sem perder o motivo.
            raise AtorNaoIdentificado(credencial.contexto, str(erro)) from erro
        return Ator(titular.documento)


@dataclass(frozen=True)
class AtorDaDps:
    """``--no-mtls`` (§1.8): ator do documento da rota ou, sem corpo, do emissor configurado.

    ``titular_do_payload`` é ligada no composition root com as funções do core
    (``codec.decodificar`` → ``rules.fatos_da_dps`` para o emitente da DPS;
    ``rules.fatos_do_pedido`` para o autor do evento). As exceções que ela levanta **não** são
    capturadas: payload corrompido continua respondendo ``E1225``, não ``E1209`` — a estratégia
    só sabe do ator, não do catálogo.

    ``emissor`` é o titular de ``emitente.crt``: consultas (GET/HEAD) não transportam documento,
    então no modo de desenvolvimento elas são atribuídas ao emissor do simulador. Sem esse
    fallback, ``--no-mtls`` só serviria para emitir e registrar eventos.
    """

    titular_do_payload: Callable[[str], str]
    emissor: Ator | None = None

    def __post_init__(self) -> None:
        if not callable(self.titular_do_payload):
            raise ValueError("titular_do_payload deve ser um callable")
        if self.emissor is not None and not isinstance(self.emissor, Ator):
            raise TypeError("emissor deve ser Ator quando informado")

    def ator(self, credencial: CredencialDeTransmissao) -> Ator:
        if credencial.payload is not None:
            return Ator(self.titular_do_payload(credencial.payload))
        if self.emissor is not None:
            return self.emissor
        raise AtorNaoIdentificado(
            credencial.contexto,
            "rota sem corpo: sem certificado e sem emissor configurado não há transmissor",
        )


def certificado_do_cliente(escopo: Mapping[str, Any]) -> bytes | None:
    """PEM do certificado de cliente no escopo ASGI; ``None`` quando o cliente não apresentou um.

    ``str`` é aceito porque servidores divergem se escrevem o PEM decodificado; ``bytes`` vazio é
    o "sem certificado" de outros. Qualquer outro tipo é bug de infraestrutura e sobe como
    ``ValueError`` — ``errors.py`` devolve erro interno, nunca um ``E1209`` forjado.
    """
    valor = escopo.get(_CHAVE_CERTIFICADO)
    if isinstance(valor, str):
        valor = valor.encode()
    if valor is None:
        return None
    if not isinstance(valor, bytes):
        raise ValueError(
            f"escopo[{_CHAVE_CERTIFICADO!r}] deve ser PEM em bytes, "
            f"recebido {type(valor).__name__}"
        )
    return valor or None
