from typing import Literal
from pydantic import BaseModel, Field, model_validator


class PolicyFindings(BaseModel):
    claim_type: str
    applicable_clauses: list[str]
    exclusions: list[str]
    conflicts: list[str]
    citations: list[dict]


class EvidenceFindings(BaseModel):
    required_evidence: list[str]
    present: list[str]
    missing: list[str]
    next_step: str
    citations: list[dict]


class ReviewDecision(BaseModel):
    decision: Literal["approve", "override", "request_more_information"]
    reviewer_id: str = Field(min_length=1)
    reason: str | None = None
    new_recommendation: str | None = None
    missing_items: list[str] = []

    @model_validator(mode="after")
    def check_required_fields(self):
        if self.decision == "override" and not (self.reason and self.new_recommendation):
            raise ValueError("override needs both a reason and a new_recommendation")
        if self.decision == "request_more_information" and not self.missing_items:
            raise ValueError("request_more_information needs missing_items")
        return self
