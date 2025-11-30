# 🔧 Dépannage - Shavadoop

## ❌ Problème 1 : `ssh: Connection refused`

### Cause
Le serveur SSH a temporairement bloqué les connexions (protection anti-flood).

### Solution

**1. Attendre 2-5 minutes** que le serveur se rétablisse.

**2. Tester la connexion** :
```bash
ssh petit-25@tp-1a201-22 echo "OK"
```

**3. Relancer avec moins de workers** :
```bash
./scripts/run_simple_campaign.sh 3 10
```

---

## ❌ Problème 2 : Pas assez de machines disponibles

### Solution

Régénérer la liste avec une autre salle :

```bash
python3 scripts/scan_available_machines.py --room 1a207 --min-machines 10 --allow-remote --output available_hosts.txt
```

Salles disponibles : `1a201`, `1a207`, `1a226`

---

## ❌ Problème 3 : Workers ne se connectent pas au master

### Diagnostic

Vérifier les logs d'un worker :
```bash
ssh petit-25@tp-1a201-23 "tail -100 ~/shavadoop-python/worker_*.log"
```

### Solutions

**A. Tuer les anciens processus workers**
```bash
# Sur une machine spécifique
ssh petit-25@tp-1a201-23 "pkill -f worker.worker"

# Sur toutes les machines du fichier
for host in $(cat available_hosts.txt); do
    ssh petit-25@$host "pkill -f worker.worker" 2>/dev/null || true
done
```

**B. Vérifier la blacklist**
Éditer `scripts/run_simple_campaign.sh` ligne ~22 et retirer les machines problématiques.

**C. Augmenter le timeout**
Dans `run_simple_campaign.sh`, modifier :
```bash
MAX_RETRIES=50  # au lieu de 40
RETRY_DELAY=3
```

---

## ❌ Problème 4 : Ports déjà utilisés

### Symptôme
```
Error: Address already in use (port 19025)
```

### Solution

**Trouver et tuer le processus** :
```bash
# Sur le master
ssh petit-25@tp-1a201-22 "lsof -ti :19025 | xargs kill -9"

# Ou tuer tous les processus Python
ssh petit-25@tp-1a201-22 "pkill -f 'python.*master'"
```

---

## ❌ Problème 5 : Erreur NFS / Fichier introuvable

### Symptôme
```
FileNotFoundError: /cal/commoncrawl/...
```

### Solution

**Vérifier l'accès NFS** :
```bash
ssh petit-25@tp-1a201-22 "ls /cal/commoncrawl/CC-MAIN-*.warc.wet | head -5"
```

Si vide, vérifier que vous êtes bien sur les machines TP.

---

## ❌ Problème 6 : Campagne s'arrête brutalement

### Causes possibles

1. **Machine crash** : Vérifier les logs dans `archive_results/campaign_*/`
2. **Timeout réseau** : Augmenter `PAUSE_BETWEEN_ITER` et `PAUSE_BETWEEN_CONFIG`
3. **Blacklist incomplète** : Ajouter les machines instables dans `run_simple_campaign.sh`

### Solution

Relancer la campagne avec les configurations manquantes :
```bash
WORKERS_LIST="6 8 10" ITERATIONS=3 ./scripts/campaign_scalable.sh
```

---

## 🔍 Commandes de diagnostic

### Vérifier que les workers tournent

```bash
# Sur une machine spécifique
ssh petit-25@tp-1a201-23 "ps aux | grep worker"

# Sur toutes les machines
for host in $(cat available_hosts.txt | head -5); do
    echo "=== $host ==="
    ssh petit-25@$host "ps aux | grep worker" 2>/dev/null || echo "Non accessible"
done
```

### Voir les logs en temps réel

```bash
# Log de la campagne
tail -f archive_results/campaign_*/campaign.log

# Log d'un run spécifique
tail -f archive_results/campaign_*/run_w4_s10_i1.log

# Log d'un worker sur le cluster
ssh petit-25@tp-1a201-23 "tail -f ~/shavadoop-python/worker_*.log"
```

### Nettoyer complètement le cluster

```bash
# Tuer tous les processus sur toutes les machines
for host in $(cat available_hosts.txt); do
    ssh petit-25@$host "pkill -9 -f 'python.*worker'; pkill -9 -f 'python.*master'" 2>/dev/null || true
    echo "Nettoyé: $host"
done
```

---

## 💡 Bonnes pratiques

1. **Toujours commencer par un test rapide** :
   ```bash
   ./scripts/run_simple_campaign.sh 3 10
   ```

2. **Scanner les machines avant chaque campagne** :
   ```bash
   python3 scripts/scan_available_machines.py --room 1a201 --min-machines 15 --allow-remote --output available_hosts.txt
   ```

3. **Respecter les pauses** entre les runs (30-60 secondes) pour éviter les interférences

4. **Vérifier les logs** en cas d'échec avant de relancer

5. **Mettre à jour la blacklist** avec les machines problématiques

---

## 📞 Aide supplémentaire

- **CAMPAIGN_GUIDE.md** : Guide complet des campagnes
- **README.md** : Documentation technique générale
- **Logs** : `archive_results/campaign_*/`

Si le problème persiste, consulter les logs détaillés et vérifier la configuration du cluster.
