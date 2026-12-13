# Feature: Verificação final + README

## 1. Objective
Fechar a entrega do simulador com a **verificação final** prevista no plano (fase 7) e o
**README PT-BR definitivo**. O objetivo é provar, com evidência reproduzível, que o simulador
cumpre o fluxo completo do contribuinte emissor — `emissão → consulta → evento → distribuição
ADN` — com os exemplos validados contra os XSDs oficiais, cobertura ≥80% no núcleo (`core/`),
smoke de mTLS e do modo `--no-mtls` sobre socket real, e entregar o `README.md` final sem a
marca de "em desenvolvimento". A fase **não** adiciona funcionalidade: é verificação e
documentação, com a única exceção de correções mínimas que uma verificação revele como
necessárias.

## 2. Scope
- **In Scope:**
  - **E2E explícito do fluxo feliz** (`emissão → consulta → evento → distribuição ADN`): um
    teste de integração único que percorre as quatro etapas em sequência (DPS → 201 com chave,
    consulta da NFS-e, evento de cancelamento `101101`, distribuição ADN devolvendo o lote),
    consolidando/complementando os fluxos parciais que já existem em `tests/integration/test_app.py`
    e `tests/integration/api/test_sefin.py` — sem duplicar bancadas, reusando as existentes.
  - **Cobertura ≥80% no núcleo**: gate de cobertura sobre `src/nfse_sandbox/core/` (e não sobre
    o pacote inteiro), com `--cov-fail-under=80` exposto como task (`cov`) e acoplado à
    verificação; onde o gate apontar lacuna, adicionar **testes** (nunca lógica de produção).
    A medição cobre o happy path, a rejeição `tpAmb=1` (`E0006`) e os códigos de erro.
    A cobertura atual de `core/` já é ~98% (medida), então o gate é **formalização** de uma
    condição já satisfeita — nenhuma lacuna de lógica esperada.
  - **Cobertura do catálogo `E####`**: auditoria de que cada código `E####` **implementado** no
    catálogo (`errors.py` + `rules.py` + borda) é exercitado por **pelo menos um** teste; os
    códigos sem teste ganham teste (sem mudança de comportamento). "Implementado" = código que
    tem **raiser real** (exceção de domínio levantada pelo core/borda). Ficam de fora, como
    "não implementado (só catálogo)": `E2246`/`E2247` — o DV de CNPJ/CPF não tem algoritmo
    oficial e `core/rules.py` documenta que não é implementado (só há a entrada de tradução ADN
    400) — e `E999`, que é o fallback sintetizado por `errors._resposta_interna`, não uma
    exceção de domínio. O resultado vira uma referência rastreável
    (tabela/parametrização), não um teste de "1 linha por código" frágil.
  - **Smoke mTLS e `--no-mtls` sobre socket real**: verificação automatizada (script) que sobe o
    `uvicorn` com certificados reais de `certs/generate.py` e o protocolo `H11ProtocolComCertificado`
    e, via `curl`/cliente TLS, prova: com `--cert/--key` → `201` `tipoAmbiente=2`; **sem**
    certificado → `E1209` (Sefin) / `E2210` (ADN), nunca falha de handshake; e `--no-mtls` com
    payload de exemplo **assinado com a chave dos certificados gerados** → `201`. Os resultados
    são reprodutíveis por comando (não só manual).
  - **Cross-check independente com `xmllint`**: comando/script documentado que valida
    `examples/dps/*.xml`, `examples/nfse/*.xml` e `examples/eventos/*.xml` contra os XSDs
    oficiais (`/usr/bin/xmllint --schema ...`), como verificação **independente** do validador
    interno (`core.xsd`), e roda verde no corpus commitado. O pacote 1.01 tem o defeito
    `TSSerieDPS` (`tiposSimples_v1.01.xsd`, pattern `^0{0,4}\d{1,5}$` — âncoras/`\d` literais
    em regex XSD), que faz o `xmllint` cru rejeitar todo `serie`; o cross-check valida o 1.02
    direto de `docs/official/xsd/1.02/` e o 1.01 contra uma **cópia temporária** com o mesmo
    patch em memória de `core/xsd.py` (`0{0,4}[0-9]{1,5}`), **nunca** reescrevendo
    `docs/official/` (bytes intactos, conforme `NOTICE`).
  - **README PT-BR final**: remover o banner "🚧 Status: em desenvolvimento" e alinhar o texto ao
    estado final entregue — mantendo o aviso em destaque (não oficial, sem valor fiscal, nunca
    produção), quickstart `uv`, gerador de certificados, fluxo
    `emissão → consulta → evento → distribuição`, tabela de erros e o guia "apontar para a API
    real depois". Correções de redação/fidelidade detectadas na verificação são aplicadas aqui:
    (a) família de erros de certificado por operação — sem certificado → `E1209` na Sefin
    (403 na emissão, 401 na consulta/evento) e `E2210` no ADN (400), sempre JSON, nunca falha
    de handshake; (b) status dos eventos 1.02 — eventos suportados permanecem 1.01 (sem eventos
    1.02 no corpus, conforme spec 009); (c) `examples/requests/*.json` **não** são replayáveis
    por `curl` contra uma instância nova — são snapshots assinados com chave efêmera do
    `gen_examples.py` e não verificam contra os certificados de `gen_certs.py`; o fluxo
    reproduzível é `uv run scripts/gen_examples.py` (em processo) e
    `uv run scripts/smoke_socket.py` (socket real), com o `curl` ilustrativo devidamente
    condicionado; (d) o comando `xmllint` da seção "Desenvolvimento" (quebrado pelo defeito
    `TSSerieDPS` 1.01) passa a apontar para `scripts/xmllint_check.sh`.
  - **Verificação final de toolchain**: `uv sync && uv run task check` verde e os sensores
    `pre-commit`/`pre-push` (`node .harness/cli.mjs check ...`) com zero erros — a evidência que
    fecha a entrega.
- **Out of Scope:**
  - **Funcionalidade nova**: nenhum comportamento de negócio, endpoint, regra ou refatoração
    "de melhoria". Qualquer discrepância revelada pela verificação é registrada e, se exigir
    correção de comportamento, tratada de forma **mínima e delimitada** (ou apontada como ciclo
    próprio), sem ampliar o escopo desta fase.
  - **Reconciliação do catálogo `E####`** com os 567 códigos dos anexos — ciclo próprio (a
    auditoria aqui cobre apenas os códigos **já implementados**).
  - **Exemplos de evento 1.02 no corpus** (`examples/eventos/`) — permanecem 1.01, conforme a
    spec 009; o corpus 1.02 existente (`dps-102-numerica.xml`, `nfse-102-numerica.xml`) é
    apenas validado, não expandido.
  - CNC, DANFSe, manutenção municipal (POST de parâmetros) e decisão judicial — fora do contrato
    do contribuinte (como nas specs 005/006/009).
  - Edição do contrato OpenAPI além do necessário; novos endpoints/operações.

## 3. Architectural Impact
- **Target Modules/Files:**
  - `README.md` (final, remove banner de desenvolvimento, alinha ao estado entregue).
  - `pyproject.toml` (config de cobertura do `pytest-cov` + task `cov`; gate `--cov-fail-under=80`
    sobre `src/nfse_sandbox/core`).
  - `tests/` (`tests/integration/` para o e2e explícito; `tests/unit/` para a auditoria do
    catálogo `E####`; acréscimos de teste de código órfão onde o raiser morar — `unit` ou
    `integration`).
  - `scripts/` (`smoke_socket.py` para o smoke mTLS/`--no-mtls` sobre socket e
    `xmllint_check.sh` para o cross-check independente).
  - `.harness/config.json` (acoplar a cobertura à verificação pre-push, se aprovado na review).
- **Contracts & Dependencies:**
  - Sem novas dependências de terceiros: usa `pytest`, `pytest-cov`, `httpx`, `uvicorn` já
    presentes; `curl` e `/usr/bin/xmllint` como ferramentas de sistema para smoke/cross-check.
  - Fontes normativas read-only: `docs/official/xsd/1.01/` e `docs/official/xsd/1.02/` (validação
    dos exemplos), `docs/nfse-nacional-simulador.openapi.yaml` (catálogo `E####`).
  - Fluxo de dependências `api → core` inalterado; nenhuma alteração em `core/` além de testes.

## 4. Global Acceptance Criteria
- [x] Existe um teste de integração **explícito** que percorre `emissão → consulta → evento →
      distribuição ADN` em sequência (happy path) e passa, reusando as bancadas existentes.
- [x] A cobertura de `src/nfse_sandbox/core/` é **≥80%** e é **imposta** por gate
      (`--cov-fail-under=80` numa task `cov`); o comando roda verde no estado final.
- [x] A auditoria confirma que cada código `E####` implementado é exercitado por pelo menos um
      teste, com evidência rastreável (tabela/parametrização); os códigos órfãos ganham teste.
- [x] Todos os exemplos commitados validam contra os XSDs oficiais tanto pelo validador interno
      (`uv run task examples`) quanto pelo cross-check independente `xmllint`, ambos verdes —
      o 1.01 via cópia temporária com o patch de `core/xsd.py` (`TSSerieDPS`), o 1.02 direto.
- [x] O smoke automatizado sobre socket real prova: mTLS com certificado → `201`
      `tipoAmbiente=2`; sem certificado → `E1209` (Sefin) / `E2210` (ADN), sem falha de
      handshake; `--no-mtls` + payload de exemplo **assinado com a chave dos certificados
      gerados pelo próprio smoke** → `201`.
- [x] O `README.md` final remove o banner "em desenvolvimento" e documenta corretamente o aviso,
      quickstart, certificados, fluxo completo, tabela de erros e a migração para a API real,
      fiel ao comportamento entregue.
- [x] `uv sync && uv run task check` e os sensores `pre-commit`/`pre-push` passam com zero erros.
- [x] All `pre-commit` and `pre-push` sensors pass with zero errors.
