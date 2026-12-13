# Current State: 010-verificacao-final-readme

- **Active Feature:** specs/010-verificacao-final-readme
- **SDD Phase:** implementation
- **Progress:** 5/7 tasks completed
- **Last Commit:** feat(010-verificacao-final-readme): cross-check xmllint do corpus [T05]
- **Sensor Status:** Clean

## Immediate Next Step
- T06 - README PT-BR final (remover banner `🚧 Status: em desenvolvimento`,
  corrigir fidelidade: E1209/E2210, requests não replayáveis, `xmllint_check.sh`,
  eventos só 1.01)

## Critical Context (Do Not Forget)
- Same milestone as the previous cycle: **v1.0 — Simulador NFS-e Nacional**.
- Fase 7 do plano: verificação + documentação, **sem funcionalidade nova**.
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
- Pitfall T04/T06: `examples/requests/*.json` são snapshots assinados com chave efêmera e
  **não** replayáveis via `curl` contra uma instância com certificados de `gen_certs.py`.
- T04 (2026-12-13): `scripts/smoke_socket.py` (uvicorn em subprocesso `spawn`) —
  mTLS 201, sem certificado E1209 (403 Sefin) / E2210 (400 ADN), `--no-mtls` 201.
- T03 (2026-12-13): `tests/unit/test_catalogo_erros_auditoria.py` — tabela curada
  `CODIGO -> raisers`, `set(tabela) == CODIGOS_CONTRATO - {E2246,E2247}`, nenhum órfão.
- T02 (2026-12-13): `cov` em `[tool.taskipy.tasks]` (`--cov=src/nfse_sandbox/core
  --cov-fail-under=80 -m 'not slow'`) e `"uv run task cov"` em `.harness/config.json`
  (`sensors.pre-push`). Medido: **97.88%** (2356 stmts / 50 miss).
- Branch: `chore/010-verificacao-final-readme` (criada de `origin/main` atualizado).
