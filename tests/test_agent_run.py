"""Agent Console run API: step log correctness on real-case shapes.

Run directly: python3 tests/test_agent_run.py
"""

import json
import os
import sys
import threading
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import agent_run
import web
from search.sources.olx import parse_olx_response
from tests.test_search import OLX_FIXTURE


def _sources():
    return {
        "olx": lambda q: parse_olx_response(OLX_FIXTURE),
        "birbir": lambda q: [],
        "telegram": lambda q: [],
    }


def _run(params):
    run = agent_run.start_run(params, sources=_sources(), sync=True)
    assert run["status"] == "done", run["error"]
    return run


def _kinds(run):
    return [s["kind"] for s in run["steps"]]


def test_iphone15_case_step_log():
    run = _run({"q": "iPhone 15 Pro Max", "budget_usd": "500", "category": "phone"})
    kinds = _kinds(run)
    for expected in ("understanding", "searching", "filtering", "asking", "haggling", "card"):
        assert expected in kinds, kinds
    filt = next(s for s in run["steps"] if s["kind"] == "filtering")
    assert filt["data"]["seen"] >= 1 and filt["data"]["text_match"] >= 1
    hag = next(s for s in run["steps"] if s["kind"] == "haggling")
    assert hag["data"]["over_budget_offers"] == 0
    budget_uzs = hag["data"]["budget_uzs"]
    for h in hag["data"]["haggles"]:
        if h["agreed_price_uzs"]:
            assert h["agreed_price_uzs"] <= budget_uzs, h
    assert run["result"]["funnel"]["seen"] >= 1


def test_cobalt_case_budget_and_filter():
    run = _run({
        "q": "Cobalt", "category": "car", "make": "Chevrolet", "model": "Cobalt",
        "year_min": "2019", "year_max": "2022", "max_mileage_km": "80",
        "transmission": "automatic", "fuel": "petrol", "paint": "any",
        "city": "Tashkent", "budget": "120", "lang": "uz",
    })
    und = run["steps"][0]
    assert und["data"]["category"] == "car"
    assert und["data"]["budget_usd"] and 9000 < und["data"]["budget_usd"] < 10000
    hag = next(s for s in run["steps"] if s["kind"] == "haggling")
    assert hag["data"]["over_budget_offers"] == 0


def test_iphone17_gap_case():
    run = _run({"q": "iPhone 17 Pro Max", "budget_usd": "500", "category": "phone"})
    search = run["result"]["search"]
    assert search["budget_usd"] == 500
    # gap logic: floor from credible listings; fixture pool may be thin,
    # but the agent must never agree above the $500 budget.
    hag = next(s for s in run["steps"] if s["kind"] == "haggling")
    assert hag["data"]["over_budget_offers"] == 0
    floor = web._market_floor(search["results"])
    if floor is not None:
        assert floor > 0


def test_card_math_consistent():
    run = _run({"q": "iPhone 15 Pro Max", "budget_usd": "500", "category": "phone"})
    for card in run["result"]["cards"]:
        if card["agreed_price_uzs"] and card["seller_price_uzs"]:
            assert card["savings_uzs"] == max(
                0, card["seller_price_uzs"] - card["agreed_price_uzs"])
            expected_commission = round(card["savings_uzs"] * 0.10 / 1000) * 1000
            assert abs(card["commission_uzs"] - expected_commission) <= 1000


def test_agent_http_endpoints():
    server = web.make_server(0)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/agent/run",
            data=json.dumps({"q": "iPhone 15 Pro Max", "budget_usd": "500"}).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=10) as r:
            body = json.loads(r.read())
        assert body["id"]
        run = agent_run.get_run(body["id"])
        assert run is not None
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/agent/run/{body['id']}", timeout=10) as r:
            got = json.loads(r.read())
        assert got["id"] == body["id"] and "steps" in got
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/agent/run/nope", timeout=10) as r:
            assert False, "expected 404"
    except urllib.error.HTTPError as exc:
        assert exc.code == 404
    finally:
        server.shutdown()


if __name__ == "__main__":
    fns = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    failed = 0
    for name, fn in fns:
        try:
            fn()
            print(f"PASS {name}")
        except AssertionError as exc:
            failed += 1
            print(f"FAIL {name}: {exc}")
    print(f"\n{len(fns) - failed}/{len(fns)} passed")
    sys.exit(1 if failed else 0)
