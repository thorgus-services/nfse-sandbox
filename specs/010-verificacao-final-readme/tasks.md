# Task Plan: Verificação final + README

- **Spec:** `./spec.md`
- **Design:** N/A (não há `design.md` para esta feature)

## Tasks

- [x] **T01:** E2E explícito do fluxo feliz (emissão → consulta → evento → distribuição ADN)
  - **Files:** `tests/integration/test_app.py`
  - **Acceptance:** Adicionar `test_e2e_fluxo_feliz_completo` que **reusa** o fixture `montar`
    e os helpers `_dps`, `_pedido`, `_payload`, `_CONFIG_PEDIDO` já existentes nesse arquivo
    (sem duplicar bancada). Num único `with montar(certificado=emissor.certificado_pem) as b:`
    (mTLS), executar e conferir na ordem: (1) `POST /SefinNacional/nfse` com
    `_payload(_dps(), emissor)` → 201, `tipoAmbiente == 2`, capturar `chaveAcesso`;
    (2) `GET /SefinNacional/nfse/{chave}` → 200 com `chaveAcesso == chave`;
    (3) `POST /SefinNacional/nfse/{chave}/eventos` com
    `_payload(_pedido(chave), emissor, _CONFIG_PEDIDO)` → 201;
    (4) `GET /contribuintes/DFe/0` → 200 com `LoteDFe` não vazio.
    Verde em `uv run pytest tests/integration/test_app.py -q`.

- [x] **T02:** Gate de cobertura `core/` ≥80% (task `cov` + acoplar ao pre-push)
  - **Files:** `pyproject.toml`, `.harness/config.json`
  - **Acceptance:** Em `[tool.taskipy.tasks]` adicionar
    `cov = "pytest --cov=src/nfse_sandbox/core --cov-report=term-missing --cov-fail-under=80 -m 'not slow'"`.
    Em `.harness/config.json` adicionar `"uv run task cov"` à lista `sensors.pre-push`
    (mantendo `uv run task check` e `uv run task examples`). Nenhuma mudança em `src/`.
    `uv run task cov` roda verde — a cobertura atual de `src/nfse_sandbox/core/` já é 98%
    (medida: 2356 stmts, 50 miss), portanto o gate só precisa ser formalizado.

- [x] **T03:** Auditoria rastreável do catálogo `E####` (código implementado × teste)
  - **Files:** `tests/unit/test_catalogo_erros_auditoria.py` (novo) + teste(s) órfão(s), se houver
  - **Acceptance:** Criar teste de auditoria com uma tabela curada
    `CODIGO -> raiser (módulo.classe)` cobrindo **todos os códigos implementados** =
    `CODIGOS_CONTRATO - {"E2246", "E2247"}`. `E2246`/`E2247` são apenas entradas do catálogo
    (tradução ADN 400) **sem raiser**: `core/rules.py` documenta que o DV de CNPJ/CPF não tem
    algoritmo oficial e não é implementado — listá-los na tabela como "não implementado
    (só catálogo)", sem inventar regra. `E999` é o fallback sintetizado por
    `errors._resposta_interna` (não é exceção de domínio), exercitado por `test_errors.py`.
    O teste guarda: (a) `set(tabela) == CODIGOS_CONTRATO - {"E2246","E2247"}`; (b) cada raiser
    existe e o seu `.codigo` coincide com a chave. Raisers reais: `rules.py` (21 códigos),
    `codec.py` (E1225/E1226/E1228/E1229), `signature.py` (E0714/E0717/E0718), `xsd.py` (E1235),
    `ids.py` (E1263/E0042), `use_cases.py` (E2220/E2230/E2240), `api/deps.py` + `certs`
    (E1209/E2210). Onde a auditoria revelar código implementado sem teste que dispara o raiser,
    adicionar um teste mínimo **sem mudar comportamento**. Verde em `uv run pytest tests/unit -q`.

- [x] **T04:** Smoke mTLS / `--no-mtls` sobre socket real (uvicorn + TLS)
  - **Files:** `scripts/smoke_socket.py` (novo), `tests/integration/scripts/test_smoke_socket.py` (novo)
  - **Acceptance:** `scripts/smoke_socket.py` sobe o uvicorn como subprocesso usando certificados
    reais gerados via `certs/generate.py` num diretório temporário e o protocolo
    `H11ProtocolComCertificado` (reusar `nfse_sandbox.__main__.opcoes_do_servidor`). Assina uma
    DPS fresca com a chave `emitente` desse diretório (via `core.signature.assinar` +
    `core.codec.codificar`) e, com um cliente TLS (`httpx.Client(verify=False)` ou `curl -k`),
    prova: (a) mTLS com `cert=emitente.crt`/`key=emitente.key` → `POST /SefinNacional/nfse` 201
    com `tipoAmbiente == 2`; (b) **sem** certificado de cliente → Sefin responde `E1209`
    (403 na emissão) e ADN responde `E2210` (400), sempre JSON, **nunca** falha de handshake;
    (c) `--no-mtls` + payload assinado de exemplo → 201. Sai 0 se tudo conferir.
    `tests/integration/scripts/test_smoke_socket.py` (marcado `slow`) executa o script via
    subprocesso e confere exit 0. Reproduzível por `uv run scripts/smoke_socket.py`.
    **Não** usar `examples/requests/*.json` (assinados com chave efêmera do `gen_examples.py`):
    o smoke assina um payload próprio que casa com os certificados gerados.

- [ ] **T05:** Cross-check independente `xmllint` do corpus commitado
  - **Files:** `scripts/xmllint_check.sh` (novo); referência no `README.md` fica para o T06
  - **Acceptance:** Script que valida `examples/dps/*.xml`, `examples/nfse/*.xml` e
    `examples/eventos/*.xml` com `/usr/bin/xmllint --schema <xsd> <arquivo> --noout`, saindo
    não-zero se qualquer arquivo falhar. Roteamento por versão/tipo: `dps-102-numerica.xml` →
    `DPS_v1.02.xsd`; demais `dps/*.xml` → `DPS_v1.01.xsd`; `nfse-102-numerica.xml` →
    `NFSe_v1.02.xsd`; demais `nfse/*.xml` → `NFSe_v1.01.xsd`; `eventos/pedido-*.xml` →
    `pedRegEvento_v1.01.xsd`; `eventos/evento-*.xml` → `evento_v1.01.xsd`. **Pitfall
    obrigatório:** o pacote 1.01 tem o defeito `TSSerieDPS`
    (`tiposSimples_v1.01.xsd`, pattern `^0{0,4}\d{1,5}$` — âncoras/`\d` literais em regex XSD),
    o que faz o `xmllint` rejeitar todo `serie` (já confirmado: `The value '1' is not accepted
    by the pattern '^0{0,4}\d{1,5}$'`). O 1.02 é limpo na origem. Portanto o script valida o
    1.02 direto de `docs/official/xsd/1.02/` e o 1.01 contra uma **cópia temporária** do pacote
    com o mesmo patch em memória de `core/xsd.py` (substituir `^0{0,4}\d{1,5}$` por
    `0{0,4}[0-9]{1,5}` apenas em `tiposSimples_v1.01.xsd`), **nunca** reescrevendo
    `docs/official/` (bytes intactos, conforme NOTICE). Roda verde no corpus commitado.

- [ ] **T06:** README PT-BR final (remover banner + corrigir fidelidade)
  - **Files:** `README.md`
  - **Acceptance:** Remover o banner `🚧 Status: em desenvolvimento` e alinhar o texto ao
    estado entregue, mantendo em destaque o aviso de não-oficial/sem-valor-fiscal/nunca-em-
    produção. Aplicar as correções de fidelidade detectadas: (a) erro de certificado por
    operação — trocar o "Sem certificado → `401` com `E2210`" por "Sem certificado → `E1209`
    na Sefin (403 na emissão, 401 na consulta/evento) e `E2210` no ADN (400), sempre JSON,
    nunca falha de handshake"; (b) não apresentar `examples/requests/*.json` como replayável
    por `curl` contra uma instância nova — os requests são snapshots assinados com chave
    efêmera do `gen_examples.py` e **não** verificam contra os certificados de
    `gen_certs.py`; apontar `uv run scripts/gen_examples.py` e `uv run scripts/smoke_socket.py`
    como o caminho reproduzível, com o `curl` ilustrativo devidamente condicionado;
    (c) substituir o comando `xmllint` da seção "Desenvolvimento" (quebrado pelo defeito
    `TSSerieDPS` 1.01) pela referência a `scripts/xmllint_check.sh`; (d) deixar claro que os
    eventos suportados são 1.01 (sem eventos 1.02 no corpus, conforme spec 009). Manter
    quickstart `uv`, gerador de certificados, fluxo emissão → consulta → evento → distribuição,
    tabela de erros e a seção "Apontando para a API real depois", fiéis ao comportamento.

- [ ] **T07:** Verificação final do toolchain e sensores
  - **Files:** nenhum em `src/` (verificação); registrar os ACs em `spec.md` e o progresso em
    `.harness/state/progress.md` conforme o playbook `next`
  - **Acceptance:** Executar e confirmar zero erros em `uv sync`, `uv run task check`,
    `uv run task cov`, `uv run task examples` e nos sensores
    `node .harness/cli.mjs check --stage=pre-commit` e `--stage=pre-push`. Marcar os critérios
    globais de aceite da `spec.md` como `- [x]` à medida que forem comprovados pelas tarefas
    T01–T06. Nenhuma alteração de comportamento: apenas a evidência que fecha a entrega.
