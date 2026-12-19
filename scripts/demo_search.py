"""Demo: search agent on 'iPhone 15 Pro Max, budget $500'.

Part 1 uses fixture listings (always works offline). Part 2 tries a
live OLX fetch and reports honestly what came back.

    python3 scripts/demo_search.py
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from search import Listing, extract_condition, format_ranked, rank_listings, search_market

FIXTURES = [
    Listing("olx", "iPhone 15 Pro Max 256GB, holati ideal, batareya 96%, quti bor",
            "https://www.olx.uz/d/obyavlenie/fixture-1.html", price_usd=540,
            location="Ташкент, Юнусабадский район", posted_at="2026-12-19T07:00:00+05:00"),
    Listing("olx", "iPhone 15 Pro Max, ekrani almashtirilgan, batareya 88%",
            "https://www.olx.uz/d/obyavlenie/fixture-2.html", price_usd=430,
            location="Ташкент", posted_at="2026-12-18T20:00:00+05:00"),
    Listing("olx", "iPhone 15 Pro Max 256GB, аккумулятор 84%, корпус поцарапан",
            "https://www.olx.uz/d/obyavlenie/fixture-3.html", price_usd=470,
            location="Ташкент", posted_at="2026-12-19T06:30:00+05:00"),
    Listing("telegram:telefonlar", "iPhone 15 Pro Max 512GB yangi kabi, battery 100%, kafolat",
            "https://t.me/telefonlar/101", price_usd=495, location="Toshkent",
            seller_contact="@seller_uz", posted_at="2026-12-19T08:00:00+05:00"),
    Listing("olx", "iPhone 15 Pro Max, camera broken, cheap",
            "https://www.olx.uz/d/obyavlenie/fixture-4.html", price_usd=380,
            location="Самарканд", posted_at="2026-12-17T12:00:00+05:00"),
]


def main() -> None:
    out = []
    out.append("=== Part 1: fixture data, iPhone 15 Pro Max, budget $500 ===")
    listings = [extract_condition(l.fill_prices()) for l in FIXTURES]
    ranked = rank_listings(listings, budget_usd=500, top_n=5)
    out.append(format_ranked(ranked, "iPhone 15 Pro Max", 500))

    out.append("\n=== Part 2: live search (OLX + Birbir + Telegram channels) ===")
    try:
        ranked, counts = search_market("iPhone 15 Pro Max", 500, top_n=5)
        out.append(f"Source counts: {counts}")
        if ranked:
            out.append(format_ranked(ranked, "iPhone 15 Pro Max", 500))
        else:
            out.append("Live search returned no listings (network or source limits).")
    except Exception as exc:
        out.append(f"Live search failed honestly: {type(exc).__name__}: {exc}")

    text = "\n".join(out)
    print(text)
    path = os.path.join(os.path.dirname(__file__), "..", "demo-search-output.txt")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text + "\n")
    print(f"\nSaved to {os.path.normpath(path)}")


if __name__ == "__main__":
    main()
