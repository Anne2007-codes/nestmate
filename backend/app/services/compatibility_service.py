"""Rule-based compatibility: dealbreaker exclusion + weighted habit score + small same-plan boost."""
from typing import Dict, List

from app.models import Profile

ORDINALS: Dict[str, List[str]] = {
    "sleep_schedule": ["early_bird", "flexible", "night_owl"],
    "cleanliness": ["very_clean", "average", "relaxed"],
    "smoking": ["never", "outside_only", "regularly"],
    "drinking": ["never", "socially", "regularly"],
    "guests": ["rarely", "sometimes", "often"],
}
WEIGHTS = {
    "sleep_schedule": 20, "cleanliness": 20, "smoking": 15, "drinking": 10,
    "pets": 10, "food_habit": 5, "guests": 10, "work_mode": 10,
}
TIFFIN_BOOST = 5

PET_SIM = {frozenset({"has_pets", "ok_with_pets"}): 1.0, frozenset({"no_pets", "ok_with_pets"}): 0.6, frozenset({"no_pets", "has_pets"}): 0.0}
FOOD_SIM = {
    frozenset({"veg", "jain"}): 0.8, frozenset({"veg", "egg"}): 0.6, frozenset({"egg", "non_veg"}): 0.8,
    frozenset({"veg", "non_veg"}): 0.3, frozenset({"jain", "non_veg"}): 0.2, frozenset({"jain", "egg"}): 0.4,
}
WORK_SIM = {frozenset({"wfh", "office"}): 0.4, frozenset({"hybrid", "wfh"}): 0.7, frozenset({"hybrid", "office"}): 0.7}

DEALBREAKER_RULES = {
    "smoking": lambda p: p.smoking != "never",
    "drinking": lambda p: p.drinking != "never",
    "pets": lambda p: p.pets == "has_pets",
    "non_veg": lambda p: p.food_habit == "non_veg",
    "night_owl": lambda p: p.sleep_schedule == "night_owl",
    "messy": lambda p: p.cleanliness == "relaxed",
    "frequent_guests": lambda p: p.guests == "often",
}


def _similarity(field: str, a: str, b: str) -> float:
    if a == b:
        return 1.0
    if field in ORDINALS:
        order = ORDINALS[field]
        return 1 - abs(order.index(a) - order.index(b)) / (len(order) - 1)
    table = {"pets": PET_SIM, "food_habit": FOOD_SIM, "work_mode": WORK_SIM}[field]
    return table.get(frozenset({a, b}), 0.0)


def gender_compatible(a: Profile, b: Profile) -> bool:
    def accepts(viewer: Profile, other: Profile) -> bool:
        pref = viewer.gender_preference
        if pref == "any":
            return True
        if pref == "same_gender":
            return viewer.gender == other.gender
        return other.gender == pref
    return accepts(a, b) and accepts(b, a)


def dealbreaker_clashes(a: Profile, b: Profile) -> List[str]:
    clashes = []
    for tag in a.dealbreakers or []:
        rule = DEALBREAKER_RULES.get(tag)
        if rule and rule(b):
            clashes.append(f"your dealbreaker '{tag}' applies to them")
    for tag in b.dealbreakers or []:
        rule = DEALBREAKER_RULES.get(tag)
        if rule and rule(a):
            clashes.append(f"their dealbreaker '{tag}' applies to you")
    return clashes


def compute(a: Profile, b: Profile) -> dict:
    reasons = dealbreaker_clashes(a, b)
    if not gender_compatible(a, b):
        reasons.append("gender preferences do not match")
    if reasons:
        return {"score": None, "excluded": True, "reasons": reasons, "breakdown": {}, "tiffin_boost": 0}
    breakdown = {}
    total = 0.0
    for field, weight in WEIGHTS.items():
        sim = _similarity(field, getattr(a, field), getattr(b, field))
        breakdown[field] = {"weight": weight, "similarity": round(sim, 2), "points": round(sim * weight, 1)}
        total += sim * weight
    boost = TIFFIN_BOOST if (a.tiffin_plan_id and a.tiffin_plan_id == b.tiffin_plan_id and a.tiffin_interest != "none" and b.tiffin_interest != "none") else 0
    return {"score": min(100, round(total) + boost), "excluded": False, "reasons": [], "breakdown": breakdown, "tiffin_boost": boost}
