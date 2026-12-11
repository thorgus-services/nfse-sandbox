# Current State: Extração de Regras
- **Active Feature:** specs/002-extracao-regras
- **SDD Phase:** Implementation (T01 concluído)
- **Progress:** 1/5 tasks completed
- **Last Commit:** docs(regras): inventário de fontes e mapa de seções [T01]
- **Sensor Status:** pre-commit verde (lint, typecheck, pytest unit)

## Immediate Next Step
- T02 - DV da chave de acesso (50 dígitos) → `docs/notas-implementacao.md` §3

## Critical Context (Do Not Forget)
- Feature: extrair DV da chave + algoritmo de assinatura + códigos de evento dos manuais/XSD
  → `docs/notas-implementacao.md`. No business code in this feature; único artefato novo
  versionado é o doc de notas (+ spec/tasks do harness).
- **CORREÇÃO DE PREMISSA (T01):** os 6 manuais PDF são guias de API de 3–8 páginas, **não**
  descrevem leiaute/algoritmo — delegam tudo aos anexos XLSX. Regras vivem em
  `anexo_i-...-v1-01-20260209.xlsx` e `anexo_ii-...-v1-01-20260122.xlsx` + XSD 1.01 + contrato.
- **LACUNA BLOQUEANTE PARA T02:** o DV não tem algoritmo documentado em NENHUMA fonte local.
  Única frase: "O dígito verificador deve ser calculado segundo o algoritmo do módulo 11"
  (manual decisão adm./judicial, **p. 7**, campo `id`). Sem pesos nem tratamento de resto.
  Varredura confirmou 0 ocorrências de `verificador`/`peso`/`módulo 11`/`algoritmo` nas 5 planilhas
  e 0 de `RSA`/`SHA-256`/`XMLDSIG`/`c14n`/`DigestMethod` nos 6 PDFs.
  **Varredura exaustiva já feita a pedido do usuário (2026-12-11, não refazer):**
  `~/Documents/Thorgus/NFSe/docs/**` (inclui zip = só 20 XSDs), `~/Downloads` (72 PDFs),
  e busca por nome em `~/Documents`, `~/Desktop`, `~/Public`. Nada. Detalhe em
  `docs/notas-implementacao.md` §7.
  T02 precisa de fonte externa (Portal NFS-e / MOC) — **confirmar com o usuário antes de buscar**;
  hipótese documentada (módulo 11, pesos 2..9 como NF-e) só entra no doc marcada como não confirmada.
- **HIPÓTESE RSA-SHA256 NÃO CONFIRMADA** pelos manuais; evidência atual é estrutural
  (posição de `ds:Signature` no XSD) + catálogo E0714/E0717/E0718 do contrato. T03 documenta isso.
- **T04 já tem resposta parcial:** cancelamento por substituição = **105102** (não 101102) —
  Anexo II `TIPO EVENTOS DE NFSe`!C3 + `tiposEventos_v1.01.xsd`:135. Divergência a resolver:
  choice com 16 eventos vs. enumeração `TSCodigoEventoNFSe` com 5 (`tiposSimples`:1533/:1540–1544).
- Citar sempre `docs/` locais como "local, não versionado"; PDFs/XLSX ficam em
  `~/Documents/Thorgus/NFSe/docs/` (NOTICE já referencia, não redistribuir no repo).
- Specs are self-contained: never cite local-only planning documents (they are removed after
  implementation); state facts and sources directly in the spec.
- Extração ad-hoc via `uv run python - <<'PY'` (pypdf/openpyxl) — **sem scripts permanentes**;
  official bytes in `docs/official/` stay intact (não reindexar/retocar).
