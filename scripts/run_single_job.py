#!/usr/bin/env python3
"""Run a single MapReduce job with specified configuration."""

import argparse
import json
import logging
import os
import sys
import time
import yaml
from datetime import datetime
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from master.master import Master
from utils.constants import (
    DEFAULT_MASTER_PORT, JOB_TYPE_WORDCOUNT,
    LOG_FORMAT, LOG_DATE_FORMAT
)
from utils.file_utils import ensure_dir

logging.basicConfig(level=logging.INFO, format=LOG_FORMAT, datefmt=LOG_DATE_FORMAT)
logger = logging.getLogger(__name__)


def load_config(config_path: str) -> dict:
    """Load YAML configuration file.
    
    Args:
        config_path: Path to config file
        
    Returns:
        Configuration dictionary
    """
    with open(config_path, 'r') as f:
        return yaml.safe_load(f)


def load_splits_from_manifest(manifest_path: str, commoncrawl_base: str) -> list:
    """Load split paths from manifest file.
    
    Args:
        manifest_path: Path to manifest file
        commoncrawl_base: Base directory for CommonCrawl data
        
    Returns:
        List of full file paths
    """
    splits = []
    
    with open(manifest_path, 'r') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            
            # Handle different formats
            if ',' in line:
                # Format: path,size
                path, _ = line.split(',', 1)
                path = path.strip()
            else:
                path = line
            
            # Make full path if relative
            if not path.startswith('/'):
                path = os.path.join(commoncrawl_base, path)
            
            splits.append(path)
    
    return splits


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Run a single MapReduce job",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Run with 5 workers and 10 splits
  python run_single_job.py --num-workers 5 --num-splits 10

  # Run with custom config
  python run_single_job.py --config cluster_config.yaml --num-workers 3

  # Run with splits manifest
  python run_single_job.py --num-workers 5 --manifest splits.txt
        """
    )
    
    parser.add_argument("--num-workers", type=int, required=True,
                       help="Number of workers to use")
    parser.add_argument("--num-splits", type=int, default=None,
                       help="Number of splits to process (default: all from manifest)")
    parser.add_argument("--config", default="../config/cluster_config.yaml.example",
                       help="Path to cluster config YAML file")
    parser.add_argument("--manifest", default=None,
                       help="Path to splits manifest file (overrides config)")
    parser.add_argument("--job-type", default=JOB_TYPE_WORDCOUNT,
                       choices=[JOB_TYPE_WORDCOUNT, "langdetect"],
                       help="Type of job to run")
    parser.add_argument("--output-dir", default="./results",
                       help="Output directory for results")
    parser.add_argument("--master-port", type=int, default=DEFAULT_MASTER_PORT,
                       help="Master port")
    parser.add_argument("--job-id", default=None,
                       help="Job ID (default: auto-generated)")
    parser.add_argument("--wait-workers", type=int, default=60,
                       help="Seconds to wait for workers to register")
    parser.add_argument("--log-level", default="INFO",
                       choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                       help="Logging level")
    
    args = parser.parse_args()
    
    # Set logging level
    logging.getLogger().setLevel(getattr(logging, args.log_level))
    
    # Generate job ID if not provided
    if args.job_id is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        args.job_id = f"{args.job_type}_{timestamp}_w{args.num_workers}"
    
    logger.info("=" * 80)
    logger.info(f"Shavadoop MapReduce - Single Job Runner")
    logger.info(f"Job ID: {args.job_id}")
    logger.info(f"Job Type: {args.job_type}")
    logger.info(f"Workers: {args.num_workers}")
    logger.info("=" * 80)
    
    # Load configuration
    logger.info(f"Loading configuration from {args.config}")
    try:
        config = load_config(args.config)
    except Exception as e:
        logger.error(f"Failed to load config: {e}")
        return 1
    
    # Load splits
    if args.manifest:
        manifest_path = args.manifest
    else:
        # Use splits from config or build manifest path
        manifest_path = config.get("data", {}).get("manifest_file", "splits_manifest.txt")
    
    commoncrawl_base = config.get("data", {}).get("commoncrawl_base", "/cal/commoncrawl")
    
    logger.info(f"Loading splits from {manifest_path}")
    try:
        if os.path.exists(manifest_path):
            all_splits = load_splits_from_manifest(manifest_path, commoncrawl_base)
        else:
            # Fall back to config splits list
            splits_list = config.get("data", {}).get("splits", [])
            all_splits = [os.path.join(commoncrawl_base, s) for s in splits_list]
        
        if not all_splits:
            logger.error("No splits found in manifest or config")
            return 1
        
        # Limit number of splits if specified
        if args.num_splits and args.num_splits < len(all_splits):
            splits = all_splits[:args.num_splits]
        else:
            splits = all_splits
        
        logger.info(f"Using {len(splits)} splits (out of {len(all_splits)} available)")
        
    except Exception as e:
        logger.error(f"Failed to load splits: {e}")
        return 1
    
    # Create output directory
    output_dir = os.path.join(args.output_dir, args.job_id)
    ensure_dir(output_dir)
    logger.info(f"Output directory: {output_dir}")
    
    # Create master
    logger.info(f"Starting master on port {args.master_port}")
    master = Master(port=args.master_port)
    
    # Start master server in background
    import threading
    server_thread = threading.Thread(target=master.start_server, daemon=True)
    server_thread.start()
    
    time.sleep(1)  # Give server time to start
    
    # Wait for workers to register
    logger.info(f"Waiting for {args.num_workers} workers to register...")
    if not master.wait_for_workers(args.num_workers, timeout=args.wait_workers):
        logger.error("Not enough workers registered in time")
        master.running = False
        return 1
    
    logger.info(f"All {args.num_workers} workers registered")
    
    # Run job
    logger.info("Starting MapReduce job...")
    job_params = config.get("job", {})
    
    result = master.run_job(
        job_id=args.job_id,
        job_type=args.job_type,
        splits=splits,
        params=job_params
    )
    
    if result is None:
        logger.error("Job failed")
        master.running = False
        return 1
    
    # Save results
    logger.info("Saving results...")
    
    # CSV with metrics
    csv_path = os.path.join(output_dir, "results.csv")
    master.save_results_to_csv(result, csv_path)
    
    # JSON with detailed results
    json_path = os.path.join(output_dir, "results.json")
    master.save_results_to_json(result, json_path)
    
    # Top words
    top_words_path = os.path.join(output_dir, "top_words.txt")
    with open(top_words_path, 'w') as f:
        for word, count in result.top_words:
            f.write(f"{word}\t{count}\n")
    logger.info(f"Top words saved to {top_words_path}")
    
    # Print summary
    logger.info("=" * 80)
    logger.info("Job Summary:")
    logger.info(f"  Job ID: {result.job_id}")
    logger.info(f"  Workers: {result.num_workers}")
    logger.info(f"  Splits: {result.num_splits}")
    logger.info(f"  Map time: {result.t_map:.2f}s")
    logger.info(f"  Shuffle time: {result.t_shuffle:.2f}s")
    logger.info(f"  Reduce time: {result.t_reduce:.2f}s")
    logger.info(f"  Total time: {result.t_total:.2f}s")
    logger.info(f"  Unique keys: {result.total_unique_keys:,}")
    logger.info(f"  Total count: {result.total_count:,}")
    logger.info(f"  Top 3 words: {result.top_words[:3]}")
    logger.info(f"  Output: {output_dir}")
    logger.info("=" * 80)
    
    # Stop master
    master.running = False
    time.sleep(1)
    
    logger.info("Job completed successfully")
    return 0


if __name__ == "__main__":
    sys.exit(main())
