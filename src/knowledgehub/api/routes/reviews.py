from fastapi import APIRouter, HTTPException
from src.knowledgehub.observability import audit
from src.knowledgehub.schemas.review import ReviewDecision
from src.knowledgehub.workflows.review_graph import resume_review


router = APIRouter()


@router.post("/reviews/{review_id}/decision")
def submit_decision(review_id: str, decision: ReviewDecision):
    review = audit.get_review(review_id)
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")
    if audit.get_decision(review_id):
        raise HTTPException(status_code=409, detail="Review already decided")
    state = resume_review(review["thread_id"], decision.model_dump())
    return {"review_id": review_id, "claim_id": review["case_id"], "status": state["status"],
            "ai_recommendation": review["ai_recommendation"], "human_decision": state["human_decision"]}
