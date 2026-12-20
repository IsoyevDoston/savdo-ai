"""Round 6 coordinator sweep regression: rent bait pricing.

Live find (Dec 20): a Chilonzor 2-room listing at 750,000 so'm
(a daily price or bait, not a monthly rent) received an agreed
card because the median bait guard needed a pool of 5+ and the
relevant rent pool was smaller. Fixes: pool minimum 3, plus an
absolute monthly-rent floor in the agent filter.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import agent_run
from search.normalize import Listing
from search.rank import below_market_listings


def _rent(price_uzs, title="Kvartira arenda 2 xonali Chilonzor"):
    return Listing(
        source="olx", title=title,
        url=f"https://www.olx.uz/r{price_uzs}",
        price_uzs=price_uzs,
        description="2 xonali kvartira Chilonzor 50 m2 2-qavat",
        location="Toshkent, Chilonzor",
    ).fill_prices()


def test_below_market_guard_works_with_pool_of_three():
    pool = [_rent(750_000), _rent(7_300_000), _rent(8_500_000)]
    bait = below_market_listings(pool, query="kvartira arenda")
    assert id(pool[0]) in bait
    assert id(pool[1]) not in bait


def test_agent_never_agrees_sub_floor_rent():
    def fake_source(_q):
        return [_rent(750_000), _rent(7_300_000), _rent(8_500_000)]

    run = agent_run.start_run(
        {"q": "Toshkent Chilonzor 2 xonali 5 mln"},
        sources={"olx": fake_source}, sync=True)
    assert run["status"] == "done", run["error"]
    cards = run["result"]["cards"]
    agreed = [c for c in cards if c.get("agreed_price_uzs")]
    assert all(c["agreed_price_uzs"] >= 1_200_000 for c in agreed)
    assert not [c for c in agreed if c.get("seller_price_uzs") == 750_000]
    verdicts = []
    for step in run["steps"]:
        verdicts += (step.get("data") or {}).get("verdicts") or []
    assert any(v.get("verdict") == "fails" and "monthly" in (v.get("why") or "")
               for v in verdicts), verdicts
