from fastapi import APIRouter, Depends, Header, HTTPException
from src.knowledgehub.api.dependencies import get_context
from src.knowledgehub.memory.conversation import add_message
from src.knowledgehub.observability import audit
from src.knowledgehub.reliability.http import http_error
from src.knowledgehub.workflows.claim_graph import run_assessment
from src.knowledgehub.workflows.review_graph import get_review_state, start_review
from src.knowledgehub.reliability.retry import safe_call
from src.knowledgehub.tools.claims import get_claim_details


router = APIRouter()

@router.get("/claims/{claim_id}")
def get_claim(claim_id: str):
    result = safe_call("get_claim_details", claim_id, get_claim_details, claim_id)
    if result["ok"]:
        return result["claim"]
    if result.get("error_category") == "not_found":
        raise HTTPException(status_code=404, detail={"error_code": result["error_code"], "message": result["message"]})
    raise http_error(result)


def raise_if_failed(state):
    if state["status"] == "claim_error":
        raise HTTPException(status_code=404, detail=state["errors"][0])
    if state["status"] == "failed":
        raise http_error(state["errors"][0])


def review_payload(state):
    review = audit.get_review(state["review_id"])
    return {"review_id": review["review_id"], "claim_id": state["claim_id"], "status": state["status"],
            "ai_recommendation": review["ai_recommendation"], "rationale": review["rationale"],
            "evidence_refs": review["evidence_refs"], "policy_findings": state["policy_findings"],
            "evidence_findings": state["evidence_findings"], "trace": state["trace"]}


def replay_if_known(key, claim_id):
    """Reserves the key. Returns the stored review for a repeat request, or None when this request should run."""
    if audit.reserve_idempotency(key, claim_id):
        return None
    saved = audit.get_idempotency(key)
    if saved["claim_id"] != claim_id:
        raise HTTPException(status_code=409, detail="This idempotency key was used for a different claim.")
    if not saved["review_id"]:
        raise HTTPException(status_code=409, detail="A request with this key is still being processed.")
    review = audit.get_review(saved["review_id"])
    return {**review_payload(get_review_state(review["thread_id"])), "replayed": True}


@router.post("/claims/{claim_id}/preliminary-assessment")
def preliminary_assessment(claim_id: str, context: dict = Depends(get_context)):
    state, thread_id = run_assessment(claim_id, context["role"])
    raise_if_failed(state)
    return {**state["preliminary_report"], "trace": state["trace"], "thread_id": thread_id}


@router.post("/claims/{claim_id}/submit-for-review")
def submit_for_review(claim_id: str, session_id: str = "default",
                      idempotency_key: str | None = Header(default=None),
                      context: dict = Depends(get_context)):
    if idempotency_key:
        replay = replay_if_known(idempotency_key, claim_id)
        if replay:
            return replay
    try:
        state, thread_id = start_review(claim_id, context["role"])
        raise_if_failed(state)
    except BaseException:
        if idempotency_key:
            audit.release_idempotency(idempotency_key)   # nothing was created, so the client may retry with the same key
        raise
    if idempotency_key:
        audit.set_idempotency_review(idempotency_key, state["review_id"])
    add_message(session_id, "system", f"{claim_id} submitted for review as {state['review_id']}")
    return {**review_payload(state), "replayed": False}
