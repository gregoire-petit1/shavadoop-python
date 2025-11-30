"""TCP protocol for JSON message exchange between master and workers."""

import json
import socket
from typing import Any, Dict


def recv_exact(sock: socket.socket, size: int) -> bytes:
    """Receive exactly `size` bytes from socket.
    
    Args:
        sock: Socket to read from
        size: Number of bytes to receive
        
    Returns:
        Bytes received
        
    Raises:
        ConnectionError: If socket closes before receiving all bytes
    """
    data = b""
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            raise ConnectionError("Socket closed before payload complete")
        data += chunk
    return data


def recv_message(sock: socket.socket) -> Dict[str, Any]:
    """Receive a JSON message from socket.
    
    Protocol: 4 bytes (big-endian) for payload size, then JSON payload.
    
    Args:
        sock: Socket to read from
        
    Returns:
        Parsed JSON message as dictionary
        
    Raises:
        ConnectionError: If socket closes unexpectedly
        json.JSONDecodeError: If payload is not valid JSON
    """
    size_bytes = recv_exact(sock, 4)
    size = int.from_bytes(size_bytes, "big")
    payload = recv_exact(sock, size)
    return json.loads(payload.decode("utf-8"))


def send_message(sock: socket.socket, payload: Dict[str, Any]) -> None:
    """Send a JSON message through socket.
    
    Protocol: 4 bytes (big-endian) for payload size, then JSON payload.
    
    Args:
        sock: Socket to write to
        payload: Dictionary to serialize as JSON
        
    Raises:
        socket.error: If sending fails
    """
    data = json.dumps(payload).encode("utf-8")
    sock.sendall(len(data).to_bytes(4, "big"))
    sock.sendall(data)


def create_message(msg_type: str, **kwargs) -> Dict[str, Any]:
    """Create a message with standard format.
    
    Args:
        msg_type: Type of message (e.g., "start_job", "phase_done")
        **kwargs: Additional fields for the message
        
    Returns:
        Message dictionary with "type" field and additional fields
    """
    msg = {"type": msg_type}
    msg.update(kwargs)
    return msg


def create_register_worker_msg(worker_id: str, host: str, 
                               control_port: int, shuffle_port: int) -> Dict[str, Any]:
    """Create a register_worker message."""
    return create_message(
        "register_worker",
        worker_id=worker_id,
        host=host,
        control_port=control_port,
        shuffle_port=shuffle_port
    )


def create_start_job_msg(job_id: str, job_type: str, splits: list, 
                         workers: list, params: Dict[str, Any]) -> Dict[str, Any]:
    """Create a start_job message."""
    return create_message(
        "start_job",
        job_id=job_id,
        job_type=job_type,
        splits=splits,
        workers=workers,
        params=params
    )


def create_phase_done_msg(job_id: str, worker_id: str, phase: str) -> Dict[str, Any]:
    """Create a phase_done message."""
    return create_message(
        "phase_done",
        job_id=job_id,
        worker_id=worker_id,
        phase=phase
    )


def create_begin_reduce_msg(job_id: str) -> Dict[str, Any]:
    """Create a begin_reduce message."""
    return create_message("begin_reduce", job_id=job_id)


def create_shuffle_data_msg(job_id: str, partition: int, 
                            counts: Dict[str, int]) -> Dict[str, Any]:
    """Create a shuffle_data message."""
    return create_message(
        "shuffle_data",
        job_id=job_id,
        partition=partition,
        counts=counts
    )


def create_job_result_msg(job_id: str, worker_id: str, stats: Dict[str, Any],
                         top_n: list = None) -> Dict[str, Any]:
    """Create a job_result_summary message."""
    return create_message(
        "job_result_summary",
        job_id=job_id,
        worker_id=worker_id,
        stats=stats,
        top_n=top_n or []
    )


def create_ping_msg() -> Dict[str, Any]:
    """Create a ping message."""
    return create_message("ping")


def create_pong_msg() -> Dict[str, Any]:
    """Create a pong message."""
    return create_message("pong")


def create_error_msg(error: str, details: str = "") -> Dict[str, Any]:
    """Create an error message."""
    return create_message("error", error=error, details=details)
