import pytest
from fastapi.testclient import TestClient
from langgraph.errors import GraphRecursionError
from src.knowledgehub.api.main import app
from src.knowledgehub.tools.claims import get_claim_details
from src.knowledgehub.workflows import nodes
from src.knowledgehub.workflows.claim_graph import run_assessment
from src.knowledgehub.workflows.routing import decide_status, route_after_load

client = TestClient(app)
ALL_NODES = ["load_claim", "check_policy", "retrieve_evidence", "calculate_estimate",
             "prepare_assessment", "route_assessment"]


@pytest.fixture(autouse=True)
def no_retrieval(monkeypatch):
    monkeypatch.setattr(nodes, "retrieve", lambda *args: [])


def run(claim_id):
    return run_assessment(claim_id, "claims_officer")[0]


def test_known_claim_runs_all_nodes():
    state = run("CLM-1004")
    assert [t["node"] for t in state["trace"]] == ALL_NODES
    assert state["status"] == "ready_for_human_review"
    assert state["estimate"]["total"] == 29500


def test_unknown_claim_exits_early():
    state = run("CLM-9999")
    assert [t["node"] for t in state["trace"]] == ["load_claim"]
    assert state["status"] == "claim_error"


def test_expired_policy_needs_review():
    assert run("CLM-1005")["status"] == "needs_review"


def test_missing_evidence_needs_information():
    state = run("CLM-1003")
    assert state["status"] == "needs_information"
    assert state["missing_information"] == ["close_up_damage_photos"]


def test_claim_facts_are_not_overwritten():
    assert run("CLM-1004")["claim"] == get_claim_details("CLM-1004")["claim"]


def test_step_limit_stops_the_graph():
    with pytest.raises(GraphRecursionError):
        run_assessment("CLM-1004", "claims_officer", max_steps=2)


def test_routing_rules():
    inactive = {"policy_result": {"policy_active_on_incident_date": False}, "missing_information": []}
    missing = {"policy_result": {"policy_active_on_incident_date": True}, "missing_information": ["x"]}
    assert decide_status(inactive) == "needs_review"
    assert decide_status(missing) == "needs_information"
    assert route_after_load({"status": "claim_error"}) == "stop"


def test_endpoint_known_and_unknown_claim():
    ok = client.post("/claims/CLM-1004/preliminary-assessment", headers={"X-Role": "claims_officer"})
    assert ok.status_code == 200
    assert ok.json()["status"] == "ready_for_human_review"
    assert client.post("/claims/CLM-9999/preliminary-assessment").status_code == 404