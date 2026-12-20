"""Offline demo mode: cached snapshots serve complete honest results
with all sources down (demo-day fallback, Dec 20).

Run directly: python3 tests/test_offline_demo.py
"""

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import agent_run
import web

DOWN_SOURCES = {"olx": lambda q: [], "birbir": lambda q: [], "telegram": lambda q: []}


def _offline_run(params):
    run = agent_run.start_run({**params, "demo": "offline"},
                              sources=DOWN_SOURCES, sync=True)
    assert run["status"] == "done", run["error"]
    return run


def _best(run):
    cards = (run.get("result") or {}).get("cards") or []
    return next((c for c in cards if c.get("status") == "best"), None)


def test_snapshots_file_shape():
    snaps = agent_run.load_snapshots()
    assert set(snaps["cases"]) == {"iphone15", "cobalt", "iphone17"}
    blob = json.dumps(snaps, ensure_ascii=False)
    assert not re.search(r"\+?998\d{9}", blob), "full phone leaked into snapshots"
    for case in snaps["cases"].values():
        for card in (case["result"].get("cards") or []):
            assert card.get("seller_contact") in (None, ""), card
            assert card.get("contact_gated") is True, card


def test_offline_iphone15_complete_and_labeled():
    run = _offline_run({"q": "iPhone 15 Pro Max", "budget_usd": "500",
                        "category": "phone", "must_haves": "256GB"})
    best = _best(run)
    assert best is not None
    assert best["agreed_price_uzs"] == 5_670_000, best
    assert best["savings_uzs"] == 630_000, best
    assert best["commission_uzs"] == 63_000, best
    assert run["result"]["cached_demo"] is True
    assert run["result"]["snapshot"] == "iphone15"
    kinds = [s["kind"] for s in run["steps"]]
    for expected in ("understanding", "searching", "filtering", "asking", "haggling", "card"):
        assert expected in kinds, kinds
    assert all(s["data"].get("cached_demo") is True for s in run["steps"])
    card_step = next(s for s in run["steps"] if s["kind"] == "card")
    assert "Cached demo data" in card_step["detail"], card_step


def test_offline_cobalt_numbers():
    run = _offline_run({"q": "Cobalt", "budget_usd": "9400", "category": "car",
                        "must_haves": "automatic, under 80 ming km, no paint"})
    best = _best(run)
    assert best is not None
    assert best["agreed_price_uzs"] == 112_045_572, best
    assert best["savings_uzs"] == 12_449_508, best
    assert best["agreed_price_uzs"] <= 120_000_000


def test_offline_iphone17_budget_gap():
    run = _offline_run({"q": "iPhone 17 Pro Max", "budget_usd": "500", "category": "phone"})
    gap = run["result"]["budget_gap"]
    assert gap is not None
    assert gap["floor_usd"] == 899 and gap["gap_usd"] == 399, gap
    assert _best(run) is None, "budget-gap case must not fake a best card"


def test_offline_unknown_query_is_honest():
    run = _offline_run({"q": "Samsung Galaxy S23", "budget_usd": "400", "category": "phone"})
    assert run["result"]["cards"] == []
    assert run["result"]["snapshot"] is None
    text = " ".join(s["detail"] for s in run["steps"])
    assert "no result was faked" in text, text


def test_sources_down_without_offline_is_honest_empty():
    run = agent_run.start_run({"q": "iPhone 15 Pro Max", "budget_usd": "500",
                               "category": "phone"},
                              sources=DOWN_SOURCES, sync=True)
    assert run["status"] == "done", run["error"]
    assert run["result"]["funnel"]["seen"] == 0
    assert _best(run) is None
    assert not run["result"].get("cached_demo")


def test_sources_down_env_stub():
    os.environ["SAVDO_SOURCES_DOWN"] = "1"
    try:
        run = agent_run.start_run({"q": "iPhone 15 Pro Max", "budget_usd": "500",
                                   "category": "phone"},
                                  sources={"olx": lambda q: (_ for _ in ()).throw(
                                      AssertionError("source must not be called"))},
                                  sync=True)
        assert run["status"] == "done", run["error"]
        assert run["result"]["funnel"]["seen"] == 0
    finally:
        del os.environ["SAVDO_SOURCES_DOWN"]


def test_offline_env_flag_and_matching():
    assert agent_run.offline_enabled({"demo": "offline"})
    assert not agent_run.offline_enabled({})
    os.environ["SAVDO_DEMO_OFFLINE"] = "1"
    try:
        assert agent_run.offline_enabled({})
    finally:
        del os.environ["SAVDO_DEMO_OFFLINE"]
    assert agent_run.match_snapshot({"q": "Айфон 15 Про Макс"})[0] == "iphone15"
    assert agent_run.match_snapshot({"q": "Cobalt 2024 avtomat 120 mln"})[0] == "cobalt"
    assert agent_run.match_snapshot({"q": "iPhone 17 Pro Max 500$"})[0] == "iphone17"
    assert agent_run.match_snapshot({"q": "rent Tashkent"}) is None


def test_offline_cards_registered_for_demo_pay():
    run = _offline_run({"q": "iPhone 15 Pro Max", "budget_usd": "500", "category": "phone"})
    best = _best(run)
    from search.funnel import demo_pay, get_card
    card = get_card(best["id"])
    assert card is not None
    paid = demo_pay(best["id"])
    assert paid is not None and paid.paid
    assert paid.visible_contact == "via listing link", paid.visible_contact


def test_home_offline_banner_and_results_label():
    home = web.render_home_html("en", offline_demo=True)
    assert "Cached demo data mode" in home
    assert "cached demo data" in home
    # Venue fallback: the offline banner itself carries the proof
    # totals and the recovery doors (proof, 72s video, live channel).
    assert "100 real listings analyzed" in home, "offline proof totals missing"
    assert "79 simulated deals" in home
    assert "$41,431.06 simulated savings" in home
    assert "href='/proof'" in home and "href='/demo'" in home
    assert "72s video" in home
    assert "t.me/savdo_ai_test" in home
    assert "class='offline-proof'" in home
    plain = web.render_home_html("en")
    assert "Cached demo data mode" not in plain
    assert "class='offline-proof'" not in plain
    # A stalled live run must point at the cached fallback in one tap.
    import ui
    assert "/?demo=offline" in ui.JS
    assert "js_agent_offline_hint" in ui.JS
    from i18n import get_strings
    for lang in ("en", "uz", "ru"):
        s = get_strings(lang)
        assert s.get("js_agent_offline_hint"), lang
        assert s.get("js_agent_offline_link"), lang
        assert s.get("offline_proof"), lang
    run = _offline_run({"q": "iPhone 15 Pro Max", "budget_usd": "500", "category": "phone"})
    frag = web._agent_results_fragment(run, "en")
    assert "Cached demo data" in frag
    assert "5,670,000" in frag or "5 670 000" in frag or "5670000" in frag.replace(",", "")


def test_static_fallback_page():
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "static", "offline-fallback.html")
    text = open(path, encoding="utf-8").read()
    for needle in ("Cached demo data", "100", "79", "$41,431.06",
                   "5,670,000", "112,045,572", "12,449,508", "$899", "$399",
                   "simulation", "72-second", "t.me/savdo_ai_test", "/demo",
                   "?demo=offline"):
        assert needle in text, needle
    assert "66-second" not in text and "12,449,510" not in text
    assert "http://" not in text.replace("https://", ""), "fallback must not need network assets"
    assert "<script" not in text and "<link" not in text


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items())
             if n.startswith("test_") and callable(f)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"PASS {name}")
        except AssertionError as exc:
            failed += 1
            print(f"FAIL {name}: {exc}")
    print(f"{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
