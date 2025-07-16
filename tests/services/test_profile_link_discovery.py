"""
Comprehensive Unit Tests for Profile Link Discovery Feature

This test suite validates the individual functions of the Profile Link Discovery feature:
1. ProfileLinkVerification Pydantic model
2. extract_academic_profile_links() function
3. verify_academic_profile_link() function (with mocked LLM calls)
4. store_discovered_profile_candidates() function (with mocked MongoDB)

Tests include success scenarios, failure scenarios, edge cases, and error handling.
"""

import json
import time
import unittest
from typing import Any, Dict, List, Optional
from unittest.mock import MagicMock, Mock, call, patch

from bson import ObjectId
from pydantic import ValidationError

from src.shared import config
from src.shared.llm_service import verify_academic_profile_link
from src.shared.mongo_handler import store_discovered_profile_candidates

# Import the modules under test
from src.shared.pydantic_models import ProfileLinkVerification
from src.utils.web_utils import (
    _calculate_link_score,
    _extract_link_context,
    _rank_and_filter_links,
    _should_exclude_url,
    extract_academic_profile_links,
)


class TestProfileLinkVerificationModel(unittest.TestCase):
    """Test the ProfileLinkVerification Pydantic model."""

    def test_valid_profile_verification_data(self):
        """Test creating ProfileLinkVerification with valid data."""
        valid_data = {
            "is_academic_profile": True,
            "confidence_score": 0.85,
            "reasoning": "Faculty member page with academic credentials",
        }

        verification = ProfileLinkVerification(**valid_data)

        self.assertTrue(verification.is_academic_profile)
        self.assertEqual(verification.confidence_score, 0.85)
        self.assertEqual(
            verification.reasoning, "Faculty member page with academic credentials"
        )

    def test_model_validation_confidence_score_bounds(self):
        """Test that confidence score accepts valid float values."""
        # Test boundary values
        valid_cases = [
            {"is_academic_profile": True, "confidence_score": 0.0, "reasoning": "Test"},
            {"is_academic_profile": True, "confidence_score": 1.0, "reasoning": "Test"},
            {
                "is_academic_profile": False,
                "confidence_score": 0.5,
                "reasoning": "Test",
            },
        ]

        for case in valid_cases:
            verification = ProfileLinkVerification(**case)
            self.assertEqual(verification.confidence_score, case["confidence_score"])

    def test_model_validation_missing_required_fields(self):
        """Test that missing required fields raise validation errors."""
        # Test case: create incomplete data and expect ValidationError
        with self.assertRaises(ValidationError):
            # This should fail validation due to missing required fields
            incomplete_data = {"is_academic_profile": True, "confidence_score": 0.8}
            ProfileLinkVerification(**incomplete_data)

        with self.assertRaises(ValidationError):
            # This should fail validation due to missing required fields
            incomplete_data2 = {"confidence_score": 0.8, "reasoning": "Test"}
            ProfileLinkVerification(**incomplete_data2)

    def test_model_validation_wrong_types(self):
        """Test that wrong data types raise validation errors."""
        # Test with obviously invalid boolean value
        with self.assertRaises(ValidationError):
            wrong_type_data = {
                "is_academic_profile": "invalid_boolean",  # Cannot be converted to boolean
                "confidence_score": 0.8,
                "reasoning": "Test",
            }
            ProfileLinkVerification(**wrong_type_data)

        # Test with obviously invalid float value
        with self.assertRaises(ValidationError):
            wrong_type_data2 = {
                "is_academic_profile": True,
                "confidence_score": "not_a_number",  # Cannot be converted to float
                "reasoning": "Test",
            }
            ProfileLinkVerification(**wrong_type_data2)


class TestExtractAcademicProfileLinks(unittest.TestCase):
    """Test the extract_academic_profile_links() function and its helpers."""

    @classmethod
    def setUpClass(cls):
        """Set up test data for all tests."""
        cls.base_url = "https://university.edu/lab"

        # Sample HTML with various types of links
        cls.sample_html = """
        <html>
        <body>
            <div class="faculty-section">
                <h2>Faculty Members</h2>
                <p>Our research group includes several faculty members:</p>
                <a href="/faculty/dr-smith">Dr. John Smith</a> - Professor of Biology
                <a href="https://university.edu/people/jane-doe">Jane Doe</a> - Associate Professor
                <a href="../staff/bob-wilson.html">Bob Wilson</a> - Research Scientist
            </div>
            <div class="navigation">
                <a href="/home">Home</a>
                <a href="/contact">Contact</a>
                <a href="mailto:info@university.edu">Email Us</a>
            </div>
            <div class="external-links">
                <a href="https://twitter.com/university">Twitter</a>
                <a href="https://linkedin.com/university">LinkedIn</a>
                <a href="https://github.com/university">GitHub</a>
            </div>
            <div class="resources">
                <a href="/publications.pdf">Publications</a>
                <a href="/data.xlsx">Research Data</a>
                <a href="javascript:void(0)">Dynamic Link</a>
            </div>
        </body>
        </html>
        """

        # Empty HTML for edge case testing
        cls.empty_html = "<html><body></body></html>"

        # Malformed HTML for error testing
        cls.malformed_html = "<html><body><a href='/broken'>Broken<"

    def test_extract_academic_profile_links_success(self):
        """Test successful extraction of academic profile links."""
        result = extract_academic_profile_links(self.sample_html, self.base_url)

        # Should return a list of dictionaries
        self.assertIsInstance(result, list)

        # Should have filtered out non-academic links
        urls = [link["url"] for link in result]

        # Should include academic-looking links
        self.assertTrue(any("dr-smith" in url for url in urls))
        self.assertTrue(any("jane-doe" in url for url in urls))
        self.assertTrue(any("bob-wilson" in url for url in urls))

        # Should exclude social media and other non-academic links
        self.assertFalse(any("twitter.com" in url for url in urls))
        self.assertFalse(any("linkedin.com" in url for url in urls))
        self.assertFalse(any("github.com" in url for url in urls))

        # Should exclude file downloads
        self.assertFalse(any(".pdf" in url for url in urls))
        self.assertFalse(any(".xlsx" in url for url in urls))

        # Check structure of returned links
        for link in result:
            self.assertIn("url", link)
            self.assertIn("text", link)
            self.assertIn("context", link)
            self.assertIsInstance(link["url"], str)
            self.assertIsInstance(link["text"], str)
            self.assertIsInstance(link["context"], str)

    def test_extract_academic_profile_links_empty_html(self):
        """Test extraction with empty HTML content."""
        result = extract_academic_profile_links(self.empty_html, self.base_url)
        self.assertEqual(result, [])

        # Test with empty string
        result = extract_academic_profile_links("", self.base_url)
        self.assertEqual(result, [])

    def test_extract_academic_profile_links_malformed_html(self):
        """Test extraction with malformed HTML."""
        # Should not crash, should return empty list or handle gracefully
        result = extract_academic_profile_links(self.malformed_html, self.base_url)
        self.assertIsInstance(result, list)  # Should still return a list

    def test_extract_academic_profile_links_limit(self):
        """Test that extraction limits results to maximum number."""
        # Create HTML with many links
        many_links_html = "<html><body>"
        for i in range(20):
            many_links_html += f'<a href="/person{i}">Person {i}</a>'
        many_links_html += "</body></html>"

        result = extract_academic_profile_links(many_links_html, self.base_url)

        # Should be limited to 10 links as per the function
        self.assertLessEqual(len(result), 10)

    def test_should_exclude_url_function(self):
        """Test the _should_exclude_url helper function."""
        # Should exclude social media
        self.assertTrue(_should_exclude_url("https://twitter.com/user"))
        self.assertTrue(_should_exclude_url("https://linkedin.com/in/user"))
        self.assertTrue(_should_exclude_url("https://facebook.com/user"))

        # Should exclude file downloads
        self.assertTrue(_should_exclude_url("https://university.edu/file.pdf"))
        self.assertTrue(_should_exclude_url("https://university.edu/data.xlsx"))
        self.assertTrue(_should_exclude_url("https://university.edu/image.jpg"))

        # Should exclude non-http protocols
        self.assertTrue(_should_exclude_url("mailto:test@example.com"))
        self.assertTrue(_should_exclude_url("javascript:void(0)"))
        self.assertTrue(_should_exclude_url("tel:+1234567890"))

        # Should exclude common non-profile paths
        self.assertTrue(_should_exclude_url("https://university.edu/contact"))
        self.assertTrue(_should_exclude_url("https://university.edu/about"))
        self.assertTrue(_should_exclude_url("https://university.edu/news"))

        # Should NOT exclude academic-looking URLs
        self.assertFalse(_should_exclude_url("https://university.edu/faculty/dr-smith"))
        self.assertFalse(
            _should_exclude_url("https://university.edu/people/researcher")
        )
        self.assertFalse(_should_exclude_url("https://lab.university.edu/members"))

    def test_extract_link_context_function(self):
        """Test the _extract_link_context helper function."""
        from bs4 import BeautifulSoup

        html = """<p>Our research team includes <a href="/dr-smith">Dr. John Smith</a>,
                  a professor of molecular biology with 15 years of experience.</p>"""
        soup = BeautifulSoup(html, "html.parser")
        a_tag = soup.find("a")

        if a_tag:
            context = _extract_link_context(a_tag, 50)

            self.assertIn("Dr. John Smith", context)
            self.assertIn("research team", context)
            self.assertIn("professor", context)

    def test_calculate_link_score_function(self):
        """Test the _calculate_link_score helper function."""
        # High-scoring academic link
        academic_link = {
            "url": "https://university.edu/faculty/dr-smith",
            "text": "Dr. Smith - Professor",
            "context": "Faculty member in the biology department",
        }
        score = _calculate_link_score(academic_link)
        self.assertGreater(score, 0.5)  # Should have high score

        # Low-scoring navigation link
        nav_link = {
            "url": "https://university.edu/home",
            "text": "Home",
            "context": "Navigate back to homepage",
        }
        score = _calculate_link_score(nav_link)
        self.assertLess(score, 0.3)  # Should have low score

        # Link with .edu domain should get bonus
        edu_link = {
            "url": "https://university.edu/researcher",
            "text": "Researcher Profile",
            "context": "Academic researcher page",
        }
        score = _calculate_link_score(edu_link)
        self.assertGreater(score, 0)


class TestVerifyAcademicProfileLink(unittest.TestCase):
    """Test the verify_academic_profile_link() function with mocked LLM calls."""

    def setUp(self):
        """Set up test data for each test."""
        self.test_url = "https://university.edu/faculty/dr-smith"
        self.test_link_text = "Dr. John Smith"
        self.test_context = "Faculty member in biology department with PhD from Harvard"

    @patch("src.shared.llm_service._call_gemini_api")
    def test_verify_academic_profile_link_success(self, mock_gemini):
        """Test successful verification of academic profile link."""
        # Mock successful LLM response with Pydantic model instance
        mock_result = ProfileLinkVerification(
            is_academic_profile=True,
            confidence_score=0.9,
            reasoning="Faculty page with academic credentials",
        )
        mock_gemini.return_value = mock_result

        result = verify_academic_profile_link(
            self.test_url, self.test_link_text, self.test_context
        )

        self.assertIsNotNone(result)
        if result:  # Type guard for mypy
            self.assertIsInstance(result, ProfileLinkVerification)
            self.assertTrue(result.is_academic_profile)
            self.assertEqual(result.confidence_score, 0.9)
            self.assertEqual(result.reasoning, "Faculty page with academic credentials")

        # Verify the API was called with correct parameters
        mock_gemini.assert_called_once()
        call_args = mock_gemini.call_args[0]
        self.assertIn(self.test_url, call_args[1])  # URL should be in prompt
        self.assertIn(
            self.test_link_text, call_args[1]
        )  # Link text should be in prompt
        self.assertIn(self.test_context, call_args[1])  # Context should be in prompt

    @patch("src.shared.llm_service._call_gemini_api")
    def test_verify_academic_profile_link_negative_result(self, mock_gemini):
        """Test verification returning negative result."""
        mock_result = ProfileLinkVerification(
            is_academic_profile=False,
            confidence_score=0.2,
            reasoning="Social media profile, not academic",
        )
        mock_gemini.return_value = mock_result

        result = verify_academic_profile_link(
            "https://twitter.com/researcher", "Twitter Profile", "Follow me on Twitter"
        )

        self.assertIsNotNone(result)
        if result:  # Type guard for mypy
            self.assertIsInstance(result, ProfileLinkVerification)
            self.assertFalse(result.is_academic_profile)
            self.assertEqual(result.confidence_score, 0.2)
            self.assertIn("Social media", result.reasoning)

    @patch("src.shared.llm_service._call_gemini_api")
    def test_verify_academic_profile_link_structured_output(self, mock_gemini):
        """Test that structured output works correctly."""
        # Mock response as Pydantic model instance
        mock_result = ProfileLinkVerification(
            is_academic_profile=True,
            confidence_score=0.8,
            reasoning="University faculty page",
        )
        mock_gemini.return_value = mock_result

        result = verify_academic_profile_link(
            self.test_url, self.test_link_text, self.test_context
        )

        self.assertIsNotNone(result)
        if result:  # Type guard for mypy
            self.assertIsInstance(result, ProfileLinkVerification)
            self.assertTrue(result.is_academic_profile)
            self.assertEqual(result.confidence_score, 0.8)

    @patch("src.shared.llm_service._call_gemini_api")
    def test_verify_academic_profile_link_api_failure(self, mock_gemini):
        """Test handling of API failures."""
        mock_gemini.side_effect = Exception("API connection failed")

        result = verify_academic_profile_link(
            self.test_url, self.test_link_text, self.test_context
        )

        self.assertIsNone(result)

    @patch("src.shared.llm_service._call_gemini_api")
    def test_verify_academic_profile_link_api_none_result(self, mock_gemini):
        """Test handling of None response from API."""
        mock_gemini.return_value = None

        result = verify_academic_profile_link(
            self.test_url, self.test_link_text, self.test_context
        )

        self.assertIsNone(result)

    @patch("src.shared.config.config.env.google_api_key", None)
    def test_verify_academic_profile_link_no_api_key(self):
        """Test handling when no API key is configured."""
        result = verify_academic_profile_link(
            self.test_url, self.test_link_text, self.test_context
        )

        self.assertIsNone(result)


class TestStoreDiscoveredProfileCandidates(unittest.TestCase):
    """Test the store_discovered_profile_candidates() function with mocked MongoDB."""

    def setUp(self):
        """Set up test data for each test."""
        self.parent_candidate_id = str(ObjectId())
        self.sample_profile_links = [
            {
                "url": "https://university.edu/faculty/dr-smith",
                "text": "Dr. John Smith",
                "context": "Professor of Biology",
                "confidence_score": 0.9,
                "reasoning": "Faculty member page",
            },
            {
                "url": "https://university.edu/staff/jane-doe",
                "text": "Jane Doe",
                "context": "Research Scientist",
                "confidence_score": 0.8,
                "reasoning": "Staff researcher page",
            },
        ]

    @patch("src.shared.mongo_handler.get_db")
    def test_store_discovered_profile_candidates_success(self, mock_get_db):
        """Test successful storage of profile candidates."""
        # Mock database and collection
        mock_db = MagicMock()
        mock_collection = MagicMock()
        mock_db.__getitem__.return_value = mock_collection
        mock_get_db.return_value = mock_db

        # Mock successful bulk write result
        mock_result = MagicMock()
        mock_result.upserted_count = 2
        mock_collection.bulk_write.return_value = mock_result

        # Call the function
        store_discovered_profile_candidates(
            self.sample_profile_links, self.parent_candidate_id
        )

        # Verify database operations
        mock_get_db.assert_called_once()
        mock_db.__getitem__.assert_called_once_with(config.MONGO_CANDIDATES_COLLECTION)
        mock_collection.bulk_write.assert_called_once()

        # Verify the operations passed to bulk_write
        call_args = mock_collection.bulk_write.call_args[0][
            0
        ]  # First positional argument
        self.assertEqual(len(call_args), 2)  # Should have 2 operations for 2 links

        # Check that operations contain correct data
        for operation in call_args:
            # Each operation should be an UpdateOne with upsert=True
            self.assertTrue(hasattr(operation, "_filter"))
            self.assertTrue(hasattr(operation, "_doc"))

    @patch("src.shared.mongo_handler.get_db")
    def test_store_discovered_profile_candidates_empty_list(self, mock_get_db):
        """Test handling of empty profile links list."""
        store_discovered_profile_candidates([], self.parent_candidate_id)

        # Should not attempt database operations with empty list
        mock_get_db.assert_not_called()

    @patch("src.shared.mongo_handler.get_db")
    def test_store_discovered_profile_candidates_missing_url(self, mock_get_db):
        """Test handling of links without URLs."""
        # Mock database
        mock_db = MagicMock()
        mock_get_db.return_value = mock_db

        # Profile links with missing URLs
        invalid_links = [
            {"text": "Dr. Smith", "context": "Professor"},  # No URL
            {"url": "", "text": "Jane Doe", "context": "Researcher"},  # Empty URL
            {
                "url": "https://valid.edu/person",
                "text": "Valid Person",
                "context": "Valid",
            },  # Valid
        ]

        mock_collection = MagicMock()
        mock_db.__getitem__.return_value = mock_collection
        mock_result = MagicMock()
        mock_result.upserted_count = 1
        mock_collection.bulk_write.return_value = mock_result

        store_discovered_profile_candidates(invalid_links, self.parent_candidate_id)

        # Should only process the valid link
        call_args = mock_collection.bulk_write.call_args[0][0]
        self.assertEqual(len(call_args), 1)  # Only 1 valid operation

    @patch("src.shared.mongo_handler.get_db")
    def test_store_discovered_profile_candidates_database_error(self, mock_get_db):
        """Test handling of database errors."""
        mock_db = MagicMock()
        mock_collection = MagicMock()
        mock_db.__getitem__.return_value = mock_collection
        mock_get_db.return_value = mock_db

        # Mock database error
        from pymongo.errors import PyMongoError

        mock_collection.bulk_write.side_effect = PyMongoError(
            "Database connection failed"
        )

        # Should not raise exception, should handle gracefully
        try:
            store_discovered_profile_candidates(
                self.sample_profile_links, self.parent_candidate_id
            )
        except Exception as e:
            self.fail(
                f"Function should handle database errors gracefully, but raised: {e}"
            )

    @patch("src.shared.mongo_handler.get_db")
    def test_store_discovered_profile_candidates_data_structure(self, mock_get_db):
        """Test that stored data has correct structure."""
        mock_db = MagicMock()
        mock_collection = MagicMock()
        mock_db.__getitem__.return_value = mock_collection
        mock_get_db.return_value = mock_db

        mock_result = MagicMock()
        mock_result.upserted_count = 1
        mock_collection.bulk_write.return_value = mock_result

        store_discovered_profile_candidates(
            [self.sample_profile_links[0]], self.parent_candidate_id
        )

        # Get the operation that was passed to bulk_write
        call_args = mock_collection.bulk_write.call_args[0][0]
        operation = call_args[0]

        # Check the document structure
        doc = operation._doc["$setOnInsert"]

        # Verify required fields are present
        self.assertIn("url", doc)
        self.assertIn("status", doc)
        self.assertIn("discovery_source", doc)
        self.assertIn("parent_candidate_id", doc)
        self.assertIn("profile_verification", doc)
        self.assertIn("link_text", doc)
        self.assertIn("link_context", doc)
        self.assertIn("discovered_at", doc)
        self.assertIn("last_processed_at", doc)

        # Verify field values
        self.assertEqual(doc["url"], self.sample_profile_links[0]["url"])
        self.assertEqual(doc["status"], config.STATUS_CANDIDATE_PENDING_EXTRACTION)
        self.assertEqual(doc["discovery_source"], "profile_link")
        self.assertEqual(doc["link_text"], self.sample_profile_links[0]["text"])

        # Verify profile verification nested structure
        verification = doc["profile_verification"]
        self.assertIn("confidence_score", verification)
        self.assertIn("reasoning", verification)
        self.assertIn("verified_at", verification)


class TestIntegrationScenarios(unittest.TestCase):
    """Test integration scenarios combining multiple functions."""

    @patch("src.shared.llm_service._call_gemini_api")
    @patch("src.shared.mongo_handler.get_db")
    def test_full_profile_discovery_pipeline(self, mock_get_db, mock_gemini):
        """Test the full profile discovery pipeline with realistic data."""
        # Setup
        base_url = "https://university.edu/biology-lab"
        html_content = """
        <html>
        <body>
            <div class="team">
                <h2>Lab Members</h2>
                <a href="/faculty/dr-johnson">Dr. Sarah Johnson</a> - Principal Investigator
                <a href="/postdocs/alex-chen">Alex Chen</a> - Postdoctoral Researcher
            </div>
        </body>
        </html>
        """

        # Mock LLM responses with Pydantic model instances
        mock_responses = [
            ProfileLinkVerification(
                is_academic_profile=True,
                confidence_score=0.9,
                reasoning="Faculty PI page",
            ),
            ProfileLinkVerification(
                is_academic_profile=True,
                confidence_score=0.8,
                reasoning="Postdoc researcher page",
            ),
        ]
        mock_gemini.side_effect = mock_responses

        # Mock database
        mock_db = MagicMock()
        mock_collection = MagicMock()
        mock_db.__getitem__.return_value = mock_collection
        mock_get_db.return_value = mock_db
        mock_result = MagicMock()
        mock_result.upserted_count = 2
        mock_collection.bulk_write.return_value = mock_result

        # Step 1: Extract links
        profile_links = extract_academic_profile_links(html_content, base_url)
        self.assertGreater(len(profile_links), 0)

        # Step 2: Verify links (simulate the verification loop)
        verified_links = []
        for link in profile_links[:2]:  # Limit for testing
            verification = verify_academic_profile_link(
                link["url"], link["text"], link["context"]
            )
            if (
                verification
                and verification.is_academic_profile
                and verification.confidence_score >= 0.7
            ):
                # Create a new dict with verification data
                verified_link: Dict[str, Any] = dict(
                    link
                )  # Copy the original link dict
                verified_link["confidence_score"] = verification.confidence_score
                verified_link["reasoning"] = verification.reasoning
                verified_links.append(verified_link)

        # Should have verified links
        self.assertEqual(len(verified_links), 2)

        # Step 3: Store verified links
        parent_id = str(ObjectId())
        store_discovered_profile_candidates(verified_links, parent_id)

        # Verify storage was called
        mock_collection.bulk_write.assert_called_once()


def run_tests():
    """Run all tests and return results."""
    print("=" * 80)
    print("PROFILE LINK DISCOVERY - UNIT TEST EXECUTION")
    print("=" * 80)

    # Create test suite
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()

    # Add all test classes
    test_classes = [
        TestProfileLinkVerificationModel,
        TestExtractAcademicProfileLinks,
        TestVerifyAcademicProfileLink,
        TestStoreDiscoveredProfileCandidates,
        TestIntegrationScenarios,
    ]

    for test_class in test_classes:
        tests = loader.loadTestsFromTestCase(test_class)
        suite.addTest(tests)

    # Run tests with detailed output
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    # Print summary
    print("\n" + "=" * 80)
    print("TEST EXECUTION SUMMARY")
    print("=" * 80)
    print(f"Total Tests Run: {result.testsRun}")
    print(f"Failures: {len(result.failures)}")
    print(f"Errors: {len(result.errors)}")
    print(
        f"Success Rate: {((result.testsRun - len(result.failures) - len(result.errors)) / result.testsRun * 100):.1f}%"
        if result.testsRun > 0
        else "N/A"
    )

    if result.failures:
        print(f"\nFAILURES ({len(result.failures)}):")
        for test, traceback in result.failures:
            print(
                f"- {test}: {traceback.split('AssertionError: ')[-1].split(chr(10))[0]}"
            )

    if result.errors:
        print(f"\nERRORS ({len(result.errors)}):")
        for test, traceback in result.errors:
            print(f"- {test}: {traceback.split(chr(10))[-2]}")

    print("=" * 80)

    return result


if __name__ == "__main__":
    # Run tests when script is executed directly
    run_tests()
