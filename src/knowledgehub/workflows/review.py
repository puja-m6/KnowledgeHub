import uuid
from langgraph.types import interrupt
from src.knowledgehub.observability import audit
from src.knowledgehub.schemas.review import ReviewDecision

STATUS_AFTER = {
    "approve": "approved_for_next_step",
    "override": "overridden",
    "request_more_information": "open_awaiting_information",
}


def create_review_request(state):
    report = state["preliminary_report"]
    review_id = f"REV-{uuid.uuid4().hex[:8]}"
    rationale = (f"Coverage: {report['coverage_result']}. "
                 f"Missing evidence: {', '.join(report['missing_information']) or 'none'}. "
                 f"Workflow status: {state['status']}.")
    refs = [c["chunk_id"] for c in report["citations"]]
    audit.save_review(review_id, state["claim_id"], state["thread_id"],
                      report["preliminary_recommendation"], rationale, refs)
    audit.add_event(state["claim_id"], "assessment_prepared", "assessment_coordinator",
                    "claim_loaded", state["status"], rationale)
    audit.add_event(state["claim_id"], "review_requested", "system",
                    state["status"], "awaiting_human_review", f"review_id={review_id}")
    return {"review_id": review_id, "status": "awaiting_human_review"}


def human_review(state):
    # Nothing with side effects before interrupt(): this node restarts from the top on resume.
    decision = ReviewDecision(**interrupt({"review_id": state["review_id"], "claim_id": state["claim_id"]}))
    d = decision.model_dump()
    new_status = STATUS_AFTER[decision.decision]
    audit.save_decision(state["review_id"], d)
    audit.add_event(state["claim_id"], f"decision_{decision.decision}", decision.reviewer_id,
                    "awaiting_human_review", new_status,
                    f"reason={decision.reason}; new_recommendation={decision.new_recommendation}; "
                    f"missing_items={decision.missing_items}")
    return {"human_decision": d, "status": new_status}
