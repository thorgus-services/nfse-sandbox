# Current State: 010-verificacao-final-readme

- **Active Feature:** specs/010-verificacao-final-readme
- **SDD Phase:** implementation
- **Progress:** 6/7 tasks completed
- **Last Commit:** feat(010-verificacao-final-readme): README final sem banner e fiel ao entregue [T06]
- **Sensor Status:** Clean

## Immediate Next Step
- T07 - Verificação final do toolchain e sensores (`uv sync`, `task check`, `task cov`,
  `task examples`, pre-commit e pre-push) + marcar os ACs globais da `spec.md`

## Critical Context (Do Not Forget)
- Same milestone as the previous cycle: **v1.0 — Simulador NFS-e Nacional**.
- Fase 7 do plano: verificação + documentação, **sem funcionalidade nova**.
- T06 (2026-12-13): `README.md` reescrito — banner `🚧 Status: em desenvolvimento` removido;
  aviso de não-oficial/sem-valor-fiscal/nunca-em-produção mantido em destaque.
  Correções: (a) certificado por família de rota (E1209 → 403 na emissão e 401 em
  consulta/evento; E2210 → 400 no ADN; sempre JSON); (b) replay devidamente condicionado;
  (c) `xmllint` cru substituído por `scripts/xmllint_check.sh` (e explicado o patch
  `TSSerieDPS` em cópia temporária); (d) eventos nos leiautes 1.00/1.01/1.02, com o corpus
  commitado de `examples/eventos/` apenas em 1.01.
- **Divergências da acceptance do T06, verificadas empiricamente (2026-12-13):**
  - (b) dizia que `examples/requests/*.json` "não verificam contra os certificados de
    `gen_certs.py`". **Falso**: `core/signature.py` verifica com o certificado embutido no
    `ds:Signature` (sem validar cadeia), então o snapshot é autossuficiente. Testado com
    `emissao.json` contra instância nova: **201 em `--no-mtls` e 201 em mTLS** com
    `emitente.crt` de `gen_certs.py`; `test_replay_na_instancia_nova_*` já provava o replay.
    O README condiciona o `curl` (ordem do corpus, banco novo, `E0014` na repetição) e aponta
    `gen_examples.py`/`smoke_socket.py`, sem afirmar o que não se sustenta.
  - (d) dizia "eventos suportados permanecem 1.01". A spec 009 entregou geração **1.02**
    (`_VERSOES_DE_EVENTO = {"1.00","1.01","1.02"}`); só o **corpus** de eventos segue 1.01.
    README reflete o código.
  - Contagem de operações: contrato tem **13** (5 Sefin + 2 ADN + 6 parametrização; 2 POST +
    11 GET), não 11. Corrigido.
  - `E2246`/`E2247` estavam na tabela como códigos reproduzidos; são **só catálogo** (DV de
    CNPJ/CPF sem algoritmo oficial — `core/rules.py` documenta). Movidos para nota.
- T05 (2026-12-13): `scripts/xmllint_check.sh` novo + `tests/integration/scripts/test_xmllint_check.py`
  (marcado só `integration`, roda em ~0,2s). O script copia `docs/official/xsd/1.01/*.xsd` para
  `mktemp -d`, confere com `grep -Fo` que o defeito `TSSerieDPS` (`^0{0,4}\d{1,5}$`) aparece
  exatamente 1× e aplica o patch via `perl -0pi` com `\Q...\E` (escaping portável); 1.02 valida
  direto de `docs/official/`. Roteamento por nome: `dps-102-numerica.xml`/`nfse-102-numerica.xml`
  → pacote 1.02, demais dps/nfse → 1.01, `eventos/pedido-*.xml` → `pedRegEvento_v1.01.xsd`,
  `eventos/evento-*.xml` → `evento_v1.01.xsd`. Saída `ok: 15 arquivos validados pelo xmllint`;
  exit 1 lista cada falha com o relatório do xmllint, exit 2 quando falta o binário (override
  `XMLLINT=...`) ou o XSD 1.01 divergiu do defeito conhecido.
- Pitfall T05: `set -e` + `((falhas++))` aborta quando o contador volta 0 — usar
  `falhas=$((falhas + 1))` (já aplicado). Glob sem correspondência (`examples/x/*.xml`) passa
  literal e vira falha explícita de arquivo inexistente: corpus incompleto não passa silencioso.
- Pitfall T05 (verificado): sem o patch, o xmllint rejeita todo `<serie>`
  (`The value '1' is not accepted by the pattern '^0{0,4}\d{1,5}$'`); `docs/official/` nunca é
  reescrito.
- T04 (2026-12-13): `scripts/smoke_socket.py` (uvicorn em subprocesso `spawn`) —
  mTLS 201, sem certificado E1209 (403 Sefin) / E2210 (400 ADN), `--no-mtls` 201.
- T03 (2026-12-13): `tests/unit/test_catalogo_erros_auditoria.py` — tabela curada
  `CODIGO -> raisers`, `set(tabela) == CODIGOS_CONTRATO - {E2246,E2247}`, nenhum órfão.
- T02 (2026-12-13): `cov` em `[tool.taskipy.tasks]` (`--cov=src/nfse_sandbox/core
  --cov-fail-under=80 -m 'not slow'`) e `"uv run task cov"` em `.harness/config.json`
  (`sensors.pre-push`). Medido: **97.88%** (2356 stmts / 50 miss).
- Branch: `chore/010-verificacao-final-readme` (criada de `origin/main` atualizado).
