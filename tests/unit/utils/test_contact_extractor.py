import pytest
from utils.contact_extractor import extract_contacts_from_researcher_pages


def test_contact_extractor_import():
    """Test that contact extractor can be imported without errors."""
    # This test just verifies the module can be imported
    # Actual functionality requires more complex mocking
    assert extract_contacts_from_researcher_pages is not None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
