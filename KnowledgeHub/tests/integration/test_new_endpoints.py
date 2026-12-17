import pytest
from fastapi.testclient import TestClient
from src.knowledgehub.api.main import app
from src.knowledgehub.observability import audit
from src.knowledgehub.workflows import nodes

client = TestClient(app)


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(audit, "DB_PATH", tmp_path / "application.db")
    monkeypatch.setattr(nodes, "retrieve", lambda *args: [])


def test_get_claim():
    response = client.get("/claims/CLM-1004")
    assert response.status_code == 200
    assert response.json()["claim_id"] == "CLM-1004"


def test_get_unknown_claim_is_404():
    response = client.get("/claims/CLM-9999")
    assert response.status_code == 404
    assert response.json()["detail"]["error_code"] == "CLAIM_NOT_FOUND"


def test_audit_includes_tool_calls():
    client.post("/claims/CLM-1004/submit-for-review", headers={"X-Role": "claims_officer"})
    body = client.get("/cases/CLM-1004/audit").json()
    assert body["events"] and body["tool_calls"]
    assert body["tool_calls"][0]["tool"] == "get_claim_details"
