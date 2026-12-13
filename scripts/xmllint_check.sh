#!/usr/bin/env bash
# Cross-check independente do corpus de exemplos contra os XSD oficiais via xmllint.
#
# Diferente de tests/integration/examples (que usa o resolver em memória de core/xsd.py),
# aqui quem valida é o libxml2 de sistema, sem nenhum código Python do projeto no caminho.
# Uso: scripts/xmllint_check.sh (exit 0 = todos os exemplos válidos; 1 = alguma falha).
#
# Roteamento: dps-102-numerica.xml -> DPS_v1.02.xsd e nfse-102-numerica.xml ->
# NFSe_v1.02.xsd, direto de docs/official/xsd/1.02/ (pacote limpo na origem). Todo o
# resto é 1.01: dps -> DPS, nfse -> NFSe, eventos/pedido-*.xml -> pedRegEvento,
# eventos/evento-*.xml -> evento.
#
# Pitfall: o pacote 1.01 traz o defeito TSSerieDPS em tiposSimples_v1.01.xsd
# (pattern "^0{0,4}\d{1,5}$" — âncoras e \d literais em regex XSD), que faz o xmllint
# rejeitar qualquer <serie>. O 1.01 é validado contra uma cópia temporária do pacote com
# o mesmo patch em memória de core/xsd.py (0{0,4}[0-9]{1,5}); docs/official/ nunca é
# reescrito. Se o defeito sumir da origem, o script falha alto em vez de patch cego.

set -euo pipefail

raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
xmllint="${XMLLINT:-/usr/bin/xmllint}"
dir_101="$raiz/docs/official/xsd/1.01"
dir_102="$raiz/docs/official/xsd/1.02"
defeito='^0{0,4}\d{1,5}$'
corrigido='0{0,4}[0-9]{1,5}'

if [[ ! -x "$xmllint" ]]; then
  echo "xmllint nao encontrado em '$xmllint' (defina XMLLINT=/caminho/para/xmllint)" >&2
  exit 2
fi

temporario="$(mktemp -d "${TMPDIR:-/tmp}/nfse-xmllint.XXXXXX")"
trap 'rm -rf "$temporario"' EXIT

cp "$dir_101"/*.xsd "$temporario"/
tipos_simples="$temporario/tiposSimples_v1.01.xsd"
ocorrencias="$(grep -Fo "$defeito" "$tipos_simples" | wc -l | tr -d ' ')"
if [[ "$ocorrencias" != "1" ]]; then
  echo "defeito TSSerieDPS esperado uma vez em $tipos_simples, encontrado $ocorrencias" >&2
  exit 2
fi
PERL_DEFEITO="$defeito" PERL_CORRIGIDO="$corrigido" \
  perl -0pi -e 's/\Q$ENV{PERL_DEFEITO}\E/$ENV{PERL_CORRIGIDO}/g' "$tipos_simples"

falhas=0
validados=0

validar() {
  local esquema="$1" arquivo="$2"
  if "$xmllint" --noout --schema "$esquema" "$arquivo" >/dev/null 2>"$temporario/erro"; then
    validados=$((validados + 1))
  else
    falhas=$((falhas + 1))
    echo "FALHA: ${arquivo#"$raiz"/} contra $(basename "$esquema")" >&2
    sed 's/^/  /' "$temporario/erro" >&2
  fi
}

for arquivo in "$raiz"/examples/dps/*.xml; do
  case "$(basename "$arquivo")" in
    dps-102-numerica.xml) validar "$dir_102/DPS_v1.02.xsd" "$arquivo" ;;
    *) validar "$temporario/DPS_v1.01.xsd" "$arquivo" ;;
  esac
done

for arquivo in "$raiz"/examples/nfse/*.xml; do
  case "$(basename "$arquivo")" in
    nfse-102-numerica.xml) validar "$dir_102/NFSe_v1.02.xsd" "$arquivo" ;;
    *) validar "$temporario/NFSe_v1.01.xsd" "$arquivo" ;;
  esac
done

for arquivo in "$raiz"/examples/eventos/*.xml; do
  case "$(basename "$arquivo")" in
    pedido-*.xml) validar "$temporario/pedRegEvento_v1.01.xsd" "$arquivo" ;;
    evento-*.xml) validar "$temporario/evento_v1.01.xsd" "$arquivo" ;;
    *)
      echo "FALHA: eventos sem roteamento conhecido: ${arquivo#"$raiz"/}" >&2
      falhas=$((falhas + 1))
      ;;
  esac
done

if [[ "$falhas" -gt 0 ]]; then
  echo "$falhas de $((validados + falhas)) arquivos falharam no xmllint" >&2
  exit 1
fi

echo "ok: $validados arquivos validados pelo xmllint"
