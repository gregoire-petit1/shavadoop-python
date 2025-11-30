#!/usr/bin/env python3
"""Run MapReduce job with master on local Mac and workers on TP cluster."""

import argparse
import json
import logging
import sys
import threading
import time
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from master.master import Master, JobResult

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def get_commoncrawl_splits(num_splits: int) -> list:
    """Get CommonCrawl file paths."""
    base = "/cal/commoncrawl"
    splits = []
    for i in range(num_splits):
        # Use actual CC-MAIN files
        path = f"{base}/CC-MAIN-20231128083443-20231128113443-{i:05d}.warc.wet"
        splits.append(path)
    return splits


def save_results(result: JobResult, output_dir: Path):
    """Save results to files."""
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # JSON
    json_file = output_dir / "results.json"
    with open(json_file, 'w') as f:
        json.dump({
            "job_id": result.job_id,
            "num_workers": result.num_workers,
            "num_splits": result.num_splits,
            "timings": {
                "map": result.t_map,
                "shuffle": result.t_shuffle,
                "reduce": result.t_reduce,
                "total": result.t_total
            },
            "results": {
                "unique_keys": result.total_unique_keys,
                "total_count": result.total_count,
                "top_words": result.top_words[:20]
            }
        }, f, indent=2)
    
    logger.info(f"✓ Results saved to {json_file}")
    
    # CSV
    csv_file = output_dir / "timings.csv"
    with open(csv_file, 'w') as f:
        f.write("metric,value\n")
        f.write(f"num_workers,{result.num_workers}\n")
        f.write(f"num_splits,{result.num_splits}\n")
        f.write(f"t_map,{result.t_map:.3f}\n")
        f.write(f"t_shuffle,{result.t_shuffle:.3f}\n")
        f.write(f"t_reduce,{result.t_reduce:.3f}\n")
        f.write(f"t_total,{result.t_total:.3f}\n")
        if result.num_workers > 1:
            # Assume we have baseline with 1 worker for speedup
            f.write(f"speedup,TBD\n")
            f.write(f"efficiency,TBD\n")
    
    logger.info(f"✓ Timings saved to {csv_file}")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Run MapReduce job with local master and TP workers"
    )
    parser.add_argument(
        '--num-workers',
        type=int,
        required=True,
        help='Number of workers (must match workers started)'
    )
    parser.add_argument(
        '--num-splits',
        type=int,
        default=10,
        help='Number of CommonCrawl splits to process'
    )
    parser.add_argument(
        '--job-type',
        choices=['wordcount', 'langdetect'],
        default='wordcount',
        help='Type of MapReduce job'
    )
    parser.add_argument(
        '--output-dir',
        default='./results_local',
        help='Output directory for results'
    )
    parser.add_argument(
        '--port',
        type=int,
        default=9000,
        help='Master port'
    )
    parser.add_argument(
        '--wait-timeout',
        type=int,
        default=120,
        help='Timeout to wait for workers (seconds)'
    )
    
    args = parser.parse_args()
    
    logger.info("="*60)
    logger.info("Shavadoop MapReduce - Local Master Execution")
    logger.info("="*60)
    logger.info(f"Configuration:")
    logger.info(f"  Expected workers: {args.num_workers}")
    logger.info(f"  Splits: {args.num_splits}")
    logger.info(f"  Job type: {args.job_type}")
    logger.info(f"  Master port: {args.port}")
    logger.info("="*60)
    
    # Start master locally
    logger.info("\n1. Starting master locally on port {}...".format(args.port))
    master = Master(port=args.port)
    
    # Start server in background
    master_thread = threading.Thread(target=master.start_server, daemon=True)
    master_thread.start()
    
    time.sleep(2)
    logger.info("✓ Master started")
    
    # Wait for workers to register
    logger.info(f"\n2. Waiting for {args.num_workers} workers to register...")
    logger.info(f"   (Timeout: {args.wait_timeout}s)")
    
    start_time = time.time()
    while time.time() - start_time < args.wait_timeout:
        num_registered = len(master.workers)
        
        if num_registered > 0:
            logger.info(f"   {num_registered}/{args.num_workers} workers registered...")
        
        if num_registered >= args.num_workers:
            logger.info(f"\n✓ All {num_registered} workers registered!")
            break
        
        time.sleep(2)
    else:
        logger.error(f"\n✗ Timeout: only {len(master.workers)}/{args.num_workers} workers registered")
        logger.error("\nTroubleshooting:")
        logger.error("  - Check workers are running: ssh petit-25@tp-1a201-01 'ps aux | grep worker'")
        logger.error("  - Check logs: ssh petit-25@tp-1a201-01 'tail ~/shavadoop-python/worker_*.log'")
        logger.error("  - Check firewall allows port 9000 on your Mac")
        return 1
    
    # Display registered workers
    logger.info("\nRegistered workers:")
    for worker_id, worker_info in master.workers.items():
        logger.info(f"  - {worker_id} at {worker_info.host}")
    
    # Prepare job
    logger.info(f"\n3. Preparing job...")
    job_id = f"{args.job_type}_{int(time.time())}"
    splits = get_commoncrawl_splits(args.num_splits)
    
    logger.info(f"   Job ID: {job_id}")
    logger.info(f"   Splits: {len(splits)}")
    logger.info(f"   Workers: {len(master.workers)}")
    
    # Run job
    logger.info(f"\n4. Running MapReduce job...")
    logger.info("="*60)
    logger.info("This will take a few minutes...")
    logger.info("="*60)
    
    result = master.run_job(
        job_id=job_id,
        job_type=args.job_type,
        splits=splits,
        params={}
    )
    
    if not result:
        logger.error("\n✗ Job failed")
        return 1
    
    # Display results
    logger.info("\n" + "="*60)
    logger.info("✓ JOB COMPLETED SUCCESSFULLY!")
    logger.info("="*60)
    
    logger.info(f"\n📊 Timings:")
    logger.info(f"  Map:     {result.t_map:8.2f}s")
    logger.info(f"  Shuffle: {result.t_shuffle:8.2f}s")
    logger.info(f"  Reduce:  {result.t_reduce:8.2f}s")
    logger.info(f"  ─────────────────")
    logger.info(f"  TOTAL:   {result.t_total:8.2f}s")
    
    if args.num_workers > 1:
        efficiency = (result.t_map / (result.t_total * args.num_workers)) * 100
        logger.info(f"  Efficiency: {efficiency:.1f}%")
    
    logger.info(f"\n📈 Results:")
    logger.info(f"  Unique words:  {result.total_unique_keys:,}")
    logger.info(f"  Total count:   {result.total_count:,}")
    
    logger.info(f"\n🏆 Top 10 words:")
    for i, (word, count) in enumerate(result.top_words[:10], 1):
        logger.info(f"  {i:2d}. {word:20s} {count:>10,}")
    
    logger.info("="*60)
    
    # Save results
    output_dir = Path(args.output_dir)
    save_results(result, output_dir)
    
    logger.info(f"\n✓ All done! Results saved to {output_dir}/")
    logger.info("="*60)
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
