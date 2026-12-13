# Feature: Geradores de certificados e exemplos (fase 5)

## 1. Objective
O README já promete `uv run scripts/gen_certs.py --cnpj ...` e `uv run scripts/gen_examples.py`,
mas `scripts/` está vazio e `examples/` não existe: o fluxo de curl documentado não funciona após
o clone. Esta feature materializa os dois geradores — certificados de teste em `certs/` e um
corpus commitado de exemplos válidos em `examples/` (DPS assinadas e sem assinatura, NFS-e
emitidas pelo próprio simulador, evento de cancelamento e payloads JSON gzip+base64 prontos para
curl) — cobrindo os leiautes 1.01 e 1.02 (numérico), para que o integrador execute o fluxo
emissão → consulta → evento → distribuição sem montar nada à mão.

## 2. Scope
- **In Scope:**
  - **`scripts/gen_certs.py`** (adapter fino sobre `certs/generate.py`, sem reimplementar
    criptografia): CLI `--cnpj` (14 dígitos, obrigatório), `--cpf` (11 dígitos, opcional) e
    diretório de saída (default `certs/`). Escreve `ca.crt`/`ca.key`, `emitente.crt`/`emitente.key`
    (e-CNPJ do `--cnpj`), `tomador.crt`/`tomador.key` (e-CPF, quando `--cpf`) e
    `servidor.crt`/`servidor.key` — nomes compatíveis com `__main__.py` (`servidor.crt`,
    `servidor.key`, `ca.crt`) e com o curl do README (`emitente.crt`/`emitente.key`).
    Validade longa (ex.: 2020–2100) para os testes não dependerem do relógio (lição signxml).
    Documentos fictícios com DV válido; o script rejeita documento malformado antes de gerar.
  - **`scripts/gen_examples.py`**: regenera `examples/` de ponta a ponta **em processo** via
    composition root real (`create_app` + cliente de teste), com SQLite temporário e certificados
    de teste efêmeros — não exige `certs/` nem `var/` pré-existentes e não toca o banco do
    usuário. Gera/assina/valida cada DPS no XSD oficial, emite via app, decodifica a NFS-e
    devolvida e salva os artefatos.
  - **Cenários** (decisão 10 do plano): 4 DPS 1.01 — prestador CNPJ regime normal, MEI/Simples
    Nacional, tomador CPF, substituição (`subst`, que gera o evento de cancelamento por
    substituição) — mais 1 DPS 1.02 com CNPJ/chave **somente numéricos** (AD-3 do baseline:
    alfanumérico é rejeitado na emissão, não se forja DV) e 1 variante de DPS **sem assinatura**
    (modo Emissor Web, E0717). Evento de cancelamento `101101` sobre uma NFS-e emitida.
  - **Artefatos commitados** em `examples/`: `dps/*.xml`, `nfse/*.xml` (com `@versao` herdada da
    DPS), `eventos/*.xml` e `requests/*.json` (DPS/pedRegEvento em gzip+base64 dentro do JSON do
    contrato), incluindo `emissao.json` e `cancelamento.json` citados pelo README. Chave/Id/DV
    calculados por `core/ids` — nunca o placeholder do contrato (lição: exemplos do contrato não
    são vetores de teste). A emissão é determinística (contadores), então os payloads casam com
    uma instância nova que emita na mesma ordem.
  - **Validação cruzada**: todo XML de `examples/` valida contra o pacote XSD oficial do seu
    leiaute (`xsd/1.01/` ou `xsd/1.02/`); NFS-e 1.02 não valida contra 1.01 e vice-versa.
  - **Testes**: integração dos dois scripts (geração em diretório temporário) + teste que valida
    os exemplos **commitados** (XSD do leiaute correto + DV da chave). Registrar o sensor de
    validação XSD dos exemplos no `pre-push` (decisão 14 do plano: sensores de exemplos entram
    nas fases 3–6).
- **Out of Scope:**
  - Eventos 1.02 (`core/eventos.py` não suporta; ciclo próprio).
  - DPS 1.02 com CNPJ alfanumérico (AD-3: emissão rejeitada; sem DV forjado).
  - Mudanças de regra de negócio em `core/`/`api/`: os scripts são adapters que reusam a stack
    existente; lacuna de core encontrada vira ciclo próprio, não remendo aqui.
  - DANFSe, CNC, manutenção municipal, bypass judicial (fora do contrato do contribuinte).
  - README final e verificação e2e/cobertura (fase 6); aqui só o ajuste mínimo se algum nome
    prometido divergir do entregue.
  - Certificados para uso real: material de teste, sem cadeia/validade verificadas pelo simulador.

## 3. Architectural Impact
- **Target Modules/Files:** `scripts/gen_certs.py`, `scripts/gen_examples.py` (novos; I/O
  permitido na borda, criptografia só via `certs/`), `examples/**` (novo, commitado),
  `tests/integration/scripts/` (novo), `.harness/config.json` (sensor pre-push de XSD dos
  exemplos), `pyproject.toml` (task de validação dos exemplos, se necessária), `.gitignore`
  (garantir `/certs/` e `/var/` ancorados; `examples/` rastreado).
- **Contracts & Dependencies:** reusa `certs/generate.py`, `core/xsd.py`, `core/ids.py`,
  `core/codec.py`, `core/eventos.py` e `app.create_app`; sem novas dependências de terceiros;
  `scripts/` já coberto por lint/typecheck/ty (`task lint|typecheck`). Fluxo de dependências:
  scripts → app/core/certs (composição na borda); `core/` permanece intocado e stdlib puro.
  Dados fictícios: CNPJs/CPFs com DV válido (ex.: `11222333000181`, como no contrato) — nunca
  dados fiscais reais.

## 4. Global Acceptance Criteria
- [x] `uv run scripts/gen_certs.py --cnpj 11222333000181` cria `certs/` com `ca.crt`,
      `emitente.crt`/`emitente.key`, `servidor.crt`/`servidor.key` (e `tomador.*` com `--cpf`);
      `python -m nfse_sandbox --certs-dir certs/` sobe HTTPS/mTLS com esses arquivos e o curl com
      `--cert certs/emitente.crt --key certs/emitente.key` emite `201` com `tipoAmbiente=2`.
- [x] `uv run scripts/gen_examples.py` regenera `examples/` sem `certs/`/`var/` pré-existentes,
      termina com exit 0 e é idempotente (segunda execução sobrescreve sem erro).
- [x] `examples/dps/` contém as 4 DPS 1.01 (regime normal, MEI/Simples, tomador CPF,
      substituição), a DPS 1.02 numérica e a variante sem assinatura; todas validam no pacote XSD
      do seu leiaute (validação cruzada 1.01×1.02 reprovada nos dois sentidos).
- [x] `examples/nfse/` contém as NFS-e emitidas pelo simulador com `@versao` herdada e DV válido
      calculado por `core/ids` (não o placeholder do contrato); `examples/eventos/` contém o
      cancelamento `101101` e o de substituição.
- [x] `examples/requests/emissao.json` e `cancelamento.json` funcionam no fluxo de curl do README
      contra uma instância `--no-mtls` nova (emissão `201`; cancelamento da NFS-e emitida aceito),
      na ordem documentada.
- [x] Todos os documentos usam CNPJ/CPF fictícios com DV válido; nenhum dado fiscal real.
- [x] Testes de integração cobrem os dois scripts; teste dedicado valida os exemplos commitados
      (XSD + DV); sensor pre-push inclui a validação XSD dos exemplos.
- [x] All `pre-commit` and `pre-push` sensors pass with zero errors.