# Current State — Feature 006: Emissão de NFS-e no leiaute 1.02
- **Active Feature:** `specs/006-emissao-102`
- **SDD Phase:** implementation
- **Progress:** 5/5 tasks completed (T01–T05 done) — feature completa
- **Last Commit:** `feat(006-emissao-102): documenta decisões AD-3/AD-4 [T05]`
- **Sensor Status:** pre-commit green (lint, format, typecheck, testes)

## Immediate Next Step
- Todas as tasks concluídas: push da branch e abertura do PR contra `main`
  (`node .harness/cli.mjs check --stage=pre-push` antes do PR). Rodar `retro` após o merge.

## Critical Context (Do Not Forget)
- T05 é só documentação (sem código/testes):
  - `docs/baseline.md` §3.5 ganhou dois bullets: **AD-3** (corpo 1.02 com letras → rejeição
    `LacunaMapeamentoAlfanumerico` → 400 sem `E####`; hipótese "não verificada" do §3.1 fica fora
    deste ciclo) e **AD-4** (RTC/IBS-CBS preservados via DPS embutida; `IBSCBS`/`verCalcIBSCBS`
    da NFS-e não gerados; `emitRepres`/`verCalcIBSCBS` só com `InfosEmissao`).
  - `docs/notas-implementacao.md` §6.5 ganhou apontador de uma frase para a decisão de rejeição,
    citando `LEIAUTE DPS_NFS-e 1.02`!I5 e `tiposSimples_v1.02.xsd`:37–40.
- **Não** tocar `docs/nfse-nacional-simulador.openapi.yaml` (mudanças de contrato são ciclo próprio,
  baseline §4).
- Regressão de emissão 1.00/1.01 segue verde; emissão 1.02 numérica funciona ponta a ponta
  (T04), e CNPJ alfanumérico é rejeitado sem forjar DV (T03/T04).
