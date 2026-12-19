"""Ranking: cheapest + most convenient, condition-aware.

Within budget beats over budget. Inside that, a value score blends
price (cheaper wins), condition penalties (display/camera damage is
heavy, low battery medium, case scratches light), convenience
(buyer's city, Tashkent default), and freshness.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from .normalize import Listing

_DAMAGE_PENALTY = {"display": 45, "camera": 40, "faceid": 25, "case": 8, "bypass": 60}
_TASHKENT_WORDS = ("ташкент", "tashkent", "toshkent")


@dataclass
class RankedListing:
    listing: Listing
    score: float
    within_budget: bool
    reason: str


def _freshness_bonus(posted_at: str) -> float:
    if not posted_at:
        return 0.0
    try:
        ts = datetime.fromisoformat(posted_at.replace("Z", "+00:00"))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        days = (datetime.now(timezone.utc) - ts).days
    except (ValueError, TypeError):
        return 0.0
    if days <= 1:
        return 6.0
    if days <= 7:
        return 3.0
    if days <= 30:
        return 1.0
    return 0.0


def score_listing(
    listing: Listing, budget_usd: float | None, buyer_location: str = ""
) -> tuple[float, bool]:
    price = listing.price_usd
    within = bool(budget_usd and price is not None and price <= budget_usd)
    score = 100.0

    if price is None:
        score -= 30  # no price: cannot judge value
    elif budget_usd:
        ratio = price / budget_usd
        if ratio < 0.3 and budget_usd >= 100:
            # Far below market: installment/down-payment bait or a scam.
            score -= 35
        elif ratio <= 1:
            score += (1 - ratio) * 40          # cheaper inside budget wins
        else:
            score -= min(60, (ratio - 1) * 120)  # over budget sinks fast
    else:
        score -= min(30, price / 100)          # no budget: mild cheap bias

    for flag in listing.damage_flags:
        score -= _DAMAGE_PENALTY.get(flag, 10)
    if listing.battery_pct is not None:
        if listing.battery_pct < 80:
            score -= 18
        elif listing.battery_pct < 85:
            score -= 10
        elif listing.battery_pct >= 95:
            score += 4
    if "Like new / ideal condition" in listing.condition_notes:
        score += 5
    if "Warranty" in listing.condition_notes:
        score += 3

    location = (listing.location or "").lower()
    buyer_loc = (buyer_location or "").lower()
    if buyer_loc and buyer_loc in location:
        score += 8
    elif not buyer_loc and any(w in location for w in _TASHKENT_WORDS):
        score += 4

    score += _freshness_bonus(listing.posted_at)
    return score, within


def _reason(listing: Listing, within: bool, budget_usd: float | None, is_top: bool) -> str:
    price = listing.price_usd
    damage = listing.damage_flags
    if price is not None and budget_usd and price > budget_usd:
        return "Above budget, haggle target"
    if "bypass" in damage:
        return "iCloud bypass, locked-device risk"
    if price is not None and budget_usd and budget_usd >= 100 and price < 0.3 * budget_usd:
        return "Price looks too low, verify with seller"
    if "display" in damage:
        return "Display damage, price reflects it"
    if "camera" in damage:
        return "Camera issue, check before buying"
    if listing.battery_pct is not None and listing.battery_pct < 85:
        return f"Low battery ({listing.battery_pct}%) but great price"
    if is_top and within and not damage:
        return "Cheapest clean option"
    if not damage and "Like new / ideal condition" in listing.condition_notes:
        return "Clean condition, fair price"
    if price is None:
        return "No price listed, ask the seller"
    return "Good value in budget" if within else "Worth a look"


def rank_listings(
    listings: list[Listing],
    budget_usd: float | None = None,
    buyer_location: str = "",
    top_n: int = 5,
) -> list[RankedListing]:
    scored = []
    for listing in listings:
        score, within = score_listing(listing, budget_usd, buyer_location)
        scored.append((score, within, listing))
    # Within budget first, then score, then cheaper first.
    scored.sort(key=lambda x: (not x[1], -x[0], x[2].price_usd or 9e9))
    ranked = []
    for i, (score, within, listing) in enumerate(scored[:top_n]):
        ranked.append(RankedListing(
            listing=listing,
            score=round(score, 1),
            within_budget=within,
            reason=_reason(listing, within, budget_usd, is_top=(i == 0)),
        ))
    return ranked
