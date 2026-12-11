# Feature: Atualização de baseline para o leiaute 1.02

## 1. Objective
O Sistema Nacional NFS-e publicou em 08/12/2026 o pacote **v1.02** (esquemas XSD, Anexo I e
Anexo II), que opera **em paralelo com o v1.01** em produção e altera normativamente a formação
do identificador da NFS-e e o tipo dos campos CNPJ. O repositório hoje só conhece o v1.01, e as
regras que a feature `002-extracao-regras` precisa extrair (algoritmo do dígito verificador,
enumeração de códigos de evento, canonicalização/assinatura) podem estar definidas apenas no
material novo. Objetivo: versionar o v1.02 com bytes íntegros, produzir o diff verificado
v1.01 → v1.02 e fixar **qual versão é o baseline do simulador**, destravando a continuação da 002.

## 2. Scope
- **In Scope:**
  - **Baixar e versionar o pacote XSD 1.02** em `docs/official/xsd/1.02/` a partir de
    `https://www.gov.br/nfse/pt-br/biblioteca/documentacao-tecnica/documentacao-atual/esquemas-xsd-v1.02-20261208.zip`,
    com bytes intactos (regra do repo: `docs/official/** -text`; verificação em nível de blob,
    `git show :<path> | cmp - <origem>` — não basta `diff` na árvore de trabalho).
  - **Baixar os anexos v1.02** — `ANEXO_I-SEFIN_ADN-DPS_NFSe-SNNFSe-v1.02` (20261210) e
    `ANEXO_II-SEFIN_ADN-PEDREGEVT_EVT-SNNFSe-v1.02` (20261208) — e **versioná-los** em
    `docs/official/anexos-layout/1.02/` (decisão de 2026-12-11: o repo passou a distribuir
    anexos/manuais/notas; antes só redistribuía XSDs e swaggers).
  - **Diff estrutural v1.01 → v1.02** documentado e verificado, no mínimo para: patterns de
    `TSIdNFSe` / `TSIdDPS` / `TSIdEvento` (letras?), `TSCNPJ` / `TSCPF` (numérico → caractere),
    `TSChaveNFSe`, enumeração de `TSCodigoEventoNFSe` (hoje 5 valores em 1.01 contra 16 elementos
    no choice de `tiposEventos`), posição de `ds:Signature` em `TCNFSe` / `TCDPS` / `TCEvento` /
    `TCPedRegEvt`, e conteúdo de `xmldsig-core-schema.xsd`.
  - **Reavaliar o patch conhecido** do pattern `TSSerieDPS` (`^0{0,4}\d{1,5}$` com âncoras literais
    em `tiposSimples_v1.01.xsd`:161): confirmar se o defeito persiste em 1.02 ou foi corrigido, e
    ajustar `docs/official/README.md` + `NOTICE` conforme o resultado.
  - **Decisão de baseline registrada** (documento em `docs/`): o simulador implementa 1.01, 1.02
    ou ambos — com a regra explícita de que `core/ids.py` precisará aceitar **dois formatos de
    chave** (layout antigo: `Cód.Num.(9)`; layout novo: `Série da DPS(5) + Cód. Aleat.(4)`
    alfanumérico) se 1.02 for adotado.
  - **Impacto no contrato do simulador**: revisar patterns (`^[0-9]{50}$`, `^DPS[0-9]{42}$`),
    campos de versão e o catálogo `E####` contra o v1.02; propor (sem aplicar nesta feature) as
    alterações necessárias em `docs/nfse-nacional-simulador.openapi.yaml`.
- **Out of Scope:** qualquer código de `core/`/`api/`/`certs/`; reescrever as regras já extraídas
  na 002 (a 002 retoma e consome o resultado daqui); alterar bytes dos pacotes 1.00/1.01 já
  versionados; editar o contrato nesta feature (proposta documentada, aplicação em ciclo próprio);
  subir dados reais de documentos fiscais para o repositório (política de sigilo vigente).

## 3. Architectural Impact
- **Target Modules/Files:** `docs/official/xsd/1.02/**` (novo), `docs/official/README.md`,
  `NOTICE`, `docs/notas-implementacao.md` (seções de fontes/baseline), `docs/baseline.md` (novo,
  ata da decisão). Anexos v1.02 versionados em `docs/official/anexos-layout/1.02/`.
- **Contracts & Dependencies:** fontes oficiais — `documentacao-atual` (produção em paralelo 1.01 e
  1.02), NT SE/CGNFS-e nº 009 v1.02 (23/10/2026) itens 2.1 (p. 3, CNPJ tipo C) e 2.17 (p. 23, nova
  formação do id). Consumidor direto: `specs/002-extracao-regras` (T02 DV, T03 assinatura,
  T04 eventos), hoje pausada em 1/5 porque a NT 009 **não** contém a palavra "módulo" nem
  "verificador" e o Anexo I v1.02 é o candidato para a fórmula do DV.
- **Ordem de execução:** esta feature **precede** a retomada da 002; ao término, `active.json`
  volta para `specs/002-extracao-regras`.

## 4. Global Acceptance Criteria
- [ ] `docs/official/xsd/1.02/` contém o pacote oficial completo, com verificação de integridade
      **em nível de blob** contra o zip baixado, e `docs/official/README.md` registra versão/data
      (v1.02, 20261208) e a origem.
- [ ] Os anexos v1.02 estão baixados e o **diff v1.01 → v1.02** está documentado item por item
      (patterns de Id, tipos de CNPJ/CPF, enumeração de eventos, posição de `ds:Signature`), cada
      achado com arquivo + linha/tipo verificado, sem inferência.
- [ ] O estado do patch `TSSerieDPS` está reavaliado em 1.02 e `docs/official/README.md` +
      `NOTICE` refletem a realidade (mantido, corrigido ou movido de arquivo).
- [ ] `docs/baseline.md` registra a decisão de versão-alvo do simulador com justificativa, a
      consequência para a formação da chave (um ou dois formatos) e as mudanças propostas no
      contrato — como proposta, sem editar o contrato.
- [ ] A 002 retoma com as lacunas respondidas ou com a ausência de regra declarada
      explicitamente (ex.: se o DV continuar sem fórmula escrita, isso fica dito, não chutado).
- [ ] Nenhum byte de `docs/official/xsd/1.00/` ou `1.01/` é alterado; nenhum código de negócio é
      adicionado; nenhum dado real de documento fiscal entra no repositório.
- [ ] All `pre-commit` and `pre-push` sensors pass with zero errors.
