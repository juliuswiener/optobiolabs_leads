import types

from src.services.organization_linking import OrganizationLinkingService
from src.shared.pydantic_models import OrganizationMatch


def test_extract_organizations_from_affiliations_uses_llm(monkeypatch):
    svc = OrganizationLinkingService()

    # Patch llm_service.extract_organizations_from_text to deterministic result
    fake_llm = types.SimpleNamespace(
        extract_organizations_from_text=lambda text,
        context=None: types.SimpleNamespace(
            organizations=[
                {
                    "name": "Uni",
                    "type": "university",
                    "location": "US",
                    "confidence": 0.8,
                }
            ],
            reasoning="",
        )
    )

    import src.services.organization_linking as mod

    monkeypatch.setattr(mod, "llm_service", fake_llm, raising=True)

    out = svc.extract_organizations_from_affiliations(["Dept X, Uni"])
    assert out and out[0]["name"] == "Uni"


def test_find_or_create_organization_matches_existing(monkeypatch):
    svc = OrganizationLinkingService({"confidenceThreshold": 0.5})

    # Existing orgs in DB
    existing = [{"_id": "abc", "name": "Existing Uni", "name_variations": []}]

    import src.services.organization_linking as mod

    # Patch Mongo accessors
    monkeypatch.setattr(
        mod.mongo_handler,
        "get_organizations_by_filter",
        lambda query: existing,
        raising=True,
    )
    # Patch LLM match to point to index 0
    monkeypatch.setattr(
        mod.llm_service,
        "match_organization_names",
        lambda name, names: OrganizationMatch(
            is_match=True,
            matched_organization_id="0",
            confidence_score=0.9,
            reasoning="",
        ),
        raising=True,
    )
    # Skip name variation DB update
    monkeypatch.setattr(svc, "_add_name_variation", lambda *a, **k: True, raising=True)

    org_id = svc.find_or_create_organization("Existing Uni")
    assert org_id == "abc"
