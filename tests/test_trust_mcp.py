"""Buyer-trust + MCP expansion tests (risk.py, price_floor, risk_check,
commission_quote). Run: python3 tests/test_trust_mcp.py

Live check after deploy (parent runs this once Railway has the new build):
  python3 tests/test_trust_mcp.py --live https://savdo-ai-production.up.railway.app/mcp
It POSTs tools/list + one valid and one invalid call per new tool and
prints the shapes. It never messages a seller; price_floor/risk_check
are read-only and commission_quote takes no payment.
"""

import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import mcp_server
from mcp_server import handle_request
from search import Listing, extract_condition, rank_listings
from search.risk import (
    REASON_CODES,
    explain_risk,
    pool_stats_from_results,
    risk_score,
    scam_warnings,
    why_best,
)


def _call_tool(name, arguments, req_id=1):
    resp = handle_request({
        "jsonrpc": "2.0", "id": req_id, "method": "tools/call",
        "params": {"name": name, "arguments": arguments},
    })
    return resp["result"]


def _structured(name, arguments):
    result = _call_tool(name, arguments)
    assert result["isError"] is False, result
    return result["structuredContent"]


def _clean_listing():
    listing = Listing(
        source="olx", title="iPhone 15 Pro Max 256GB ideal holatda",
        url="https://olx.uz/clean", price_usd=470.0, location="Tashkent",
        description="Battery 91%, quti va hujjatlari bor, kafolat bor, "
                    "ekran va korpusda chiziq yo'q, tekshirib olishingiz mumkin.",
    )
    return extract_condition(listing)


def _scammy_listing():
    listing = Listing(
        source="olx", title="iPhone 15 Pro Max arzon shoshiling",
        url="https://olx.uz/scam", price_usd=180.0, location="Tashkent",
        description="Oldindan to'lov kerak, karta orqali yuboring. "
                    "Faqat bugun, telegramda yozing.",
    )
    return extract_condition(listing)


POOL = {"floor_usd": 450.0, "median_usd": 520.0, "pool_size": 12}


# ------------------------------------------------------------------ risk

def test_clean_listing_is_low_risk():
    risk = risk_score(_clean_listing(), POOL)
    assert risk["level"] == "low", risk
    assert risk["score"] < 25
    assert risk["reasons"] == [], risk


def test_too_cheap_prepayment_listing_is_high_risk():
    risk = risk_score(_scammy_listing(), POOL)
    assert risk["level"] == "high", risk
    assert risk["score"] >= 55
    for code in ("too_cheap_vs_floor", "price_far_below_pool_median", "prepayment_language"):
        assert code in risk["reasons"], risk


def test_flagged_condition_reuses_condition_flags():
    listing = Listing(
        source="olx", title="iPhone 13 bypass", url="https://olx.uz/bp",
        price_usd=300.0,
        description="iCloud bor, bypass qilingan, batareya 85%, quti bor, "
                    "boshqa muammo yo'q, tekshirib oling.",
    )
    extract_condition(listing)
    risk = risk_score(listing, POOL)
    assert "flagged_condition" in risk["reasons"], risk


def test_missing_fields_degrade_gracefully():
    # A bare dict with no photo/seller/description fields must not
    # invent photo, new-seller or vague-description reasons.
    risk = risk_score({"title": "iPhone 15", "price_usd": 500.0}, POOL)
    for code in ("no_photos_or_stock_photos", "new_seller_signals", "vague_description"):
        assert code not in risk["reasons"], risk


def test_photo_and_seller_fields_when_present():
    base = {"title": "iPhone 15", "description": "Battery 90%, box bor, "
            "kafolat bor, holati yaxshi, tekshirib oling.", "price_usd": 500.0}
    risk = risk_score({**base, "photo_count": 0, "seller_age_days": 3}, POOL)
    assert "no_photos_or_stock_photos" in risk["reasons"], risk
    assert "new_seller_signals" in risk["reasons"], risk
    risk_ok = risk_score({**base, "photo_count": 6, "seller_age_days": 400}, POOL)
    assert "no_photos_or_stock_photos" not in risk_ok["reasons"]
    assert "new_seller_signals" not in risk_ok["reasons"]


def test_vague_description_flagged():
    listing = Listing(source="olx", title="iPhone 15", url="https://olx.uz/v",
                      price_usd=500.0, description="sotiladi")
    extract_condition(listing)
    assert "vague_description" in risk_score(listing, POOL)["reasons"]


def test_explanations_exist_in_three_languages():
    for lang in ("uz", "ru", "en"):
        lines = explain_risk(list(REASON_CODES), lang)
        assert len(lines) == len(REASON_CODES), (lang, lines)
        assert all(len(s) > 20 for s in lines)
    # Unknown codes are skipped, not crashed on.
    assert explain_risk(["nonsense"], "uz") == []


def test_scam_warnings_cover_three_patterns():
    warnings = scam_warnings(_scammy_listing(), "uz", POOL)
    assert len(warnings) == 3, warnings  # prepayment + too-cheap + off-platform
    assert scam_warnings(_clean_listing(), "en", POOL) == []
    ru = scam_warnings({"title": "iPhone", "description": "Нужна предоплата, скинь на карту"}, "ru")
    assert len(ru) == 1 and "предоплат" in ru[0].lower()


def test_pool_stats_from_results():
    listings = [_clean_listing(), _scammy_listing()]
    for i, price in enumerate((480.0, 500.0, 520.0, 540.0)):
        listings.append(extract_condition(Listing(
            source="olx", title=f"iPhone 15 Pro Max {i}", url=f"https://olx.uz/p{i}",
            price_usd=price, description="battery 90%, box included, warranty")))
    from search import ranked_to_dicts
    stats = pool_stats_from_results(ranked_to_dicts(rank_listings(listings, 600, top_n=10)))
    assert stats["pool_size"] >= 5
    assert stats["floor_usd"] and stats["floor_usd"] >= 450
    assert stats["median_usd"]


# ------------------------------------------------------------------ why_best

def _best_card():
    return {
        "title": "iPhone 15 Pro Max 256GB", "status": "best", "outcome": "agreed",
        "seller_price_uzs": 6_400_000, "agreed_price_uzs": 6_000_000,
        "savings_uzs": 400_000, "matched_count": 3, "characteristics_total": 4,
        "missing_fields": ["battery_pct"],
        "risk": {"score": 5, "level": "low", "reasons": []},
        "simulated_haggle": True,
    }


def test_why_best_mentions_matches_and_unconfirmed():
    alt = {"title": "iPhone 15 Pro Max", "status": "backup", "outcome": "agreed",
           "agreed_price_uzs": 6_200_000, "seller_price_uzs": 6_500_000}
    lines = why_best(_best_card(), [alt], "en")
    joined = " ".join(lines)
    assert "cheapest of the confirmed" in joined, lines
    assert "3 of 4" in joined, lines
    assert "400 000" in joined, lines
    assert "low" in joined, lines
    assert "battery_pct" in joined, lines
    assert "simulated" in joined, lines


def test_why_best_in_uz_and_ru():
    for lang in ("uz", "ru"):
        lines = why_best(_best_card(), [], lang)
        assert len(lines) >= 4, (lang, lines)
        assert any("3" in s and "4" in s for s in lines), lines


def test_why_best_all_confirmed_and_no_false_cheapest():
    card = _best_card()
    card["matched_count"] = 4
    card["missing_fields"] = []
    cheaper_alt = {"status": "backup", "outcome": "agreed", "agreed_price_uzs": 5_900_000}
    lines = why_best(card, [cheaper_alt], "en")
    joined = " ".join(lines)
    assert "cheapest" not in joined, lines  # a cheaper alternative exists
    assert "Nothing is left unconfirmed" in joined or "nothing is left" in joined.lower(), lines


# ------------------------------------------------------------------ MCP tools

def test_tools_list_has_seven_tools():
    resp = handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
    names = [t["name"] for t in resp["result"]["tools"]]
    assert names == ["search_listings", "haggle_simulate", "buyer_request_search",
                     "listing_condition", "price_floor", "risk_check", "commission_quote"], names


def test_risk_check_valid_input():
    payload = _structured("risk_check", {
        "title": "iPhone 15 Pro Max arzon",
        "description": "Oldindan to'lov kerak, karta orqali yuboring",
        "price_usd": 180, "floor_usd": 450, "median_usd": 520, "pool_size": 12,
        "lang": "en",
    })
    assert payload["level"] == "high", payload
    assert "prepayment_language" in payload["reasons"]
    assert payload["explanations"] and payload["warnings"]
    assert payload["risk"]["score"] == payload["score"]


def test_risk_check_clean_input_low():
    payload = _structured("risk_check", {
        "title": "iPhone 15 Pro Max 256GB ideal",
        "description": "Battery 91%, quti bor, kafolat bor, tekshirib oling, "
                       "ekran korpus toza, hamma narsa ishlaydi.",
        "price_usd": 470, "floor_usd": 450, "median_usd": 520, "pool_size": 12,
        "photo_count": 5, "seller_age_days": 300, "lang": "uz",
    })
    assert payload["level"] == "low", payload
    assert payload["warnings"] == []


def test_risk_check_invalid_input_structured_error():
    result = _call_tool("risk_check", {"price_usd": 100})
    assert result["isError"] is True
    err = result["structuredContent"]["error"]
    assert err["code"] == "invalid_input" and err["tool"] == "risk_check"
    assert "title or description" in err["message"]
    assert result["content"][0]["text"].startswith("Error:")


def test_commission_quote_uzs_and_usd(monkeypatch):
    # Lead-gen pivot: fee off by default, buyers pay 0.
    payload = _structured("commission_quote", {
        "listing_price": 6_400_000, "agreed_price": 6_000_000, "currency": "uzs",
    })
    assert payload["savings_uzs"] == 400_000
    assert payload["commission_uzs"] == 0
    assert payload["fee_mode"] == "off"
    assert payload["buyer_total_uzs"] == 6_000_000
    assert "free for buyers" in payload["note"]
    usd = _structured("commission_quote", {
        "listing_price_usd": 500, "agreed_price_usd": 470,
    })
    assert usd["currency_in"] == "usd"
    assert usd["savings_usd"] > 0 and usd["commission_uzs"] == 0
    # FEE_MODE=on restores the old 10% demo quote.
    monkeypatch.setenv("FEE_MODE", "on")
    on = _structured("commission_quote", {
        "listing_price": 6_400_000, "agreed_price": 6_000_000, "currency": "uzs",
    })
    assert on["commission_uzs"] == 40_000
    assert on["buyer_total_uzs"] == 6_040_000
    assert "Demo quote" in on["note"]


def test_commission_quote_no_savings_and_errors():
    flat = _structured("commission_quote", {
        "listing_price": 500, "agreed_price": 520, "currency": "usd",
    })
    assert flat["savings_uzs"] == 0 and flat["commission_uzs"] == 0
    missing = _call_tool("commission_quote", {"listing_price": 500})
    assert missing["isError"] is True
    assert missing["structuredContent"]["error"]["code"] == "invalid_input"
    negative = _call_tool("commission_quote", {"listing_price": -5, "agreed_price": 100})
    assert negative["isError"] is True


def test_price_floor_with_mocked_search():
    listings = [_clean_listing()]
    for i, price in enumerate((480.0, 500.0, 520.0, 540.0, 560.0)):
        listings.append(extract_condition(Listing(
            source="olx", title=f"iPhone 15 Pro Max {i}", url=f"https://olx.uz/f{i}",
            price_usd=price, description="battery 90%, box included, warranty")))
    ranked = rank_listings(listings, 500, top_n=10)
    original = mcp_server.search_market
    mcp_server.search_market = lambda q, b, buyer_location="", top_n=10: (ranked, {"olx": len(ranked)})
    try:
        payload = _structured("price_floor", {"query": "iPhone 15 Pro Max", "budget_usd": 400})
        assert payload["floor_usd"] == 470.0, payload
        assert payload["gap_usd"] == 70.0
        assert payload["within_budget"] is False
        no_budget = _structured("price_floor", {"query": "iPhone 15 Pro Max"})
        assert no_budget["gap_usd"] is None and no_budget["floor_usd"] == 470.0
        bad = _call_tool("price_floor", {"budget_usd": 400})
        assert bad["isError"] is True
        assert bad["structuredContent"]["error"]["code"] == "invalid_input"
    finally:
        mcp_server.search_market = original


def test_existing_tools_still_answer():
    payload = _structured("listing_condition", {"text": "iPhone 13, ekran singan, battery 84%"})
    assert "display" in payload["damage_flags"]
    assert payload["battery_pct"] == 84


# ------------------------------------------------------------------ live mode

def _live(url: str) -> int:
    def post(body):
        req = urllib.request.Request(
            url, data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode())

    tools = post({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
    names = [t["name"] for t in tools["result"]["tools"]]
    print("tools:", names)
    assert len(names) == 7, names
    calls = [
        ("price_floor", {"query": "iPhone 15 Pro Max", "budget_usd": 500}),
        ("risk_check", {"title": "iPhone 15 Pro Max", "description": "Oldindan to'lov, karta orqali yuboring",
                        "price_usd": 180, "floor_usd": 450, "lang": "uz"}),
        ("commission_quote", {"listing_price": 6400000, "agreed_price": 6000000}),
        ("risk_check", {}),  # invalid on purpose: must come back structured
    ]
    for i, (name, arguments) in enumerate(calls, start=2):
        resp = post({"jsonrpc": "2.0", "id": i, "method": "tools/call",
                     "params": {"name": name, "arguments": arguments}})
        result = resp["result"]
        print(f"\n{name} isError={result['isError']}")
        print(json.dumps(result.get("structuredContent"), ensure_ascii=False, indent=2)[:1200])
    print("\nlive check done")
    return 0


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--live":
        sys.exit(_live(sys.argv[2]))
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
