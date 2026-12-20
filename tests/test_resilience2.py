"""Round-2 resilience: Gemini absent, all sources down, concurrency,
perf budget, page weight. Run directly: python3 tests/test_resilience2.py
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import agent_run
from engine.gemini_writer import GeminiWriter
from search.sources.olx import parse_olx_response
from tests.test_search import OLX_FIXTURE


def _sources(**overrides):
    sources = {
        "olx": lambda q: parse_olx_response(OLX_FIXTURE),
        "birbir": lambda q: [],
        "telegram": lambda q: [],
    }
    sources.update(overrides)
    return sources


def _params():
    return {"q": "iPhone 15 Pro Max", "budget_usd": "500", "category": "phone"}


def test_gemini_absent_falls_back_to_template():
    writer = GeminiWriter(api_key="")
    assert writer.enabled is False
    text, source = writer.write(
        "offer", item="iPhone 15 Pro Max", offer=5500000,
        max_price=6400000, lang="uz",
        template="Assalomu alaykum! iPhone 15 Pro Max uchun 5 500 000 so'm taklif qilaman.",
    )
    assert source == "template"
    assert "5" in text and "500" in text  # price survives humanizing


def test_gemini_network_failure_falls_back():
    def boom(*a, **k):
        raise OSError("network down")

    writer = GeminiWriter(api_key="test-key", http_post=boom)
    text, source = writer.write(
        "offer", item="Cobalt", offer=100000000, max_price=120000000,
        lang="ru", template="Здравствуйте! Предлагаю 100 000 000 сум за Cobalt.",
    )
    assert source == "template"
    assert "100" in text


def test_gemini_overbudget_wording_rejected():
    def liar(url, payload, headers, timeout):
        return {"candidates": [{"content": {"parts": [
            {"text": "Taklif: 9 999 999 so'm beraman!"}]}}]}

    writer = GeminiWriter(api_key="test-key", http_post=liar)
    text, source = writer.write(
        "offer", item="iPhone", offer=5500000, max_price=6400000,
        lang="uz", template="Taklif: 5 500 000 so'm.",
    )
    assert source == "template", "over-budget Gemini wording must be rejected"
    assert "9 999 999" not in text


def test_all_sources_down_honest_empty():
    def down(_q):
        raise RuntimeError("source down")

    run = agent_run.start_run(
        _params(), sources=_sources(olx=down, birbir=down, telegram=down),
        sync=True)
    assert run["status"] in ("done", "error")
    result = run.get("result") or {}
    funnel = result.get("funnel") or {}
    assert funnel.get("seen", 0) == 0
    assert not result.get("best"), "no Best card may appear with zero listings"


def test_birbir_403_style_empty_degrades_to_olx():
    run = agent_run.start_run(_params(), sources=_sources(), sync=True)
    assert run["status"] == "done"
    assert (run["result"].get("funnel") or {}).get("seen", 0) > 0


def test_concurrent_runs_isolated():
    import threading

    results = {}

    def worker(name, q):
        run = agent_run.start_run(
            {"q": q, "budget_usd": "500", "category": "phone"},
            sources=_sources(), sync=True)
        results[name] = run

    threads = [threading.Thread(target=worker, args=(f"r{i}", "iPhone 15 Pro Max"))
               for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert len(results) == 4
    ids = {r["id"] for r in results.values()}
    assert len(ids) == 4, "run ids must be unique under concurrency"
    assert all(r["status"] == "done" for r in results.values())


def test_fixture_run_within_perf_budget():
    started = time.time()
    run = agent_run.start_run(_params(), sources=_sources(), sync=True)
    elapsed = time.time() - started
    assert run["status"] == "done"
    assert elapsed < 10.0, f"fixture run too slow: {elapsed:.1f}s"


def test_homepage_weight_and_no_blocking_external():
    import web

    html = web.render_home() if hasattr(web, "render_home") else None
    if html is None:
        # fall back: build via the page function the handler uses
        html = web._page("t", web._header())
    size = len(html.encode("utf-8"))
    assert size < 400_000, f"homepage shell too heavy: {size} bytes"
    assert "http://cdn" not in html and "https://cdn" not in html


def test_price_band_excludes_bait_and_accessories():
    class Req:
        def budget_usd(self):
            return 500.0

    results = [
        {"title": "iPhone 15 Pro Max 256", "price_usd": 480},
        {"title": "iPhone 15 Pro Max", "price_usd": 520},
        {"title": "iPhone 15 Pro Max", "price_usd": 610},
        {"title": "iPhone 15 Pro Max", "price_usd": 700},
        {"title": "iPhone case cover", "price_usd": 30},
        {"title": "iPhone 15 Pro Max", "price_usd": 120,
         "reason": "Far below market, verify the full price"},
    ]
    band = agent_run._price_band(results, Req())
    assert band is not None
    assert band["min_usd"] == 480 and band["count"] == 4
    assert band["budget_usd"] == 500.0
    assert agent_run._price_band([], Req()) is None


def test_year_before_mln_is_not_part_of_budget():
    from search.normalize import parse_price_text
    from search.requests import BuyerRequest

    usd, uzs = parse_price_text("Malibu 2020 200 mln")
    assert uzs == 200_000_000, f"year leaked into budget: {uzs}"
    usd, uzs = parse_price_text("Cobalt 2024 avtomat 120 mln")
    assert uzs == 120_000_000
    usd, uzs = parse_price_text("6.4 mln")
    assert uzs == 6_400_000
    # Model number before a USD price must not merge into it.
    usd, uzs = parse_price_text("iPhone 15 500$")
    assert usd == 500.0, usd
    usd, uzs = parse_price_text("Samsung S23 400$")
    assert usd == 400.0, usd
    req = BuyerRequest.from_params({"q": "Malibu 2020 200 mln", "lang": "uz"})
    assert req.budget_uzs in (None, 200_000_000), req.budget_uzs
    run = agent_run.start_run({"q": "Malibu 2020 200 mln", "lang": "uz"},
                              sources=_sources(), sync=True)
    assert (run["result"]["request"] or {}).get("budget_uzs") == 200_000_000


def test_rent_free_text_not_misread_as_phone_and_shared_fails():
    from search.characteristics import characteristics_of, classify
    from search.normalize import Listing

    req = agent_run.build_request({"q": "Toshkent Chilonzor 2 xonali 5 mln", "lang": "uz"})
    assert req.category == "rent", req.category
    assert req.rooms == 2 and req.district == "Chilonzor" and req.shared_ok is False
    shared = Listing(
        source="olx", title="Sheriklikka 2 bola kerak",
        url="https://example.invalid/shared", price_uzs=3_000_000,
        location="Toshkent, Chilonzor", description="2 xonali kvartira Chilonzor")
    shared.fill_prices()
    verdict = classify(characteristics_of(shared), req)
    assert verdict.status == "fails" and "shared" in verdict.failed_fields, verdict


def test_battery_minimum_without_percent_sign():
    req = agent_run.build_request({"q": "iPhone 15 Pro Max 256 batareya 90 500$", "lang": "uz"})
    assert req.category == "phone" and req.battery_min_pct == 90, req
    assert req.budget_uzs == 6_400_000, req.budget_uzs


def test_shared_room_request_is_rent_with_shared_ok():
    req = agent_run.build_request({"q": "sheriklikka xona Toshkent 2 mln", "lang": "uz"})
    assert req.category == "rent", req.category
    assert req.shared_ok is True, req
    assert req.budget_uzs == 2_000_000, req.budget_uzs


def test_daily_rental_never_beats_monthly_budget():
    from search.characteristics import characteristics_of, classify
    from search.normalize import Listing

    req = agent_run.build_request({"q": "sheriklikka xona Toshkent 2 mln", "lang": "uz"})
    daily = Listing(
        source="olx", title="Hostel/kunlik kvartira/mehmonxona",
        url="https://example.invalid/daily", price_uzs=50_000,
        location="Toshkent", description="kunlik ijara, sutka 50 000")
    daily.fill_prices()
    verdict = classify(characteristics_of(daily), req)
    assert verdict.status == "fails" and "daily_rental" in verdict.failed_fields, verdict
    daily_req = agent_run.build_request({"q": "kunlik kvartira Toshkent 200 ming", "lang": "uz"})
    assert daily_req.daily_ok is True
    assert "daily_rental" not in classify(characteristics_of(daily), daily_req).failed_fields


def test_storage_slash_does_not_merge_into_usd_budget():
    from search.normalize import parse_price_text

    usd, uzs = parse_price_text("Samsung Galaxy S23 12/256 400$")
    assert usd == 400.0, usd
    req = agent_run.build_request({"q": "Samsung Galaxy S23 12/256 400$", "lang": "en"})
    assert req.category == "phone" and req.budget_uzs == 5_120_000, req.budget_uzs
    assert req.storage_gb == 256 and req.ram_gb == 12, req


def test_run_store_bounded():
    for _ in range(agent_run._MAX_RUNS + 5):
        agent_run.start_run(_params(), sources=_sources(), sync=True)
    assert len(agent_run._RUNS) <= agent_run._MAX_RUNS


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items())
             if n.startswith("test_") and callable(f)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"PASS {name}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"FAIL {name}: {exc!r}")
    print(f"{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
