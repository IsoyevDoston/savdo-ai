"""Partner offers for the lead-gen model (Rustam spec, Dec 20, 2026).

Savdo is free for buyers; partners pay. Two offer kinds:

- retail: a store shows its own product as a separate alternative.
- bnpl / auto_loan: a finance partner offers installments.

Honesty rules enforced here and in the web layer:

- Offers render in their own block AFTER the buyer cards, labeled
  "Partner · Ad" in the page language. They never take the Best slot.
- Ranking (Best / Backup / No deal) is computed without partner
  data. This module only reads the finished result (category, model
  text, deal state) and picks offers; it cannot reorder cards.
- At most 2 offers per request. Only category/model matches show.
- The partner price is shown as-is. There is no "Savdo discount".
- Clicks go through /go/<offer_id>, which logs an event with no
  personal data (offer_id, request_id, time, source) and redirects.

Data lives in data/partners.json (MVP; a partner feed comes later).
Seed offers are marked "sample": true so they can be replaced with
signed partners. Names in the spec (Alif, Uzum Nasiya, TBC, Ishonch,
Texnomart) are pilot targets, not signed partners, and are not used
as live offer brands here.
"""

from __future__ import annotations

import json
import os
import re
from datetime import date, datetime, timezone

MAX_OFFERS = 2
OFFER_TYPES = ("retail", "bnpl", "auto_loan")
FINANCE_TYPES = ("bnpl", "auto_loan")
SOURCES = ("web", "bot")

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def partners_path() -> str:
    override = os.environ.get("SAVDO_PARTNERS_PATH", "").strip()
    if override:
        return override
    return os.path.join(_ROOT, "data", "partners.json")


def clicks_path() -> str:
    base = os.environ.get("SAVDO_DATA_DIR", "").strip() or os.path.join(_ROOT, "data")
    return os.path.join(base, "partner_clicks.jsonl")


def load_offers(path: str | None = None) -> list[dict]:
    """All offers from the data file; [] when missing or unreadable."""
    try:
        with open(path or partners_path(), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return []
    offers = data.get("offers") if isinstance(data, dict) else data
    if not isinstance(offers, list):
        return []
    return [o for o in offers if isinstance(o, dict) and o.get("offer_id")]


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9а-яё]+", " ", (text or "").lower()).strip()


def _active(offer: dict, today: date | None = None) -> bool:
    until = str(offer.get("active_until") or "").strip()
    if not until:
        return True
    try:
        return date.fromisoformat(until[:10]) >= (today or date.today())
    except ValueError:
        return False


def _matches(offer: dict, category: str, model_text: str) -> bool:
    """Category must match; a non-empty model must appear in the text."""
    if (offer.get("category") or "").strip().lower() != (category or "").strip().lower():
        return False
    match = _norm(str(offer.get("match") or ""))
    if not match:
        return True  # category-wide offer (e.g. BNPL for all phones)
    haystack = _norm(model_text)
    return match in haystack


def match_offers(category: str, model_text: str, deal_state: str,
                 offers: list[dict] | None = None,
                 today: date | None = None) -> list[dict]:
    """Pick at most 2 offers for one request. Pure read; no ranking input.

    deal_state: "gap" (no deal inside budget) shows retail first,
    then finance; "deal" (a deal exists) shows finance offers (the
    installment path). Anything else is treated as "deal".
    """
    pool = offers if offers is not None else load_offers()
    matched = [
        o for o in pool
        if o.get("type") in OFFER_TYPES and _active(o, today)
        and _matches(o, category, model_text)
    ]
    retail = [o for o in matched if o.get("type") == "retail"]
    finance = [o for o in matched if o.get("type") in FINANCE_TYPES]
    ordered = (retail + finance) if deal_state == "gap" else (finance + retail)
    return ordered[:MAX_OFFERS]


def installment_offer(category: str, model_text: str,
                      offers: list[dict] | None = None,
                      today: date | None = None) -> dict | None:
    """The finance offer for the on-card installment button, if any."""
    pool = offers if offers is not None else load_offers()
    for offer in pool:
        if (offer.get("type") in FINANCE_TYPES and _active(offer, today)
                and _matches(offer, category, model_text)):
            return offer
    return None


def get_offer(offer_id: str, offers: list[dict] | None = None) -> dict | None:
    pool = offers if offers is not None else load_offers()
    for offer in pool:
        if offer.get("offer_id") == offer_id:
            return offer
    return None


def log_click(offer_id: str, request_id: str = "", source: str = "web",
              now: datetime | None = None) -> dict:
    """Append one click event. No personal data is ever written."""
    event = {
        "offer_id": str(offer_id),
        "request_id": str(request_id or "")[:64],
        "ts": (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
              .isoformat().replace("+00:00", "Z"),
        "source": source if source in SOURCES else "web",
    }
    path = clicks_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(event, ensure_ascii=False) + "\n")
    return event


__all__ = [
    "MAX_OFFERS",
    "OFFER_TYPES",
    "FINANCE_TYPES",
    "partners_path",
    "clicks_path",
    "load_offers",
    "match_offers",
    "installment_offer",
    "get_offer",
    "log_click",
]
