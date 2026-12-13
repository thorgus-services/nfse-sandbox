# Current State: 010-verificacao-final-readme

- **Active Feature:** specs/010-verificacao-final-readme
- **SDD Phase:** implementation
- **Progress:** 1/7 tasks completed
- **Last Commit:** feat(010-verificacao-final-readme): e2e explicito do fluxo feliz [T01]
- **Sensor Status:** Clean

## Immediate Next Step
- T02 - Gate de cobertura `core/` ≥80% (task `cov` + acoplar ao pre-push)

## Critical Context (Do Not Forget)
- Same milestone as the previous cycle: **v1.0 — Simulador NFS-e Nacional**.
- Fase 7 do plano: verificação + documentação, **sem funcionalidade nova**.
- Core coverage já é 98% (gate `--cov-fail-under=80` só precisa ser formalizado no T02).
- Pitfall T05: o pacote XSD 1.01 tem o defeito `TSSerieDPS` (`^0{0,4}\d{1,5}$`) — o
  `xmllint` cru rejeita `serie`; validar 1.01 contra cópia temporária com o patch de
  `core/xsd.py` (`0{0,4}[0-9]{1,5}`), nunca reescrever `docs/official/`.
- Pitfall T04/T06: `examples/requests/*.json` são snapshots assinados com chave efêmera e
  **não** replayáveis via `curl` contra uma instância com certificados de `gen_certs.py`.
- Branch: `chore/010-verificacao-final-readme` (criada de `origin/main` atualizado).
- T01 (2026-12-13): `test_e2e_fluxo_feliz_completo` em `tests/integration/test_app.py` reusa
  `montar`/`_dps`/`_pedido`/`_payload`/`_CONFIG_PEDIDO`; um único cliente mTLS percorre
  emissão 201 (tipoAmbiente 2) → consulta 200 → evento 201 → `/contribuintes/DFe/0` com
  `LoteDFe` não vazio. 11 passed.
