#!/bin/bash
# Test rapide de connectivité SSH pour trouver les bonnes machines

SSH_USER="petit-25"
HOSTS_FILE="${1:-available_hosts.txt}"

echo "Test de connectivité SSH..."
echo "======================================"

WORKING_HOSTS=()
FAILED_HOSTS=()

while IFS= read -r host; do
    [[ -z "$host" || "$host" =~ ^# ]] && continue
    
    printf "%-20s " "$host"
    
    if timeout 5 ssh -o ConnectTimeout=3 -o StrictHostKeyChecking=no \
        -o BatchMode=yes ${SSH_USER}@${host} "echo OK" >/dev/null 2>&1; then
        echo "✓ OK"
        WORKING_HOSTS+=("$host")
    else
        echo "✗ FAIL"
        FAILED_HOSTS+=("$host")
    fi
done < "$HOSTS_FILE"

echo ""
echo "======================================"
echo "Résumé:"
echo "  Fonctionnelles: ${#WORKING_HOSTS[@]}"
echo "  En échec: ${#FAILED_HOSTS[@]}"
echo ""

if [ ${#WORKING_HOSTS[@]} -gt 0 ]; then
    echo "Machines fonctionnelles (premières 20):"
    for i in "${!WORKING_HOSTS[@]}"; do
        [ $i -ge 20 ] && break
        echo "  ${WORKING_HOSTS[$i]}"
    done
fi

echo ""

if [ ${#FAILED_HOSTS[@]} -gt 0 ]; then
    echo "Blacklist suggérée:"
    echo "BLACKLIST=\"${FAILED_HOSTS[*]}\""
fi
