from src.knowledgehub.tools.claims import get_claim_details
from src.knowledgehub.tools.policy import lookup_policy_coverage
from src.knowledgehub.tools.estimates import calculate_repair_estimate


def test_claim_found_and_not_found():
    assert get_claim_details("CLM-1004")["claim"]["policy_number"] == "POLICY-5004"
    assert get_claim_details("CLM-9999")["error_code"] == "CLAIM_NOT_FOUND"


def test_claim_missing_or_malformed_id():
    assert get_claim_details(None)["error_code"] == "INVALID_INPUT"
    assert get_claim_details("1004")["error_code"] == "INVALID_INPUT"


def test_clm_1004_needs_review():
    r = lookup_policy_coverage("POLICY-5004", "2026-10-18", "front_bumper")
    assert r["coverage_result"] == "needs_review"
    assert r["rule_ids"] == ["OD-ACC-001"]


def test_coverage_rules():
    assert lookup_policy_coverage("POLICY-5005", "2026-02-12", "side_mirror")["rule_ids"] == ["PERIOD-001"]
    assert lookup_policy_coverage("POLICY-5007", "2026-08-12", "front_fender")["rule_ids"] == ["CANCEL-001"]
    assert lookup_policy_coverage("POLICY-5002", "2026-03-18", "front_bumper")["rule_ids"] == ["TP-OWN-001"]
    assert lookup_policy_coverage("POLICY-5009", "2026-09-11", "engine_failure")["rule_ids"] == ["WEAR-001"]


def test_policy_invalid_inputs_rejected():
    assert lookup_policy_coverage("POLICY-5004", "2026-13-45", "front_bumper")["error_code"] == "INVALID_INPUT"
    assert lookup_policy_coverage("POLICY-5004", "2026-10-18", "alien_attack")["error_code"] == "INVALID_INPUT"
    assert lookup_policy_coverage("POLICY-9999", "2026-10-18", "front_bumper")["error_code"] == "POLICY_NOT_FOUND"


def test_estimate_total_and_deterministic():
    a = calculate_repair_estimate("front_bumper", "hatchback", "moderate")
    assert a["total"] == 29500
    assert a == calculate_repair_estimate("front_bumper", "hatchback", "moderate")


def test_estimate_invalid_inputs_rejected():
    assert calculate_repair_estimate("front_bumper", "truck", "moderate")["error_code"] == "INVALID_INPUT"
    assert calculate_repair_estimate(None, "sedan", "minor")["error_code"] == "INVALID_INPUT"