# Current State
- **Active Feature:** `specs/005-api` — Camada de API do Simulador
- **SDD Phase:** `implementation`
- **Progress:** 5/16 tasks completed (T01 + refino, T02, T03, T04, T05)
- **Last Commit:** T05 — `core/rules.py` com as 17 regras `E####` do fluxo do contribuinte

## Immediate Next Step
`T06 - Builder da NFS-e` — `src/nfse_sandbox/core/nfse.py`
(`construir_nfse(dps_xml, versao, chave, infos) -> str`, stdlib puro: monta `NFSe` com `infNFSe`
+ DPS embutida, reusa `ids.Chave.build` com DV válido, **não assina**; preserva `@versao` literal
`1.00`/`1.01` e levanta `LeiauteEmissaoNaoSuportado` para `1.02`). Ao montar `infNFSe/valores`,
chame `rules.conferir_proporcao_issqn_do_documento` no use case (T09) — o trio do E1289 mora no
`infNFSe`, não na DPS. Teste: `tests/unit/core/test_nfse.py`.

## Changes in This Cycle (T05 — regras `E####` determinísticas)
- **`core/rules.py` (novo, stdlib puro):** duas portas de entrada — `validar_emissao(dps_xml,
  CenarioEmissao)` e `validar_evento(pedido_xml, Ator, CenarioEvento)` — mais as projeções públicas
  `fatos_da_dps`/`fatos_do_pedido_evento` (o use case precisa dos fatos para consultar a existência
  do conjunto antes de montar o cenário) e `conferir_proporcao_issqn_do_documento(xml)`.
- **Ordem determinística de verificação** (mesma entrada ⇒ mesmo código): ambiente/datas →
  emitente → identificação → cadastro → tributação → unicidade; no evento: existência → autor →
  prazo → valor. Pina em teste (`test_ordem_de_verificacao_rejeita_primeiro_o_ambiente`).
- **17 exceções específicas**, todas subclasses de `RejeicaoDeRegra(ValueError)` com `codigo`
  de classe: E0004 E0006 E0008 E0014 E0015 E0084 E0112 E0120 E0121 E0128 E0625 E1289 E9996
  (emissão) + E0812 E0822 E0823 E1831 (evento). Um teste introspecta o módulo e exige que
  o conjunto de códigos seja exatamente esse e que todos estejam em `errors.CODIGOS_CONTRATO`.
- **Nada é capturado:** XML malformado propaga `ElementTree.ParseError` (testado); campo
  obrigatório ausente ou `@versao` desconhecida levanta `DocumentoInconsistente`, que **não tem**
  `codigo` → cai em 500/`E999` na borda, sem código forjado.
- **Entradas frozen:** `Ator`, `ParametrizacaoMunicipal` (cópia defensiva de `tipos_beneficio` via
  `MappingProxyType`), `CenarioEmissao`, `CenarioEvento`, `ValoresIssqn` (com o método
  `conferir_proporcao()` — mantém as funções ≤3 args sob `PLR0913`).
- **E0004 implementado como concatenação real** (Anexo I 1.02!D156):
  `DPS` + Cód.Mun.Emi.(7) + Tp.Inscr.(1, derivado de CNPJ/CPF) + Inscrição(14, CPF com zeros à
  esquerda) + Série(5) + Núm.DPS(15); a forma fica em `ids.IdDps.parse` (também `E0004`), com o
  leiaute escolhido por `@versao` (`1.00`/`1.01` → V1_01, `1.02` → V1_02). O emitente vem do grupo
  apontado por `tpEmit` (prest/toma/interm), então a correspondência tpInscr×inscrição cai
  de dentro da própria conferência.
- **E0812 só compara a base de 8 posições do CNPJ** (Anexo II!D27 "Verificar apenas o CNPJ base");
  matriz×filial passa. Com `CPFAutor` exige igualdade exata (extensão documentada no docstring).
- **Cenários configuráveis** (`E0084`/`E0120`/`E0822`/`E0823`) leem `ParametrizacaoMunicipal`
  já carregada; `E0084` ainda aplica a exceção oficial de MEI/ME-EPP com `cTribNac` em
  {990201, 990301, 990302, 990303, 990304, 990305, 990401, 990501}.
- **`core/rules.py` entrou em `_MODULOS_PUROS`** de `tests/unit/core/test_import_boundary.py`
  (só `xml.etree`/`decimal`/`datetime`; sem I/O, sem lxml/signxml/sqlite3/pydantic).
- **Arquivos:** `src/nfse_sandbox/core/rules.py`, `tests/unit/core/test_rules.py` (84 casos),
  `tests/unit/core/test_import_boundary.py`, `specs/005-api/tasks.md`.
- **Verificação:** `uv run pytest -q` → **373 passed** (era 289; +84); `ruff check src tests
  scripts` limpo; `ty check src tests scripts` limpo; `ruff format --check` limpo nos 2 arquivos
  novos. `test_import_boundary.py` foi só acrescido de uma linha — o ruído de formato pré-existente
  dele (linha 181) foi deixado de propósito para manter o escopo.

## Critical Context
- **O trio do E1289 (`vBC`/`pAliqAplic`/`vISSQN`) NÃO existe na DPS.** Em 1.01 e 1.02 ele vive em
  `TCValoresNFSe` (`infNFSe/valores`); o `valores` da DPS é `TCInfoValores` (vServ, descontos,
  `trib/tribMun/pAliq`). Por isso `validar_emissao` só avalia E1289 quando o documento carrega o
  trio (no-op na DPS real) e **T06/T09 precisam chamar
  `rules.conferir_proporcao_issqn_do_documento(nfse_xml)`** sobre a NFS-e gerada antes de
  persistir. Não assuma que a emissão cobre esse código sozinha.
- **Leituras de simulação registradas no docstring do módulo** (a fonte nomeia a regra sem fixar o
  parâmetro): E0822 ancora em `infNFSe/dhProc` + `agora`; E0823 lê `infNFSe/valores/vLiq` como
  "valor da NFS-e"; E1289 arredonda meio para cima em 2 casas; E0625 usa o convênio do município
  **emissor** como o de incidência; E0812 com CPF exige igualdade exata. Se algum for contestado,
  o ponto de mudança está só em `rules.py`.
- **`TSData` é `AAAA-MM-DD`** (pattern em `tiposSimples_v1.01.xsd:131`) — a documentação do grupo
  `dCompet` em `TCInfDPS` escreve "AAAAMMDD" e está errada. `date.fromisoformat` é o parser.
- **`regApTribSN`, não `regApTribISSQN`:** a mensagem oficial do E0625 (Anexo I 1.02!I573) cita
  `regApTribISSQN`, mas o elemento nos dois pacotes XSD é `prest/regTrib/regApTribSN` — a coluna D
  da mesma linha já usa `regApTribSN`. O código lê o elemento que existe.
- **`_texto` aparado nas bordas preserva espaços internos** (conteúdo de `xNome`); os campos
  numéricos não têm espaço interno porque o XSD os restringe. Não volte a colapsar whitespace.
- **E0014 é decisão do chamador:** `rules` recebe `conjunto_ja_emitido: bool`; o use case (T09)
  resolve a existência no `(município, emitente, série, número)` da DPS via `NfseQueryPort`. Os
  códigos ADN `E2241`/`E2243`/`E2245` também **não** estão nesta task — ficam em `use_cases.py`
  (T09), com `CnpjBase`/procuração.
- **`codificar` continua a única saída de payload comprimido** (T04): T09 gera
  `nfseXmlGZipB64`/`eventoXmlGZipB64` e T13 o `ArquivoXml` do lote ADN.
- **`nsu` por inscrição** (T03): todo escritor aloca via `NsuCommandPort.proximo_nsu(inscricao)`
  do emitente; **`nSeqEvento` é sequencial por (chave, tipo)** e tem de ser calculado, não fixado.
- **NSU exclusivo na ADN:** `/DFe/{NSU}` traz documentos com `nsu > nsu_apos`; o booleano `lote`
  é o que vira `limite`.
- **Os fakes de `tests/unit/core/test_ports.py` são o modelo de T09** — escritos à mão, nunca
  `mock.patch`.
- **Formatação do repositório:** o HEAD continua **não** `ruff format`-clean (arquivos da 004/005);
  os sensores rodam só `ruff check`. Varredura completa é `chore` à parte.
- **Sensor lê o índice:** `tasks.md`/`progress.md` precisam estar `git add`-ed antes do
  `check --stage=pre-commit`.

## Task Order
1. ~~`errors.py` (catálogo/tradutor)~~ ✅ T01 (+ refino: textos oficiais, tabela explícita,
   `resposta_sem_codigo`)
2. ~~`config.py` (Settings)~~ ✅ T02 (+ `exigir_recursos`, `CONFIG_DSIG_DPS`)
3. ~~`core/ports.py` + `core/store.py` (NSU por inscrição + `num_seq_evento`)~~ ✅ T03
4. ~~`core/codec.py` (`codificar`)~~ ✅ T04
5. ~~`core/rules.py` (regras E####)~~ ✅ T05
6. `core/nfse.py` (builder NFS-e) ← **próximo (T06)**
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
