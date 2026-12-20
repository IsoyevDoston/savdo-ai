"""MCP server tests. Run: pytest tests/  (or python3 tests/test_mcp.py)

Network is mocked: search sources are injected fixtures.
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import mcp_server
from mcp_server import handle_request
from search import Listing, extract_condition, rank_listings


def _call(method, params=None, req_id=1):
    return handle_request({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}})


def _fixture_ranked():
    listings = [
        Listing(source="olx", title="iPhone 15 Pro Max 256GB ideal",
                url="https://olx.uz/x1", price_usd=470.0, location="Tashkent",
                description="battery 91%, box included"),
        Listing(source="olx", title="iPhone 15 Pro Max ekran singan",
                url="https://olx.uz/x2", price_usd=380.0, location="Bukhara",
                description="oldi oyna sinib qolgan, battery 84%"),
    ]
    for l in listings:
        extract_condition(l)
    return rank_listings(listings, 500, top_n=5)


def test_initialize():
    resp = _call("initialize", {"protocolVersion": "2024-11-05"})
    result = resp["result"]
    assert result["serverInfo"]["name"] == "savdo-ai"
    assert result["capabilities"]["tools"] is not None
    assert result["protocolVersion"] == "2024-11-05"


def test_ping_and_notification():
    assert _call("ping")["result"] == {}
    assert handle_request({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None


def test_tools_list_has_three_tools():
    resp = _call("tools/list")
    names = [t["name"] for t in resp["result"]["tools"]]
    assert names == ["search_listings", "haggle_simulate", "buyer_request_search", "listing_condition",
                     "price_floor", "risk_check", "commission_quote"]
    for tool in resp["result"]["tools"]:
        assert tool["inputSchema"]["type"] == "object"
        assert tool["description"]


def test_tools_call_search_listings_mocked():
    original = mcp_server.search_market
    mcp_server.search_market = lambda q, b, buyer_location="", top_n=5: (_fixture_ranked(), {"olx": 2})
    try:
        resp = _call("tools/call", {
            "name": "search_listings",
            "arguments": {"query": "iPhone 15 Pro Max", "budget_usd": 500},
        })
    finally:
        mcp_server.search_market = original
    result = resp["result"]
    assert result["isError"] is False
    payload = result["structuredContent"]
    assert payload["sources"] == {"olx": 2}
    assert len(payload["results"]) == 2
    assert payload["results"][0]["url"].startswith("https://")
    # Text content carries the same JSON for clients without structuredContent.
    assert json.loads(result["content"][0]["text"])["query"] == "iPhone 15 Pro Max"


def test_haggle_simulate_never_above_max():
    for lang in ("uz", "ru", "en"):
        resp = _call("tools/call", {
            "name": "haggle_simulate",
            "arguments": {
                "listing_title": "iPhone 15 Pro Max 256GB",
                "seller_price_usd": 530,
                "max_price_usd": 500,
                "language": lang,
            },
        })
        payload = resp["result"]["structuredContent"]
        assert payload["simulation"] is True
        assert payload["never_above_max"] is True
        assert all(o <= 500 for o in payload["offers_usd"])
        assert payload["outcome"] in ("ACCEPT", "WALK_AWAY", "HANDOFF", "CONCEDE", "COUNTER")
        assert payload["transcript"]


def test_haggle_simulate_walk_away_when_floor_above_max():
    resp = _call("tools/call", {
        "name": "haggle_simulate",
        "arguments": {
            "listing_title": "BMW X5",
            "seller_price_usd": 30000,
            "max_price_usd": 20000,
            "language": "en",
        },
    })
    payload = resp["result"]["structuredContent"]
    assert payload["outcome"] == "WALK_AWAY"
    assert payload["agreed_price_usd"] is None
    assert all(o <= 20000 for o in payload["offers_usd"])


def test_listing_condition_tool():
    resp = _call("tools/call", {
        "name": "listing_condition",
        "arguments": {"text": "iPhone 15 Pro Max, ekran almashtirilgan, battery 87%, qutisi bor"},
    })
    payload = resp["result"]["structuredContent"]
    assert "display" in payload["damage_flags"]
    assert payload["battery_pct"] == 87
    assert "Display replaced" in payload["condition_notes"]


def test_unknown_tool_and_method():
    resp = _call("tools/call", {"name": "nope", "arguments": {}})
    assert resp["error"]["code"] == -32602
    resp = _call("bogus/method")
    assert resp["error"]["code"] == -32601


def test_tool_error_is_reported_not_raised():
    resp = _call("tools/call", {"name": "search_listings", "arguments": {"query": ""}})
    assert resp["result"]["isError"] is True


def test_http_mcp_endpoint():
    from web import make_server
    import threading
    import urllib.request

    server = make_server(0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/mcp",
            data=json.dumps({"jsonrpc": "2.0", "id": 7, "method": "tools/list"}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode())
        assert data["id"] == 7
        assert len(data["result"]["tools"]) == 7
    finally:
        server.shutdown()


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items()) if name.startswith("test_")]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"PASS {name}")
        except AssertionError as exc:
            failed += 1
            print(f"FAIL {name}: {exc}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
