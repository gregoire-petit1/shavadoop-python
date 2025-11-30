#!/bin/bash
################################################################################
# Campaign Script - Scalable Amdahl Benchmarks
################################################################################
# Ce script lance une campagne complète de benchmarks Amdahl en utilisant
# orchestrate_from_local.py qui contourne les problèmes de SSH inter-machines TP.
#
# Usage:
#   ./scripts/campaign_scalable.sh
#
# Configuration via variables d'environnement (optionnel):
#   WORKERS_LIST="4 6 8 10 12"
#   NUM_SPLITS=10
#   ITERATIONS=3
################################################################################

set -euo pipefail

# ============================================================================
# Configuration par défaut (modifiable via variables d'environnement)
# ============================================================================

WORKERS_LIST="${WORKERS_LIST:-4 6 8 10 12}"
NUM_SPLITS="${NUM_SPLITS:-10}"
ITERATIONS="${ITERATIONS:-3}"
SSH_USER="${SSH_USER:-petit-25}"
REMOTE_DIR="${REMOTE_DIR:-~/shavadoop-python}"
PAUSE_BETWEEN_ITER="${PAUSE_BETWEEN_ITER:-30}"
PAUSE_BETWEEN_CONFIG="${PAUSE_BETWEEN_CONFIG:-45}"

# ============================================================================
# Initialisation
# ============================================================================

TIMESTAMP=$(date +%Y%m%d_%H%M%S)
CAMPAIGN_DIR="archive_results/campaign_${TIMESTAMP}"

echo "============================================================"
echo "Campagne Amdahl Scalable - ${TIMESTAMP}"
echo "============================================================"
echo "Workers configurations : ${WORKERS_LIST}"
echo "Splits                 : ${NUM_SPLITS}"
echo "Iterations per config  : ${ITERATIONS}"
echo "SSH User               : ${SSH_USER}"
echo "Remote directory       : ${REMOTE_DIR}"
echo "Results directory      : ${CAMPAIGN_DIR}"
echo "============================================================"
echo ""

# Créer le répertoire de campagne
mkdir -p "${CAMPAIGN_DIR}"

# Fichier de log global
CAMPAIGN_LOG="${CAMPAIGN_DIR}/campaign.log"
touch "${CAMPAIGN_LOG}"

echo "Logs de campagne dans: ${CAMPAIGN_LOG}"
echo ""

# ============================================================================
# Fonction pour logger
# ============================================================================

log() {
    local msg="[$(date '+%Y-%m-%d %H:%M:%S')] $*"
    echo "${msg}" | tee -a "${CAMPAIGN_LOG}"
}

# ============================================================================
# Fonction pour exécuter un run
# ============================================================================

run_benchmark() {
    local workers=$1
    local iter=$2
    local output_suffix="w${workers}_s${NUM_SPLITS}_i${iter}"
    local run_log="${CAMPAIGN_DIR}/run_${output_suffix}.log"
    
    log "═══════════════════════════════════════════════════════════"
    log "RUN: ${workers} workers, ${NUM_SPLITS} splits, iteration ${iter}/${ITERATIONS}"
    log "═══════════════════════════════════════════════════════════"
    
    # Utiliser le nouveau script simple qui lance tout depuis le Mac
    if bash scripts/run_simple_campaign.sh "${workers}" "${NUM_SPLITS}" \
        2>&1 | tee "${run_log}"; then
        
        log "✓ Succès: ${workers} workers, iteration ${iter}"
        echo "SUCCESS" > "${CAMPAIGN_DIR}/.status_${output_suffix}"
        return 0
    else
        local exit_code=$?
        log "✗ Échec: ${workers} workers, iteration ${iter} (code: ${exit_code})"
        echo "FAILED:${exit_code}" > "${CAMPAIGN_DIR}/.status_${output_suffix}"
        return ${exit_code}
    fi
}

# ============================================================================
# Boucle principale de campagne
# ============================================================================

TOTAL_RUNS=0
SUCCESS_RUNS=0
FAILED_RUNS=0

log "Début de la campagne..."
echo ""

for W in ${WORKERS_LIST}; do
    log ""
    log "════════════════════════════════════════════════════════════"
    log "Configuration: ${W} workers, ${NUM_SPLITS} splits"
    log "════════════════════════════════════════════════════════════"
    log ""
    
    for iter in $(seq 1 ${ITERATIONS}); do
        TOTAL_RUNS=$((TOTAL_RUNS + 1))
        
        log ""
        log "── Itération ${iter}/${ITERATIONS} (total: run ${TOTAL_RUNS}) ──"
        log ""
        
        if run_benchmark "${W}" "${iter}"; then
            SUCCESS_RUNS=$((SUCCESS_RUNS + 1))
        else
            FAILED_RUNS=$((FAILED_RUNS + 1))
            log "⚠️  Échec détecté, mais on continue..."
        fi
        
        # Pause entre itérations (sauf la dernière d'une config)
        if [ ${iter} -lt ${ITERATIONS} ]; then
            log "Pause ${PAUSE_BETWEEN_ITER}s avant prochaine itération..."
            sleep ${PAUSE_BETWEEN_ITER}
        fi
    done
    
    # Pause entre configurations (sauf la dernière)
    LAST_WORKER=$(echo ${WORKERS_LIST} | awk '{print $NF}')
    if [ "${W}" != "${LAST_WORKER}" ]; then
        log ""
        log "Pause ${PAUSE_BETWEEN_CONFIG}s avant prochaine configuration..."
        sleep ${PAUSE_BETWEEN_CONFIG}
    fi
done

# ============================================================================
# Résumé final
# ============================================================================

log ""
log "════════════════════════════════════════════════════════════"
log "✓ Campagne terminée !"
log "════════════════════════════════════════════════════════════"
log "Runs totaux   : ${TOTAL_RUNS}"
log "Réussis       : ${SUCCESS_RUNS}"
log "Échoués       : ${FAILED_RUNS}"
log "Résultats dans: ${CAMPAIGN_DIR}"
log "════════════════════════════════════════════════════════════"
log ""

# ============================================================================
# Génération du résumé des résultats
# ============================================================================

log "Génération du résumé des performances..."

python3 - "${CAMPAIGN_DIR}" << 'PYTHON_SUMMARY'
import json
import glob
import sys
import re
from pathlib import Path
from collections import defaultdict

campaign_dir = sys.argv[1]
log_files = sorted(glob.glob(f"{campaign_dir}/run_*.log"))

print(f"\n{'='*70}")
print(f"📊 RÉSUMÉ DES PERFORMANCES")
print(f"{'='*70}\n")

# Structure: {workers: [durations]}
perf_data = defaultdict(list)
errors = []

for log_file in log_files:
    # Extraire workers et iteration du nom de fichier
    stem = Path(log_file).stem  # run_w4_s10_i1
    match = re.search(r'w(\d+)_s(\d+)_i(\d+)', stem)
    
    if not match:
        continue
    
    workers = match.group(1)
    splits = match.group(2)
    iteration = match.group(3)
    
    # Chercher la durée dans le log
    try:
        with open(log_file, 'r') as f:
            content = f.read()
            
            # Chercher "TOTAL: XXXs" ou "Job completed in XXXs"
            total_match = re.search(r'TOTAL:\s+(\d+\.?\d*)s', content)
            if not total_match:
                total_match = re.search(r'Job completed in (\d+\.?\d*)s', content)
            
            if total_match:
                duration = float(total_match.group(1))
                perf_data[f"{workers}w"].append(duration)
            else:
                errors.append(f"{stem}: durée non trouvée")
    except Exception as e:
        errors.append(f"{stem}: {str(e)}")

# Afficher les résultats
if perf_data:
    print(f"{'Config':<8} {'Moyenne':<10} {'Min':<10} {'Max':<10} {'Écart-type':<12} {'Runs':<6}")
    print(f"{'-'*70}")
    
    for config in sorted(perf_data.keys(), key=lambda x: int(x.replace('w', ''))):
        durations = perf_data[config]
        n = len(durations)
        
        if n > 0:
            avg = sum(durations) / n
            min_d = min(durations)
            max_d = max(durations)
            
            # Calcul écart-type
            if n > 1:
                variance = sum((x - avg) ** 2 for x in durations) / (n - 1)
                std_dev = variance ** 0.5
                std_str = f"{std_dev:.1f}s"
            else:
                std_str = "N/A"
            
            print(f"{config:<8} {avg:>8.1f}s  {min_d:>8.1f}s  {max_d:>8.1f}s  {std_str:<12} {n:<6}")
else:
    print("⚠️  Aucune donnée de performance trouvée dans les logs")

# Afficher les erreurs
if errors:
    print(f"\n{'='*70}")
    print("⚠️  ERREURS DÉTECTÉES:")
    print(f"{'='*70}")
    for err in errors:
        print(f"  - {err}")

print(f"\n{'='*70}")
print(f"Campagne: {campaign_dir}")
print(f"{'='*70}\n")
PYTHON_SUMMARY

log ""
log "✓ Résumé généré avec succès"
log ""

# ============================================================================
# Instructions finales
# ============================================================================

echo ""
echo "════════════════════════════════════════════════════════════"
echo "📁 FICHIERS GÉNÉRÉS"
echo "════════════════════════════════════════════════════════════"
echo "Répertoire    : ${CAMPAIGN_DIR}"
echo "Log global    : ${CAMPAIGN_LOG}"
echo "Logs détaillés: ${CAMPAIGN_DIR}/run_*.log"
echo "════════════════════════════════════════════════════════════"
echo ""

if [ ${FAILED_RUNS} -gt 0 ]; then
    echo "⚠️  Attention: ${FAILED_RUNS} run(s) ont échoué"
    echo "   Vérifiez les logs pour plus de détails"
    echo ""
    exit 1
else
    echo "✓ Tous les runs ont réussi !"
    echo ""
    exit 0
fi
