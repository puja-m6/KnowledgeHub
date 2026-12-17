import operator
from typing import Annotated, TypedDict


class ClaimState(TypedDict):
    claim_id: str
    role: str
    claim: dict | None
    policy_result: dict | None
    retrieved_evidence: list[dict]
    estimate: dict | None
    preliminary_report: dict | None
    missing_information: list[str]
    errors: Annotated[list[dict], operator.add]
    status: str
    trace: Annotated[list[dict], operator.add]


class ReviewState(ClaimState):
    thread_id: str
    policy_findings: dict | None
    evidence_findings: dict | None
    next_worker: str
    review_id: str
    human_decision: dict | None
