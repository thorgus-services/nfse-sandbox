# Current State — Feature 006: Emissão de NFS-e no leiaute 1.02
- **Active Feature:** `specs/006-emissao-102`
- **SDD Phase:** implementation
- **Progress:** 3/5 tasks completed (T01, T02, T03 done)
- **Last Commit:** `feat(006-emissao-102): borda rejeita DV alfanumérico com 400 sem E#### [T03]`
- **Sensor Status:** pre-commit green (lint, format, typecheck, testes)

## Immediate Next Step
- `T04 - Verificação de contrato — emissão 1.02, validação cruzada e persistência`

## Critical Context (Do Not Forget)
- `_erro_de_emissao` agora mapeia **duas** famílias sem `E####`: `LeiauteEmissaoNaoSuportado` →
  `LEIAUTE_NAO_SUPORTADO` e `LacunaMapeamentoAlfanumerico` (importada de `core.ids`) →
  `EMISSAO_INVALIDA`; ambas 400 com `complemento` = `str(erro)`. Qualquer outra exceção segue
  em `traduzir_erro`.
- `tests/integration/test_app.py::test_leiaute_nao_suportado_...` usa `"9.99"` (1.02 não é mais
  rejeitada). O novo teste de borda vive em `tests/integration/api/test_sefin.py`
  (`test_emissao_com_cnpj_alfanumerico_devolve_400_sem_codigo`).
- `core/nfse.py` é version-aware: `_VERSOES_DE_EMISSAO = {1.00,1.01,1.02}` e
  `_LEIAUTE_DE_EMISSAO_POR_VERSAO` escolhe `V1_01`/`V1_02`. `exigir_leiaute_de_emissao` só
  rejeita versão **desconhecida**.
- Campos novos de `InfosEmissao`: `ver_calc_ibscbs` (só 1.02, após `ambGer`) e
  `emitente_representante: EmitenteRepresentante | None` (grupo `emitRepres` entre `emit` e
  `valores`). Composition root não os alimenta → omitidos na produção do simulador.
- `_grupo_valores(inf, infos, versao)` delega a `_ajuste_da_versao`: 1.02 lê `valores/vAjusteBC`
  (`vAjusteBCISSQN`, `pAjusteBCISSQN` % sobre `vServ`, ou soma `documentos/docAjusteBC/vAjusteAplic`)
  e emite `vCalcAjusteBCISSQN`; 1.01/1.00 continua `vDedRed`/`vCalcDR`.
- `EmitenteRepresentante`: `ind_representacao ∈ {1,2,3}` + exatamente um de `cnpj`
  (`[0-9A-Z]{14}`) e `cpf` (`[0-9]{11}`).
- `use_cases._dps_previa` recebe `fatos.versao` (fix latente 1.02 para CNPJ alfanumérico).
- 1.02 com CNPJ alfanumérico: `LacunaMapeamentoAlfanumerico` propaga **depois** de
  `proximo_nsu` (NSU alocado, nada persistido) → agora 400 `EMISSAO_INVALIDA` sem código.
- AD-3 (não negociável): nunca forjar o DV alfanumérico; AD-4: `IBSCBS`/`verCalcIBSCBS` da NFS-e
  não são gerados (calculadora é roadmap).
- Pendente T04: derivar DPS 1.02 numérica do helper `_dps("1.02", ...)` de `test_xsd.py`, validar
  cruzado contra `xsd/1.02/` (e falhar em `xsd/1.01/`), persistência literal `@versao="1.02"` após
  reabrir o store. Design decisions (AD-1..AD-6) em `specs/006-emissao-102/design.md`; tasks são
  autossuficientes em `specs/006-emissao-102/tasks.md`.
