# Phase 1 Implementation Plan
**Project**: YouTube Education Pipeline
**Phase**: MVP (Core Pipeline Only)
**Based On**: DESIGN_LOCKED.md v1.0
**Created**: 2025-10-29

## Overview

This document breaks down the MVP implementation into specific, testable tasks. Each task represents one module with a working validation function.

**Success Criteria**: The query `process_request("fix bike chain")` returns a valid YouTube URL with timestamp and confidence ≥ 0.7.

---

## Implementation Principles (from CLAUDE.md)

1. **Function-First**: Prefer simple functions over classes
2. **Real Data Validation**: Every module must have `if __name__ == "__main__":` validation with actual data
3. **Results Before Tests**: Validation functions must work BEFORE writing formal tests
4. **Results Before Lint**: Functionality MUST work before addressing linting issues
5. **External Research After 3 Failures**: Use web search/perplexity after 3 consecutive validation failures
6. **Track All Failures**: Validation must report ALL failures, not just the first one
7. **Exit Codes**: Use exit(1) for failure, exit(0) for success only when ALL tests pass

---

## Task Breakdown

### Task 0: Project Setup
**Estimated Time**: 1-2 hours
**Dependencies**: None

#### Deliverables:
1. Initialize project structure
2. Create `pyproject.toml` with dependencies
3. Create `.env.example` template
4. Set up actual `.env` with API keys (not committed)
5. Create `src/youtube_search/` package structure

#### Directory Structure:
```
youtube-search/
├── .env.example              # Template for API keys
├── .env                      # Actual keys (gitignored)
├── .gitignore
├── pyproject.toml
├── docs/
│   ├── DESIGN.md
│   ├── DESIGN_LOCKED.md
│   ├── DESIGN_VERIFICATION_REPORT.md
│   └── tasks/
│       └── PHASE_1_IMPLEMENTATION.md  # This file
├── src/
│   └── youtube_search/
│       ├── __init__.py
│       ├── config.py
│       ├── cache.py
│       ├── query_parser.py
│       ├── video_finder.py
│       ├── timestamp_analyzer.py
│       └── pipeline.py
└── venv/                      # Virtual environment
```

#### pyproject.toml Content:
```toml
[project]
name = "youtube-search"
version = "0.1.0"
description = "YouTube education pipeline that finds exact timestamps in tutorial videos"
requires-python = ">=3.8"
dependencies = [
    "openai>=1.0.0",
    "google-api-python-client>=2.0.0",
    "youtube-transcript-api>=0.6.0",
    "python-dotenv>=1.0.0",
    "loguru>=0.7.0",
]

[build-system]
requires = ["setuptools>=61.0"]
build-backend = "setuptools.build_module"
```

#### .env.example Content:
```bash
# OpenAI API Key - Get from https://platform.openai.com/api-keys
OPENAI_API_KEY=sk-your-key-here

# YouTube Data API Key - Get from https://console.cloud.google.com/apis/credentials
YOUTUBE_API_KEY=AIza-your-key-here
```

#### config.py Content:
```python
"""
Configuration module for YouTube Education Pipeline.

This module loads API keys from environment variables and defines
all configuration constants used throughout the application.

Third-party dependencies:
- python-dotenv: https://pypi.org/project/python-dotenv/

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

# Logging Configuration
LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO')
logger.add("youtube_search.log", rotation="10 MB", level=LOG_LEVEL)


if __name__ == "__main__":
    """Validation: Check that configuration loads correctly."""
    import sys

    failures = []

    # Test 1: API keys are not empty strings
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
        print(f"❌ VALIDATION FAILED - {len(failures)} of 3 tests failed:")
        for f in failures:
            print(f"  - {f}")
        sys.exit(1)
    else:
        print("✅ VALIDATION PASSED - All 3 configuration tests successful")
        print(f"   OpenAI Model: {OPENAI_MODEL}")
        print(f"   Min Confidence: {MIN_CONFIDENCE_THRESHOLD}")
        print(f"   Cache Path: {CACHE_DB_PATH}")
        sys.exit(0)
```

#### Validation:
```bash
# 1. Install dependencies
uv sync

# 2. Copy .env.example to .env and add real API keys
cp .env.example .env
# Edit .env with your actual keys

# 3. Validate configuration
uv run src/youtube_search/config.py
# Expected: "✅ VALIDATION PASSED - All 3 configuration tests successful"
```

#### Completion Criteria:
- [ ] Directory structure created
- [ ] pyproject.toml contains all dependencies
- [ ] .env file exists with real API keys (not committed)
- [ ] .gitignore excludes .env and venv/
- [ ] `uv run src/youtube_search/config.py` passes validation

---

### Task 1: Cache Layer (`cache.py`)
**Estimated Time**: 3-4 hours
**Dependencies**: Task 0 (config.py)

#### Purpose:
Implement SQLite database for caching video data and query results.

#### Function Signatures:
```python
class VideoCache:
    def __init__(self, db_path: str = None)
    def _init_schema(self) -> None
    def get_cached_result(self, user_input: str) -> Optional[dict]
    def cache_result(self, user_input: str, parsed_query: dict, result: dict, transcript: str = None) -> None
    def _hash_query(self, user_input: str) -> str
```

#### Database Schema (from DESIGN_LOCKED.md):
```sql
CREATE TABLE IF NOT EXISTS video_cache (
    video_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    channel_name TEXT,
    transcript TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    accessed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    access_count INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS query_results (
    query_hash TEXT PRIMARY KEY,
    video_id TEXT NOT NULL,
    timestamp INTEGER NOT NULL,
    confidence REAL NOT NULL,
    reason TEXT,
    user_feedback INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    hit_count INTEGER DEFAULT 1,
    FOREIGN KEY (video_id) REFERENCES video_cache(video_id)
);

CREATE TABLE IF NOT EXISTS successful_patterns (
    pattern_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_input TEXT,
    parsed_action TEXT,
    parsed_object TEXT,
    video_id TEXT,
    timestamp INTEGER,
    user_feedback INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_query_hash ON query_results(query_hash);
CREATE INDEX IF NOT EXISTS idx_feedback ON query_results(user_feedback);
```

#### Validation Function Requirements:
Test with REAL data:
1. Create cache instance
2. Store a test result (video_id="dQw4w9WgXcQ", timestamp=43, confidence=0.85)
3. Retrieve the same result
4. Verify retrieved data matches stored data
5. Test cache hit increments hit_count
6. Test that negative feedback (user_feedback=-1) prevents cache retrieval

#### Expected Validation Output:
```
✅ VALIDATION PASSED - All 6 cache tests successful
   - Schema created successfully
   - Result stored successfully
   - Result retrieved successfully
   - Retrieved data matches stored data
   - Hit count incremented correctly
   - Negative feedback prevents cache retrieval
```

#### Completion Criteria:
- [ ] cache.py file exists with all required functions
- [ ] SQLite database created with correct schema
- [ ] `uv run src/youtube_search/cache.py` passes all 6 validations
- [ ] cache.db file created in project root

---

### Task 2: Query Parser (`query_parser.py`)
**Estimated Time**: 4-5 hours
**Dependencies**: Task 0 (config.py)

#### Purpose:
Parse user queries using OpenAI GPT-4-turbo to extract structured search data.

#### Function Signatures:
```python
class QueryParseError(Exception):
    """Custom exception for query parsing failures."""
    pass

class QueryParser:
    def __init__(self, api_key: str = None)
    def parse(self, user_input: str) -> dict
    def _build_prompt(self, user_input: str) -> str
    def _call_openai(self, prompt: str) -> dict
```

#### OpenAI Integration:
```python
import openai
from youtube_search.config import OPENAI_API_KEY, OPENAI_MODEL, OPENAI_TEMPERATURE

openai.api_key = OPENAI_API_KEY

response = openai.chat.completions.create(
    model=OPENAI_MODEL,
    messages=[
        {"role": "system", "content": "You are a query parser that extracts structured data."},
        {"role": "user", "content": prompt}
    ],
    temperature=OPENAI_TEMPERATURE,
    response_format={"type": "json_object"}
)
```

#### Prompt Template (from DESIGN_LOCKED.md line 107):
```
Extract the action and object from this user input, and generate 3-5 YouTube search queries.
Important: Users don't know technical terms. Translate their description into proper terms.

User input: "{user_input}"

Return JSON:
{
  "action": "main verb (fixing, adjusting, replacing, cleaning)",
  "object": "what they're working with (use PROPER technical terms)",
  "search_queries": [
    "most specific query with technical terms",
    "simpler version for beginners",
    "alternative phrasing"
  ],
  "context_phrases": ["specific symptoms or problems mentioned"]
}

Examples:
- "bike weird noise" → search_queries: ["bike bottom bracket noise", "bicycle clicking sound when pedaling"]
- "cook pad thai" → search_queries: ["authentic pad thai recipe", "how to make pad thai at home"]
```

#### Validation Function Requirements:
Test with REAL queries (no mocking OpenAI):
1. Query: "fix bike chain"
   - Expected action: "fixing" or "repairing"
   - Expected object: contains "bike" and "chain"
   - Expected: 3-5 search queries
2. Query: "make pad thai"
   - Expected action: "making" or "cooking"
   - Expected object: contains "pad thai"
3. Query: "broken skateboard"
   - Expected: Returns valid structured JSON
4. Test error handling: Empty string should raise QueryParseError

#### Expected Validation Output:
```
✅ VALIDATION PASSED - All 4 query parsing tests successful
   - "fix bike chain": action='fixing', object='bike chain', 3 search queries
   - "make pad thai": action='making', object='pad thai', 4 search queries
   - "broken skateboard": valid JSON structure
   - Empty query raises QueryParseError as expected
```

#### Completion Criteria:
- [ ] query_parser.py file exists with all required functions
- [ ] Successfully calls OpenAI GPT-4-turbo API
- [ ] Returns valid JSON structure
- [ ] `uv run src/youtube_search/query_parser.py` passes all 4 validations
- [ ] Handles errors gracefully (raises QueryParseError on failure)

#### 🔴 EXTERNAL RESEARCH TRIGGER:
If validation fails 3 consecutive times with different approaches, use web search to research:
- "OpenAI GPT-4-turbo JSON mode Python example"
- "openai python library structured output"
- Current OpenAI API best practices

---

### Task 3: Video Finder (`video_finder.py`)
**Estimated Time**: 4-5 hours
**Dependencies**: Task 0 (config.py)

#### Purpose:
Search YouTube for relevant videos using YouTube Data API v3.

#### Function Signatures:
```python
class VideoNotFoundError(Exception):
    """Custom exception when no videos found."""
    pass

class QuotaExceededError(Exception):
    """Custom exception when YouTube API quota exceeded."""
    pass

class VideoFinder:
    def __init__(self, api_key: str = None)
    def find_videos(self, search_queries: list[str], max_results: int = 5) -> list[dict]
    def _search_youtube(self, query: str, max_results: int) -> list
    def _get_video_details(self, video_ids: list[str]) -> list[dict]
```

#### YouTube API Integration:
```python
from googleapiclient.discovery import build
from youtube_search.config import YOUTUBE_API_KEY, MAX_VIDEOS_PER_SEARCH

youtube = build('youtube', 'v3', developerKey=YOUTUBE_API_KEY)

# Search for videos
search_response = youtube.search().list(
    q=query,
    part='id,snippet',
    type='video',
    maxResults=max_results,
    videoCaption='closedCaption',  # Must have captions
    relevanceLanguage='en'
).execute()

# Get video details
videos_response = youtube.videos().list(
    id=','.join(video_ids),
    part='statistics,contentDetails,snippet'
).execute()
```

#### Return Format:
```python
[
    {
        'id': 'video_id_string',
        'title': 'Video Title',
        'channel_name': 'Channel Name',
        'duration': 'PT10M30S',  # ISO 8601 duration
        'view_count': 12345,
        'like_count': 678
    },
    ...
]
```

#### Validation Function Requirements:
Test with REAL YouTube API (no mocking):
1. Search: ["fix bike chain"]
   - Expected: Returns 5 videos
   - Expected: All videos have captions (videoCaption filter working)
   - Expected: All videos have 'id', 'title', 'channel_name'
2. Search: ["asdfghqwerty123456789impossible"]
   - Expected: Raises VideoNotFoundError (no results)
3. Test: Multiple queries (use only first one per MVP spec)
   - Search: ["make pancakes", "pancake recipe", "cooking pancakes"]
   - Expected: Uses only first query, returns results

#### Expected Validation Output:
```
✅ VALIDATION PASSED - All 3 video finder tests successful
   - "fix bike chain": found 5 videos with captions
   - Impossible query raises VideoNotFoundError as expected
   - Multiple queries: correctly uses only first query
```

#### Completion Criteria:
- [ ] video_finder.py file exists with all required functions
- [ ] Successfully calls YouTube Data API v3
- [ ] Returns videos with required fields
- [ ] `uv run src/youtube_search/video_finder.py` passes all 3 validations
- [ ] Handles quota errors (raises QuotaExceededError)

#### 🔴 EXTERNAL RESEARCH TRIGGER:
If validation fails 3 consecutive times with different approaches, use web search to research:
- "YouTube Data API v3 Python example"
- "google-api-python-client youtube search"
- "YouTube API videoCaption filter"

---

### Task 4: Timestamp Analyzer (`timestamp_analyzer.py`)
**Estimated Time**: 5-6 hours
**Dependencies**: Task 0 (config.py), Task 2 (query_parser.py concepts)

#### Purpose:
Analyze video transcripts using GPT-4-turbo to find exact instruction start timestamp.

#### Function Signatures:
```python
class TranscriptUnavailableError(Exception):
    """Custom exception when video has no captions."""
    pass

class LowConfidenceError(Exception):
    """Custom exception when analysis confidence < threshold."""
    pass

class TimestampAnalyzer:
    def __init__(self, openai_api_key: str = None)
    def analyze(self, video_id: str, user_context: dict) -> dict
    def _get_transcript(self, video_id: str) -> list
    def _create_segments(self, transcript: list) -> list
    def _analyze_with_llm(self, segments: list, user_context: dict) -> dict
    def _build_analysis_prompt(self, segments: list, user_context: dict) -> str
```

#### Transcript Fetching:
```python
from youtube_transcript_api import YouTubeTranscriptApi

# Get transcript
transcript_list = YouTubeTranscriptApi.list_transcripts(video_id)
try:
    transcript = transcript_list.find_manually_created_transcript(['en'])
except:
    transcript = transcript_list.find_generated_transcript(['en'])

transcript_data = transcript.fetch()
# Returns: [{'text': '...', 'start': 0.0, 'duration': 3.5}, ...]
```

#### Segmentation Logic:
```python
def _create_segments(self, transcript: list) -> list:
    """
    Create 30-second segments with 5-second overlap.

    Args:
        transcript: List of {'text', 'start', 'duration'} dicts

    Returns:
        List of {'start': int, 'text': str} segments
    """
    segments = []
    current_segment = {'start': 0, 'text': '', 'entries': []}

    for entry in transcript:
        current_segment['entries'].append(entry)
        current_segment['text'] += ' ' + entry['text']

        # Check if segment duration exceeded
        if entry['start'] - current_segment['start'] >= SEGMENT_DURATION_SECONDS:
            segments.append({
                'start': int(current_segment['start']),
                'text': current_segment['text']
            })

            # Start new segment with overlap
            overlap_start = entry['start'] - SEGMENT_OVERLAP_SECONDS
            current_segment = {
                'start': overlap_start,
                'text': '',
                'entries': [e for e in current_segment['entries']
                           if e['start'] > overlap_start]
            }

    # Don't forget last segment
    if current_segment['text']:
        segments.append({
            'start': int(current_segment['start']),
            'text': current_segment['text']
        })

    return segments
```

#### Analysis Prompt (from DESIGN_LOCKED.md line 225):
```
Analyze this video transcript to find where the ACTUAL instruction begins.

User wants to: {action} {object}
Specific issues mentioned: {context_phrases}

Transcript segments:
[0s - 30s]: {segment_text}
[25s - 55s]: {segment_text}
...

Find the SINGLE BEST timestamp where the relevant instruction/demonstration begins.

Important rules:
1. SKIP introductions, channel promos, "hey guys", personal stories
2. SKIP tool lists and material prep
3. Find where they START the actual task (look for "first", "start by", "begin with")
4. The timestamp should be 1-2 seconds BEFORE the instruction starts

Return JSON:
{
    "timestamp": <seconds as integer>,
    "confidence": <0.0 to 1.0>,
    "reason": "one sentence explaining why this timestamp"
}

Minimum confidence threshold: 0.7
If confidence < 0.7, indicate this in your response.
```

#### Return Format:
```python
{
    'video_id': 'video_id_string',
    'timestamp': 120,  # seconds
    'confidence': 0.85,
    'reason': 'First mentions "remove the rear wheel" at this point'
}
```

#### Validation Function Requirements:
Test with REAL video and transcript:
1. Use known good video: "dQw4w9WgXcQ" (has English captions)
   - Context: {'action': 'watching', 'object': 'music video', 'context_phrases': []}
   - Expected: Returns timestamp > 0, confidence > 0.7
2. Use bike repair video (search first to get real video_id)
   - Context: {'action': 'fixing', 'object': 'bike chain', 'context_phrases': ['chain fell off']}
   - Expected: Returns valid timestamp
3. Test transcript unavailable: Use private video ID "INVALID_VIDEO_ID"
   - Expected: Raises TranscriptUnavailableError
4. Test low confidence: Use unrelated video
   - Expected: Raises LowConfidenceError if confidence < 0.7

#### Expected Validation Output:
```
✅ VALIDATION PASSED - All 4 timestamp analyzer tests successful
   - Test video: timestamp=5, confidence=0.82
   - Bike repair video: timestamp=120, confidence=0.78
   - Invalid video raises TranscriptUnavailableError as expected
   - Low confidence check working correctly
```

#### Completion Criteria:
- [ ] timestamp_analyzer.py file exists with all required functions
- [ ] Successfully fetches YouTube transcripts
- [ ] Creates 30-second segments with 5-second overlap
- [ ] Calls GPT-4-turbo with analysis prompt
- [ ] `uv run src/youtube_search/timestamp_analyzer.py` passes all 4 validations
- [ ] Raises appropriate exceptions (TranscriptUnavailableError, LowConfidenceError)

#### 🔴 EXTERNAL RESEARCH TRIGGER:
If validation fails 3 consecutive times with different approaches, use web search to research:
- "youtube-transcript-api Python example"
- "YouTube transcript API auto-generated captions"
- "OpenAI GPT-4 analyze text segments"

---

### Task 5: Main Pipeline Integration (`pipeline.py`)
**Estimated Time**: 3-4 hours
**Dependencies**: Tasks 1, 2, 3, 4 (all components)

#### Purpose:
Wire all components together into single end-to-end pipeline.

#### Function Signature:
```python
def process_request(user_input: str) -> dict:
    """
    Main pipeline function that orchestrates all components.

    Args:
        user_input: Raw user query string (e.g., "fix bike chain")

    Returns:
        dict: {
            'video_url': str,       # Full YouTube URL with timestamp
            'video_id': str,
            'timestamp': int,
            'confidence': float,
            'title': str,
            'channel': str,
            'cached': bool          # True if result came from cache
        }

    Raises:
        QueryParseError: Cannot parse query
        VideoNotFoundError: No videos found
        TranscriptUnavailableError: No captions
        LowConfidenceError: Cannot find timestamp with confidence >= 0.7
        QuotaExceededError: API quota exhausted
    """
```

#### Implementation (from DESIGN_LOCKED.md line 292):
```python
def process_request(user_input: str) -> dict:
    from youtube_search.cache import VideoCache
    from youtube_search.query_parser import QueryParser
    from youtube_search.video_finder import VideoFinder
    from youtube_search.timestamp_analyzer import TimestampAnalyzer
    from loguru import logger

    logger.info(f"Processing request: {user_input}")

    # 1. Check cache first
    cache = VideoCache()
    cached_result = cache.get_cached_result(user_input)
    if cached_result:
        logger.info("Cache hit")
        cached_result['cached'] = True
        return cached_result

    logger.info("Cache miss, proceeding with full pipeline")

    # 2. Parse query
    parser = QueryParser()
    query_data = parser.parse(user_input)
    logger.info(f"Parsed query: action='{query_data['action']}', object='{query_data['object']}'")

    # 3. Find videos
    finder = VideoFinder()
    videos = finder.find_videos(query_data['search_queries'])
    logger.info(f"Found {len(videos)} videos")

    # 4. Analyze first video only (MVP scope)
    analyzer = TimestampAnalyzer()
    video = videos[0]
    logger.info(f"Analyzing video: {video['title']}")

    analysis = analyzer.analyze(video['id'], query_data)
    logger.info(f"Analysis complete: timestamp={analysis['timestamp']}, confidence={analysis['confidence']}")

    # 5. Build result
    result = {
        'video_url': f"https://youtube.com/watch?v={video['id']}&t={analysis['timestamp']}",
        'video_id': video['id'],
        'timestamp': analysis['timestamp'],
        'confidence': analysis['confidence'],
        'title': video['title'],
        'channel': video['channel_name'],
        'cached': False
    }

    # 6. Cache the result
    cache.cache_result(user_input, query_data, result)
    logger.info("Result cached successfully")

    return result
```

#### Validation Function Requirements:
Test COMPLETE end-to-end pipeline with REAL queries:

1. **Test 1**: "fix bike chain"
   - Expected: Returns YouTube URL starting with "https://youtube.com/watch?v="
   - Expected: timestamp > 0
   - Expected: confidence >= 0.7
   - Expected: cached = False (first run)

2. **Test 2**: "fix bike chain" (second time)
   - Expected: Same result as Test 1
   - Expected: cached = True
   - Expected: Faster than Test 1 (< 1 second)

3. **Test 3**: "make pancakes"
   - Expected: Returns different video than Test 1
   - Expected: Valid URL, timestamp, confidence

4. **Test 4**: Empty string ""
   - Expected: Raises QueryParseError

5. **Test 5**: Video with no captions (if found)
   - Expected: Raises TranscriptUnavailableError

#### Expected Validation Output:
```
Testing YouTube Education Pipeline - End to End
================================================

Test 1: "fix bike chain" (uncached)
  ⏱️  Processing time: 7.2s
  ✅ Valid YouTube URL: https://youtube.com/watch?v=abc123&t=120
  ✅ Timestamp: 120s
  ✅ Confidence: 0.85
  ✅ Cached: False

Test 2: "fix bike chain" (cached)
  ⏱️  Processing time: 0.05s
  ✅ Same result as Test 1
  ✅ Cached: True
  ✅ Much faster than uncached

Test 3: "make pancakes"
  ⏱️  Processing time: 6.8s
  ✅ Valid YouTube URL: https://youtube.com/watch?v=xyz789&t=45
  ✅ Different video than Test 1

Test 4: Empty query
  ✅ Raises QueryParseError as expected

Test 5: Error handling
  ✅ Exception handling working correctly

========================================
✅ VALIDATION PASSED - All 5 pipeline tests successful
   End-to-end pipeline is working correctly
   MVP SUCCESS CRITERIA MET ✓
========================================
```

#### Completion Criteria:
- [ ] pipeline.py file exists with process_request() function
- [ ] Successfully integrates all 4 components
- [ ] Cache working (second query is fast)
- [ ] Error handling working (raises appropriate exceptions)
- [ ] `uv run src/youtube_search/pipeline.py` passes all 5 validations
- [ ] **MVP SUCCESS CRITERIA MET**: "fix bike chain" returns valid YouTube URL with timestamp

---

## Final Validation

Once all tasks complete, run final end-to-end validation:

```bash
# Test the complete pipeline
uv run src/youtube_search/pipeline.py

# Expected output:
# ✅ VALIDATION PASSED - All 5 pipeline tests successful
#    MVP SUCCESS CRITERIA MET ✓
```

---

## MVP Completion Checklist

### Code Deliverables:
- [ ] config.py - Configuration with API keys
- [ ] cache.py - SQLite caching layer
- [ ] query_parser.py - GPT-4 query parsing
- [ ] video_finder.py - YouTube API search
- [ ] timestamp_analyzer.py - Transcript analysis
- [ ] pipeline.py - End-to-end integration

### Validation Requirements:
- [ ] All 6 modules have working validation functions
- [ ] All validation functions use REAL data (no mocks)
- [ ] All validation functions report ALL failures
- [ ] All validation functions exit with correct codes (0/1)
- [ ] End-to-end test passes: "fix bike chain" → valid URL

### Files Created:
- [ ] pyproject.toml with dependencies
- [ ] .env with real API keys (not committed)
- [ ] .env.example (committed)
- [ ] .gitignore (excludes .env, venv/, cache.db)
- [ ] cache.db (created at runtime)
- [ ] youtube_search.log (created at runtime)

### Success Criteria Met:
- [ ] Query "fix bike chain" returns YouTube URL with timestamp
- [ ] Timestamp has confidence >= 0.7
- [ ] Second query is cached (< 1 second)
- [ ] Error handling works (raises correct exceptions)

---

## Post-MVP Tasks (Not in Phase 1)

The following are explicitly EXCLUDED from MVP and can be addressed in Phase 2:

- ❌ CLI interface (typer)
- ❌ Formal pytest tests
- ❌ Video scoring algorithm
- ❌ Advanced filtering (duration, views, banned terms)
- ❌ User feedback collection UI
- ❌ Metrics and monitoring
- ❌ Query type detection
- ❌ Multi-language support
- ❌ Rate limiting
- ❌ Input sanitization
- ❌ Retry logic for API failures
- ❌ Concurrent video analysis

---

## Troubleshooting

### Common Issues:

**Issue 1**: OpenAI API returns non-JSON response
- **Solution**: Ensure `response_format={"type": "json_object"}` is set
- **Research**: "OpenAI GPT-4-turbo JSON mode"

**Issue 2**: YouTube API quota exceeded
- **Solution**: Use known video IDs for testing instead of searching
- **Workaround**: Wait 24 hours for quota reset

**Issue 3**: No transcripts available
- **Solution**: Test with known good video IDs that have captions
- **Example**: "dQw4w9WgXcQ" has English auto-generated captions

**Issue 4**: Validation fails 3 times
- **Action**: MUST use external research per CLAUDE.md standards
- **Tools**: Web search, Perplexity, package documentation

---

## Notes

1. **Follow CLAUDE.md standards**: Results before tests, results before lint
2. **Use real data**: No mocking in validation functions
3. **Track all failures**: Validation must report every failure
4. **Exit codes matter**: 0 for success, 1 for any failure
5. **External research**: After 3 consecutive failures, research solutions
6. **Logging**: Use loguru for all logging, not print statements
7. **Type hints**: Add during implementation for clarity

---

**This plan is LOCKED and ready for implementation.**

Next step: Begin Task 0 (Project Setup)
