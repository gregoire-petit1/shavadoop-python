#!/bin/bash
# Script de test rapide pour vérifier l'environnement

USERNAME="petit-25"

echo "============================================================"
echo "Test d'Environnement Shavadoop"
echo "============================================================"
echo ""

# Test 1: Connectivité SSH
echo "1️⃣  Test SSH..."
if ssh -o ConnectTimeout=5 -o StrictHostKeyChecking=no ${USERNAME}@tp-1a201-22 "echo ok" &>/dev/null; then
    echo "  ✅ SSH fonctionne"
else
    echo "  ❌ SSH échoue - vérifie ta connexion VPN"
    exit 1
fi

# Test 2: Fichiers CommonCrawl
echo ""
echo "2️⃣  Test accès CommonCrawl..."
RESULT=$(ssh ${USERNAME}@tp-1a201-22 "ls /cal/commoncrawl/CC-MAIN-20231128083443-20231128113443-*.warc.wet 2>/dev/null | wc -l")
if [ "$RESULT" -gt 0 ]; then
    echo "  ✅ Trouvé $RESULT fichiers CommonCrawl"
else
    echo "  ⚠️  Aucun fichier CC-MAIN-20231128083443 trouvé"
    echo "     Vérification de la structure..."
    ssh ${USERNAME}@tp-1a201-22 "ls /cal/commoncrawl/*.warc.wet 2>/dev/null | head -5"
fi

# Test 3: Python disponible
echo ""
echo "3️⃣  Test Python..."
PY_VERSION=$(ssh ${USERNAME}@tp-1a201-22 "python3 --version 2>&1")
echo "  ✅ $PY_VERSION"

# Test 4: Script fetch_available_hosts.py
echo ""
echo "4️⃣  Test fetch_available_hosts.py..."
if [ -f "/Users/gregoirepetit/mapreduce-shuffle/fetch_available_hosts.py" ]; then
    echo "  ✅ Script trouvé"
    
    # Test scan rapide
    python3 /Users/gregoirepetit/mapreduce-shuffle/fetch_available_hosts.py \
        --min-hosts 3 --output /tmp/test_scan.txt --max-attempts 1 2>/dev/null
    
    if [ -f /tmp/test_scan.txt ]; then
        NUM_MACHINES=$(wc -l < /tmp/test_scan.txt)
        echo "  ✅ Scan réussi: $NUM_MACHINES machines disponibles"
        head -3 /tmp/test_scan.txt | while read machine; do
            echo "     - $machine"
        done
        rm /tmp/test_scan.txt
    else
        echo "  ⚠️  Scan a échoué"
    fi
else
    echo "  ⚠️  Script non trouvé, Option 1 ne fonctionnera pas"
    echo "     Utilise Option 2 (run_simple_ssh_only.sh) à la place"
fi

# Test 5: Connectivité vers plusieurs machines
echo ""
echo "5️⃣  Test connectivité multiple..."
WORKING=0
TESTED=0
for i in 22 23 24 25 26; do
    TESTED=$((TESTED+1))
    if ssh -o ConnectTimeout=3 -o StrictHostKeyChecking=no ${USERNAME}@tp-1a201-$i "echo ok" &>/dev/null; then
        WORKING=$((WORKING+1))
        echo "  ✅ tp-1a201-$i"
    else
        echo "  ❌ tp-1a201-$i"
    fi
done

echo ""
echo "  Résultat: $WORKING/$TESTED machines accessibles"

# Résumé
echo ""
echo "============================================================"
echo "Résumé"
echo "============================================================"

if [ $WORKING -ge 3 ]; then
    echo "✅ Environnement PRÊT!"
    echo ""
    echo "Tu peux lancer:"
    echo ""
    echo "  Option 1 (recommandé):"
    echo "    bash scripts/run_everything_on_tp.sh 3 5"
    echo ""
    echo "  Option 2 (fallback):"
    echo "    bash scripts/run_simple_ssh_only.sh 3 5"
else
    echo "⚠️  Environnement PARTIELLEMENT PRÊT"
    echo ""
    echo "Seulement $WORKING machines accessibles (besoin de 4 minimum)"
    echo ""
    echo "Solutions:"
    echo "  1. Réessayer plus tard quand plus de machines sont libres"
    echo "  2. Utiliser moins de workers:"
    echo "     bash scripts/run_simple_ssh_only.sh 2 5"
fi

echo ""
echo "============================================================"
