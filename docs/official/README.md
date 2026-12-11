# Material oficial — docs/official/

> ⚠️ Os arquivos deste diretório **NÃO são cobertos pela licença MIT** do repositório
> (ver [LICENSE](../../LICENSE) e [NOTICE](../../NOTICE)). São material do governo
> brasileiro, redistribuído apenas como referência técnica para desenvolvimento de
> integrações. Consulte os termos originais em <https://www.gov.br/nfse/pt-br/biblioteca/documentacao-tecnica>.

## Procedência

| Conteúdo | Origem | Versão / data |
|---|---|---|
| `swagger/` (5 JSONs) | Swaggers oficiais da produção restrita: Sefin Nacional, ADN Contribuinte, ADN Parâmetros Municipais, ADN Município, ADN Recepção | Exemplos datados de 30/11/2026 |
| `xsd/1.00/` (10 XSDs) | Pacote de esquemas oficial, versão 1.00 | anterior à NT 009 |
| `xsd/1.01/` (10 XSDs) | Pacote de esquemas oficial, versão 1.01 (NT 009, 20/10/2026) | fevereiro/2026 |
| `xsd/1.02/` (10 XSDs) | Pacote de esquemas oficial, versão 1.02 — `esquemas-xsd-v1.02-20261208.zip` | v1.02, 20261208 |
| `anexos-layout/` (Anexo I–V) | `documentacao-atual` — pacote AnexosLayout | v1.00 (III/IV/V), v1.01 (I/II), v1.02 (I/II) |
| `anexos-dominio/` (A/B/C) | `documentacao-atual` — pacote AnexosDomínio | A v1.00, B/C v1.01 |
| `manuais/` (6 PDFs) | `documentacao-tecnica` — manuais-e-anexos | out/2025 a nov/2026 |
| `notas-tecnicas/` (NT 009) | `documentacao-tecnica` — notas-tecnicas | v1.02, 23/10/2026 |

- Fonte pública: <https://www.gov.br/nfse/pt-br/biblioteca/documentacao-tecnica>
- Anexos, manuais e nota técnica passaram a ser **distribuídos** neste repositório (2026-12-11) —
  antes eram apenas citados pelo caminho local do ambiente de desenvolvimento. Ver [NOTICE](../../NOTICE)
  para o enquadramento de licença.
- Os arquivos foram copiados **com bytes intactos** (verificação em nível de blob,
  `git show :<path> | cmp - <origem>`):
  - `xsd/1.02/`: 10 XSDs conferidos contra o zip extraído em 2026-12-11, sem diferenças.
  - `anexos-layout/`, `anexos-dominio/`, `manuais/`, `notas-tecnicas/`: 17 arquivos conferidos
    em 2026-12-11 contra as cópias baixadas do portal, sem diferenças.
- `adn-municipio.json` e `adn-recepcao.json` estão fora do escopo do simulador (ver contrato), mantidos apenas como referência.

## Diff estrutural v1.01 → v1.02

Verificado em 2026-12-11 por `diff -u` entre os pacotes (os arquivos 1.02 usam o sufixo
`*_v1.02.xsd`). O 1.02 reindentou `tiposComplexos` (espaços → tabs), então a comparação de
conteúdo foi feita com a indentação normalizada; os números de linha abaixo são dos arquivos
deste repositório. Os 5 schemas top-level de 1.02 compilam integralmente com libxml2 (`lxml`).

**Padrões de identificadores e tipos básicos** (`tiposSimples_v1.01.xsd` → `tiposSimples_v1.02.xsd`):

- **`TVerNFSe`** (atributo `versao` de NFS-e/DPS/evento/pedRegEvento): `1\.00|1\.01` (L10) →
  `1\.02` (L10). O pacote 1.02 só aceita `versao="1.02"`.
- **`TSIdNFSe`**: `NFS[0-9]{50}` (L41) → `NFS[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9]`
  (L45). Formação em 53 posições: 9 numéricas (Cód.Mun 7 + Amb.Ger 1 + Tipo de Inscrição
  Federal 1), 14 alfanuméricas (Inscrição Federal), 22 numéricas (No.NFS-e 13 + AnoMes 4 +
  Série DPS 5), 4 alfanuméricas (código aleatório) e 1 numérica (DV). O `Cód.Num.(9)` do
  layout antigo deixou de existir. O `xs:appinfo` do tipo afirma que o DV continua módulo 11
  e que caracteres alfanuméricos são tratados por representação numérica, mas **não define a
  fórmula** (nem aqui, nem na NT 009 v1.02).
- **`TSIdDPS`**: `DPS[0-9]{42}` (L54) → `DPS[0-9]{7}(1[0-9]{14}|2[0-9A-Z]{14})[0-9]{20}`
  (L58). O grupo de 15 posições distingue Tipo de Inscrição Federal 1 (CPF, 14 dígitos) e
  2 (CNPJ, 14 alfanuméricos).
- **`TSChaveNFSe`** (50 posições, sem prefixo): `[0-9]{50}` (L206) →
  `[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9]` (L210) — mesma formação de `TSIdNFSe`
  sem o literal `NFS`.
- **`TSChaveNFe`**: `[0-9]{44}` (L216) → `[0-9]{6}([0-9A-Z]{14})[0-9]{24}` (L220) — a chave
  da NF-e também admite CNPJ alfanumérico (posições 7–20).
- **`TSCNPJ`**: `[0-9]{14}` (L364) → `[0-9A-Z]{14}` (L368). **`TSCPF` permanece**
  `[0-9]{11}` (1.01 L374 / 1.02 L378) e **`TSCAEPF` permanece** `[0-9]{14}` (1.02 L388).
  Confere NT 009 v1.02 item 2.1 (CNPJ tipo C; CPF segue numérico).
- **`TSIdEvento`**: `EVT[0-9]{59}` (L1530) →
  `EVT[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9]{10}` (L1579) — chave (50) + tipo de
  evento (6) + nPedRegEvento (3), totalizando as 62 posições do `maxLength`.
- **`TSIdPedRegEvt`**: `PRE[0-9]{56}` (L1518) →
  `PRE[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9][0-9]{6}` (L1567).
- **`TSIdNumEvento`**: `[0-9]{59}` (L1555) →
  `[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9]{7}` (L1604) — chave (50) + tipo de evento (6) = 56 posições; o 1.02 eliminou as 3 posições de `nPedRegEvento` que o 1.01 trazia (59) e que `TSIdEvento` ainda preserva (tail `[0-9]{10}`).
- **`TSSerieDPS`**: `^0{0,4}\d{1,5}$` (L161) → `[0-9]{1,4}|[0-8][0-9]{4}` (L165). O defeito
  dos âncoras literais foi **corrigido na origem** (ver "Patch documentado").

**Enumeração de eventos:**

- **`TSCodigoEventoNFSe`** é idêntico nos dois pacotes, com **5 valores**: `e101101`,
  `e105102`, `e105104`, `e105105`, `e305101` (1.01 L1533 / 1.02 L1582).
- O `xs:choice` de eventos em `tiposEventos` tem **16 elementos** iguais nos dois pacotes:
  `e101101`, `e101103`, `e105102`, `e105104`, `e105105`, `e202201`, `e202205`, `e203202`,
  `e203206`, `e204203`, `e204207`, `e205204`, `e205208`, `e305101`, `e305102`, `e305103`
  (`tiposEventos_v1.01.xsd:129-212`, `tiposEventos_v1.02.xsd:134-217`).
- A divergência 5 × 16 **não foi corrigida em 1.02**; os códigos aceitos continuam definidos
  pelo `choice` do schema do evento, não pela enumeração do tipo simples.

**Posição de `ds:Signature`** — inalterada nos quatro tipos (sempre o último elemento de
`xs:sequence`):

- `TCNFSe`: obrigatório (`tiposComplexos_v1.01.xsd:6-12` / `_v1.02.xsd:6-12`, assinatura na L9).
- `TCDPS`: `minOccurs="0"` (1.01 L736-742 / 1.02 L775-781, assinatura na L739/L778).
- `TCEvento`: obrigatório (`tiposEventos_v1.01.xsd:11-17` / `_v1.02.xsd:11-17`, assinatura na L14).
- `TCPedRegEvt`: `minOccurs="0"` (1.01 L69-75 / 1.02 L74-80, assinatura na L72/L77).

**`xmldsig-core-schema.xsd`**: o único diff textual é a remoção do `<!DOCTYPE schema PUBLIC
"-//W3C//DTD XMLSchema 200102//EN" ...>` (linhas 2–10 do arquivo 1.01); o restante é
idêntico (`diff -u` = 1 hunk — 9 linhas removidas, 1 adicionada). Tamanho 10.610 → 10.312 bytes.

**Outras mudanças estruturais** (registradas para a decisão de baseline; não alteram os
itens acima):

- `tiposComplexos`: `verCalcIBSCBS` opcional (L82) e `emitRepres`/`TCEmitRepres` (L137/L233)
  em `TCInfNFSe`; `finNFSe` obrigatório em `TCInfDPS` (L830); `nFatura`, `vFatura` e
  `nContCambio` no grupo de comércio exterior; `nDUIMP`/`nDUE` substituem `nDI`/`nRE` e os
  tipos `TSNumDocImport`/`TSNumRegExport` deixam de existir (1.01 L775/L784 →
  `TSNumDUIMP` L781 / `TSNumDUE` L790); `cMun` opcional no grupo de atividade de evento
  (L1708); `emitRepres` opcional em `TCInfEvento` (`tiposEventos_v1.02.xsd:59`).
- Dedução/redução passa a "ajuste de base de cálculo": `TCInfoDedRed` → `TCInfoAjusteBC`
  (1.01 L1692 / 1.02 L1918), `TCListaDocDedRed` → `TCListaDocAjusteBC` (L1720/L1951),
  `TCDocDedRed` → `TCDocAjusteBC` (L1732/L1963), `TSIdeDedRed` (1.01 L917) →
  `TSRTCTpAjusteBC` (1.02 L944); `TSRTCTpReeRepRes` foi removido.
- Novos tipos IBS/CBS de locação de imóveis e condomínios: `TCEnderImovel` (L1292),
  `TCRTCLocacaoImovel` (L1322), `TCRTCUnidadesImobiliarias` (L1352),
  `TCRTCValoresBCImoveis` (L1387), `TCRTCInfoBensMoveis` (L2587),
  `TCRTCInfoCondominios` (L2607), `TCRTCCobrancaCondominio` (L2635),
  `TCRTCDetCobrancaCondominio` (L2677), `TCRTCDescontoCondominio` (L2712),
  `TCRTCInfoTribIBSCBS` (L2753); `TCRTCInfoTributosIBSCBS` foi renomeado.
- `tiposSimples`: novos `TSAjusteBCLocImoveis`, `TSDec15V2Neg`, `TSNCM`, `TSNumContCambio`,
  `TSNumDUIMP`, `TSNumDUE`, `TSNumFatura`, `TSRTCTpAjusteBC`, `TSRTCTpCobranca`,
  `TSRTCTpDesconto` e `TSRTCTpDetCobranca`; os tipos de descrição ganharam o pattern
  "não em branco" `[\s\S]*[^\s][\s\S]*`; o pattern de `TSDateTimeUTC` foi corrigido
  (`[0-1,3-9]` → `[13-9]`, `[\-,\+]` → `[-+]`); as descrições de `TSCodigoEventoNFSe` e
  `TSIdEvento` foram apenas reindentadas.

## Patch documentado (aplicado somente em memória)

- **Defeito no pacote 1.01:** `xsd/1.01/tiposSimples_v1.01.xsd`, linha 161 — simpleType
  `TSSerieDPS` com pattern `^0{0,4}\d{1,5}$`. Em regex XSD, `^` e `$` são **literais**,
  tornando o pattern impossível de casar (toda série seria rejeitada).
- **Correção em runtime (1.01):** no carregamento (`core/xsd.py`, fase 3), substituir em
  memória por `0{0,4}\d{1,5}`. Os arquivos em disco permanecem intactos.
- **Pacote 1.02:** corrigido na origem — pattern `[0-9]{1,4}|[0-8][0-9]{4}`
  (`tiposSimples_v1.02.xsd:165`), sem âncoras. Comportamento verificado com libxml2:
  aceita de 1 a 4 dígitos e 5 dígitos iniciados por 0–8; rejeita `90000`, `91234`,
  `123456` e `000001`. Nenhum patch é necessário para 1.02.
- Nenhum outro pattern com `^`/`$` literais existe em 1.02 (`grep` nos 10 XSDs), e os 5
  schemas top-level compilam com libxml2 — não há outro defeito de pattern conhecido.
- Registrado também no [NOTICE](../../NOTICE).

## Regras de uso

1. Nunca editar os arquivos deste diretório — correções são sempre em memória, documentadas aqui.
2. Atualizações de versão oficial entram como novos diretórios (`xsd/1.02/`), preservando o histórico.
3. O contrato do simulador (`docs/nfse-nacional-simulador.openapi.yaml`) é a fonte de verdade
   do comportamento; os swaggers/XSDs aqui são a referência oficial conferida operação a operação.