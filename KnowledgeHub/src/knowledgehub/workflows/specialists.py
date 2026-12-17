from src.knowledgehub.schemas.review import EvidenceFindings, PolicyFindings
from src.knowledgehub.workflows import nodes


def supervisor(state):
    """Decides which worker runs next. Workers always return here."""
    if state["policy_findings"] is None:
        return {"next_worker": "policy_specialist"}
    if state["evidence_findings"] is None:
        return {"next_worker": "evidence_specialist"}
    return {"next_worker": "assessment_coordinator"}


def policy_specialist(state):
    """Reads claim facts, the policy tool result and POL passages only. No estimates, no approval."""
    passages = [c for c in state["retrieved_evidence"] if c["document_id"].startswith("POL")]
    policy = state["policy_result"]
    active = policy.get("policy_active_on_incident_date")
    findings = PolicyFindings(
        claim_type=state["claim"]["damage_type"],
        applicable_clauses=policy.get("applicable_clauses", []) + [p["chunk_id"] for p in passages],
        exclusions=policy.get("exclusions_checked", []),
        conflicts=[] if active else ["Policy was not active on the incident date."],
        citations=passages,
    )
    return {"policy_findings": findings.model_dump()}


def evidence_specialist(state):
    """Reads claim type, claim evidence and SOP passages only. Does not decide coverage."""
    claim = state["claim"]
    passages = [c for c in state["retrieved_evidence"] if c["document_id"].startswith("SOP")]
    missing = [m for m in claim["evidence_missing"] if not m.endswith("_if_required")]
    present = claim.get("evidence_provided", [])
    findings = EvidenceFindings(
        required_evidence=present + missing,
        present=present,
        missing=missing,
        next_step="Request the missing evidence from the claimant." if missing else "Send to the human reviewer.",
        citations=passages,
    )
    return {"evidence_findings": findings.model_dump()}


def assessment_coordinator(state):
    """Merges specialist findings into the report. Estimate and policy result are copied, never changed."""
    update = nodes.prepare_assessment(state)
    update.update(nodes.route_assessment({**state, **update}))
    update["preliminary_report"] = {
        **update["preliminary_report"],
        "policy_findings": state["policy_findings"],
        "evidence_findings": state["evidence_findings"],
    }
    return update
