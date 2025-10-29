"""
Cache layer for YouTube Education Pipeline using SQLite.

This module provides video and query result caching to minimize API calls
and improve response times. Uses SQLite for zero-configuration persistence.

Third-party dependencies:
- sqlite3: Built-in Python library (https://docs.python.org/3/library/sqlite3.html)
- loguru: https://github.com/Delgan/loguru

Sample input:
    cache = VideoCache()
    cache.cache_result("fix bike chain", parsed_query, result)

Expected output:
    Cached result stored in SQLite database with smart lookup capabilities
"""

import sqlite3
import hashlib
from typing import Optional
from datetime import datetime
from loguru import logger
from youtube_search.config import CACHE_DB_PATH


class VideoCache:
    """
    SQLite-based cache for video data and query results.

    Provides fast lookup with smart negative feedback filtering.
    """

    def __init__(self, db_path: str = None):
        """
        Initialize cache with database connection.

        Args:
            db_path: Path to SQLite database file (uses config default if None)
        """
        self.db_path = db_path or CACHE_DB_PATH
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row  # Return dicts instead of tuples
        self._init_schema()
        logger.info(f"VideoCache initialized with database: {self.db_path}")

    def _init_schema(self) -> None:
        """
        Create database tables and indexes if they don't exist.

        Schema includes:
        - video_cache: Video metadata and transcripts
        - query_results: Query-to-timestamp mappings
        - successful_patterns: Learning patterns for future optimization
        """
        cursor = self.conn.cursor()

        # Main video cache table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS video_cache (
                video_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                channel_name TEXT,
                transcript TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                accessed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                access_count INTEGER DEFAULT 0
            )
        """)

        # Query-to-timestamp mapping (the actual gold)
        cursor.execute("""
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
            )
        """)

        # Successful patterns for learning
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS successful_patterns (
                pattern_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_input TEXT,
                parsed_action TEXT,
                parsed_object TEXT,
                video_id TEXT,
                timestamp INTEGER,
                user_feedback INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Create indexes for performance
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_query_hash
            ON query_results(query_hash)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_feedback
            ON query_results(user_feedback)
        """)

        self.conn.commit()
        logger.debug("Database schema initialized successfully")

    def _hash_query(self, user_input: str) -> str:
        """
        Create deterministic hash for query lookup.

        Args:
            user_input: Raw user query string

        Returns:
            SHA-256 hash of normalized query
        """
        # Normalize: lowercase, strip whitespace
        normalized = user_input.strip().lower()
        return hashlib.sha256(normalized.encode()).hexdigest()

    def get_cached_result(self, user_input: str) -> Optional[dict]:
        """
        Retrieve cached result for a query.

        Filters out results with negative user feedback (user_feedback < 0).

        Args:
            user_input: Raw user query string

        Returns:
            Cached result dict or None if not found
            {
                'video_id': str,
                'video_url': str,
                'timestamp': int,
                'confidence': float,
                'title': str,
                'channel': str,
                'reason': str
            }
        """
        query_hash = self._hash_query(user_input)
        cursor = self.conn.cursor()

        # Get cached result, filtering on user_feedback >= 0
        result = cursor.execute("""
            SELECT
                qr.video_id,
                qr.timestamp,
                qr.confidence,
                qr.reason,
                vc.title,
                vc.channel_name
            FROM query_results qr
            JOIN video_cache vc ON qr.video_id = vc.video_id
            WHERE qr.query_hash = ?
            AND qr.user_feedback >= 0
        """, (query_hash,)).fetchone()

        if result:
            # Increment hit count
            cursor.execute("""
                UPDATE query_results
                SET hit_count = hit_count + 1
                WHERE query_hash = ?
            """, (query_hash,))

            # Update access timestamp
            cursor.execute("""
                UPDATE video_cache
                SET accessed_at = CURRENT_TIMESTAMP,
                    access_count = access_count + 1
                WHERE video_id = ?
            """, (result['video_id'],))

            self.conn.commit()

            logger.info(f"Cache hit for query: {user_input[:50]}")

            return {
                'video_id': result['video_id'],
                'video_url': f"https://youtube.com/watch?v={result['video_id']}&t={result['timestamp']}",
                'timestamp': result['timestamp'],
                'confidence': result['confidence'],
                'title': result['title'],
                'channel': result['channel_name'],
                'reason': result['reason']
            }

        logger.debug(f"Cache miss for query: {user_input[:50]}")
        return None

    def cache_result(
        self,
        user_input: str,
        parsed_query: dict,
        result: dict,
        transcript: str = None
    ) -> None:
        """
        Store result in cache for future lookups.

        Args:
            user_input: Original user query
            parsed_query: Parsed query structure from QueryParser
            result: Analysis result to cache
            transcript: Optional video transcript text
        """
        query_hash = self._hash_query(user_input)
        cursor = self.conn.cursor()

        try:
            # Store/update video info
            cursor.execute("""
                INSERT OR REPLACE INTO video_cache
                (video_id, title, channel_name, transcript)
                VALUES (?, ?, ?, ?)
            """, (
                result['video_id'],
                result.get('title', ''),
                result.get('channel', ''),
                transcript
            ))

            # Store query result
            cursor.execute("""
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
            cursor.execute("""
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

            self.conn.commit()
            logger.info(f"Result cached successfully for query: {user_input[:50]}")

        except sqlite3.Error as e:
            logger.error(f"Cache storage error: {e}")
            self.conn.rollback()
            raise

    def close(self) -> None:
        """Close database connection."""
        if self.conn:
            self.conn.close()
            logger.debug("Database connection closed")


if __name__ == "__main__":
    """
    Validation function for cache.py.

    Tests cache functionality with REAL data:
    1. Schema creation
    2. Result storage
    3. Result retrieval
    4. Data integrity
    5. Hit count increment
    6. Negative feedback filtering

    Exit codes:
        0: All tests passed
        1: One or more tests failed
    """
    import sys
    import os

    # Use test database to avoid polluting real cache
    test_db_path = "test_cache.db"

    # Clean up test database if it exists
    if os.path.exists(test_db_path):
        os.remove(test_db_path)

    all_failures = []
    total_tests = 6

    try:
        # Test 1: Schema creation
        try:
            cache = VideoCache(db_path=test_db_path)

            # Verify tables exist
            cursor = cache.conn.cursor()
            tables = cursor.execute("""
                SELECT name FROM sqlite_master
                WHERE type='table'
                ORDER BY name
            """).fetchall()
            table_names = [t['name'] for t in tables]

            expected_tables = ['query_results', 'successful_patterns', 'video_cache']
            if not all(t in table_names for t in expected_tables):
                all_failures.append(f"Schema creation: Missing tables. Expected {expected_tables}, got {table_names}")
        except Exception as e:
            all_failures.append(f"Schema creation: {str(e)}")

        # Test 2: Store a test result
        test_user_input = "fix bike chain"
        test_parsed_query = {
            'action': 'fixing',
            'object': 'bike chain',
            'search_queries': ['fix bike chain']
        }
        test_result = {
            'video_id': 'dQw4w9WgXcQ',
            'timestamp': 43,
            'confidence': 0.85,
            'title': 'How to Fix a Bike Chain',
            'channel': 'BikeRepair Pro',
            'reason': 'Instruction starts at this point'
        }

        try:
            cache.cache_result(test_user_input, test_parsed_query, test_result)
        except Exception as e:
            all_failures.append(f"Result storage: {str(e)}")

        # Test 3: Retrieve the same result
        try:
            retrieved = cache.get_cached_result(test_user_input)
            if retrieved is None:
                all_failures.append("Result retrieval: Retrieved result is None")
        except Exception as e:
            all_failures.append(f"Result retrieval: {str(e)}")

        # Test 4: Verify retrieved data matches stored data
        if retrieved is not None:
            try:
                if retrieved['video_id'] != test_result['video_id']:
                    all_failures.append(f"Data integrity: video_id mismatch. Expected {test_result['video_id']}, got {retrieved['video_id']}")
                if retrieved['timestamp'] != test_result['timestamp']:
                    all_failures.append(f"Data integrity: timestamp mismatch. Expected {test_result['timestamp']}, got {retrieved['timestamp']}")
                if abs(retrieved['confidence'] - test_result['confidence']) > 0.001:
                    all_failures.append(f"Data integrity: confidence mismatch. Expected {test_result['confidence']}, got {retrieved['confidence']}")
                if retrieved['title'] != test_result['title']:
                    all_failures.append(f"Data integrity: title mismatch. Expected {test_result['title']}, got {retrieved['title']}")
            except Exception as e:
                all_failures.append(f"Data integrity: {str(e)}")

        # Test 5: Verify hit count increments
        try:
            # Get initial hit count
            query_hash = cache._hash_query(test_user_input)
            cursor = cache.conn.cursor()
            initial_hit_count = cursor.execute("""
                SELECT hit_count FROM query_results WHERE query_hash = ?
            """, (query_hash,)).fetchone()

            if initial_hit_count is None:
                all_failures.append("Hit count increment: Query result not found in database")
            else:
                initial_count = initial_hit_count['hit_count']

                # Retrieve again to increment
                cache.get_cached_result(test_user_input)

                # Check new hit count
                new_hit_count = cursor.execute("""
                    SELECT hit_count FROM query_results WHERE query_hash = ?
                """, (query_hash,)).fetchone()

                if new_hit_count['hit_count'] != initial_count + 1:
                    all_failures.append(f"Hit count increment: Expected {initial_count + 1}, got {new_hit_count['hit_count']}")
        except Exception as e:
            all_failures.append(f"Hit count increment: {str(e)}")

        # Test 6: Negative feedback prevents cache retrieval
        try:
            # Set negative feedback
            query_hash = cache._hash_query(test_user_input)
            cursor = cache.conn.cursor()
            cursor.execute("""
                UPDATE query_results
                SET user_feedback = -1
                WHERE query_hash = ?
            """, (query_hash,))
            cache.conn.commit()

            # Try to retrieve - should return None
            retrieved_after_negative = cache.get_cached_result(test_user_input)
            if retrieved_after_negative is not None:
                all_failures.append("Negative feedback filtering: Expected None for negative feedback, but got result")
        except Exception as e:
            all_failures.append(f"Negative feedback filtering: {str(e)}")

        # Clean up
        cache.close()

    except Exception as e:
        all_failures.append(f"Unexpected error: {str(e)}")

    finally:
        # Clean up test database
        if os.path.exists(test_db_path):
            os.remove(test_db_path)

    # Report results
    if all_failures:
        print(f"❌ VALIDATION FAILED - {len(all_failures)} of {total_tests} tests failed:")
        for failure in all_failures:
            print(f"  - {failure}")
        sys.exit(1)
    else:
        print(f"✅ VALIDATION PASSED - All {total_tests} cache tests successful")
        print("   - Schema created successfully")
        print("   - Result stored successfully")
        print("   - Result retrieved successfully")
        print("   - Retrieved data matches stored data")
        print("   - Hit count incremented correctly")
        print("   - Negative feedback prevents cache retrieval")
        sys.exit(0)
