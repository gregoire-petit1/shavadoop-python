# Guide d'utilisation - Campaign Scalable

## 🎯 Test rapide d'un seul run

Pour tester avec 4 workers et 10 splits :

```bash
./scripts/run_simple_campaign.sh 4 10
```

Pour tester avec 6 workers :

```bash
./scripts/run_simple_campaign.sh 6 10
```

## 🚀 Lancer la campagne complète

### Prérequis : Scanner les machines disponibles

```bash
python3 scripts/scan_available_machines.py --room 1a201 --min-machines 15 --allow-remote --output available_hosts.txt
```

### Option 1 : Configuration par défaut (4, 6, 8, 10, 12 workers, 3 itérations)

```bash
./scripts/campaign_scalable.sh
```

### Option 2 : Campagne rapide (moins d'itérations)

```bash
ITERATIONS=2 ./scripts/campaign_scalable.sh
```

### Option 3 : Tester seulement quelques configurations

```bash
WORKERS_LIST="4 6 8" ITERATIONS=2 ./scripts/campaign_scalable.sh
```

### Option 4 : Campagne Amdahl complète (configurations 1 à 12 workers)

```bash
WORKERS_LIST="1 2 3 4 6 8 10 12" \
NUM_SPLITS=10 \
ITERATIONS=3 \
PAUSE_BETWEEN_ITER=30 \
PAUSE_BETWEEN_CONFIG=60 \
./scripts/campaign_scalable.sh
```

## 📊 Résultats

Les résultats sont sauvegardés dans :

- `archive_results/campaign_TIMESTAMP/` - Répertoire principal
- `archive_results/campaign_TIMESTAMP/campaign.log` - Log global
- `archive_results/campaign_TIMESTAMP/run_w4_s10_i1.log` - Logs individuels

À la fin, un résumé automatique est affiché avec les statistiques.

## 🔧 Variables d'environnement

| Variable               | Défaut          | Description                           |
| ---------------------- | --------------- | ------------------------------------- |
| `WORKERS_LIST`         | `"4 6 8 10 12"` | Liste des configurations à tester     |
| `NUM_SPLITS`           | `10`            | Nombre de fichiers (splits)           |
| `ITERATIONS`           | `3`             | Répétitions par configuration         |
| `PAUSE_BETWEEN_ITER`   | `30`            | Pause entre itérations (secondes)     |
| `PAUSE_BETWEEN_CONFIG` | `45`            | Pause entre configurations (secondes) |

## ⚠️ En cas de problème

### Le script bloque lors de l'attente des workers

- Vérifiez que les machines dans `available_hosts.txt` sont bien accessibles
- Essayez avec moins de workers d'abord : `./scripts/run_simple_campaign.sh 3 10`

### Erreur "Pas assez de machines"

- Regénérez le fichier `available_hosts.txt` :
  ```bash
  python3 scripts/scan_available_machines.py --room 1a201 --min-machines 10 --allow-remote --output available_hosts.txt
  ```
- Ou testez avec une autre salle : `--room 1a207` ou `--room 1a226`

### Workers ne se connectent pas

- Vérifiez la blacklist dans `scripts/run_simple_campaign.sh` (ligne ~22)
- Vérifiez les logs :
  ```bash
  ssh petit-25@<worker_host> "tail -50 ~/shavadoop-python/worker_*.log"
  ```
- Tuez les anciens processus :
  ```bash
  ssh petit-25@<worker_host> "pkill -f worker.worker"
  ```

## 📈 Analyse des résultats

Une fois la campagne terminée :

1. **Extraire les timings** depuis les logs :

   ```bash
   python3 extract_timings.py archive_results/campaign_<timestamp>/
   ```

   Génère `results_analysis.json`

2. **Analyser avec Jupyter** :

   ```bash
   jupyter notebook analysis/experiments_analysis.ipynb
   ```

   Génère automatiquement les graphiques (speedup, phases, variance, langues, etc.)

3. **Consulter les logs individuels** dans `archive_results/campaign_<timestamp>/`

## 💡 Astuces

- **Test rapide** : Commencez par 1 itération sur 2-3 configurations

  ```bash
  WORKERS_LIST="4 6" ITERATIONS=1 ./scripts/campaign_scalable.sh
  ```

- **Monitoring en temps réel** : Ouvrez un autre terminal et suivez les logs

  ```bash
  tail -f archive_results/campaign_*/campaign.log
  ```

- **Arrêt propre** : Utilisez `Ctrl+C` - le script continue mais marque les runs comme échoués
