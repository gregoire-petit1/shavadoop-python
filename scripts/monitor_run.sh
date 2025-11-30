#!/bin/bash
# Script de monitoring en temps réel

LOG_FILE="${1:-/tmp/test_run.log}"

if [[ ! -f "$LOG_FILE" ]]; then
    echo "Usage: $0 <log_file>"
    echo "Exemple: $0 /tmp/test_run.log"
    exit 1
fi

echo "Monitoring: $LOG_FILE"
echo "Appuyez sur Ctrl+C pour quitter"
echo ""

tail -f "$LOG_FILE" | while read line; do
    # Colorer les lignes importantes
    if [[ "$line" =~ "completed map phase" ]]; then
        echo -e "\033[0;32m$line\033[0m"  # Vert
    elif [[ "$line" =~ "completed shuffle phase" ]]; then
        echo -e "\033[0;34m$line\033[0m"  # Bleu
    elif [[ "$line" =~ "completed REDUCE" || "$line" =~ "Job completed" ]]; then
        echo -e "\033[1;32m$line\033[0m"  # Vert bold
    elif [[ "$line" =~ "ERROR" || "$line" =~ "Failed" || "$line" =~ "Connection refused" ]]; then
        echo -e "\033[0;31m$line\033[0m"  # Rouge
    elif [[ "$line" =~ "TOTAL:" ]]; then
        echo -e "\033[1;33m$line\033[0m"  # Jaune bold
    else
        echo "$line"
    fi
done
