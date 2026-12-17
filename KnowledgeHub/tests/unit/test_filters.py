from langchain_core.documents import Document
from src.knowledgehub.retrieval.filters import make_filters, apply_filters

docs = [
    Document(page_content="a", metadata={"access_level": "shared", "source_type": "policy", "department": "motor_claims"}),
    Document(page_content="b", metadata={"access_level": "claims_officer", "source_type": "sop", "department": "motor_claims"}),
    Document(page_content="c", metadata={"access_level": "claims_reviewer", "source_type": "policy", "department": "motor_claims"}),
    Document(page_content="d", metadata={}),  # no access_level
]


def levels(role):
    kept = apply_filters(docs, make_filters(role))
    return [d.page_content for d in kept]


def test_officer_cannot_see_reviewer_content():
    assert levels("claims_officer") == ["a", "b"]


def test_reviewer_sees_all_labelled_content():
    assert levels("claims_reviewer") == ["a", "b", "c"]


def test_missing_or_unknown_role_gets_nothing():
    assert levels("") == []
    assert levels(None) == []
    assert levels("hacker") == []


def test_two_filters_combined():
    kept = apply_filters(docs, make_filters("claims_reviewer", source_type="policy", department="motor_claims"))
    assert [d.page_content for d in kept] == ["a", "c"]
