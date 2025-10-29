"""
Query Parser for YouTube Education Pipeline using OpenAI GPT-4-turbo.

This module parses vague user queries into structured search data with
proper technical terminology and multiple search query variations.

Third-party dependencies:
- openai: https://github.com/openai/openai-python
- loguru: https://github.com/Delgan/loguru

Sample input:
    parser = QueryParser()
    result = parser.parse("fix bike chain")

Expected output:
    {
        'action': 'fixing',
        'object': 'bike chain',
        'search_queries': ['fix bike chain', 'bicycle chain repair', ...],
        'context_phrases': ['chain fell off', 'chain broken']
    }
"""

import json
from typing import Dict
from openai import OpenAI
from loguru import logger
from youtube_search.config import (
    OPENAI_API_KEY,
    OPENAI_MODEL,
    OPENAI_TEMPERATURE,
    OPENAI_TIMEOUT_SECONDS
)


class QueryParseError(Exception):
    """Custom exception for query parsing failures."""
    pass


class QueryParser:
    """
    Parses user queries using OpenAI GPT-4-turbo to extract structured search data.

    Uses JSON mode to ensure structured output with action, object, and search queries.
    """

    def __init__(self, api_key: str = None):
        """
        Initialize query parser with OpenAI client.

        Args:
            api_key: OpenAI API key (uses config default if None)
        """
        self.client = OpenAI(api_key=api_key or OPENAI_API_KEY)
        self.model = OPENAI_MODEL
        self.temperature = OPENAI_TEMPERATURE
        self.timeout = OPENAI_TIMEOUT_SECONDS
        logger.info(f"QueryParser initialized with model: {self.model}")

    def parse(self, user_input: str) -> Dict:
        """
        Parse user input into structured query data.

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
            QueryParseError: If parsing fails or input is invalid
        """
        # Validate input
        if not user_input or not user_input.strip():
            raise QueryParseError("Query cannot be empty")

        user_input = user_input.strip()
        logger.info(f"Parsing query: {user_input[:50]}")

        # Build prompt
        prompt = self._build_prompt(user_input)

        # Call OpenAI
        try:
            result = self._call_openai(prompt)
            logger.info(f"Parsed action='{result['action']}', object='{result['object']}'")
            return result
        except Exception as e:
            logger.error(f"Query parsing failed: {e}")
            raise QueryParseError(f"Failed to parse query: {str(e)}")

    def _build_prompt(self, user_input: str) -> str:
        """
        Build prompt for OpenAI query parsing.

        Args:
            user_input: Raw user query

        Returns:
            Formatted prompt string
        """
        return f"""Extract the action and object from this user input, and generate 3-5 YouTube search queries.
Important: Users don't know technical terms. Translate their description into proper terms.

User input: "{user_input}"

Return JSON:
{{
  "action": "main verb (fixing, adjusting, replacing, cleaning, making, cooking, building, learning)",
  "object": "what they're working with (use PROPER technical terms)",
  "search_queries": [
    "most specific query with technical terms",
    "simpler version for beginners",
    "alternative phrasing"
  ],
  "context_phrases": ["specific symptoms or problems mentioned"]
}}

Examples:
- "bike weird noise" → {{"action": "fixing", "object": "bike noise", "search_queries": ["bike bottom bracket noise", "bicycle clicking sound when pedaling", "bike noise diagnosis"], "context_phrases": ["weird noise"]}}
- "cook pad thai" → {{"action": "making", "object": "pad thai", "search_queries": ["authentic pad thai recipe", "how to make pad thai at home", "pad thai cooking tutorial"], "context_phrases": []}}
- "skateboard wobbly" → {{"action": "fixing", "object": "skateboard trucks", "search_queries": ["skateboard truck adjustment", "fix loose skateboard trucks", "tighten skateboard"], "context_phrases": ["wobbly"]}}

Ensure you return valid JSON only."""

    def _call_openai(self, prompt: str) -> Dict:
        """
        Call OpenAI API with JSON mode.

        Args:
            prompt: Formatted prompt string

        Returns:
            Parsed JSON response

        Raises:
            Exception: If API call fails or response is invalid
        """
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a query parser that extracts structured data. Always return valid JSON."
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

            # Extract and parse JSON response
            content = response.choices[0].message.content
            result = json.loads(content)

            # Validate required fields
            required_fields = ['action', 'object', 'search_queries']
            for field in required_fields:
                if field not in result:
                    raise ValueError(f"Missing required field: {field}")

            # Ensure search_queries is a list
            if not isinstance(result['search_queries'], list):
                raise ValueError("search_queries must be a list")

            # Ensure context_phrases exists and is a list
            if 'context_phrases' not in result:
                result['context_phrases'] = []
            if not isinstance(result['context_phrases'], list):
                raise ValueError("context_phrases must be a list")

            return result

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse JSON from OpenAI response: {e}")
            raise Exception(f"Invalid JSON response: {e}")
        except Exception as e:
            logger.error(f"OpenAI API call failed: {e}")
            raise


if __name__ == "__main__":
    """
    Validation function for query_parser.py.

    Tests query parsing with REAL OpenAI API calls (no mocking):
    1. "fix bike chain" - repair query
    2. "make pad thai" - cooking query
    3. "broken skateboard" - general query
    4. Empty string - error handling

    Exit codes:
        0: All tests passed
        1: One or more tests failed
    """
    import sys

    all_failures = []
    total_tests = 4

    try:
        parser = QueryParser()

        # Test 1: "fix bike chain"
        print("Test 1: Parsing 'fix bike chain'...")
        try:
            result1 = parser.parse("fix bike chain")

            # Validate structure
            if 'action' not in result1:
                all_failures.append("Test 1: Missing 'action' field")
            elif result1['action'].lower() not in ['fixing', 'repairing', 'repair', 'fix']:
                all_failures.append(f"Test 1: Expected action 'fixing' or 'repairing', got '{result1['action']}'")

            if 'object' not in result1:
                all_failures.append("Test 1: Missing 'object' field")
            else:
                obj_lower = result1['object'].lower()
                if 'bike' not in obj_lower and 'bicycle' not in obj_lower:
                    all_failures.append(f"Test 1: Expected object to contain 'bike', got '{result1['object']}'")
                if 'chain' not in obj_lower:
                    all_failures.append(f"Test 1: Expected object to contain 'chain', got '{result1['object']}'")

            if 'search_queries' not in result1:
                all_failures.append("Test 1: Missing 'search_queries' field")
            elif not isinstance(result1['search_queries'], list):
                all_failures.append("Test 1: 'search_queries' must be a list")
            elif len(result1['search_queries']) < 3:
                all_failures.append(f"Test 1: Expected at least 3 search queries, got {len(result1['search_queries'])}")

            print(f"  Action: {result1.get('action', 'N/A')}")
            print(f"  Object: {result1.get('object', 'N/A')}")
            print(f"  Search queries: {len(result1.get('search_queries', []))}")

        except Exception as e:
            all_failures.append(f"Test 1: {str(e)}")

        # Test 2: "make pad thai"
        print("\nTest 2: Parsing 'make pad thai'...")
        try:
            result2 = parser.parse("make pad thai")

            if 'action' not in result2:
                all_failures.append("Test 2: Missing 'action' field")
            elif result2['action'].lower() not in ['making', 'cooking', 'cook', 'make', 'preparing', 'prepare']:
                all_failures.append(f"Test 2: Expected action 'making' or 'cooking', got '{result2['action']}'")

            if 'object' not in result2:
                all_failures.append("Test 2: Missing 'object' field")
            else:
                obj_lower = result2['object'].lower()
                if 'pad thai' not in obj_lower:
                    all_failures.append(f"Test 2: Expected object to contain 'pad thai', got '{result2['object']}'")

            if 'search_queries' not in result2:
                all_failures.append("Test 2: Missing 'search_queries' field")
            elif len(result2['search_queries']) < 3:
                all_failures.append(f"Test 2: Expected at least 3 search queries, got {len(result2['search_queries'])}")

            print(f"  Action: {result2.get('action', 'N/A')}")
            print(f"  Object: {result2.get('object', 'N/A')}")
            print(f"  Search queries: {len(result2.get('search_queries', []))}")

        except Exception as e:
            all_failures.append(f"Test 2: {str(e)}")

        # Test 3: "broken skateboard"
        print("\nTest 3: Parsing 'broken skateboard'...")
        try:
            result3 = parser.parse("broken skateboard")

            # Just validate structure
            if 'action' not in result3:
                all_failures.append("Test 3: Missing 'action' field")
            if 'object' not in result3:
                all_failures.append("Test 3: Missing 'object' field")
            if 'search_queries' not in result3:
                all_failures.append("Test 3: Missing 'search_queries' field")
            elif not isinstance(result3['search_queries'], list):
                all_failures.append("Test 3: 'search_queries' must be a list")
            if 'context_phrases' not in result3:
                all_failures.append("Test 3: Missing 'context_phrases' field")
            elif not isinstance(result3['context_phrases'], list):
                all_failures.append("Test 3: 'context_phrases' must be a list")

            print(f"  Valid JSON structure: ✓")
            print(f"  Action: {result3.get('action', 'N/A')}")
            print(f"  Object: {result3.get('object', 'N/A')}")

        except Exception as e:
            all_failures.append(f"Test 3: {str(e)}")

        # Test 4: Empty query - should raise QueryParseError
        print("\nTest 4: Testing empty query error handling...")
        try:
            parser.parse("")
            all_failures.append("Test 4: Expected QueryParseError for empty string, but no exception was raised")
        except QueryParseError:
            print("  Raises QueryParseError as expected: ✓")
        except Exception as e:
            all_failures.append(f"Test 4: Expected QueryParseError, got {type(e).__name__}: {e}")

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
        print(f"✅ VALIDATION PASSED - All {total_tests} query parsing tests successful")
        print("   - 'fix bike chain': action='fixing', object='bike chain', 3+ search queries")
        print("   - 'make pad thai': action='making', object='pad thai', 3+ search queries")
        print("   - 'broken skateboard': valid JSON structure")
        print("   - Empty query raises QueryParseError as expected")
        sys.exit(0)
