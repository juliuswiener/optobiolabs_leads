"""
Test suite for the refactored LLM service with structured output.

This module tests the updated LLM service functions that use Gemini's
response_schema parameter for structured output, eliminating manual JSON cleaning.
"""

from unittest.mock import MagicMock, Mock, patch

import pytest
from google import genai

from src.shared import llm_service
from src.shared.pydantic_models import (
    ArticleEvaluation,
    LabWebsiteIdentification,
    OrganizationExtraction,
    OrganizationMatch,
    PersonDetail,
    PersonnelExtractionResult,
    ProfileLinkVerification,
    RelationshipDetection,
    StructuredAffiliation,
)


class TestCallGeminiAPI:
    """Test the core _call_gemini_api function with response_schema."""

    @patch("src.shared.llm_service.client")
    def test_call_gemini_api_success(self, mock_client):
        """Test successful API call with structured output."""
        # Mock the response with parsed Pydantic model
        mock_response = Mock()
        mock_parsed_result = StructuredAffiliation(
            institution_name="Test University",
            department="Computer Science",
            city="Boston",
            state=None,
            country="USA",
            postal_code=None,
            contact_email=None,
            raw_text="Test University, Computer Science, Boston, USA",
            confidence_score=0.9,
            extraction_method="gemini_ai",
            is_current=True,
        )
        mock_response.parsed = mock_parsed_result

        mock_client.models.generate_content.return_value = mock_response

        result = llm_service._call_gemini_api(
            "gemini-1.5-flash-latest", "Test prompt", StructuredAffiliation
        )

        assert result == mock_parsed_result
        assert isinstance(result, StructuredAffiliation)
        assert result.institution_name == "Test University"

        # Verify API call structure
        mock_client.models.generate_content.assert_called_once_with(
            model="gemini-1.5-flash-latest",
            contents="Test prompt",
            config={
                "response_mime_type": "application/json",
                "response_schema": StructuredAffiliation,
            },
        )

    @patch("src.shared.llm_service.client")
    def test_call_gemini_api_no_client(self, mock_client):
        """Test API call when client is not initialized."""
        # Mock client as None
        with patch("src.shared.llm_service.client", None):
            result = llm_service._call_gemini_api(
                "gemini-1.5-flash-latest", "Test prompt", StructuredAffiliation
            )

            assert result is None

    @patch("src.shared.llm_service.client")
    def test_call_gemini_api_exception(self, mock_client):
        """Test API call exception handling."""
        mock_client.models.generate_content.side_effect = Exception("API Error")

        with pytest.raises(Exception, match="API Error"):
            llm_service._call_gemini_api(
                "gemini-1.5-flash-latest", "Test prompt", StructuredAffiliation
            )


class TestIdentifyLabWebsite:
    """Test identify_lab_website function."""

    @patch("src.shared.llm_service._call_gemini_api")
    def test_identify_lab_website_success(self, mock_api):
        """Test successful lab website identification."""
        mock_result = LabWebsiteIdentification(
            is_lab_website=True,
            reasoning="Contains research lab information and faculty listings",
        )
        mock_api.return_value = mock_result

        result = llm_service.identify_lab_website(
            "https://example-lab.edu",
            "Research Lab - Example University",
            "Our lab focuses on computational biology research",
        )

        assert result == mock_result
        assert result is not None
        assert result.is_lab_website is True
        assert (
            result.reasoning == "Contains research lab information and faculty listings"
        )
        mock_api.assert_called_once()

    @patch("src.shared.llm_service.client", None)
    def test_identify_lab_website_no_client(self):
        """Test function when client is not available."""
        result = llm_service.identify_lab_website(
            "https://example.com", "Test Title", "Test snippet"
        )

        assert result is None

    @patch("src.shared.llm_service._call_gemini_api")
    def test_identify_lab_website_api_exception(self, mock_api):
        """Test handling of API exceptions."""
        mock_api.side_effect = Exception("API timeout")

        result = llm_service.identify_lab_website(
            "https://example.com", "Test Title", "Test snippet"
        )

        assert result is None


class TestExtractPersonnelFromWebpage:
    """Test extract_personnel_from_webpage function."""

    @patch("src.shared.llm_service._call_gemini_api")
    def test_extract_personnel_success(self, mock_api):
        """Test successful personnel extraction."""
        mock_personnel = PersonDetail(
            name="Dr. Alice Smith",
            role="Principal Investigator",
            email="alice@university.edu",
            research_fields=["machine learning", "bioinformatics"],
            data_completeness_score=None,
            fit_score=None,
            fit_score_reasoning=None,
        )
        mock_result = PersonnelExtractionResult(personnel=[mock_personnel])
        mock_api.return_value = mock_result

        result = llm_service.extract_personnel_from_webpage(
            "# Research Lab\n\nDr. Alice Smith is the PI.",
            ["alice@university.edu"],
            "Dr. Alice Smith",
        )

        assert result == mock_result
        assert len(result.personnel) == 1
        assert result.personnel[0].name == "Dr. Alice Smith"
        assert result.personnel[0].role == "Principal Investigator"

    @patch("src.shared.llm_service.client", None)
    def test_extract_personnel_no_client(self):
        """Test function when client is not available."""
        result = llm_service.extract_personnel_from_webpage(
            "Test content", ["test@example.com"]
        )

        assert result is None


class TestEvaluateArticleRelevance:
    """Test evaluate_article_relevance function."""

    @patch("src.shared.llm_service._call_gemini_api")
    def test_evaluate_article_relevance_success(self, mock_api):
        """Test successful article evaluation."""
        mock_result = ArticleEvaluation(
            score=4,
            reasoning="The article discusses optogenetics applications in neuroscience research",
        )
        mock_api.return_value = mock_result

        result = llm_service.evaluate_article_relevance(
            "Optogenetics Applications in Neural Circuits",
            "This study explores how optogenetics can be used to control neural activity",
            "optogenetics",
        )

        assert result == mock_result
        assert result is not None
        assert result.score == 4
        assert "optogenetics" in result.reasoning

    @patch("src.shared.llm_service.client", None)
    def test_evaluate_article_relevance_no_client(self):
        """Test function when client is not available."""
        result = llm_service.evaluate_article_relevance(
            "Test Title", "Test Abstract", "test topic"
        )

        assert result is None


class TestVerifyAcademicProfileLink:
    """Test verify_academic_profile_link function."""

    @patch("src.shared.llm_service._call_gemini_api")
    def test_verify_profile_link_success(self, mock_api):
        """Test successful profile link verification."""
        mock_result = ProfileLinkVerification(
            is_academic_profile=True,
            confidence_score=0.9,
            reasoning="URL points to university faculty page with research information",
        )
        mock_api.return_value = mock_result

        result = llm_service.verify_academic_profile_link(
            "https://university.edu/faculty/alice-smith",
            "Dr. Alice Smith",
            "Faculty member specializing in computational biology",
        )

        assert result == mock_result
        assert result.is_academic_profile is True
        assert result.confidence_score == 0.9

    @patch("src.shared.llm_service.client", None)
    def test_verify_profile_link_no_client(self):
        """Test function when client is not available."""
        result = llm_service.verify_academic_profile_link(
            "https://example.com", "Test Link", "Test context"
        )

        assert result is None


class TestDetectRelationshipsFromContent:
    """Test detect_relationships_from_content function."""

    @patch("src.shared.llm_service._call_gemini_api")
    def test_detect_relationships_success(self, mock_api):
        """Test successful relationship detection."""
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
            reasoning="Clear supervisor-student relationship mentioned in text",
            confidence_score=0.9,
        )
        mock_api.return_value = mock_result

        personnel_list = [Mock(name="Dr. Alice Smith"), Mock(name="Dr. Bob Jones")]

        result = llm_service.detect_relationships_from_content(
            personnel_list,
            "Dr. Alice Smith supervises Bob's PhD research in the lab.",
            "https://lab.university.edu",
        )

        assert result == mock_result
        assert len(result.relationships) == 1
        assert result.relationships[0]["person1"] == "Dr. Alice Smith"

    def test_detect_relationships_feature_disabled(self):
        """Test function when feature flag is disabled."""
        with patch(
            "src.shared.llm_service.config.app.feature_flags.relationship_detection_enabled",
            False,
        ):
            result = llm_service.detect_relationships_from_content(
                [Mock(name="Test")], "Test content", "https://test.com"
            )

            assert result is None

    def test_detect_relationships_insufficient_personnel(self):
        """Test function with insufficient personnel."""
        result = llm_service.detect_relationships_from_content(
            [Mock(name="Single Person")],  # Only one person
            "Test content",
            "https://test.com",
        )

        assert result is None


class TestMatchOrganizationNames:
    """Test match_organization_names function."""

    @patch("src.shared.llm_service._call_gemini_api")
    def test_match_organization_names_success(self, mock_api):
        """Test successful organization name matching."""
        mock_result = OrganizationMatch(
            is_match=True,
            matched_organization_id="org_123",
            confidence_score=0.9,
            reasoning="MIT is commonly used abbreviation for Massachusetts Institute of Technology",
            canonical_name="Massachusetts Institute of Technology",
            variations=["MIT", "Mass Tech"],
        )
        mock_api.return_value = mock_result

        result = llm_service.match_organization_names(
            "MIT", ["Massachusetts Institute of Technology", "Stanford University"]
        )

        assert result == mock_result
        assert result is not None
        assert result.is_match is True
        assert result.confidence_score == 0.9

    def test_match_organization_names_feature_disabled(self):
        """Test function when feature flag is disabled."""
        with patch(
            "src.shared.llm_service.config.app.feature_flags.organization_linking_enabled",
            False,
        ):
            result = llm_service.match_organization_names("Test Org", ["Existing Org"])

            assert result is None

    def test_match_organization_names_empty_input(self):
        """Test function with empty organization name."""
        result = llm_service.match_organization_names("", ["Existing Org"])

        assert result is not None
        assert result.is_match is False
        assert result.confidence_score == 0.0
        assert "Empty organization name provided" in result.reasoning

    def test_match_organization_names_no_existing_orgs(self):
        """Test function with no existing organizations."""
        result = llm_service.match_organization_names("New Org", [])

        assert result is not None
        assert result.is_match is False
        assert result.confidence_score == 0.0
        assert "No existing organizations to match against" in result.reasoning


class TestExtractOrganizationsFromText:
    """Test extract_organizations_from_text function."""

    @patch("src.shared.llm_service._call_gemini_api")
    def test_extract_organizations_success(self, mock_api):
        """Test successful organization extraction."""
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
            reasoning="Clear mention of Stanford University with department information",
        )
        mock_api.return_value = mock_result

        result = llm_service.extract_organizations_from_text(
            "Dr. Smith works at Stanford University Computer Science Department.",
            "academic_affiliation",
        )

        assert result == mock_result
        assert len(result.organizations) == 1
        assert result.organizations[0]["name"] == "Stanford University"

    def test_extract_organizations_feature_disabled(self):
        """Test function when feature flag is disabled."""
        with patch(
            "src.shared.llm_service.config.app.feature_flags.organization_extraction_enabled",
            False,
        ):
            result = llm_service.extract_organizations_from_text(
                "Test text", "test_context"
            )

            assert result is None


class TestSplitAffiliationIntoComponents:
    """Test split_affiliation_into_components function."""

    @patch("src.shared.llm_service._call_gemini_api")
    def test_split_affiliation_success(self, mock_api):
        """Test successful affiliation splitting."""
        mock_result = StructuredAffiliation(
            institution_name="MIT",
            department="Computer Science and Artificial Intelligence Laboratory",
            city="Cambridge",
            state="Massachusetts",
            country="United States",
            postal_code="02139",
            contact_email=None,
            raw_text="MIT, Computer Science and Artificial Intelligence Laboratory, Cambridge, MA 02139, USA",
            confidence_score=0.95,
            extraction_method="gemini_ai",
            is_current=True,
        )
        mock_api.return_value = mock_result

        result = llm_service.split_affiliation_into_components(
            "MIT, Computer Science and Artificial Intelligence Laboratory, Cambridge, MA 02139, USA"
        )

        assert result == mock_result
        assert result is not None
        assert result.institution_name == "MIT"
        assert (
            result.department
            == "Computer Science and Artificial Intelligence Laboratory"
        )
        assert result.confidence_score == 0.95

    @patch("src.shared.llm_service.client", None)
    def test_split_affiliation_no_client(self):
        """Test function when client is not available."""
        result = llm_service.split_affiliation_into_components(
            "Test affiliation string"
        )

        assert result is None

    def test_split_affiliation_empty_string(self):
        """Test function with empty affiliation string."""
        result = llm_service.split_affiliation_into_components("")
        assert result is None

        result = llm_service.split_affiliation_into_components("   ")
        assert result is None

    @patch("src.shared.llm_service._call_gemini_api")
    def test_split_affiliation_api_exception(self, mock_api):
        """Test handling of API exceptions."""
        mock_api.side_effect = Exception("API error")

        result = llm_service.split_affiliation_into_components("Test affiliation")

        assert result is None


class TestLLMServiceConfiguration:
    """Test LLM service configuration and initialization."""

    def test_client_initialization_success(self):
        """Test successful client initialization."""
        with patch("src.shared.llm_service.config.env.google_api_key", "test_key"):
            with patch("genai.Client") as mock_client_class:
                # Reimport to trigger initialization
                import importlib

                importlib.reload(llm_service)

                mock_client_class.assert_called_with(api_key="test_key")

    def test_client_initialization_no_key(self):
        """Test client initialization without API key."""
        with patch("src.shared.llm_service.config.env.google_api_key", None):
            # Reimport to trigger initialization
            import importlib

            importlib.reload(llm_service)

            # Client should be None
            assert llm_service.client is None

    def test_client_initialization_exception(self):
        """Test client initialization with exception."""
        with patch("src.shared.llm_service.config.env.google_api_key", "test_key"):
            with patch("genai.Client", side_effect=Exception("Config error")):
                # Reimport to trigger initialization
                import importlib

                importlib.reload(llm_service)

                # Client should be None after exception
                assert llm_service.client is None


class TestRetryDecorator:
    """Test the gemini_retry_decorator functionality."""

    @patch("src.shared.llm_service._call_gemini_api")
    def test_retry_on_api_failure(self, mock_api):
        """Test that retry decorator works for transient failures."""
        # First call fails, second succeeds
        mock_result = StructuredAffiliation(
            institution_name="Test University",
            department=None,
            city=None,
            state=None,
            country=None,
            postal_code=None,
            contact_email=None,
            raw_text="Test University",
            confidence_score=0.9,
            extraction_method="gemini_ai",
            is_current=True,
        )
        mock_api.side_effect = [Exception("Temporary error"), mock_result]

        # The function should retry and succeed
        result = llm_service.split_affiliation_into_components("Test University")

        assert result == mock_result
        assert mock_api.call_count == 2

    @patch("src.shared.llm_service._call_gemini_api")
    def test_retry_exhausted(self, mock_api):
        """Test behavior when retry attempts are exhausted."""
        mock_api.side_effect = Exception("Persistent error")

        result = llm_service.split_affiliation_into_components("Test University")

        # Should return None after exhausting retries
        assert result is None
        # Should have tried multiple times based on retry configuration
        assert mock_api.call_count > 1
