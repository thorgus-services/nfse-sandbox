# Current State: Extração de Regras
- **Active Feature:** specs/002-extracao-regras
- **SDD Phase:** Implementation (T01 concluído)
- **Progress:** 1/5 tasks completed
- **Last Commit:** docs(regras): NT 009 v1.02 muda formação do id e expõe baseline atrasado [T01]
- **Sensor Status:** pre-commit verde (lint, typecheck, pytest unit)

## Immediate Next Step
- T02 - DV da chave de acesso (50 dígitos) → `docs/notas-implementacao.md` §3, com base no vetor
  real de §7.1; confirmar casos-limite do resto (mais DANFSe ou fórmula na NT) antes de fechar

## Critical Context (Do Not Forget)
- Feature: extrair DV da chave + algoritmo de assinatura + códigos de evento dos manuais/XSD
  → `docs/notas-implementacao.md`. No business code in this feature; único artefato novo
  versionado é o doc de notas (+ spec/tasks do harness).
- **CORREÇÃO DE PREMISSA (T01):** os 6 manuais PDF são guias de API de 3–8 páginas, **não**
  descrevem leiaute/algoritmo — delegam tudo aos anexos XLSX. Regras vivem em
  `anexo_i-...-v1-01-20260209.xlsx` e `anexo_ii-...-v1-01-20260122.xlsx` + XSD 1.01 + contrato.
- **LACUNA REDEFINIDA (T01 + correção 2026-12-11):** a **composição** da chave tem fonte oficial —
  XSD 1.01 `tiposSimples`:31–43 (`TSIdNFSe`, `pattern NFS[0-9]{50}`), Anexo I `LEIAUTE DPS_NFS-e `!H5
  e `RN DPS_NFS-e`!D7 (inclui tpInscr **1=CPF / 2=CNPJ** e "Cód.Mun.Emi. = município do endereço do
  **emitente**"). Falta apenas o **algoritmo do DV**: única menção "módulo 11" (manual decisão
  adm./judicial, p. 7), sem pesos nem tratamento de resto.
  Varredura: 0 hits de `verificador`/`peso`/`módulo 11`/`algoritmo` nas 5 planilhas; 0 de
  `RSA`/`SHA-256`/`XMLDSIG`/`c14n`/`DigestMethod` nos 6 PDFs; `~/Downloads` (72 PDFs) e o resto de
  `~/Documents` nada têm (**não refazer**).
- **OPÇÃO "NÃO VALIDAR DV" ESTÁ MORTA:** Anexo I `RN DPS_NFS-e`!D7 → **E1263** e !D170
  ("Verificar DV da chave … a ser substituída") → **E0042** exigem validar o DV.
- **Fontes arquivadas localmente (fora do repo, não versionar):** `~/Documents/Thorgus/NFSe/`
  `docs/NotasTecnicas/nt-009-se-cgnfse-v1-02-20261023.pdf` (25 p., 733.215 bytes) e
  `vetores/chave-danfse-2026-12-11.md` (crítico real anonimizado no doc). Citar estes caminhos ao
  precisar dos valores; **nunca** copiá-los para arquivos do repositório.
- **REGRA DE SIGILO (instrução do usuário, 2026-12-11):** NUNCA escrever no repositório dados de
  crítico real (chave de 50 dígitos, CNPJs, número da NFS-e, municípios/datas do documento). O
  DANFSe é uma nota efetivamente emitida entre empresas reais. Críticos transcritos ficam em
  `~/Documents/Thorgus/NFSe/vetores/chave-danfse-2026-12-11.md` (**fora do repo, não versionar**).
  No doc versionado: só posições, relações e conclusões.
- **BREAKTHROUGH 2026-12-11 (T02 destravada):** usuário baixou um DANFSe real do validador
  nacional (NFS-e Gerada, produção). A composição foi conferida **campo a campo** contra o impresso
  e o DV reproduz sob **pesos 2..9 cíclicos começando no último dígito (direita→esquerda),
  `DV = 11 − (soma % 11)`** — no crítico, resto 2 → DV 9 ✓. O mesmo cálculo valida os dois CNPJs
  do documento (sanidade do módulo 11 local). Conclusões em `docs/notas-implementacao.md` §7.1.
  Confirma também: inscrição/município são do **EMITENTE** (o tomador, em UF diferente, não
  aparece na chave) e `AnoMes` é de **emissão**, não de competência — o que **enterra** a alegação
  "município de incidência".
- **AINDA ABERTO para T02:** casos-limite do resto (0, 1 e 10) **não distinguíveis com 1 vetor**.
  Pedir ao usuário mais DANFSe (ou 1 chave com resto 0/1) **ou** a fórmula escrita na NT oficial.
  Não chutar: registrar como regra condicionada.
- **DEFEITO NO NOSSO CONTRATO:** `Contrato:74`/`:405` têm DV inválido (o algoritmo exige 7, está 0).
  §7.2 do doc. Corrigir exemplo do contrato = decisão do usuário (contrato é fonte de verdade) →
  **fora do escopo de 002**; levantar como item próprio.
- **MATERIAIS DE TERCEIROS AVALIADOS (2 pastes, 2026-12-11) — não usar como vetor:**
  as chaves de exemplo são fabricadas. `3106200…160`: município 3106200 é real (Anexo A
  `TAB.MUN_IBGE` = Belo Horizonte/MG), mas o CNPJ embutido `51235800000112` tem DV inválido e
  **nenhuma variante de módulo 11** (pesos 2..9 em 3 ordens × 4 ajustes, sobre os 49 primeiros ou
  só sobre o Cód.Num) reproduz o DV=0. A segunda ("CNPJ alfanumérico") tem **49** posições.
  Os dois blogs ainda se contradizem sobre o escopo do DV ("todos os anteriores" vs.
  "do código numérico"). Corroborações oficiais: ambGer 1=próprio/2=Sefin (Anexo I !H15),
  tpInscr 1=CPF/2=CNPJ e município do **emitente** (Anexo I !D7).
- **RISCO CONFIRMADO (era "hipótese", virou norma — doc §7.3):** NT 009 v1.02 item **2.17, p. 23**
  muda a formação do id: `… + AnoMes(4) + Série da DPS(5) + Cód. Aleat.(4) + DV(1)`, com o código
  aleatório **alfanumérico**; item **2.1, p. 3** passa **todos os campos CNPJ de N para C**.
  Logo o baseline versionado (`xsd/1.01`: `TSCNPJ [0-9]{14}`, `TSIdNFSe NFS[0-9]{50}`,
  `TSIdDPS DPS[0-9]{42}`) **é anterior** à mudança e rejeitaria chaves legítimas do layout novo —
  não é bug do XSD, é versão antiga. `core/ids.py` terá de suportar **dois formatos**.
  O DANFSe real (02/12/2026) ainda é layout antigo (código numérico de 9) — coerente: o pacote
  1.02 é de 08/12/2026 e as duas versões rodam **em paralelo** em produção.
- **Corpus local esgotado para vetores reais:** nenhum XML de NFS-e Nacional em
  `~/Documents`/`~/Downloads`; `~/Downloads/esquemas-xsd-v1.01-20260209.zip` = cópia do que já está
  versionado; faturas `gvtinv_*` (inclusive dentro de `43442520000167-vivofixa.zip`) só têm
  `chnfcom` municipal de 47 dígitos. **Situação mudou em 2026-12-11** com o DANFSe real acima —
  existe 1 vetor. O critério da spec "cross-check com chave de exemplo do contrato" segue inútil
  (fixture com DV placeholder) e será reescrito em T02.
- **`docs/notas-implementacao.md` §1.5** registra a fonte de terceiros (validador de chave)
  que o usuário forneceu: corrobora composição e tpInscr, **errada** em "município de incidência"
  (oficial = emitente). Hipóteses dela ainda sem fonte oficial: pesos do módulo 11,
  `ASCII − 48` p/ CNPJ alfanumérico (desde 01/07/2026), posições 41–49 mudando em produção.
- **CORREÇÃO DO QUE ESTAVA ERRADO AQUI (11/12/2026):** afirmei que "1.02" era só a versão do
  documento da NT e não havia leiaute 1.02. **Falso.** `…/documentacao-atual` lista em paralelo na
  produção: `NFSe-ESQUEMAS_XSD-v1.01` (20260209) e **`-v1.02` (20261208)**; Anexo I v1.01 (20260209)
  e **v1.02 (20261210)**; Anexo II v1.01 (20260122) e **v1.02 (20261208)**. O baseline do repo está
  **atrasado**. Ler o NT 009 v1.02 (23/10/2026) antes de confiar em resumos: ele **não** contém as
  palavras "módulo"/"verificador" — ou seja, a regra do DV não está na NT.
  "RTC" no portal = **Reforma Tributária do Consumo** (não Regras de Tecnologia da Comunicação).
- **FORA DO ESCOPO da 002:** baixar `xsd/1.02` + `ANEXO_I/II v1.02` para `docs/official/` é
  explicitamente out-of-scope na spec (§2: "atualizar docs/official/"). **Perguntar ao usuário**
  se abrimos feature de atualização de baseline — e é onde pode estar a fórmula do DV que falta.
- **T03:** hipótese RSA-SHA256 **sem confirmação textual**; evidência atual é estrutural
  (`ds:Signature` obrig. em `tiposComplexos`:9/`tiposEventos`:14; `minOccurs="0"` em :739/:72) +
  catálogo E0714/E0717/E0718. Divergência de prefixo de Id ("NFS" no XSD/manual vs "ID" no
  Anexo I !H5) impacta o `Reference URI` — ver §7 do doc.
- **T04 já tem resposta parcial:** cancelamento por substituição = **105102** (não 101102) —
  Anexo II `TIPO EVENTOS DE NFSe`!C3 + `tiposEventos_v1.01.xsd`:135. Divergência a resolver:
  choice com 16 eventos vs. enumeração `TSCodigoEventoNFSe` com 5 (`tiposSimples`:1533/:1540–1544).
- Citar sempre `docs/` locais como "local, não versionado"; PDFs/XLSX ficam em
  `~/Documents/Thorgus/NFSe/docs/` (NOTICE já referencia, não redistribuir no repo).
- Specs are self-contained: never cite local-only planning documents (they are removed after
  implementation); state facts and sources directly in the spec.
- Extração ad-hoc via `uv run python - <<'PY'` (pypdf/openpyxl) — **sem scripts permanentes**;
  official bytes in `docs/official/` stay intact (não reindexar/retocar).
