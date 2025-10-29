#!/usr/bin/env python3
"""
Component-level usage example.

Shows how to use individual pipeline components directly.
Useful if you want more control over the process.
"""

from youtube_search.query_parser import QueryParser
from youtube_search.video_finder import VideoFinder
from youtube_search.timestamp_analyzer import TimestampAnalyzer
from youtube_search.cache import VideoCache


def main():
    print("Component-level Pipeline Example")
    print("=" * 60)

    # Step 1: Parse the query
    print("\n1. Parsing query...")
    parser = QueryParser()
    query_data = parser.parse("fix bike chain")
    print(f"   Action: {query_data['action']}")
    print(f"   Object: {query_data['object']}")
    print(f"   Search queries: {len(query_data['search_queries'])}")

    # Step 2: Find videos
    print("\n2. Finding videos...")
    finder = VideoFinder()
    videos = finder.find_videos(query_data['search_queries'])
    print(f"   Found {len(videos)} videos")
    print(f"   First video: {videos[0]['title'][:50]}")

    # Step 3: Analyze timestamp
    print("\n3. Analyzing transcript...")
    analyzer = TimestampAnalyzer()
    analysis = analyzer.analyze(videos[0]['id'], query_data)
    print(f"   Timestamp: {analysis['timestamp']}s")
    print(f"   Confidence: {analysis['confidence']:.2f}")
    print(f"   Reason: {analysis['reason'][:60]}")

    # Step 4: Cache the result
    print("\n4. Caching result...")
    cache = VideoCache()
    result = {
        'video_id': videos[0]['id'],
        'timestamp': analysis['timestamp'],
        'confidence': analysis['confidence'],
        'title': videos[0]['title'],
        'channel': videos[0]['channel_name']
    }
    cache.cache_result("fix bike chain", query_data, result)
    cache.close()
    print("   Cached successfully")

    print("\n✓ Pipeline complete!")
    print(f"\nFinal URL: https://youtube.com/watch?v={videos[0]['id']}&t={analysis['timestamp']}")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\n✗ Error: {e}")
        print(f"Error type: {type(e).__name__}")
