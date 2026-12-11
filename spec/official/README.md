# Material oficial — spec/official/

> ⚠️ Os arquivos deste diretório **NÃO são cobertos pela licença MIT** do repositório
> (ver [LICENSE](../../LICENSE) e [NOTICE](../../NOTICE)). São material do governo
> brasileiro, redistribuído apenas como referência técnica para desenvolvimento de
> integrações. Consulte os termos originais em <https://www.gov.br/nfse/pt-br/biblioteca/documentacao-tecnica>.

## Procedência

| Conteúdo | Origem | Versão / data |
|---|---|---|
| `swagger/` (5 JSONs) | Swaggers oficiais da produção restrita: Sefin Nacional, ADN Contribuinte, ADN Parâmetros Municipais, ADN Município, ADN Recepção | Exemplos datados de 30/11/2026 |
| `xsd/1.00/` (10 XSDs) | Pacote de esquemas oficial, versão 1.00 | anterior à NT 009 |
| `xsd/1.01/` (10 XSDs) | Pacote de esquemas oficial, versão 1.01 (NT 009, 20/10/2026) | fevereiro/2026 |

- Fonte pública: <https://www.gov.br/nfse/pt-br/biblioteca/documentacao-tecnica>
- Cópias locais de trabalho: `~/Documents/Thorgus/NFSe/docs/EsquemasXSD/Schemas` (manuais/anexos referenciados no NOTICE, não redistribuídos).
- Os XSDs foram copiados **com bytes intactos** (verificado com `diff -r` contra a origem em 2026-12-11).
- `adn-municipio.json` e `adn-recepcao.json` estão fora do escopo do simulador (ver contrato), mantidos apenas como referência.

## Patch documentado (aplicado somente em memória)

Único defeito confirmado nos XSDs oficiais (grep em ambos os pacotes):

- **Arquivo:** `xsd/1.01/tiposSimples_v1.01.xsd`, linha 161 — simpleType `TSSerieDPS`.
- **Pattern oficial:** `^0{0,4}\d{1,5}$` — em regex XSD, `^` e `$` são **literais**,
  tornando o pattern impossível de casar (toda série seria rejeitada).
- **Correção em runtime:** no carregamento (`core/xsd.py`, fase 3), substituir em memória
  por `0{0,4}\d{1,5}`. Os arquivos em disco permanecem intactos.
- Registrado também no [NOTICE](../../NOTICE) e no `PLANO.md` (decisão técnica 1).

## Regras de uso

1. Nunca editar os arquivos deste diretório — correções são sempre em memória, documentadas aqui.
2. Atualizações de versão oficial entram como novos diretórios (`xsd/1.02/`), preservando o histórico.
3. O contrato do simulador (`docs/nfse-nacional-simulador.openapi.yaml`) é a fonte de verdade
   do comportamento; os swaggers/XSDs aqui são a referência oficial conferida operação a operação.