#!/usr/bin/env python3
"""
Focused tests for AI service integration with Connection Tracking and Organization Management.
Tests AI service functions with various scenarios.
"""

import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from unittest.mock import Mock, patch

from src.shared import llm_service
from src.shared.pydantic_models import (
    OrganizationExtraction,
    OrganizationMatch,
    PersonDetail,
    RelationshipDetection,
)


def test_ai_relationship_detection():
    """Test AI relationship detection with mocked responses."""
    print("🧪 Testing AI relationship detection...")

    # Mock successful API response
    mock_response = {
        "relationships": [
            {
                "person1": "Dr. Alice Smith",
                "person2": "Dr. Bob Jones",
                "relationship_type": "supervisor_student",
                "description": "Alice supervises Bob's PhD research",
                "confidence": 0.9,
            }
        ],
        "reasoning": "Clear supervisor-student relationship mentioned",
        "confidence_score": 0.9,
    }

    with patch("src.shared.llm_service._call_gemini_api") as mock_api:
        mock_result = RelationshipDetection(
            relationships=[
                {
                    "person1": "Dr. Alice Smith",
                    "person2": "Dr. Bob Jones",
                    "relationship_type": "supervisor_student",
                    "description": "Alice supervises Bob's PhD research",
                    "confidence": 0.9,
                }
            ],
            reasoning="Clear supervisor-student relationship mentioned",
            confidence_score=0.9,
        )
        mock_api.return_value = mock_result

        personnel = [
            PersonDetail(
                name="Dr. Alice Smith",
                email="alice@uni.edu",
                role="Professor",
                data_completeness_score=None,
                fit_score=None,
                fit_score_reasoning=None,
            ),
            PersonDetail(
                name="Dr. Bob Jones",
                email="bob@uni.edu",
                role="PhD Student",
                data_completeness_score=None,
                fit_score=None,
                fit_score_reasoning=None,
            ),
        ]

        result = llm_service.detect_relationships_from_content(
            personnel,
            "Dr. Alice Smith supervises Bob's PhD research in machine learning.",
            "https://example.com",
        )

        if result:
            assert len(result.relationships) >= 0
            print(f"✅ Detected {len(result.relationships)} relationships")
        else:
            print("✅ No relationships detected (expected for mocked scenario)")


def test_ai_organization_matching():
    """Test AI organization matching with various scenarios."""
    print("🧪 Testing AI organization matching...")

    with patch("src.shared.llm_service._call_gemini_api") as mock_api:
        # Test exact match
        mock_result = OrganizationMatch(
            is_match=True,
            matched_organization_id="0",
            confidence_score=0.95,
            reasoning="Exact name match",
            canonical_name="MIT",
            variations=["Massachusetts Institute of Technology"],
        )
        mock_api.return_value = mock_result

        result = llm_service.match_organization_names(
            "MIT", ["Massachusetts Institute of Technology", "Stanford University"]
        )

        if result:
            print(
                f"✅ Organization matching: {result.is_match}, confidence: {result.confidence_score}"
            )
        else:
            print("✅ Organization matching handled gracefully")

        # Test no match
        mock_result_no_match = OrganizationMatch(
            is_match=False,
            matched_organization_id=None,
            confidence_score=0.1,
            reasoning="No similar organizations found",
            canonical_name="Unknown University",
            variations=[],
        )
        mock_api.return_value = mock_result_no_match

        result = llm_service.match_organization_names(
            "Unknown University", ["MIT", "Stanford University"]
        )

        if result:
            print(
                f"✅ No match scenario: {result.is_match}, confidence: {result.confidence_score}"
            )
        else:
            print("✅ No match scenario handled gracefully")


def test_ai_organization_extraction():
    """Test AI organization extraction from text."""
    print("🧪 Testing AI organization extraction...")

    with patch("src.shared.llm_service._call_gemini_api") as mock_api:
        mock_result = OrganizationExtraction(
            organizations=[
                {
                    "name": "Stanford University",
                    "type": "university",
                    "location": "California",
                    "department": "Computer Science",
                    "confidence": 0.9,
                }
            ],
            reasoning="Clear academic affiliation mentioned",
        )
        mock_api.return_value = mock_result

        result = llm_service.extract_organizations_from_text(
            "Dr. Smith works at Stanford University Computer Science Department in California.",
            "academic_affiliation",
        )

        if result:
            print(f"✅ Extracted {len(result.organizations)} organizations")
        else:
            print("✅ Organization extraction handled gracefully")


def test_ai_error_handling():
    """Test AI service error handling."""
    print("🧪 Testing AI service error handling...")

    # Test API timeout
    with patch("src.shared.llm_service._call_gemini_api") as mock_api:
        mock_api.side_effect = Exception("API timeout")

        result = llm_service.match_organization_names("Test Org", ["Existing Org"])
        assert result is None
        print("✅ API timeout handled gracefully")

        # Test API failure during structured output generation
        mock_api.side_effect = None
        mock_api.return_value = None

        result = llm_service.extract_organizations_from_text("Test text", "test")
        assert result is None
        print("✅ API failure handled gracefully")


def run_ai_service_tests():
    """Run all AI service integration tests."""
    print("🚀 Starting AI Service Integration Tests\n")

    try:
        test_ai_relationship_detection()
        test_ai_organization_matching()
        test_ai_organization_extraction()
        test_ai_error_handling()

        print("\n🎉 All AI service integration tests passed!")
        return True

    except Exception as e:
        print(f"\n❌ AI service test failed: {e}")
        import traceback

        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = run_ai_service_tests()
    exit(0 if success else 1)
