"""Master coordinator for distributed MapReduce."""

import argparse
import csv
import json
import logging
import os
import socket
import sys
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional
from datetime import datetime

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from network.protocol import (
    send_message, recv_message,
    create_start_job_msg, create_begin_reduce_msg,
    create_ping_msg
)
from utils.constants import (
    DEFAULT_MASTER_PORT, DEFAULT_WORKER_CONTROL_PORT, DEFAULT_WORKER_SHUFFLE_PORT,
    WORKER_CONNECT_TIMEOUT, PHASE_SYNC_TIMEOUT,
    JOB_TYPE_WORDCOUNT, PHASE_MAP, PHASE_SHUFFLE, PHASE_REDUCE,
    LOG_FORMAT, LOG_DATE_FORMAT
)
from utils.file_utils import round_robin_distribute

logging.basicConfig(level=logging.INFO, format=LOG_FORMAT, datefmt=LOG_DATE_FORMAT)
logger = logging.getLogger(__name__)


@dataclass
class WorkerInfo:
    """Information about a registered worker."""
    worker_id: str
    host: str
    control_port: int
    shuffle_port: int
    registered_at: float = 0.0
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "worker_id": self.worker_id,
            "host": self.host,
            "control_port": self.control_port,
            "shuffle_port": self.shuffle_port
        }


@dataclass
class JobResult:
    """Results from a completed MapReduce job."""
    job_id: str
    num_workers: int
    num_splits: int
    t_map: float
    t_shuffle: float
    t_reduce: float
    t_total: float
    total_unique_keys: int
    total_count: int
    top_words: List[tuple]
    worker_results: Dict[str, Any]


class Master:
    """Master coordinator for MapReduce jobs.
    
    Responsibilities:
    - Accept worker registrations
    - Distribute splits to workers (round-robin)
    - Send start_job commands
    - Collect phase_done notifications
    - Trigger reduce phase when all shuffles complete
    - Collect final results
    - Measure phase timings for Amdahl analysis
    """
    
    def __init__(self, port: int = DEFAULT_MASTER_PORT):
        """Initialize master.
        
        Args:
            port: Port to listen on for worker connections
        """
        self.port = port
        self.hostname = socket.gethostname()
        
        # Worker management
        self.workers: Dict[str, WorkerInfo] = {}
        self.workers_lock = threading.Lock()
        
        # Job state
        self.current_job_id: Optional[str] = None
        self.job_params: Dict[str, Any] = {}
        self.phase_done_workers: Dict[str, set] = {
            PHASE_MAP: set(),
            PHASE_SHUFFLE: set(),
            PHASE_REDUCE: set()
        }
        self.job_results: Dict[str, Any] = {}
        
        # Synchronization
        self.map_done_event = threading.Event()
        self.shuffle_done_event = threading.Event()
        self.reduce_done_event = threading.Event()
        self.results_lock = threading.Lock()
        
        # Timing
        self.time_map_start: float = 0.0
        self.time_map_end: float = 0.0
        self.time_shuffle_start: float = 0.0
        self.time_shuffle_end: float = 0.0
        self.time_reduce_start: float = 0.0
        self.time_reduce_end: float = 0.0
        
        # Control
        self.running = True
        self.server_thread: Optional[threading.Thread] = None
        
    def start_server(self):
        """Start TCP server to handle worker connections."""
        server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server_sock.bind(("0.0.0.0", self.port))
        server_sock.listen(20)
        server_sock.settimeout(1.0)
        
        logger.info(f"Master listening on port {self.port}")
        
        while self.running:
            try:
                client_sock, addr = server_sock.accept()
                logger.debug(f"Connection from {addr}")
                thread = threading.Thread(
                    target=self.handle_worker_connection,
                    args=(client_sock,),
                    daemon=True
                )
                thread.start()
            except socket.timeout:
                continue
            except Exception as e:
                logger.error(f"Error accepting connection: {e}")
        
        server_sock.close()
        logger.info("Master server stopped")
    
    def handle_worker_connection(self, sock: socket.socket):
        """Handle incoming connection from worker.
        
        Args:
            sock: Client socket
        """
        try:
            msg = recv_message(sock)
            msg_type = msg.get("type")
            
            if msg_type == "register_worker":
                self.handle_register_worker(msg, sock)
            elif msg_type == "phase_done":
                self.handle_phase_done(msg, sock)
            elif msg_type == "job_result_summary":
                self.handle_job_result(msg, sock)
            else:
                logger.warning(f"Unknown message type: {msg_type}")
                send_message(sock, {"type": "error", "message": "unknown_message_type"})
                
        except Exception as e:
            logger.error(f"Error handling worker connection: {e}")
        finally:
            sock.close()
    
    def handle_register_worker(self, msg: Dict[str, Any], sock: socket.socket):
        """Handle worker registration.
        
        Args:
            msg: Registration message
            sock: Socket to send response
        """
        worker_id = msg["worker_id"]
        host = msg["host"]
        control_port = msg["control_port"]
        shuffle_port = msg["shuffle_port"]
        
        with self.workers_lock:
            self.workers[worker_id] = WorkerInfo(
                worker_id=worker_id,
                host=host,
                control_port=control_port,
                shuffle_port=shuffle_port,
                registered_at=time.time()
            )
        
        logger.info(f"Worker registered: {worker_id} at {host}:{control_port}")
        send_message(sock, {"type": "registered", "status": "ok"})
    
    def handle_phase_done(self, msg: Dict[str, Any], sock: socket.socket):
        """Handle phase completion notification from worker.
        
        Args:
            msg: Phase done message
            sock: Socket to send response
        """
        job_id = msg["job_id"]
        worker_id = msg["worker_id"]
        phase = msg["phase"]
        
        if job_id != self.current_job_id:
            logger.warning(f"Received phase_done for unknown job: {job_id}")
            send_message(sock, {"type": "error", "message": "unknown_job"})
            return
        
        self.phase_done_workers[phase].add(worker_id)
        logger.info(f"Worker {worker_id} completed {phase} phase ({len(self.phase_done_workers[phase])}/{len(self.workers)})")
        
        # Check if all workers completed this phase
        if len(self.phase_done_workers[phase]) == len(self.workers):
            if phase == PHASE_MAP:
                self.time_map_end = time.time()
                self.time_shuffle_start = time.time()
                self.map_done_event.set()
                logger.info("All workers completed MAP phase")
            elif phase == PHASE_SHUFFLE:
                self.time_shuffle_end = time.time()
                self.shuffle_done_event.set()
                logger.info("All workers completed SHUFFLE phase")
        
        send_message(sock, {"type": "ack"})
    
    def handle_job_result(self, msg: Dict[str, Any], sock: socket.socket):
        """Handle final job results from worker.
        
        Args:
            msg: Job result message
            sock: Socket to send response
        """
        job_id = msg["job_id"]
        worker_id = msg["worker_id"]
        stats = msg.get("stats", {})
        top_n = msg.get("top_n", [])
        
        if job_id != self.current_job_id:
            logger.warning(f"Received results for unknown job: {job_id}")
            send_message(sock, {"type": "error", "message": "unknown_job"})
            return
        
        with self.results_lock:
            self.job_results[worker_id] = {
                "stats": stats,
                "top_n": top_n
            }
        
        logger.info(f"Received results from worker {worker_id}: {stats.get('unique_keys', 0)} keys")
        
        # Check if all workers sent results
        if len(self.job_results) == len(self.workers):
            self.time_reduce_end = time.time()
            self.reduce_done_event.set()
            logger.info("All workers completed REDUCE phase")
        
        send_message(sock, {"type": "ack"})
    
    def send_command_to_worker(self, worker: WorkerInfo, message: Dict[str, Any],
                               timeout: float = 10.0) -> bool:
        """Send command to worker via control port.
        
        Args:
            worker: Worker to send to
            message: Message to send
            timeout: Timeout in seconds
            
        Returns:
            True if successful
        """
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(timeout)
            sock.connect((worker.host, worker.control_port))
            send_message(sock, message)
            response = recv_message(sock)
            sock.close()
            
            if response.get("type") == "ack":
                return True
            else:
                logger.warning(f"Unexpected response from {worker.worker_id}: {response}")
                return False
                
        except Exception as e:
            logger.error(f"Failed to send command to {worker.worker_id}: {e}")
            return False
    
    def run_job(self, job_id: str, job_type: str, splits: List[str],
                params: Optional[Dict[str, Any]] = None) -> Optional[JobResult]:
        """Run a MapReduce job.
        
        Args:
            job_id: Unique job identifier
            job_type: Type of job (wordcount, langdetect, etc.)
            splits: List of file paths to process
            params: Additional job parameters
            
        Returns:
            JobResult with timings and results, or None if failed
        """
        if not self.workers:
            logger.error("No workers registered")
            return None
        
        logger.info(f"Starting job {job_id} (type: {job_type})")
        logger.info(f"Workers: {len(self.workers)}, Splits: {len(splits)}")
        
        # Reset state
        self.current_job_id = job_id
        self.job_params = params or {}
        self.phase_done_workers = {
            PHASE_MAP: set(),
            PHASE_SHUFFLE: set(),
            PHASE_REDUCE: set()
        }
        self.job_results = {}
        self.map_done_event.clear()
        self.shuffle_done_event.clear()
        self.reduce_done_event.clear()
        
        # Distribute splits round-robin
        workers_list = list(self.workers.values())
        split_buckets = round_robin_distribute(splits, len(workers_list))
        
        logger.info("Split distribution (round-robin):")
        for i, worker in enumerate(workers_list):
            logger.info(f"  {worker.worker_id}: {len(split_buckets[i])} splits")
        
        # Prepare worker info for message
        workers_info = [w.to_dict() for w in workers_list]
        
        # Start timing
        job_start_time = time.time()
        self.time_map_start = time.time()
        
        # Send start_job to all workers
        logger.info("Sending start_job to all workers...")
        for i, worker in enumerate(workers_list):
            msg = create_start_job_msg(
                job_id=job_id,
                job_type=job_type,
                splits=split_buckets[i],
                workers=workers_info,
                params=self.job_params
            )
            
            success = self.send_command_to_worker(worker, msg)
            if not success:
                logger.error(f"Failed to start job on worker {worker.worker_id}")
                # Continue with other workers
        
        # Wait for all MAP phases to complete
        logger.info("Waiting for MAP phase completion...")
        if not self.map_done_event.wait(timeout=PHASE_SYNC_TIMEOUT):
            logger.error("Timeout waiting for MAP phase completion")
            return None
        
        t_map = self.time_map_end - self.time_map_start
        logger.info(f"MAP phase completed in {t_map:.2f}s")
        
        # Wait for all SHUFFLE phases to complete
        logger.info("Waiting for SHUFFLE phase completion...")
        if not self.shuffle_done_event.wait(timeout=PHASE_SYNC_TIMEOUT):
            logger.error("Timeout waiting for SHUFFLE phase completion")
            return None
        
        t_shuffle = self.time_shuffle_end - self.time_shuffle_start
        logger.info(f"SHUFFLE phase completed in {t_shuffle:.2f}s")
        
        # Send begin_reduce to all workers
        logger.info("Sending begin_reduce to all workers...")
        self.time_reduce_start = time.time()
        
        for worker in workers_list:
            msg = create_begin_reduce_msg(job_id)
            self.send_command_to_worker(worker, msg)
        
        # Wait for all results
        logger.info("Waiting for REDUCE phase completion...")
        if not self.reduce_done_event.wait(timeout=PHASE_SYNC_TIMEOUT):
            logger.error("Timeout waiting for REDUCE phase completion")
            return None
        
        t_reduce = self.time_reduce_end - self.time_reduce_start
        t_total = time.time() - job_start_time
        
        logger.info(f"REDUCE phase completed in {t_reduce:.2f}s")
        logger.info(f"Job completed in {t_total:.2f}s")
        
        # Aggregate results
        total_unique_keys = 0
        total_count = 0
        all_top_words = []
        
        with self.results_lock:
            for worker_id, result in self.job_results.items():
                stats = result["stats"]
                total_unique_keys += stats.get("unique_keys", 0)
                total_count += stats.get("total_count", 0)
                all_top_words.extend(result.get("top_n", []))
        
        # Merge and sort top words
        word_counts = defaultdict(int)
        for word, count in all_top_words:
            word_counts[word] += count
        
        top_words = sorted(word_counts.items(), key=lambda x: x[1], reverse=True)[:20]
        
        logger.info(f"Total unique keys: {total_unique_keys}")
        logger.info(f"Total count: {total_count}")
        logger.info(f"Top 3 words: {top_words[:3]}")
        
        return JobResult(
            job_id=job_id,
            num_workers=len(self.workers),
            num_splits=len(splits),
            t_map=t_map,
            t_shuffle=t_shuffle,
            t_reduce=t_reduce,
            t_total=t_total,
            total_unique_keys=total_unique_keys,
            total_count=total_count,
            top_words=top_words,
            worker_results=dict(self.job_results)
        )
    
    def save_results_to_csv(self, result: JobResult, csv_path: str):
        """Save job results to CSV file.
        
        Args:
            result: Job result to save
            csv_path: Path to CSV file
        """
        file_exists = os.path.exists(csv_path)
        
        with open(csv_path, 'a', newline='') as f:
            writer = csv.writer(f)
            
            if not file_exists:
                # Write header
                writer.writerow([
                    'timestamp', 'job_id', 'num_workers', 'num_splits',
                    't_map', 't_shuffle', 't_reduce', 't_total',
                    'unique_keys', 'total_count', 'speedup'
                ])
            
            # Write data
            writer.writerow([
                datetime.now().isoformat(),
                result.job_id,
                result.num_workers,
                result.num_splits,
                f"{result.t_map:.3f}",
                f"{result.t_shuffle:.3f}",
                f"{result.t_reduce:.3f}",
                f"{result.t_total:.3f}",
                result.total_unique_keys,
                result.total_count,
                ""  # Speedup calculated later
            ])
        
        logger.info(f"Results saved to {csv_path}")
    
    def save_results_to_json(self, result: JobResult, json_path: str):
        """Save detailed job results to JSON file.
        
        Args:
            result: Job result to save
            json_path: Path to JSON file
        """
        data = {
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
                "top_words": result.top_words
            },
            "worker_results": result.worker_results
        }
        
        with open(json_path, 'w') as f:
            json.dump(data, f, indent=2)
        
        logger.info(f"Detailed results saved to {json_path}")
    
    def wait_for_workers(self, expected_count: int, timeout: float = 60.0) -> bool:
        """Wait for workers to register.
        
        Args:
            expected_count: Number of workers to wait for
            timeout: Timeout in seconds
            
        Returns:
            True if expected workers registered
        """
        start_time = time.time()
        
        while len(self.workers) < expected_count:
            if time.time() - start_time > timeout:
                logger.error(f"Timeout waiting for workers. Got {len(self.workers)}/{expected_count}")
                return False
            time.sleep(0.5)
        
        logger.info(f"All {expected_count} workers registered")
        return True
    
    def run(self):
        """Start master and run until stopped."""
        logger.info(f"Master starting on {self.hostname}:{self.port}")
        
        # Start server in background
        self.server_thread = threading.Thread(target=self.start_server, daemon=True)
        self.server_thread.start()
        
        logger.info("Master ready to accept workers")
        
        try:
            # Keep main thread alive
            while self.running:
                time.sleep(1)
        except KeyboardInterrupt:
            logger.info("Shutting down master...")
            self.running = False
        
        if self.server_thread:
            self.server_thread.join(timeout=5)
        
        logger.info("Master stopped")


def main():
    """Main entry point for master."""
    parser = argparse.ArgumentParser(description="Shavadoop MapReduce Master")
    parser.add_argument("--port", type=int, default=DEFAULT_MASTER_PORT,
                       help="Master port")
    parser.add_argument("--log-level", default="INFO",
                       choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                       help="Logging level")
    
    args = parser.parse_args()
    
    # Set logging level
    logging.getLogger().setLevel(getattr(logging, args.log_level))
    
    # Create and run master
    master = Master(port=args.port)
    master.run()


if __name__ == "__main__":
    main()
