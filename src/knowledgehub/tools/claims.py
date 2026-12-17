import json
from pathlib import Path
from src.knowledgehub.schemas.tools import ClaimInput, validate

DATA = Path(__file__).resolve().parents[3] / "data" / "synthetic_db"
claims = {c["claim_id"]: c for c in json.load(open(DATA / "claims.json"))}
FIELDS = ["claim_id", "policy_number", "incident_date", "claim_status", "vehicle_type",
          "damage_type","severity", "reported_description", "estimated_damage_amount","evidence_missing"]


def get_claim_details(claim_id):
    args, error = validate(ClaimInput, claim_id=claim_id)
    if error:
        return error
    claim = claims.get(args.claim_id)
    if claim is None:
        return {"ok": False, "error_code": "CLAIM_NOT_FOUND", "message": f"No claim found for {args.claim_id}"}
    return {"ok": True, "claim": {f: claim[f] for f in FIELDS}}