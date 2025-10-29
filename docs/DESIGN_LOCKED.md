# YouTube Education Pipeline - LOCKED DESIGN v1.0

**Status**: LOCKED
**Version**: 1.0
**Date**: 2025-10-29
**Last Updated**: 2025-10-29

## 🔒 LOCKED DECISIONS

This document contains the finalized design with all critical decisions made. Do NOT deviate from these specifications without updating this document.

### Critical Design Decisions

#### 1. OpenAI Model Selection [LOCKED]
**Decision**: GPT-4-turbo for BOTH query parsing AND timestamp analysis
**Rationale**: Superior understanding of technical terminology and context justifies the higher cost
**Cost Impact**: ~$10/day for 1000 queries (vs. $2/day for GPT-3.5)
**Implementation**:
```python
OPENAI_MODEL = "gpt-4-turbo"  # Use for all OpenAI calls
OPENAI_COST_PER_1K_TOKENS = 0.01  # For budget tracking
```

#### 2. Cache Strategy [LOCKED]
**Decision**: Smart cache with negative feedback invalidation
**Behavior**:
- Cache results by default for speed and cost savings
- Re-analyze ONLY when user feedback indicates poor quality (user_feedback = -1)
- Never invalidate high-confidence results without negative feedback
- Store user_feedback field: 1=good, -1=bad, 0=unknown

**Implementation**:
```python
def should_use_cache(query_hash: str, feedback: int) -> bool:
    """Returns True unless there's negative feedback."""
    if feedback == -1:  # User marked as bad result
        return False  # Force re-analysis
    return True  # Use cache
```

#### 3. Failure Mode [LOCKED]
**Decision**: ALWAYS fail fast with clear error messages
**No Fallbacks**:
- NO heuristic timestamp detection (25% rule)
- NO partial results without timestamps
- NO "best guess" responses

**Error Handling**:
```python
# If OpenAI API fails:
raise QueryParseError("Unable to parse query. Please try again.")

# If YouTube API quota exceeded:
raise QuotaExceededError("Daily API limit reached. Try again tomorrow.")

# If no transcripts available:
raise TranscriptUnavailableError("Video has no captions available.")

# If analysis confidence < 0.7:
raise LowConfidenceError("Cannot reliably identify timestamp in this video.")
```

#### 4. MVP Scope [LOCKED]
**Phase 1 Deliverables** (Core pipeline only):
1. `query_parser.py` - Basic OpenAI GPT-4 integration for query parsing
2. `video_finder.py` - YouTube API search with minimal filtering
3. `timestamp_analyzer.py` - Transcript fetch + GPT-4 timestamp analysis
4. `cache.py` - SQLite with 3 tables (video_cache, query_results, successful_patterns)

**Explicitly EXCLUDED from MVP**:
- ❌ Edge case handlers (empty query, spam detection, rate limiting)
- ❌ CLI interface (library only)
- ❌ Video scoring algorithm (use YouTube's default ranking)
- ❌ Advanced filtering rules (duration, banned terms, etc.)
- ❌ User feedback collection mechanism
- ❌ Metrics and monitoring
- ❌ Progressive enhancements
- ❌ Query type detection

**Success Criteria**: ONE test query ("fix bike chain") returns a working YouTube URL with timestamp.

## Problem Statement

People are terrible at searching YouTube. They type "bike broken" when they mean "rear derailleur adjustment" and then watch 10 minutes of intro content before finding the solution.

**What we're building**: A system that understands imprecise user intent and returns the EXACT moment in a video where the solution begins.

## Architecture

```
User Query → Query Parser → Video Finder → Timestamp Analyzer → Result
                  ↓              ↓               ↓
                             Cache Layer
```

## Component Specifications

### 1. Query Parser (`query_parser.py`)

**Purpose**: Convert user's vague query into structured search data
**Technology**: OpenAI GPT-4-turbo API
**Input**: Raw user string (e.g., "bike broken")
**Output**: Structured JSON with search queries and context

**OpenAI Prompt Template** [LOCKED]:
```
Extract the action and object from this user input, and generate 3-5 YouTube search queries.
Important: Users don't know technical terms. Translate their description into proper terms.

User input: "{input}"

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

**Function Signature**:
```python
def parse(self, user_input: str) -> dict:
    """
    Parse user query using GPT-4-turbo.

    Args:
        user_input: Raw user query string

    Returns:
        dict: {
            'action': str,
            'object': str,
            'search_queries': list[str],
            'context_phrases': list[str]
        }

    Raises:
        QueryParseError: If OpenAI API fails or returns invalid JSON
    """
```

### 2. Video Finder (`video_finder.py`)

**Purpose**: Find relevant YouTube videos using search queries
**Technology**: YouTube Data API v3
**Input**: List of search queries from parser
**Output**: List of video IDs with metadata

**API Usage** [LOCKED]:
```python
def find_videos(self, search_queries: list[str], max_results: int = 5) -> list[dict]:
    """
    Search YouTube for relevant videos.

    For MVP: Use first search query only, no filtering, accept YouTube's ranking.

    Args:
        search_queries: List of search terms from query parser
        max_results: Maximum videos to return (default: 5)

    Returns:
        list[dict]: Video metadata including video_id, title, channel

    Raises:
        VideoNotFoundError: If no videos found
        QuotaExceededError: If YouTube API quota exceeded
    """
    # MVP: Use only first query to save quota
    query = search_queries[0]

    response = self.youtube.search().list(
        q=query,
        part='id,snippet',
        type='video',
        maxResults=max_results,
        videoCaption='closedCaption',  # Must have captions
        relevanceLanguage='en'
    ).execute()
```

**YouTube API Quota**:
- Each search: 100 units
- Daily quota: 10,000 units (100 searches/day max)
- MVP strategy: Use only 1 query per request to conserve quota

### 3. Timestamp Analyzer (`timestamp_analyzer.py`)

**Purpose**: Find exact timestamp where instruction begins
**Technology**: youtube-transcript-api + OpenAI GPT-4-turbo
**Input**: video_id + user_context from parser
**Output**: timestamp (seconds) + confidence score

**Process**:
1. Fetch transcript using youtube-transcript-api
2. Chunk into 30-second segments with 5-second overlap
3. Send to GPT-4 with analysis prompt
4. Return timestamp + confidence

**Analysis Prompt** [LOCKED]:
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
If confidence < 0.7, return error instead.
```

**Function Signature**:
```python
def analyze(self, video_id: str, user_context: dict) -> dict:
    """
    Analyze video transcript to find instruction start timestamp.

    Args:
        video_id: YouTube video ID
        user_context: Parsed query context (action, object, phrases)

    Returns:
        dict: {
            'video_id': str,
            'timestamp': int,
            'confidence': float,
            'reason': str
        }

    Raises:
        TranscriptUnavailableError: If video has no captions
        LowConfidenceError: If confidence < 0.7
    """
```

### 4. Cache Layer (`cache.py`)

**Purpose**: Store results to avoid repeated API calls
**Technology**: SQLite (local file database)
**Location**: `cache.db` in project root

**Database Schema** [LOCKED]:
```sql
-- Main cache table
CREATE TABLE IF NOT EXISTS video_cache (
    video_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    channel_name TEXT,
    transcript TEXT,  -- Full transcript as JSON string
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    accessed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    access_count INTEGER DEFAULT 0
);

-- Query-to-result mapping
CREATE TABLE IF NOT EXISTS query_results (
    query_hash TEXT PRIMARY KEY,
    video_id TEXT NOT NULL,
    timestamp INTEGER NOT NULL,
    confidence REAL NOT NULL,
    reason TEXT,
    user_feedback INTEGER DEFAULT 0,  -- 1=good, -1=bad, 0=unknown
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    hit_count INTEGER DEFAULT 1,
    FOREIGN KEY (video_id) REFERENCES video_cache(video_id)
);

-- Learning patterns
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

-- Indexes
CREATE INDEX IF NOT EXISTS idx_query_hash ON query_results(query_hash);
CREATE INDEX IF NOT EXISTS idx_feedback ON query_results(user_feedback);
```

**Cache Lookup Logic** [LOCKED]:
```python
def get_cached_result(self, user_input: str) -> Optional[dict]:
    """
    Look up cached result for user query.

    Returns None if:
    - Query not in cache
    - Cached result has negative feedback (user_feedback = -1)

    Returns cached result if:
    - Query in cache AND user_feedback >= 0
    """
    query_hash = hashlib.sha256(user_input.lower().strip().encode()).hexdigest()

    result = self.conn.execute("""
        SELECT * FROM query_results
        WHERE query_hash = ? AND user_feedback >= 0
    """, (query_hash,)).fetchone()

    if result:
        # Update access tracking
        self.conn.execute("""
            UPDATE video_cache
            SET accessed_at = CURRENT_TIMESTAMP, access_count = access_count + 1
            WHERE video_id = ?
        """, (result['video_id'],))

        self.conn.execute("""
            UPDATE query_results SET hit_count = hit_count + 1
            WHERE query_hash = ?
        """, (query_hash,))

        self.conn.commit()

    return dict(result) if result else None
```

## Data Flow [LOCKED]

```python
def process_request(user_input: str) -> dict:
    """
    Main pipeline function.

    Args:
        user_input: Raw user query string

    Returns:
        dict: {
            'video_url': str,  # Full YouTube URL with timestamp
            'video_id': str,
            'timestamp': int,
            'confidence': float,
            'title': str,
            'channel': str
        }

    Raises:
        QueryParseError: Cannot parse query
        VideoNotFoundError: No videos found
        TranscriptUnavailableError: No captions
        LowConfidenceError: Cannot find timestamp with confidence >= 0.7
        QuotaExceededError: API quota exhausted
    """
    # 1. Check cache first
    cache = VideoCache()
    cached_result = cache.get_cached_result(user_input)
    if cached_result:
        return cached_result

    # 2. Parse query
    parser = QueryParser()
    query_data = parser.parse(user_input)  # Can raise QueryParseError

    # 3. Find videos
    finder = VideoFinder()
    videos = finder.find_videos(query_data['search_queries'])  # Can raise VideoNotFoundError

    # 4. Analyze first video only (MVP scope)
    analyzer = TimestampAnalyzer()
    video = videos[0]  # Try first video only

    analysis = analyzer.analyze(video['id'], query_data)  # Can raise errors

    # 5. Cache the result
    result = {
        'video_url': f"https://youtube.com/watch?v={video['id']}&t={analysis['timestamp']}",
        'video_id': video['id'],
        'timestamp': analysis['timestamp'],
        'confidence': analysis['confidence'],
        'title': video['title'],
        'channel': video['channel_name']
    }

    cache.cache_result(user_input, query_data, result)

    return result
```

## Dependencies [LOCKED]

**pyproject.toml dependencies**:
```toml
[project]
name = "youtube-search"
version = "0.1.0"
dependencies = [
    "openai>=1.0.0",
    "google-api-python-client>=2.0.0",
    "youtube-transcript-api>=0.6.0",
    "python-dotenv>=1.0.0",
    "loguru>=0.7.0"
]
```

**Explicitly NOT included**:
- No typer (no CLI in MVP)
- No pytest (tests come after validation functions work)
- No linting tools (functionality first, style later)

## Configuration [LOCKED]

**Environment Variables**:
```bash
# .env file
OPENAI_API_KEY=sk-...
YOUTUBE_API_KEY=AIza...
```

**Config Constants**:
```python
# config.py
import os
from dotenv import load_dotenv

load_dotenv()

# API Keys
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY')
YOUTUBE_API_KEY = os.getenv('YOUTUBE_API_KEY')
if not OPENAI_API_KEY or not YOUTUBE_API_KEY:
    raise ValueError("API keys must be set in .env file")

# Model Configuration
OPENAI_MODEL = "gpt-4-turbo"
OPENAI_TEMPERATURE = 0.0  # Deterministic responses

# Limits
MAX_VIDEOS_PER_SEARCH = 5
SEGMENT_DURATION_SECONDS = 30
SEGMENT_OVERLAP_SECONDS = 5
MIN_CONFIDENCE_THRESHOLD = 0.7

# Cache
CACHE_DB_PATH = "cache.db"
```

## Error Handling [LOCKED]

**Custom Exceptions**:
```python
class PipelineError(Exception):
    """Base exception for all pipeline errors."""
    pass

class QueryParseError(PipelineError):
    """OpenAI failed to parse query or returned invalid JSON."""
    pass

class VideoNotFoundError(PipelineError):
    """YouTube search returned no results."""
    pass

class TranscriptUnavailableError(PipelineError):
    """Video has no captions available."""
    pass

class LowConfidenceError(PipelineError):
    """Analysis confidence below threshold (< 0.7)."""
    pass

class QuotaExceededError(PipelineError):
    """YouTube API quota exhausted for today."""
    pass
```

**Error Response Format**:
```python
{
    "error": True,
    "error_type": "QueryParseError",
    "message": "Unable to parse query. Please try again.",
    "user_input": "original query string"
}
```

## Performance Specifications [LOCKED]

**Expected Latency**:
- Query parsing (GPT-4): ~2-3 seconds
- Video search (YouTube): ~500ms
- Transcript fetch: ~1 second
- Timestamp analysis (GPT-4): ~2-3 seconds
- **Total (uncached)**: ~6-8 seconds
- **Total (cached)**: <100ms

**Cost Per Request**:
- OpenAI GPT-4: ~$0.02 per request (2 calls)
- YouTube API: Free tier sufficient
- Storage: SQLite = free
- **Total**: ~$0.02 per uncached request

**API Quotas**:
- YouTube: 10,000 units/day = ~100 searches/day
- OpenAI: Tier-dependent (assume adequate for development)

## Implementation Order [LOCKED]

**Phase 1 (MVP) - In sequence**:

1. **Setup** (Day 1)
   - Initialize project structure
   - Create pyproject.toml with dependencies
   - Set up .env file with API keys
   - Create config.py

2. **Cache Layer** (Day 1-2)
   - Implement cache.py with SQLite schema
   - Validation function: Store and retrieve test data

3. **Query Parser** (Day 2-3)
   - Implement query_parser.py with GPT-4 integration
   - Validation function: Parse "fix bike chain" query

4. **Video Finder** (Day 3-4)
   - Implement video_finder.py with YouTube API
   - Validation function: Search "fix bike chain" returns videos

5. **Timestamp Analyzer** (Day 4-5)
   - Implement timestamp_analyzer.py with transcript + GPT-4
   - Validation function: Analyze specific video returns timestamp

6. **Integration** (Day 5-6)
   - Wire all components together in main pipeline
   - Validation function: End-to-end test with "fix bike chain"

7. **Error Handling** (Day 6)
   - Add custom exceptions
   - Test error cases (no transcript, API failures)

**Success Criteria**:
```python
# This must work before MVP is complete:
result = process_request("fix bike chain")
assert result['video_url'].startswith('https://youtube.com/watch?v=')
assert result['timestamp'] > 0
assert result['confidence'] >= 0.7
print("✅ MVP Complete")
```

## What This Design Intentionally Avoids

- ❌ Computer vision / video frame analysis
- ❌ Custom ML models or training
- ❌ Microservices architecture
- ❌ Heuristic fallbacks (25% rule, action words)
- ❌ Advanced video scoring algorithms
- ❌ Query type detection
- ❌ Multi-language support
- ❌ User authentication
- ❌ API rate limiting per user
- ❌ Metrics and monitoring dashboards
- ❌ Progressive enhancements

All of the above are potential Phase 2+ features, but NOT in MVP scope.

## Validation Requirements [LOCKED]

Per CLAUDE.md standards, each module MUST have a validation function in `if __name__ == "__main__":` block that:

1. Uses REAL data (never fake inputs)
2. Compares actual output to expected results
3. Reports ALL failures (not just first one)
4. Exits with code 1 if ANY test fails
5. Exits with code 0 ONLY if ALL tests pass
6. Never prints "All Tests Passed" unless explicitly verified

**Example Validation Function**:
```python
if __name__ == "__main__":
    import sys

    failures = []

    # Test 1: Basic query parsing
    try:
        result = parse("fix bike chain")
        if result['action'] != 'fixing':
            failures.append(f"Expected action='fixing', got '{result['action']}'")
        if 'bike chain' not in result['object'].lower():
            failures.append(f"Expected object containing 'bike chain', got '{result['object']}'")
    except Exception as e:
        failures.append(f"Test 1 failed with exception: {e}")

    # Report results
    if failures:
        print(f"❌ VALIDATION FAILED - {len(failures)} errors:")
        for f in failures:
            print(f"  - {f}")
        sys.exit(1)
    else:
        print("✅ VALIDATION PASSED - All tests successful")
        sys.exit(0)
```

## Codex Integration [LOCKED]

Use codex CLI tool to:
1. ✅ Verify this locked design for consistency and completeness
2. ✅ Research package documentation after 3 validation failures
3. ✅ Search for implementation best practices when stuck

Do NOT use codex to:
- ❌ Auto-generate untested code
- ❌ Replace manual implementation of core logic
- ❌ Generate tests before validation functions work

## Document Version Control

This is a LOCKED design document. Any changes require:
1. Updating version number
2. Adding change log entry below
3. Team approval (or user approval for solo projects)

### Change Log

**v1.0 (2025-10-29)**:
- Initial locked design
- Clarified: GPT-4-turbo for all OpenAI calls
- Clarified: Smart cache with negative feedback invalidation
- Clarified: Always fail fast, no fallbacks
- Clarified: MVP = core pipeline only, no extras
- Locked all component specifications
- Locked database schema
- Locked error handling approach
- Locked implementation order

---

**End of Locked Design Document**

*"The best code is code that doesn't exist. The second best is code that's so simple a junior developer can understand it in 5 minutes and fix it at 3 AM."*

This design prioritizes simplicity, clarity, and working software over premature optimization and feature bloat.
