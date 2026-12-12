# Feature: Camada de API do Simulador (api)

## 1. Objective
Erguer a borda HTTP do simulador NFS-e Nacional sobre o núcleo entregue na 004-core: routers
FastAPI finos para as 14 operações do contrato do contribuinte, os módulos de orquestração e de
regra que faltavam (`use_cases`, `rules`, `nfse`, `eventos`), o catálogo/tradução de erros
(`errors.py`), a configuração (`config.py`), os datasets estáticos (`data/`) e o composition root
(`app.py` + `__main__.py`). Ao final, o fluxo emissão → consulta → evento → distribuição →
parametrização funciona ponta a ponta com mTLS, ambiente travado em Homologação e cada regra de
negócio reproduzida como código `E####` do contrato — sem inventar regra ausente nas fontes
oficiais.

## 2. Scope
- **In Scope:**
  - **Borda `api/`** (routers finos, sem regra de negócio):
    - `api/models.py` — schemas pydantic de request/response do contrato (Sefin em `camelCase`,
      ADN em `PascalCase`). Pydantic fica **só aqui**: cada payload é convertido imediatamente em
      dataclasses frozen/DTOs antes de entrar no core; nenhum modelo pydantic é passado para o core.
    - `api/deps.py` — extração do ator (CNPJ/CPF) do certificado de cliente via extensão
      `otherName` OID `2.16.76.1.3.3` (reusa `certs/inspect.py`); Sefin: cert sem CNPJ/CPF = `E1209`; ADN: ausência/sem OID = `E2210`.
    - `api/sefin.py` — `POST /SefinNacional/nfse` (`emitir_nfse`),
      `GET /SefinNacional/nfse/{chaveAcesso}` (`consultar_nfse`),
      `GET /SefinNacional/dps/{id}` (`consultar_dps`),
      `HEAD /SefinNacional/dps/{id}` (`verificar_dps`),
      `POST /SefinNacional/nfse/{chaveAcesso}/eventos` (`registrar_evento`) e
      `GET /SefinNacional/nfse/{chaveAcesso}/eventos/{tipoEvento}/{numSeqEvento}`
      (`consultar_evento`). O mesmo router é montado em `/SefinNacional` **e** `/API/SefinNacional`
      (preferido pelo contrato para troca simulador/real por configuração de URL base).
    - `api/adn.py` — `GET /contribuintes/DFe/{NSU}` (`distribuir_dfe_por_nsu`) e
      `GET /contribuintes/NFSe/{ChaveAcesso}/Eventos` (`distribuir_eventos_por_chave`).
    - `api/parametrizacao.py` — os 6 endpoints read-only sob `/parametrizacao/`
      (`convenio`, `aliquota`, `historicoaliquotas`, `regimes_especiais`, `retencoes`, `beneficio`).
  - **Orquestração e domínio que faltavam (dentro de `core/`):**
    - `core/use_cases.py` — orquestração fina (CQS): comando `EmitirNfse`/`RegistrarEvento`
      (parse → codec → xsd → assinatura → regras → persistir → devolver Ids/status) e consultas
      `GetNfse`/`ConsultarDps`/`ListarEventos`/`DistribuirDFe` (side-effect free, devolvem DTOs).
      Nunca retornam entidades de domínio à borda; nunca implementam regra de negócio.
    - `core/rules.py` (stdlib puro) — regras determinísticas do catálogo em `E####` aplicáveis ao
      fluxo do contribuinte: `E0004`, `E0006`, `E0008`, `E0014`, `E0015`, `E0084`, `E0112`,
      `E0120`, `E0121`, `E0128`, `E0625`, `E0812`, `E0822`, `E0823`, `E1289`, `E1831`,
      `E9996` (cada uma citando a fonte oficial de onde foi extraída; cenários configuráveis —
      `E0084`/`E0120`/`E0822`/`E0823` — dependem da parametrização municipal em `data/`).
    - `core/nfse.py` (stdlib puro) — builder da NFS-e: `infNFSe` + DPS assinada embutida +
      assinatura XMLDSig **do simulador** (enveloped, `Reference #Id`), herdando `@versao` da DPS e
      gerando chave com DV válido (reusa `core/ids.py` e `core/signature.py`).
    - `core/eventos.py` (stdlib puro) — `pedRegEvento` → evento: cancelamento `101101` e
      cancelamento por substituição `105102` (gerado também quando a DPS traz `subst`); demais
      tipos → erro "não suportado", documentado.
  - **Composition root e configuração:**
    - `config.py` — `Settings` dataclass (fonte única de configuração): porta, caminho do banco,
      diretórios de certificados e dos XSDs, modo mTLS, e o aceite configurável de DPS sem
      assinatura (Emissor Web / `E0717`).
    - `errors.py` — catálogo `E####` do contrato (subconjunto curado de 39 códigos) e a tradução
      domínio → JSON/resposta HTTP **na borda** (status e corpo por código); exceções de domínio
      continuam levantadas no core e apenas traduzidas aqui.
    - `app.py` — composition root único: `create_app(settings)` injeta store/validadores/signer/
      use cases nos routers.
    - `__main__.py` — CLI `--port --db --reset --no-mtls --certs-dir`.
  - **Dados estáticos (`data/`):** `municipios.json`, `servicos.json`, `parametrizacao.json` —
    subconjuntos usados pelos endpoints de parametrização e pelos cenários municipais configuráveis.
  - **mTLS e ambiente travado:** HTTPS com `ssl_cert_reqs=OPTIONAL` (sem certificado → resposta
    JSON `401`/`E2210`, jamais falha de handshake); sem validação de cadeia/validade, apenas a
    presença de CNPJ/CPF no OID (`E1209`); `--no-mtls` usa HTTP e infere o ator da DPS nos
    comandos, caindo no titular de `emitente.crt` nas consultas sem corpo. Toda
    resposta Sefin devolve `tipoAmbiente=2`, o ADN devolve `HOMOLOGACAO`, a NFS-e gerada usa
    `tpAmb=2`/`ambGer=2`; DPS com `tpAmb=1` → `E0006`.
  - **Testes (`.harness/rules/testing.md`):** unitários dos módulos puros (`rules`, `nfse`,
    `eventos`, `use_cases` com fakes dos ports), e integração da API via `httpx`/`TestClient`
    com SQLite temporário e certificados gerados — nunca mock do core.
- **Out of Scope:**
  - `scripts/gen_certs.py` e `scripts/gen_examples.py`, bem como `examples/` — feature seguinte
    (geradores).
  - Edição do contrato (`docs/nfse-nacional-simulador.openapi.yaml`) **já alinhada aos swaggers
    oficiais** (`docs/official/swagger/`): `E0042`/`E1263` incluídos, regexes de path/query
    removidas (formato é validado no core, não na borda), `tipoEvento` como enum oficial,
    `E999` → 400 (ADN) e `E1209` restrito à Sefin. Resta apenas a revisão residual das descrições
    `*_v1.01`/`E1235` ("conforme `@versao`"); a feature implementa **contra o contrato alinhado**.
  - Emissão plena no leiaute **1.02** (grupos obrigatórios de RTC/IBS-CBS, `finNFSe` etc.), que
    exige os novos anexos tributários — permanece de roadmap (`docs/baseline.md` §3.5). A DPS 1.02
    continua sendo **validada** contra o pacote 1.02; a geração de NFS-e cobre o caminho 1.01
    e não rebaixa silenciosamente 1.02 a 1.01.
  - CNC, manutenção municipal (POST de parâmetros), decisão judicial (bypass), DANFSe e
    distribuição municipal — explicitamente fora do contrato do contribuinte.
  - Verificação e2e global, meta de cobertura ≥80% e README final — fase final.

## 3. Architectural Impact
- **Target Modules/Files:** `src/nfse_sandbox/errors.py`, `config.py`, `app.py`, `__main__.py`;
  `src/nfse_sandbox/api/{__init__,models,sefin,adn,parametrizacao,deps}.py`;
  `src/nfse_sandbox/core/{use_cases,rules,nfse,eventos}.py`;
  `src/nfse_sandbox/data/{municipios,servicos,parametrizacao}.json`;
  testes espelhando `src/` em `tests/unit/` e `tests/integration/` (API via `httpx`/`TestClient`).
- **Contracts & Dependencies:**
  - Fonte normativa (read-only): `docs/nfse-nacional-simulador.openapi.yaml` (rotas, schemas,
    catálogo `E####`), `docs/notas-implementacao.md`, `docs/baseline.md`,
    `docs/official/xsd/1.01/` e `1.02/`.
  - Fluxo de dependências estritamente unidirecional `api → core` (teste de boundary de importação
    revalidado). `core/` não importa `api`, FastAPI nem pydantic; pydantic existe apenas em
    `api/models.py`.
  - Reusa os ports do `core/ports.py` e os adaptadores da 004 (`codec`, `xsd`, `signature`,
    `store`, `certs`) via injeção explícita no composition root — sem novas dependências de
    terceiros além das já presentes (`fastapi`, `uvicorn`, `httpx`, `cryptography`, `lxml`,
    `signxml`).
  - `errors.py` é o único ponto que converte exceções de domínio em resposta do contrato; routers
    permanecem finos (≤25 linhas) e sem `if` de regra de negócio.

## 4. Global Acceptance Criteria
- [x] As 14 operações do contrato estão expostas com os caminhos/verbos exatos, incluindo a
      montagem dupla `/SefinNacional` e `/API/SefinNacional`, e devolvem os status descritos no
      contrato (201/200/400/401/403/404/422) com corpos `camelCase` (Sefin) e `PascalCase` (ADN).
- [x] `emitir_nfse` executa o pipeline completo: decodifica (E1225/E1226/E1228/E1229), valida o
      pacote XSD por `@versao` (E1235), verifica assinatura (E0714/E0717/E0718), aplica as regras
      catálogo (E0004/E0006/E0008/E0014/E0015/E0084/E0112/E0120/E0121/E0128/E0625/E1289/E9996),
      valida o DV da chave/Id (`E1263`/`E0042`, via `ids.py`) e
      devolve `201` com `tipoAmbiente=2`, `chaveAcesso` de DV válido e `nfseXmlGZipB64` que valida
      contra o XSD NFSe — cada código coberto por teste.
- [x] `tpAmb=1` é rejeitado com `E0006` e nenhuma NFS-e é persistida; todas as respostas Sefin têm
      `tipoAmbiente=2` e o ADN devolve `HOMOLOGACAO` (ambiente travado, testado).
- [x] `consultar_nfse`/`consultar_dps`/`verificar_dps` devolvem os dados persistidos do SQLite e os
      status corretos (200/400/404), com `HEAD` sem corpo; o estado sobrevive a reinício do
      processo e é recriado com `--reset`.
- [x] `registrar_evento` cria cancelamento `101101` e substituição `105102` (inclusive gerado por
      `subst` na DPS), com E1831 (NFS-e inexistente), E0812 (autor ≠ titular do certificado),
      E0822/E0823 (prazo/valor via parametrização) e E0714; `consultar_evento` devolve por
      chave/tipo/sequencial.
- [x] `distribuir_dfe_por_nsu` devolve NFS-e/eventos a partir do NSU com NSU monotônico por
      inscrição (E2210/E2220/E2230), e `distribuir_eventos_por_chave` devolve a NFS-e e seus
      eventos; autorização por ator do certificado respeita E2240/E2241/E2243/E2244/E2245/E2246/
      E2247.
- [x] Os 6 endpoints de `/parametrizacao/` respondem read-only a partir de `data/` (sem escrita),
      devolvendo convênio/alíquota/histórico/regimes/retenções/benefício.
- [x] A extração de ator (CNPJ/CPF do OID `2.16.76.1.3.3`) funciona via mTLS; na Sefin, cert sem
      CNPJ/CPF → `E1209`; no ADN, ausência/sem OID → `E2210`; `--no-mtls` infere o ator da DPS (testado com
      certificados gerados por `certs/generate.py`).
- [x] Pydantic existe apenas em `api/models.py` e é convertido para dataclasses frozen antes do
      core; nenhum módulo `core/` importa `api`, FastAPI ou pydantic (teste de boundary de
      importação); regra de negócio reside em `core/rules.py`/`core/*`, nunca em routers/services.
- [x] `create_app(settings)` monta a aplicação por injeção explícita (composition root único) e a
      CLI `__main__.py` aceita `--port --db --reset --no-mtls --certs-dir`; `uv run task
      lint`/`typecheck`/`test` limpos (`ruff` com `PLR0913`/`PLR0915`).
- [x] All `pre-commit` and `pre-push` sensors pass with zero errors.