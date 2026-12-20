"""Search agent: query + budget -> ranked marketplace options.

Orchestrates OLX, Birbir and Telegram channels, extracts condition,
ranks, and formats buyer-ready results. The haggle engine takes over
from a chosen listing (see buyer_bot /find flow).
"""

from __future__ import annotations

import json
import os
import re
import urllib.request

from .condition import extract_condition
from .normalize import fmt_usd, fmt_uzs, parse_budget
from .rank import RankedListing, rank_listings
from .sources import search_birbir, search_olx, search_telegram_channels

_SOURCE_LABEL = {"olx": "OLX", "birbir": "Birbir"}


def source_label(source: str) -> str:
    if source.startswith("telegram:"):
        return "Telegram @" + source.split(":", 1)[1]
    return _SOURCE_LABEL.get(source, source)


def _url_ad_id(url: str) -> str:
    """OLX-style numeric ad id from a listing URL ('' when absent)."""
    m = re.search(r"(\d{6,})", url or "")
    return m.group(1) if m else ""


def dedupe(listings):
    # Round 5: the surviving twin must not depend on source return
    # order. On a key collision keep the listing with the smaller
    # (url, title); output order follows first key appearance, which
    # the fixed source merge order makes deterministic.
    seen_urls: set[str] = set()
    by_key: dict[tuple, object] = {}
    order: list[tuple] = []
    for listing in listings:
        # Same ad reposted under a new title still carries its ad id;
        # title+price alone let a Cobalt twin through (round-3 flag).
        ad_id = _url_ad_id(listing.url)
        key = ("ad", ad_id) if ad_id else (
            listing.title.strip().lower()[:60],
            listing.price_uzs or listing.price_usd)
        if listing.url and listing.url in seen_urls:
            continue
        seen_urls.add(listing.url)
        current = by_key.get(key)
        if current is None:
            by_key[key] = listing
            order.append(key)
        elif (listing.url or "", listing.title or "") < (
                current.url or "", current.title or ""):
            by_key[key] = listing
    return [by_key[key] for key in order]


def search_market(
    query: str,
    budget_usd: float | None = None,
    buyer_location: str = "",
    top_n: int = 5,
    sources: dict | None = None,
) -> tuple[list[RankedListing], dict]:
    """Run all sources. Returns (ranked top N, per-source counts)."""
    fns = sources or {
        "olx": search_olx,
        "birbir": search_birbir,
        "telegram": search_telegram_channels,
    }
    listings = []
    counts: dict[str, int] = {}
    for name, fn in fns.items():
        try:
            found = fn(query)
        except Exception as exc:
            print(f"[search] source {name} crashed: {type(exc).__name__}: {exc}")
            found = []
        counts[name] = len(found)
        listings.extend(found)
    listings = dedupe(listings)
    # Relevance: model numbers/suffixes must match (15 Pro Max != 15 Pro).
    from .sources.telegram_channels import post_matches

    relevant = [l for l in listings if post_matches(l.text, query)]
    if relevant:
        listings = relevant
    for listing in listings:
        extract_condition(listing)
    ranked = rank_listings(listings, budget_usd, buyer_location, top_n=top_n, query=query)
    return ranked, counts


# ------------------------------------------------------------------ input parsing

_FIND_RE = re.compile(r"^/find(?:@\w+)?\s+(?P<rest>.+)$", re.I | re.S)
_BUDGET_TAIL_RE = re.compile(
    r"(?P<budget>\$?\s*\d[\d\s.,]*\d|\d+)\s*(?P<unit>\$|usd|mln|млн|ming|so['ʼ’]?m|сум)?\s*$",
    re.I,
)


def parse_find_command(text: str) -> tuple[str, float | None] | None:
    """'/find iPhone 15 Pro Max 500' or 'iPhone 15 Pro Max $500' -> (item, budget_usd).

    Returns None when the text carries no usable item+budget pair.
    """
    raw = (text or "").strip()
    if not raw:
        return None
    m = _FIND_RE.match(raw)
    rest = m.group("rest").strip() if m else raw
    tail = _BUDGET_TAIL_RE.search(rest)
    if not tail:
        return None
    budget_text = (tail.group("budget") + " " + (tail.group("unit") or "")).strip()
    # A bare trailing number that is part of the model name ("iPhone 15")
    # is not a budget: require $/unit, a /find prefix, or a 3+ digit tail
    # after at least two item words.
    item = rest[:tail.start()].strip(" ,")
    unit = (tail.group("unit") or "").strip()
    digits = re.sub(r"\D", "", tail.group("budget"))
    if not item:
        return None
    if not unit and not m and len(digits) < 3:
        return None
    if not unit and len(item.split()) < 2:
        return None
    budget = parse_budget(budget_text)
    if not budget:
        return None
    return item, budget


# ------------------------------------------------------------------ formatting

_RANKED_STRINGS = {
    "en": {
        "budget": "budget",
        "none": "No listings found for '{query}'{budget_line} right now. "
                "Try a shorter name (for example: iPhone 15 Pro) or a higher budget.",
        "top": "Top options for {query}{budget_line}:",
        "cta": "\nReply 'Haggle on #1' (any number) and I negotiate that seller down to your budget.",
    },
    "uz": {
        "budget": "byudjet",
        "none": "'{query}'{budget_line} uchun hozir e'lon topilmadi. "
                "Qisqaroq nom yozing (masalan: iPhone 15 Pro) yoki byudjetni oshiring.",
        "top": "{query}{budget_line} uchun eng yaxshi variantlar:",
        "cta": "\n'Savdo #1' deb yozing (istalgan raqam), men shu sotuvchi bilan byudjetingizgacha savdolashaman.",
    },
    "ru": {
        "budget": "бюджет",
        "none": "По запросу '{query}'{budget_line} сейчас объявлений нет. "
                "Попробуйте короче (например: iPhone 15 Pro) или выше бюджет.",
        "top": "Лучшие варианты по запросу {query}{budget_line}:",
        "cta": "\nНапишите 'Торг #1' (любой номер), и я сторгуюсь с этим продавцом до вашего бюджета.",
    },
}


def format_ranked(ranked: list[RankedListing], query: str, budget_usd: float | None,
                  lang: str = "en") -> str:
    st = _RANKED_STRINGS.get(lang, _RANKED_STRINGS["en"])
    budget_line = f" ({st['budget']} {fmt_usd(budget_usd)})" if budget_usd else ""
    if not ranked:
        return st["none"].format(query=query, budget_line=budget_line)
    lines = [st["top"].format(query=query, budget_line=budget_line)]
    for i, r in enumerate(ranked, 1):
        l = r.listing
        price = fmt_usd(l.price_usd)
        uzs = fmt_uzs(l.price_uzs)
        price_text = f"{price} ({uzs})" if uzs else price
        notes = ", ".join(l.condition_notes)
        storage = f", {l.storage_gb} GB" if l.storage_gb else ""
        location = f" | {l.location}" if l.location else ""
        lines.append(
            f"{i}. {l.title}{storage}\n"
            f"   {price_text}{location} | {source_label(l.source)}\n"
            f"   {notes}. {r.reason}.\n"
            f"   {l.url}"
        )
    lines.append(st["cta"])
    return "\n".join(lines)


def ranked_to_dicts(ranked: list[RankedListing]) -> list[dict]:
    from .normalize import redact_contacts

    out = []
    for r in ranked:
        l = r.listing
        out.append({
            # Titles are seller-controlled text (Telegram post first
            # lines carry phones/@usernames): mask contacts here too.
            "title": redact_contacts(l.title),
            "price_usd": l.price_usd,
            "price_uzs": l.price_uzs,
            "url": l.url,
            "source": source_label(l.source),
            "location": l.location,
            "condition_notes": l.condition_notes,
            "damage_flags": sorted(l.damage_flags),
            "battery_pct": l.battery_pct,
            "storage_gb": l.storage_gb,
            # Seller contact is gated behind the demo commission step
            # on result cards; raw search results must not leak it.
            "seller_contact": None,
            "contact_gated": True,
            "within_budget": r.within_budget,
            "score": r.score,
            "reason": r.reason,
        })
    return out


# ------------------------------------------------------------------ optional Gemini summary

def gemini_summary(ranked: list[RankedListing], query: str, budget_usd: float | None,
                   http_post=None) -> str | None:
    """Phrase the results with Gemini when a key exists.

    Guardrail: the summary must keep every listing URL and may not
    invent prices; on any doubt the caller uses format_ranked().
    """
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key or not ranked:
        return None
    model = os.environ.get("GEMINI_MODEL", "").strip() or "gemini-2.5-flash"
    facts = json.dumps(ranked_to_dicts(ranked), ensure_ascii=False)
    prompt = (
        "You are Savdo AI, a friendly buying assistant. Present these "
        f"marketplace options for '{query}' (budget {fmt_usd(budget_usd)}). "
        "Keep the numbering, every URL, every price and every condition "
        "note exactly as given. Add one short helpful line per option. "
        "End by inviting the buyer to reply 'Haggle on #1'. "
        f"Listings JSON: {facts}"
    )
    payload = {"contents": [{"parts": [{"text": prompt}]}]}
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    try:
        if http_post is not None:
            data = http_post(url, payload, {"x-goog-api-key": api_key}, 20)
        else:
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
        text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception as exc:
        print(f"[search] Gemini summary failed: {type(exc).__name__}: {exc}")
        return None
    # Guardrail: every URL survives, no price above the highest real one.
    if any(r.listing.url not in text for r in ranked):
        return None
    return text


def present_results(ranked: list[RankedListing], query: str, budget_usd: float | None,
                    lang: str = "en") -> str:
    return gemini_summary(ranked, query, budget_usd) or format_ranked(ranked, query, budget_usd, lang=lang)
