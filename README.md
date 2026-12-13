# nfse-sandbox — Simulador da API da NFS-e Nacional

> ## ⚠️ AVISO IMPORTANTE
>
> - Projeto **NÃO oficial**, sem afiliação com a Receita Federal ou o Comitê Gestor do NFS-e.
> - **Não emite documento fiscal válido.** As NFS-e geradas não têm valor fiscal algum.
> - **Nunca use em produção.** O simulador opera exclusivamente em homologação:
>   toda resposta devolve `tipoAmbiente=2` (`HOMOLOGACAO` no ADN).
> - DPS com `tpAmb=1` (Produção) é **recusada com erro `E0006`**.

Simulador local da API oficial da NFS-e Nacional para o **fluxo do contribuinte emissor**:
emissão (Sefin Nacional), consultas, eventos, distribuição (ADN) e parametrização municipal
(somente leitura) — 11 operações, fiéis ao contrato em
[`docs/nfse-nacional-simulador.openapi.yaml`](docs/nfse-nacional-simulador.openapi.yaml).

Ao terminar o desenvolvimento do seu serviço consumidor, basta apontar a **URL base** e o
**certificado** para a API oficial — os prefixos de rota são preservados
(`/SefinNacional` e `/API/SefinNacional`, `/contribuintes`, `/parametrizacao`).

> 🚧 **Status: em desenvolvimento.** A implementação é acompanhada via SDD em [`specs/`](specs/);
> os comandos abaixo descrevem a interface prevista e serão válidos ao final da implementação.

## Requisitos

- [uv](https://docs.astral.sh/uv/) (gerencia o Python 3.15 automaticamente)
- Opcional: `xmllint` (validação independente dos XML contra os XSDs oficiais)

## Quickstart

```bash
# 1. Instalar dependências
uv sync

# 2. Gerar certificados de teste (CA própria + e-CNPJ/e-CPF + server cert)
uv run scripts/gen_certs.py --cnpj 11222333000181

# 3a. Subir em modo desenvolvimento (HTTP puro, sem certificado de cliente)
uv run python -m nfse_sandbox --no-mtls --port 8000

# 3b. Ou subir fiel ao contrato (HTTPS + mTLS)
uv run python -m nfse_sandbox --port 8000 --certs-dir certs/
```

Flags da CLI: `--port`, `--db` (caminho do SQLite), `--reset` (recria o banco),
`--no-mtls`, `--certs-dir`. O estado sobrevive a restarts (SQLite em `var/`).

> `--no-mtls` é um modo **não fiel ao contrato**: o ator (CNPJ/CPF) é inferido da DPS
> em vez do certificado de cliente. Use apenas para desenvolvimento rápido.

### mTLS: o que o simulador valida

Igual ao contrato de produção restrita: exige certificado de cliente, mas **não valida
cadeia nem validade** (aceita vencido e autoassinado). A única verificação mantida é a
presença de CNPJ/CPF na extensão OID `2.16.76.1.3.3` (`E1209`), que define o ator da
requisição. Sem certificado → `401` com `E2210` (JSON, não falha de handshake).

## Fluxo: emissão → consulta → evento → distribuição

Os payloads prontos (DPS em gzip+base64 dentro do JSON) ficam em `examples/requests/`;
os XML gerados/assinados em `examples/dps/`, `examples/nfse/`, `examples/eventos/`.
Para regenerá-los: `uv run scripts/gen_examples.py`.

```bash
BASE=http://localhost:8000          # modo --no-mtls
# BASE=https://localhost:8000       # modo mTLS: acrescente --cert certs/emitente.crt --key certs/emitente.key -k

# 1. Emitir NFS-e a partir de uma DPS (201 com a NFS-e em gzip+b64)
curl -s -X POST "$BASE/SefinNacional/nfse" \
  -H 'Content-Type: application/json' \
  -d @examples/requests/emissao.json

# 2. Consultar a NFS-e pela chave de acesso (50 dígitos)
curl -s "$BASE/SefinNacional/nfse/{chaveAcesso}"

# 3. Registrar evento de cancelamento (101101)
curl -s -X POST "$BASE/SefinNacional/nfse/{chaveAcesso}/eventos" \
  -H 'Content-Type: application/json' \
  -d @examples/requests/cancelamento.json

# 4. Distribuição ADN: documentos por NSU (PascalCase, como no ADN real)
curl -s "$BASE/contribuintes/DFe/{NSU}?lote=true"

# 5. Parametrização municipal (somente leitura)
curl -s "$BASE/parametrizacao/3550308/convenio"
```

Eventos suportados: **cancelamento `101101`** e **cancelamento por substituição
`105102`** — ambos registrados por `pedRegEvento` assinado (veja
`examples/requests/cancelamento.json` e `substituicao.json`). A DPS com `subst` declara a
substituição, mas o evento **não** é gerado automaticamente. Demais tipos → erro
documentado "não suportado".

## Tabela de erros

Códigos reproduzidos do contrato (`x-simulador-erros`); o catálogo completo por operação
está no OpenAPI.

### Transmissão e certificado

| Código | Quando ocorre |
|---|---|
| `E1209` | Certificado sem CNPJ/CPF na extensão OID 2.16.76.1.3.3 |
| `E2210` | Certificado de transmissão inválido/ausente (ADN) |
| `E1225` | Falha ao descompactar gzip/base64 |
| `E1226` | XML malformado |
| `E1228` | Uso de prefixo de namespace no XML |
| `E1229` | XML não está em UTF-8 |
| `E1235` | XML inválido contra o XSD (DPS_v1.01, NT 009) |

### Assinatura

| Código | Quando ocorre |
|---|---|
| `E0714` | Assinatura XML inválida (integridade, Reference, digest) |
| `E0717` | Assinatura ausente (configurável: Emissor Web envia DPS sem assinatura) |
| `E0718` | Assinante diferente do emitente |

### Regras de negócio da DPS/NFS-e

| Código | Quando ocorre |
|---|---|
| `E0004` | Id da DPS fora do formato (`DPS` + 42 dígitos) |
| `E0006` | `tpAmb` diferente do ambiente do simulador (produção recusada) |
| `E0008` | `dhEmi` posterior ao momento do processamento |
| `E0014` | Já existe NFS-e para município/emitente/série/número da DPS |
| `E0015` | Competência posterior à data de emissão |
| `E0112` / `E0121` / `E0128` | `tpEmit=1` com endereço/NIF, nome ou endereço do prestador |
| `E0625` | Alíquota informada para ME/EPP do Simples sem retenção |
| `E0084` / `E0120` | Cadastro municipal inexistente/incompatível (cenários configuráveis em `data/`) |
| `E1289` | `vISSQN` diferente de `vBC` × alíquota |
| `E9996` | `tpEmit` 2 ou 3 (tomador/intermediário) não suportado |

### Eventos

| Código | Quando ocorre |
|---|---|
| `E1831` | NFS-e vinculada não existe |
| `E0812` | CNPJAutor/CPFAutor diferente do titular do certificado |
| `E0822` | Prazo de cancelamento excedido (parametrização do município) |
| `E0823` | Valor acima do limite para cancelamento (parametrização do município) |

### Distribuição ADN

| Código | Quando ocorre |
|---|---|
| `E2220` | Lote: nenhum documento a partir do NSU |
| `E2230` | `lote=false`: nenhum documento com o NSU informado |
| `E2240` / `E2241` | Chave sem documentos / chave não referencia o contribuinte solicitante |
| `E2243` | CNPJ consultado sem o mesmo CNPJ base do solicitante |
| `E2244` | `cnpjConsulta` e `cpfConsulta` informados juntos |
| `E2245` | Sem procuração da inscrição consultada |
| `E2246` / `E2247` | CNPJ/CPF da consulta com dígito verificador inválido |

## Escopo

**Dentro:** emissão síncrona, consultas NFS-e/DPS/eventos, eventos de cancelamento e
substituição, distribuição ADN por NSU e por chave, 6 endpoints read-only de
parametrização municipal.

**Fora (conforme o contrato):** CNC, manutenção municipal (POST de parâmetros),
decisão judicial (bypass), DANFSe (API suspensa pela NT 008/2026), distribuição
municipal e ADN Recepção (`POST /DFe`).

## Apontando para a API real depois

1. Troque a URL base para o endpoint oficial de produção restrita/produção.
2. Use um **e-CNPJ/e-CPF real** (ICP-Brasil) no lugar dos certificados de teste.
3. Ajuste `tpAmb` para `1` e trate `tipoAmbiente=1` nas respostas.
4. Os caminhos, schemas (Sefin camelCase / ADN PascalCase) e o transporte
   gzip+base64 são os mesmos — nenhuma mudança de código além da configuração.

## Desenvolvimento

Toolchain: **uv + ruff + ty + pytest + taskipy** (ver [`.harness/rules/toolchain.md`](.harness/rules/toolchain.md)).

```bash
uv run task lint        # ruff check
uv run task format      # ruff format
uv run task typecheck   # ty check src tests scripts
uv run task test        # pytest (sem slow)
uv run task check       # lint + typecheck + test

# Validação independente dos exemplos contra os XSDs oficiais
xmllint --schema docs/official/xsd/1.01/DPS_v1.01.xsd examples/dps/*.xml --noout
```

O projeto usa um harness de desenvolvimento determinístico (SDD): regras em
[`AGENTS.md`](AGENTS.md) + [`.harness/rules/`](.harness/rules/), features e decisões
em `specs/`. Sensores de pre-commit/pre-push rodam lint, tipos e testes — nunca os bypassar.

## Licença

- **Código próprio** (`src/`, `scripts/`, `tests/`): [MIT](LICENSE).
- **Material oficial** em `docs/official/` (swaggers e XSDs do gov.br/nfse.gov.br):
  **excluído da MIT** — ver [NOTICE](NOTICE) para origem e termos.
- Documentação técnica oficial (manuais, XSDs, swaggers, anexos):
  <https://www.gov.br/nfse/pt-br/biblioteca/documentacao-tecnica>.
- XSDs oficiais permanecem com bytes intactos; o único pattern quebrado
  (`TSSerieDPS`) é corrigido em memória no carregamento, com patch documentado.