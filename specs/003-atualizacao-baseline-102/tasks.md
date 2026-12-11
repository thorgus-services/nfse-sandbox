# Task Plan: Atualização de baseline para o leiaute 1.02

- **Spec:** `./spec.md`
- **Design:** N/A

## Tasks
- [x] **T01:** Baixar e versionar pacote XSD 1.02 em `docs/official/xsd/1.02/`
  - **Files:** `docs/official/xsd/1.02/**` (10 XSDs), `docs/official/README.md`
  - **Acceptance:**
    - Pacote baixado de `https://www.gov.br/nfse/pt-br/biblioteca/documentacao-tecnica/documentacao-atual/esquemas-xsd-v1.02-20261208.zip` e extraído.
    - Integridade verificada em nível de blob: `git show :docs/official/xsd/1.02/<file> | cmp - <zip-extracted-file>` para cada XSD, sem diferenças.
    - `docs/official/README.md` atualizado com nova linha na tabela de procedência: `xsd/1.02/`, origem, versão/data (v1.02, 20261208).
    - Nenhum byte de `xsd/1.00/` ou `xsd/1.01/` alterado.

- [x] **T02:** Baixar e versionar anexos v1.02
  - **Files:** `docs/official/anexos-layout/1.02/ANEXO_I-SEFIN_ADN-DPS_NFSe-SNNFSe-v1.02.*`, `ANEXO_II-SEFIN_ADN-PEDREGEVT_EVT-SNNFSe-v1.02.*`
  - **Acceptance:**
    - ANEXO_I v1.02 (20261210) e ANEXO_II v1.02 (20261208) baixados da documentação oficial.
    - Metadados registrados: nome exato do arquivo, data de publicação, URL de origem, tamanho em bytes.
    - Arquivos versionados em `docs/official/anexos-layout/1.02/` (decisão de 2026-12-11 de distribuir anexos no repo).

- [x] **T03:** Diff estrutural v1.01 → v1.02 e reavaliação do patch TSSerieDPS
  - **Files:** `docs/official/README.md`, `NOTICE`
  - **Acceptance:**
    - Diff item a item documentado e verificado com arquivo + linha/tipo, no mínimo para:
      - Patterns de `TSIdNFSe`, `TSIdDPS`, `TSIdEvento` em ambos os pacotes (presença de letras no pattern?).
      - Tipos `TSCNPJ` e `TSCPF` (numérico → caractere, conforme NT 009 v1.02 item 2.1).
      - `TSChaveNFSe`: mudanças na formação (posições 1–50), especialmente `Cód.Num.(9)` → `Série DPS(5) + Cód. Aleat.(4)` alfanumérico.
      - Enumeração de `TSCodigoEventoNFSe` (v1.01 = 5 valores) contra `tiposEventos` em v1.02 (16 elementos no choice).
      - Posição de `ds:Signature` em `TCNFSe`, `TCDPS`, `TCEvento`, `TCPedRegEvt`.
      - Conteúdo de `xmldsig-core-schema.xsd` (comparação binária ou diff textual).
    - Patch `TSSerieDPS` reavaliado em `tiposSimples_v1.02.xsd`: seção de patch em `docs/official/README.md` atualizada (mantido, corrigido ou movido de arquivo).
    - Se o patch deixar de existir em 1.02, `NOTICE` ajustado para refletir a nova realidade.
    - Cada achado documentado, sem inferência — quando uma regra não existe, declara-se explicitamente.

- [x] **T04:** Registrar decisão de baseline e impacto no contrato do simulador
  - **Files:** `docs/baseline.md` (novo)
  - **Acceptance:**
    - Documento criado com: versão-alvo do simulador (1.01, 1.02 ou ambos), justificativa baseada nos achados de T03.
    - Consequência explícita para formação da chave: se 1.02 for adotado, `core/ids.py` precisará aceitar dois formatos (layout antigo e novo alfanumérico).
    - Revisão documentada dos patterns do contrato (`docs/nfse-nacional-simulador.openapi.yaml`): `^[0-9]{50}$`, `^DPS[0-9]{42}$`, campos de versão (`versao`), catálogo `E####` — contra o v1.02.
    - Mudanças propostas listadas como proposta, sem editar o contrato nesta feature.
    - A 002 fica destravada: as lacunas (DV, eventos, assinatura) têm resposta ou a ausência de regra declarada explicitamente.
    - All `pre-commit` sensors pass.