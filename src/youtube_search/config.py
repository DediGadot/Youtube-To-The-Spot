"""
Configuration module for YouTube Education Pipeline.

This module loads API keys from environment variables and defines
all configuration constants used throughout the application.

Third-party dependencies:
- python-dotenv: https://pypi.org/project/python-dotenv/
- loguru: https://loguru.readthedocs.io/

Sample input: N/A (configuration only)
Expected output: Configuration constants available for import
"""

import os
from dotenv import load_dotenv
from loguru import logger

# Load environment variables from .env file
load_dotenv()

# API Keys
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY')
YOUTUBE_API_KEY = os.getenv('YOUTUBE_API_KEY')

# Validate API keys exist
if not OPENAI_API_KEY:
    raise ValueError("OPENAI_API_KEY not found in environment variables")
if not YOUTUBE_API_KEY:
    raise ValueError("YOUTUBE_API_KEY not found in environment variables")

# OpenAI Configuration
OPENAI_MODEL = "gpt-4-turbo"
OPENAI_TEMPERATURE = 0.0  # Deterministic outputs
OPENAI_TIMEOUT_SECONDS = 30

# YouTube Configuration
MAX_VIDEOS_PER_SEARCH = 5

# Transcript Configuration
SEGMENT_DURATION_SECONDS = 30
SEGMENT_OVERLAP_SECONDS = 5

# Analysis Configuration
MIN_CONFIDENCE_THRESHOLD = 0.7

# Cache Configuration
CACHE_DB_PATH = "cache.db"

# Transcript Fetcher Configuration
# Optional: Path to cookies.txt file (Netscape format) for bypassing bot detection
# See: https://github.com/yt-dlp/yt-dlp/wiki/FAQ#how-do-i-pass-cookies-to-yt-dlp
COOKIE_FILE = os.getenv('COOKIE_FILE', None)

# Logging Configuration
LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO')
logger.add("youtube_search.log", rotation="10 MB", level=LOG_LEVEL)


if __name__ == "__main__":
    """Validation: Check that configuration loads correctly."""
    import sys

    failures = []
    total_tests = 3

    # Test 1: API keys are not empty strings or default values
    if not OPENAI_API_KEY or OPENAI_API_KEY == "sk-your-key-here":
        failures.append("OPENAI_API_KEY is not set or is the default value")
    if not YOUTUBE_API_KEY or YOUTUBE_API_KEY == "AIza-your-key-here":
        failures.append("YOUTUBE_API_KEY is not set or is the default value")

    # Test 2: Model is correct
    if OPENAI_MODEL != "gpt-4-turbo":
        failures.append(f"Expected OPENAI_MODEL='gpt-4-turbo', got '{OPENAI_MODEL}'")

    # Test 3: Confidence threshold is 0.7
    if MIN_CONFIDENCE_THRESHOLD != 0.7:
        failures.append(f"Expected MIN_CONFIDENCE_THRESHOLD=0.7, got {MIN_CONFIDENCE_THRESHOLD}")

    # Report results
    if failures:
        print(f"❌ VALIDATION FAILED - {len(failures)} of {total_tests} tests failed:")
        for f in failures:
            print(f"  - {f}")
        sys.exit(1)
    else:
        print(f"✅ VALIDATION PASSED - All {total_tests} configuration tests successful")
        print(f"   OpenAI Model: {OPENAI_MODEL}")
        print(f"   Min Confidence: {MIN_CONFIDENCE_THRESHOLD}")
        print(f"   Cache Path: {CACHE_DB_PATH}")
        print(f"   Segment Duration: {SEGMENT_DURATION_SECONDS}s")
        print(f"   Segment Overlap: {SEGMENT_OVERLAP_SECONDS}s")
        sys.exit(0)
