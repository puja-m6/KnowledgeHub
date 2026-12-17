from datetime import date
from typing import Literal
from pydantic import BaseModel, Field, ValidationError

DamageType = Literal["front_bumper", "rear_bumper", "windscreen", "rear_door", "side_mirror",
                     "front_fender", "engine_failure", "theft", "fire_damage"]


class ClaimInput(BaseModel):
    claim_id: str = Field(pattern=r"^CLM-\d{4}$")


class PolicyInput(BaseModel):
    policy_number: str = Field(pattern=r"^POLICY-\d{4}$")
    incident_date: date
    damage_type: DamageType


class EstimateInput(BaseModel):
    damage_type: DamageType
    vehicle_type: Literal["hatchback", "sedan", "SUV"]
    severity: Literal["minor", "moderate", "major"]


def validate(schema, **kwargs):
    try:
        return schema(**kwargs), None
    except ValidationError as e:
        return None, {"ok": False, "error_code": "INVALID_INPUT", "message": f"Invalid {e.errors()[0]['loc'][0]}"}