from fastapi.testclient import TestClient
from src.knowledgehub.api.main import app


client = TestClient(app)
REVIEWER = {"X-Role": "claims_reviewer"}


def test_answerable_question_has_valid_citations():
    r = client.post("/knowledge/query", headers=REVIEWER,
                    json={"question": "Does third-party-only cover damage to the policyholder's own vehicle?"})
    assert r.status_code == 200
    body = r.json()
    assert body["abstained"] is False
    assert len(body["citations"]) > 0
    passed = [c["chunk_id"] for c in body["retrieved_chunks"]]
    for citation in body["citations"]:
        assert citation["chunk_id"] in passed


def test_unanswerable_question_abstains():
    r = client.post("/knowledge/query", headers=REVIEWER,
                    json={"question": "What is Northstar's official towing reimbursement limit for electric vehicles?"})
    assert r.json()["abstained"] is True


def test_missing_question_is_rejected():
    r = client.post("/knowledge/query", headers=REVIEWER, json={})
    assert r.status_code == 422


def test_missing_role_gets_no_chunks():
    r = client.post("/knowledge/query",
                    json={"question": "What is covered under the comprehensive motor policy?"})
    assert r.json()["retrieved_chunks"] == []


def test_follow_up_uses_previous_question_in_search():
    headers = {"X-Role": "claims_reviewer", "X-Session-Id": "api-test-1"}
    client.post("/knowledge/query", headers=headers,
                json={"question": "What is covered under the comprehensive motor policy?"})
    r = client.post("/knowledge/query", headers=headers, json={"question": "What about theft?"})
    assert "comprehensive motor policy" in r.json()["rewritten_query"]