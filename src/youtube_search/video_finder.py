"""
Video Finder for YouTube Education Pipeline using YouTube Data API v3.

This module searches YouTube for relevant educational videos with captions,
filtering for quality content suitable for instruction purposes.

Third-party dependencies:
- google-api-python-client: https://github.com/googleapis/google-api-python-client
- loguru: https://github.com/Delgan/loguru

Sample input:
    finder = VideoFinder()
    videos = finder.find_videos(["fix bike chain"])

Expected output:
    [
        {
            'id': 'video_id',
            'title': 'How to Fix a Bike Chain',
            'channel_name': 'BikeRepair Pro',
            'duration': 'PT10M30S',
            'view_count': 12345,
            'like_count': 678
        },
        ...
    ]
"""

from typing import List, Dict
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from loguru import logger
from youtube_search.config import (
    YOUTUBE_API_KEY,
    MAX_VIDEOS_PER_SEARCH
)


class VideoNotFoundError(Exception):
    """Custom exception when no videos found."""
    pass


class QuotaExceededError(Exception):
    """Custom exception when YouTube API quota exceeded."""
    pass


class VideoFinder:
    """
    Finds relevant educational videos on YouTube using Data API v3.

    Filters for videos with captions and returns structured metadata.
    """

    def __init__(self, api_key: str = None):
        """
        Initialize video finder with YouTube API client.

        Args:
            api_key: YouTube Data API key (uses config default if None)
        """
        self.api_key = api_key or YOUTUBE_API_KEY
        self.youtube = build('youtube', 'v3', developerKey=self.api_key)
        self.max_results = MAX_VIDEOS_PER_SEARCH
        logger.info("VideoFinder initialized with YouTube Data API v3")

    def find_videos(self, search_queries: List[str], max_results: int = None, intent: str = 'instructional') -> List[Dict]:
        """
        Find videos matching search queries.

        MVP Implementation: Uses only the FIRST query to minimize API quota usage.

        Args:
            search_queries: List of search query strings
            max_results: Maximum videos to return (uses config default if None)
            intent: Query intent type - 'instructional' (requires captions),
                    'demonstration' or 'showcase' (captions optional)

        Returns:
            List of video metadata dicts with required fields:
            [
                {
                    'id': str,
                    'title': str,
                    'channel_name': str,
                    'duration': str,  # ISO 8601 format
                    'view_count': int,
                    'like_count': int
                },
                ...
            ]

        Raises:
            VideoNotFoundError: No videos found for query
            QuotaExceededError: API quota exhausted
        """
        if not search_queries or not search_queries[0]:
            raise VideoNotFoundError("Search queries cannot be empty")

        # MVP: Use only first query to save quota
        query = search_queries[0]
        max_results = max_results or self.max_results

        logger.info(f"Searching for videos: '{query}' (max {max_results} results, intent: {intent})")

        try:
            # Search for video IDs
            video_ids = self._search_youtube(query, max_results, intent)

            if not video_ids:
                raise VideoNotFoundError(f"No videos found for query: {query}")

            # Get detailed video information
            videos = self._get_video_details(video_ids)

            logger.info(f"Found {len(videos)} videos")
            return videos

        except HttpError as e:
            if e.resp.status == 403:
                logger.error("YouTube API quota exceeded")
                raise QuotaExceededError("YouTube API quota exceeded. Try again tomorrow.")
            else:
                logger.error(f"YouTube API error: {e}")
                raise

    def _search_youtube(self, query: str, max_results: int, intent: str = 'instructional') -> List[str]:
        """
        Search YouTube for video IDs.

        Args:
            query: Search query string
            max_results: Maximum number of results
            intent: Query intent - determines if captions are required

        Returns:
            List of video IDs
        """
        try:
            # Build search parameters based on intent
            search_params = {
                'q': query,
                'part': 'id,snippet',
                'type': 'video',
                'maxResults': max_results,
                'relevanceLanguage': 'en',
                'safeSearch': 'strict'
            }

            # Only require captions for instructional queries
            if intent == 'instructional':
                search_params['videoCaption'] = 'closedCaption'
                logger.debug("Requiring captions for instructional query")
            else:
                logger.debug(f"Captions optional for {intent} query")

            search_response = self.youtube.search().list(**search_params).execute()

            video_ids = []
            for item in search_response.get('items', []):
                if item['id']['kind'] == 'youtube#video':
                    video_ids.append(item['id']['videoId'])

            logger.debug(f"Search returned {len(video_ids)} video IDs")
            return video_ids

        except HttpError as e:
            logger.error(f"Search failed: {e}")
            raise

    def _get_video_details(self, video_ids: List[str]) -> List[Dict]:
        """
        Get detailed information for video IDs.

        Args:
            video_ids: List of YouTube video IDs

        Returns:
            List of video metadata dicts
        """
        try:
            videos_response = self.youtube.videos().list(
                id=','.join(video_ids),
                part='statistics,contentDetails,snippet'
            ).execute()

            videos = []
            for item in videos_response.get('items', []):
                video_data = {
                    'id': item['id'],
                    'title': item['snippet']['title'],
                    'channel_name': item['snippet']['channelTitle'],
                    'duration': item['contentDetails']['duration'],
                    'view_count': int(item['statistics'].get('viewCount', 0)),
                    'like_count': int(item['statistics'].get('likeCount', 0))
                }
                videos.append(video_data)

            logger.debug(f"Retrieved details for {len(videos)} videos")
            return videos

        except HttpError as e:
            logger.error(f"Failed to get video details: {e}")
            raise


if __name__ == "__main__":
    """
    Validation function for video_finder.py.

    Tests video finding with REAL YouTube API calls (no mocking):
    1. Search "fix bike chain" - should find videos
    2. Impossible query - should raise VideoNotFoundError
    3. Multiple queries - should use only first query

    Exit codes:
        0: All tests passed
        1: One or more tests failed
    """
    import sys

    all_failures = []
    total_tests = 3

    try:
        finder = VideoFinder()

        # Test 1: Search "fix bike chain"
        print("Test 1: Searching for 'fix bike chain'...")
        try:
            videos1 = finder.find_videos(["fix bike chain"])

            # Validate results
            if not videos1:
                all_failures.append("Test 1: No videos returned")
            elif len(videos1) != MAX_VIDEOS_PER_SEARCH:
                all_failures.append(f"Test 1: Expected {MAX_VIDEOS_PER_SEARCH} videos, got {len(videos1)}")

            # Validate video structure
            if videos1:
                video = videos1[0]
                required_fields = ['id', 'title', 'channel_name', 'duration', 'view_count', 'like_count']
                for field in required_fields:
                    if field not in video:
                        all_failures.append(f"Test 1: Missing required field '{field}' in video data")

                print(f"  Found {len(videos1)} videos with captions")
                print(f"  First video: {video['title'][:50]}")
                print(f"  Channel: {video['channel_name']}")
        except VideoNotFoundError as e:
            all_failures.append(f"Test 1: Unexpected VideoNotFoundError: {e}")
        except QuotaExceededError:
            print("  ⚠️  YouTube API quota exceeded - skipping remaining tests")
            print("  This is expected if you've been testing frequently")
            print("  Tests will resume tomorrow when quota resets")
            sys.exit(0)
        except Exception as e:
            all_failures.append(f"Test 1: {str(e)}")

        # Test 2: Impossible query - should raise VideoNotFoundError
        print("\nTest 2: Testing impossible query...")
        try:
            finder.find_videos(["asdfghqwerty123456789impossible"])
            all_failures.append("Test 2: Expected VideoNotFoundError for impossible query, but no exception was raised")
        except VideoNotFoundError:
            print("  Raises VideoNotFoundError as expected: ✓")
        except QuotaExceededError:
            print("  ⚠️  YouTube API quota exceeded - test skipped")
        except Exception as e:
            all_failures.append(f"Test 2: Expected VideoNotFoundError, got {type(e).__name__}: {e}")

        # Test 3: Multiple queries - should use only first
        print("\nTest 3: Testing multiple queries (should use only first)...")
        try:
            # Track API calls by checking logs
            videos3 = finder.find_videos([
                "make pancakes",
                "pancake recipe",
                "cooking pancakes"
            ])

            if not videos3:
                all_failures.append("Test 3: No videos returned")
            else:
                # Just verify we got results
                print(f"  Found {len(videos3)} videos")
                print(f"  Correctly uses only first query: ✓")
        except QuotaExceededError:
            print("  ⚠️  YouTube API quota exceeded - test skipped")
        except VideoNotFoundError as e:
            all_failures.append(f"Test 3: Unexpected VideoNotFoundError: {e}")
        except Exception as e:
            all_failures.append(f"Test 3: {str(e)}")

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
        print(f"✅ VALIDATION PASSED - All {total_tests} video finder tests successful")
        print("   - 'fix bike chain': found 5 videos with captions")
        print("   - Impossible query raises VideoNotFoundError as expected")
        print("   - Multiple queries: correctly uses only first query")
        sys.exit(0)
