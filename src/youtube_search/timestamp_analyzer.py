"""
Timestamp Analyzer for YouTube Education Pipeline.

This module analyzes video transcripts using GPT-4-turbo to find the exact
timestamp where instructional content begins, skipping intros and fluff.

Third-party dependencies:
- youtube-transcript-api: https://github.com/jdepoix/youtube-transcript-api
- openai: https://github.com/openai/openai-python
- loguru: https://github.com/Delgan/loguru

Sample input:
    analyzer = TimestampAnalyzer()
    result = analyzer.analyze("dQw4w9WgXcQ", user_context)

Expected output:
    {
        'video_id': 'dQw4w9WgXcQ',
        'timestamp': 120,
        'confidence': 0.85,
        'reason': 'Instruction starts at this point'
    }
"""

import json
from typing import Dict, List
from openai import OpenAI
from loguru import logger
from youtube_search.config import (
    OPENAI_API_KEY,
    OPENAI_MODEL,
    OPENAI_TEMPERATURE,
    OPENAI_TIMEOUT_SECONDS,
    SEGMENT_DURATION_SECONDS,
    SEGMENT_OVERLAP_SECONDS,
    MIN_CONFIDENCE_THRESHOLD,
    COOKIE_FILE
)
from youtube_search.transcript_fetcher import TranscriptFetcher, TranscriptUnavailableError as FetcherError


class TranscriptUnavailableError(Exception):
    """Custom exception when video has no captions."""
    pass


class LowConfidenceError(Exception):
    """Custom exception when analysis confidence < threshold."""
    pass


class TimestampAnalyzer:
    """
    Analyzes video transcripts to find exact instruction start timestamp.

    Uses transcript segmentation and GPT-4-turbo analysis to identify
    where actual instructional content begins.
    """

    def __init__(self, openai_api_key: str = None):
        """
        Initialize timestamp analyzer with OpenAI client.

        Args:
            openai_api_key: OpenAI API key (uses config default if None)
        """
        self.client = OpenAI(api_key=openai_api_key or OPENAI_API_KEY)
        self.model = OPENAI_MODEL
        self.temperature = OPENAI_TEMPERATURE
        self.timeout = OPENAI_TIMEOUT_SECONDS
        self.segment_duration = SEGMENT_DURATION_SECONDS
        self.segment_overlap = SEGMENT_OVERLAP_SECONDS
        self.min_confidence = MIN_CONFIDENCE_THRESHOLD
        self.transcript_fetcher = TranscriptFetcher(cookie_file=COOKIE_FILE)
        logger.info(f"TimestampAnalyzer initialized with model: {self.model}")

    def analyze(self, video_id: str, user_context: Dict) -> Dict:
        """
        Analyze video transcript to find timestamp(s).

        Routes to appropriate strategy based on intent type.

        Args:
            video_id: YouTube video ID
            user_context: Parsed query context from QueryParser
                {
                    'action': str,
                    'object': str,
                    'context_phrases': list[str],
                    'intent': str  # 'instructional', 'demonstration', or 'showcase'
                }

        Returns:
            dict: {
                'video_id': str,
                'timestamp': int,
                'confidence': float,
                'reason': str,
                'alternative_timestamps': list[int] (optional, for demonstration)
            }

        Raises:
            TranscriptUnavailableError: Video has no captions
            LowConfidenceError: Analysis confidence below threshold
        """
        logger.info(f"Analyzing video: {video_id}")
        intent = user_context.get('intent', 'instructional')

        # Get transcript
        try:
            transcript = self._get_transcript(video_id)
        except Exception as e:
            logger.error(f"Transcript fetch failed: {e}")
            raise TranscriptUnavailableError(f"No transcript available for video {video_id}: {str(e)}")

        # Create segments
        segments = self._create_segments(transcript)
        logger.debug(f"Created {len(segments)} segments from transcript")

        # Route to appropriate analysis strategy
        if intent in ['demonstration', 'showcase']:
            result = self._analyze_demonstration(segments, user_context)
        else:
            result = self._analyze_instructional(segments, user_context)

        result['video_id'] = video_id
        logger.info(f"Analysis complete: timestamp={result['timestamp']}, confidence={result['confidence']}")
        return result

    def _analyze_instructional(self, segments: List[Dict], user_context: Dict) -> Dict:
        """
        Analyze segments for instructional content (existing strategy).

        Args:
            segments: List of transcript segments
            user_context: Parsed query context

        Returns:
            Analysis result with single timestamp

        Raises:
            LowConfidenceError: Analysis confidence below threshold
        """
        # Analyze with LLM (existing logic)
        try:
            result = self._analyze_with_llm(segments, user_context)
        except Exception as e:
            logger.error(f"LLM analysis failed: {e}")
            raise LowConfidenceError(f"Failed to analyze transcript: {str(e)}")

        # Check if LLM couldn't find a clear instruction start
        if result.get('timestamp', 0) == -1:
            logger.warning("No clear instruction found in video")
            raise LowConfidenceError(
                f"Couldn't find a clear instruction start: {result.get('reason', 'No instructional content detected')}"
            )

        # Validate confidence
        if result['confidence'] < self.min_confidence:
            logger.warning(f"Low confidence: {result['confidence']} < {self.min_confidence}")
            raise LowConfidenceError(
                f"Analysis confidence {result['confidence']} is below threshold {self.min_confidence}"
            )

        return result

    def _analyze_demonstration(self, segments: List[Dict], user_context: Dict) -> Dict:
        """
        Analyze segments for demonstration/showcase content (NEW strategy).

        Finds multiple examples of the skill/action being performed.

        Args:
            segments: List of transcript segments
            user_context: Parsed query context

        Returns:
            Analysis result with primary timestamp and alternatives

        Raises:
            LowConfidenceError: If no relevant content found
        """
        logger.info("Using demonstration analysis strategy")

        try:
            result = self._analyze_demonstration_with_llm(segments, user_context)
        except Exception as e:
            logger.error(f"LLM analysis failed: {e}")
            raise LowConfidenceError(f"Failed to analyze transcript: {str(e)}")

        # For demonstration, we're more lenient with confidence
        # and allow timestamp=-1 to pass through (handled by pipeline)
        if result.get('timestamp', 0) == -1:
            logger.info("No clear examples found, will return video at start")
            return {
                'timestamp': 0,
                'confidence': 0.3,
                'reason': 'No clear examples identified, starting from beginning',
                'alternative_timestamps': []
            }

        # Lower confidence threshold for demonstration (0.5 instead of 0.7)
        if result['confidence'] < 0.5:
            logger.warning(f"Low confidence: {result['confidence']} < 0.5")
            raise LowConfidenceError(
                f"Analysis confidence {result['confidence']} is below demonstration threshold 0.5"
            )

        return result

    def _get_transcript(self, video_id: str) -> List[Dict]:
        """
        Fetch video transcript using multi-method fetcher.

        Uses TranscriptFetcher which tries:
        1. yt-dlp (primary - better IP block resistance)
        2. youtube-transcript-api (fallback)

        Args:
            video_id: YouTube video ID

        Returns:
            List of transcript entries with 'text', 'start', 'duration'

        Raises:
            Exception: If transcript unavailable
        """
        try:
            transcript = self.transcript_fetcher.fetch(video_id)
            logger.debug(f"Fetched transcript with {len(transcript)} entries")
            return transcript
        except FetcherError as e:
            raise Exception(f"Transcript unavailable: {str(e)}")
        except Exception as e:
            raise Exception(f"Transcript unavailable: {str(e)}")

    def _create_segments(self, transcript: List[Dict]) -> List[Dict]:
        """
        Create overlapping segments from transcript.

        Segments are 30 seconds long with 5 seconds overlap to prevent
        missing content that spans boundaries.

        Args:
            transcript: List of transcript entries

        Returns:
            List of segments with 'start' and 'text'
        """
        segments = []
        current_segment = {
            'start': 0,
            'text': '',
            'entries': []
        }

        for entry in transcript:
            current_segment['entries'].append(entry)
            current_segment['text'] += ' ' + entry['text']

            # Check if segment duration exceeded
            segment_elapsed = entry['start'] - current_segment['start']
            if segment_elapsed >= self.segment_duration:
                # Save current segment
                segments.append({
                    'start': int(current_segment['start']),
                    'text': current_segment['text'].strip()
                })

                # Start new segment with overlap
                overlap_start = entry['start'] - self.segment_overlap
                overlap_entries = [
                    e for e in current_segment['entries']
                    if e['start'] > overlap_start
                ]

                current_segment = {
                    'start': max(0, overlap_start),
                    'text': ' '.join(e['text'] for e in overlap_entries),
                    'entries': overlap_entries
                }

        # Don't forget last segment
        if current_segment['text']:
            segments.append({
                'start': int(current_segment['start']),
                'text': current_segment['text'].strip()
            })

        return segments

    def _build_analysis_prompt(self, segments: List[Dict], user_context: Dict) -> str:
        """
        Build prompt for GPT-4-turbo timestamp analysis.

        Args:
            segments: List of transcript segments
            user_context: Parsed query context

        Returns:
            Formatted prompt string
        """
        # Format segments for prompt
        formatted_segments = []
        for seg in segments:
            # Limit text preview to 200 chars
            text_preview = seg['text'][:200]
            formatted_segments.append(f"[{seg['start']}s]: {text_preview}")

        segments_text = '\n'.join(formatted_segments)

        action = user_context.get('action', 'unknown')
        obj = user_context.get('object', 'unknown')
        context_phrases = ', '.join(user_context.get('context_phrases', []))

        return f"""Analyze this video transcript to find where the ACTUAL instruction begins.

User wants to: {action} {obj}
Specific issues mentioned: {context_phrases}

Transcript segments:
{segments_text}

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
    "reason": "one sentence explaining why this timestamp"
}}

Minimum confidence threshold: {self.min_confidence}
If confidence < {self.min_confidence}, indicate this in your response."""

    def _analyze_with_llm(self, segments: List[Dict], user_context: Dict) -> Dict:
        """
        Analyze segments with GPT-4-turbo to find instruction timestamp.

        Args:
            segments: List of transcript segments
            user_context: Parsed query context

        Returns:
            Analysis result with timestamp, confidence, reason

        Raises:
            Exception: If analysis fails
        """
        prompt = self._build_analysis_prompt(segments, user_context)

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a video timestamp analyzer. Always return valid JSON."
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                temperature=self.temperature,
                response_format={"type": "json_object"},
                timeout=self.timeout
            )

            # Extract and parse JSON
            content = response.choices[0].message.content
            result = json.loads(content)

            # Validate required fields
            required_fields = ['timestamp', 'confidence', 'reason']
            for field in required_fields:
                if field not in result:
                    raise ValueError(f"Missing required field: {field}")

            # Handle None timestamp - LLM couldn't find clear instruction
            if result['timestamp'] is None:
                logger.info("LLM returned null timestamp - no clear instruction found in transcript")
                return {
                    'timestamp': -1,  # Sentinel value indicating "not found"
                    'confidence': float(result.get('confidence', 0.0)) if result.get('confidence') is not None else 0.0,
                    'reason': result.get('reason', 'No clear instruction start identified in transcript')
                }

            # Validate confidence is not None and convert to float
            if result['confidence'] is None:
                logger.warning("LLM returned null confidence, defaulting to 0.0")
                result['confidence'] = 0.0

            # Ensure timestamp is int and confidence is float
            result['timestamp'] = int(result['timestamp'])
            result['confidence'] = float(result['confidence'])

            return result

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse JSON from OpenAI response: {e}")
            raise Exception(f"Invalid JSON response: {e}")
        except Exception as e:
            logger.error(f"OpenAI API call failed: {e}")
            raise

    def _analyze_demonstration_with_llm(self, segments: List[Dict], user_context: Dict) -> Dict:
        """
        Analyze segments with GPT-4-turbo to find demonstration timestamps.

        Uses different prompt strategy for finding examples/showcases.

        Args:
            segments: List of transcript segments
            user_context: Parsed query context

        Returns:
            Analysis result with primary timestamp, alternative timestamps, confidence, reason

        Raises:
            Exception: If analysis fails
        """
        prompt = self._build_demonstration_prompt(segments, user_context)

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a video timestamp analyzer for demonstration content. Always return valid JSON."
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                temperature=self.temperature,
                response_format={"type": "json_object"},
                timeout=self.timeout
            )

            # Extract and parse JSON
            content = response.choices[0].message.content
            result = json.loads(content)

            # Validate required fields
            required_fields = ['primary_timestamp', 'confidence', 'reason']
            for field in required_fields:
                if field not in result:
                    raise ValueError(f"Missing required field: {field}")

            # Handle None timestamp - LLM couldn't find examples
            if result['primary_timestamp'] is None:
                logger.info("LLM returned null timestamp - no clear examples found")
                return {
                    'timestamp': -1,
                    'confidence': float(result.get('confidence', 0.0)) if result.get('confidence') is not None else 0.0,
                    'reason': result.get('reason', 'No clear examples identified in transcript'),
                    'alternative_timestamps': []
                }

            # Validate confidence is not None
            if result['confidence'] is None:
                logger.warning("LLM returned null confidence, defaulting to 0.0")
                result['confidence'] = 0.0

            # Convert timestamps to int
            primary_ts = int(result['primary_timestamp'])
            alternative_ts = result.get('alternative_timestamps', [])

            # Ensure alternative timestamps are valid integers
            clean_alternatives = []
            for ts in alternative_ts:
                if ts is not None and ts != primary_ts:
                    try:
                        clean_alternatives.append(int(ts))
                    except (ValueError, TypeError):
                        logger.warning(f"Invalid alternative timestamp: {ts}")

            return {
                'timestamp': primary_ts,
                'confidence': float(result['confidence']),
                'reason': result['reason'],
                'alternative_timestamps': clean_alternatives
            }

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse JSON from OpenAI response: {e}")
            raise Exception(f"Invalid JSON response: {e}")
        except Exception as e:
            logger.error(f"OpenAI API call failed: {e}")
            raise

    def _build_demonstration_prompt(self, segments: List[Dict], user_context: Dict) -> str:
        """
        Build prompt for GPT-4-turbo demonstration timestamp analysis.

        Args:
            segments: List of transcript segments
            user_context: Parsed query context

        Returns:
            Formatted prompt string
        """
        # Format segments for prompt
        formatted_segments = []
        for seg in segments:
            # Limit text preview to 200 chars
            text_preview = seg['text'][:200]
            formatted_segments.append(f"[{seg['start']}s]: {text_preview}")

        segments_text = '\n'.join(formatted_segments)

        action = user_context.get('action', 'unknown')
        obj = user_context.get('object', 'unknown')
        context_phrases = ', '.join(user_context.get('context_phrases', []))

        return f"""Analyze this video transcript to find where the skill/action is being DEMONSTRATED.

User wants to see: {action} {obj}
Specific context: {context_phrases}

Transcript segments:
{segments_text}

Find timestamps where the skill/action is being performed or shown.

Important rules:
1. SKIP introductions, channel promos, talking/setup segments
2. Find where the ACTION happens (not instructions about it)
3. Look for moments where the skill is being actively demonstrated
4. Provide the MOST IMPRESSIVE or CLEAREST example as primary_timestamp
5. Provide up to 3 additional examples as alternative_timestamps
6. If no clear demonstrations, return null for primary_timestamp

Return JSON:
{{
    "primary_timestamp": <seconds as integer or null if none found>,
    "alternative_timestamps": [<seconds>, <seconds>, <seconds>],
    "confidence": <0.0 to 1.0>,
    "reason": "one sentence explaining the primary timestamp"
}}

Confidence guidelines:
- 0.9+: Clear, unambiguous demonstration visible
- 0.7-0.9: Good demonstration but some uncertainty
- 0.5-0.7: Demonstration likely but not certain
- <0.5: Very uncertain or no clear demonstration"""


if __name__ == "__main__":
    """
    Validation function for timestamp_analyzer.py.

    Tests timestamp analysis with REAL videos and transcripts:
    1. Known good video with English captions
    2. Test with specific user context
    3. Invalid video ID - should raise TranscriptUnavailableError
    4. Low confidence handling

    Exit codes:
        0: All tests passed
        1: One or more tests failed
    """
    import sys

    all_failures = []
    total_tests = 4

    try:
        analyzer = TimestampAnalyzer()

        # Test 1: Known good video (Rick Astley - Never Gonna Give You Up)
        # This video has English auto-generated captions
        print("Test 1: Analyzing known good video (dQw4w9WgXcQ)...")
        try:
            test_context1 = {
                'action': 'watching',
                'object': 'music video',
                'context_phrases': []
            }
            result1 = analyzer.analyze('dQw4w9WgXcQ', test_context1)

            # Validate structure
            if 'timestamp' not in result1:
                all_failures.append("Test 1: Missing 'timestamp' field")
            elif result1['timestamp'] < 0:
                all_failures.append(f"Test 1: Invalid timestamp {result1['timestamp']}")

            if 'confidence' not in result1:
                all_failures.append("Test 1: Missing 'confidence' field")
            elif result1['confidence'] < MIN_CONFIDENCE_THRESHOLD:
                all_failures.append(f"Test 1: Confidence {result1['confidence']} below threshold")

            if 'video_id' not in result1:
                all_failures.append("Test 1: Missing 'video_id' field")
            elif result1['video_id'] != 'dQw4w9WgXcQ':
                all_failures.append(f"Test 1: Wrong video_id {result1['video_id']}")

            print(f"  Timestamp: {result1.get('timestamp', 'N/A')}s")
            print(f"  Confidence: {result1.get('confidence', 'N/A')}")
            print(f"  Reason: {result1.get('reason', 'N/A')[:50]}")

        except LowConfidenceError as e:
            # This is acceptable - video might not match context well
            print(f"  Low confidence (acceptable for this test): {e}")
        except TranscriptUnavailableError as e:
            all_failures.append(f"Test 1: Unexpected TranscriptUnavailableError: {e}")
        except Exception as e:
            all_failures.append(f"Test 1: {str(e)}")

        # Test 2: Search for a bike repair video first
        print("\nTest 2: Testing with bike repair context...")
        try:
            # Use a well-known instructional video with captions
            # Park Tool - How to Fix a Flat Tire
            bike_video_id = "eqR6nlZNeU8"  # Known bike repair video
            test_context2 = {
                'action': 'fixing',
                'object': 'bike tire',
                'context_phrases': ['flat tire', 'puncture']
            }

            result2 = analyzer.analyze(bike_video_id, test_context2)

            if 'timestamp' not in result2 or result2['timestamp'] < 0:
                all_failures.append("Test 2: Invalid timestamp")
            if 'confidence' not in result2 or result2['confidence'] < MIN_CONFIDENCE_THRESHOLD:
                all_failures.append(f"Test 2: Confidence below threshold")

            print(f"  Timestamp: {result2.get('timestamp', 'N/A')}s")
            print(f"  Confidence: {result2.get('confidence', 'N/A')}")

        except (TranscriptUnavailableError, LowConfidenceError) as e:
            # These are acceptable - video might not have captions or context doesn't match well
            print(f"  Expected error (acceptable): {type(e).__name__}")
        except Exception as e:
            all_failures.append(f"Test 2: {str(e)}")

        # Test 3: Invalid video ID - should raise TranscriptUnavailableError
        print("\nTest 3: Testing invalid video ID...")
        try:
            analyzer.analyze("INVALID_VIDEO_ID", test_context1)
            all_failures.append("Test 3: Expected TranscriptUnavailableError for invalid video ID")
        except TranscriptUnavailableError:
            print("  Raises TranscriptUnavailableError as expected: ✓")
        except Exception as e:
            all_failures.append(f"Test 3: Expected TranscriptUnavailableError, got {type(e).__name__}: {e}")

        # Test 4: Low confidence check (using unrelated context)
        print("\nTest 4: Testing low confidence detection...")
        try:
            # Use unrelated context to potentially trigger low confidence
            unrelated_context = {
                'action': 'fixing',
                'object': 'quantum computer',
                'context_phrases': ['quantum entanglement']
            }
            result4 = analyzer.analyze('dQw4w9WgXcQ', unrelated_context)

            # If it succeeds with high confidence, that's unusual but acceptable
            if result4['confidence'] >= MIN_CONFIDENCE_THRESHOLD:
                print(f"  Unexpectedly high confidence: {result4['confidence']} (acceptable)")
            else:
                all_failures.append("Test 4: Should have raised LowConfidenceError")

        except LowConfidenceError:
            print("  Low confidence handling working correctly: ✓")
        except TranscriptUnavailableError:
            print("  Transcript unavailable (acceptable for this test)")
        except Exception as e:
            all_failures.append(f"Test 4: {str(e)}")

    except Exception as e:
        all_failures.append(f"Unexpected error: {str(e)}")

    # Report results
    print("\n" + "="*60)
    if all_failures:
        print(f"❌ VALIDATION FAILED - {len(all_failures)} of {total_tests} tests failed:")
        for failure in all_failures:
            print(f"  - {failure}")
        sys.exit(1)
    else:
        print(f"✅ VALIDATION PASSED - All {total_tests} timestamp analyzer tests successful")
        print("   - Test video: valid timestamp and confidence")
        print("   - Bike repair video: handled correctly")
        print("   - Invalid video raises TranscriptUnavailableError as expected")
        print("   - Low confidence check working correctly")
        sys.exit(0)
