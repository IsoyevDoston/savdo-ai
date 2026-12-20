"""Round 5 rehearsal guards: slow-source deadline behavior,
run-deadline partial cards, and Best/ranking determinism under
shuffled source order (stage variance protection)."""

from __future__ import annotations

import random
import time

import agent_run
from search.normalize import Listing
from search.rank import rank_listings

PARAMS = {"q": "iPhone 15 Pro Max", "budget_usd": "500",
          "category": "phone", "must_haves": "256GB", "lang": "en"}


def _listings():
    def mk(title, price_uzs, url, desc):
        return Listing(source="fixture", title=title, url=url,
                       price_uzs=price_uzs, location="Tashkent",
                       description=desc).fill_prices()

    return [
        mk("iPhone 15 Pro Max 256 GB", 6_300_000,
           "https://example.test/iphone15-a",
           "iPhone 15 Pro Max 256 GB, batareya 91%, ochilmagan. Narxi 6,3 mln."),
        mk("iPhone 15 Pro Max 256", 6_900_000,
           "https://example.test/iphone15-b",
           "iPhone 15 Pro Max 256 GB, batareya 88%. Narxi 6,9 mln."),
        mk("iPhone 15 Pro Max", 7_400_000,
           "https://example.test/iphone15-c",
           "iPhone 15 Pro Max 256 GB. Narxi 7,4 mln."),
        # Equal-quality twin of A (same ask, battery, storage):
        # tiebreakers must pick the same Best for any input order.
        mk("iPhone 15 Pro Max 256 GB", 6_300_000,
           "https://example.test/iphone15-d",
           "iPhone 15 Pro Max 256 GB, batareya 91%, ochilmagan. Narxi 6,3 mln."),
    ]


def _best(run):
    cards = (run.get("result") or {}).get("cards") or []
    return next((c for c in cards if c.get("status") == "best"), None)


def test_slow_source_times_out_and_run_finishes_with_fast_sources(monkeypatch):
    monkeypatch.setattr(agent_run, "SOURCE_TIMEOUT_S", 0.5)

    def slow(_q):
        time.sleep(3)
        return _listings()

    def fast(_q):
        return _listings()

    started = time.time()
    run = agent_run.start_run(
        PARAMS, sources={"olx": slow, "birbir": lambda _q: [],
                         "telegram": fast}, sync=True)
    elapsed = time.time() - started
    assert run["status"] == "done"
    assert elapsed < 2.5  # did not wait for the 3s source
    timed_out = [s for s in run["steps"] if (s.get("data") or {}).get("timed_out")]
    assert len(timed_out) == 1
    assert timed_out[0]["data"]["source"] == "olx"
    best = _best(run)
    assert best is not None
    assert best["agreed_price_uzs"] == 5_670_000
    assert best["savings_uzs"] == 630_000
    assert best["commission_uzs"] == 0  # free for buyers (FEE_MODE=off)


def test_all_sources_slow_finishes_honestly_without_fake_deal(monkeypatch):
    monkeypatch.setattr(agent_run, "SOURCE_TIMEOUT_S", 0.3)

    def slow(_q):
        time.sleep(2)
        return _listings()

    started = time.time()
    run = agent_run.start_run(
        PARAMS, sources={"olx": slow, "birbir": slow, "telegram": slow},
        sync=True)
    elapsed = time.time() - started
    assert run["status"] == "done"
    # Concurrent fetch: worst case is one deadline, not three.
    assert elapsed < 1.5
    result = run.get("result") or {}
    assert result["cards"] == []
    assert result["funnel"]["seen"] == 0
    assert len([s for s in run["steps"]
                if (s.get("data") or {}).get("timed_out")]) == 3


def test_run_deadline_reports_partial_and_keeps_unconfirmed_cards(monkeypatch):
    monkeypatch.setattr(agent_run, "RUN_DEADLINE_S", 0.0)
    run = agent_run.start_run(
        PARAMS, sources={"olx": lambda _q: _listings(),
                         "birbir": lambda _q: [], "telegram": lambda _q: []},
        sync=True)
    assert run["status"] == "done"
    partial = [s for s in run["steps"] if (s.get("data") or {}).get("partial")]
    assert len(partial) == 1
    assert partial[0]["data"]["haggles_done"] == 0
    cards = (run.get("result") or {}).get("cards") or []
    assert cards, "deadline-skipped matches must still render as cards"
    assert all(c["status"] == "unconfirmed" for c in cards)
    assert all(c["agreed_price_uzs"] is None for c in cards)


def test_best_selection_identical_for_shuffled_source_order():
    outcomes = []
    for seed in (1, 7, 42):
        listings = _listings()
        random.Random(seed).shuffle(listings)
        run = agent_run.start_run(
            PARAMS,
            sources={"olx": lambda _q, items=listings: list(items),
                     "birbir": lambda _q: [], "telegram": lambda _q: []},
            sync=True)
        best = _best(run)
        assert best is not None
        # Lead-gen pivot: agreed-card URLs are open (no payment
        # step); the card id (derived from the URL) still carries
        # the tiebreaker.
        assert best["url"] and best["url_gated"] is False
        outcomes.append((best["id"], best["agreed_price_uzs"],
                         best["savings_uzs"], best["commission_uzs"]))
    assert len(set(outcomes)) == 1, outcomes
    # The URL tiebreaker picks the lexicographically first twin:
    # its card id is the sha1 of the iphone15-a URL.
    from search.funnel import _card_id
    from search.normalize import Listing
    from search.requests import BuyerRequest

    twin = Listing(source="fixture", title="iPhone 15 Pro Max 256 GB",
                   url="https://example.test/iphone15-a")
    req = BuyerRequest(category="phone", model="iPhone 15 Pro Max")
    assert outcomes[0][0] == _card_id(req, twin)


def test_ranking_identical_for_shuffled_input():
    orders = []
    for seed in (3, 11, 99):
        listings = _listings()
        random.Random(seed).shuffle(listings)
        ranked = rank_listings(listings, 500, query="iPhone 15 Pro Max",
                               top_n=4)
        orders.append(tuple(r.listing.url for r in ranked))
    assert len(set(orders)) == 1, orders
