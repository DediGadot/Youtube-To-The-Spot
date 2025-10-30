"""
Intent Classifier for YouTube Search Pipeline.

This module classifies user query intent to route to appropriate handlers.
Distinguishes between instructional, demonstration, and showcase queries.

Third-party dependencies:
- openai: https://github.com/openai/openai-python
- loguru: https://github.com/Delgan/loguru

Sample input:
    classifier = IntentClassifier()
    result = classifier.classify("show me bmx backflips")

Expected output:
    {
        'intent': 'demonstration',
        'confidence': 0.95,
        'reasoning': 'User wants to see examples, not learn how to do it'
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


class IntentClassifier:
    """
    Classifies user query intent using GPT-4 and keyword patterns.

    Intent types:
    - instructional: User wants to learn HOW to do something
    - demonstration: User wants to SEE examples of something being done
    - showcase: User wants to watch best/impressive examples
    """

    # Keyword patterns for fast classification fallback
    INTENT_KEYWORDS = {
        'instructional': [
            'how to', 'how do i', 'how can i',
            'fix', 'repair', 'make', 'create', 'build',
            'learn', 'tutorial', 'guide', 'teach me',
            'adjust', 'replace', 'install', 'setup'
        ],
        'demonstration': [
            'show me', 'watch', 'see', 'look at',
            'examples of', 'doing', 'performing',
            'in action', 'demonstrate'
        ],
        'showcase': [
            'best', 'top', 'amazing', 'awesome', 'incredible',
            'compilation', 'montage', 'highlights',
            'greatest', 'most impressive', 'coolest'
        ]
    }

    def __init__(self, openai_api_key: str = None):
        """
        Initialize intent classifier with OpenAI client.

        Args:
            openai_api_key: OpenAI API key (uses config default if None)
        """
        self.client = OpenAI(api_key=openai_api_key or OPENAI_API_KEY)
        self.model = OPENAI_MODEL
        self.temperature = OPENAI_TEMPERATURE
        self.timeout = OPENAI_TIMEOUT_SECONDS
        logger.info(f"IntentClassifier initialized with model: {self.model}")

    def classify(self, user_input: str, use_keywords_only: bool = False) -> Dict:
        """
        Classify user query intent.

        Args:
            user_input: Raw user query string
            use_keywords_only: Skip LLM, use keyword patterns only (faster/cheaper)

        Returns:
            dict: {
                'intent': 'instructional' | 'demonstration' | 'showcase',
                'confidence': float (0.0-1.0),
                'reasoning': str
            }
        """
        logger.info(f"Classifying intent for: '{user_input}'")

        # Fast path: keyword-based classification
        keyword_result = self._classify_by_keywords(user_input)

        if use_keywords_only or keyword_result['confidence'] >= 0.9:
            logger.info(f"Keyword classification: {keyword_result['intent']} (confidence: {keyword_result['confidence']})")
            return keyword_result

        # Robust path: LLM-based classification
        try:
            llm_result = self._classify_with_llm(user_input)
            logger.info(f"LLM classification: {llm_result['intent']} (confidence: {llm_result['confidence']})")
            return llm_result
        except Exception as e:
            logger.warning(f"LLM classification failed: {e}, falling back to keywords")
            return keyword_result

    def _classify_by_keywords(self, user_input: str) -> Dict:
        """
        Fast keyword-based intent classification.

        Args:
            user_input: User query string

        Returns:
            Classification result with intent and confidence
        """
        user_lower = user_input.lower()

        # Count keyword matches per intent
        scores = {}
        for intent, keywords in self.INTENT_KEYWORDS.items():
            score = sum(1 for keyword in keywords if keyword in user_lower)
            scores[intent] = score

        # Determine intent
        max_score = max(scores.values())

        if max_score == 0:
            # No keyword matches - default to instructional
            return {
                'intent': 'instructional',
                'confidence': 0.3,
                'reasoning': 'No clear intent keywords found, defaulting to instructional'
            }

        # Find intent with highest score
        intent = max(scores, key=scores.get)

        # Calculate confidence based on score magnitude
        total_keywords_found = sum(scores.values())
        confidence = min(0.95, 0.5 + (max_score / (total_keywords_found + 1)) * 0.45)

        return {
            'intent': intent,
            'confidence': confidence,
            'reasoning': f'Matched {max_score} {intent} keywords'
        }

    def _classify_with_llm(self, user_input: str) -> Dict:
        """
        LLM-based intent classification using GPT-4.

        Args:
            user_input: User query string

        Returns:
            Classification result with intent and confidence

        Raises:
            Exception: If LLM call fails
        """
        prompt = self._build_classification_prompt(user_input)

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a query intent classifier. Always return valid JSON."
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                temperature=self.temperature,
                response_format={"type": "json_object"},
                timeout=self.timeout,
                max_tokens=150  # Intent classification needs minimal tokens
            )

            # Extract and parse JSON
            content = response.choices[0].message.content
            result = json.loads(content)

            # Validate required fields
            required_fields = ['intent', 'confidence', 'reasoning']
            for field in required_fields:
                if field not in result:
                    raise ValueError(f"Missing required field: {field}")

            # Validate intent value
            valid_intents = ['instructional', 'demonstration', 'showcase']
            if result['intent'] not in valid_intents:
                raise ValueError(f"Invalid intent: {result['intent']}")

            # Ensure confidence is float
            result['confidence'] = float(result['confidence'])

            # Validate confidence range
            if not 0.0 <= result['confidence'] <= 1.0:
                raise ValueError(f"Confidence out of range: {result['confidence']}")

            return result

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse JSON from OpenAI response: {e}")
            raise Exception(f"Invalid JSON response: {e}")
        except Exception as e:
            logger.error(f"OpenAI API call failed: {e}")
            raise

    def _build_classification_prompt(self, user_input: str) -> str:
        """
        Build prompt for GPT-4 intent classification.

        Args:
            user_input: User query string

        Returns:
            Formatted prompt string
        """
        return f"""Classify the intent of this user query.

User query: "{user_input}"

Intent types:
1. INSTRUCTIONAL - User wants to learn HOW to do something themselves
   Examples: "how to fix bike", "make pancakes", "repair toilet"

2. DEMONSTRATION - User wants to SEE examples of something being done
   Examples: "show me bmx tricks", "watch parkour", "examples of skateboarding"

3. SHOWCASE - User wants to watch BEST or most impressive examples
   Examples: "best bmx tricks", "top 10 skateboard fails", "amazing parkour compilation"

Return JSON:
{{
    "intent": "instructional" | "demonstration" | "showcase",
    "confidence": <0.0 to 1.0>,
    "reasoning": "brief explanation of why this intent"
}}

Guidelines:
- "how to" clearly indicates instructional
- "show me" / "watch" / "see" indicates demonstration
- "best" / "top" / "amazing" indicates showcase
- Problem descriptions ("bike broken", "weird noise") are instructional
- Action verbs without learning context ("doing X", "performing X") are demonstration
- If unclear, default to instructional with lower confidence"""


if __name__ == "__main__":
    """
    Validation function for intent_classifier.py.

    Tests intent classification with various query types:
    1. Clear instructional queries
    2. Clear demonstration queries
    3. Clear showcase queries
    4. Ambiguous queries
    5. Edge cases

    Exit codes:
        0: All tests passed
        1: One or more tests failed
    """
    import sys

    all_failures = []
    total_tests = 0

    try:
        classifier = IntentClassifier()

        # Test cases: (query, expected_intent, min_confidence)
        test_cases = [
            # Instructional queries
            ("how to fix bike chain", "instructional", 0.8),
            ("make pancakes", "instructional", 0.5),
            ("repair flat tire", "instructional", 0.5),
            ("learn to skateboard", "instructional", 0.8),
            ("bike making weird noise", "instructional", 0.5),

            # Demonstration queries
            ("show me bmx backflips", "demonstration", 0.7),
            ("watch parkour in action", "demonstration", 0.7),
            ("see examples of skateboard tricks", "demonstration", 0.8),
            ("ride bmx bikes and do a full loop in the air with them", "demonstration", 0.5),

            # Showcase queries
            ("best bmx tricks", "showcase", 0.8),
            ("top 10 skateboard fails", "showcase", 0.8),
            ("amazing parkour compilation", "showcase", 0.8),
            ("most incredible bike stunts", "showcase", 0.7),
        ]

        print("Testing Intent Classifier")
        print("=" * 60)

        for query, expected_intent, min_confidence in test_cases:
            total_tests += 1
            print(f"\nTest {total_tests}: '{query}'")

            try:
                result = classifier.classify(query)

                print(f"  Intent: {result['intent']} (expected: {expected_intent})")
                print(f"  Confidence: {result['confidence']:.2f} (min: {min_confidence})")
                print(f"  Reasoning: {result['reasoning'][:60]}...")

                # Validate intent
                if result['intent'] != expected_intent:
                    all_failures.append(
                        f"Test {total_tests}: Expected intent '{expected_intent}', got '{result['intent']}'"
                    )

                # Validate confidence
                if result['confidence'] < min_confidence:
                    all_failures.append(
                        f"Test {total_tests}: Confidence {result['confidence']:.2f} below minimum {min_confidence}"
                    )

                # Validate structure
                if 'reasoning' not in result or not result['reasoning']:
                    all_failures.append(
                        f"Test {total_tests}: Missing or empty reasoning"
                    )

            except Exception as e:
                all_failures.append(f"Test {total_tests}: Exception - {str(e)}")

        # Test keyword-only mode
        total_tests += 1
        print(f"\nTest {total_tests}: Keyword-only classification")
        try:
            result = classifier.classify("how to fix bike", use_keywords_only=True)
            if result['intent'] != 'instructional':
                all_failures.append(
                    f"Test {total_tests}: Keyword mode failed, got {result['intent']}"
                )
            print(f"  Intent: {result['intent']} ✓")
        except Exception as e:
            all_failures.append(f"Test {total_tests}: Exception - {str(e)}")

    except Exception as e:
        all_failures.append(f"Initialization error: {str(e)}")

    # Report results
    print("\n" + "=" * 60)
    if all_failures:
        print(f"❌ VALIDATION FAILED - {len(all_failures)} of {total_tests} tests failed:")
        for failure in all_failures:
            print(f"  - {failure}")
        sys.exit(1)
    else:
        print(f"✅ VALIDATION PASSED - All {total_tests} intent classification tests successful")
        print("   - Instructional queries classified correctly")
        print("   - Demonstration queries classified correctly")
        print("   - Showcase queries classified correctly")
        print("   - Keyword-only mode working correctly")
        sys.exit(0)
