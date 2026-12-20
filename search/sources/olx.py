"""OLX Uzbekistan source via the public offers API.

Endpoint (verified live 2026-12-19):
  GET https://www.olx.uz/api/v1/offers/?offset=0&limit=20&query=<text>
Response: {"data": [offer, ...]} where each offer carries title, url,
description, location{city{name}}, created_time and params[] with a
price entry: value{value, currency ("UYE"=USD or "UZS"),
converted_value (UZS), label}.
"""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request

from ..normalize import Listing, parse_price_text, uzs_per_usd

API_URL = "https://www.olx.uz/api/v1/offers/"
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept": "application/json",
}


def _clean_html(text: str) -> str:
    text = re.sub(r"<br\s*/?>", "\n", text or "", flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _price_from_params(params) -> tuple[float | None, int | None]:
    if not isinstance(params, list):
        return None, None
    for p in params:
        if not isinstance(p, dict) or p.get("key") != "price":
            continue
        v = p.get("value") or {}
        value = v.get("value")
        currency = (v.get("currency") or "").upper()
        converted = v.get("converted_value")
        if value is None:
            return parse_price_text(v.get("label") or "")
        try:
            value = float(value)
        except (TypeError, ValueError):
            return parse_price_text(v.get("label") or "")
        if value <= 0:
            # OLX carries 0 for "price on request" offers. A zero
            # price is no price (judge simulation Dec 20: a $0
            # iPhone ranked "within budget"); fall back to the
            # label, then to text parsing in the caller.
            return parse_price_text(v.get("label") or "")
        if currency in ("UYE", "USD", "EUR") or (converted and converted > value * 100):
            uzs = int(round(converted)) if converted else int(round(value * uzs_per_usd()))
            return float(value), uzs
        return round(value / uzs_per_usd(), 2), int(round(value))
    return None, None


def parse_olx_offer(offer: dict) -> Listing | None:
    if not isinstance(offer, dict):
        return None
    title = (offer.get("title") or "").strip()
    url = (offer.get("url") or "").strip()
    if not title or not url:
        return None
    usd, uzs = _price_from_params(offer.get("params"))
    if usd is None:
        usd, uzs = parse_price_text(title + " " + (offer.get("description") or ""))
    location = ""
    loc = offer.get("location") or {}
    if isinstance(loc, dict):
        city = loc.get("city") or {}
        district = loc.get("district") or {}
        location = ", ".join(
            x for x in [city.get("name", ""), district.get("name", "")] if x
        )
    # OLX structured params (year, mileage, gearbox...) carry the
    # characteristics the deck filter needs; append them as text lines
    # so the characteristic parser can read them.
    param_lines = []
    for p in offer.get("params") or []:
        if not isinstance(p, dict) or p.get("key") == "price":
            continue
        name = (p.get("name") or p.get("key") or "").strip()
        value = p.get("value") or {}
        label = value.get("label") if isinstance(value, dict) else None
        if name and label:
            param_lines.append(f"{name}: {label}")
    description = _clean_html(offer.get("description") or "")
    if param_lines:
        description = (description + "\n" + "; ".join(param_lines)).strip()
    # contact.phone is a boolean on OLX (number lives behind the
    # per-offer /phones/ endpoint; see bot/phones.py). contact.chat
    # says whether OLX in-app chat exists for this offer.
    raw_contact = offer.get("contact") or {}
    seller_name = ""
    olx_chat = False
    if isinstance(raw_contact, dict):
        seller_name = str(raw_contact.get("name") or "")
        olx_chat = raw_contact.get("chat") is True
    listing = Listing(
        source="olx",
        title=title,
        url=url,
        price_usd=usd,
        price_uzs=uzs,
        location=location,
        description=description,
        posted_at=offer.get("created_time") or offer.get("last_refresh_time") or "",
        offer_id=str(offer.get("id") or ""),
        olx_chat=olx_chat,
        seller_name=seller_name,
    )
    return listing.fill_prices()


def parse_olx_response(payload: dict) -> list[Listing]:
    offers = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(offers, list):
        return []
    out = []
    for offer in offers:
        listing = parse_olx_offer(offer)
        if listing:
            out.append(listing)
    return out


def search_olx(query: str, limit: int = 20, fetcher=None) -> list[Listing]:
    """Search OLX. `fetcher(url)->dict` is injectable for tests."""
    params = urllib.parse.urlencode({"offset": 0, "limit": limit, "query": query})
    url = f"{API_URL}?{params}"
    try:
        if fetcher is not None:
            payload = fetcher(url)
        else:
            req = urllib.request.Request(url, headers=_HEADERS)
            with urllib.request.urlopen(req, timeout=20) as resp:
                payload = json.loads(resp.read().decode("utf-8", "replace"))
    except Exception as exc:  # network, HTTP, JSON: source degrades to []
        print(f"[search] OLX failed: {type(exc).__name__}: {exc}")
        return []
    return parse_olx_response(payload)
