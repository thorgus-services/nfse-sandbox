# Exemplos do simulador NFS-e

Corpus gerado por [`scripts/gen_examples.py`](../scripts/gen_examples.py) e commitado para
servir de material de replay e de referência dos dois leiautes. **Não edite os arquivos à
mão**: regenere com `uv run scripts/gen_examples.py` (sobrescreve a árvore, exit 0).

Todos os documentos são **fictícios** e usam inscrições com DV válido
(`11222333000181` para o emitente CNPJ e `12345678909` para o tomador CPF); não há nenhum
dado fiscal real.

## O que tem aqui

| Pasta | Conteúdo |
|---|---|
| `dps/` | 6 DPS assinadas (4× leiaute 1.01, 1× leiaute 1.02 numérica, 1× 1.01 **sem** assinatura) |
| `nfse/` | 5 NFS-e emitidas pelo simulador (4× `@versao="1.01"`, 1× `@versao="1.02"`) |
| `eventos/` | 4 XML: pedido e evento (resposta) do `105102` e do `101101` |
| `requests/` | 7 payloads prontos do contrato (`dpsXmlGZipB64` nas emissões, `pedidoRegistroEventoXmlGZipB64` nos eventos) |

## Ordem de replay

Os `requests/` são replayáveis **em sequência**, numa instância `--no-mtls` **nova** (banco
recriado com `--reset` ou `var/` inexistente). Repetir uma emissão na mesma instância
responde `E0014` (mesmo município/emitente/série/número); não é falha do exemplo.

```bash
BASE=http://localhost:8000   # instância --no-mtls nova

# #1 regime normal — guarde o chaveAcesso da resposta (chave usada pelo 105102)
curl -s -X POST "$BASE/SefinNacional/nfse" -H 'Content-Type: application/json' \
  -d @examples/requests/emissao.json

# #2 MEI/Simples sem pAliq — guarde o chaveAcesso (chave usada pelo 101101)
curl -s -X POST "$BASE/SefinNacional/nfse" -H 'Content-Type: application/json' \
  -d @examples/requests/emissao-mei-simples.json

# #3 tomador e-CPF
curl -s -X POST "$BASE/SefinNacional/nfse" -H 'Content-Type: application/json' \
  -d @examples/requests/emissao-tomador-cpf.json

# #4 substituição da #1 (infDPS/subst/chSubstda = chave da #1)
curl -s -X POST "$BASE/SefinNacional/nfse" -H 'Content-Type: application/json' \
  -d @examples/requests/emissao-substituicao.json

# #5 DPS 1.02 numérica (NFS-e sai @versao="1.02")
curl -s -X POST "$BASE/SefinNacional/nfse" -H 'Content-Type: application/json' \
  -d @examples/requests/emissao-102.json

# 105102 sobre a NFS-e #1, apontando a #4 em chSubstituta
curl -s -X POST "$BASE/SefinNacional/nfse/{chaveAcesso#1}/eventos" \
  -H 'Content-Type: application/json' -d @examples/requests/substituicao.json

# 101101 sobre a NFS-e #2
curl -s -X POST "$BASE/SefinNacional/nfse/{chaveAcesso#2}/eventos" \
  -H 'Content-Type: application/json' -d @examples/requests/cancelamento.json
```

A chave da URL dos eventos tem de ser a mesma `chNFSe` embutida no pedido (a `#1` no
`substituicao.json`, a `#2` no `cancelamento.json`); a divergência responde erro do
core, não `201`.

## Particularidades do corpus

- **`105102` é pedido, não derivado da emissão (AD-8).** A DPS #4 traz `subst`, mas o
  simulador só geraria o evento sozinho se o *composition root* configurasse
  `Operacao.autor_evento_fiscal` — e ele não configura. Por isso o script assina e envia
  um `pedRegEvento` explícito, com o emitente como autor (`CNPJAutor`).
- **Variante Emissor Web é DPS-only (AD-4).** `dps-101-sem-assinatura.xml` é a DPS 1.01
  sem `ds:Signature`, reutilizando o `infDPS/@Id` da #1. Ela **não** tem NFS-e nem
  request: a CLI não tem flag de Emissor Web e fixa `aceita_dps_sem_assinatura=False`,
  então o POST dessa DPS responde `400` com `E0717`. O caminho de aceite existe na
  aplicação, mas é comprovado só pelos testes de integração.
- **Leiaute 1.02 sem eventos.** A #5 é emitida e consultável, mas os eventos do corpus
  continuam 1.01 (eventos 1.02 são um ciclo próprio, ainda não suportado; o pedido 1.02
  é rejeitado com erro descritivo). O CNPJ/chave da #5 é **somente numérico**; o
  alfanumérico do leiaute 1.02 não tem regra de DV escrita e é rejeitado na emissão.

## Determinismo (AD-5)

O que é **replayável** (reproduzido entre regenerações):

- `requests/*.json` — payloads completos, com datas fixas no passado (`dhEmi`
  2026-12-01T12:00:00-03:00, `dhEvento` 2026-12-02T09:00:00-03:00), `tpAmb=2` e gzip com
  `MTIME=0`;
- chaves de acesso, `infDPS/@Id`, `infPedReg/@Id`, `infEvento/@Id` e `nDPS`/`serie`.

O que é **snapshot** (varia a cada regeneração, não compare bytes):

- os XML de `nfse/` e `eventos/` — carregam `dhProc`/`dhEvento` de processamento e a
  assinatura RSA feita com o certificado **efêmero** da bancada;
- os bytes de `ds:Signature` dentro de `dps/` e `eventos/pedido-*` (o texto do XML é
  estável; a assinatura não).

Por isso os testes comparam documentos por conteúdo estrutural, `Id`/chave e DV — nunca
bytes de assinatura ou timestamps.
