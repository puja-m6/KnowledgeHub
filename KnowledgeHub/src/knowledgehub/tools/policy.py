import json
from pathlib import Path
from src.knowledgehub.schemas.tools import PolicyInput, validate

DATA = Path(__file__).resolve().parents[3] / "data" / "synthetic_db"
policies = {p["policy_number"]: p for p in json.load(open(DATA / "policies.json"))}
reasons = {r["rule_id"]: r["reason"] for r in json.load(open(DATA / "coverage_rules.json"))["rules"]}
DAMAGE_RULES = {"engine_failure": ("WEAR-001", "not_covered"),
                "theft": ("THEFT-001", "needs_review"),
                "fire_damage": ("FIRE-001", "needs_review")}


def pick_rule(policy, day, damage_type):
    if not policy["effective_date"] <= day <= policy["expiry_date"]:
        return "PERIOD-001", "not_covered"
    if policy["cancelled_effective_date"] and policy["cancelled_effective_date"] <= day:
        return "CANCEL-001", "not_covered"
    if policy["policy_type"] == "third_party_only":
        return "TP-OWN-001", "not_covered"
    return DAMAGE_RULES.get(damage_type, ("OD-ACC-001", "needs_review"))


def lookup_policy_coverage(policy_number, incident_date, damage_type):
    args, error = validate(PolicyInput, policy_number=policy_number,
                           incident_date=incident_date, damage_type=damage_type)
    if error:
        return error
    policy = policies.get(args.policy_number)
    if policy is None:
        return {"ok": False, "error_code": "POLICY_NOT_FOUND", "message": f"No policy found for {args.policy_number}"}
    rule, result = pick_rule(policy, str(args.incident_date), args.damage_type)
    return {"ok": True,
            "policy_active_on_incident_date": rule not in ("PERIOD-001", "CANCEL-001"),
            "coverage_result": result,
            "applicable_clauses": [policy["document_id"]],
            "exclusions_checked": ["policy_period", "cancellation", "policy_type", "wear_and_mechanical"],
            "rule_ids": [rule],
            "reason": reasons[rule]}