# Current State
- **Active Feature:** `specs/005-api` — Camada de API do Simulador
- **SDD Phase:** `implementation`
- **Progress:** 1/16 tasks completed (T01 entregue e refinado)
- **Last Commit:** refino de T01 — descrições oficiais, tabela explícita e status sem código

## Immediate Next Step
`T02 - Configuração fonte-única — config.py` (`Settings` frozen + `ConfigXmlDsig`)

## Changes in This Cycle (refino de T01 — quatro decisões fechadas)
1. **Descrições = texto oficial em todos os 39 códigos.** Sefin agora usa a mensagem oficial do
   Anexo I/II **v1.02** (coluna à direita do código), não a paráfrase `quando` do contrato; ADN
   segue a tabela oficial do swagger. `E9996` usa o texto do **Anexo I 1.01**
   (`RN DPS_NFS-e!I157`) — o código foi retirado dos anexos 1.02 e fica marcado como código do
   simulador na `fonte`.
2. **Citações revalidadas célula a célula.** `fonte` cita a célula da **mensagem**
   (`RN_RECEP_DPS!G9`, `RN DPS_NFS-e 1.02!I7/I64/I156/I157/I158/I162/I164/I183/I209/I215/I223/
   I225/I229/I573/I688/I691/I692`, `RN EVENTO_PED.REG.EVENTO!I27/I31/I33/I34/I110/I113`,
   `RN_RECEP_PED.REG.EVENTO!G9/G11/G12/G15/G16/G17`). Verificação automatizada: **39/39** sem
   divergência de texto, de célula citada ou de HTTP do ADN.
3. **Tabela código × contexto explícita — o padrão silencioso (400) foi removido.**
   `traducao_do(contexto)` devolve `None` quando o contrato não declara o par, e o tradutor cai
   no erro interno (500 Sefin preservando o código / `E999` ADN). Novos pares fundamentados no
   Anexo II (`RN_RECEP_PED.REG.EVENTO`): `E1225`/`E1226`/`E1228`/`E1229`/`E1235`/`E0717` também
   em `EVENTO` (400); `E0718` permanece só em `EMISSAO` (sem linha no Anexo II). A montagem da
   tabela recusa status não declarado no contexto (`_STATUS_DECLARADOS`).
4. **Lacuna dos status sem código resolvida em `errors.py`.** Novo `MotivoSemCodigo` +
   `SEM_CODIGO` (10 situações com o texto oficial do swagger Sefin, citado por `operationId`) e
   `resposta_sem_codigo(erro, motivo, base)`: monta o corpo do contexto **omitindo** `codigo`
   (nenhum `E####` forjado), com o detalhe do core em `complemento`; recusa contexto ADN e status
   não declarado. T12/T13 não precisam mais montar corpo à mão.
- **Arquivos:** `src/nfse_sandbox/errors.py`, `tests/unit/test_errors.py`,
  `specs/005-api/design.md` (§3.5 alinhado ao entregue).
- **Verificação:** `uv run pytest tests/unit -q` → **161 passed**; `uv run pytest -q` →
  **199 passed**; `ruff check src tests` e `ty check src tests` limpos; script de fidelidade
  catálogo × fontes oficiais → 39/39 ok.

## Critical Context
- **39 códigos:** união dos `x-simulador-erros` das 4 operações que os declaram
  (`Contrato:105–153` emissão = 24, `291–300` evento = 5, `533–550` ADN/NSU = 9,
  `602–605` ADN/chave = 2); `E0714` compartilhado por emissão e evento.
- **Anexo II v1.02 tem duas abas de regra:** `RN_RECEP_PED.REG.EVENTO` (recepção: E1209, E1225,
  E1226, E1228, E1229, E1235) e `RN EVENTO_PED.REG.EVENTO` (negócio: E0812, E1831, E0822, E0823,
  E0714, E0717). É isso que fundamenta os códigos de recepção no contexto de evento.
- **E9996 é código do simulador:** existe no Anexo I 1.01 (`H157`/`I157`) e **não** nos anexos
  1.02 — não "remapear" para outro código sem decisão explícita.
- **`distribuir_eventos_por_chave` só declara 200 e 404** (sem 400): um `E2210`/`E999` nessa
  operação não tem status declarado no contrato. Hoje o contexto `ADN` é único (design §3.5) e
  devolve 400; se T13 precisar distinguir, o caminho é separar o contexto ADN/NSU do ADN/chave.
- **`E999` no ADN é 400** porque `distribuir_dfe_por_nsu` não declara resposta 500 (defeito do
  contrato registrado para o ciclo diferido de edição do contrato).
- **Sensor lê o índice:** `tasks.md`/`progress.md` precisam estar `git add`-ed antes do
  `check --stage=pre-commit`.

## Task Order
1. ~~`errors.py` (catálogo/tradutor)~~ ✅ T01 (+ refino: textos oficiais, tabela explícita,
   `resposta_sem_codigo`)
2. `config.py` (Settings) ← **próximo (T02)**
3. `core/ports.py` + `core/store.py` (persistência: NSU por inscrição + num_seq_evento)
4. `core/codec.py` (`codificar`)
5. `core/rules.py` (regras E####)
6. `core/nfse.py` (builder NFS-e)
7. `core/eventos.py` (builder eventos)
8. `data/*.json` (datasets estáticos)
9. `core/use_cases.py` (orquestração CQS)
10. `api/models.py` (pydantic)
11. `api/deps.py` (ator do certificado)
12. `api/sefin.py` (router Sefin)
13. `api/adn.py` (router ADN)
14. `api/parametrizacao.py` (router read-only)
15. `app.py` + `__main__.py` (composition root + CLI)
16. Boundary de importação + verificação final
