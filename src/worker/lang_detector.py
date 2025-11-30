"""Language detection for text processing."""

import logging
from collections import defaultdict
from typing import Dict, List, Optional

try:
    from langdetect import detect, DetectorFactory
    LANGDETECT_AVAILABLE = True
    # Set seed for consistent results
    DetectorFactory.seed = 0
except ImportError:
    LANGDETECT_AVAILABLE = False

logger = logging.getLogger(__name__)


def detect_language(text: str) -> Optional[str]:
    """Detect language of text.
    
    Args:
        text: Text to analyze
        
    Returns:
        ISO 639-1 language code (e.g., 'en', 'fr', 'es') or None if detection fails
    """
    if not LANGDETECT_AVAILABLE:
        logger.warning("langdetect not available. Install with: pip install langdetect")
        return None
    
    if not text or len(text.strip()) < 20:
        return None
    
    try:
        return detect(text)
    except Exception as e:
        logger.debug(f"Language detection failed: {e}")
        return None


def detect_language_in_file(file_path: str, 
                            sample_size: int = 1000,
                            sample_length: int = 200,
                            encoding: str = "utf-8") -> Dict[str, int]:
    """Detect languages in file by sampling lines.
    
    Args:
        file_path: Path to file
        sample_size: Number of lines to sample
        sample_length: Length of text sample per detection
        encoding: File encoding
        
    Returns:
        Dictionary mapping language codes to counts
    """
    if not LANGDETECT_AVAILABLE:
        logger.warning("langdetect not available")
        return {}
    
    lang_counts = defaultdict(int)
    samples_processed = 0
    
    try:
        with open(file_path, 'r', encoding=encoding, errors='ignore') as f:
            buffer = ""
            
            for line in f:
                buffer += line
                
                # Process when buffer reaches sample_length
                if len(buffer) >= sample_length:
                    lang = detect_language(buffer)
                    if lang:
                        lang_counts[lang] += 1
                    
                    samples_processed += 1
                    buffer = ""
                    
                    # Stop after sample_size samples
                    if samples_processed >= sample_size:
                        break
            
            # Process remaining buffer
            if buffer and samples_processed < sample_size:
                lang = detect_language(buffer)
                if lang:
                    lang_counts[lang] += 1
    
    except Exception as e:
        logger.error(f"Error detecting languages in {file_path}: {e}")
    
    return dict(lang_counts)


def detect_language_in_files(file_paths: List[str],
                             sample_size: int = 1000,
                             sample_length: int = 200) -> Dict[str, int]:
    """Detect languages across multiple files.
    
    Args:
        file_paths: List of file paths
        sample_size: Number of samples per file
        sample_length: Length of text sample per detection
        
    Returns:
        Aggregated language counts
    """
    total_counts = defaultdict(int)
    
    for file_path in file_paths:
        logger.debug(f"Detecting languages in {file_path}")
        file_counts = detect_language_in_file(
            file_path,
            sample_size=sample_size,
            sample_length=sample_length
        )
        
        for lang, count in file_counts.items():
            total_counts[lang] += count
    
    return dict(total_counts)


def format_language_results(lang_counts: Dict[str, int], top_n: int = 10) -> List[tuple]:
    """Format language detection results.
    
    Args:
        lang_counts: Dictionary of language counts
        top_n: Number of top languages to return
        
    Returns:
        List of (language_code, count) tuples sorted by count
    """
    sorted_langs = sorted(lang_counts.items(), key=lambda x: x[1], reverse=True)
    return sorted_langs[:top_n]


# Language code to name mapping (common languages)
LANGUAGE_NAMES = {
    'en': 'English',
    'fr': 'French',
    'es': 'Spanish',
    'de': 'German',
    'it': 'Italian',
    'pt': 'Portuguese',
    'nl': 'Dutch',
    'ru': 'Russian',
    'zh-cn': 'Chinese (Simplified)',
    'zh-tw': 'Chinese (Traditional)',
    'ja': 'Japanese',
    'ko': 'Korean',
    'ar': 'Arabic',
    'hi': 'Hindi',
    'sv': 'Swedish',
    'no': 'Norwegian',
    'da': 'Danish',
    'fi': 'Finnish',
    'pl': 'Polish',
    'tr': 'Turkish',
    'cs': 'Czech',
    'ro': 'Romanian',
    'hu': 'Hungarian',
    'el': 'Greek',
    'uk': 'Ukrainian',
    'bg': 'Bulgarian',
    'hr': 'Croatian',
    'id': 'Indonesian',
    'th': 'Thai',
    'vi': 'Vietnamese',
}


def get_language_name(code: str) -> str:
    """Get language name from code.
    
    Args:
        code: ISO 639-1 language code
        
    Returns:
        Language name or code if unknown
    """
    return LANGUAGE_NAMES.get(code.lower(), code.upper())
