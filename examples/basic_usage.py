#!/usr/bin/env python3
"""
Basic usage example for YouTube Education Pipeline.

This shows how to use the pipeline programmatically.
"""

from youtube_search.pipeline import process_request

def main():
    # Simple query
    query = "fix bike chain"

    print(f"Searching for: {query}")
    print("-" * 60)

    try:
        result = process_request(query)

        print("\n✓ Success!")
        print(f"\nVideo: {result['title']}")
        print(f"Channel: {result['channel']}")
        print(f"Timestamp: {result['timestamp']}s")
        print(f"Confidence: {result['confidence']:.2f}")
        print(f"Cached: {result['cached']}")
        print(f"\nURL: {result['video_url']}")

    except Exception as e:
        print(f"\n✗ Error: {e}")
        print(f"Error type: {type(e).__name__}")


if __name__ == "__main__":
    main()
