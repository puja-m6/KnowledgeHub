import pytest
from fastapi.testclient import TestClient
from src.knowledgehub.api.dependencies import get_context
from src.knowledgehub.api.main import app
from src.knowledgehub.memory.conversation import add_message, get_history
from src.knowledgehub.memory.long_term import delete_preferences, get_preference, save_preference
from src.knowledgehub.observability import audit
from src.knowledgehub.workflows.review_graph import graph

ROLE = "claims_officer"  # use the same role your other claim tests use
client = TestClient(app)


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(audit, "DB_PATH", tmp_path / "application.db")
    app.dependency_overrides[get_context] = lambda: {"role": ROLE}
    yield
    app.dependency_overrides.pop(get_context, None)


def submit(claim_id="CLM-1003", session_id="s1"):
    response = client.post(f"/claims/{claim_id}/submit-for-review", params={"session_id": session_id})
    assert response.status_code == 200
    return response.json()


def decide(review_id, **body):
    return client.post(f"/reviews/{review_id}/decision", json=body)


def paused_at(review_id):
    thread_id = audit.get_review(review_id)["thread_id"]
    return graph.get_state({"configurable": {"thread_id": thread_id}}).next


def events(claim_id):
    return [e["event"] for e in audit.get_events(claim_id)]


def test_graph_pauses_with_specialist_findings():
    body = submit("CLM-1003")
    assert body["status"] == "awaiting_human_review"
    assert paused_at(body["review_id"]) == ("human_review",)
    assert audit.get_decision(body["review_id"]) is None
    assert body["policy_findings"]["citations"] or body["evidence_findings"]["citations"]
    assert body["evidence_findings"]["missing"]
    assert [t["node"] for t in body["trace"]].count("supervisor") == 3


def test_approve_resumes_same_thread_and_keeps_ai_recommendation():
    body = submit("CLM-1004")
    result = decide(body["review_id"], decision="approve", reviewer_id="rev-1")
    assert result.status_code == 200
    assert result.json()["status"] == "approved_for_next_step"
    assert paused_at(body["review_id"]) == ()
    assert audit.get_review(body["review_id"])["ai_recommendation"] == body["ai_recommendation"]
    assert events("CLM-1004") == ["assessment_prepared", "review_requested", "decision_approve"]


def test_override_needs_reason_and_keeps_original():
    body = submit("CLM-1004")
    assert decide(body["review_id"], decision="override", reviewer_id="rev-1",
                  new_recommendation="not_covered").status_code == 422
    assert paused_at(body["review_id"]) == ("human_review",)

    result = decide(body["review_id"], decision="override", reviewer_id="rev-1",
                    reason="Policy exclusion applies", new_recommendation="not_covered")
    assert result.json()["status"] == "overridden"
    assert audit.get_review(body["review_id"])["ai_recommendation"] == body["ai_recommendation"]
    assert audit.get_decision(body["review_id"])["new_recommendation"] == "not_covered"


def test_request_more_information_keeps_case_open():
    body = submit("CLM-1003")
    result = decide(body["review_id"], decision="request_more_information", reviewer_id="rev-2",
                    missing_items=["police_report"])
    assert result.json()["status"] == "open_awaiting_information"
    audit_body = client.get("/cases/CLM-1003/audit").json()
    assert audit_body["current_status"] == "open_awaiting_information"
    assert audit_body["events"][-1]["actor"] == "rev-2"
    assert audit.get_decision(body["review_id"])["missing_items"] == '["police_report"]'


def test_request_more_information_needs_items():
    body = submit("CLM-1003")
    assert decide(body["review_id"], decision="request_more_information", reviewer_id="rev-2").status_code == 422


def test_decision_edge_cases():
    body = submit("CLM-1004")
    assert decide("REV-unknown", decision="approve", reviewer_id="rev-1").status_code == 404
    assert decide(body["review_id"], decision="approve", reviewer_id="rev-1").status_code == 200
    assert decide(body["review_id"], decision="approve", reviewer_id="rev-1").status_code == 409
    assert client.post("/claims/CLM-9999/submit-for-review").status_code == 404
    assert client.get("/cases/CLM-9999/audit").status_code == 404


def test_sessions_are_isolated():
    submit("CLM-1004", session_id="officer-a")
    add_message("officer-b", "user", "Hello from B")
    assert all("CLM-1004" not in m["text"] for m in get_history("officer-b"))
    assert len(get_history("officer-a")) == 1


def test_long_term_preference_is_per_user_and_deletable():
    save_preference("rev-1", "summary_style", "short")
    assert get_preference("rev-1", "summary_style") == "short"
    assert get_preference("rev-2", "summary_style") is None
    delete_preferences("rev-1")
    assert get_preference("rev-1", "summary_style") is None
