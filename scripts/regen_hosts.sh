#!/bin/bash
# Génère un fichier d'hôtes depuis l'API TP avec filtre de salle et blacklist locale.
# Variables :
#   PREFIX     : préfixe de salle (ex: tp-1a207). Vide = aucune restriction.
#   LIMIT      : nombre max de machines (défaut 20).
#   BLACKLIST  : hôtes à exclure (séparés par espaces).
#   OUT        : fichier de sortie (défaut /tmp/tp_hosts_sel.txt).
#
# Exemple :
#   PREFIX=tp-1a207 LIMIT=20 BLACKLIST="tp-1a207-01 tp-1a207-04" \
#     bash scripts/regen_hosts.sh

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT=${OUT:-/tmp/tp_hosts_sel.txt}
PREFIX=${PREFIX:-}
LIMIT=${LIMIT:-20}
BLACKLIST=${BLACKLIST:-}

PREFIX_ARGS=()
if [[ -n "$PREFIX" ]]; then
  PREFIX_ARGS+=(--prefix "$PREFIX")
fi

python3 "$PROJECT_ROOT/scripts/update_nodes_tp.py" \
  "${PREFIX_ARGS[@]}" \
  --limit "$LIMIT" \
  --output "$OUT"

# Appliquer la blacklist
if [[ -n "$BLACKLIST" ]]; then
  tmp=$(mktemp)
  cp "$OUT" "$tmp"
  > "$OUT"
  while IFS= read -r h; do
    skip=0
    for b in $BLACKLIST; do
      if [[ "$h" == "$b" ]]; then
        skip=1
        break
      fi
    done
    [[ $skip -eq 0 ]] && echo "$h" >> "$OUT"
  done < "$tmp"
  rm -f "$tmp"
fi

echo "[regen_hosts] Liste finale (${OUT}):"
cat "$OUT"
