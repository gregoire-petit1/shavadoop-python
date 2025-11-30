#!/bin/bash
# Script pour récupérer automatiquement les derniers résultats du cluster

set -e

# Paramètres par défaut
SSH_USER="${SSH_USER:-petit-25}"
MASTER="${MASTER:-tp-1a201-22}"
REMOTE_BASE="${REMOTE_BASE:-~/shavadoop-python/archive_results}"
LOCAL_BASE="${LOCAL_BASE:-./results_from_cluster}"

# Couleurs pour output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo "=========================================="
echo "Récupération des résultats du cluster"
echo "=========================================="
echo "Master: $SSH_USER@$MASTER"
echo "Remote: $REMOTE_BASE"
echo "Local:  $LOCAL_BASE"
echo ""

# Créer le répertoire local si besoin
mkdir -p "$LOCAL_BASE"

# Trouver les campagnes disponibles sur le master
echo "Recherche des campagnes disponibles..."
CAMPAIGNS=$(ssh "$SSH_USER@$MASTER" "ls -1dt $REMOTE_BASE/campaign_* 2>/dev/null | head -10" || echo "")

if [ -z "$CAMPAIGNS" ]; then
    echo -e "${RED}✗ Aucune campagne trouvée sur le master${NC}"
    exit 1
fi

echo -e "${GREEN}✓ Campagnes trouvées:${NC}"
echo "$CAMPAIGNS" | nl

# Si argument fourni, utiliser celui-là, sinon prendre la plus récente
if [ -n "$1" ]; then
    CAMPAIGN_NUM=$1
    SELECTED=$(echo "$CAMPAIGNS" | sed -n "${CAMPAIGN_NUM}p")
else
    echo ""
    echo -e "${YELLOW}Récupération de la plus récente (1)${NC}"
    SELECTED=$(echo "$CAMPAIGNS" | head -1)
fi

if [ -z "$SELECTED" ]; then
    echo -e "${RED}✗ Campagne invalide${NC}"
    exit 1
fi

echo ""
echo "Campagne sélectionnée: $SELECTED"
echo ""

# Extraire le nom de la campagne
CAMPAIGN_NAME=$(basename "$SELECTED")

# Vérifier si déjà récupérée
if [ -d "$LOCAL_BASE/$CAMPAIGN_NAME" ]; then
    echo -e "${YELLOW}⚠ Campagne déjà présente localement${NC}"
    read -p "Écraser? (y/N) " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        echo "Abandon"
        exit 0
    fi
    rm -rf "$LOCAL_BASE/$CAMPAIGN_NAME"
fi

# Récupérer avec SCP
echo "Récupération en cours..."
echo "scp -r $SSH_USER@$MASTER:$SELECTED $LOCAL_BASE/"

if scp -r "$SSH_USER@$MASTER:$SELECTED" "$LOCAL_BASE/"; then
    echo ""
    echo -e "${GREEN}✓ Résultats récupérés avec succès${NC}"
    echo ""
    echo "Contenu:"
    ls -lh "$LOCAL_BASE/$CAMPAIGN_NAME/"
    echo ""
    
    # Trouver le CSV Amdahl
    CSV_FILE=$(find "$LOCAL_BASE/$CAMPAIGN_NAME" -name "amdahl_results.csv" 2>/dev/null | head -1)
    
    if [ -n "$CSV_FILE" ]; then
        echo -e "${GREEN}✓ CSV Amdahl trouvé:${NC} $CSV_FILE"
        echo ""
        echo "Aperçu des résultats:"
        head -5 "$CSV_FILE"
    fi
    
    # Trouver le notebook
    NOTEBOOK=$(find "$LOCAL_BASE/$CAMPAIGN_NAME" -name "*.ipynb" 2>/dev/null | head -1)
    
    if [ -n "$NOTEBOOK" ]; then
        echo ""
        echo -e "${GREEN}✓ Notebook trouvé:${NC} $NOTEBOOK"
        echo ""
        echo "Pour ouvrir le notebook:"
        echo "  jupyter notebook '$NOTEBOOK'"
    fi
    
    echo ""
    echo "=========================================="
    echo -e "${GREEN}✓ Terminé${NC}"
    echo "=========================================="
else
    echo ""
    echo -e "${RED}✗ Échec de la récupération${NC}"
    exit 1
fi
