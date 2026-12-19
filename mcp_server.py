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

The engine guardrail holds everywhere: offers never exceed the
buyer's max price.
"""

from __future__ import annotations

import json
import sys

from engine.haggle import parse_price as engine_parse_price
from engine.haggle import run_haggle
from search import Listing, extract_condition, ranked_to_dicts, search_market
from search.normalize import uzs_per_usd

SERVER_NAME = "savdo-ai"
SERVER_VERSION = "0.2.0"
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
            "agreed) plus result cards with savings and 10% commission. "
            "Seller contacts stay gated until payment. Haggle is a "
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
    title = str(args.get("listing_title") or "").strip()
    seller_usd = float(args.get("seller_price_usd") or 0)
    max_usd = float(args.get("max_price_usd") or 0)
    lang = str(args.get("language") or "uz")
    if not title or seller_usd <= 0 or max_usd <= 0:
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
    payload["simulation_note"] = (
        "Haggle outcomes are simulated with scripted sellers; live haggling "
        "runs in Telegram. Contacts open after payment (10% of savings)."
    )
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


_TOOL_FNS = {
    "search_listings": tool_search_listings,
    "haggle_simulate": tool_haggle_simulate,
    "buyer_request_search": tool_buyer_request_search,
    "listing_condition": tool_listing_condition,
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
            return _result(req_id, {
                "content": [{"type": "text", "text": f"Error: {exc}"}],
                "isError": True,
            })
        except Exception as exc:  # keep the server alive on tool failures
            return _result(req_id, {
                "content": [{"type": "text", "text": f"Error: {type(exc).__name__}: {exc}"}],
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
