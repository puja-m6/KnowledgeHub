from src.knowledgehub.tools.claims import get_claim_details
from src.knowledgehub.tools.policy import lookup_policy_coverage
from src.knowledgehub.tools.estimates import calculate_repair_estimate
from src.knowledgehub.retrieval.retriever import retrieve
from src.knowledgehub.schemas.assessment import AssessmentReport
from src.knowledgehub.reliability.retry import TIMEOUTS, safe_call
from src.knowledgehub.workflows.routing import decide_status


def is_failure(result):
    """A real failure: a transient error that used up its retries, or an exception inside the tool.
    A result the tool returned on purpose (not found, expired policy, invalid input) is a business outcome."""
    return result.get("ok") is False and (result.get("error_category") == "transient" or result.get("error_code") == "TOOL_ERROR")


def failed(error):
    return {"errors": [error], "status": "failed"}


def load_claim(state):
    result = safe_call("get_claim_details", state["claim_id"], get_claim_details, state["claim_id"])
    if is_failure(result):
        return failed(result)
    if not result["ok"]:
        return {"errors": [result], "status": "claim_error"}
    return {"claim": result["claim"], "status": "claim_loaded"}


def check_policy(state):
    c = state["claim"]
    result = safe_call("lookup_policy_coverage", state["claim_id"], lookup_policy_coverage,
                       c["policy_number"], c["incident_date"], c["damage_type"])
    return failed(result) if is_failure(result) else {"policy_result": result}


def retrieve_evidence(state):
    query = f"Evidence required for {state['claim']['damage_type']} claim"
    docs = safe_call("retrieve", state["claim_id"], retrieve, query, "hybrid", 5, None, state["role"],
                     timeout=TIMEOUTS["retrieval"])
    if isinstance(docs, dict):   # safe_call returns a dict only when the call failed
        return failed(docs)
    return {"retrieved_evidence": [{"chunk_id": d.metadata["chunk_id"], "document_id": d.metadata["document_id"]} for d in docs]}


def calculate_estimate(state):
    c = state["claim"]
    result = safe_call("calculate_repair_estimate", state["claim_id"], calculate_repair_estimate,
                       c["damage_type"], c["vehicle_type"], c["severity"])
    return failed(result) if is_failure(result) else {"estimate": result}


def prepare_assessment(state):
    claim, policy = state["claim"], state["policy_result"]
    missing = [m for m in claim["evidence_missing"] if not m.endswith("_if_required")]
    conditional = [m for m in claim["evidence_missing"] if m.endswith("_if_required")]
    report = AssessmentReport(
        claim_id=claim["claim_id"],
        summary=f"{claim['damage_type']} claim, currently {claim['claim_status']}.",
        policy_active=bool(policy.get("policy_active_on_incident_date")),
        coverage_result=policy.get("coverage_result", "needs_review"),
        citations=state["retrieved_evidence"],
        missing_information=missing,
        estimate=state["estimate"],
        preliminary_recommendation=policy.get("coverage_result", "needs_review"),
        uncertainty=["Preliminary only; a human reviewer decides."] + [f"Conditional evidence: {m}" for m in conditional],
    )
    return {"missing_information": missing, "preliminary_report": report.model_dump()}


def route_assessment(state):
    status = decide_status(state)
    return {"status": status, "preliminary_report": {**state["preliminary_report"], "status": status}}
