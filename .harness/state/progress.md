# Current State
- **Active Feature:** `specs/005-api` — Camada de API do Simulador
- **SDD Phase:** `implementation`
- **Progress:** 4/16 tasks completed (T01 + refino, T02, T03, T04)
- **Last Commit:** T04 — `codificar` (UTF-8 → gzip → base64) simétrico a `decodificar`

## Immediate Next Step
`T05 - Regras E#### determinísticas` — `src/nfse_sandbox/core/rules.py`
(funções puras stdlib com `xml.etree` que recebem o XML da DPS/pedido (texto), o ator e a
parametrização municipal frozen e **levantam** exceções com `codigo`: `E0004` `E0006` `E0008`
`E0014` `E0015` `E0084` `E0112` `E0120` `E0121` `E0128` `E0625` `E1289` `E9996` (emissão) +
`E0812` `E0822` `E0823` `E1831` (evento); `dhEmi`/competência contra um `agora: datetime`
**injetado**; cenários configuráveis leem a parametrização já em memória).
Teste: `tests/unit/core/test_rules.py`.

## Changes in This Cycle (T04 — codificador de payload simétrico)
- **`core/codec.py:98` — `codificar(xml: str) -> str`:** UTF-8 → `gzip.compress(..., mtime=0)` →
  `base64.b64encode(...).decode("ascii")`. Inversa exata de `decodificar`, produtora de
  `nfseXmlGZipB64`/`eventoXmlGZipB64`/`ArquivoXml`. Continua stdlib puro, sem I/O e sem terceiros.
- **Rejeita entrada não-`str` com `TypeError`** — mesma forma de `decodificar` (mensagem
  `xml deve ser str, recebido <tipo>`), simetria de contrato dos dois lados.
- **`mtime=0` explícito:** verificado no interpretador (Python 3.15.2) que `gzip.compress` com
  `mtime=None` já grava `MTIME=0`/`OS=255`, mas o pin é escrito no código — o cabeçalho do gzip é
  o único lugar onde um default de interpretador poderia introduzir relógio num módulo puro.
  `test_codificar_e_deterministico_e_produz_linha_unica` garante isso por teste.
- **Decisão documentada no docstring do módulo:** a validação de conteúdo (`E1226`/`E1228`) fica
  **só no lado da leitura**. `codificar` não revalida: o XML que ele recebe acabou de ser
  construído/validado pelo core, e criar códigos de erro no caminho de saída não existe no
  contrato. Teste específico cobre essa assimetria deliberada.
- **`tests/unit/core/test_codec.py`:** +11 casos (9 → 20 no arquivo) — roundtrip com e sem prefixo
  `ds:`, roundtrip de texto acentuado (UTF-8), verificação das camadas
  `base64 → gzip → utf-8`, determinismo/linha única, simetria
  `codificar(decodificar(payload)) == payload`, rejeição não-`str` (parametrizado) e a leitura de
  `E1228` na volta. O helper `_payload` passou a usar `mtime=0` para que a simetria seja byte a
  byte em qualquer interpretador.
- **Nenhuma regressão:** `E1225` (`base64`/`gzip`/payload vazio), `E1226`, `E1228`, `E1229` continuam
  cobertos pelos testes da 004, intactos.
- **Arquivos:** `src/nfse_sandbox/core/codec.py`, `tests/unit/core/test_codec.py`,
  `specs/005-api/tasks.md`.
- **Verificação:** `uv run pytest -q` → **289 passed** (era 278; +11); `ruff check src tests scripts`
  limpo; `ruff format --check` limpo nos 2 arquivos tocados; `ty check src tests scripts` limpo.
- **Formatação:** `ruff format` nos 2 arquivos tocados também normalizou ruído pré-existing deles
  (um `super().__init__(...)` quebrado da 004 e o **newline final ausente em ambos os arquivos no
  HEAD**). Escopo mantido nos arquivos do ciclo — nenhum arquivo alheio foi reformado.

## Critical Context
- **`codificar` é a única saída de payload comprimido:** T09 (use cases) chama `codificar` para
  `nfseXmlGZipB64`/`eventoXmlGZipB64`; T13 chama para `ArquivoXml` do lote ADN. Como ele **não**
  valida, o gate real de um XML malformado gerado por T06/T07 é o `xsd.validar` injetado no use
  case — não o codec. Não confiar em `codificar` para pegar bug de builder.
- **Assimetria intencional do base64:** `decodificar` aceita payload com quebras de linha (espaço
  lexical de `base64Binary`), `codificar` **nunca** emite. T10 (models pydantic) deve serializar a
  string como vem, sem wrap/indent, senão os corpos de resposta divergem do simulador oficial.
- **Determinismo:** payload de saída é estável para entrada idêntica → serve para comparar corpo
  em teste de integração (T12/T13) sem normalizar gzip.
- **`nsu` deixou de ser identificador global** (T03): todo escritor aloca via
  `NsuCommandPort.proximo_nsu(inscricao)` **do emitente**; T09 precisa da inscrição antes de
  persistir. E2241/E2243/E2245 continuam regra de conteúdo (`rules.py`), não índice.
- **`nSeqEvento` é sequencial por (chave, tipo)** (T03): o `UNIQUE (chave_ref, codigo_evento,
  num_seq_evento)` obriga T07/T09 a **calcular o próximo seq** via `por_tipo_seq`/`por_nfse` em vez
  de fixar 1; `sqlite3.IntegrityError` repetido tem de ser traduzido, não vazar.
- **NSU exclusivo na ADN:** `adn-contribuinte.json` — `/DFe/{NSU}` traz documentos "a partir do NSU
  informado (**exclusive**)" → `nsu > nsu_apos`; o booleano `lote` é o que vira `limite`.
- **Os fakes de `tests/unit/core/test_ports.py` são o modelo de T09:** mesma semântica
  (`nsu > nsu_apos`, ordenado por NSU, corte em `limite`), escritos à mão — nunca `mock.patch`.
- **Formatação do repositório:** o HEAD continua **não** `ruff format`-clean (arquivos da 004/005);
  os sensores rodam só `ruff check`. Uma varredura completa é `chore` à parte, não desta feature.
- **Sensor lê o índice:** `tasks.md`/`progress.md` precisam estar `git add`-ed antes do
  `check --stage=pre-commit`.

## Task Order
1. ~~`errors.py` (catálogo/tradutor)~~ ✅ T01 (+ refino: textos oficiais, tabela explícita,
   `resposta_sem_codigo`)
2. ~~`config.py` (Settings)~~ ✅ T02 (+ `exigir_recursos`, `CONFIG_DSIG_DPS`)
3. ~~`core/ports.py` + `core/store.py` (NSU por inscrição + `num_seq_evento`)~~ ✅ T03
4. ~~`core/codec.py` (`codificar`)~~ ✅ T04
5. `core/rules.py` (regras E####) ← **próximo (T05)**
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
