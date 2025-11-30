"""Worker node for distributed MapReduce processing."""

import argparse
import json
import logging
import os
import socket
import sys
import threading
import time
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from network.protocol import (
    send_message, recv_message,
    create_register_worker_msg, create_phase_done_msg,
    create_job_result_msg, create_pong_msg, create_error_msg
)
from utils.constants import (
    DEFAULT_WORKER_CONTROL_PORT, DEFAULT_WORKER_SHUFFLE_PORT,
    DEFAULT_MASTER_PORT, WORKER_CONNECT_TIMEOUT, SHUFFLE_BATCH_SIZE,
    JOB_TYPE_WORDCOUNT, JOB_TYPE_LANGDETECT,
    PHASE_MAP, PHASE_SHUFFLE, PHASE_REDUCE,
    LOG_FORMAT, LOG_DATE_FORMAT
)
from utils.file_utils import (
    count_words_in_file, partition_key_by_hash, tokenize
)
from worker.lang_detector import detect_language_in_files


logging.basicConfig(level=logging.INFO, format=LOG_FORMAT, datefmt=LOG_DATE_FORMAT)
logger = logging.getLogger(__name__)


@dataclass
class WorkerInfo:
    """Information about a worker in the cluster."""
    worker_id: str
    host: str
    control_port: int
    shuffle_port: int


class Worker:
    """MapReduce worker node.
    
    Handles:
    - Control server for master commands
    - Shuffle server for receiving data from other workers
    - Map phase: process local splits
    - Shuffle phase: partition and send data to other workers
    - Reduce phase: aggregate and produce final results
    """
    
    def __init__(self, worker_id: str, master_host: str, master_port: int,
                 control_port: int, shuffle_port: int):
        """Initialize worker.
        
        Args:
            worker_id: Unique identifier for this worker
            master_host: Master node hostname
            master_port: Master node port
            control_port: Port for control server
            shuffle_port: Port for shuffle server
        """
        self.worker_id = worker_id
        self.master_host = master_host
        self.master_port = master_port
        self.control_port = control_port
        self.shuffle_port = shuffle_port
        self.hostname = socket.gethostname()
        
        # Job state
        self.current_job_id = None
        self.job_type = None
        self.my_splits = []
        self.workers = []
        self.job_params = {}
        
        # Map phase results: {word: count}
        self.map_results = defaultdict(int)
        
        # Shuffle phase results: accumulated from other workers
        self.shuffle_results = defaultdict(int)
        
        # Locks for thread safety
        self.map_lock = threading.Lock()
        self.shuffle_lock = threading.Lock()
        self.job_lock = threading.Lock()
        
        # Control flags
        self.running = True
        self.map_complete = False
        self.shuffle_complete = False
        
    def register_with_master(self, max_retries: int = 30, retry_delay: float = 2.0) -> bool:
        """Register this worker with the master.
        
        Args:
            max_retries: Maximum number of connection attempts
            retry_delay: Seconds to wait between retries
            
        Returns:
            True if registration succeeded
        """
        logger.info(f"Registering with master at {self.master_host}:{self.master_port}")
        
        for attempt in range(1, max_retries + 1):
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(WORKER_CONNECT_TIMEOUT)
                sock.connect((self.master_host, self.master_port))
                
                msg = create_register_worker_msg(
                    self.worker_id, self.hostname,
                    self.control_port, self.shuffle_port
                )
                send_message(sock, msg)
                
                response = recv_message(sock)
                sock.close()
                
                if response.get("type") == "registered":
                    logger.info("Successfully registered with master")
                    return True
                else:
                    logger.error(f"Registration failed: {response}")
                    return False
                    
            except Exception as e:
                if attempt < max_retries:
                    logger.debug(f"Connection attempt {attempt}/{max_retries} failed: {e}")
                    time.sleep(retry_delay)
                else:
                    logger.error(f"Failed to register with master after {max_retries} attempts: {e}")
                    return False
        
        return False
    
    def start_control_server(self):
        """Start control server to receive commands from master."""
        server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server_sock.bind(("0.0.0.0", self.control_port))
        server_sock.listen(5)
        server_sock.settimeout(1.0)  # Allow periodic checks of self.running
        
        logger.info(f"Control server listening on port {self.control_port}")
        
        while self.running:
            try:
                client_sock, addr = server_sock.accept()
                logger.debug(f"Control connection from {addr}")
                thread = threading.Thread(
                    target=self.handle_control_connection,
                    args=(client_sock,),
                    daemon=True
                )
                thread.start()
            except socket.timeout:
                continue
            except Exception as e:
                logger.error(f"Error accepting control connection: {e}")
        
        server_sock.close()
        logger.info("Control server stopped")
    
    def handle_control_connection(self, sock: socket.socket):
        """Handle incoming control command from master.
        
        Args:
            sock: Client socket
        """
        try:
            msg = recv_message(sock)
            msg_type = msg.get("type")
            
            if msg_type == "start_job":
                self.handle_start_job(msg, sock)
            elif msg_type == "begin_reduce":
                self.handle_begin_reduce(msg, sock)
            elif msg_type == "ping":
                send_message(sock, create_pong_msg())
            else:
                logger.warning(f"Unknown message type: {msg_type}")
                send_message(sock, create_error_msg("unknown_message_type"))
                
        except Exception as e:
            logger.error(f"Error handling control connection: {e}")
            try:
                send_message(sock, create_error_msg(str(e)))
            except:
                pass
        finally:
            sock.close()
    
    def handle_start_job(self, msg: Dict[str, Any], sock: socket.socket):
        """Handle start_job command from master.
        
        Args:
            msg: Message containing job configuration
            sock: Socket to send response
        """
        with self.job_lock:
            self.current_job_id = msg["job_id"]
            self.job_type = msg["job_type"]
            self.my_splits = msg["splits"]
            self.workers = [WorkerInfo(**w) for w in msg["workers"]]
            self.job_params = msg.get("params", {})
            
            self.map_results.clear()
            self.shuffle_results.clear()
            self.map_complete = False
            self.shuffle_complete = False
        
        logger.info(f"Starting job {self.current_job_id} (type: {self.job_type})")
        logger.info(f"Assigned {len(self.my_splits)} splits")
        
        # Acknowledge job start
        send_message(sock, {"type": "ack", "status": "job_started"})
        
        # Start map phase in background thread
        thread = threading.Thread(target=self.run_map_phase, daemon=True)
        thread.start()
    
    def run_map_phase(self):
        """Execute map phase on assigned splits."""
        logger.info(f"MAP phase starting for {len(self.my_splits)} splits")
        start_time = time.time()
        
        try:
            local_counts = defaultdict(int)
            
            for split_path in self.my_splits:
                if not os.path.exists(split_path):
                    logger.warning(f"Split not found: {split_path}")
                    continue
                
                logger.debug(f"Processing split: {split_path}")
                
                if self.job_type == JOB_TYPE_WORDCOUNT:
                    split_counts = count_words_in_file(split_path)
                    for word, count in split_counts.items():
                        local_counts[word] += count
                
                elif self.job_type == JOB_TYPE_LANGDETECT:
                    # Language detection mode
                    sample_size = self.job_params.get('sample_size', 1000)
                    sample_length = self.job_params.get('sample_length', 200)
                    
                    from worker.lang_detector import detect_language_in_file
                    lang_counts = detect_language_in_file(
                        split_path,
                        sample_size=sample_size,
                        sample_length=sample_length
                    )
                    for lang, count in lang_counts.items():
                        local_counts[lang] += count
            
            with self.map_lock:
                self.map_results = local_counts
                self.map_complete = True
            
            elapsed = time.time() - start_time
            logger.info(f"MAP phase complete in {elapsed:.2f}s, {len(local_counts)} unique keys")
            
            # Notify master that map is done
            self.notify_phase_done(PHASE_MAP)
            
            # Start shuffle phase automatically
            thread = threading.Thread(target=self.run_shuffle_phase, daemon=True)
            thread.start()
            
        except Exception as e:
            logger.error(f"Error in map phase: {e}")
    
    def run_shuffle_phase(self):
        """Execute shuffle phase: send data to appropriate workers."""
        logger.info("SHUFFLE phase starting")
        start_time = time.time()
        
        try:
            with self.map_lock:
                if not self.map_complete:
                    logger.error("Map phase not complete, cannot shuffle")
                    return
                map_data = dict(self.map_results)
            
            # Partition data by destination worker
            num_workers = len(self.workers)
            partitions = [defaultdict(int) for _ in range(num_workers)]
            
            for key, count in map_data.items():
                dest_partition = partition_key_by_hash(key, num_workers)
                partitions[dest_partition][key] += count
            
            # Send data to each worker (including self)
            for partition_id, partition_data in enumerate(partitions):
                if not partition_data:
                    continue
                
                dest_worker = self.workers[partition_id]
                
                if dest_worker.worker_id == self.worker_id:
                    # Local partition, add directly
                    with self.shuffle_lock:
                        for key, count in partition_data.items():
                            self.shuffle_results[key] += count
                else:
                    # Send to remote worker
                    self.send_shuffle_data(dest_worker, partition_id, dict(partition_data))
            
            with self.shuffle_lock:
                self.shuffle_complete = True
            
            elapsed = time.time() - start_time
            logger.info(f"SHUFFLE phase complete in {elapsed:.2f}s")
            
            # Notify master that shuffle is done
            self.notify_phase_done(PHASE_SHUFFLE)
            
        except Exception as e:
            logger.error(f"Error in shuffle phase: {e}")
    
    def send_shuffle_data(self, dest_worker: WorkerInfo, partition_id: int, data: Dict[str, int]):
        """Send shuffle data to another worker.
        
        Args:
            dest_worker: Destination worker info
            partition_id: Partition identifier
            data: Dictionary of key-value pairs to send
        """
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(30.0)
            sock.connect((dest_worker.host, dest_worker.shuffle_port))
            
            msg = {
                "type": "shuffle_data",
                "job_id": self.current_job_id,
                "partition": partition_id,
                "from_worker": self.worker_id,
                "counts": data
            }
            send_message(sock, msg)
            
            response = recv_message(sock)
            sock.close()
            
            if response.get("type") != "ack":
                logger.warning(f"Unexpected response from shuffle: {response}")
                
        except Exception as e:
            logger.error(f"Failed to send shuffle data to {dest_worker.worker_id}: {e}")
    
    def start_shuffle_server(self):
        """Start shuffle server to receive data from other workers."""
        server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server_sock.bind(("0.0.0.0", self.shuffle_port))
        server_sock.listen(10)
        server_sock.settimeout(1.0)
        
        logger.info(f"Shuffle server listening on port {self.shuffle_port}")
        
        while self.running:
            try:
                client_sock, addr = server_sock.accept()
                logger.debug(f"Shuffle connection from {addr}")
                thread = threading.Thread(
                    target=self.handle_shuffle_connection,
                    args=(client_sock,),
                    daemon=True
                )
                thread.start()
            except socket.timeout:
                continue
            except Exception as e:
                logger.error(f"Error accepting shuffle connection: {e}")
        
        server_sock.close()
        logger.info("Shuffle server stopped")
    
    def handle_shuffle_connection(self, sock: socket.socket):
        """Handle incoming shuffle data from another worker.
        
        Args:
            sock: Client socket
        """
        try:
            msg = recv_message(sock)
            
            if msg.get("type") == "shuffle_data":
                counts = msg.get("counts", {})
                
                with self.shuffle_lock:
                    for key, count in counts.items():
                        self.shuffle_results[key] += count
                
                logger.debug(f"Received shuffle data: {len(counts)} keys from {msg.get('from_worker')}")
                send_message(sock, {"type": "ack"})
            else:
                logger.warning(f"Unknown shuffle message type: {msg.get('type')}")
                send_message(sock, create_error_msg("unknown_message_type"))
                
        except Exception as e:
            logger.error(f"Error handling shuffle connection: {e}")
        finally:
            sock.close()
    
    def handle_begin_reduce(self, msg: Dict[str, Any], sock: socket.socket):
        """Handle begin_reduce command from master.
        
        Args:
            msg: Message with reduce command
            sock: Socket to send response
        """
        logger.info("REDUCE phase starting")
        
        # Acknowledge reduce start
        send_message(sock, {"type": "ack", "status": "reduce_started"})
        
        # Start reduce in background
        thread = threading.Thread(target=self.run_reduce_phase, daemon=True)
        thread.start()
    
    def run_reduce_phase(self):
        """Execute reduce phase: finalize results."""
        start_time = time.time()
        
        try:
            with self.shuffle_lock:
                final_results = dict(self.shuffle_results)
            
            # Compute statistics
            total_count = sum(final_results.values())
            unique_keys = len(final_results)
            
            # Top N words
            top_n = sorted(final_results.items(), key=lambda x: x[1], reverse=True)[:20]
            
            elapsed = time.time() - start_time
            logger.info(f"REDUCE phase complete in {elapsed:.2f}s")
            logger.info(f"Final results: {unique_keys} unique keys, {total_count} total count")
            
            # Send results summary to master
            self.send_job_results(final_results, top_n)
            
        except Exception as e:
            logger.error(f"Error in reduce phase: {e}")
    
    def notify_phase_done(self, phase: str):
        """Notify master that a phase is complete.
        
        Args:
            phase: Phase name (map, shuffle, reduce)
        """
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(10.0)
            sock.connect((self.master_host, self.master_port))
            
            msg = create_phase_done_msg(self.current_job_id, self.worker_id, phase)
            send_message(sock, msg)
            
            response = recv_message(sock)
            sock.close()
            
            logger.info(f"Notified master of {phase} completion")
            
        except Exception as e:
            logger.error(f"Failed to notify phase done: {e}")
    
    def send_job_results(self, results: Dict[str, int], top_n: List[tuple]):
        """Send final job results to master.
        
        Args:
            results: Complete results dictionary
            top_n: List of (key, count) tuples for top entries
        """
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(30.0)
            sock.connect((self.master_host, self.master_port))
            
            stats = {
                "unique_keys": len(results),
                "total_count": sum(results.values()),
                "min_count": min(results.values()) if results else 0,
                "max_count": max(results.values()) if results else 0,
            }
            
            msg = create_job_result_msg(
                self.current_job_id,
                self.worker_id,
                stats,
                [(k, v) for k, v in top_n]
            )
            send_message(sock, msg)
            
            response = recv_message(sock)
            sock.close()
            
            logger.info("Job results sent to master")
            
        except Exception as e:
            logger.error(f"Failed to send job results: {e}")
    
    def run(self):
        """Start worker and run until stopped."""
        logger.info(f"Worker {self.worker_id} starting on {self.hostname}")
        logger.info(f"Control port: {self.control_port}, Shuffle port: {self.shuffle_port}")
        
        # Start servers in separate threads
        control_thread = threading.Thread(target=self.start_control_server, daemon=True)
        shuffle_thread = threading.Thread(target=self.start_shuffle_server, daemon=True)
        
        control_thread.start()
        shuffle_thread.start()
        
        # Register with master
        if not self.register_with_master():
            logger.error("Failed to register with master, exiting")
            self.running = False
            return
        
        # Keep main thread alive
        try:
            while self.running:
                time.sleep(1)
        except KeyboardInterrupt:
            logger.info("Shutting down worker...")
            self.running = False
        
        # Wait for threads to finish
        control_thread.join(timeout=5)
        shuffle_thread.join(timeout=5)
        
        logger.info("Worker stopped")


def main():
    """Main entry point for worker."""
    parser = argparse.ArgumentParser(description="Shavadoop MapReduce Worker")
    parser.add_argument("--worker-id", required=True, help="Unique worker identifier")
    parser.add_argument("--master-host", required=True, help="Master hostname")
    parser.add_argument("--master-port", type=int, default=DEFAULT_MASTER_PORT,
                       help="Master port")
    parser.add_argument("--control-port", type=int, default=DEFAULT_WORKER_CONTROL_PORT,
                       help="Control server port")
    parser.add_argument("--shuffle-port", type=int, default=DEFAULT_WORKER_SHUFFLE_PORT,
                       help="Shuffle server port")
    parser.add_argument("--log-level", default="INFO",
                       choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                       help="Logging level")
    
    args = parser.parse_args()
    
    # Set logging level
    logging.getLogger().setLevel(getattr(logging, args.log_level))
    
    # Create and run worker
    worker = Worker(
        args.worker_id,
        args.master_host,
        args.master_port,
        args.control_port,
        args.shuffle_port
    )
    
    worker.run()


if __name__ == "__main__":
    main()
