# Current State
- **Active Feature:** `specs/005-api` — Camada de API do Simulador
- **SDD Phase:** `implementation`
- **Progress:** 1/16 tasks completed
- **Last Commit:** T01 — `errors.py` (catálogo `E####` + tradutor único)

## Immediate Next Step
`T02 - Configuração fonte-única — config.py` (`Settings` frozen + `ConfigXmlDsig`)

## Changes in This Cycle (T01)
- **`src/nfse_sandbox/errors.py`** (novo): catálogo dos **39 códigos** do contrato
  (`CATALOGO`/`CODIGOS_CONTRATO`), cada entrada com `codigo`, `descricao`, `fonte` citada e a
  tabela `contexto → (status HTTP, shape de corpo)` (`TraducaoErro`), tudo `frozen` +
  `MappingProxyType`. Tradução: `traduzir_erro(erro, BaseResposta) -> RespostaErro` monta o
  corpo `erros[]` (`NFSePostResponseErro`), `erro` (`ResponseErro`) ou lote do ADN
  (`LoteDistribuicaoNSUResponseConsulta`) com `tipoAmbiente=2` / `TipoAmbiente=HOMOLOGACAO`.
  Contextos: `EMISSAO` / `CONSULTA` / `EVENTO` / `ADN`. Stdlib puro — sem FastAPI/pydantic,
  sem relógio global (o instante entra em `BaseResposta.agora`).
- **`tests/unit/test_errors.py`** (novo): 70 testes cobrindo o catálogo (39 códigos,
  descrições/fontes, imutabilidade), a tradução contextual (`E1209` 403/401, `E0042`/`E1263`
  400, `E0812` 401, `E2210`–`E2247`/`E999` 400, `E2220`/`E2230`/`E2240`/`E2241` 404), os
  casing dos corpos, o fallback fora do catálogo (500 Sefin preservando o código / `E999` ADN)
  e o boundary do módulo (só stdlib; `core/` não importa `errors`).
- **Verificação:** `uv run pytest tests/unit -q` → 117 passed; `uv run pytest -q` → 155 passed;
  `uv run ruff check src tests` e `uv run ty check src tests` limpos.

## Critical Context
- **39 (não 37):** o catálogo é a união dos `x-simulador-erros` das 4 operações que os declaram
  (`Contrato:105–153` emissão = 24, `291–300` evento = 5, `533–550` ADN/NSU = 9,
  `602–605` ADN/chave = 2); `E0714` é compartilhado por emissão e evento.
- **Origem das descrições:** Sefin = texto do contrato (fonte do simulador); ADN = tabela
  oficial de erros de `docs/official/swagger/adn-contribuinte.json` (`info.description`), que
  também **confirma os HTTP** (`E22xx` 400, `E2220`/`E2230`/`E2240`/`E2241` 404, `E999` 400).
- **Coordenadas do Anexo I revalidadas no v1.02** (as citações v1.01 `!D7`/`!D170` não resolvem
  na pasta de trabalho nova): `E1209` → `RN_RECEP_DPS!F9`, `E1263` → `RN DPS_NFS-e 1.02!H7`,
  `E0042` → `!H183`, `E0004` → `!H156`, `E0006` → `!H157`, `E0014` → `!H162`, `E1289` → `!H64`
  (coluna `I` traz a mensagem oficial, não coletada aqui).
- **Pares não declarados:** catálogo em contexto sem par cai no padrão do contexto (400) — a
  tabela só declara os pares que o contrato/§3.5 exige; nada de status inventado por código.
- **Lacuna para T12:** os status Sefin **sem** código `E####` (`consultar_nfse` 400/403/404,
  `consultar_dps`/`verificar_dps` 400/404, `consultar_evento` 422) não passam por `errors.py`;
  o router precisa emiti-los estruturalmente. `E999` no ADN é 400 porque a operação não declara
  resposta 500.
- **Sensor lê o índice:** `tasks.md`/`progress.md` precisam estar `git add`-ed antes do
  `check --stage=pre-commit`.

## Task Order
1. ~~`errors.py` (catálogo/tradutor)~~ ✅ T01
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
