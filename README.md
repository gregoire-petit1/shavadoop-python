# Shavadoop Python — MapReduce distribué pour CommonCrawl

Implémentation MapReduce (wordcount + langdetect) en Python pur avec master/worker TCP, déployée sur le cluster TP de Télécom Paris.

**📄 Rapport complet** : `report.pdf` contient l'analyse détaillée (architecture, loi d'Amdahl, résultats expérimentaux)

---

## 🚀 Démarrage rapide

### 1. Préparer la liste des machines disponibles

```bash
# Scanner les machines de la salle 1a201 (ou 1a207, 1a226)
python3 scripts/scan_available_machines.py --room 1a201 --min-machines 15 --allow-remote --output available_hosts.txt
```

Le fichier `available_hosts.txt` contiendra la liste des machines actives.

### 2. Tester avec un job unique

```bash
# Lancer avec 4 workers et 10 splits
./scripts/run_simple_campaign.sh 4 10
```

Les résultats sont automatiquement rapatriés dans `results_campaign_<timestamp>/`.

### 3. Lancer une campagne Amdahl complète

```bash
# Teste toutes les configurations : 1, 2, 3, 4, 6, 8, 10, 12 workers
# Avec 3 itérations par configuration et 10 splits
WORKERS_LIST="1 2 3 4 6 8 10 12" ITERATIONS=3 NUM_SPLITS=10 PAUSE_BETWEEN_ITER=30 PAUSE_BETWEEN_CONFIG=60 ./scripts/campaign_scalable.sh
```

Les résultats sont archivés dans `archive_results/campaign_<timestamp>/`.

---

## 📊 Analyse des résultats

### Extraction des timings

```bash
# Extraire les données de timing depuis les logs
python3 extract_timings.py archive_results/campaign_20251121_233634/
```

Génère `results_analysis.json` avec les temps MAP/SHUFFLE/REDUCE/TOTAL par configuration.

### Visualisation et analyse

Ouvrir le notebook Jupyter :

```bash
jupyter notebook analysis/experiments_analysis.ipynb
```

Le notebook génère automatiquement :
- Courbe de speedup et efficacité
- Ajustement loi d'Amdahl (calcul de p)
- Évolution des phases (MAP/SHUFFLE/REDUCE)
- Analyse de variance
- Distribution des langues (langdetect)
- Top mots fréquents

Les graphiques sont sauvegardés dans `analysis/*.png`.

---

## 🛠️ Structure du projet

```
shavadoop-python/
├── report.pdf                   # Rapport final du projet
├── README.md                    # Ce fichier
├── CAMPAIGN_GUIDE.md            # Guide détaillé des campagnes
├── TROUBLESHOOTING.md           # Solutions aux problèmes courants
│
├── src/
│   ├── master/master.py         # Orchestrateur central
│   ├── worker/worker.py         # Traitement MAP/SHUFFLE/REDUCE
│   ├── network/protocol.py      # Protocole TCP (uint32 + JSON)
│   └── utils/                   # Utilitaires
│
├── scripts/
│   ├── run_simple_campaign.sh   # Job unique
│   ├── campaign_scalable.sh     # Campagne Amdahl automatisée
│   ├── scan_available_machines.py
│   ├── deploy.sh
│   └── fetch_results.sh
│
├── analysis/
│   ├── experiments_analysis.ipynb   # Notebook d'analyse complet
│   └── *.png                        # Graphiques générés
│
├── config/
│   └── cluster_config.yaml      # Configuration du cluster
│
├── archive_results/             # Archives des campagnes
│   └── campaign_<timestamp>/
│
└── available_hosts.txt          # Machines actives (généré)
```

---

## 📝 Configuration personnalisée

### Variables d'environnement pour `campaign_scalable.sh`

- `WORKERS_LIST` : Liste des configurations à tester (défaut : "4 6 8 10 12")
- `ITERATIONS` : Nombre d'itérations par configuration (défaut : 3)
- `NUM_SPLITS` : Nombre de splits du dataset (défaut : 10)
- `PAUSE_BETWEEN_ITER` : Pause entre itérations en secondes (défaut : 30)
- `PAUSE_BETWEEN_CONFIG` : Pause entre configurations en secondes (défaut : 45)

### Exemples

```bash
# Test rapide avec moins d'itérations
WORKERS_LIST="2 4 6" ITERATIONS=2 ./scripts/campaign_scalable.sh

# Campagne étendue avec plus de workers
WORKERS_LIST="1 2 3 4 6 8 10 12 16 20" ITERATIONS=5 NUM_SPLITS=20 ./scripts/campaign_scalable.sh
```

---

## 🐛 Dépannage rapide

| Problème | Solution |
|----------|----------|
| Machine injoignable | Relancer le scan avec `--room 1a207` ou baisser `--min-machines` |
| Ports occupés | `ssh <host> "pkill -f worker.worker"` puis relancer |
| Workers ne se connectent pas | Vérifier la blacklist dans `run_simple_campaign.sh` |
| Erreur NFS | Vérifier que `/cal/exterieurs/petit-25/shavadoop-python` existe |
| Timeout connexion | Augmenter `MAX_RETRIES` dans `run_simple_campaign.sh` |

Plus de détails : voir `TROUBLESHOOTING.md`

---

## 📦 Dépendances

```bash
pip install -r requirements.txt
```

Principales librairies :
- `langdetect` : Détection automatique des langues
- `matplotlib`, `numpy`, `pandas` : Analyse et visualisation
- `scipy` : Ajustement courbe d'Amdahl
- `jupyter` : Notebook d'analyse

---

## 🎓 Résultats clés (campagne novembre 2025)

- **Dataset** : CommonCrawl, 394M mots, ~3.5 GB (10 fichiers WET)
- **Fraction parallélisable** : p = 96.1% (loi d'Amdahl)
- **Speedup maximal** : 8.8× avec 12 workers
- **Langues détectées** : 44% anglais, 35% langues asiatiques
- **Anomalie observée** : Variance élevée (CV=23.4%) à 6 workers due à l'hétérogénéité du cluster

Voir `report.pdf` pour l'analyse complète.
