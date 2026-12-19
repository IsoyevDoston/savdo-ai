#!/usr/bin/env python3
"""Generate proof_listings.json from REAL live listings.

For 10 queries (5 phones, 5 cars) this fetches live OLX/Telegram
listings through the production search path, picks a real listing
with a real price and URL, then runs the Savdo haggle engine on it
(simulated seller, labeled as such on the proof page).

Nothing here is invented: titles, prices, links and characteristics
come from the listings themselves. Run:

    python3 scripts/gen_proof_listings.py
"""

from __future__ import annotations

import json
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

QUERIES = [
    ("phone", "iPhone 13"),
    ("phone", "iPhone 15 Pro Max"),
    ("phone", "iPhone 12"),
    ("phone", "iPhone 14"),
    ("phone", "Samsung Galaxy S23"),
    ("car", "Cobalt"),
    ("car", "Nexia"),
    ("car", "Lacetti"),
    ("car", "Spark"),
    ("car", "Malibu"),
]

_DAMAGE = {
    "Display replaced", "Display damage", "Camera damage",
    "iCloud bypass (locked-device risk)", "Face ID not working",
}


_PARTS_WORDS = (
    "sidenya", "sideniye", "сиден", "fara", "фара", "disk", "диск", "shina",
    "шина", "bumper", "бампер", "zapchast", "запчаст", "komplekt", "комплект",
    "chexol", "чехол", "zaryadka", "зарядка", "ekran alohida", "displey alohida",
)


def _looks_like_part(r: dict) -> bool:
    title = (r.get("title") or "").lower()
    return any(w in title for w in _PARTS_WORDS)


def pick_listing(results: list[dict], kind: str = "") -> dict | None:
    """Prefer a priced OLX listing without damage flags or parts."""
    priced = [r for r in results if r.get("price_usd") and r.get("url") and not _looks_like_part(r)]
    if kind == "car":
        priced = [r for r in priced if r["price_usd"] >= 1000]
    if kind == "phone":
        priced = [r for r in priced if r["price_usd"] >= 80]
    if not priced:
        return None
    olx = [r for r in priced if "OLX" in (r.get("source") or "")]
    pool = olx or priced
    clean = [r for r in pool if not (_DAMAGE & set(r.get("condition_notes") or []))]
    return (clean or pool)[0]


def characteristics_of(r: dict) -> list[str]:
    out: list[str] = []
    if r.get("storage_gb"):
        out.append(f"{r['storage_gb']} GB")
    if r.get("battery_pct"):
        out.append(f"battery {r['battery_pct']}%")
    out.extend(r.get("condition_notes") or [])
    if r.get("location"):
        out.append(r["location"])
    return out[:6]


def main() -> int:
    from search import search_market
    from web import haggle_demo_payload

    items = []
    # Budget as a share of the asking price. Two tighter budgets show
    # the honest walk-away outcome, not only deals.
    factors = [0.93, 0.93, 0.84, 0.93, 0.93, 0.93, 0.84, 0.93, 0.93, 0.93]
    for idx, (kind, query) in enumerate(QUERIES):
        ranked, counts = search_market(query, None, top_n=8)
        from search.agent import ranked_to_dicts

        results = ranked_to_dicts(ranked)
        pick = pick_listing(results, kind)
        if not pick:
            print(f"SKIP {query}: no priced listing (counts={counts})")
            continue
        price = float(pick["price_usd"])
        budget = round(price * factors[idx], 2)
        lang = "uz" if kind == "car" else "ru"
        haggle = haggle_demo_payload(pick["title"], str(price), str(budget), lang)
        agreed = haggle.get("agreed_price_usd")
        savings = round(price - agreed, 2) if agreed else 0
        items.append({
            "kind": kind,
            "query": query,
            "title": pick["title"],
            "url": pick["url"],
            "source": pick.get("source"),
            "location": pick.get("location"),
            "seller_price_usd": price,
            "seller_price_uzs": pick.get("price_uzs"),
            "budget_usd": budget,
            "outcome": haggle.get("outcome"),
            "agreed_price_usd": agreed,
            "savings_usd": savings,
            "characteristics": characteristics_of(pick),
            "condition_notes": pick.get("condition_notes") or [],
            "transcript": haggle.get("transcript") or [],
            "negotiation": "simulated by Savdo engine on a real listing",
        })
        print(f"OK {query}: {pick['title'][:50]} ${price:,.0f} -> {haggle.get('outcome')} "
              f"agreed={agreed} saved={savings}")

    payload = {"generated": date.today().isoformat(), "items": items}
    out_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "proof_listings.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
    print(f"\nWrote {len(items)} proof items to {out_path}")
    return 0 if len(items) >= 8 else 1


if __name__ == "__main__":
    sys.exit(main())
