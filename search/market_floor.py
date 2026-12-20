"""Shared market-floor rule for budget-gap honesty.

One implementation for the web panel and the agent run, so the floor
shown in the Agent Console card step always matches the results
panel. Accessories, services, damaged listings and ranker-flagged
bait never set the floor; the floor is the cheapest credible listing
(real condition details: battery, warranty, box, like-new), with a
detail-free listing within 15% under it still counting as realistic.
"""

from __future__ import annotations

DAMAGE_NOTES = {
    "Display replaced", "Display damage", "Camera damage",
    "iCloud bypass (locked-device risk)", "Face ID not working",
}

SERVICE_WORDS = (
    "unlock", "разблокировка", "чехол", "чехлы", "chexol", "case for", "cover for",
    "keys", "g'ilof", "gilof", "qopqoq", "futlyar", "футляр", "pitaka",
    "защитное стекло", "himoya oynasi", "himoya shisha", "screen protector",
    "зарядка", "zaryadka", "zaryad", "charger", "kabel", "кабель", "adapter",
    "услуга", "xizmat", "запчаст", "zapchast", "аксессуар", "aksessuar",
    "sidenya", "сиден", "naushnik", "наушник", "plenka", "пленка",
)

CREDIBLE_NOTES = {"Like new / ideal condition", "Warranty", "Box and documents", "Battery replaced"}

BAD_REASONS = {
    "Price looks too low, verify with seller",
    "Parts/accessory, not a car",
    "Service, not a phone",
    "Accessory, not a phone",
    "Far below market, verify the full price",
}


def is_credible(r: dict) -> bool:
    """A listing with real condition details (battery, warranty, box).

    Storage alone is not enough: bait posts copy spec text too.
    """
    if r.get("battery_pct"):
        return True
    notes = set(r.get("condition_notes") or [])
    return bool(notes & CREDIBLE_NOTES) or any(n.startswith("Battery ") for n in notes)


def market_floor(results: list) -> float | None:
    """Cheapest realistic price across ranked result dicts."""
    priced = []
    for r in results or []:
        if not r.get("price_usd"):
            continue
        title = (r.get("title") or "").lower()
        if any(w in title for w in SERVICE_WORDS):
            continue
        if r.get("damage_flags") or DAMAGE_NOTES & set(r.get("condition_notes") or []):
            continue
        if r.get("reason") in BAD_REASONS:
            continue
        priced.append(r)
    if not priced:
        return None
    prices = sorted(r["price_usd"] for r in priced)
    if len(prices) >= 5:
        median = prices[len(prices) // 2]
        if median >= 200:
            priced = [r for r in priced if r["price_usd"] >= 0.5 * median] or priced
    credible = [r["price_usd"] for r in priced if is_credible(r)]
    if not credible:
        return float(min(r["price_usd"] for r in priced))
    cf = min(credible)
    near = [r["price_usd"] for r in priced if not is_credible(r) and 0.85 * cf <= r["price_usd"] < cf]
    return float(min(near) if near else cf)
