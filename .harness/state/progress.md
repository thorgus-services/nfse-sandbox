# Current State — Feature 008: Geradores de certificados e exemplos (fase 5)
- **Active Feature:** `specs/008-geradores`
- **SDD Phase:** implementation
- **Progress:** `6/6 tasks completed` — implementação concluída; README raiz reconciliado com
  o AD-8 (o `105102` é pedido por `pedRegEvento`, não gerado por `subst`)
- **Last Commit:** T06 — `tests/integration/examples/test_exemplos_commitados.py` valida o
  corpus commitado (XSD por `@versao`, cruzada reprovada nos dois sentidos, Ids via
  `core.ids`, requests == XML) + sensor `examples` no taskipy e no pre-push + `/var/`
  ancorado no `.gitignore`
- **Sensor Status:** `uv run task check` (1117 passed) e `uv run task examples` (40
  passed) verdes. ACs globais verificados ao vivo em 2026-12-13: mTLS com certs recém-gerados
  → `POST /SefinNacional/nfse` com `emissao.json` = `201`/`tipoAmbiente=2`; replay
  `--no-mtls` em instância nova = 5 emissões `201` (chaves idênticas ao corpus) e os dois
  eventos `201` (105102 sobre a #1, 101101 sobre a #2).

## Immediate Next Step
- Revisão pré-PR concluída: README raiz corrigido (105102 pedido, não automático — AD-8).
  Push da branch e Pull Request contra `main`; rodar `retro` após o merge.

## Critical Context (Do Not Forget)
- **T06 entregue:** 40 testes rápidos (0.07 s) — árvore exata das 4 subpastas + README;
  todo XML valida no pacote do `@versao`; validação cruzada (`NFSe_v1.01.xsd` rejeita
  1.02 e vice-versa) confere `attribute 'versao'` no `error_log`; `Chave.parse`/
  `IdDps.parse` por leiaute (DV `dv_verificado`, município `3550308`); Ids de evento =
  `EVT`/`PRE` + chave da NFS-e citada + código (+ `001` no EVT); requests decodificam
  exatamente para `dps/`/`eventos/pedido-*`. Nunca bytes de assinatura/timestamps (AD-5).
- **Cuidado no teste cruzado:** compilar o XSD 1.01 direto (sem o resolver de
  `core.xsd`) já reprova `serie` pelo defeito de `TSSerieDPS`; por isso a asserção exige
  a mensagem `attribute 'versao'` — a prova é a exclusão de versão, não o defeito.
- **Sensores:** `[tool.taskipy.tasks] examples = "pytest tests/integration/examples -q"`;
  `.harness/config.json` pre-push = `["uv run task check", "uv run task examples"]`;
  pre-commit inalterado (o teste novo roda dentro de `task test`). `.gitignore` agora
  `/var/` (ancorado; `/certs/` já era). `examples/` permanece rastreado.
- **Corpus medido (T05):** `dps/` 6, `nfse/` 5, `eventos/` 4, `requests/` 7; geração
  ~1.6 s. `examples/README.md` escrito à mão (replay em instância `--no-mtls` nova;
  `105102` pedido por AD-8; AD-5 replayável ≠ byte-estável).
- Scripts = adapters; `core/`/`api/`/`config.py` intocados. Teste usa `lxml` (permitido
  em `tests/`); o teste de fronteira varre só `src/`.
- Lições vivas: pre-commit lê o índice staged (`git add` tasks.md/progress.md antes do
  check); `ruff format` nos tocados (lint verde ≠ format limpo); nunca dados fiscais
  reais; dirs gitignored ancorados com `/`.
