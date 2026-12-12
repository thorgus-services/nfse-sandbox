# Current State
- **Active Feature:** `specs/005-api` — Camada de API do Simulador
- **SDD Phase:** `implementation`
- **Progress:** 0/16 tasks completed
- **Last Commit:** feature branch `feat/005-api` (spec + design + plan created, not yet committed)

## Immediate Next Step
`T01 - Catálogo e tradutor único de erros E#### — errors.py`

## Task Order
1. `errors.py` (catálogo/tradutor)
2. `config.py` (Settings)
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