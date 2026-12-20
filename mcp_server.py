"""Savdo AI MCP server: marketplace search + haggle tools for other AIs.

Implements the Model Context Protocol (JSON-RPC 2.0) with stdlib only,
in two transports:

  stdio   python3 mcp_server.py            (Claude Desktop, local MCP clients)
  HTTP    POST /mcp on the web server      (hosted AIs, Railway URL)

Tools:
  search_listings    buyer query + budget -> ranked listings with
                     price, condition notes, links (OLX, Birbir,
                     Telegram channels)
  haggle_simulate    simulated negotiation transcript from the haggle
                     engine. SIMULATION ONLY: live haggling with real
                     sellers needs the Telegram user session, which is
                     not connected through MCP yet.
  listing_condition  extract condition flags (display/camera/case
                     damage, battery %, storage) from listing text
  price_floor        item query -> credible market floor + gap vs budget
  risk_check         listing fields -> buyer-trust risk score, reasons,
                     plain-language explanations and scam warnings
  commission_quote   listing price + agreed price -> savings + buyer
                     fee (0 while FEE_MODE=off: Savdo is free for buyers)

The engine guardrail holds everywhere: offers never exceed the
buyer's max price.

Error shape: invalid input returns a tools/call result with
isError=true, a human-readable text content ("Error: ..."), and
structuredContent {"error": {"code": "invalid_input", "message": ...}}.
Unknown tools and methods return JSON-RPC errors (-32602 / -32601).
"""

from __future__ import annotations

import json
import sys

from engine.haggle import parse_price as engine_parse_price
from engine.haggle import run_haggle
from search import Listing, extract_condition, ranked_to_dicts, search_market
from search.normalize import uzs_per_usd

SERVER_NAME = "savdo-ai"
SERVER_VERSION = "0.3.0"
PROTOCOL_VERSION = "2024-11-05"

TOOLS = [
    {
        "name": "search_listings",
        "description": (
            "Search Uzbekistan marketplaces (OLX, Birbir, Telegram market "
            "channels) for a product and return ranked options with price "
            "(USD + UZS), condition notes (display/camera/case damage, "
            "battery %), location, source, buy link, and a one-line reason. "
            "Use when a buyer names an item and a budget, e.g. "
            "'iPhone 15 Pro Max' with budget_usd 500."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Item to find, e.g. 'iPhone 15 Pro Max' or 'BMW'"},
                "budget_usd": {"type": "number", "description": "Buyer budget in USD"},
                "location": {"type": "string", "description": "Buyer city for convenience ranking, e.g. 'Tashkent'"},
                "limit": {"type": "integer", "description": "Max results (default 5)", "default": 5},
            },
            "required": ["query"],
        },
    },
    {
        "name": "haggle_simulate",
        "description": (
            "Simulate a Savdo AI price negotiation for one listing and "
            "return the transcript and outcome. The engine never offers "
            "above max_price_usd. SIMULATION ONLY: this does not message "
            "a real seller; live haggling needs the buyer's Telegram "
            "session connected in the Savdo bot."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "listing_title": {"type": "string", "description": "Listing title, e.g. 'iPhone 15 Pro Max 256GB'"},
                "seller_price_usd": {"type": "number", "description": "Seller's asking price in USD"},
                "max_price_usd": {"type": "number", "description": "Buyer's hard maximum in USD"},
                "language": {"type": "string", "enum": ["uz", "ru", "en"], "description": "Negotiation language (default uz)", "default": "uz"},
            },
            "required": ["listing_title", "seller_price_usd", "max_price_usd"],
        },
    },
    {
        "name": "buyer_request_search",
        "description": (
            "Run the full Savdo deck pipeline for a structured buyer "
            "request: search marketplaces, filter by characteristics "
            "(car year/mileage/gearbox/fuel/paint; phone storage/"
            "battery/repair; rent rooms), clarify missing data with a "
            "simulated seller, haggle (never above budget), and return "
            "the real funnel counts (seen -> text match -> confirmed -> "
            "agreed) plus result cards with savings and a market price "
            "anchor. Savdo is free for buyers: seller contacts and "
            "listing links are open on the cards. Haggle is a "
            "labeled simulation; live haggling needs the Telegram "
            "session in the Savdo bot."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "category": {"type": "string", "enum": ["car", "phone", "rent"]},
                "make": {"type": "string"}, "model": {"type": "string"},
                "year_min": {"type": "integer"}, "year_max": {"type": "integer"},
                "max_mileage_km": {"type": "integer"},
                "transmission": {"type": "string", "enum": ["automatic", "manual", ""]},
                "fuel": {"type": "string", "enum": ["petrol", "diesel", "gas", "electric", ""]},
                "paint": {"type": "string", "enum": ["no_paint", "any"]},
                "storage_gb": {"type": "integer"},
                "battery_min_pct": {"type": "integer"},
                "repair": {"type": "string", "enum": ["never_opened", "any"]},
                "rooms": {"type": "integer"},
                "city": {"type": "string"},
                "budget_uzs": {"type": "integer", "description": "Budget in UZS (so'm)"},
                "lang": {"type": "string", "enum": ["uz", "ru", "en"]},
            },
            "required": ["category", "budget_uzs"],
        },
    },
    {
        "name": "listing_condition",
        "description": (
            "Extract condition signals from listing text in Uzbek, "
            "Russian, or English: display/camera/case damage, Face ID "
            "issues, iCloud bypass risk, battery percentage, storage, "
            "warranty, box. Returns structured flags plus human notes."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Listing title + description text"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "price_floor",
        "description": (
            "Find the credible market floor for an item: the cheapest "
            "realistic price across current Uzbekistan marketplace "
            "listings, ignoring accessories, damaged listings and "
            "too-cheap bait. With a budget, also returns the gap "
            "between the budget and the floor, so an assistant can say "
            "honestly whether the budget can work."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Item to price, e.g. 'iPhone 15 Pro Max'"},
                "budget_usd": {"type": "number", "description": "Buyer budget in USD (optional)"},
                "budget_uzs": {"type": "number", "description": "Buyer budget in UZS (optional, used when budget_usd is absent)"},
                "location": {"type": "string", "description": "Buyer city, e.g. 'Tashkent'"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "risk_check",
        "description": (
            "Score how risky one marketplace listing looks for a buyer "
            "(0-100, low/medium/high): price far below the market floor "
            "or pool median, prepayment language, missing or stock "
            "photos, vague description, new-seller signals, and "
            "condition damage flags. Returns reason codes, plain-"
            "language explanations and scam warnings in uz/ru/en. "
            "Reasons are only raised from fields actually provided."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Listing title"},
                "description": {"type": "string", "description": "Listing description text"},
                "price_usd": {"type": "number", "description": "Listing price in USD"},
                "price_uzs": {"type": "number", "description": "Listing price in UZS (converted when price_usd is absent)"},
                "source": {"type": "string", "description": "Listing source, e.g. 'olx'"},
                "location": {"type": "string"},
                "battery_pct": {"type": "integer"},
                "storage_gb": {"type": "integer"},
                "damage_flags": {"type": "array", "items": {"type": "string"}, "description": "Known damage flags; extracted from text when omitted"},
                "condition_notes": {"type": "array", "items": {"type": "string"}},
                "photo_count": {"type": "integer", "description": "Number of listing photos, when known"},
                "seller_age_days": {"type": "number", "description": "Seller account age in days, when known"},
                "seller_ads_count": {"type": "integer", "description": "Seller's total ads, when known"},
                "floor_usd": {"type": "number", "description": "Market floor from price_floor, for the too-cheap check"},
                "median_usd": {"type": "number", "description": "Median price of similar listings"},
                "pool_size": {"type": "integer", "description": "How many listings the median covers"},
                "lang": {"type": "string", "enum": ["uz", "ru", "en"], "description": "Explanation language (default uz)", "default": "uz"},
            },
            "required": [],
        },
    },
    {
        "name": "commission_quote",
        "description": (
            "Quote the buyer fee for a deal: savings = listing price "
            "minus agreed price. Savdo is free for buyers "
            "(FEE_MODE=off), so the fee is 0 and partners pay Savdo. "
            "With FEE_MODE=on the fee is 10% of savings. No payment "
            "is taken through MCP."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "listing_price": {"type": "number", "description": "Seller's asking price"},
                "agreed_price": {"type": "number", "description": "Agreed (haggled) price"},
                "currency": {"type": "string", "enum": ["uzs", "usd"], "description": "Currency of the two prices (default uzs)", "default": "uzs"},
                "listing_price_uzs": {"type": "number", "description": "Asking price in UZS (alternative to listing_price)"},
                "agreed_price_uzs": {"type": "number", "description": "Agreed price in UZS (alternative to agreed_price)"},
                "listing_price_usd": {"type": "number", "description": "Asking price in USD (alternative to listing_price)"},
                "agreed_price_usd": {"type": "number", "description": "Agreed price in USD (alternative to agreed_price)"},
            },
            "required": [],
        },
    },
]


# ------------------------------------------------------------------ tools

def tool_search_listings(args: dict) -> dict:
    query = str(args.get("query") or "").strip()
    if not query:
        raise ValueError("query is required")
    budget = args.get("budget_usd")
    budget = float(budget) if budget not in (None, "") else None
    location = str(args.get("location") or "")
    limit = int(args.get("limit") or 5)
    limit = max(1, min(limit, 10))
    ranked, counts = search_market(query, budget, buyer_location=location, top_n=limit)
    return {
        "query": query,
        "budget_usd": budget,
        "sources": counts,
        "results": ranked_to_dicts(ranked),
    }


def tool_haggle_simulate(args: dict) -> dict:
    import math

    from search.normalize import MAX_PLAUSIBLE_UZS

    title = str(args.get("listing_title") or "").strip()
    try:
        seller_usd = float(args.get("seller_price_usd") or 0)
        max_usd = float(args.get("max_price_usd") or 0)
    except (TypeError, ValueError):
        raise ValueError("seller_price_usd and max_price_usd must be numbers")
    lang = str(args.get("language") or "uz")
    cap_usd = MAX_PLAUSIBLE_UZS / uzs_per_usd()
    if not title or not math.isfinite(seller_usd) or not math.isfinite(max_usd) \
            or seller_usd <= 0 or max_usd <= 0 \
            or seller_usd > cap_usd or max_usd > cap_usd:
        raise ValueError("listing_title, seller_price_usd and max_price_usd are required")
    if lang not in ("uz", "ru", "en"):
        lang = "uz"
    rate = uzs_per_usd()
    ask = int(round(seller_usd * rate))
    max_price = int(round(max_usd * rate))
    # Simulated seller floor: concedes to 88% of ask, never below ask*0.8.
    floor = int(round(ask * 0.88))
    engine, lines = run_haggle(title, max_price, ask, floor, lang)
    offers_usd = []
    for who, text in engine.log:
        if who == "bot":
            p = engine_parse_price(text)
            if p:
                offers_usd.append(round(p / rate, 2))
    agreed_usd = None
    if engine.state.value == "ACCEPT" and engine.best_seller_price:
        agreed_usd = round(engine.best_seller_price / rate, 2)
    return {
        "simulation": True,
        "note": "Simulated negotiation. Live haggling with a real seller needs the Telegram session in the Savdo bot.",
        "listing_title": title,
        "seller_price_usd": seller_usd,
        "max_price_usd": max_usd,
        "language": lang,
        "outcome": engine.state.value,
        "agreed_price_usd": agreed_usd,
        "best_seller_price_usd": round(engine.best_seller_price / rate, 2) if engine.best_seller_price else None,
        "offers_usd": offers_usd,
        "never_above_max": all(o <= max_usd + 0.01 for o in offers_usd),
        "transcript": lines,
    }


def tool_buyer_request_search(args: dict) -> dict:
    from search.funnel import register_cards, run_request_funnel
    from search.requests import BuyerRequest

    request = BuyerRequest.from_params({k: str(v) for k, v in args.items() if v is not None})
    if not request.budget_uzs:
        raise ValueError("budget_uzs is required")
    result = run_request_funnel(request)
    register_cards(result.cards)
    payload = result.to_dict()
    from engine.money import fee_enabled

    payload["simulation_note"] = (
        "Haggle outcomes are simulated with scripted sellers; live haggling "
        "runs in Telegram. "
        + ("Contacts open after payment (10% of savings)."
           if fee_enabled() else
           "Savdo is free for buyers: seller contacts and listing links "
           "are open on the cards; partners pay Savdo.")
    )
    payload["fee_mode"] = "on" if fee_enabled() else "off"
    return payload


def tool_listing_condition(args: dict) -> dict:
    text = str(args.get("text") or "")
    if not text.strip():
        raise ValueError("text is required")
    listing = Listing(source="text", title=text, url="")
    extract_condition(listing)
    return {
        "damage_flags": sorted(listing.damage_flags),
        "condition_notes": listing.condition_notes,
        "battery_pct": listing.battery_pct,
        "storage_gb": listing.storage_gb,
    }


def _number(args: dict, name: str) -> float | None:
    value = args.get(name)
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number")


def tool_price_floor(args: dict) -> dict:
    from search.market_floor import market_floor
    from search.risk import pool_stats_from_results

    query = str(args.get("query") or "").strip()
    if not query:
        raise ValueError("query is required")
    budget = _number(args, "budget_usd")
    budget_uzs = _number(args, "budget_uzs")
    if budget is not None and budget < 0:
        raise ValueError("budget_usd must not be negative")
    if budget_uzs is not None and budget_uzs < 0:
        raise ValueError("budget_uzs must not be negative")
    rate = uzs_per_usd()
    if budget is None and budget_uzs:
        budget = round(budget_uzs / rate, 2)
    location = str(args.get("location") or "")
    ranked, counts = search_market(query, budget, buyer_location=location, top_n=10)
    results = ranked_to_dicts(ranked)
    floor = market_floor(results)
    stats = pool_stats_from_results(results)
    payload = {
        "query": query,
        "budget_usd": budget,
        "budget_uzs": int(round(budget * rate)) if budget else None,
        "floor_usd": floor,
        "floor_uzs": int(round(floor * rate)) if floor else None,
        "median_usd": stats["median_usd"],
        "pool_size": stats["pool_size"],
        "sources": counts,
        "results_checked": len(results),
    }
    if floor is None:
        payload["gap_usd"] = None
        payload["within_budget"] = None
        payload["note"] = (
            "No credible priced listings found, so no market floor can be "
            "quoted yet. Try a broader query."
        )
    elif budget is None:
        payload["gap_usd"] = None
        payload["within_budget"] = None
        payload["note"] = (
            "Market floor is the cheapest credible listing; accessories, "
            "damaged listings and too-cheap bait never set it."
        )
    else:
        gap = round(floor - budget, 2)
        payload["gap_usd"] = gap
        payload["gap_uzs"] = int(round(gap * rate))
        payload["within_budget"] = gap <= 0
        payload["note"] = (
            "Budget reaches the market floor." if gap <= 0 else
            "Budget is below the cheapest credible listing by the gap shown; "
            "haggling may close part of it, but no credible listing sits at "
            "the budget today."
        )
    return payload


def tool_risk_check(args: dict) -> dict:
    from search.risk import explain_risk, risk_score, scam_warnings

    title = str(args.get("title") or "").strip()
    description = str(args.get("description") or "")
    if not title and not description.strip():
        raise ValueError("title or description is required")
    price_usd = _number(args, "price_usd")
    price_uzs = _number(args, "price_uzs")
    if price_usd is not None and price_usd < 0:
        raise ValueError("price_usd must not be negative")
    if price_uzs is not None and price_uzs < 0:
        raise ValueError("price_uzs must not be negative")
    lang = str(args.get("lang") or "uz")
    if lang not in ("uz", "ru", "en"):
        lang = "uz"

    listing = Listing(
        source=str(args.get("source") or "mcp"),
        title=title or description.strip()[:120],
        url=str(args.get("url") or ""),
        location=str(args.get("location") or ""),
        description=description,
    )
    listing.price_usd = price_usd
    listing.price_uzs = int(price_uzs) if price_uzs else None
    listing.fill_prices()
    extract_condition(listing)
    # Caller-provided structured fields win over text extraction.
    if args.get("damage_flags") is not None:
        listing.damage_flags = {str(f) for f in args["damage_flags"]}
    if args.get("condition_notes") is not None:
        listing.condition_notes = [str(n) for n in args["condition_notes"]]
    if args.get("battery_pct") is not None:
        listing.battery_pct = int(args["battery_pct"])
    if args.get("storage_gb") is not None:
        listing.storage_gb = int(args["storage_gb"])

    # Optional trust fields ride along only when the caller knows them.
    probe = {
        "title": listing.title,
        "description": description,
        "price_usd": listing.price_usd,
        "damage_flags": sorted(listing.damage_flags),
        "condition_notes": listing.condition_notes,
        "battery_pct": listing.battery_pct,
        "storage_gb": listing.storage_gb,
    }
    for key in ("photo_count", "photos", "images", "seller_age_days",
                "seller_ads_count", "seller_listings_count"):
        if args.get(key) is not None:
            probe[key] = args[key]

    pool = {
        "floor_usd": _number(args, "floor_usd"),
        "median_usd": _number(args, "median_usd"),
        "pool_size": int(args["pool_size"]) if args.get("pool_size") else 0,
    }
    risk = risk_score(probe, pool)
    return {
        "risk": risk,
        "score": risk["score"],
        "level": risk["level"],
        "reasons": risk["reasons"],
        "explanations": explain_risk(risk["reasons"], lang),
        "warnings": scam_warnings(probe, lang, pool),
        "damage_flags": sorted(listing.damage_flags),
        "condition_notes": listing.condition_notes,
        "battery_pct": listing.battery_pct,
        "storage_gb": listing.storage_gb,
        "price_usd": listing.price_usd,
        "lang": lang,
        "note": (
            "Risk is a triage signal from the fields provided, not a "
            "verdict on the seller. Reasons are only raised from fields "
            "actually present."
        ),
    }


def tool_commission_quote(args: dict) -> dict:
    from search.funnel import commission_uzs

    currency = str(args.get("currency") or "uzs").lower()
    if currency not in ("uzs", "usd"):
        raise ValueError("currency must be 'uzs' or 'usd'")
    listing_price = _number(args, "listing_price")
    agreed_price = _number(args, "agreed_price")
    if listing_price is None:
        listing_price = _number(args, "listing_price_uzs")
        if listing_price is not None:
            currency = "uzs"
    if agreed_price is None:
        agreed_price = _number(args, "agreed_price_uzs")
        if agreed_price is not None:
            currency = "uzs"
    if listing_price is None:
        listing_price = _number(args, "listing_price_usd")
        if listing_price is not None:
            currency = "usd"
    if agreed_price is None:
        agreed_price = _number(args, "agreed_price_usd")
        if agreed_price is not None:
            currency = "usd"
    if listing_price is None or agreed_price is None:
        raise ValueError("listing_price and agreed_price are required")
    if listing_price <= 0 or agreed_price <= 0:
        raise ValueError("listing_price and agreed_price must be positive")

    rate = uzs_per_usd()
    if currency == "usd":
        listing_uzs = int(round(listing_price * rate))
        agreed_uzs = int(round(agreed_price * rate))
    else:
        listing_uzs = int(round(listing_price))
        agreed_uzs = int(round(agreed_price))
    from engine.money import commission_quote, fee_enabled

    quote = commission_quote(listing_uzs, agreed_uzs)
    savings, commission = quote.savings, quote.fee
    return {
        "currency_in": currency,
        "listing_price_uzs": listing_uzs,
        "agreed_price_uzs": agreed_uzs,
        "savings_uzs": savings,
        "commission_uzs": commission,
        "savings_usd": round(savings / rate, 2),
        "commission_usd": round(commission / rate, 2),
        "commission_rate": 0.10 if fee_enabled() else 0,
        "fee_mode": "on" if fee_enabled() else "off",
        "buyer_total_uzs": agreed_uzs + commission,
        "note": (
            "Demo quote: Savdo's fee is 10% of savings, pay only on "
            "success; 0 when there are no savings. No payment is taken "
            "through MCP."
            if fee_enabled() else
            "Savdo is free for buyers: the fee is 0 and you keep the "
            "full savings. Partners pay Savdo. No payment is taken "
            "through MCP."
        ),
    }


_TOOL_FNS = {
    "search_listings": tool_search_listings,
    "haggle_simulate": tool_haggle_simulate,
    "buyer_request_search": tool_buyer_request_search,
    "listing_condition": tool_listing_condition,
    "price_floor": tool_price_floor,
    "risk_check": tool_risk_check,
    "commission_quote": tool_commission_quote,
}


# ------------------------------------------------------------------ JSON-RPC

def _result(req_id, result):
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _error(req_id, code, message):
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def handle_request(req: dict) -> dict | None:
    """One JSON-RPC request -> response dict, or None for notifications."""
    if not isinstance(req, dict):
        return _error(None, -32600, "Invalid Request")
    method = req.get("method", "")
    req_id = req.get("id")
    params = req.get("params") or {}

    if method.startswith("notifications/"):
        return None
    if method == "initialize":
        return _result(req_id, {
            "protocolVersion": params.get("protocolVersion") or PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
        })
    if method == "ping":
        return _result(req_id, {})
    if method == "tools/list":
        return _result(req_id, {"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name", "")
        args = params.get("arguments") or {}
        fn = _TOOL_FNS.get(name)
        if fn is None:
            return _error(req_id, -32602, f"Unknown tool: {name}")
        try:
            payload = fn(args)
        except ValueError as exc:
            # Structured error shape (documented in docs/MCP.md):
            # isError=true, text content, plus structuredContent.error.
            return _result(req_id, {
                "content": [{"type": "text", "text": f"Error: {exc}"}],
                "structuredContent": {
                    "error": {"code": "invalid_input", "message": str(exc), "tool": name},
                },
                "isError": True,
            })
        except Exception as exc:  # keep the server alive on tool failures
            return _result(req_id, {
                "content": [{"type": "text", "text": f"Error: {type(exc).__name__}: {exc}"}],
                "structuredContent": {
                    "error": {"code": "tool_error", "message": f"{type(exc).__name__}: {exc}", "tool": name},
                },
                "isError": True,
            })
        return _result(req_id, {
            "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, indent=2)}],
            "structuredContent": payload,
            "isError": False,
        })
    return _error(req_id, -32601, f"Method not found: {method}")


def serve_stdio() -> None:
    """MCP stdio transport: newline-delimited JSON-RPC on stdin/stdout."""
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = handle_request(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    serve_stdio()
