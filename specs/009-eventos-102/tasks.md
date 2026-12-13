# Task Plan: Eventos de NFS-e no leiaute 1.02

- **Spec:** `./spec.md`
- **Design:** `./design.md`

As tarefas abaixo são atômicas e autocontidas: cada `Files:`/`Acceptance:` carrega a decisão de
design que a task depende, sem precisar reler `spec.md`/`design.md`. O leiaute é sempre entrada
explícita (`@versao` do documento); nada rebaixa 1.02 a 1.01 nem forja `E####`/DV ausente nas fontes.

## Tasks
- [x] **T01:** Predicado de forma `ids.Chave.cabe_no_leiaute`
  - **Files:** `src/nfse_sandbox/core/ids.py`, `tests/unit/core/test_ids.py`
  - **Acceptance:** Adicionar `@classmethod Chave.cabe_no_leiaute(cls, posicoes: str, leiaute: Leiaute) -> bool`
    que devolve `True` sse `_FORMATOS_CHAVE[leiaute].fullmatch(f"{_LITERAL_CHAVE}{posicoes}")` casa —
    **só forma, sem DV** (nunca chama `calcular_dv`/`_conferir_dv`, nunca levanta exceção). Guardar
    `posicoes` não-`str` devolvendo `False`. Reusar `_FORMATOS_CHAVE` (mesma regex do value object,
    AD-2). Vetores: `"35503082211222333000181000000000010026121234567896"` (50 dígitos) → `True` em
    `V1_01` **e** `V1_02`; `"355030822AB2223330001810000000000100261200001ABCD1"` (9+14+22+4+1, DV
    `1` numérico) → `True` só em `V1_02`; a mesma alfanumérica → `False` em `V1_01`; tamanho ≠ 50 ou
    letras minúsculas → `False`. Testes em `test_ids.py`: forma 1.02 alfanumérica aceita, 1.01 com
    letras rejeitada, 1.02 numérica aceita, comprimento errado/`None`/minúscula rejeitados, e que o
    predicado **não** confere DV (chave numérica com DV trocado continua `True` por forma). `ruff
    check`/`ruff format --check` limpos.

- [x] **T02:** Segundo caminho de geração em `construir_evento` (AD-1 + AD-2)
  - **Files:** `src/nfse_sandbox/core/eventos.py`, `tests/unit/core/test_eventos.py`
  - **Acceptance:** Em `core/eventos.py`: trocar `_VERSOES_DE_EVENTO` para
    `frozenset({"1.00", "1.01", "1.02"})` e substituir a constante `_LEIAUTE_DE_EVENTO` por um mapa
    `_LEIAUTE_POR_VERSAO: Mapping[str, Leiaute] = {"1.00": V1_01, "1.01": V1_01, "1.02": V1_02}`
    (importar `Mapping`/`MappingProxyType`, mesma convenção de `rules`/`use_cases`). Em
    `construir_evento`, calcular `leiaute = _LEIAUTE_POR_VERSAO[versao]` e passá-lo a
    `_conferir_evento(inf, codigo, leiaute)`. Reescrever `_conferir_evento` para usar
    `Chave.cabe_no_leiaute(chave, leiaute)` e `Chave.cabe_no_leiaute(substituta, leiaute)` em vez de
    `_cabe_em_TSChaveNFSe` (forma inválida → `PedidoIncompativel` sem `codigo`). **NÃO** remover
    `_cabe_em_TSChaveNFSe`/`_SO_DIGITOS`/`_LEIAUTE_DE_EVENTO` ainda (a `_chave_substituida` e o
    `InfosSubstituicao` os usam — saem na T03). Atualizar docstrings que dizem "1.02 não é gerado"
    (módulo + `LeiauteEventoNaoSuportado`). O `@versao` herdado do pedido já flui como texto, então a
    saída 1.02 herda o literal sem mudança na concatenação `PRE`/`EVT` (AD-6). Testes: incluir
    `"1.02"` em `test_construir_evento_herda_o_versao_literal_do_pedido`; remover
    `test_construir_evento_rejeita_o_leiaute_102_sem_rebaixar` e
    `test_construir_evento_valida_o_leiaute_antes_de_mexer_no_id`; manter
    `test_construir_evento_rejeita_versao_ausente_ou_desconhecida` (agora só `1.03`/ausente/`9.99`).
    Adicionar: `_CHAVE_102_POSICOES = "355030822AB2223330001810000000000100261200001ABCD1"`; teste de
    1.02 alfanumérico (`_pedido(versao="1.02", chave=_CHAVE_102_POSICOES,
    identificador=f"PRE{_CHAVE_102_POSICOES}101101")` → raiz `versao="1.02"` e `infEvento/@Id ==
    f"EVT{_CHAVE_102_POSICOES}101101001"`); teste do pattern `TSIdEvento` 1.02
    (`re.fullmatch(r"EVT[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9]{10}", id)`) e do
    `TSIdPedRegEvt` 1.02 (`PRE[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9][0-9]{6}`) no Id do pedido;
    teste 1.02 `105102` com `chSubstituta` alfanumérica aceita; teste de regressão 1.01 com letras →
    `PedidoIncompativel` (o `test_construir_evento_recusa_chNFSe_fora_de_TSChaveNFSe` já cobre);
    invariante `test_construir_evento_nao_confere_o_dv_da_chave_do_pedido` **permanece** e ganha um
    caso 1.02 numérico com DV trocado (o builder só vê forma, não confere DV).

- [x] **T03:** Caminho da DPS com `subst` em 1.02 + coerência de leiaute (AD-2/AD-5)
  - **Files:** `src/nfse_sandbox/core/eventos.py`, `tests/unit/core/test_eventos.py`
  - **Acceptance:** Em `core/eventos.py`: `construir_pedido_substituicao` calcula
    `leiaute = _LEIAUTE_POR_VERSAO[versao]` (herda o `@versao` da DPS) e, **antes** de montar,
    confere `infos.chave_substituta.leiaute is leiaute` — senão `DpsInaptaParaSubstituicao` sem
    `codigo` (AD-5). `InfosSubstituicao.__post_init__` **deixa de rejeitar** `V1_02` (remover o bloco
    que compara com `_LEIAUTE_DE_EVENTO`; `cnpj_autor` permanece 14 numéricos). Reescrever
    `_chave_substituida(subst, leiaute)`: forma via `Chave.cabe_no_leiaute(texto, leiaute)` (inválida →
    `DpsInaptaParaSubstituicao`) e DV via `Chave.parse_substituida(f"NFS{texto}", leiaute)` (`E0042`
    para numérica com DV inválido; alfanumérica → `dv_verificado=False`, sem forjar). Remover agora os
    órfãos `_cabe_em_TSChaveNFSe`, `_SO_DIGITOS` e `_LEIAUTE_DE_EVENTO` (se não referenciados) e
    atualizar docstrings de `DpsInaptaParaSubstituicao`/`InfosSubstituicao`. Testes: substituir
    `test_pedido_de_substituicao_rejeita_dps_102_sem_rebaixar` por
    `test_pedido_de_substituicao_herda_o_versao_102_da_dps` (DPS 1.02 +
    `_substituicao(chave_substituta=Chave(_CHAVE_102, Leiaute.V1_02))` → saída `versao="1.02"`).
    Substituir `test_infos_substituicao_recusam_chave_de_outro_leiaute` por teste no builder:
    DPS 1.01 + substituta 1.02 → `DpsInaptaParaSubstituicao`; DPS 1.02 + substituta 1.01 → idem; DPS
    1.02 + substituta 1.02 → ok. Adicionar: `_InfosSubstituicao` aceita `chave_substituta` V1_02 na
    construção; `chSubstda` alfanumérica em DPS 1.02 → aceita (saída `chNFSe` = alfanumérica);
    `chSubstda` numérica em DPS 1.02 com DV trocado → `ChaveSubstituidaInvalida` (`E0042`); manter
    `test_construir_pedido_recusa_chSubstda_com_letras` (1.01 com letras segue `DpsInaptaParaSubstituicao`).

- [x] **T04:** Chave de rota aceita forma alfanumérica 1.02 (AD-4)
  - **Files:** `src/nfse_sandbox/core/use_cases.py`, `tests/unit/core/test_use_cases.py`
  - **Acceptance:** Reescrever `_chave_de_rota(valor)` em `core/use_cases.py` com roteamento
    determinístico: 50 posições **numéricas** → `Chave(f"NFS{valor}", _LEIAUTE_DE_ORIGEM)` (inalterado,
    DV conferido → `E1263` se divergente); senão `Chave.cabe_no_leiaute(valor, Leiaute.V1_02)` →
    `Chave(f"NFS{valor}", Leiaute.V1_02)` (letras são inequívocas, DV pulado, `dv_verificado=False`);
    qualquer outra forma → `ChaveDeRotaInvalida` (inalterado). Atualizar docstring de
    `ChaveDeRotaInvalida` para citar as duas formas. Testes em `test_use_cases.py` (usar
    `use_cases_modulo._chave_de_rota` e o helper `_cenario`/`_registrar` já existentes):
    `_chave_de_rota(_chave_de_rota(700))` → `leiaute is Leiaute.V1_01`;
    `_chave_de_rota("355030822AB2223330001810000000000100261200001ABCD1")` → `leiaute is Leiaute.V1_02`
    e `dv_verificado is False`; forma inválida (49 posições, letras minúsculas, `"123"`) →
    `ChaveDeRotaInvalida`. Adicionar teste de fluxo: um `RegistrarEvento` com rota alfanumérica
    bem-formada inexistente levanta `NfseInexistenteParaEvento` (`E1831`) **sem** escrever no banco
    (espelha `test_evento_para_nfse_inexistente_levanta_e1831_sem_escrever`, trocando a chave da rota
    pela alfanumérica). Regressão: rota numérica com DV divergente segue `ChaveDivergente`.

- [ ] **T05:** Integração ponta a ponta de evento 1.02 (TestClient + XSD 1.02)
  - **Files:** `tests/integration/api/test_sefin.py`
  - **Acceptance:** Ajustar o helper `_pedido` para aceitar `versao: str = "1.01"` (e usá-la no
    atributo `versao`) e suportar `codigo` `105102` com `substituta` (parametrizar o grupo `e105102`);
    adicionar `_CHAVE_ALFANUMERICA_102 = "355030822AB2223330001810000000000100261200001ABCD1"`.
    Adicionar testes: (1) `test_registrar_evento_102_101101_valida_so_no_pacote_102` — emitir NFS-e 1.02
    via `_emitir(bancada, _dps_102())`, assinar `_pedido(chave, versao="1.02")` com `_CONFIG_PEDIDO`,
    `POST /nfse/{chave}/eventos` → 201; decodificar `eventoXmlGZipB64`, `assert 'versao="1.02"' in
    xml[:200]`, `validadores.validar(evento_xml)` e, para a validação cruzada,
    `validadores.validar(evento_xml.replace('versao="1.02"','versao="1.01"',1))` levanta
    `SchemaInvalido`; `models.EventosPostResponseSucesso.model_validate(corpo)`; consulta
    `GET /nfse/{chave}/eventos/101101/1` devolve o mesmo XML 1.02 (versão preservada). (2)
    `test_registrar_evento_102_105102_com_chSubstituta_alfanumerica` — emitir 1.02, pedido `105102`
    versão 1.02 com `chSubstituta = _CHAVE_ALFANUMERICA_102` → 201 e evento válido no pacote 1.02.
    (3) `test_evento_102_chNFSe_com_letras_devolve_E1831` — pedido 1.02 com `chave =
    _CHAVE_ALFANUMERICA_102` assinado → `_conferir_rejeicao(..., 400, "E1831")` (forma aceita,
    referência inexistente, nunca aceitação forjada). (4) persistência/sobrevivência: reemitir 1.02 e
    reabrir o banco (`montar()` duas vezes) devolve o evento 1.02 na consulta com a versão preservada.
    Manter a regressão 1.00/1.01 ponta a ponta verde.

- [ ] **T06:** Documentar a decisão do DV alfanumérico no fluxo de evento (AD-3)
  - **Files:** `docs/baseline.md`, `docs/notas-implementacao.md`
  - **Acceptance:** Em `docs/baseline.md` §3.5 (AD-3) acrescentar o braço do **fluxo de evento**:
    chave 1.02 com letras → forma aceita via `ids.Chave.cabe_no_leiaute`, DV não verificável
    (`dv_verificado=False`), referência inexistente → `E1831`; `chSubstda` 1.02 com letras → forma
    aceita, DV não forjado (lacuna); `chSubstda` numérica com DV inválido → `E0042`. Deixar explícito
    que **nunca** se calcula/apresenta o mapeamento alfanumérico como regra oficial (coerente com
    "rejeitar, não forjar" da emissão). Em `docs/notas-implementacao.md` §5.3/§5.6 registrar a mesma
    decisão para o gerador de eventos 1.02 (segundo caminho, `101101`/`105102`, composição
    `PRE`/`EVT` inalterada). Não inventar código `E####` nem algoritmo; citar as fontes já
    referenciadas (`LEIAUTE DPS_NFS-e 1.02`!I5, `tiposSimples_v1.02.xsd`:37–40). Verificar que os
    textos continuam markdown válido e não citam `PLANO.md`.
