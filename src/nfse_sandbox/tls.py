"""Protocolo HTTP/1.1 que publica o certificado do cliente no escopo ASGI.

O uvicorn 0.56.0 autentica o cliente mTLS mas descarta o par da conexão: o
escopo HTTP é um dicionário montado em ``H11Protocol.handle_events`` sem
``client_cert``, e ``getpeercert`` nunca é chamado. Sem esta ponte,
``api/deps.certificado_do_cliente`` sempre veria "sem certificado" e toda
chamada mTLS responderia ``E1209``/``E2210`` — verde no ``TestClient`` (que
injeta o PEM à mão) e quebrado no servidor real.

A ponte fica fora do ``core`` e fora dos routers: ``__main__.py`` aponta o
uvicorn para :class:`H11ProtocolComCertificado` (a CLI ``--http`` aceita um
caminho pontilhado), e o único efeito é acrescentar ``scope["client_cert"]`` com
o PEM em bytes. Nenhuma validação de cadeia/validade acontece aqui — o contrato
só exige a presença de CNPJ/CPF no OID, cobrada na borda.

Design: ``specs/005-api/design.md`` §1.8.
"""

from __future__ import annotations

import base64
from typing import Any, Final

from uvicorn.protocols.http.h11_impl import H11Protocol

__all__ = ["H11ProtocolComCertificado"]

_CHAVE_CERTIFICADO: Final = "client_cert"


def _pem_do_transporte(transporte: Any) -> bytes | None:
    """PEM do certificado apresentado pelo cliente, ou ``None`` se não houve mTLS."""
    objeto_ssl = transporte.get_extra_info("ssl_object")
    if objeto_ssl is None or not hasattr(objeto_ssl, "getpeercert"):
        return None
    der = objeto_ssl.getpeercert(binary_form=True)
    if not der:
        return None
    return (
        b"-----BEGIN CERTIFICATE-----\n"
        + base64.encodebytes(der)
        + b"-----END CERTIFICATE-----\n"
    )


class _EscopoComCertificado:
    """ASGI app que acrescenta o PEM do cliente ao escopo, sem tocar nos handlers."""

    def __init__(self, app: Any, certificado: bytes | None) -> None:
        self._app = app
        self._certificado = certificado

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if self._certificado is not None and scope.get("type") == "http":
            scope[_CHAVE_CERTIFICADO] = self._certificado
        await self._app(scope, receive, send)


class H11ProtocolComCertificado(H11Protocol):
    """``H11Protocol`` com ``scope["client_cert"]`` preenchido no handshake TLS."""

    _certificado: bytes | None = None

    def connection_made(self, transport: Any) -> None:  # type: ignore[override]
        super().connection_made(transport)
        self._certificado = _pem_do_transporte(transport)

    def handle_events(self) -> None:
        original = self.app
        self.app = _EscopoComCertificado(original, self._certificado)
        try:
            super().handle_events()
        finally:
            self.app = original
