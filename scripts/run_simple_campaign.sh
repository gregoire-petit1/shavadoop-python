#!/bin/bash
################################################################################
# Simple Campaign Runner - Version Mac → TP
################################################################################
# Lance des benchmarks sur le cluster TP depuis votre Mac
# Utilise available_hosts.txt pour sélectionner les machines
################################################################################

set -euo pipefail

# Configuration
NUM_WORKERS=${1:-4}
NUM_SPLITS=${2:-10}
SSH_USER="petit-25"
PROJECT_ROOT="/Users/gregoirepetit/shavadoop-python"
MASTER_PORT=19025

# Blacklist des machines problématiques (séparées par des espaces)
# tp-1a201-00: Workers ne se connectent pas (problème réseau/NFS)
# tp-1a207-03, tp-1a207-06: Crash pendant REDUCE
# Ajoutez d'autres machines ici si nécessaire
BLACKLIST="${BLACKLIST:-tp-1a201-00 tp-1a207-03 tp-1a207-06}"

# Couleurs
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

log_info() { echo -e "${GREEN}[INFO]${NC} $*"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $*"; }
log_error() { echo -e "${RED}[ERROR]${NC} $*"; }

# ============================================================================
# Sélection des machines
# ============================================================================

log_info "Sélection des machines depuis available_hosts.txt..."

if [[ ! -f "${PROJECT_ROOT}/available_hosts.txt" ]]; then
    log_error "Fichier available_hosts.txt introuvable"
    exit 1
fi

# Lire les N+1 premières machines (master + workers)
NEEDED=$((NUM_WORKERS + 1))
ALL_HOSTS=()
while IFS= read -r line; do
    [[ -z "$line" || "$line" =~ ^# ]] && continue
    
    # Vérifier si dans la blacklist
    skip=false
    for blacklisted in $BLACKLIST; do
        if [[ "$line" == "$blacklisted" ]]; then
            log_warn "Machine blacklistée ignorée: $line"
            skip=true
            break
        fi
    done
    
    [[ "$skip" == true ]] && continue
    ALL_HOSTS+=("$line")
done < "${PROJECT_ROOT}/available_hosts.txt"

if [[ ${#ALL_HOSTS[@]} -lt $NEEDED ]]; then
    log_error "Pas assez de machines dans available_hosts.txt (besoin: $NEEDED, trouvé: ${#ALL_HOSTS[@]})"
    exit 1
fi

MASTER_MACHINE="${ALL_HOSTS[0]}"
WORKER_MACHINES=("${ALL_HOSTS[@]:1:$NUM_WORKERS}")

log_info "Master: ${MASTER_MACHINE}"
for i in "${!WORKER_MACHINES[@]}"; do
    log_info "Worker-$((i+1)): ${WORKER_MACHINES[$i]}"
done

# Récupérer l'IP du master
log_info "Récupération IP du master..."
MASTER_IP=$(ssh -o ConnectTimeout=10 -o StrictHostKeyChecking=no ${SSH_USER}@${MASTER_MACHINE} "hostname -I | awk '{print \$1}'" 2>/dev/null)

if [[ -z "$MASTER_IP" ]]; then
    log_error "Impossible de récupérer l'IP du master"
    exit 1
fi

log_info "Master IP: ${MASTER_IP}"

# ============================================================================
# Déploiement
# ============================================================================

log_info "Création de l'archive..."
cd "${PROJECT_ROOT}"
COPYFILE_DISABLE=1 tar czf /tmp/shavadoop_deploy.tar.gz \
    src scripts config requirements.txt setup.py 2>/dev/null

log_info "Déploiement sur le master..."
scp -o ConnectTimeout=15 -o StrictHostKeyChecking=no \
    /tmp/shavadoop_deploy.tar.gz ${SSH_USER}@${MASTER_MACHINE}:~/ >/dev/null 2>&1

ssh -o ConnectTimeout=15 -o StrictHostKeyChecking=no ${SSH_USER}@${MASTER_MACHINE} \
    "mkdir -p ~/shavadoop-python && tar xzf ~/shavadoop_deploy.tar.gz -C ~/shavadoop-python && rm ~/shavadoop_deploy.tar.gz" \
    2>/dev/null

rm /tmp/shavadoop_deploy.tar.gz

log_info "✓ Code déployé"

# Attendre propagation NFS
log_info "Attente propagation NFS (5s)..."
sleep 5

# ============================================================================
# Lancement des workers DEPUIS VOTRE MAC
# ============================================================================

log_info "Lancement des workers depuis le Mac..."

WORKER_PIDS=()
for i in "${!WORKER_MACHINES[@]}"; do
    MACHINE="${WORKER_MACHINES[$i]}"
    WORKER_ID="worker-$((i+1))"
    CONTROL_PORT=$((15025 + i))
    SHUFFLE_PORT=$((20025 + i))
    
    log_info "  Démarrage ${WORKER_ID} sur ${MACHINE}..."
    
    # Kill process existants
    ssh -o ConnectTimeout=10 -o StrictHostKeyChecking=no ${SSH_USER}@${MACHINE} \
        "pkill -f 'worker.worker' || true" 2>/dev/null || true
    
    # Lancer le worker en arrière-plan
    ssh -o ConnectTimeout=10 -o StrictHostKeyChecking=no ${SSH_USER}@${MACHINE} \
        "cd ~/shavadoop-python && nohup python3 -m src.worker.worker \
            --worker-id ${WORKER_ID} \
            --master-host ${MASTER_IP} \
            --master-port ${MASTER_PORT} \
            --control-port ${CONTROL_PORT} \
            --shuffle-port ${SHUFFLE_PORT} \
            > worker_${WORKER_ID}.log 2>&1 &" 2>/dev/null &
    
    WORKER_PIDS+=($!)
    sleep 2  # Rate limiting
done

log_info "✓ Tous les workers lancés"
log_info "Attente initialisation (10s)..."
sleep 10

# ============================================================================
# Création du script de job
# ============================================================================

log_info "Création du script de job..."

cat > /tmp/run_benchmark_job.py << 'EOPY'
#!/usr/bin/env python3
import sys
import time
import threading
import glob

sys.path.insert(0, './src')
from master.master import Master

print("=" * 70)
print("BENCHMARK SHAVADOOP")
print("=" * 70)
print(f"Workers: __NUM_WORKERS__")
print(f"Splits: __NUM_SPLITS__")
print("=" * 70)
print()

print("Démarrage master...")
master = Master(port=__MASTER_PORT__)
t = threading.Thread(target=master.start_server, daemon=True)
t.start()
time.sleep(3)

print("Attente connexion des workers...")
# Attente flexible : max 120s au lieu de 60s
for attempt in range(40):
    if len(master.workers) >= __NUM_WORKERS__:
        print(f"✓ {len(master.workers)} workers connectés!")
        break
    if attempt % 5 == 0:
        print(f"  {len(master.workers)}/__NUM_WORKERS__ workers... (attente {attempt*3}s)")
    time.sleep(3)
else:
    print(f"✗ TIMEOUT: seulement {len(master.workers)}/__NUM_WORKERS__ workers")
    sys.exit(1)

print()
print("Workers connectés:")
for wid, info in master.workers.items():
    print(f"  - {wid} @ {info.host}")
print()

# Sélection des fichiers
available_files = sorted(glob.glob("/cal/commoncrawl/*.warc.wet"))
if len(available_files) < __NUM_SPLITS__:
    print(f"⚠️  Seulement {len(available_files)} fichiers (demandé: __NUM_SPLITS__)")
    splits = available_files
else:
    splits = available_files[:__NUM_SPLITS__]

print(f"Fichiers: {[f.split('/')[-1] for f in splits]}")
print()
print("=" * 70)
print("LANCEMENT DU JOB...")
print("=" * 70)

start_time = time.time()
result = master.run_job(f"wc_{int(time.time())}", "wordcount", splits, {})

if not result:
    print("✗ ÉCHEC DU JOB")
    sys.exit(1)

elapsed = time.time() - start_time

print()
print("=" * 70)
print("✓ JOB TERMINÉ")
print("=" * 70)
print()
print(f"Timings:")
print(f"  Map:       {result.t_map:>8.2f}s")
print(f"  Shuffle:   {result.t_shuffle:>8.2f}s")
print(f"  Reduce:    {result.t_reduce:>8.2f}s")
print(f"  ───────────────────────")
print(f"  TOTAL:     {result.t_total:>8.2f}s")

if __NUM_WORKERS__ > 1:
    ideal_time = result.t_total / __NUM_WORKERS__
    speedup = result.t_map / result.t_total if result.t_total > 0 else 0
    efficiency = speedup / __NUM_WORKERS__ * 100
    print(f"  Speedup:      {speedup:.2f}x")
    print(f"  Efficiency:   {efficiency:.1f}%")

print()
print(f"Résultats:")
print(f"  Mots uniques: {result.total_unique_keys:>12,}")
print(f"  Total mots:   {result.total_count:>12,}")
print()
print(f"Top 10 mots:")
for i, (word, count) in enumerate(result.top_words[:10], 1):
    print(f"  {i:2d}. {word:<20} {count:>12,}")
print()

# Détection des langues
try:
    from worker.lang_detector import detect_language_in_files, LANGUAGE_NAMES
    print("Langues détectées (échantillon):")
    lang_counts = detect_language_in_files(splits, sample_size=200, sample_length=200)
    
    # Trier par fréquence
    sorted_langs = sorted(lang_counts.items(), key=lambda x: x[1], reverse=True)
    
    for i, (code, count) in enumerate(sorted_langs[:5], 1):
        name = LANGUAGE_NAMES.get(code, code)
        print(f"  {i:2d}. {code:<8} {name:<25} {count:>6} échantillons")
    print()
except Exception as e:
    print(f"Langues: Non disponible ({e})")
    print()

print("=" * 70)
EOPY

# Remplacer les variables
sed -e "s/__NUM_WORKERS__/${NUM_WORKERS}/g" \
    -e "s/__NUM_SPLITS__/${NUM_SPLITS}/g" \
    -e "s/__MASTER_PORT__/${MASTER_PORT}/g" \
    /tmp/run_benchmark_job.py > /tmp/run_benchmark_final.py

# Copier vers master
scp -o ConnectTimeout=15 -o StrictHostKeyChecking=no \
    /tmp/run_benchmark_final.py ${SSH_USER}@${MASTER_MACHINE}:~/shavadoop-python/run_job.py \
    >/dev/null 2>&1

log_info "✓ Script de job prêt"

# ============================================================================
# Exécution du job
# ============================================================================

echo ""
echo "============================================================"
echo "EXÉCUTION DU BENCHMARK"
echo "============================================================"
echo ""

# Exécuter le job sur le master
ssh -o ConnectTimeout=30 -o StrictHostKeyChecking=no -t \
    ${SSH_USER}@${MASTER_MACHINE} \
    "cd ~/shavadoop-python && python3 run_job.py"

EXIT_CODE=$?

echo ""
echo "============================================================"
if [[ $EXIT_CODE -eq 0 ]]; then
    log_info "✓ BENCHMARK TERMINÉ AVEC SUCCÈS"
else
    log_error "✗ ÉCHEC DU BENCHMARK (code: $EXIT_CODE)"
fi
echo "============================================================"
echo ""

# Nettoyage
rm -f /tmp/run_benchmark_job.py /tmp/run_benchmark_final.py

exit $EXIT_CODE
