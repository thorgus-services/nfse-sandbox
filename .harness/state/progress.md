# Current State: Atualização de baseline 1.02
- **Active Feature:** specs/003-atualizacao-baseline-102
- **SDD Phase:** Specify (spec.md criado, aguardando revisão humana)
- **Progress:** 0/… tasks (ainda sem tasks.md). Feature anterior `002-extracao-regras` **pausada em 1/5**
- **Last Commit:** docs(regras): NT 009 v1.02 muda formação do id e expõe baseline atrasado [T01]
- **Sensor Status:** pre-commit verde

## Immediate Next Step
- Revisar `specs/003-atualizacao-baseline-102/spec.md` e entrar com **`plan`** (ou `design`, se
  quisermos modelar antes a decisão de suporte a dois formatos de chave). Ao terminar a 003,
  `active.json` volta para `specs/002-extracao-regras` e a 002 retoma pela **T02 (DV da chave)**.

## Critical Context (Do Not Forget)
- **SIGILO (instrução do usuário, 2026-12-11):** nunca escrever no repositório dados de crítico
  real (chave de 50 dígitos, CNPJs, nº da NFS-e, municípios/datas do documento). Transcrições ficam
  em `~/Documents/Thorgus/NFSe/vetores/chave-danfse-2026-12-11.md`; a NT baixada fica em
  `~/Documents/Thorgus/NFSe/docs/NotasTecnicas/nt-009-se-cgnfse-v1-02-20261023.pdf`. Ambos **fora do
  repo**. Verificação de ausência em blob: `git cat-file --batch-all-objects --batch | grep -c <valor>`.
- **Por que a 003 existe:** o portal mantém **1.01 e 1.02 em paralelo na produção**
  (`esquemas-xsd-v1.02-20261208.zip`, `anexo_i-...-v1-02-20261210.xlsx`,
  `anexo-ii-...-v1.02-20261208.xlsx` — URLs na spec). O repo só tem 1.01/1.00. A NT 009 v1.02
  (23/10/2026) **não contém** as palavras "módulo"/"verificador" em 25 páginas, logo a fórmula do
  DV não está nela; o candidato é o Anexo I v1.02.
- **Norma já confirmada (item 2.17, p. 23):** novo id = `"NFS" + Cód.Mun.(7) + Amb.Ger.(1) +
  Tp.Inscr.(1) + Inscr.(14) + nNFSe(13) + AnoMes(4) + Série da DPS(5) + Cód. Aleat.(4) + DV(1)`,
  com código aleatório **alfanumérico**; item 2.1 (p. 3) muda **todos os campos CNPJ de N para C**.
  Consequência: `core/ids.py` provavelmente precisa de **dois formatos**; os patterns atuais
  (`NFS[0-9]{50}`, `TSCNPJ [0-9]{14}`, contrato `^[0-9]{50}$` / `^DPS[0-9]{42}$`) são de leiaute
  antigo, não bug.
- **DV (estado da 002/T02):** composição e ordem dos campos **comprovadas** por DANFSe real
  (campo a campo contra o impresso). Algoritmo observado: pesos **2..9 cíclicos começando no último
  dígito**, `DV = 11 − (soma % 11)` → confere (resto 2 → DV 9). **Casos-limite em aberto:**
  resto 0/1 (→ DV 0?) e resto 10 (→ DV 1 ou 0?). Manter como regra condicionada; não chutar.
- **Validar DV é obrigatório** (não opcional): Anexo I `RN DPS_NFS-e`!D7 → **E1263**, !D170
  ("Verificar DV da chave … substituída") → **E0042**.
- **Críticos inválidos — não usar como prova:** chave de blog (`3106200…`) tem CNPJ embutido
  inválido e DV que nenhum esquema reproduz; a segunda tem 49 posições; e os exemplos do **nosso
  contrato** (`Contrato:74`, `:405`) têm DV placeholder (o algoritmo exige 7, está 0) — §7.2 do doc.
- **T03 (assinatura):** hipótese RSA-SHA256 **sem confirmação textual**; só evidência estrutural
  (`ds:Signature` obrigatório em `tiposComplexos`:9/`tiposEventos`:14; `minOccurs="0"` em :739/:72) +
  catálogo E0714/E0717/E0718. Divergência de prefixo do Id: XSD/manual dizem `NFS`, Anexo I
  `LEIAUTE DPS_NFS-e `!H5 diz `ID` — afeta o `Reference URI`.
- **T04 (eventos) já tem resposta parcial:** cancelamento por substituição = **105102** (não
  101102) — Anexo II `TIPO EVENTOS DE NFSe`!C3 + `tiposEventos_v1.01.xsd`:135. Divergência:
  choice com 16 eventos vs. enumeração `TSCodigoEventoNFSe` com 5 (`tiposSimples`:1533/:1540–1544);
  `e907202` existia em 1.00 e sumiu em 1.01.
- **Fontes locais esgotadas (não refazer a varredura):** 6 manuais PDF são guias de API de 3–8 p.
  e não trazem algoritmo algum; as 5 planilhas v1.01 não têm "verificador"/"peso"/"módulo 11"/
  "SHA-256"/"c14n"; `~/Downloads` (72 PDFs + arquivos dentro de zips) só tem chaves municipais de
  47 dígitos. Os swaggers oficiais não têm nenhuma chave de 50 posições.
- `docs/notas-implementacao.md` é o artefato da 002: §1 inventário (+§1.5 fontes externas),
  §2 mapa, §3–§6 a preencher (T02–T05), §7 achados (7.1 crítico real, 7.2 defeito do contrato,
  7.3 mudança normativa da NT 009).
- Specs são autocontidas: nunca citar `PLANO.md` (documento local, será removido) nem números de
  fase dele; estado de fato e fonte diretamente no texto.
- Extração ad-hoc via `uv run python - <<'PY'` (pypdf/openpyxl) — **sem scripts permanentes**;
  bytes de `docs/official/` ficam intactos (`-text` no `.gitattributes`; conferir com `cmp`, não só
  com `diff` na working tree — `core.autocrlf=input` global normaliza CRLF silenciosamente).
