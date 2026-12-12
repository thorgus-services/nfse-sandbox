# Current State — Feature 006: Emissão de NFS-e no leiaute 1.02
- **Active Feature:** `specs/006-emissao-102`
- **SDD Phase:** implementation
- **Progress:** 4/5 tasks completed (T01, T02, T03, T04 done)
- **Last Commit:** `feat(006-emissao-102): verificação de contrato da emissão 1.02 [T04]`
- **Sensor Status:** pre-commit green (lint, format, typecheck, testes)

## Immediate Next Step
- `T05 - Registrar em docs/ as decisões AD-3 e AD-4 (nunca como regra oficial)` — só documentação
  (`docs/baseline.md`, `docs/notas-implementacao.md`); não tocar no OpenAPI.

## Critical Context (Do Not Forget)
- T04 fechou a emissão 1.02 ponta a ponta em `tests/integration/api/test_sefin.py`:
  `_dps_102()` (finNFSe/indDest obrigatórios + `IBSCBS` mínimo `<CST>000</CST>` /
  `<cClassTrib>000000</cClassTrib>`, CNPJ numérico ou tipo C) → `201` com chave 1.02
  (`Chave.parse(..., V1_02)`, DV verificado, série `"00001"` em `corpo[40:45]`), XML com
  `@versao="1.02"` e o `IBSCBS` da DPS preservado pela embutida.
- Validação cruzada usa a única alça do `ValidadoresXml` (pacote escolhido pelo `@versao` da
  raiz): os testes trocam o literal da raiz pela outra versão e esperam `SchemaInvalido`. A
  rejeição vem do `@versao` da **DPS embutida** contra o `TVerNFSe` do outro pacote (1.01:
  `1\.00|1\.01`; 1.02: `1\.02`), não de uma diferença de estrutura da NFS-e.
- `test_emissao_valida_cruzado_so_no_pacote_da_versao` é parametrizado em 1.02/1.01/1.00
  (`_dps()` agora aceita `versao=`) e cobre 201 + DV + validação só no pacote da versão.
  `test_xsd.py` estendeu os dois testes de NFS-e (não assinada e assinada) para 1.02 com
  `_CORPO_CHAVE_102 = _CORPO_CHAVE[:40] + "00001" + "0001"` (DV documentado).
- Persistência (`test_emissao_102_persiste_versao_e_sobrevive_ao_reabrir`): `Bancada` ganhou o
  repositório `dps`; após reabrir o SQLite, `consultar_nfse` devolve `@versao="1.02"` e a coluna
  `dps.versao` continua o literal `"1.02"` com o XML assinado da DPS vinculado à chave.
- CNPJ alfanumérico (AD-3) em teste de integração: `certs.generate.DocumentoCertificado` só aceita
  CNPJ numérico, e o verificador exige assinante = `prest` (`E0718`); por isso o caso usa
  `montar(aceita_dps_sem_assinatura=True)` e envia a DPS **sem** assinatura. Resultado: 400
  `EMISSAO_INVALIDA` sem `E####`, `complemento` com "mapeamento alfanumérico" e zero linhas em
  `nfse`/`dps` (o NSU pode ter sido alocado antes da rejeição — nada persistido de documento).
- Regressão 1.00/1.01 segue verde nos mesmos testes (201 + validação só no pacote 1.01).
- AD-3 (não negociável): nunca forjar o DV alfanumérico; AD-4: `IBSCBS`/`verCalcIBSCBS` da NFS-e
  não são gerados (calculadora é roadmap), `emitRepres`/`verCalcIBSCBS` só com `InfosEmissao`.
