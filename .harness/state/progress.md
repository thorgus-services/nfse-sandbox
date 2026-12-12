# Current State — Feature 006: Emissão de NFS-e no leiaute 1.02
- **Active Feature:** `specs/006-emissao-102`
- **SDD Phase:** implementation
- **Progress:** 2/5 tasks completed (T01, T02 done)
- **Last Commit:** `feat(006-emissao-102): builder version-aware da NFS-e 1.02 [T02]`
- **Sensor Status:** pre-commit green (lint, format, typecheck, 994 tests)

## Immediate Next Step
- `T03 - Borda — rejeitar DV alfanumérico com 400 sem E####`

## Critical Context (Do Not Forget)
- `core/nfse.py` agora é version-aware: `_VERSOES_DE_EMISSAO` = `{1.00,1.01,1.02}` e
  `_LEIAUTE_DE_EMISSAO_POR_VERSAO` escolhe `V1_01`/`V1_02`. `exigir_leiaute_de_emissao` só
  rejeita versão **desconhecida**; 1.02 passa e gera NFS-e 1.02.
- Novos campos de `InfosEmissao`: `ver_calc_ibscbs` (só sai no 1.02; gated em `_cabecalho`) e
  `emitente_representante: EmitenteRepresentante | None` (grupo `emitRepres` entre `emit` e
  `valores`). Composition root não os alimenta → omitidos na produção do simulador.
- `_grupo_valores(inf, infos, versao)` delega a `_ajuste_da_versao`: 1.02 lê `valores/vAjusteBC`
  (`vAjusteBCISSQN`, `pAjusteBCISSQN` % sobre `vServ`, ou soma `documentos/docAjusteBC/vAjusteAplic`)
  e emite `vCalcAjusteBCISSQN`; 1.01/1.00 continua `vDedRed`/`vCalcDR`. Aritmética do ISSQN igual.
- `EmitenteRepresentante`: `ind_representacao ∈ {1,2,3}` + exatamente um de `cnpj`
  (`[0-9A-Z]{14}`) e `cpf` (`[0-9]{11}`).
- **Fix latente de 1.02 em `use_cases._dps_previa`:** agora recebe `fatos.versao` (antes só o
  Id, que caía no leiaute 1.01 e recusava CNPJ alfanumérico antes da composição da chave).
- 1.02 com CNPJ alfanumérico: `LacunaMapeamentoAlfanumerico` propaga **depois** de
  `proximo_nsu` (o NSU é alocado, mas nada é persistido) — o 400 sem `E####` é a T03.
- AD-3 (não negociável): nunca forjar o DV alfanumérico; AD-4: `IBSCBS`/`verCalcIBSCBS` da NFS-e
  não são gerados (calculadora é roadmap).
- `tests/integration/test_app.py` (~l.321) ainda usa `LeiauteEmissaoNaoSuportado("1.02")`;
  a T03 troca por `"9.99"` (1.02 deixou de ser rejeitada).
- Design decisions (AD-1..AD-6) em `specs/006-emissao-102/design.md`; tasks são autossuficientes
  em `specs/006-emissao-102/tasks.md` (cada `Files:`/`Acceptance:` carrega o detalhe).
