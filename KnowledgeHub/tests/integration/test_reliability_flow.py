from concurrent.futures import ThreadPoolExecutor
import pytest
from fastapi.testclient import TestClient
from src.knowledgehub.api.main import app
from src.knowledgehub.observability import audit
from src.knowledgehub.reliability import retry
from src.knowledgehub.tools import claims as claim_tools
from src.knowledgehub.workflows import nodes

client = TestClient(app)


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(audit, "DB_PATH", tmp_path / "application.db")
    monkeypatch.setattr(retry, "BACKOFF", (0, 0))
    monkeypatch.setattr(nodes, "retrieve", lambda *args: [])   # same as test_claim_graph: no embedding calls


def flaky(failures):
    """Wraps the real claim lookup so that the first `failures` calls time out."""
    calls = {"n": 0}

    def wrapper(claim_id):
        calls["n"] += 1
        if calls["n"] <= failures:
            raise TimeoutError("lookup timed out")
        return claim_tools.get_claim_details(claim_id)
    wrapper.calls = calls
    return wrapper


def count(table, where="1=1", params=()):
    return audit.run(f"SELECT COUNT(*) AS n FROM {table} WHERE {where}", params)[0]["n"]


def submit(claim_id, key=None):
    headers = {"Idempotency-Key": key} if key else {}
    return client.post(f"/claims/{claim_id}/submit-for-review", headers=headers)


def test_transient_timeout_then_success(monkeypatch):
    lookup = flaky(1)
    monkeypatch.setattr(nodes, "get_claim_details", lookup)
    response = submit("CLM-1004")
    assert response.status_code == 200 and response.json()["status"] == "awaiting_human_review"
    assert lookup.calls["n"] == 2
    log = audit.get_tool_calls("CLM-1004")
    assert [(r["tool"], r["attempt"], r["outcome"]) for r in log[:2]] == [
        ("get_claim_details", 1, "retrying"), ("get_claim_details", 2, "success")]


def test_retries_exhausted_is_failed_not_completed(monkeypatch):
    lookup = flaky(99)
    monkeypatch.setattr(nodes, "get_claim_details", lookup)
    response = submit("CLM-1004")
    assert response.status_code == 503
    detail = response.json()["detail"]
    assert detail["status"] == "failed" and detail["attempts"] == 3
    assert "Traceback" not in response.text and "timed out" not in response.text
    assert lookup.calls["n"] == 3
    assert count("reviews") == 0 and audit.get_events("CLM-1004") == []   # nothing stored, nothing audited


def test_preliminary_assessment_failure_is_not_a_success(monkeypatch):
    monkeypatch.setattr(nodes, "get_claim_details", flaky(99))
    response = client.post("/claims/CLM-1004/preliminary-assessment")
    assert response.status_code == 503 and response.json()["detail"]["status"] == "failed"


def test_invalid_claim_id_is_not_retried():
    response = submit("CLM-9999")
    assert response.status_code == 404
    assert [(r["attempt"], r["outcome"]) for r in audit.get_tool_calls("CLM-9999")] == [(1, "failed")]


def test_later_step_failure_stops_the_graph(monkeypatch):
    def broken(*args):
        raise ConnectionError("embedding service down")
    monkeypatch.setattr(nodes, "retrieve", broken)
    response = submit("CLM-1004")
    assert response.status_code == 503 and count("reviews") == 0
    assert "embedding service down" not in response.text
    assert [r["tool"] for r in audit.get_tool_calls("CLM-1004")][-3:] == ["retrieve"] * 3


def test_unexpected_tool_exception_is_a_failure_not_a_business_result(monkeypatch):
    def broken(*args):
        raise KeyError("secret-internal-detail")
    monkeypatch.setattr(nodes, "lookup_policy_coverage", broken)
    response = submit("CLM-1004")
    assert response.status_code == 500 and count("reviews") == 0
    assert "secret-internal-detail" not in response.text
    assert len(audit.get_tool_calls("CLM-1004")) == 2   # claim lookup + one policy attempt, no retry


def test_same_request_twice_stores_one_review():
    first = submit("CLM-1003", key="key-1").json()
    second = submit("CLM-1003", key="key-1").json()
    assert first["replayed"] is False and second["replayed"] is True
    assert second["review_id"] == first["review_id"]
    assert count("reviews", "case_id = ?", ("CLM-1003",)) == 1
    assert count("audit", "event = 'review_requested'") == 1


def test_same_key_for_a_different_claim_is_rejected():
    submit("CLM-1003", key="key-2")
    assert submit("CLM-1004", key="key-2").status_code == 409 and count("reviews") == 1


def test_without_a_key_each_request_is_new():
    submit("CLM-1003")
    submit("CLM-1003")
    assert count("reviews") == 2


def test_key_still_in_progress_creates_nothing():
    assert audit.reserve_idempotency("key-3", "CLM-1003")   # another request owns the key and has not finished
    assert submit("CLM-1003", key="key-3").status_code == 409
    assert count("reviews") == 0


def test_failed_request_releases_the_key(monkeypatch):
    monkeypatch.setattr(nodes, "get_claim_details", flaky(3))   # the first request uses all 3 attempts, the second succeeds
    assert submit("CLM-1004", key="key-4").status_code == 503
    assert count("reviews") == 0
    retry_response = submit("CLM-1004", key="key-4")
    assert retry_response.status_code == 200 and retry_response.json()["replayed"] is False
    assert count("reviews") == 1


def test_two_simultaneous_requests_store_one_review():
    with ThreadPoolExecutor(2) as pool:
        responses = list(pool.map(lambda _: submit("CLM-1003", key="key-5"), range(2)))
    assert count("reviews", "case_id = ?", ("CLM-1003",)) == 1
    assert {r.status_code for r in responses} <= {200, 409} and 200 in {r.status_code for r in responses}
