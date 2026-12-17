def route_after_load(state):
    return "stop" if state["status"] in ("claim_error", "failed") else "continue"


def decide_status(state):
    if not state["policy_result"].get("policy_active_on_incident_date"):
        return "needs_review"
    if state["missing_information"]:
        return "needs_information"
    return "ready_for_human_review"
