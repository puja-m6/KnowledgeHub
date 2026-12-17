from pydantic import BaseModel


class AssessmentReport(BaseModel):
    claim_id: str
    status: str = ""
    summary: str
    policy_active: bool
    coverage_result: str
    citations: list[dict]
    missing_information: list[str]
    estimate: dict
    preliminary_recommendation: str
    uncertainty: list[str]