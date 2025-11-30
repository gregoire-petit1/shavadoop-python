"""File processing utilities for MapReduce."""

import hashlib
import os
import re
import zlib
from collections import defaultdict
from typing import Dict, Iterable, List, Tuple


def tokenize(text: str) -> Iterable[str]:
    """Extract words from text using regex pattern.
    
    Pattern supports:
    - ASCII letters (A-Z, a-z)
    - Accented characters (À-ÖØ-öø-ÿ)
    - Numbers (0-9)
    - Apostrophes (for contractions)
    
    Args:
        text: Input text to tokenize
        
    Yields:
        Lowercased tokens
    """
    pattern = r"[A-Za-zÀ-ÖØ-öø-ÿ0-9']+"
    for match in re.finditer(pattern, text.lower()):
        yield match.group(0)


def count_words_in_lines(lines: Iterable[str]) -> Dict[str, int]:
    """Count word frequencies from lines of text.
    
    Args:
        lines: Iterable of text lines
        
    Returns:
        Dictionary mapping words to counts
    """
    counts = defaultdict(int)
    for line in lines:
        for token in tokenize(line):
            counts[token] += 1
    return dict(counts)


def count_words_in_file(path: str, encoding: str = "utf-8") -> Dict[str, int]:
    """Count word frequencies in entire file.
    
    Args:
        path: Path to file
        encoding: Text encoding (default: utf-8)
        
    Returns:
        Dictionary mapping words to counts
    """
    counts = defaultdict(int)
    with open(path, "r", encoding=encoding, errors="ignore") as f:
        for line in f:
            for token in tokenize(line):
                counts[token] += 1
    return dict(counts)


def count_words_in_file_chunk(path: str, start: int, end: int, 
                               encoding: str = "utf-8") -> Dict[str, int]:
    """Count word frequencies in a file chunk (byte range).
    
    Skips partial line at chunk start to avoid splitting words.
    
    Args:
        path: Path to file
        start: Start byte offset
        end: End byte offset (exclusive)
        encoding: Text encoding
        
    Returns:
        Dictionary mapping words to counts
    """
    counts = defaultdict(int)
    total_size = os.path.getsize(path)
    start = max(0, start)
    end = min(end, total_size)
    
    if start >= end:
        return dict(counts)
    
    with open(path, "r", encoding=encoding, errors="ignore") as f:
        f.seek(start)
        # Skip partial line at start
        if start > 0:
            f.readline()
        
        position = f.tell()
        while position < end:
            line = f.readline()
            if not line:
                break
            position = f.tell()
            for token in tokenize(line):
                counts[token] += 1
    
    return dict(counts)


def partition_key_by_hash(key: str, num_partitions: int, 
                          hash_algo: str = "md5") -> int:
    """Compute partition for a key using hash modulo.
    
    Args:
        key: Key to partition
        num_partitions: Number of partitions
        hash_algo: Hash algorithm (md5, sha1, crc32)
        
    Returns:
        Partition ID (0 to num_partitions-1)
    """
    if num_partitions <= 0:
        return 0
    
    encoded = key.encode("utf-8")
    
    if hash_algo == "crc32":
        hash_val = zlib.crc32(encoded)
    elif hash_algo == "sha1":
        hash_val = int(hashlib.sha1(encoded).hexdigest(), 16)
    else:  # md5 (default)
        hash_val = int(hashlib.md5(encoded).hexdigest(), 16)
    
    return hash_val % num_partitions


def split_file_into_chunks(path: str, chunk_size: int) -> List[Tuple[int, int]]:
    """Split file into byte range chunks.
    
    Args:
        path: Path to file
        chunk_size: Size of each chunk in bytes
        
    Returns:
        List of (start, end) byte ranges
    """
    size = os.path.getsize(path)
    if chunk_size <= 0:
        return [(0, size)]
    
    chunks = []
    start = 0
    while start < size:
        end = min(start + chunk_size, size)
        chunks.append((start, end))
        start = end
    
    return chunks


def round_robin_distribute(items: List[any], num_buckets: int) -> List[List[any]]:
    """Distribute items into buckets using round-robin.
    
    Args:
        items: List of items to distribute
        num_buckets: Number of buckets
        
    Returns:
        List of buckets, each containing assigned items
    """
    buckets = [[] for _ in range(num_buckets)]
    for i, item in enumerate(items):
        bucket_id = i % num_buckets
        buckets[bucket_id].append(item)
    return buckets


def get_file_size(path: str) -> int:
    """Get file size in bytes.
    
    Args:
        path: Path to file
        
    Returns:
        Size in bytes, or 0 if file doesn't exist
    """
    try:
        return os.path.getsize(path)
    except (OSError, FileNotFoundError):
        return 0


def ensure_dir(path: str) -> None:
    """Ensure directory exists, creating if necessary.
    
    Args:
        path: Directory path
    """
    os.makedirs(path, exist_ok=True)
