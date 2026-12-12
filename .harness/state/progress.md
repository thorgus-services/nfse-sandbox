# Current State
- **Active Feature:** `specs/005-api` — Camada de API do Simulador
- **SDD Phase:** `implementation`
- **Progress:** 3/16 tasks completed (T01 + refino, T02, T03)
- **Last Commit:** T03 — persistência com NSU por inscrição + `nSeqEvento` (ports/store)

## Immediate Next Step
`T04 - Codificador de payload simétrico` — `src/nfse_sandbox/core/codec.py`
(nova `codificar(xml) -> str` stdlib pura: UTF-8 → gzip → base64, inversa de
`decodificar`; roundtrip com e sem prefixo `ds:`; rejeita entrada não-`str`;
nenhuma regressão em `E1225`–`E1229`). Teste: `tests/unit/core/test_codec.py`.

## Changes in This Cycle (T03 — persistência da distribuição)
- **`core/ports.py`:** `RegistroNfse` ganha `inscricao: str` + `nsu: int` e
  `RegistroEvento` ganha `inscricao: str` + `num_seq_evento: int` (novos campos
  **no fim** da lista, sem default — obrigatoriedade explícita). Invariantes novas
  via `_exigir_inteiro_positivo`: `nsu >= 1` (antes `>= 0`) e `num_seq_evento >= 1`
  (fonte: `tiposEventos_v1.01/1.02.xsd` — "nSeqEvento = 001" para evento único).
- **Consultas novas (só isso, mais nada removido):** `NfseQueryPort.por_inscricao
  (inscricao, nsu_apos, limite)` e `EventoQueryPort.por_inscricao(...)` +
  `EventoQueryPort.por_tipo_seq(chave, codigo_evento, num_seq_evento)`.
  `por_nfse`/`por_nsu`/`existe`/`por_chave`/`nsu_atual` mantidos.
- **`core/store.py` — schema:** `nfse` + `inscricao`/`nsu` com
  `UNIQUE (inscricao, nsu)`; `evento` troca a PK global `nsu` por **`id` PK
  surrogate** + `inscricao`/`nsu`/`num_seq_evento`, com `UNIQUE (inscricao, nsu)` e
  `UNIQUE (chave_ref, codigo_evento, num_seq_evento)`. Os dois `UNIQUE` já criam o
  índice usado por `por_inscricao`/`por_tipo_seq` — nenhum `CREATE INDEX` extra.
- **`id` não vaza para o core:** o registro não carrega a PK (seria sempre `None`
  na entrada de `persistir`); `ORDER BY e.id` só aparece em `por_nsu`.
- **`proximo_nsu(inscricao)` intacto** (atômico/monotônico por inscrição) e agora
  usa o `_exigir_inscricao` compartilhado com `_exigir_lote`.
- **`RegistroEvento` amarrado à NFS-e:** `persistir` verifica antes de inserir —
  NFS-e ausente → `RegistroAusente("nfse", chave)`; inscrição diferente da NFS-e →
  `RegistroInvalido("inscricao", ...)`. Sem isso o lote ADN mostraria um evento cujo
  `NFSE` do mesmo NSU nunca chega.
- **`EsquemaDesatualizado(RuntimeError)` + `PRAGMA user_version = 2`:**
  `criar_esquema` continua idempotente, mas em banco da 004 (tabelas presentes e
  versão ≠ 2) falta alto em vez de estourar `no such column` dentro de `persistir`.
- **Validação de lote:** `_exigir_lote` rejeita `inscricao` vazia,
  `nsu_apos < 0` e `limite < 1` (um `LIMIT` negativo no SQLite significa "sem
  limite" — silenciosamente perigoso).
- **Arquivos:** `src/nfse_sandbox/core/ports.py`, `src/nfse_sandbox/core/store.py`,
  `tests/unit/core/test_ports.py`, `tests/integration/core/test_store.py`.
- **Verificação:** `uv run pytest -q` → **278 passed** (era 247; +31);
  `ruff check src tests` limpo, `ruff format --check` limpo nos 4 arquivos,
  `ty check src tests scripts` limpo. Chaves de teste:
  `_chave_variantes(pos, dig)` usa `Chave.build` sobre o corpo da `CHAVE` da 004 →
  chaves 1.01 **distintas com DV válido** (não é vetor do contrato).

## Critical Context
- **`nsu` deixou de ser identificador global** nas duas tabelas: todo escritor tem
  de alocar via `NsuCommandPort.proximo_nsu(inscricao)` **do emitente**. T09 (comando
  de emissão) e T09/T13 (evento) precisam da inscrição antes de persistir; a
  E2241/E2243/E2245 continua sendo regra de conteúdo (`rules.py`), não índice.
- **`nSeqEvento` é sequencial por (chave, tipo)** — o `UNIQUE` novo obriga T07/T09 a
  **calcular o próximo seq** consultando `por_tipo_seq`/`por_nfse` em vez de fixar 1;
  registrar o mesmo tipo/seq de novo levanta `sqlite3.IntegrityError` (traduzir, não
  deixar vazar).
- **NSU exclusivo na ADN:** `adn-contribuinte.json` — `/DFe/{NSU}` "documentos a
  partir do NSU informado (**exclusive**)", e o `lote` booleano ("até o tamanho máximo
  do lote" / "apenas um documento") é o que vira `limite` na consulta. Portanto
  `por_inscricao(inscricao, nsu_apos=NSU, limite=1 se lote is False else máx)`.
- **`por_nsu(nsu)` agora é ambíguo por construção** (mesmo NSU em inscrições
  diferentes): devolve o evento de menor `id`. Mantido porque o design §3.2 o lista,
  mas **a distribuição deve usar `por_inscricao`**.
- **Os fakes de `tests/unit/core/test_ports.py` são o modelo de T09:** mesma
  semântica (`nsu > nsu_apos`, ordenado por NSU, corte em `limite`), escritos à mão.
- **Formatação do repositório:** um `ruff format src tests` no ciclo reformou 14
  arquivos **alheios** ao T03 (principalmente newline final ausente em arquivos da
  004/T01/T02) — revertido para manter o commit atômico. O HEAD **não** é
  `ruff format`-clean; os sensores só rodam `ruff check`. Se quiser a varredura, ela
  é um `chore` separado, não parte desta feature.
- **Sensor lê o índice:** `tasks.md`/`progress.md` precisam estar `git add`-ed antes
  do `check --stage=pre-commit`.

## Task Order
1. ~~`errors.py` (catálogo/tradutor)~~ ✅ T01 (+ refino: textos oficiais, tabela explícita,
   `resposta_sem_codigo`)
2. ~~`config.py` (Settings)~~ ✅ T02 (+ `exigir_recursos`, `CONFIG_DSIG_DPS`)
3. ~~`core/ports.py` + `core/store.py` (NSU por inscrição + `num_seq_evento`)~~ ✅ T03
4. `core/codec.py` (`codificar`) ← **próximo (T04)**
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
