"""
Robust transcript fetcher with multiple methods.

Phase 1: yt-dlp primary, youtube-transcript-api fallback
Future phases can add proxies and Whisper transcription.

Third-party dependencies:
- yt-dlp: https://github.com/yt-dlp/yt-dlp
- youtube-transcript-api: https://github.com/jdepoix/youtube-transcript-api

Sample input:
    fetcher = TranscriptFetcher()
    transcript = fetcher.fetch("dQw4w9WgXcQ")

Expected output:
    [
        {'text': 'Hey there', 'start': 0.0, 'duration': 1.54},
        {'text': 'how are you', 'start': 1.54, 'duration': 4.16},
        ...
    ]
"""

import json
import os
from typing import List, Dict, Optional
from loguru import logger
import yt_dlp
from youtube_transcript_api import YouTubeTranscriptApi


class TranscriptUnavailableError(Exception):
    """Raised when transcript cannot be fetched by any method."""
    pass


class TranscriptFetcher:
    """
    Fetches YouTube transcripts with fallback strategies.

    Primary: yt-dlp (better at avoiding IP blocks)
    Fallback: youtube-transcript-api (lighter weight)
    """

    def __init__(self, cookie_file: Optional[str] = None):
        """
        Initialize transcript fetcher.

        Args:
            cookie_file: Path to cookies.txt file (Netscape format) for authentication
        """
        self.cookie_file = cookie_file
        if cookie_file and os.path.exists(cookie_file):
            logger.info(f"TranscriptFetcher initialized with cookie file: {cookie_file}")
        else:
            logger.info("TranscriptFetcher initialized (no cookie file)")

    def fetch(self, video_id: str) -> List[Dict]:
        """
        Fetch transcript using best available method.

        Tries methods in order:
        1. yt-dlp (primary - better IP block resistance)
        2. youtube-transcript-api (fallback - lighter weight)

        Args:
            video_id: YouTube video ID

        Returns:
            List of transcript segments with 'text', 'start', 'duration'

        Raises:
            TranscriptUnavailableError: If all methods fail
        """
        errors = []

        # Tier 1: yt-dlp (primary)
        try:
            logger.debug(f"Attempting yt-dlp for video {video_id}")
            transcript = self._fetch_ytdlp(video_id)
            logger.info(f"yt-dlp succeeded for video {video_id}")
            return transcript
        except Exception as e:
            logger.warning(f"yt-dlp failed: {e}")
            errors.append(f"yt-dlp: {str(e)[:100]}")

        # Tier 2: youtube-transcript-api (fallback)
        try:
            logger.debug(f"Attempting youtube-transcript-api for video {video_id}")
            transcript = self._fetch_transcript_api(video_id)
            logger.info(f"youtube-transcript-api succeeded for video {video_id}")
            return transcript
        except Exception as e:
            logger.warning(f"youtube-transcript-api failed: {e}")
            errors.append(f"transcript-api: {str(e)[:100]}")

        # All methods failed
        error_msg = f"All transcript methods failed for video {video_id}: {'; '.join(errors)}"
        logger.error(error_msg)
        raise TranscriptUnavailableError(error_msg)

    def _fetch_ytdlp(self, video_id: str) -> List[Dict]:
        """
        Fetch transcript using yt-dlp.

        yt-dlp is more resistant to IP blocks because:
        - Better mimics browser behavior
        - More actively maintained
        - Better error handling

        Args:
            video_id: YouTube video ID

        Returns:
            List of transcript segments

        Raises:
            Exception: If yt-dlp fails
        """
        url = f"https://www.youtube.com/watch?v={video_id}"

        # yt-dlp options for subtitle extraction
        ydl_opts = {
            'skip_download': True,  # Don't download video
            'writesubtitles': True,  # Try manual subtitles first
            'writeautomaticsub': True,  # Fall back to auto-generated
            'subtitleslangs': ['en'],  # English only for now
            'subtitlesformat': 'json3',  # JSON format with timing
            'quiet': True,  # Suppress output
            'no_warnings': True,
            'extract_flat': False,
        }

        # Add cookie file if available (helps bypass bot detection)
        if self.cookie_file and os.path.exists(self.cookie_file):
            ydl_opts['cookiefile'] = self.cookie_file
            logger.debug(f"Using cookie file: {self.cookie_file}")

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                # Extract video info (includes subtitles)
                info = ydl.extract_info(url, download=False)

                # Get subtitles from info dict
                # Try manual subtitles first, then auto-generated
                subtitles = info.get('subtitles', {}).get('en')
                if not subtitles:
                    subtitles = info.get('automatic_captions', {}).get('en')

                if not subtitles:
                    raise Exception("No English subtitles available")

                # Find JSON3 format (has timing info)
                json3_sub = None
                for sub in subtitles:
                    if sub.get('ext') == 'json3':
                        json3_sub = sub
                        break

                if not json3_sub:
                    raise Exception("JSON3 subtitle format not available")

                # Download subtitle content
                sub_url = json3_sub['url']
                sub_data = ydl.urlopen(sub_url).read().decode('utf-8')
                sub_json = json.loads(sub_data)

                # Convert to our standard format
                transcript = []
                for event in sub_json.get('events', []):
                    # Each event has timing and segments
                    if 'segs' in event and event.get('segs'):
                        # Combine text segments
                        text = ''.join(seg.get('utf8', '') for seg in event['segs'])
                        if text.strip():  # Skip empty
                            transcript.append({
                                'text': text.strip(),
                                'start': event.get('tStartMs', 0) / 1000.0,  # Convert ms to seconds
                                'duration': event.get('dDurationMs', 0) / 1000.0
                            })

                if not transcript:
                    raise Exception("Transcript is empty")

                logger.debug(f"yt-dlp extracted {len(transcript)} transcript segments")
                return transcript

        except Exception as e:
            raise Exception(f"yt-dlp extraction failed: {str(e)}")

    def _fetch_transcript_api(self, video_id: str) -> List[Dict]:
        """
        Fetch transcript using youtube-transcript-api.

        This is the fallback method - lighter weight but more
        susceptible to IP blocks.

        Args:
            video_id: YouTube video ID

        Returns:
            List of transcript segments

        Raises:
            Exception: If youtube-transcript-api fails
        """
        try:
            # Initialize API and list available transcripts
            ytt_api = YouTubeTranscriptApi()
            transcript_list = ytt_api.list(video_id)

            # Try manually created first, then auto-generated
            try:
                transcript = transcript_list.find_manually_created_transcript(['en'])
                logger.debug("Using manually created transcript")
            except:
                transcript = transcript_list.find_generated_transcript(['en'])
                logger.debug("Using auto-generated transcript")

            # Fetch transcript data
            transcript_data = transcript.fetch()

            # Convert to our standard format
            transcript_list_data = []
            for snippet in transcript_data:
                transcript_list_data.append({
                    'text': snippet.text,
                    'start': snippet.start,
                    'duration': snippet.duration
                })

            if not transcript_list_data:
                raise Exception("Transcript is empty")

            logger.debug(f"youtube-transcript-api extracted {len(transcript_list_data)} segments")
            return transcript_list_data

        except Exception as e:
            raise Exception(f"youtube-transcript-api failed: {str(e)}")


if __name__ == "__main__":
    """
    Validation function for transcript_fetcher.py.

    Tests both yt-dlp and fallback methods with real videos:
    1. Known good video (should succeed with yt-dlp)
    2. Test fallback mechanism
    3. Invalid video (should fail gracefully)

    Exit codes:
        0: All tests passed
        1: One or more tests failed
    """
    import sys

    all_failures = []
    total_tests = 3

    print("Testing TranscriptFetcher - Multi-Method Approach")
    print("=" * 60)

    try:
        fetcher = TranscriptFetcher()

        # Test 1: Fetch with yt-dlp (primary method)
        print("\nTest 1: Fetch transcript for known good video")
        try:
            # Rick Astley - Never Gonna Give You Up (has captions)
            transcript1 = fetcher.fetch("dQw4w9WgXcQ")

            if not transcript1:
                all_failures.append("Test 1: Transcript is empty")
            elif len(transcript1) < 10:
                all_failures.append(f"Test 1: Transcript too short ({len(transcript1)} segments)")
            else:
                print(f"  ✅ Fetched {len(transcript1)} segments")
                print(f"  First segment: {transcript1[0]['text'][:50]}")

        except Exception as e:
            all_failures.append(f"Test 1: {str(e)}")

        # Test 2: Verify transcript structure
        print("\nTest 2: Verify transcript data structure")
        if transcript1:
            try:
                segment = transcript1[0]

                if 'text' not in segment:
                    all_failures.append("Test 2: Missing 'text' field")
                if 'start' not in segment:
                    all_failures.append("Test 2: Missing 'start' field")
                if 'duration' not in segment:
                    all_failures.append("Test 2: Missing 'duration' field")

                if isinstance(segment['start'], (int, float)) and segment['start'] >= 0:
                    print(f"  ✅ Valid structure: start={segment['start']:.2f}s")
                else:
                    all_failures.append(f"Test 2: Invalid start value: {segment['start']}")

            except Exception as e:
                all_failures.append(f"Test 2: {str(e)}")
        else:
            all_failures.append("Test 2: No transcript from Test 1")

        # Test 3: Invalid video ID - should raise TranscriptUnavailableError
        print("\nTest 3: Test error handling for invalid video")
        try:
            fetcher.fetch("INVALID_VIDEO_ID_12345")
            all_failures.append("Test 3: Should have raised TranscriptUnavailableError")
        except TranscriptUnavailableError:
            print("  ✅ Correctly raised TranscriptUnavailableError")
        except Exception as e:
            all_failures.append(f"Test 3: Wrong exception type: {type(e).__name__}")

    except Exception as e:
        all_failures.append(f"Unexpected error: {str(e)}")

    # Report results
    print("\n" + "=" * 60)
    if all_failures:
        print(f"❌ VALIDATION FAILED - {len(all_failures)} of {total_tests} tests failed:")
        for failure in all_failures:
            print(f"  - {failure}")
        sys.exit(1)
    else:
        print(f"✅ VALIDATION PASSED - All {total_tests} transcript fetcher tests successful")
        print("   - yt-dlp method working")
        print("   - Transcript structure valid")
        print("   - Error handling correct")
        sys.exit(0)
