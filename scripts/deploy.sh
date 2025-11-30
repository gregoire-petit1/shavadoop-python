#!/bin/bash
# Deploy Shavadoop Python code to remote machines
# Uses SCP to first machine, then relies on NFS for propagation

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

# Configuration
REMOTE_DIR="${REMOTE_DIR:-~/mapreduce}"
FIRST_HOST="${FIRST_HOST:-tp-1a201-01}"
CONFIG_FILE="${CONFIG_FILE:-$PROJECT_ROOT/config/cluster_config.yaml.example}"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

usage() {
    cat << EOF
Usage: $0 [OPTIONS]

Deploy Shavadoop code to remote machines via SCP + NFS.

OPTIONS:
    -h, --help          Show this help message
    -t, --target HOST   First target host (default: $FIRST_HOST)
    -d, --dir PATH      Remote directory (default: $REMOTE_DIR)
    -c, --config FILE   Cluster config file

EXAMPLES:
    # Deploy to default host
    $0

    # Deploy to specific host and directory
    $0 --target tp-1a201-05 --dir ~/my_project

EOF
    exit 0
}

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        -h|--help)
            usage
            ;;
        -t|--target)
            FIRST_HOST="$2"
            shift 2
            ;;
        -d|--dir)
            REMOTE_DIR="$2"
            shift 2
            ;;
        -c|--config)
            CONFIG_FILE="$2"
            shift 2
            ;;
        *)
            echo -e "${RED}Unknown option: $1${NC}"
            usage
            ;;
    esac
done

echo -e "${GREEN}=== Shavadoop Deployment ===${NC}"
echo "Project root: $PROJECT_ROOT"
echo "Target host: $FIRST_HOST"
echo "Remote directory: $REMOTE_DIR"
echo ""

# Create temporary archive
TEMP_ARCHIVE=$(mktemp /tmp/shavadoop-deploy-XXXXXX.tar.gz)
echo "Creating deployment archive..."

cd "$PROJECT_ROOT"
tar czf "$TEMP_ARCHIVE" \
    --exclude='*.pyc' \
    --exclude='__pycache__' \
    --exclude='.git' \
    --exclude='.venv' \
    --exclude='venv' \
    --exclude='results' \
    --exclude='logs' \
    --exclude='*.log' \
    src/ config/ scripts/ requirements.txt setup.py README.md

ARCHIVE_SIZE=$(du -h "$TEMP_ARCHIVE" | cut -f1)
echo "Archive created: $ARCHIVE_SIZE"

# Deploy to first host
echo ""
echo "Deploying to $FIRST_HOST..."

# Create remote directory
ssh "$FIRST_HOST" "mkdir -p $REMOTE_DIR"

# Copy archive
scp "$TEMP_ARCHIVE" "$FIRST_HOST:$REMOTE_DIR/shavadoop.tar.gz"

# Extract on remote
ssh "$FIRST_HOST" "cd $REMOTE_DIR && tar xzf shavadoop.tar.gz && rm shavadoop.tar.gz"

echo -e "${GREEN}✓ Deployed to $FIRST_HOST${NC}"

# Clean up
rm "$TEMP_ARCHIVE"

echo ""
echo -e "${GREEN}Deployment complete!${NC}"
echo ""
echo "If using NFS, code should now be available on all nodes."
echo "Otherwise, repeat deployment for each worker node."
echo ""
echo "Next steps:"
echo "  1. SSH to a worker machine"
echo "  2. Install dependencies: pip install -r requirements.txt"
echo "  3. Start workers: cd scripts && ./start_workers.sh"

exit 0
