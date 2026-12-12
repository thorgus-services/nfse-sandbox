"""Configuração fonte-única do simulador — `Settings` frozen e os padrões XMLDSig.

Todo valor de execução (porta, caminhos, mTLS, aceite de DPS sem assinatura,
versão do aplicativo e algoritmos de assinatura) nasce aqui e é entregue pelo
composition root; nenhum módulo de `core/` lê variável de ambiente, caminho
padrão ou constante de algoritmo. A construção de `Settings` é pura: confere
**valores** e não toca disco nem ambiente. A disponibilidade dos recursos
externos é cobrada à parte, em `exigir_recursos`, que `create_app` chama antes de
subir — assim a configuração continua testável sem infraestrutura.

Os URIs de assinatura continuam validados por `ConfigXmlDsig` (o módulo que os
consome é dono do tipo e da lista de algoritmos aceitos); aqui vivem apenas os
**padrões trocáveis** — RSA-SHA256 + SHA256 + C14N 1.1 com transform enveloped.
Nenhuma fonte oficial nomeia o algoritmo (`docs/notas-implementacao.md` §4.1),
então é decisão de implementação parametrizável, não regra. O padrão aponta para
a DPS recebida; o composition root deriva a variante de cada documento com
`dataclasses.replace` (ex.: `caminho_emitente=("infNFSe", "prest", "CNPJ")`).

Design: `specs/005-api/design.md` §3.6.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Final

from nfse_sandbox.core.signature import ConfigXmlDsig

PORTA_MINIMA: Final = 1
PORTA_MAXIMA: Final = 65535
VERSAO_APLICATIVO_PADRAO: Final = "simulador-1.0"

_URI_ENVELOPED_SIGN: Final = "http://www.w3.org/2000/09/xmldsig#enveloped-signature"
_URI_RSA_SHA256: Final = "http://www.w3.org/2001/04/xmldsig-more#rsa-sha256"
_URI_SHA256: Final = "http://www.w3.org/2001/04/xmlenc#sha256"
_URI_C14N_11: Final = "http://www.w3.org/2006/12/xml-c14n11"

CONFIG_DSIG_DPS: Final = ConfigXmlDsig(
    assinatura_uri=_URI_RSA_SHA256,
    digest_uri=_URI_SHA256,
    canonicalizacao_uri=_URI_C14N_11,
    transforms=(_URI_ENVELOPED_SIGN, _URI_C14N_11),
    atributo_id="Id",
    caminho_emitente=("infDPS", "prest", "CNPJ"),
)


class ConfiguracaoInvalida(ValueError):
    """Configuração de startup fora das invariantes — nunca um código `E####`.

    Falta de configuração não é erro do contrato (o catálogo `E####` responde a
    requisições), então o `campo` é carregado para a mensagem do CLI/root sem
    forjar código de domínio.
    """

    def __init__(self, campo: str, motivo: str) -> None:
        self.campo = campo
        self.motivo = motivo
        super().__init__(f"Configuração inválida em {campo}: {motivo}")


@dataclass(frozen=True)
class Settings:
    """Fonte única de configuração do processo: imutável e sem I/O na construção."""

    porta: int
    db_path: Path
    certs_dir: Path
    xsd_dir_101: Path
    xsd_dir_102: Path
    modo_mtls: bool
    aceita_dps_sem_assinatura: bool
    versao_aplicativo: str = VERSAO_APLICATIVO_PADRAO
    dsig: ConfigXmlDsig = CONFIG_DSIG_DPS

    def __post_init__(self) -> None:
        _validar_porta(self.porta)
        _validar_flags(self)
        _validar_caminhos(self)
        _validar_versao(self.versao_aplicativo)
        _validar_dsig(self.dsig)

    def exigir_recursos(self) -> None:
        """Cobra os recursos externos exigidos (diretórios e o pai do banco)."""
        _exigir_diretorio(self.certs_dir, "certs_dir")
        _exigir_diretorio(self.xsd_dir_101, "xsd_dir_101")
        _exigir_diretorio(self.xsd_dir_102, "xsd_dir_102")
        _exigir_banco(self.db_path)


def _validar_porta(porta: int) -> None:
    if isinstance(porta, bool) or not isinstance(porta, int):
        raise ConfiguracaoInvalida("porta", f"precisa ser inteiro, recebido {porta!r}")
    if not PORTA_MINIMA <= porta <= PORTA_MAXIMA:
        raise ConfiguracaoInvalida(
            "porta",
            f"precisa estar entre {PORTA_MINIMA} e {PORTA_MAXIMA}, recebido {porta}",
        )


def _validar_flags(config: Settings) -> None:
    for campo in ("modo_mtls", "aceita_dps_sem_assinatura"):
        valor = getattr(config, campo)
        if not isinstance(valor, bool):
            raise ConfiguracaoInvalida(campo, f"precisa ser bool, recebido {valor!r}")


def _validar_caminhos(config: Settings) -> None:
    _validar_arquivo(config.db_path, "db_path")
    _validar_diretorio(config.certs_dir, "certs_dir")
    _validar_diretorio(config.xsd_dir_101, "xsd_dir_101")
    _validar_diretorio(config.xsd_dir_102, "xsd_dir_102")
    if config.xsd_dir_101 == config.xsd_dir_102:
        raise ConfiguracaoInvalida(
            "xsd_dir_102",
            "os pacotes 1.01 e 1.02 precisam ser distintos: "
            f"{config.xsd_dir_101} serviria para os dois leiautes",
        )


def _validar_arquivo(valor: Path, campo: str) -> None:
    if not isinstance(valor, Path):
        raise ConfiguracaoInvalida(campo, f"precisa ser Path, recebido {valor!r}")
    if not valor.name:
        raise ConfiguracaoInvalida(
            campo, f"precisa nomear um arquivo, recebido {valor!r}"
        )
    if not valor.is_absolute():
        raise ConfiguracaoInvalida(campo, f"precisa ser absoluto, recebido {valor}")


def _validar_diretorio(valor: Path, campo: str) -> None:
    if not isinstance(valor, Path):
        raise ConfiguracaoInvalida(campo, f"precisa ser Path, recebido {valor!r}")
    if not str(valor).strip():
        raise ConfiguracaoInvalida(campo, "precisa indicar um diretório")
    if not valor.is_absolute():
        raise ConfiguracaoInvalida(campo, f"precisa ser absoluto, recebido {valor}")


def _validar_versao(versao_aplicativo: str) -> None:
    if not versao_aplicativo.strip():
        raise ConfiguracaoInvalida(
            "versao_aplicativo",
            "não pode ser vazia (o contrato a exige em toda resposta)",
        )


def _validar_dsig(dsig: object) -> None:
    if not isinstance(dsig, ConfigXmlDsig):
        raise ConfiguracaoInvalida(
            "dsig", f"precisa ser ConfigXmlDsig, recebido {dsig!r}"
        )


def _exigir_diretorio(valor: Path, campo: str) -> None:
    if not valor.is_dir():
        raise ConfiguracaoInvalida(campo, f"diretório não encontrado: {valor}")


def _exigir_banco(db_path: Path) -> None:
    if db_path.is_dir():
        raise ConfiguracaoInvalida("db_path", f"existe como diretório: {db_path}")
    if not db_path.parent.is_dir():
        raise ConfiguracaoInvalida(
            "db_path", f"diretório do banco não encontrado: {db_path.parent}"
        )
