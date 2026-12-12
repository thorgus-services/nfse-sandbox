# Current State
- **Active Feature:** `specs/005-api` — Camada de API do Simulador
- **SDD Phase:** `implementation`
- **Progress:** 8/16 tasks completed (T01 + refino, T02, T03, T04, T05, T06, T07, T08)
- **Last Commit:** T08 — `data/municipios.json`, `data/servicos.json`, `data/parametrizacao.json`
  (datasets estáticos versionados) + `tests/unit/data/test_carga.py`

## Immediate Next Step
`T09 - Orquestração CQS` — `src/nfse_sandbox/core/use_cases.py` +
`tests/unit/core/test_use_cases.py`. Comandos `EmitirNfse`/`RegistrarEvento` (parse → codec →
xsd → assinatura → regras → persistir → IDs/status) e consultas `GetNfse`/`ConsultarDps`/
`ListarEventos`/`DistribuirDFe` (side-effect free, devolvem DTO). Handlers recebem
**parâmetro-objeto frozen** (`DependenciasEmissao`, `DependenciasEvento`, …) montado pelo root
(design §1.2) com ports + callables injetados (`codec`, `xsd`, `signature`, `rules`, `nfse`,
`eventos`, store) — `PLR0913` (≤3 args) e `PLR0915` (≤15 statements) são sensor, não sugestão.
A distribuição **funde** NFS-e + eventos por NSU da inscrição do emitente (`nsu > nsu_apos`,
exclusivo; `lote` → `limite`). Emissão com DPS que traz `subst` encadeia
`nfse.construir` → `signature.assinar` → `eventos.construir_pedido_substituicao` →
`eventos.construir_evento` → assinar → `xsd.validar` → persistir NFS-e + evento com NSUs
consecutivos da mesma inscrição. `tpAmb=1` (`E0006`) e o `E0042` da chave substituída têm de
cair **antes** de qualquer escrita. Fakes à mão, nunca `mock.patch` do core — o modelo são os
fakes de `tests/unit/core/test_ports.py`.

## Changes in This Cycle (T08 — datasets estáticos)
- **Três arquivos novos, ~25 KB no total, todos com envelope `{dataset, versao, publicado_em,
  fonte, notas, …}`:** procedência declarada campo a campo e as lacunas de fonte registradas
  dentro do próprio JSON (o `(file_path:line)` equivalente são as `notas`).
- **`data/municipios.json`** — 9 municípios + a localidade geral `0000000` (ÁGUAS MARÍTIMAS),
  transcritos **verbatim** de `TAB.MUN_IBGE`/`TAB.LOC.GERAL` do Anexo A v1.00 (conferido por
  script contra o `.xlsx`: 0 divergências). Códigos são texto de 7 posições (`TSCodMunIBGE`);
  a sigla da UF **não** entra porque a coluna mesclada do anexo só a preenche na primeira linha
  de cada estado.
- **`data/servicos.json`** — 11 `servicos` + 8 `grupos` + 5 `nbs` + `codigos_sem_lista`.
  `c_trib_nac` é a concatenação oficial `item|subitem|desdobro` (o anexo grava `10101` como
  inteiro; a forma do leiaute é `010101`). Os 8 códigos da exceção do `E0084`
  (`990201`…`990501`) **não existem** na `LISTA.SERV.NAC.` de 1.01 nem na
  `MUN.INCID_INFO.SERV_ISSQN` de 1.02 — só no texto de `RN DPS_NFS-e 1.02`!D209 — então entram
  com `descricao: null` e a fonte citada, sem descrição inventada. Não há mapa cTribNac↔NBS no
  corpus, então nenhuma relação é declarada; `codigo` NBS é a notação do anexo sem pontos
  (`TSCodNBS` = 9 dígitos).
- **`data/parametrizacao.json`** — 3 municípios com perfis deliberados: `3550308` caminho feliz
  (convênio aderente, 11 alíquotas — incluindo a histórica 4.50/2024 e a 0.00 do `990101` —, 3
  regimes, retenções do artigo 6º + 2 municipais, 3 benefícios), `2507507` cenário de rejeição
  (bandeiras de cadastro desligadas, prazo 1 dia, limite R$ 1.000,00) e `5300108` não aderente
  (sem prazo nem limite, sem benefício). `codigo_regime` é o dígito oficial de `TSRegEspTrib`
  (a primeira versão gravou `"05"` e o teste pegou).
- **Convenções decididas aqui e vale para T10/T14:** conteúdo interno em `snake_case`; o casing
  do contrato (`Aliquota/Incidencia`, `codigoCompleto`, o erro de grafia
  `permiteAproveitametoDeCreditos`) é reproduzido **na borda**; dinheiro/percentual como texto
  (`Decimal`), instantes como o leiaute (`…T…-03:00`, `datetime.fromisoformat`);
  `beneficios[].numero_beneficio` segue `TSNumBeneficioMunicipal` (7 IBGE + 2 tipo + 5 seq);
  `contribuintes` fica **ausente** (exigiria inscrição de terceiro real e um `TipoInscricao`
  0..4 sem semântica documentada — o campo é `nullable`).
- **`tests/unit/data/test_carga.py` (29 casos):** envelope e procedência (todo caminho `docs/…`
  citado existe no repo), invariantes de cada arquivo, integridade cruzada (município
  parametrizado ⊆ `municipios.json`, serviço referenciado ⊆ `servicos.json`), montagem do
  `ParametrizacaoMunicipal` frozen a partir do dataset (com `FrozenInstanceError`), suficiência
  dos 6 endpoints e dos cenários `E0084`/`E0120`/`E0625`/`E0822`/`E0823`, e varredura anti dado
  fiscal real (nenhuma chave, nenhum padrão `NFS\d{47}`/`\d{44,50}`, todo 14-dígitos é nBM).
- **Arquivos:** `src/nfse_sandbox/data/{municipios,servicos,parametrizacao}.json`,
  `tests/unit/data/test_carga.py`, `specs/005-api/tasks.md`.
- **Verificação:** `uv run pytest -q` → **616 passed** (era 587; +29); `ruff check src tests
  scripts` limpo; `ty check src tests scripts` limpo; `ruff format` só no arquivo novo.
  Transcrição conferida contra os `.xlsx` oficiais (0 divergências).

## Critical Context
- **`data/` não leva `.py`:** o layout canônico trata o diretório como datasets estáticos e
  `tests/unit/core/test_import_boundary.py::test_nenhum_modulo_fora_da_whitelist` reprova
  qualquer módulo novo lá. O carregador é trabalho do composition root (T15), resolvendo o
  recurso com `importlib.resources.files("nfse_sandbox").joinpath("data", …)` — nada de caminho
  relativo a CWD nem de leitura de disco dentro de `core/`.
- **Mapeamento dataset → `ParametrizacaoMunicipal` (T09 usa isto, o teste de carga já valida):**
  `convenio_aderente_ambiente_nacional = convenio["aderente_ambiente_nacional"] == 1`,
  `estabelecimento_no_municipio`/`informacoes_complementares_no_cnc` de `cenarios_de_regra`,
  `tipos_beneficio = {numero_beneficio: str(tipo_beneficio)}`,
  `prazo_cancelamento = timedelta(days=…)`, `limite_valor_cancelamento = Decimal(…)` — `null`
  em prazo/limite **significa regra inofensiva**, não zero.
- **`nBM` oficial × fixture antigo:** os 14 dígitos do dataset são a forma de `TSNumBeneficioMunicipal`,
  mas `tests/unit/core/test_rules.py:64` usa o literal `"BM35503080400001"` (16 posições), que o
  XSD rejeita — aquilo é projeção pura, nunca validada. T09/T12 montam DPS que **passam** por
  `xsd.validar`, então têm de usar o valor do dataset.
- **Descrição do `xTribNac` para os códigos sem lista:** `nfse.InfosEmissao` exige
  `descricao_tributacao_nacional`, mas os 8 códigos da exceção do `E0084` têm `descricao: null`
  no dataset (não existe descrição oficial). Fallback sugerido — e só — é a descrição do grupo
  (`grupos["99"]` = "Serviços sem a incidência de ISSQN e ICMS"), que é texto do Anexo B; forjar
  descrição por código é inventar regra.
- **`codigoMunicipio` é inteiro no contrato e texto no dataset:** a borda tem de normalizar com
  `zfill(7)` antes de procurar (o `0000000` de `localidades_gerais` perde o zeros se virar int).
  `0000000` **não** é parametrizável de propósito — é local de prestação, não município emissor.
- **Casos 404 já garantidos pelo dataset (T14):** `3304557`/`2927408`/… cadastrados sem
  parametrização alguma; `2507507` com `regimes_especiais: []` e `retencoes.municipais: []`;
  `5300108` com `beneficios: []`; e a competência fora de vigência (ex.: `2027-01-01`, ou
  `2024-06-01` onde só há alíquota a partir de 2025-01-01). Alíquota vigente ≠ histórico: em
  `3550308`/`010101` há exatamente uma aberta e uma fechada em 2024.
- **NSU do evento é da inscrição do EMITENTE, não do `CNPJAutor`** (T07): no `105102` autorado o
  `CNPJAutor` é o CNPJ do município — o `proximo_nsu(inscricao_do_emitente)` tem de aparecer em
  `numero_dfse` **e** em `RegistroEvento.nsu` com o mesmo valor.
- **`num_seq_evento` nasce no store, não no builder:** T09 calcula o próximo por
  (chave, tipo) (`EventoQueryPort.por_tipo_seq`/`por_nfse`) e converte `IntegrityError`
  (`UNIQUE (chave_ref, codigo_evento, num_seq_evento)`) em exceção própria.
- **A lacuna do DV alcança a substituição:** `chSubstda` com resto 0/1/10 do módulo 11 levanta
  `LacunaDvNaoDocumentada` (sem código → 500) em vez de `E0042`; T12 precisa mapear isso
  conscientemente. O builder de evento não confere o DV de `chNFSe`/`chSubstituta` — quem
  resolve a NFS-e do evento é o use case (`E1831`, `E1263`).
- **Terceiro `ConfigXmlDsig`** (`dataclasses.replace` sobre `CONFIG_DSIG_DPS` com
  `caminho_emitente=("infEvento","pedRegEvento","infPedReg","CNPJAutor")`) para assinar evento;
  `config.py` hoje só expõe `CONFIG_DSIG_DPS`.
- **`consultar_evento` (T12) aceita `tipoEvento` do contrato que não estão no `choice`**
  (`467201`, `907201`): nada é armazenado sob eles → 404, não "não suportado".
- **Emissão/evento 1.02 fora de escopo:** `LeiauteEventoNaoSuportado`/`LeiauteEmissaoNaoSuportado`
  não têm `codigo`; a borda devolve a mensagem descritiva (422/400, design §1.9).
- **Sensor lê o índice:** `tasks.md`/`progress.md` precisam estar `git add`-ed antes do
  `check --stage=pre-commit`.

## Task Order
1. ~~`errors.py` (catálogo/tradutor)~~ ✅ T01 (+ refino: textos oficiais, tabela explícita,
   `resposta_sem_codigo`)
2. ~~`config.py` (Settings)~~ ✅ T02 (+ `exigir_recursos`, `CONFIG_DSIG_DPS`)
3. ~~`core/ports.py` + `core/store.py` (NSU por inscrição + `num_seq_evento`)~~ ✅ T03
4. ~~`core/codec.py` (`codificar`)~~ ✅ T04
5. ~~`core/rules.py` (regras E####)~~ ✅ T05
6. ~~`core/nfse.py` (builder NFS-e)~~ ✅ T06
7. ~~`core/eventos.py` (builder eventos)~~ ✅ T07
8. ~~`data/*.json` (datasets estáticos)~~ ✅ T08 (+ `tests/unit/data/test_carga.py`)
9. `core/use_cases.py` (orquestração CQS) ← **próximo (T09)**
10. `api/models.py` (pydantic)
11. `api/deps.py` (ator do certificado)
12. `api/sefin.py` (router Sefin)
13. `api/adn.py` (router ADN)
14. `api/parametrizacao.py` (router read-only)
15. `app.py` + `__main__.py` (composition root + CLI)
16. Boundary de importação + verificação final
