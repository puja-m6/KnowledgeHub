from fastapi import APIRouter, HTTPException
from src.knowledgehub.observability import audit


router = APIRouter()


@router.get("/cases/{case_id}/audit")
def case_audit(case_id: str):
    events = audit.get_events(case_id)
    if not events:
        raise HTTPException(status_code=404, detail="No audit records for this case")
    return {"case_id": case_id, "current_status": events[-1]["new_status"], "events": events,
            "tool_calls": audit.get_tool_calls(case_id)}
