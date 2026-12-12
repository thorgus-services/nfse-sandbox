# Task Plan: Emissão de NFS-e no leiaute 1.02

- **Spec:** `./spec.md`
- **Design:** `./design.md`

## Tasks
- [x] **T01:** Composição 1.02 da chave — `Operacao` e `_corpo_da_chave` version-aware
  - **Files:** `src/nfse_sandbox/core/use_cases.py`, `src/nfse_sandbox/app.py`, `tests/unit/core/test_use_cases.py`
  - **Acceptance:**
    - `Operacao` ganha o callable obrigatório `codigo_aleatorio_da_chave: Callable[[], str]` (as 4
      posições do `Cód.Aleat.` 1.02). Adicionar constantes `_LARGURA_SERIE = 5` e
      `_LARGURA_CODIGO_ALEATORIO = 4`; validar o código no uso como 4 posições `[0-9A-Z]`
      (helper próprio, não `_exigir_digitos`).
    - `_corpo_da_chave` passa a escolher o tail pela versão (`operacao.leiaute_de(fatos.versao)`):
      - leiaute **1.02** → prefixo = `municipio(7)+amb(1)+tpInscr(1)+inscricao(14)+nNFSe(13)+anomes(4)+serie.zfill(5)`,
        e o tail vira o loop de `codigo_aleatorio_da_chave()` capturando **somente**
        `LacunaDvNaoDocumentada` (mesmo limite `_TENTATIVAS_CODIGO_NUMERICO`);
      - leiaute **1.01/1.00** → caminho atual com `codigo_numerico_da_chave()` inalterado.
    - `LacunaMapeamentoAlfanumerico` **propaga** (nunca capturada): corpo com letras (CNPJ tipo C
      alfanumérico) não forja DV.
    - `app.py`: novo `_gerador_de_codigos_aleatorios()` (numérico, 4 posições, mesmíssimo padrão de
      `_gerador_de_codigos` com `count()`/módulo) ligado a `codigo_aleatorio_da_chave=` em
      `_operacao`; `_gerador_de_codigos()` (9 posições) permanece para o caminho 1.01.
    - Testes: atualizar os helpers/`_operacao` de `test_use_cases.py` para fornecer o novo callable;
      teste direto de `_corpo_da_chave` 1.02 igual à concatenação esperada (`serie` 5 + código 4);
      teste de corpo 1.02 com CNPJ alfanumérico → `LacunaMapeamentoAlfanumerico`; teste de
      `Operacao` recusando callable que devolve tamanho/forma inválida.
    - **Não abre o gate:** `exigir_leiaute_de_emissao` continua rejeitando `"1.02"` nesta task (abre
      na T02); o ramo 1.02 de `_corpo_da_chave` é exercitado por chamada direta.

- [ ] **T02:** Builder da NFS-e 1.02 — gate, sequência de `infNFSe` e `valores`
  - **Files:** `src/nfse_sandbox/core/nfse.py`, `tests/unit/core/test_nfse.py`, `tests/unit/core/test_use_cases.py`
  - **Acceptance:**
    - Abrir o gate: `_VERSOES_DE_EMISSAO = frozenset({"1.00", "1.01", "1.02"})`; `construir_nfse`
      seleciona o `Leiaute` da chave pela versão (`1.00/1.01 → V1_01`, `1.02 → V1_02`);
      substituir a constante `_LEIAUTE_DE_EMISSAO` por `_LEIAUTE_DE_EMISSAO_POR_VERSAO`.
      `LeiauteEmissaoNaoSuportado` passa a disparar **só** para versão desconhecida (nunca mais
      `"1.02"`); atualizar a docstring da exceção.
    - Nova dataclass frozen `EmitenteRepresentante` (`ind_representacao` ∈ `{"1","2","3"}`;
      exatamente um entre `cnpj` (`[0-9A-Z]{14}`) e `cpf` (`[0-9]{11}`)). `InfosEmissao` ganha
      `ver_calc_ibscbs: str | None = None` e `emitente_representante: EmitenteRepresentante | None = None`
      (com validação).
    - Sequência 1.02 de `TCInfNFSe`: `_cabecalho` emite `verCalcIBSCBS` logo após `ambGer` (só
      quando `infos.ver_calc_ibscbs` presente); `construir_nfse` emite o grupo `emitRepres` entre
      `_grupo_emitente` e `_grupo_valores` (só quando `infos.emitente_representante` presente).
    - `_grupo_valores` vira version-aware (recebe a versão de `construir_nfse`): leiaute **1.02**
      troca `_deducao` (`valores/vDedRed`) por `_ajuste_issqn` (`valores/vAjusteBC` =
      `vAjusteBCISSQN` direto, `pAjusteBCISSQN` % sobre `vServ`, ou soma de
      `documentos/docAjusteBC/vAjusteAplic`) e emite **`vCalcAjusteBCISSQN`** no lugar de
      `vCalcDR`; leiaute **1.01/1.00** continua com `vCalcDR`. A aritmética do ISSQN
      (`vBC`, `pAliqAplic`, `vISSQN`, `vTotalRet`, `vLiq`) não muda.
    - Testes `test_nfse.py`: substituir `test_construir_nfse_rejeita_o_leiaute_102_sem_rebaixar` e
      `test_construir_nfse_valida_o_102_antes_de_mexer_na_chave` por aceite 1.02 (`@versao="1.02"`
      e chave no leiaute `V1_02`); DPS 1.02 → `vCalcAjusteBCISSQN` (formas direta/%/documentos) e
      **sem** `vCalcDR`; `verCalcIBSCBS`/`emitRepres` só quando `InfosEmissao` os carrega;
      invariantes de `EmitenteRepresentante`; regressão 1.01 emitindo `vCalcDR`.
    - Teste `test_use_cases.py`: substituir `test_emissao_de_102_para_em_erro_de_leiaute_sem_escrever`
      por emissão 1.02 **numérica** que persiste NFS-e/DPS e devolve o DTO (gate aberto), e
      acrescentar 1.02 com CNPJ alfanumérico → `LacunaMapeamentoAlfanumerico` sem escrita.
    - `conferir_proporcao` (E1289) já lê `infNFSe/valores` sem gate de versão — nenhuma mudança.

- [ ] **T03:** Borda — rejeitar DV alfanumérico com 400 sem `E####`
  - **Files:** `src/nfse_sandbox/api/sefin.py`, `tests/integration/api/test_sefin.py`, `tests/integration/test_app.py`
  - **Acceptance:**
    - Em `_erro_de_emissao`, mapear `LacunaMapeamentoAlfanumerico` → `resposta_sem_codigo(erro,
      MotivoSemCodigo.EMISSAO_INVALIDA, base)` (400, sem `E####`, detalhe no `complemento`);
      importar a exceção de `nfse_sandbox.core.ids`. `LeiauteEmissaoNaoSuportado` continua em
      `LEIAUTE_NAO_SUPORTADO`.
    - Teste em `tests/integration/api/test_sefin.py`: `_erro_de_emissao(LacunaMapeamentoAlfanumerico(...),
      base)` devolve 400 com corpo `EMISSAO_INVALIDA` e **sem** `codigo`.
    - Ajustar `tests/integration/test_app.py` (hoje linha ~321) para exercitar
      `LeiauteEmissaoNaoSuportado` com uma versão ainda rejeitada (ex.: `"9.99"`), já que `"1.02"`
      deixou de ser rejeitada na T02.

- [ ] **T04:** Verificação de contrato — emissão 1.02, validação cruzada e persistência
  - **Files:** `tests/integration/api/test_sefin.py`, `tests/integration/core/test_xsd.py`
  - **Acceptance:**
    - Derive a partir do helper `_dps("1.02", ...)` de `test_xsd.py` uma DPS 1.02 válida com CNPJ
      **numérico** (mantendo `finNFSe` obrigatório, `serie`, RB/IBS-CBS da DPS) e emita via
      `TestClient`: `201` com `chaveAcesso` 1.02 (50 posições) e `nfseXmlGZipB64` decodificável.
    - Validação **cruzada**: o XML da NFS-e gerada valida contra `xsd/1.02/` (`NFSe`) e **falha**
      contra `xsd/1.01/` (e vice-versa para uma emissão 1.01/1.00). Reusar `carregar_validadores`
     /`validar_xml` existentes (não duplicar).
    - Emissão 1.02 com DPS de CNPJ **alfanumérico** (`[0-9A-Z]{14}` tipo C) → `400` sem `E####`
      (corpo `EMISSAO_INVALIDA`).
    - Regressão: 1.00/1.01 → `201`, valida só contra `xsd/1.01/`.
    - Persistência: após `emitir_nfse`, `consultar_nfse(chave)` e `consultar_dps(id)` devolvem o
      documento/DPS com `@versao="1.02"`; repetir leitura após reinício do processo/SQLite
      (reabrir o store) confirmando a versão literal preservada.

- [ ] **T05:** Registrar em `docs/` as decisões AD-3 e AD-4 (nunca como regra oficial)
  - **Files:** `docs/baseline.md`, `docs/notas-implementacao.md`
  - **Acceptance:**
    - Em `docs/baseline.md` (junto a §3.5 / "Geração de NFS-e"), registrar: (AD-3) para corpo 1.02
      **com letras** o simulador **rejeita a emissão** (`LacunaMapeamentoAlfanumerico` → 400 sem
      `E####`), pois o mapeamento alfanumérico→numérico do DV não tem regra escrita — a hipótese
      "documentada e não verificada" (baseline §3.1) fica explicitamente **fora** deste ciclo;
      (AD-4) `finNFSe`, `indDest`/`dest`, `IBSCBS`-da-DPS, `vAjusteBC` e `nDUIMP`/`nDUE` são
      preservados via DPS embutida; `IBSCBS`/`verCalcIBSCBS` da NFS-e **não são gerados** (calculadora
      nacional é roadmap), e `emitRepres`/`verCalcIBSCBS` só saem quando `InfosEmissao` os carrega.
    - Em `docs/notas-implementacao.md` §6.5 (ou §6.4), acrescer apontador de uma frase para essa
      decisão de rejeição (não forjar DV alfanumérico), com a fonte oficial já citada
      (`LEIAUTE DPS_NFS-e 1.02`!I5 / `tiposSimples_v1.02.xsd`:37–40).
    - **Não** editar `docs/nfse-nacional-simulador.openapi.yaml` nem inventar texto novo de swagger.