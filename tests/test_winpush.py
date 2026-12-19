"""Win-push tests: counters, waitlist, feedback, cache, pages, i18n.

Runnable with plain python3 (repo pattern) or pytest.
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ["SAVDO_DATA_DIR"] = tempfile.mkdtemp(prefix="savdo-test-")

import stats
import web
from i18n import get_strings


def _fake_search(query, budget, buyer_location=""):
    from search.condition import extract_condition
    from search.normalize import Listing
    from search.rank import rank_listings

    listings = [
        Listing(source="olx", title="iPhone 15 Pro Max 256GB", price_usd=492.19,
                price_uzs=6300000, url="https://example.com/a", location="Tashkent",
                description="Battery 91%, ideal"),
        Listing(source="olx", title="iPhone 15 Pro Max bypass", price_usd=312.5,
                price_uzs=4000000, url="https://example.com/b", location="Tashkent",
                description="iCloud bypass"),
    ]
    for listing in listings:
        extract_condition(listing)
    return rank_listings(listings, budget, buyer_location=buyer_location, query=query), {"olx": 2, "birbir": 0, "telegram": 0}


def test_counters_bump_and_read():
    before = stats.counters()["searches"]
    stats.bump("searches")
    assert stats.counters()["searches"] == before + 1


def test_waitlist_add_and_dedupe():
    total, added = stats.add_waitlist("@mentor1", "Mentor")
    assert added and total >= 1
    total2, added2 = stats.add_waitlist("@mentor1")
    assert not added2 and total2 == total
    try:
        stats.add_waitlist("")
        raise AssertionError("empty contact must raise")
    except ValueError:
        pass


def test_feedback_store_and_summary():
    stats.add_feedback(5, "flags helped", "")
    stats.add_feedback(4, "", "haggle button hard to find")
    s = stats.feedback_summary()
    assert s["count"] >= 2 and 4.0 <= s["avg_rating"] <= 5.0
    try:
        stats.add_feedback(9)
        raise AssertionError("rating 9 must raise")
    except ValueError:
        pass


def test_cache_second_call_is_cached():
    web._CACHE.clear()
    calls = {"n": 0}

    def counting(query, budget, buyer_location=""):
        calls["n"] += 1
        return _fake_search(query, budget, buyer_location)

    orig = web.search_market
    web.search_market = counting
    try:
        p1 = web.search_payload("iPhone 15 Pro Max", "500")
        p2 = web.search_payload("iPhone 15 Pro Max", "500")
    finally:
        web.search_market = orig
    assert calls["n"] == 1, "second call must come from cache"
    assert p1["cached"] is False and p2["cached"] is True
    assert p2["results"], "cached payload keeps results"


def test_mentors_pitch_routes_redirect_home():
    import threading
    import urllib.request

    server = web.make_server(0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        for path in ("/mentors", "/pitch"):
            with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=20) as resp:
                body = resp.read().decode("utf-8", "replace")
            assert "We find it. We haggle." in body, path
            assert "Test Savdo in 2 minutes" not in body, path
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/proof", timeout=20) as resp:
            assert resp.status == 200
            assert "proof-card" in resp.read().decode("utf-8", "replace")
    finally:
        server.shutdown()


def test_pitch_page_content():
    import pages

    html_out = pages.render_pitch(web._page, web._header)
    for needle in ("3-minute pitch", "Judge Q", "never overspending", "David", "Rustam", "Shohjahon"):
        assert needle in html_out, needle


def test_demo_page_and_transcript():
    import pages

    payload = web.search_payload("iPhone 15 Pro Max", "500", search_fn=_fake_search)
    pick = pages._pick_clean(payload["results"])
    assert pick and pick["price_usd"] == 492.19, "clean pick skips the bypass listing"
    haggle = web.haggle_demo_payload(pick["title"], str(pick["price_usd"]), "500", "uz")
    html_out = pages.render_demo(web._page, web._header, payload, haggle, replay=False)
    for needle in ("Guided demo", "Step 1", "Step 4", "Download the replay transcript"):
        assert needle in html_out, needle
    transcript = pages.demo_transcript(haggle)
    assert "Savdo AI demo transcript" in transcript and "Outcome:" in transcript


def test_demo_replay_fallback():
    import pages

    empty = {"query": "iPhone 15 Pro Max", "budget_usd": 500, "sources": {"olx": 0}, "results": []}
    haggle = web.haggle_demo_payload(pages.FIXTURE["title"], str(pages.FIXTURE["price_usd"]), "500", "uz")
    html_out = pages.render_demo(web._page, web._header, empty, haggle, replay=True)
    assert "Replay mode" in html_out


def test_pitch_page_content():
    import pages

    html_out = pages.render_pitch(web._page, web._header)
    for needle in ("3-minute pitch", "Judge Q", "never overspending", "David", "Rustam", "Shohjahon"):
        assert needle in html_out, needle


def test_feedback_page_content():
    import pages

    html_out = pages.render_feedback(web._page, web._header)
    assert "What worked?" in html_out and "What confused you?" in html_out
    done = pages.render_feedback(web._page, web._header, done=True)
    assert "Thank you" in done


def test_lang_toggle_strings():
    assert get_strings("uz")["find"] == "Topish"
    assert get_strings("ru")["find"] == "Найти"
    assert get_strings("xx")["find"] == "Find it"
    home_uz = web.render_home_html("uz")
    assert "Nima qidiryapsiz?" in home_uz and "Erta kirishga" in home_uz
    home_ru = web.render_home_html("ru")
    assert "Что ищете?" in home_ru


def test_home_has_counters_waitlist_telegram():
    home = web.render_home_html("en")
    for needle in ("searches run", "Join early access", "Use Savdo in Telegram",
                   "t.me/savdo_ai_bot", "/proof", "/demo", "Savdo Coins", "wordmark"):
        assert needle in home, needle
    assert "/mentors" not in home and "/pitch" not in home
    assert "Zero to One" not in home and "Hackathon" not in home


def test_results_have_share_buttons():
    payload = web.search_payload("iPhone 15 Pro Max", "500", search_fn=_fake_search)
    html_out = web.render_results_html(payload)
    assert "Copy link" in html_out and "Share to Telegram" in html_out
    assert "Live results, fetched just now." in html_out
    payload["cached"] = True
    payload["cached_age_s"] = 300
    html_cached = web.render_results_html(payload)
    assert "Cached results, refreshed 5 min ago" in html_cached


if __name__ == "__main__":
    fns = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    failed = 0
    for name, fn in fns:
        try:
            fn()
            print(f"PASS {name}")
        except Exception as exc:
            failed += 1
            print(f"FAIL {name}: {exc}")
    print(f"\n{len(fns) - failed}/{len(fns)} passed")
    raise SystemExit(1 if failed else 0)
