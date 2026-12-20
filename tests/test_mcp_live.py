"""Live MCP user test: simulates a real MCP client against a running server.

Run against the deployed server:
    SAVDO_BASE_URL=https://savdo-ai-production.up.railway.app python3 tests/test_mcp_live.py

Skips gracefully (exit 0, prints SKIP) when SAVDO_BASE_URL is unset, so the
offline suite stays green. Uses only stdlib.
"""

import json
import os
import re
import sys
import urllib.request

BASE = os.environ.get("SAVDO_BASE_URL", "").rstrip("/")

try:
    import pytest

    pytestmark = pytest.mark.skipif(
        not BASE, reason="SAVDO_BASE_URL not set (live MCP test)"
    )
except ImportError:  # script mode without pytest: __main__ guard below skips
    pytestmark = None

PARTS_RE = re.compile(
    r"запчаст|fara|диск|disk|shina|шина|bumper|бампер|komplekt|комплект|"
    r"parts/accessory|not a car",
    re.IGNORECASE,
)


def _post(payload: dict) -> tuple[int, dict | None]:
    req = urllib.request.Request(
        f"{BASE}/mcp",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read().decode()
        return resp.status, (json.loads(raw) if raw.strip() else None)


def _rpc(method: str, params: dict | None = None, req_id: int = 1) -> dict:
    status, data = _post(
        {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}}
    )
    assert status == 200, f"{method}: HTTP {status}"
    assert data is not None and "result" in data, f"{method}: no result in {data}"
    return data["result"]


def _tool_payload(result: dict) -> dict:
    assert result.get("isError") is False, f"tool error: {result}"
    if result.get("structuredContent"):
        return result["structuredContent"]
    return json.loads(result["content"][0]["text"])


def test_initialize_and_notification():
    result = _rpc(
        "initialize",
        {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "savdo-live-test", "version": "1.0.0"},
        },
    )
    assert result["serverInfo"]["name"] == "savdo-ai"
    assert result["protocolVersion"]
    status, _ = _post({"jsonrpc": "2.0", "method": "notifications/initialized"})
    assert status == 202, f"notification: HTTP {status}"


def test_tools_list_and_ping():
    result = _rpc("tools/list")
    names = [t["name"] for t in result["tools"]]
    assert names == ["search_listings", "haggle_simulate", "buyer_request_search", "listing_condition",
                     "price_floor", "risk_check", "commission_quote"], names
    assert _rpc("ping") == {}


def test_search_iphone_within_budget():
    result = _rpc(
        "tools/call",
        {
            "name": "search_listings",
            "arguments": {"query": "iPhone 15 Pro Max", "budget_usd": 500, "limit": 5},
        },
    )
    payload = _tool_payload(result)
    results = payload["results"]
    assert results, "no iPhone results"
    top = results[0]
    assert top["price_usd"] is not None and top["price_usd"] <= 500.5, top
    assert top["url"].startswith("http"), top
    assert isinstance(top["condition_notes"], list), top
    assert any(r["condition_notes"] for r in results), "no condition notes anywhere"


def test_search_bmw_top_is_not_parts():
    result = _rpc(
        "tools/call",
        {
            "name": "search_listings",
            "arguments": {"query": "BMW", "budget_usd": 20000, "limit": 5},
        },
    )
    payload = _tool_payload(result)
    results = payload["results"]
    assert results, "no BMW results"
    top = results[0]
    assert not PARTS_RE.search(top["title"]), f"top BMW result is parts: {top['title']}"
    assert "parts" not in (top.get("reason") or "").lower(), top


def test_haggle_simulate_never_above_max():
    result = _rpc(
        "tools/call",
        {
            "name": "haggle_simulate",
            "arguments": {
                "listing_title": "iPhone 15 Pro Max 256GB",
                "seller_price_usd": 520,
                "max_price_usd": 500,
                "language": "uz",
            },
        },
    )
    payload = _tool_payload(result)
    assert payload["outcome"], payload
    assert payload["never_above_max"] is True, payload
    assert all(o <= 500 for o in payload["offers_usd"]), payload["offers_usd"]
    assert payload["transcript"], payload


def test_listing_condition_flags():
    result = _rpc(
        "tools/call",
        {
            "name": "listing_condition",
            "arguments": {
                "text": "oldi oyna sinib qogan, battery 82%, kamera ishlamaydi"
            },
        },
    )
    payload = _tool_payload(result)
    assert "display" in payload["damage_flags"], payload
    assert "camera" in payload["damage_flags"], payload
    assert payload["battery_pct"] == 82, payload


if __name__ == "__main__":
    if not BASE:
        print("SKIP test_mcp_live: SAVDO_BASE_URL not set")
        sys.exit(0)
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"PASS {name}")
        except AssertionError as exc:
            failed += 1
            print(f"FAIL {name}: {exc}")
        except Exception as exc:  # network etc: honest failure, not a pass
            failed += 1
            print(f"FAIL {name}: {type(exc).__name__}: {exc}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed against {BASE}")
    sys.exit(1 if failed else 0)
