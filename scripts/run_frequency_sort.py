#!/usr/bin/env python3
"""Second MapReduce: Sort words by frequency bins and alphabetically."""

import argparse
import json
import logging
import os
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from utils.constants import LOG_FORMAT, LOG_DATE_FORMAT
from utils.file_utils import ensure_dir

logging.basicConfig(level=logging.INFO, format=LOG_FORMAT, datefmt=LOG_DATE_FORMAT)
logger = logging.getLogger(__name__)


def parse_frequency_bins(bins_str: str) -> List[Tuple[int, int]]:
    """Parse frequency bins from string.
    
    Args:
        bins_str: Comma-separated bins (e.g., "1-10,11-100,101-1000,1001-inf")
        
    Returns:
        List of (min, max) tuples. max=-1 means infinity.
    """
    bins = []
    for bin_spec in bins_str.split(','):
        bin_spec = bin_spec.strip()
        if not bin_spec:
            continue
        
        parts = bin_spec.split('-')
        if len(parts) != 2:
            raise ValueError(f"Invalid bin specification: {bin_spec}")
        
        min_val = int(parts[0])
        max_val = -1 if parts[1].lower() in ('inf', 'infinity') else int(parts[1])
        
        bins.append((min_val, max_val))
    
    # Sort bins by min value
    bins.sort(key=lambda x: x[0])
    
    return bins


def assign_to_bin(frequency: int, bins: List[Tuple[int, int]]) -> int:
    """Assign frequency to a bin.
    
    Args:
        frequency: Word frequency
        bins: List of (min, max) bin ranges
        
    Returns:
        Bin index (0-based)
    """
    for i, (min_val, max_val) in enumerate(bins):
        if max_val == -1:  # Infinity
            if frequency >= min_val:
                return i
        else:
            if min_val <= frequency <= max_val:
                return i
    
    # Default to last bin
    return len(bins) - 1


def load_wordcount_results(input_dir: str) -> Dict[str, int]:
    """Load word count results from directory.
    
    Expects files with format: word<tab>count per line.
    
    Args:
        input_dir: Directory containing result files
        
    Returns:
        Dictionary mapping words to counts
    """
    word_counts = {}
    
    # Find all result files
    result_files = []
    for root, dirs, files in os.walk(input_dir):
        for file in files:
            if file.endswith('.json'):
                result_files.append(os.path.join(root, file))
            elif file.endswith('.txt') or 'top' in file.lower() or 'words' in file.lower():
                result_files.append(os.path.join(root, file))
    
    logger.info(f"Found {len(result_files)} result files")
    
    for file_path in result_files:
        logger.debug(f"Loading {file_path}")
        
        try:
            if file_path.endswith('.json'):
                # JSON format
                with open(file_path, 'r') as f:
                    data = json.load(f)
                    
                    # Try different JSON structures
                    if 'results' in data and 'top_words' in data['results']:
                        for word, count in data['results']['top_words']:
                            if word not in word_counts:
                                word_counts[word] = 0
                            word_counts[word] += count
                    elif 'top_words' in data:
                        for word, count in data['top_words']:
                            if word not in word_counts:
                                word_counts[word] = 0
                            word_counts[word] += count
            else:
                # Text format: word<tab>count
                with open(file_path, 'r') as f:
                    for line in f:
                        line = line.strip()
                        if not line or line.startswith('#'):
                            continue
                        
                        parts = line.split('\t')
                        if len(parts) >= 2:
                            word = parts[0]
                            try:
                                count = int(parts[1])
                                if word not in word_counts:
                                    word_counts[word] = 0
                                word_counts[word] += count
                            except ValueError:
                                continue
        except Exception as e:
            logger.warning(f"Failed to load {file_path}: {e}")
            continue
    
    logger.info(f"Loaded {len(word_counts)} unique words")
    return word_counts


def compute_frequency_statistics(word_counts: Dict[str, int]) -> Dict[str, any]:
    """Compute statistics about word frequencies.
    
    Args:
        word_counts: Dictionary of word counts
        
    Returns:
        Statistics dictionary
    """
    if not word_counts:
        return {}
    
    frequencies = list(word_counts.values())
    
    stats = {
        'total_words': len(word_counts),
        'total_count': sum(frequencies),
        'min_frequency': min(frequencies),
        'max_frequency': max(frequencies),
        'mean_frequency': sum(frequencies) / len(frequencies),
    }
    
    # Compute percentiles
    sorted_freqs = sorted(frequencies)
    stats['p50'] = sorted_freqs[len(sorted_freqs) // 2]
    stats['p90'] = sorted_freqs[int(len(sorted_freqs) * 0.9)]
    stats['p95'] = sorted_freqs[int(len(sorted_freqs) * 0.95)]
    stats['p99'] = sorted_freqs[int(len(sorted_freqs) * 0.99)]
    
    return stats


def sort_by_frequency_bins(word_counts: Dict[str, int],
                           bins: List[Tuple[int, int]],
                           output_dir: str):
    """Sort words into frequency bins and save results.
    
    Args:
        word_counts: Dictionary of word counts
        bins: List of frequency bins
        output_dir: Output directory
    """
    # Assign words to bins
    bin_words = [[] for _ in bins]
    
    for word, count in word_counts.items():
        bin_idx = assign_to_bin(count, bins)
        bin_words[bin_idx].append((word, count))
    
    # Sort each bin
    for bin_idx, words in enumerate(bin_words):
        min_freq, max_freq = bins[bin_idx]
        
        # Sort by frequency (descending), then alphabetically (ascending)
        sorted_words = sorted(words, key=lambda x: (-x[1], x[0]))
        
        # Save to file
        bin_label = f"{min_freq}-{max_freq if max_freq != -1 else 'inf'}"
        output_file = os.path.join(output_dir, f"freq_bin_{bin_label}.txt")
        
        logger.info(f"Bin {bin_label}: {len(sorted_words)} words")
        
        with open(output_file, 'w') as f:
            f.write(f"# Frequency bin: {bin_label}\n")
            f.write(f"# Total words: {len(sorted_words)}\n")
            f.write(f"# Format: word<tab>frequency\n")
            f.write("#\n")
            
            for word, count in sorted_words:
                f.write(f"{word}\t{count}\n")
        
        logger.info(f"Saved {output_file}")
        
        # Also save top 100 of this bin
        if len(sorted_words) > 0:
            top_file = os.path.join(output_dir, f"freq_bin_{bin_label}_top100.txt")
            with open(top_file, 'w') as f:
                for word, count in sorted_words[:100]:
                    f.write(f"{word}\t{count}\n")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Second MapReduce: Sort words by frequency bins",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Use default bins
  python run_frequency_sort.py --input-dir results/wordcount_job

  # Custom bins
  python run_frequency_sort.py --input-dir results/wordcount_job \\
    --bins "1-5,6-50,51-500,501-5000,5001-inf"

  # From Amdahl experiment
  python run_frequency_sort.py --input-dir results_amdahl_20231201 \\
    --output-dir results_freq_sort
        """
    )
    
    parser.add_argument("--input-dir", required=True,
                       help="Directory containing WordCount results")
    parser.add_argument("--output-dir", default=None,
                       help="Output directory (default: input_dir/frequency_sorted)")
    parser.add_argument("--bins", default="1-10,11-100,101-1000,1001-10000,10001-inf",
                       help="Comma-separated frequency bins")
    parser.add_argument("--log-level", default="INFO",
                       choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                       help="Logging level")
    
    args = parser.parse_args()
    
    # Set logging level
    logging.getLogger().setLevel(getattr(logging, args.log_level))
    
    logger.info("=" * 80)
    logger.info("Shavadoop - Second MapReduce: Frequency Sorting")
    logger.info(f"Input: {args.input_dir}")
    logger.info("=" * 80)
    
    # Parse bins
    try:
        bins = parse_frequency_bins(args.bins)
        logger.info(f"Frequency bins: {len(bins)}")
        for i, (min_val, max_val) in enumerate(bins):
            max_str = "inf" if max_val == -1 else str(max_val)
            logger.info(f"  Bin {i+1}: {min_val}-{max_str}")
    except Exception as e:
        logger.error(f"Failed to parse bins: {e}")
        return 1
    
    # Check input directory
    if not os.path.exists(args.input_dir):
        logger.error(f"Input directory not found: {args.input_dir}")
        return 1
    
    # Create output directory
    if args.output_dir:
        output_dir = args.output_dir
    else:
        output_dir = os.path.join(args.input_dir, "frequency_sorted")
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = f"{output_dir}_{timestamp}"
    ensure_dir(output_dir)
    logger.info(f"Output: {output_dir}")
    
    # Load word counts
    logger.info("")
    logger.info("Loading WordCount results...")
    word_counts = load_wordcount_results(args.input_dir)
    
    if not word_counts:
        logger.error("No word counts loaded")
        return 1
    
    # Compute statistics
    logger.info("")
    logger.info("Computing frequency statistics...")
    stats = compute_frequency_statistics(word_counts)
    
    logger.info(f"Total unique words: {stats['total_words']:,}")
    logger.info(f"Total word count: {stats['total_count']:,}")
    logger.info(f"Frequency range: {stats['min_frequency']} - {stats['max_frequency']:,}")
    logger.info(f"Mean frequency: {stats['mean_frequency']:.2f}")
    logger.info(f"Percentiles: p50={stats['p50']}, p90={stats['p90']}, p95={stats['p95']}, p99={stats['p99']}")
    
    # Save statistics
    stats_file = os.path.join(output_dir, "frequency_statistics.json")
    with open(stats_file, 'w') as f:
        json.dump(stats, f, indent=2)
    logger.info(f"Statistics saved to {stats_file}")
    
    # Sort into bins
    logger.info("")
    logger.info("Sorting words into frequency bins...")
    sort_by_frequency_bins(word_counts, bins, output_dir)
    
    # Save bin summary
    summary = {
        "timestamp": timestamp,
        "input_dir": args.input_dir,
        "output_dir": output_dir,
        "bins": [
            {
                "min": min_val,
                "max": max_val if max_val != -1 else "inf",
                "label": f"{min_val}-{max_val if max_val != -1 else 'inf'}"
            }
            for min_val, max_val in bins
        ],
        "statistics": stats
    }
    
    summary_file = os.path.join(output_dir, "frequency_bins_summary.json")
    with open(summary_file, 'w') as f:
        json.dump(summary, f, indent=2)
    
    logger.info(f"Summary saved to {summary_file}")
    
    # Final summary
    logger.info("")
    logger.info("=" * 80)
    logger.info("Frequency Sorting Complete!")
    logger.info(f"Input: {args.input_dir}")
    logger.info(f"Output: {output_dir}")
    logger.info(f"Bins: {len(bins)}")
    logger.info(f"Words processed: {len(word_counts):,}")
    logger.info("=" * 80)
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
