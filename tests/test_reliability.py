"""Reliability: source timeouts/retries, run deadline, watchdog,
activity endpoint, pipeline100 proof rendering, cache warming.

Run directly: python3 tests/test_reliability.py
"""

import json
import os
import sys
import tempfile
import threading
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import agent_run
import pages
import web
from search.sources.olx import parse_olx_response
from tests.test_search import OLX_FIXTURE


def _fixture_sources(**overrides):
    sources = {
        "olx": lambda q: parse_olx_response(OLX_FIXTURE),
        "birbir": lambda q: [],
        "telegram": lambda q: [],
    }
    sources.update(overrides)
    return sources


def _iphone_params():
    return {"q": "iPhone 15 Pro Max", "budget_usd": "500", "category": "phone",
            "lang": "en"}


def test_slow_source_times_out_and_run_continues():
    old = agent_run.SOURCE_TIMEOUT_S
    agent_run.SOURCE_TIMEOUT_S = 0.2
    try:
        def slow(_q):
            time.sleep(3)
            return parse_olx_response(OLX_FIXTURE)

        started = time.time()
        run = agent_run.start_run(_iphone_params(),
                                  sources=_fixture_sources(olx=slow), sync=True)
        elapsed = time.time() - started
    finally:
        agent_run.SOURCE_TIMEOUT_S = old
    assert run["status"] == "done", run["error"]
    assert elapsed < 2.5, f"run blocked on slow source: {elapsed:.2f}s"
    slow_steps = [s for s in run["steps"] if s["data"].get("timed_out")]
    assert len(slow_steps) == 1, run["steps"]
    assert "source slow, continuing" in slow_steps[0]["title"]
    assert slow_steps[0]["kind"] == "searching"
    assert run["result"]["sources"]["olx"] == 0
    assert run["finished_at"] is not None


def test_source_exception_retried_once_then_succeeds():
    calls = {"n": 0}

    def flaky(_q):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("source down")
        return parse_olx_response(OLX_FIXTURE)

    run = agent_run.start_run(_iphone_params(),
                              sources=_fixture_sources(olx=flaky), sync=True)
    assert run["status"] == "done", run["error"]
    assert calls["n"] == 2, calls
    assert run["result"]["sources"]["olx"] >= 1


def test_source_exception_twice_gives_honest_zero():
    calls = {"n": 0}

    def dead(_q):
        calls["n"] += 1
        raise RuntimeError("source down")

    run = agent_run.start_run(_iphone_params(),
                              sources=_fixture_sources(olx=dead), sync=True)
    assert run["status"] == "done", run["error"]
    assert calls["n"] == 2, calls  # exactly one retry, no loop
    assert run["result"]["sources"]["olx"] == 0


def test_run_deadline_finishes_with_partial_results():
    old = agent_run.RUN_DEADLINE_S
    agent_run.RUN_DEADLINE_S = 0.0  # already past deadline at first haggle
    try:
        run = agent_run.start_run(_iphone_params(),
                                  sources=_fixture_sources(), sync=True)
    finally:
        agent_run.RUN_DEADLINE_S = old
    assert run["status"] == "done", run["error"]
    partial = [s for s in run["steps"] if s["data"].get("partial")]
    assert len(partial) == 1, [s["title"] for s in run["steps"]]
    assert "partial results" in partial[0]["title"]
    assert run["result"] is not None and "search" in run["result"]
    assert run["finished_at"] is not None


def test_watchdog_marks_stale_run_as_error():
    run = agent_run._new_run(_iphone_params())
    run["started_at"] = time.time() - (agent_run.STALE_AFTER_S + 30)
    got = agent_run.get_run(run["id"])
    assert got["status"] == "error", got["status"]
    assert "timed out" in (got["error"] or "")
    assert got["finished_at"] is not None
    assert got["steps"][-1]["kind"] == "error"
    # a fresh running run is left alone
    fresh = agent_run._new_run(_iphone_params())
    assert agent_run.get_run(fresh["id"])["status"] == "running"


def test_activity_payload_shape():
    run = agent_run.start_run(_iphone_params(),
                              sources=_fixture_sources(), sync=True)
    assert run["status"] == "done", run["error"]
    payload = web.activity_payload()
    assert "runs" in payload and "pipeline" in payload
    assert payload["runs"], "completed run missing from activity"
    top = payload["runs"][0]
    # Judge simulation Dec 20: the public activity payload must not
    # expose run ids (they fetch full runs) or raw user queries.
    assert "id" not in top and "query" not in top
    assert top["finished_at"] is not None
    assert top["age_s"] is not None and top["age_s"] >= 0
    assert set(top["funnel"]) >= {"seen", "text_match", "agreed"}
    assert "best_savings_usd" in top and "best_savings_uzs" in top
    assert top["summary"]


def test_activity_http_endpoint():
    server = web.make_server(0)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/activity", timeout=10) as r:
            body = json.loads(r.read())
        assert isinstance(body["runs"], list) and len(body["runs"]) <= 8
        assert "pipeline" in body
    finally:
        server.shutdown()


def _pipeline_fixture(n=15):
    items = []
    for rank in range(n, 0, -1):  # reversed: renderer must sort by rank
        items.append({
            "id": f"it{rank}", "request_id": "r1", "request_label": "iPhone 15 Pro Max",
            "title": f"Listing rank {rank}", "url": "https://www.olx.uz/",
            "source": "OLX", "location": "Tashkent",
            "price_uzs": 6_500_000, "price_usd": 510,
            "chars_line": "256 GB, battery 91%", "condition_notes": ["Battery 91%"],
            "damage_flags": [], "verdict": "matches", "missing_fields": [],
            "phone_masked": "+998 90 *** ** 12",
            "first_message_uz": "Assalomu alaykum, sotiladimi?",
            "opening_offer_uzs": 5_500_000, "max_offer_uzs": 6_370_000,
            "simulation": {
                "outcome": "agreed", "agreed_price_uzs": 6_000_000,
                "savings_uzs": 500_000, "commission_uzs": 50_000,
                "transcript": [["bot", "Salom!"], ["seller", "Bo'ladi"]],
            },
            "priority_score": 100 - rank, "priority_rank": rank,
        })
    return {
        "generated_at": "2026-12-20T00:00:00+05:00",
        "totals": {"analyzed": 100, "deals": 42, "walk_aways": 30,
                   "unconfirmed": 12, "filter_fails": 16, "with_phone_masked": 80,
                   "total_savings_uzs": 21_000_000, "total_savings_usd": 1648,
                   "total_commission_uzs": 2_100_000, "queue_ready": 42},
        "requests": [{"id": "r1", "label": "iPhone 15 Pro Max",
                      "summary": "iPhone 15 Pro Max, $500", "budget_uzs": 6_370_000,
                      "analyzed": 100, "deals": 42, "total_savings_uzs": 21_000_000}],
        "items": items,
    }


def _render_proof_with_env(path):
    old = os.environ.get("SAVDO_PIPELINE100")
    os.environ["SAVDO_PIPELINE100"] = path
    try:
        return pages.render_proof(lambda title, body: body, lambda: "<header></header>")
    finally:
        if old is None:
            os.environ.pop("SAVDO_PIPELINE100", None)
        else:
            os.environ["SAVDO_PIPELINE100"] = old


def test_proof_renders_pipeline100_top12():
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(_pipeline_fixture(), f)
        path = f.name
    try:
        out = _render_proof_with_env(path)
    finally:
        os.unlink(path)
    assert out.count("proof-card") == 12, out.count("proof-card")
    assert "100" in out and "42" in out  # analyzed + deals band
    assert "$1,648" in out  # total savings band
    assert "Engine simulation on a real listing" in out
    assert "live outreach in progress" in out
    # sorted by priority_rank: rank 1 card first, rank 15 not shown
    assert out.index("Listing rank 1<") < out.index("Listing rank 12<")
    assert "Listing rank 13" not in out
    assert "+998 90 *** ** 12" in out


def test_proof_falls_back_without_pipeline100():
    out = _render_proof_with_env("/nonexistent/pipeline100.json")
    assert "proof-card" in out  # old proof_listings.json rendering
    assert "100 real listings" not in out
    assert pages.load_pipeline100("/nonexistent/pipeline100.json") is None


def test_warm_cache_prefills_search_cache():
    calls = []

    def fake_search(query, budget, buyer_location="", top_n=12):
        calls.append(query)
        return [], {"olx": 0, "birbir": 0, "telegram": 0}

    old = web.search_market
    web.search_market = fake_search
    web._CACHE.clear()
    try:
        rows = web.warm_cache(run_agent=False)
        assert len(rows) == 3 and all(r["ok"] for r in rows), rows
        assert all("seconds" in r for r in rows)
        assert calls == [q for q, _b in web.DEMO_WARM_QUERIES], calls
        # second lookup is served from the warmed cache
        again = web.search_payload("iPhone 15 Pro Max", "500")
        assert again["cached"] is True
        assert len(calls) == 3
    finally:
        web.search_market = old
        web._CACHE.clear()


def test_public_run_exposes_timestamps():
    run = agent_run.start_run(_iphone_params(),
                              sources=_fixture_sources(), sync=True)
    pub = agent_run.public_run(run)
    assert pub["started_at"] and pub["finished_at"]
    assert pub["finished_at"] >= pub["started_at"]
    assert pub["status"] == "done" and pub["steps"]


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
        except Exception as exc:  # surface unexpected errors as failures
            failed += 1
            print(f"FAIL {name}: {type(exc).__name__}: {exc}")
    print(f"\n{len(fns) - failed}/{len(fns)} passed")
    sys.exit(1 if failed else 0)


def test_http11_no_truncation_under_hammer():
    """Regression (Dec 20): HTTP/1.0 close raced the edge proxy and
    truncated MCP bodies. Handler must be HTTP/1.1, unbuffered, flush."""
    assert web.Handler.protocol_version == "HTTP/1.1"
    assert web.Handler.wbufsize == 0
    import threading, urllib.request
    srv = web.make_server(0)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True); t.start()
    try:
        for i in range(30):
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/mcp",
                data=json.dumps({"jsonrpc": "2.0", "id": i, "method": "tools/list"}).encode(),
                headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=15) as resp:
                raw = resp.read()
                assert int(resp.headers["Content-Length"]) == len(raw)
                assert json.loads(raw)["result"]["tools"]
    finally:
        srv.shutdown(); srv.server_close()
