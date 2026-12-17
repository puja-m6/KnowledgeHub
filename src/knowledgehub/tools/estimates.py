import json
from pathlib import Path
from src.knowledgehub.schemas.tools import EstimateInput, validate

DATA = Path(__file__).resolve().parents[3] / "data" / "synthetic_db"
card = json.load(open(DATA / "rate_card.json"))


def calculate_repair_estimate(damage_type, vehicle_type, severity):
    args, error = validate(EstimateInput, damage_type=damage_type, vehicle_type=vehicle_type, severity=severity)
    if error:
        return error
    damage = card["damage_types"][args.damage_type]
    m = card["severity_multiplier"][args.severity]
    items = {name: round(price * m, 2) for name, price in damage["parts"].items()}
    labour = round(damage["labour_hours"] * card["labour_rate_per_hour"][args.vehicle_type] * m, 2)
    tax = round((sum(items.values()) + labour) * card["tax_rate"], 2)
    return {"ok": True, "currency": card["currency"], "line_items": items, "labour": labour, "tax": tax,
            "total": round(sum(items.values()) + labour + tax, 2),
            "assumptions": [f"Severity multiplier {m} applied to parts and labour.", card["calculation_note"]]}