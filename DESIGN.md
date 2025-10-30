# YouTube Education Pipeline Design

## Problem Statement

People are terrible at searching YouTube. They type "bike broken" when they mean "rear derailleur adjustment" and then watch 10 minutes of some guy's life story before learning their chain is just off the sprocket.

Meanwhile, YouTube has millions of hours of educational content, but:
- 70% of tutorials have 2-minute intros about subscribing and bell icons
- Search returns "TOP 10 BIKE FAILS 2024 😱" when you need actual help
- Users don't know the right terminology (it's a "derailleur", not "the gear changing thing")
- The useful part is buried 8 minutes into a 15-minute video

**What we're building**: A system that understands imprecise user intent and returns the EXACT moment in a video where the solution begins. Not the intro, not the "hey guys", not the sponsor segment - the actual goddamn solution.

## Overview

The pipeline does FOUR things:
1. Translates user's poor description into proper search terms
2. Finds quality educational videos (not clickbait garbage)
3. Identifies the exact timestamp where the relevant instruction begins
4. Caches everything because YouTube doesn't change and API calls cost money

That's it. No ML model zoo, no distributed computing cluster, no blockchain. Just a simple pipeline that works.

## Phase 2 Enhancement: Demonstration & Showcase Support

**Original limitation**: The system was designed exclusively for instructional content ("how to fix X"). It failed when users wanted to SEE examples rather than LEARN how to do something.

**New capability**: The pipeline now intelligently detects user intent and routes to appropriate handlers:

### Intent Types

1. **Instructional** (original functionality)
   - User wants to learn HOW to do something
   - Examples: "how to fix bike chain", "make pancakes", "repair toilet"
   - Strategy: Find instruction start, skip intros, require captions
   - Returns: Single timestamp where teaching begins

2. **Demonstration**
   - User wants to SEE examples of something being done
   - Examples: "show me bmx tricks", "watch parkour", "ride bmx and do loops"
   - Strategy: Find where action happens, captions optional
   - Returns: Primary example + alternatives, or video at t=0 if no captions

3. **Showcase**
   - User wants BEST or most impressive examples
   - Examples: "best bmx tricks", "top skateboard fails", "amazing parkour"
   - Strategy: Find multiple key moments, prioritize most impressive
   - Returns: Multiple timestamps with labels ("Best moment", "Example 1", etc.)

### Architecture Update

```
User Query
    ↓
[NEW] Intent Classifier (GPT-4)
    ↓
Intent: instructional | demonstration | showcase
    ↓
    ├─→ Instructional Pipeline (original)
    │       ↓
    │   Video Finder (captions required)
    │       ↓
    │   Timestamp Analyzer ("find instruction start")
    │
    └─→ Demonstration Pipeline (NEW)
            ↓
        Video Finder (captions optional)
            ↓
        Timestamp Analyzer ("find examples/key moments")
            ↓
        Fallback: Return t=0 if no captions
```

### Key Implementation Details

**Intent Classification** (`intent_classifier.py`):
- Uses GPT-4-turbo with keyword fallback
- Cost: ~$0.01 per query
- Confidence threshold: >0.5 for non-instructional

**Video Finding** (`video_finder.py`):
- Instructional: `videoCaption='closedCaption'` required
- Demonstration/Showcase: Caption filter removed
- Allows showcase compilations without narration

**Timestamp Analysis** (`timestamp_analyzer.py`):
- Instructional: Existing prompt (find instruction start)
- Demonstration: New prompt (find action being performed)
- Showcase: Returns multiple timestamps with alternatives
- Lower confidence threshold for demonstration (0.5 vs 0.7)

**Graceful Degradation**:
- If transcript unavailable → Return video at t=0 with note
- If no clear examples → Return video at start
- Better than failing completely

### Examples

**Instructional Query**:
```
Input: "how to fix bike chain"
Intent: instructional (confidence: 1.0)
Result: Single timestamp at 56s where instruction begins
Output: "Click to jump directly to the instruction"
```

**Demonstration Query**:
```
Input: "ride bmx bikes and do a full loop in the air with them"
Intent: demonstration (confidence: 0.85)
Result: Video at t=0 (no captions available)
Output: "Click to jump to the example"
Note: "Video starts with content - timestamp analysis unavailable"
```

**Showcase Query**:
```
Input: "best bmx tricks 2024"
Intent: showcase (confidence: 0.95)
Result: Multiple timestamps [7:33, 2:10, 3:58, 6:37]
Output:
  📍 Key moments:
    Best moment       7:33
    Example 1         2:10
    Example 2         3:58
    Example 3         6:37
```

### Backward Compatibility

- ALL existing instructional queries work identically
- Intent classifier defaults to 'instructional' on uncertainty
- Original pipeline completely unchanged (separate code path)
- Zero regression risk

## Core Principles

- **Do one thing well**: Each component has ONE job. The parser doesn't search. The searcher doesn't analyze.
- **Fail fast**: If we can't parse the query, don't pretend we can. Return an error in 100ms, not wrong results in 10s.
- **Cache aggressively**: YouTube videos don't change. That bike repair video from 2019 still has the same content. Cache it forever.
- **Keep it stupid simple**: If you need a PhD to understand it, you're doing it wrong. Any developer should be able to fix bugs at 3 AM.
- **Use existing solutions**: OpenAI spent billions training GPT. YouTube processes 720,000 hours of video daily. Use their work.
- **Optimize for the common case**: 80% of queries are "how to fix X" or "how to make Y". Don't over-engineer for edge cases.

## Architecture

```
User Query → Query Parser → Video Finder → Timestamp Analyzer → Result
                                              ↑
                                         Cache Layer
```

## Components

### 1. Query Parser (`query_parser.py`)

```python
class QueryParser:
    """
    Takes user garbage input and makes it searchable.
    Uses OpenAI because writing our own NLP is stupid when GPT-4 exists.
    """
    
    def parse(self, user_input: str) -> dict:
        # Send to OpenAI with a SIMPLE prompt
        # Return: {
        #   "action": "fixing",
        #   "object": "bike chain", 
        #   "search_queries": ["fix bike chain", "bicycle chain repair"],
        #   "context_phrases": ["chain fell off", "chain broken", "chain slipping"]
        # }
```

**Why OpenAI instead of spaCy/BERT/whatever**:
- User: "my bike makes weird clicking noises when I pedal"
- spaCy: `[('bike', 'NOUN'), ('clicking', 'VERB'), ('noises', 'NOUN')]` - Useless.
- GPT-3.5: "This sounds like a bottom bracket issue or chain problem" - Actually helpful.

GPT understands context. It knows "weird clicking when pedaling" probably means bottom bracket, chain, or pedal issues. It can generate multiple search queries that a real human would try. Don't rebuild this.

**OpenAI Prompt Template:**
```
Extract the action and object from this user input, and generate 3-5 YouTube search queries.
Important: Users don't know technical terms. "The gear changing thing" = derailleur. 
"Wheel won't come off" = quick release stuck. Translate their description into proper terms.

User input: "{input}"

Return JSON:
{
  "action": "main verb (fixing, adjusting, replacing, cleaning)",
  "object": "what they're working with (use PROPER technical terms)",
  "search_queries": [
    "most specific query with technical terms",
    "simpler version for beginners",
    "alternative phrasing",
    "brand/model specific if mentioned"
  ],
  "context_phrases": ["specific symptoms or problems mentioned"],
  "difficulty_level": "beginner|intermediate|advanced"
}

Examples:
- "bike weird noise" → search_queries: ["bike bottom bracket noise", "bicycle clicking sound when pedaling"]
- "cook pad thai" → search_queries: ["authentic pad thai recipe", "how to make pad thai at home"]
- "skateboard wobbly" → search_queries: ["skateboard truck adjustment", "fix loose skateboard trucks"]
```

**Handling Query Variations:**
```python
def parse(self, user_input: str) -> dict:
    # Clean up user stupidity
    user_input = user_input.strip().lower()
    
    # Detect query type
    if any(word in user_input for word in ['fix', 'broken', 'repair', 'problem']):
        query_type = 'troubleshooting'
    elif any(word in user_input for word in ['make', 'cook', 'build', 'create']):
        query_type = 'tutorial'
    elif any(word in user_input for word in ['improve', 'better', 'upgrade']):
        query_type = 'optimization'
    else:
        query_type = 'general'
    
    # Adjust prompt based on type
    prompt = self._get_prompt_for_type(query_type, user_input)
    
    # Call OpenAI (with retry logic because networks fail)
    response = self._call_openai_with_retry(prompt, max_retries=3)
    
    return response
```

Don't overthink this. It's just structured extraction with domain knowledge.

### 2. Video Finder (`video_finder.py`)

```python
class VideoFinder:
    """
    Finds videos. That's it. Uses YouTube Data API.
    But does it SMARTLY by filtering out garbage.
    """
    
    def find_videos(self, search_queries: list, max_results: int = 5) -> list:
        # For each query:
        # 1. Search YouTube
        # 2. Filter out garbage (< 1000 views, > 30 mins, etc.)
        # 3. Score by quality signals
        # 4. Return video IDs and metadata
```

**Why These Specific Filters:**

```python
FILTERING_RULES = {
    'duration': (120, 1200),  # 2-20 minutes
    # Why: < 2 mins = TikTok garbage
    # Why: > 20 mins = probably a lecture or vlog with 5% useful content
    
    'min_views': 1000,
    # Why: Below this is usually trash or spam
    # But not too high - niche repairs might only have 5K views
    
    'max_age_days': 2555,  # 7 years
    # Why: Bike repair doesn't change much, but 
    # "Fix iPhone" from 2010 is useless
    
    'required_in_title': ['how to', 'fix', 'repair', 'tutorial', 'guide'],
    # Why: Filters out "BIKE FAIL COMPILATION 2024 😱"
    
    'banned_in_title': ['compilation', 'fail', 'top 10', 'reaction'],
    # Why: Self-explanatory. These aren't educational.
    
    'preferred_channels': [], # Populated from successful results
    # Why: ChrisFix for cars, ParkTool for bikes, etc. Learn what works.
}
```

**Smart Scoring Algorithm:**
```python
def score_video(self, video_metadata: dict, query_context: dict) -> float:
    """
    Score videos based on quality signals.
    Better than YouTube's default ranking which optimizes for watch time.
    """
    score = 0.0
    
    # Title relevance (max 30 points)
    title_lower = video_metadata['title'].lower()
    query_terms = query_context['object'].lower().split()
    matches = sum(1 for term in query_terms if term in title_lower)
    score += (matches / len(query_terms)) * 30
    
    # Engagement ratio (max 20 points)
    # Like/view ratio is better signal than raw views
    if video_metadata['statistics']['viewCount'] > 0:
        engagement = (
            video_metadata['statistics']['likeCount'] / 
            video_metadata['statistics']['viewCount']
        )
        score += min(engagement * 200, 20)  # Cap at 20 points
    
    # Channel authority (max 20 points)
    # Channels with more subs usually have better production
    subscriber_count = video_metadata['channel']['subscriberCount']
    if subscriber_count > 100000:
        score += 20
    elif subscriber_count > 10000:
        score += 10
    elif subscriber_count > 1000:
        score += 5
    
    # Description quality (max 15 points)
    # Good tutorials have timestamps and tool lists in description
    description = video_metadata['description']
    if any(timestamp in description for timestamp in ['0:00', '00:00']):
        score += 10  # Has timestamp chapters
    if any(word in description.lower() for word in ['tools needed', 'parts required']):
        score += 5  # Lists requirements
    
    # Duration optimization (max 15 points)
    # Sweet spot is 5-10 minutes for tutorials
    duration_seconds = self._parse_duration(video_metadata['duration'])
    if 300 <= duration_seconds <= 600:
        score += 15
    elif 180 <= duration_seconds <= 900:
        score += 10
    else:
        score += 5
    
    return score
```

**API Usage Optimization:**
```python
def find_videos(self, search_queries: list, max_results: int = 5) -> list:
    """
    Smart YouTube API usage to minimize quota consumption.
    Each search costs 100 units, each video detail costs 1 unit.
    Daily quota: 10,000 units = ~99 searches/day.
    """
    all_videos = []
    seen_video_ids = set()
    
    for query in search_queries[:3]:  # Max 3 queries to save quota
        # Search request (100 units)
        search_response = self.youtube.search().list(
            q=query,
            part='id,snippet',  # Don't request parts you don't need
            type='video',
            maxResults=10,  # Get more initially, filter locally
            videoCategoryId='26',  # Howto & Style
            videoCaption='closedCaption',  # Must have captions
            videoDuration='medium',  # 4-20 minutes (YouTube's filter)
            relevanceLanguage='en',  # Assuming English for now
            safeSearch='strict'  # No weird stuff
        ).execute()
        
        # Collect video IDs for batch detail request
        video_ids = []
        for item in search_response['items']:
            vid_id = item['id']['videoId']
            if vid_id not in seen_video_ids:
                video_ids.append(vid_id)
                seen_video_ids.add(vid_id)
        
        # Batch request for video details (1 unit per video)
        if video_ids:
            videos_response = self.youtube.videos().list(
                id=','.join(video_ids),
                part='statistics,contentDetails,snippet'
            ).execute()
            
            all_videos.extend(videos_response['items'])
    
    # Filter and score
    filtered = [v for v in all_videos if self._passes_filters(v)]
    scored = [(self.score_video(v, query_context), v) for v in filtered]
    scored.sort(reverse=True, key=lambda x: x[0])
    
    # Return top N
    return [video for score, video in scored[:max_results]]
```

### 3. Timestamp Analyzer (`timestamp_analyzer.py`)

```python
class TimestampAnalyzer:
    """
    Finds the moment in the video where stuff actually happens.
    Uses transcripts + LLM because computer vision is overkill.
    """
    
    def analyze(self, video_id: str, user_context: dict) -> dict:
        # 1. Get transcript with youtube-transcript-api
        # 2. Chunk into 30-second segments WITH OVERLAP
        # 3. Send to LLM with user context
        # 4. Return best timestamp
```

**Why Transcripts Are Enough:**

Videos follow patterns. Every tutorial has:
1. Intro garbage (0-10% of video) - "Hey guys, welcome back!"
2. Problem explanation (10-20%) - "So today we're fixing..."
3. Tool/material list (20-25%) - "You'll need..."
4. **ACTUAL SOLUTION** (25-80%) - What we want
5. Outro garbage (80-100%) - "Please subscribe!"

We can detect these patterns in text without looking at a single frame.

**Smart Transcript Processing:**
```python
def get_transcript_segments(self, video_id: str) -> list:
    """
    Get transcript and chunk it intelligently.
    """
    try:
        # Get transcript (try multiple languages)
        transcript_list = YouTubeTranscriptApi.list_transcripts(video_id)
        
        # Prefer manually created captions over auto-generated
        try:
            transcript = transcript_list.find_manually_created_transcript(['en'])
        except:
            transcript = transcript_list.find_generated_transcript(['en'])
        
        # Get the actual transcript data
        transcript_data = transcript.fetch()
        
    except Exception as e:
        raise TranscriptUnavailableError(f"No transcript available: {e}")
    
    # Create overlapping segments for better context
    segments = self._create_smart_segments(transcript_data)
    return segments

def _create_smart_segments(self, transcript_data: list, 
                          segment_duration: int = 30,
                          overlap: int = 5) -> list:
    """
    Create overlapping segments with context.
    Overlap prevents missing content that spans boundaries.
    """
    segments = []
    current_segment = {
        'start': 0,
        'text': '',
        'raw_entries': []
    }
    
    for entry in transcript_data:
        current_segment['raw_entries'].append(entry)
        current_segment['text'] += ' ' + entry['text']
        
        # Check if we've exceeded segment duration
        segment_elapsed = entry['start'] - current_segment['start']
        if segment_elapsed >= segment_duration:
            segments.append(current_segment.copy())
            
            # Start new segment with overlap
            # Keep last few entries for context
            overlap_entries = [
                e for e in current_segment['raw_entries']
                if e['start'] > entry['start'] - overlap
            ]
            
            current_segment = {
                'start': entry['start'] - overlap,
                'text': ' '.join(e['text'] for e in overlap_entries),
                'raw_entries': overlap_entries
            }
    
    # Don't forget the last segment
    if current_segment['text']:
        segments.append(current_segment)
    
    return segments
```

**LLM Analysis Prompt (The Secret Sauce):**
```python
def _build_analysis_prompt(self, segments: list, user_context: dict) -> str:
    """
    Build a prompt that actually works.
    The key is being SPECIFIC about what we want.
    """
    
    # Format segments with timestamps
    formatted_segments = []
    for i, seg in enumerate(segments):
        formatted_segments.append(
            f"[{seg['start']}s - {seg['start'] + 30}s]: {seg['text'][:200]}"
        )
    
    prompt = f"""Analyze this video transcript to find where the ACTUAL instruction begins.

User wants to: {user_context['action']} {user_context['object']}
Specific issues mentioned: {', '.join(user_context['context_phrases'])}

Transcript segments:
{chr(10).join(formatted_segments)}

Find the SINGLE BEST timestamp where the relevant instruction/demonstration begins.

Important rules:
1. SKIP introductions, channel promos, "hey guys", personal stories
2. SKIP tool lists and material prep (unless user specifically asked for tools)
3. Find where they START the actual task (look for "first", "start by", "begin with")
4. If multiple relevant sections, choose the EARLIEST one
5. The timestamp should be 1-2 seconds BEFORE the instruction starts

Return JSON:
{{
    "timestamp": <seconds as integer>,
    "confidence": <0.0 to 1.0>,
    "reason": "one sentence explaining why this timestamp",
    "segment_text_preview": "first 50 chars of the relevant instruction"
}}

Examples of what to look for:
- "First, we need to remove..." <- START HERE
- "Now let's begin by..." <- START HERE  
- "Start by loosening..." <- START HERE
- "The first step is..." <- START HERE
- "To fix this, you'll..." <- START HERE

Examples of what to skip:
- "Hey guys, welcome back to my channel" <- SKIP
- "Today we're going to..." <- SKIP
- "You'll need these tools..." <- SKIP (unless user asked for tools)
- "Before we begin..." <- SKIP
- "Like and subscribe..." <- SKIP
"""
    return prompt
```

**Intelligent Fallback Logic:**
```python
def analyze(self, video_id: str, user_context: dict) -> dict:
    """
    Main analysis function with fallback strategies.
    """
    # Try primary analysis
    segments = self.get_transcript_segments(video_id)
    
    # First pass: Look for exact match
    result = self._analyze_with_llm(segments, user_context)
    
    # If low confidence, try different strategies
    if result['confidence'] < 0.6:
        # Strategy 2: Broader search
        user_context_broad = user_context.copy()
        user_context_broad['context_phrases'] = []  # Remove specific phrases
        result2 = self._analyze_with_llm(segments, user_context_broad)
        
        if result2['confidence'] > result['confidence']:
            result = result2
    
    # If still low confidence, use heuristics
    if result['confidence'] < 0.5:
        result = self._fallback_heuristic(segments)
    
    # Add metadata
    result['video_id'] = video_id
    result['analysis_method'] = 'llm' if result['confidence'] > 0.5 else 'heuristic'
    
    return result

def _fallback_heuristic(self, segments: list) -> dict:
    """
    When LLM fails, use simple heuristics.
    Most tutorials start the action 20-25% into the video.
    """
    # Find segments that contain action words
    action_words = ['first', 'start', 'begin', 'remove', 'locate', 'find', 'step 1']
    
    for i, segment in enumerate(segments):
        segment_lower = segment['text'].lower()
        if any(word in segment_lower for word in action_words):
            # Check it's not in the first 10% (usually intro)
            video_position = i / len(segments)
            if video_position > 0.1:
                return {
                    'timestamp': segment['start'],
                    'confidence': 0.4,
                    'reason': 'Heuristic: Found action words after intro',
                    'segment_text_preview': segment['text'][:50]
                }
    
    # Ultimate fallback: 25% into the video
    quarter_position = len(segments) // 4
    return {
        'timestamp': segments[quarter_position]['start'],
        'confidence': 0.2,
        'reason': 'Fallback: 25% into video (typical tutorial structure)',
        'segment_text_preview': segments[quarter_position]['text'][:50]
    }
```

### 4. Cache Layer (`cache.py`)

```python
class VideoCache:
    """
    SQLite. Not Redis, not MongoDB. SQLite.
    It's a cache, not a distributed database.
    
    Why SQLite?
    - Zero configuration
    - Single file
    - Faster than Redis for reads (no network overhead)
    - Built into Python (no dependencies)
    - Can handle 100k+ requests/second for reads
    """
    
    def __init__(self, db_path: str = "cache.db"):
        # Schema that actually makes sense
```

**Database Schema:**
```sql
-- Main cache table
CREATE TABLE IF NOT EXISTS video_cache (
    video_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    channel_name TEXT,
    duration_seconds INTEGER,
    transcript TEXT,  -- Full transcript JSON
    analyzed_segments TEXT,  -- Pre-processed segments JSON
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    accessed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    access_count INTEGER DEFAULT 0
);

-- Query-to-timestamp mapping (the actual gold)
CREATE TABLE IF NOT EXISTS query_results (
    query_hash TEXT PRIMARY KEY,  -- Hash of normalized query
    video_id TEXT NOT NULL,
    timestamp INTEGER NOT NULL,
    confidence REAL,
    reason TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    hit_count INTEGER DEFAULT 1,
    FOREIGN KEY (video_id) REFERENCES video_cache(video_id)
);

-- Successful patterns (for learning)
CREATE TABLE IF NOT EXISTS successful_patterns (
    pattern_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_input TEXT,
    parsed_action TEXT,
    parsed_object TEXT,
    video_id TEXT,
    timestamp INTEGER,
    user_feedback INTEGER,  -- 1=good, -1=bad, 0=unknown
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Indexes for performance
CREATE INDEX IF NOT EXISTS idx_query_hash ON query_results(query_hash);
CREATE INDEX IF NOT EXISTS idx_video_accessed ON video_cache(accessed_at);
CREATE INDEX IF NOT EXISTS idx_patterns_object ON successful_patterns(parsed_object);
```

**Smart Cache Implementation:**
```python
class VideoCache:
    def __init__(self, db_path: str = "cache.db"):
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row  # Return dicts instead of tuples
        self._init_schema()
        self._init_prepared_statements()
    
    def _init_prepared_statements(self):
        """Pre-compile common queries for performance."""
        self.queries = {
            'get_cached_result': """
                SELECT vr.*, vc.title, vc.channel_name
                FROM query_results vr
                JOIN video_cache vc ON vr.video_id = vc.video_id
                WHERE vr.query_hash = ?
            """,
            
            'get_transcript': """
                SELECT transcript, analyzed_segments 
                FROM video_cache 
                WHERE video_id = ?
            """,
            
            'update_access': """
                UPDATE video_cache 
                SET accessed_at = CURRENT_TIMESTAMP, 
                    access_count = access_count + 1
                WHERE video_id = ?
            """,
            
            'increment_hit': """
                UPDATE query_results
                SET hit_count = hit_count + 1
                WHERE query_hash = ?
            """,
            
            'get_similar_patterns': """
                SELECT video_id, timestamp, confidence
                FROM successful_patterns
                WHERE parsed_object = ?
                AND user_feedback >= 0
                ORDER BY user_feedback DESC, created_at DESC
                LIMIT 5
            """
        }
    
    def get_cached_result(self, user_input: str, parsed_query: dict) -> Optional[dict]:
        """
        Smart cache lookup with fuzzy matching.
        """
        # Try exact match first
        query_hash = self._hash_query(user_input)
        result = self._execute_query('get_cached_result', query_hash)
        
        if result:
            self._execute_query('increment_hit', query_hash)
            return dict(result)
        
        # Try semantic match based on parsed components
        similar = self._find_similar_cached(parsed_query)
        if similar and similar['confidence'] > 0.8:
            return similar
        
        return None
    
    def _find_similar_cached(self, parsed_query: dict) -> Optional[dict]:
        """
        Find similar queries using the parsed structure.
        This is why we store structured data.
        """
        # Look for same object + action
        patterns = self._execute_query(
            'get_similar_patterns',
            parsed_query['object']
        )
        
        if patterns:
            # Weight by recency and feedback
            best = patterns[0]
            return {
                'video_id': best['video_id'],
                'timestamp': best['timestamp'],
                'confidence': best['confidence'] * 0.9,  # Slight penalty for fuzzy match
                'reason': 'Similar query found in cache'
            }
        
        return None
    
    def cache_result(self, user_input: str, parsed_query: dict, 
                    result: dict, transcript: str = None):
        """
        Store everything. Storage is cheap, API calls are not.
        """
        query_hash = self._hash_query(user_input)
        
        with self.conn:
            # Store/update video info
            self.conn.execute("""
                INSERT OR REPLACE INTO video_cache 
                (video_id, title, channel_name, transcript)
                VALUES (?, ?, ?, ?)
            """, (
                result['video_id'],
                result.get('title', ''),
                result.get('channel_name', ''),
                transcript
            ))
            
            # Store query result
            self.conn.execute("""
                INSERT OR REPLACE INTO query_results
                (query_hash, video_id, timestamp, confidence, reason)
                VALUES (?, ?, ?, ?, ?)
            """, (
                query_hash,
                result['video_id'],
                result['timestamp'],
                result['confidence'],
                result.get('reason', '')
            ))
            
            # Store pattern for learning
            self.conn.execute("""
                INSERT INTO successful_patterns
                (user_input, parsed_action, parsed_object, video_id, timestamp)
                VALUES (?, ?, ?, ?, ?)
            """, (
                user_input,
                parsed_query.get('action', ''),
                parsed_query.get('object', ''),
                result['video_id'],
                result['timestamp']
            ))
    
    def cleanup_old_entries(self, days: int = 30):
        """
        Remove old, unused entries. But keep the good stuff.
        """
        with self.conn:
            # Delete rarely accessed old videos
            self.conn.execute("""
                DELETE FROM video_cache
                WHERE accessed_at < datetime('now', '-' || ? || ' days')
                AND access_count < 5
            """, (days,))
            
            # But NEVER delete high-confidence results
            # Those are gold
    
    def get_statistics(self) -> dict:
        """
        Track what's working. Data-driven decisions.
        """
        stats = {}
        
        # Cache hit rate
        stats['total_queries'] = self.conn.execute(
            "SELECT SUM(hit_count) FROM query_results"
        ).fetchone()[0] or 0
        
        # Most common queries
        stats['top_patterns'] = self.conn.execute("""
            SELECT parsed_object, COUNT(*) as count
            FROM successful_patterns
            GROUP BY parsed_object
            ORDER BY count DESC
            LIMIT 10
        """).fetchall()
        
        # Cache size
        stats['cache_size_mb'] = os.path.getsize(self.db_path) / 1024 / 1024
        
        return stats
```

## Data Flow

```python
def process_request(user_input: str) -> dict:
    # 1. Parse query
    query_data = QueryParser().parse(user_input)
    
    # 2. Find videos
    videos = VideoFinder().find_videos(query_data['search_queries'])
    
    # 3. Analyze each video
    results = []
    for video in videos[:5]:  # Only top 5, we're not Google
        # Check cache first
        cached = VideoCache().get(video.id)
        if cached and cached.matches_context(query_data):
            results.append(cached)
            continue
            
        # Analyze if not cached
        analysis = TimestampAnalyzer().analyze(video.id, query_data)
        VideoCache().store(video.id, analysis)
        results.append(analysis)
    
    # 4. Return best result
    best = max(results, key=lambda x: x['confidence'])
    return {
        'video_url': f"https://youtube.com/watch?v={best['video_id']}&t={best['timestamp']}",
        'confidence': best['confidence']
    }
```

## Dependencies

Stop with the dependency hell. Here's what you actually need:

```txt
# requirements.txt
openai>=1.0.0                 # For GPT API
google-api-python-client>=2.0  # For YouTube API  
youtube-transcript-api>=0.6    # For captions
python-dotenv>=1.0            # For API keys
sqlite3                       # Built-in, stop using external DBs for simple stuff
```

## Configuration

```python
# config.py
import os
from dotenv import load_dotenv

load_dotenv()

# API Keys (use environment variables like a sane person)
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY')
YOUTUBE_API_KEY = os.getenv('YOUTUBE_API_KEY')

# Limits (don't be greedy)
MAX_VIDEOS_PER_SEARCH = 5
MAX_TRANSCRIPT_LENGTH = 10000  # tokens
CACHE_TTL_DAYS = 30

# Stop hardcoding values throughout your code
```

## Error Handling

Don't pretend errors don't exist. Handle them properly:

```python
class PipelineError(Exception):
    """Base exception. Subclass this."""
    pass

class QueryParseError(PipelineError):
    """Can't understand user input."""
    pass

class VideoNotFoundError(PipelineError):
    """No relevant videos found."""
    pass

class TranscriptUnavailableError(PipelineError):
    """Video has no captions."""
    pass

# USE THEM:
try:
    result = process_request(user_input)
except QueryParseError:
    return {"error": "Can't understand your query. Be more specific."}
except VideoNotFoundError:
    return {"error": "No videos found. Try different keywords."}
# etc.
```

## Testing

Write tests that actually test things:

```python
# test_pipeline.py

def test_query_parser():
    """Test that parser extracts correct components."""
    result = QueryParser().parse("fixing bike chain")
    assert result['action'] == 'fixing'
    assert result['object'] == 'bike chain'
    assert len(result['search_queries']) > 0

def test_cache_works():
    """Cache should return same result without API calls."""
    # First call - hits APIs
    result1 = process_request("fix bike chain")
    
    # Second call - should hit cache
    with mock.patch('openai.ChatCompletion.create') as mock_openai:
        result2 = process_request("fix bike chain")
        mock_openai.assert_not_called()  # Shouldn't hit OpenAI again
    
    assert result1 == result2

def test_handles_no_transcript():
    """Should gracefully handle videos without captions."""
    # Mock a video without captions
    # Should skip it and try next video
    pass
```

## Performance Considerations

1. **Rate Limits**: 
   - YouTube API: 10,000 units/day (each search = 100 units)
   - OpenAI: Depends on your tier
   - Solution: CACHE EVERYTHING

2. **Latency**:
   - OpenAI calls: ~1-2 seconds
   - YouTube API: ~500ms
   - Transcript download: ~1 second
   - Total: ~5 seconds per request (acceptable)

3. **Costs**:
   - OpenAI: ~$0.01 per request (GPT-3.5-turbo)
   - YouTube: Free tier is enough for most use cases
   - Storage: SQLite is free, genius

## What This Design Doesn't Do

- **No computer vision**: We're not analyzing video frames. Transcripts are enough.
- **No custom ML models**: We're using APIs that work, not training our own.
- **No microservices**: It's a simple pipeline, not Netflix.
- **No real-time processing**: Videos are pre-recorded. Cache and reuse.

## Implementation Order

1. Get the YouTube API working first. Can you search videos? Good.
2. Add transcript downloading. Can you get captions? Good.
3. Add OpenAI integration. Can you parse queries? Good.
4. Wire them together. Does it work end-to-end? Good.
5. Add caching. Is it faster the second time? Good.
6. Add error handling. Does it fail gracefully? Ship it.

## Real-World Usage Patterns

Based on actual user behavior, here's what you need to handle:

### The 80/20 Rule of Queries

**80% of queries fall into these categories:**
```python
COMMON_PATTERNS = {
    'repair': ['fix', 'broken', 'repair', 'won\'t work', 'stopped working'],
    'maintenance': ['clean', 'maintain', 'oil', 'lubricate', 'adjust'],
    'cooking': ['make', 'cook', 'prepare', 'recipe for'],
    'learning': ['how to', 'learn', 'tutorial', 'for beginners'],
    'troubleshooting': ['why does', 'why won\'t', 'strange noise', 'not working']
}
```

**Optimize for these. Pre-cache popular ones:**
```python
PRE_CACHE_QUERIES = [
    "fix bike flat tire",
    "unclog sink drain", 
    "fix running toilet",
    "jumpstart car",
    "tie a tie",
    "cook pasta properly",
    "sharpen knife"
]
# Run these through your pipeline during off-hours
# Users will think you're magic when these are instant
```

### User Behavior Patterns

```python
class UserPatternHandler:
    """
    Users are predictable. Use it.
    """
    
    def handle_vague_query(self, query: str) -> str:
        """
        User: 'bike broken'
        Reality: They don't know what's broken
        """
        if len(query.split()) <= 2:
            # Too vague, need clarification
            return self._suggest_clarification(query)
    
    def handle_panic_query(self, query: str) -> dict:
        """
        User: 'HELP toilet overflowing water everywhere'
        Priority: Speed over accuracy
        """
        panic_words = ['emergency', 'overflowing', 'help', 'urgent', 'asap']
        if any(word in query.lower() for word in panic_words):
            # Skip fancy analysis, return fastest solution
            return self._quick_emergency_response(query)
    
    def handle_follow_up(self, query: str, previous_query: str) -> dict:
        """
        User: 'that didn't work, try something else'
        Need: Alternative solutions
        """
        if 'didn\'t work' in query or 'something else' in query:
            return self._get_alternative_solution(previous_query)
```

### Progressive Enhancement Strategy

Start simple, enhance based on usage:

```python
class ProgressiveEnhancement:
    """
    Don't build everything day 1. Build what's needed.
    """
    
    def __init__(self):
        self.enhancement_triggers = {
            'add_language_support': lambda: self.query_count > 1000,
            'add_visual_analysis': lambda: self.complex_query_ratio > 0.3,
            'add_user_accounts': lambda: self.return_user_ratio > 0.5,
            'add_feedback_loop': lambda: self.cache_hit_ratio > 0.4
        }
    
    def check_enhancements(self):
        """
        Monitor usage, add features when actually needed.
        """
        for feature, condition in self.enhancement_triggers.items():
            if condition():
                logger.info(f"Usage pattern suggests enabling: {feature}")
```

## Common Pitfalls (Don't Be An Idiot)

1. **Over-engineering the query parser**: It's just structured extraction. Stop building a knowledge graph.

2. **Analyzing entire transcripts**: Chunk them. LLMs have context limits and you're wasting tokens.

3. **Not caching**: YouTube videos don't change. Cache aggressively or waste money.

4. **Ignoring rate limits**: You will hit them. Plan for it.

5. **Building a UI before the pipeline works**: Nobody cares about your React app if the core doesn't work.

## Production Deployment

### Monitoring What Matters

```python
class MetricsCollector:
    """
    Track what matters, ignore vanity metrics.
    """
    
    CRITICAL_METRICS = {
        'timestamp_accuracy': 'Did user stay on video after jump?',
        'cache_hit_ratio': 'Are we saving money?',
        'api_error_rate': 'Are services failing?',
        'p95_latency': 'Are we fast enough?',
        'daily_unique_queries': 'Are we learning new things?'
    }
    
    def track_result_quality(self, query: str, result: dict, user_behavior: dict):
        """
        The ONLY metric that matters: Did we help the user?
        """
        metrics = {
            'query': query,
            'video_id': result['video_id'],
            'timestamp': result['timestamp'],
            'confidence': result['confidence'],
            
            # User behavior tells the truth
            'clicked_link': user_behavior.get('clicked'),
            'watch_duration': user_behavior.get('watch_time'),
            'came_back': user_behavior.get('returned_with_new_query'),
            
            # Derived quality score
            'quality_score': self._calculate_quality(user_behavior)
        }
        
        # If quality < 0.5, log for manual review
        if metrics['quality_score'] < 0.5:
            self.log_for_improvement(metrics)
    
    def _calculate_quality(self, behavior: dict) -> float:
        """
        Simple heuristic: Good results = users don't come back immediately.
        """
        score = 0.0
        
        if behavior.get('clicked'):
            score += 0.3
        
        if behavior.get('watch_time', 0) > 30:  # Watched for >30 seconds
            score += 0.4
        
        if not behavior.get('returned_with_new_query'):  # Didn't need to search again
            score += 0.3
        
        return score
```

### Cost Management

```python
class CostController:
    """
    Don't blow your budget on API calls.
    """
    
    def __init__(self):
        self.costs = {
            'openai_per_1k_tokens': 0.002,  # GPT-3.5-turbo
            'youtube_per_search': 100,  # quota units
            'youtube_daily_quota': 10000
        }
        
        self.daily_budget = {
            'openai_dollars': 10.0,
            'youtube_searches': 50  # Conservative
        }
    
    def should_use_api(self, api_type: str) -> bool:
        """
        Check budget before API calls.
        """
        if api_type == 'openai':
            spent = self.get_daily_spent('openai')
            return spent < self.daily_budget['openai_dollars']
        
        elif api_type == 'youtube_search':
            searches = self.get_daily_count('youtube_searches')
            return searches < self.daily_budget['youtube_searches']
        
        return True
    
    def get_fallback_strategy(self, api_type: str) -> str:
        """
        When budget exhausted, fall back gracefully.
        """
        if api_type == 'openai':
            return 'use_cached_patterns'  # Use successful query patterns
        elif api_type == 'youtube_search':
            return 'cache_only'  # Only serve from cache
        
        return 'error'
```

### Deployment Configuration

```yaml
# docker-compose.yml
version: '3.8'

services:
  api:
    build: .
    environment:
      - OPENAI_API_KEY=${OPENAI_API_KEY}
      - YOUTUBE_API_KEY=${YOUTUBE_API_KEY}
      - LOG_LEVEL=INFO
      - CACHE_DB_PATH=/data/cache.db
      - MAX_WORKERS=4
    volumes:
      - ./data:/data  # Persist cache
    ports:
      - "8080:8080"
    restart: unless-stopped
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8080/health"]
      interval: 30s
      timeout: 10s
      retries: 3
    deploy:
      resources:
        limits:
          cpus: '2'
          memory: 2G
        reservations:
          cpus: '0.5'
          memory: 512M
```

```python
# health.py
class HealthCheck:
    """
    Simple health checks that actually matter.
    """
    
    async def check_health(self) -> dict:
        checks = {
            'cache_accessible': self._check_cache(),
            'youtube_api_quota': self._check_youtube_quota(),
            'openai_api_responsive': self._check_openai(),
            'disk_space_ok': self._check_disk_space()
        }
        
        status = 'healthy' if all(checks.values()) else 'unhealthy'
        
        return {
            'status': status,
            'checks': checks,
            'timestamp': datetime.utcnow().isoformat()
        }
    
    def _check_youtube_quota(self) -> bool:
        """Check if we have quota remaining."""
        remaining = self.get_remaining_quota()
        return remaining > 1000  # Need at least 10 searches
```

## Edge Cases That Will Bite You

### The Weird Stuff Users Do

```python
class EdgeCaseHandler:
    """
    Users will find every possible way to break your system.
    Handle it gracefully.
    """
    
    def handle_edge_cases(self, query: str) -> dict:
        # Empty query
        if not query or query.strip() == '':
            return {'error': 'Query cannot be empty'}
        
        # Query too long (probably pasted an entire article)
        if len(query) > 500:
            query = query[:500]  # Truncate, don't reject
        
        # Non-English (for MVP, English only)
        if not self._is_english(query):
            return {'error': 'Currently English only. Multi-language coming soon.'}
        
        # Obvious spam/abuse
        spam_indicators = ['viagra', 'casino', 'bit.ly', 'tinyurl']
        if any(spam in query.lower() for spam in spam_indicators):
            return {'error': 'Invalid query'}
        
        # Medical/Legal advice (don't touch with a 10-foot pole)
        danger_zones = ['medical', 'legal', 'prescription', 'lawsuit']
        if any(danger in query.lower() for danger in danger_zones):
            return {
                'warning': 'For medical or legal issues, consult a professional',
                'continue': True  # Still try to help with general info
            }
        
        # Rate limiting per IP
        if self.is_rate_limited(request.ip):
            return {'error': 'Too many requests. Please wait.'}
        
        return {'ok': True}
```

### YouTube-Specific Gotchas

```python
class YouTubeQuirks:
    """
    YouTube's API has... personality. Handle it.
    """
    
    def handle_youtube_weirdness(self, video_id: str):
        # Private/deleted videos
        try:
            video_data = self.get_video(video_id)
        except HttpError as e:
            if e.resp.status == 404:
                return None  # Video gone, remove from cache
        
        # Age-restricted videos (can't get transcripts)
        if video_data.get('contentDetails', {}).get('contentRating'):
            return None  # Skip these
        
        # Live streams (no useful timestamps)
        if video_data.get('snippet', {}).get('liveBroadcastContent') != 'none':
            return None
        
        # Shorts (usually useless for tutorials)
        duration = video_data.get('contentDetails', {}).get('duration', '')
        if self._parse_duration(duration) < 60:
            return None
        
        # Auto-generated music "videos"
        if 'Auto-generated by YouTube' in video_data.get('snippet', {}).get('description', ''):
            return None
```

### Transcript Quirks

```python
class TranscriptQuirks:
    """
    Transcripts are messy. Deal with it.
    """
    
    def clean_transcript_garbage(self, transcript: list) -> list:
        """
        Remove the crap that confuses LLMs.
        """
        cleaned = []
        
        for entry in transcript:
            text = entry['text']
            
            # Remove music notes
            text = re.sub(r'\[.*?\]', '', text)  # [Music], [Applause], etc.
            
            # Fix common mistranscriptions
            text = text.replace('\n', ' ')
            text = re.sub(r'\s+', ' ', text)  # Multiple spaces
            
            # Remove repeated characters (YouTube bug)
            text = re.sub(r'(.)\1{4,}', r'\1', text)  # "helloooooo" -> "hello"
            
            # Skip empty segments
            if text.strip():
                entry['text'] = text.strip()
                cleaned.append(entry)
        
        return cleaned
```

## Final Notes

This design is intentionally simple but complete. It solves the real problem (finding the right moment in tutorial videos) without unnecessary complexity.

**What makes this design good:**
- It uses proven technologies (OpenAI, YouTube API) instead of reinventing wheels
- It caches aggressively because the data doesn't change
- It fails fast and gracefully
- It learns from usage patterns
- It's maintainable by average developers

**What this design intentionally avoids:**
- Computer vision (transcripts are enough for 90% of cases)
- Custom ML models (OpenAI/GPT is better than anything you'll build)
- Microservices (it's a simple pipeline, not Netflix)
- Real-time processing (videos are static, use caching)
- Perfect accuracy (80% accurate and fast beats 95% accurate and slow)

If you're thinking "but what about...", stop. Build this first. Make it work. Get real users. THEN, and only then, add complexity based on actual user needs, not imagined ones.

The best code is code that doesn't exist. The second best is code that's so simple a junior developer can understand it in 5 minutes and fix it at 3 AM.

Now stop reading and start building. The world doesn't need another design document. It needs working software.

---

*"Talk is cheap. Show me the code." - Linus Torvalds*

*"Perfection is achieved not when there is nothing more to add, but when there is nothing left to take away." - Antoine de Saint-Exupéry*
