#!/usr/bin/env python3
"""Test rapide de l'installation et des imports."""

import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

def test_imports():
    """Test all critical imports."""
    print("Testing imports...")
    
    try:
        import yaml
        print("✓ yaml OK")
    except ImportError as e:
        print(f"✗ yaml FAILED: {e}")
        return False
    
    try:
        import langdetect
        print("✓ langdetect OK")
    except ImportError as e:
        print(f"✗ langdetect FAILED: {e}")
        return False
    
    try:
        import pandas
        print("✓ pandas OK")
    except ImportError as e:
        print(f"✗ pandas FAILED: {e}")
        return False
    
    try:
        import matplotlib
        print("✓ matplotlib OK")
    except ImportError as e:
        print(f"✗ matplotlib FAILED: {e}")
        return False
    
    try:
        import numpy
        print("✓ numpy OK")
    except ImportError as e:
        print(f"✗ numpy FAILED: {e}")
        return False
    
    try:
        import scipy
        print("✓ scipy OK")
    except ImportError as e:
        print(f"✗ scipy FAILED: {e}")
        return False
    
    try:
        from utils.constants import DEFAULT_MASTER_PORT
        print(f"✓ utils.constants OK (DEFAULT_MASTER_PORT={DEFAULT_MASTER_PORT})")
    except ImportError as e:
        print(f"✗ utils.constants FAILED: {e}")
        return False
    
    try:
        from master.master import Master
        print("✓ master.master OK")
    except ImportError as e:
        print(f"✗ master.master FAILED: {e}")
        return False
    
    try:
        from worker.worker import Worker
        print("✓ worker.worker OK")
    except ImportError as e:
        print(f"✗ worker.worker FAILED: {e}")
        return False
    
    try:
        from worker.lang_detector import detect_language
        print("✓ worker.lang_detector OK")
        
        # Quick test
        lang = detect_language("Hello world, this is a test")
        print(f"  Language detection test: '{lang}'")
    except ImportError as e:
        print(f"✗ worker.lang_detector FAILED: {e}")
        return False
    
    return True


def main():
    """Main test function."""
    print("=" * 60)
    print("SHAVADOOP PYTHON - INSTALLATION TEST")
    print("=" * 60)
    print()
    
    if test_imports():
        print()
        print("=" * 60)
        print("✓ ALL TESTS PASSED!")
        print("=" * 60)
        print()
        print("Prochaines étapes:")
        print("1. Éditer config/cluster_config.yaml avec vos machines")
        print("2. Déployer sur le cluster: ./scripts/deploy.sh")
        print("3. Démarrer les workers: ./scripts/start_workers.sh")
        print("4. Lancer une expérience: python3 scripts/run_full_amdahl_campaign.py")
        return 0
    else:
        print()
        print("=" * 60)
        print("✗ SOME TESTS FAILED")
        print("=" * 60)
        print()
        print("Essayez:")
        print("  pip install -r requirements.txt")
        return 1


if __name__ == "__main__":
    sys.exit(main())
