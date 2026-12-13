# Current State — Feature 008: Geradores de certificados e exemplos (fase 5)
- **Active Feature:** `specs/008-geradores`
- **SDD Phase:** specify
- **Progress:** `spec.md` criado — aguardando revisão humana
- **Last Commit:** - (spec ainda não commitado)
- **Sensor Status:** não executado nesta fase

## Immediate Next Step
- Revisar `specs/008-geradores/spec.md`. Depois: `design` (se quiser modelar a arquitetura dos
  scripts antes) ou `plan` (quebrar direto em `tasks.md`).

## Critical Context (Do Not Forget)
- Escopo: `scripts/gen_certs.py` + `scripts/gen_examples.py` → `examples/` commitado
  (DPS 1.01×4 + 1.02 numérica + sem assinatura, NFS-e emitidas, cancelamento 101101 e
  substituição, payloads gzip+b64 `emissao.json`/`cancelamento.json`).
- README (linhas ~35–78) já promete esses comandos/nomes; `__main__.py` espera
  `servidor.crt`/`servidor.key`/`ca.crt` em `--certs-dir`; curl do README usa
  `emitente.crt`/`emitente.key`.
- Emissão é determinística (contadores em `app.py`, sem aleatoriedade real) → payloads casam
  com instância nova que emita na mesma ordem.
- AD-3 (`docs/baseline.md`): DPS 1.02 com CNPJ alfanumérico é rejeitada na emissão — exemplos
  1.02 somente numéricos; eventos 1.02 fora de escopo (core não suporta).
- Lições aplicáveis: DV/chave via `core/ids` (placeholder do contrato tem DV inválido); certs
  de teste com validade longa (2020–2100); nunca dados fiscais reais; `.gitignore` com dirs
  ancorados (`/certs/`, `/var/`).
- Sensor pre-push atual = `uv run task check`; a feature registra a validação XSD dos exemplos
  (decisão 14 do plano, fases 3–6).