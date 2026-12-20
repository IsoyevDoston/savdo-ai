"""Savdo AI 100-listing pipeline: live OLX -> analysis -> outreach queue.

Fetches live OLX listings across categories, analyzes up to N unique
listings (dedupe by URL) against 6 core buyer requests plus 3
supplementary ones (Samsung Galaxy, Nexia, Lacetti) that exist only to
reach the target volume. Per listing: characteristics, condition
flags, filter verdict, masked seller phone (full numbers live only in
memory, never in any output), personalized first messages (uz/ru),
opening offer, and a haggle SIMULATION via engine.flow.run_flow with
the ScriptedSeller floor at 90% of ask (search.funnel's
_default_seller_factory). Simulations are labeled as simulations
everywhere; no seller is contacted by this script.

Outputs:
  data/pipeline100.json      full analysis (schema in build_outputs)
  data/outreach_queue.json   anti-spam outreach queue (approval-gated)
  ~/workspace/your_files/savdo-100-pipeline.md   human report

    python3 scripts/pipeline100.py [--target 100] [--offline-fixtures]

Network functions are injectable (search_fn, contact_fn, sleep_fn) so
tests run fully offline.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, REPO_ROOT)
sys.path.insert(0, SCRIPTS_DIR)

from bot.phones import SellerContact, extract_seller_contact, mask_phone, normalize_phone  # noqa: E402
from engine.flow import run_flow  # noqa: E402
from engine.humanizer import HUMANIZER_VERSION, humanize_first_message  # noqa: E402
from finalize_outreach_queue import QUEUE_STARTS, enrich_queue  # noqa: E402
from pick_first3 import opening_offer  # noqa: E402
from search.characteristics import characteristics_of, clarification_question, classify  # noqa: E402
from search.condition import extract_condition  # noqa: E402
from search.funnel import (  # noqa: E402
    _default_seller_factory,
    _is_parts_title,
    _is_service_title,
    commission_uzs,
)
from search.normalize import Listing, fmt_uzs, fmt_usd, uzs_per_usd  # noqa: E402
from search.rank import (  # noqa: E402
    is_accessory_listing,
    is_moto_listing,
    is_service_listing,
    score_listing,
)
from search.requests import BuyerRequest  # noqa: E402
from search.sources.olx import search_olx  # noqa: E402

TASHKENT = timezone(timedelta(hours=5))
DEFAULT_PIPELINE_PATH = os.path.join(REPO_ROOT, "data", "pipeline100.json")
DEFAULT_QUEUE_PATH = os.path.join(REPO_ROOT, "data", "outreach_queue.json")
DEFAULT_REPORT_PATH = os.path.expanduser("~/workspace/your_files/savdo-100-pipeline.md")

API_DELAY_S = 0.3          # polite gap between OLX API calls
QUEUE_CAP_TODAY = 30
QUEUE_SPACING_MINUTES = 10
QUEUE_SPACING_SECONDS = 600
QUEUE_QUIET_HOURS = "23:00-08:00 +05"
# QUEUE_STARTS lives in finalize_outreach_queue (single source).
FIRST3_NOTE = "first 3 = earlier approval sheet rows, re-approve"

# Price floors: below these a listing is parts, an accessory, a daily
# rental or installment bait, never the item itself.
CAR_PRICE_FLOOR_UZS = 15_000_000
PHONE_PRICE_FLOOR_UZS = 800_000
RENT_PRICE_FLOOR_UZS = 500_000

ANTI_SPAM_RULES = {
    "approval": "Nothing sends before David approves each row; the first 3 are re-approved (earlier approval sheet rows).",
    "spacing": "One first message every 10 minutes, never two sellers at once.",
    "daily_cap": "Maximum 30 first messages today, then stop and review replies.",
    "quiet_hours": "No messages 23:00-08:00 +05.",
    "one_per_seller": "One conversation per seller; never message the same seller twice about the same listing.",
    "stop_on_limit": "Stop the whole run immediately on any Telegram flood or limit warning.",
    "opt_out": "Stop at once if a seller says no, stop, or asks not to be contacted.",
    "honesty": "Haggle results in this pipeline are simulations. No seller has been contacted yet.",
}

_CAR_RENT_TITLE_MARKERS = ("arenda", "аренда", "аренду", "ijara", "prokat", "прокат", "rent")
_RENT_SALE_TITLE_MARKERS = ("sotiladi", "продается", "продаётся", "продам", "sotuv")
_RENT_MARKERS = ("arenda", "аренда", "аренду", "ijara")

_CAR_ALIASES = {
    "cobalt": ("cobalt", "кобальт"),
    "spark": ("spark", "спарк"),
    "malibu": ("malibu", "малибу"),
    "nexia": ("nexia", "нексия"),
    "lacetti": ("lacetti", "лачетти", "gentra", "джентра", "jentra"),
}

# Same shape as bot.phones' phone pattern; used only to scrub numbers
# out of text that lands in outputs (titles, messages, transcripts).
_PHONE_SCRUB_RE = re.compile(
    r"(?:\+?998|8)?[\s\-()]*\d{2}[\s\-()]*\d{3}[\s\-()]*\d{2}[\s\-()]*\d{2}\b"
)


# ------------------------------------------------------------------ requests

@dataclass
class RequestSpec:
    id: str
    label: str
    request: BuyerRequest
    queries: list
    supplementary: bool = False


def build_requests() -> list[RequestSpec]:
    """6 core buyer requests + 3 supplementary volume requests."""
    rate = int(uzs_per_usd())
    return [
        RequestSpec(
            id="iphone-15-pro-max", label="iPhone 15 Pro Max ($500)",
            request=BuyerRequest(category="phone", model="iPhone 15 Pro Max",
                                 budget_uzs=500 * rate, lang="uz"),
            queries=["iPhone 15 Pro Max", "iPhone 15 promax"],
        ),
        RequestSpec(
            id="iphone-13", label="iPhone 13 (128 GB, battery 85%+, never opened)",
            request=BuyerRequest(category="phone", model="iPhone 13",
                                 storage_gb=128, battery_min_pct=85,
                                 repair="never_opened",
                                 budget_uzs=3_500_000, lang="uz"),
            queries=["iPhone 13", "iPhone 13 128", "iPhone 13 ochilmagan"],
        ),
        RequestSpec(
            id="cobalt", label="Chevrolet Cobalt 2019-2022 automatic",
            request=BuyerRequest(category="car", make="Chevrolet", model="Cobalt",
                                 year_min=2019, year_max=2022, max_mileage_km=80_000,
                                 transmission="automatic", paint="any",
                                 budget_uzs=120_000_000, lang="uz"),
            queries=["Cobalt", "Chevrolet Cobalt", "Cobalt 2021", "Cobalt 2022"],
        ),
        RequestSpec(
            id="spark", label="Chevrolet Spark 2016-2022",
            request=BuyerRequest(category="car", make="Chevrolet", model="Spark",
                                 year_min=2016, year_max=2022, max_mileage_km=150_000,
                                 paint="any", budget_uzs=60_000_000, lang="uz"),
            queries=["Spark", "Chevrolet Spark", "Spark 2021"],
        ),
        RequestSpec(
            id="malibu", label="Chevrolet Malibu 2018-2024",
            request=BuyerRequest(category="car", make="Chevrolet", model="Malibu",
                                 year_min=2018, year_max=2024, paint="any",
                                 budget_uzs=300_000_000, lang="uz"),
            queries=["Malibu", "Chevrolet Malibu"],
        ),
        RequestSpec(
            id="rent-1-room", label="1-room flat for rent",
            request=BuyerRequest(category="rent", rooms=1,
                                 budget_uzs=5_000_000, lang="uz"),
            queries=["1 xonali kvartira arenda", "квартира аренда 1 комнатная",
                     "1 xonali kvartira ijara"],
        ),
        # Supplementary: volume only, each listing attaches to the
        # nearest request (its own spec here, labeled supplementary).
        RequestSpec(
            id="supp-samsung-galaxy", label="Samsung Galaxy S23/S24 ($400, supplementary)",
            request=BuyerRequest(category="phone", model="Samsung Galaxy S23",
                                 budget_uzs=400 * rate, lang="uz"),
            queries=["Samsung Galaxy S23", "Samsung Galaxy S24", "Samsung S23"],
            supplementary=True,
        ),
        RequestSpec(
            id="supp-nexia", label="Chevrolet Nexia 2016-2022 (supplementary)",
            request=BuyerRequest(category="car", make="Chevrolet", model="Nexia",
                                 year_min=2016, year_max=2022, max_mileage_km=150_000,
                                 paint="any", budget_uzs=90_000_000, lang="uz"),
            queries=["Nexia", "Nexia 3"],
            supplementary=True,
        ),
        RequestSpec(
            id="supp-lacetti", label="Chevrolet Lacetti 2010-2018 (supplementary)",
            request=BuyerRequest(category="car", make="Chevrolet", model="Lacetti",
                                 year_min=2010, year_max=2018, max_mileage_km=200_000,
                                 paint="any", budget_uzs=90_000_000, lang="uz"),
            queries=["Lacetti", "Chevrolet Lacetti"],
            supplementary=True,
        ),
    ]


def _as_spec(request) -> RequestSpec:
    """Accept a RequestSpec or a bare BuyerRequest (tests, ad-hoc use)."""
    if isinstance(request, RequestSpec):
        return request
    slug = re.sub(r"[^a-z0-9]+", "-", request.item_name.lower()).strip("-") or "request"
    return RequestSpec(id=slug, label=request.item_name, request=request,
                       queries=[request.query_text()])


# ------------------------------------------------------------------ fetching

def _url_key(url: str) -> str:
    return (url or "").strip().split("#")[0].rstrip("/")


def dedupe_by_url(listings) -> list:
    """Unique listings by URL (first occurrence wins)."""
    seen: set[str] = set()
    out = []
    for listing in listings:
        key = _url_key(listing.url) or f"{listing.title}|{listing.price_uzs}"
        if key in seen:
            continue
        seen.add(key)
        out.append(listing)
    return out


def _pool_order_key(spec: RequestSpec, listing: Listing):
    """Verdict first (matches < missing < fails), rank score breaks ties."""
    verdict = classify(characteristics_of(listing), spec.request)
    if _filter_fail_reason(spec.request, listing) or verdict.status == "fails":
        verdict_rank = 2
    elif verdict.status == "matches":
        verdict_rank = 0
    else:
        verdict_rank = 1
    score = score_listing(listing, spec.request.budget_usd(),
                          query=spec.queries[0])[0]
    return (verdict_rank, -score, listing.price_uzs or 10**18)


def collect_listings(specs, target: int = 100, search_fn=search_olx,
                     sleep_fn=time.sleep, delay_s: float = API_DELAY_S,
                     limit: int = 50, log=print) -> list:
    """Fetch every spec query, dedupe by URL, select `target` balanced.

    Each spec pool is ordered by filter verdict (matches first, then
    missing-data, then fails) with the existing search rank score
    breaking ties (parts/services sink; in-budget, clean listings
    rise). Selection then round-robins across specs (core requests
    first in spec order) so no single category eats the whole budget.
    Returns a list of (RequestSpec, Listing) pairs, at most `target`
    long. Totals still count everything selected through the filter,
    including any filter fails that make the cut.
    """
    pools: dict[str, list] = {spec.id: [] for spec in specs}
    seen: set[str] = set()
    first_call = True
    for spec in specs:
        for query in spec.queries:
            if not first_call:
                sleep_fn(delay_s)
            first_call = False
            try:
                found = search_fn(query, limit=limit) or []
            except Exception as exc:  # a dead query must not kill the run
                log(f"[pipeline100] query {query!r} failed: {type(exc).__name__}: {exc}")
                found = []
            fresh = 0
            for listing in found:
                key = _url_key(listing.url) or f"{listing.title}|{listing.price_uzs}"
                if key in seen:
                    continue
                seen.add(key)
                pools[spec.id].append(listing)
                fresh += 1
            log(f"[pipeline100] {spec.id} query {query!r}: {len(found)} found, {fresh} new unique")
    for spec in specs:
        pool = pools[spec.id]
        for listing in pool:
            extract_condition(listing)
        pool.sort(key=lambda l: _pool_order_key(spec, l))
    selected: list = []
    cursors = {spec.id: 0 for spec in specs}
    while len(selected) < target:
        progressed = False
        for spec in specs:
            pool = pools[spec.id]
            idx = cursors[spec.id]
            if idx < len(pool):
                selected.append((spec, pool[idx]))
                cursors[spec.id] = idx + 1
                progressed = True
                if len(selected) >= target:
                    break
        if not progressed:
            break
    total_unique = sum(len(p) for p in pools.values())
    log(f"[pipeline100] unique pool {total_unique}, selected {len(selected)} (target {target})")
    return selected


# ------------------------------------------------------------------ filtering

def _model_relevant(request: BuyerRequest, listing: Listing) -> bool:
    """The listing must actually be the requested model, not a neighbour."""
    title = (listing.title or "").lower()
    text = listing.text.lower()
    if request.category == "car":
        aliases = _CAR_ALIASES.get(request.model.lower(), (request.model.lower(),))
        if any(a in title for a in aliases):
            return True
        others = [a for m, group in _CAR_ALIASES.items() if m != request.model.lower()
                  for a in group]
        if any(a in title for a in others):
            return False
        return any(a in text for a in aliases)
    if request.category == "phone":
        model = request.model.lower()
        if "iphone" in model:
            num_m = re.search(r"iphone\s*(\d+)", model)
            if not num_m:
                return "iphone" in text or "айфон" in text
            num = num_m.group(1)
            named = bool(re.search(rf"(?:iphone|айфон)\s*{num}(?!\d)", text))
            fallback = ("iphone" in text or "айфон" in text) and \
                bool(re.search(rf"\b{num}\b", title))
            if not (named or fallback):
                return False
            if "pro max" in model:
                return bool(re.search(r"pro\s*max|promax|про\s*макс", text))
            return True
        if "samsung" in model or "galaxy" in model:
            brand = any(w in text for w in ("samsung", "galaxy", "самсунг"))
            return brand and bool(re.search(r"\bs\s?2[34]\b", text))
        return model.split()[0] in text if model else True
    # rent
    return bool(re.search(r"arenda|ijara|аренд|kvartira|квартир|xonali|комнат", text))


def _filter_fail_reason(request: BuyerRequest, listing: Listing) -> str | None:
    """Hard rejects beyond classify(): parts, services, bait, wrong model."""
    title = (listing.title or "").lower()
    price = listing.price_uzs
    if request.category == "car":
        if _is_parts_title(listing):
            return "parts"
        if is_moto_listing(listing):
            return "moto"
        if any(m in title for m in _CAR_RENT_TITLE_MARKERS):
            return "rent_listing"
        if price is not None and price < CAR_PRICE_FLOOR_UZS:
            return "price_floor"
    elif request.category == "phone":
        if _is_service_title(listing) or is_service_listing(listing):
            return "service"
        if is_accessory_listing(listing):
            return "accessory"
        if price is not None and price < PHONE_PRICE_FLOOR_UZS:
            return "price_floor"
    else:  # rent
        if any(m in title for m in _RENT_SALE_TITLE_MARKERS) and \
                not any(m in title for m in _RENT_MARKERS):
            return "sale_listing"
        if price is not None and price < RENT_PRICE_FLOOR_UZS:
            return "price_floor"
    if not _model_relevant(request, listing):
        return "model"
    return None


_FAIL_REASON_TEXT = {
    "parts": "parts/accessory listing, not the item itself",
    "moto": "motorcycle listing, not a car",
    "rent_listing": "car rental listing, not a sale",
    "service": "unlock/repair service, not a phone for sale",
    "accessory": "accessory listing, not a phone",
    "price_floor": "price below the plausible floor (parts/bait/installment teaser)",
    "sale_listing": "flat for sale, not for rent",
    "model": "different model than requested",
}


# ------------------------------------------------------------------ messages

def _scrub_phones(text: str) -> str:
    """Replace any phone-shaped digit run with its masked form."""
    def _repl(m):
        normalized = normalize_phone(m.group(0))
        return mask_phone(normalized) if normalized else m.group(0)
    return _PHONE_SCRUB_RE.sub(_repl, text or "")


def _short_title(title: str, limit: int = 70) -> str:
    clean = _scrub_phones((title or "").strip())
    return clean if len(clean) <= limit else clean[:limit].rstrip() + "…"


def _first_messages(request: BuyerRequest, listing: Listing, chars,
                    missing_fields: list) -> tuple[str, str]:
    """Personalized first seller messages (uz, ru) for one listing."""
    title = _short_title(listing.title)
    detail_uz = chars.line("uz") or (listing.location or "")
    detail_ru = chars.line("ru") or (listing.location or "")
    if missing_fields:
        ask_uz = clarification_question(missing_fields, "uz", greeting=False)
        ask_ru = clarification_question(missing_fields, "ru", greeting=False)
    elif request.category == "rent":
        ask_uz = "Hali bo'shmi? Narxi bo'yicha gaplashsak bo'ladimi?"
        ask_ru = "Ещё свободна? Можно обсудить цену?"
    else:
        ask_uz = "Hali sotilyaptimi? Narxi bo'yicha gaplashsak bo'ladimi?"
        ask_ru = "Ещё продаётся? Можно обсудить цену?"
    uz = f"Assalomu alaykum! «{title}» e'loningizni ko'rdim"
    if detail_uz:
        uz += f" ({detail_uz})"
    uz += f". {ask_uz}"
    ru = f"Здравствуйте! Видел ваше объявление «{title}»"
    if detail_ru:
        ru += f" ({detail_ru})"
    ru += f". {ask_ru}"
    return _scrub_phones(uz), _scrub_phones(ru)


# ------------------------------------------------------------------ scoring

def priority_score(savings_uzs, verdict: str, phone_masked: str,
                   damage_flags, budget_uzs=None) -> float:
    """Outreach priority: savings potential + match quality + bonuses.

    Savings are normalized against the request budget (max 50 points),
    matches add 30, missing 15, a reachable masked phone adds 10, and a
    clean listing (no damage flags) adds 10.
    """
    savings = savings_uzs or 0
    if budget_uzs:
        savings_part = min(50.0, savings / budget_uzs * 50.0)
    else:
        savings_part = min(50.0, savings / 1_000_000.0)
    match_part = {"matches": 30.0, "missing": 15.0}.get(verdict, 0.0)
    phone_part = 10.0 if phone_masked else 0.0
    clean_part = 10.0 if not damage_flags else 0.0
    return round(savings_part + match_part + phone_part + clean_part, 2)


def _masked_of(contact) -> str:
    """Masked phone from a SellerContact/dict; never touches raw digits."""
    if contact is None:
        return ""
    if isinstance(contact, dict):
        return str(contact.get("phone_masked") or "")
    return str(getattr(contact, "phone_masked", "") or "")


def _item_id(listing: Listing) -> str:
    if listing.offer_id:
        return str(listing.offer_id)
    return hashlib.sha1((listing.url or listing.title).encode("utf-8")).hexdigest()[:12]


# ------------------------------------------------------------------ analysis

def analyze_listing(request, listing: Listing, contact_fn=extract_seller_contact,
                    seller_factory=None) -> dict:
    """Full per-listing analysis -> one pipeline100 item dict.

    The phones endpoint (contact_fn) runs only for listings that pass
    the filter (matches/missing). Only the masked phone is stored.
    """
    spec = _as_spec(request)
    req = spec.request
    listing.fill_prices()
    extract_condition(listing)
    chars = characteristics_of(listing)
    verdict = classify(chars, req)
    fail_reason = _filter_fail_reason(req, listing)

    if fail_reason:
        verdict_status = "fails"
        missing_fields: list = []
        failed_fields = list(verdict.failed_fields) + [fail_reason]
    else:
        verdict_status = verdict.status
        missing_fields = list(verdict.missing_fields)
        failed_fields = list(verdict.failed_fields)

    phone_masked = ""
    if verdict_status in ("matches", "missing"):
        try:
            phone_masked = _masked_of(contact_fn(listing))
        except Exception:
            phone_masked = ""

    if verdict_status == "fails":
        first_uz, first_ru = "", ""
        opening = None
        reason_text = _FAIL_REASON_TEXT.get(fail_reason, "") if fail_reason else \
            f"fails the filter ({', '.join(failed_fields)})"
        simulation = {
            "label": "simulation",
            "outcome": "filter_fail",
            "agreed_price_uzs": None,
            "savings_uzs": 0,
            "commission_uzs": 0,
            "transcript": [["system", f"Filter: {reason_text}. No haggle."]],
        }
    else:
        first_uz, first_ru = _first_messages(req, listing, chars, missing_fields)
        opening = opening_offer(listing.price_uzs, req.budget_uzs)
        factory = seller_factory or _default_seller_factory
        seller = factory(req, listing)
        flow = run_flow(req, listing, seller=seller)
        savings, commission = commission_uzs(listing.price_uzs, flow.agreed_price_uzs)
        simulation = {
            "label": "simulation",
            "outcome": flow.outcome,
            "agreed_price_uzs": flow.agreed_price_uzs,
            "savings_uzs": savings,
            "commission_uzs": commission,
            "transcript": [[who, _scrub_phones(text)] for who, text in flow.transcript],
        }

    damage_flags = sorted(listing.damage_flags or [])
    score = priority_score(simulation["savings_uzs"], verdict_status,
                           phone_masked, damage_flags, req.budget_uzs)
    return {
        "id": _item_id(listing),
        "request_id": spec.id,
        "request_label": spec.label,
        "supplementary": spec.supplementary,
        "title": _scrub_phones(listing.title),
        "url": listing.url,
        "source": listing.source,
        "location": listing.location or "",
        "posted_at": listing.posted_at or "",
        "price_uzs": listing.price_uzs,
        "price_usd": listing.price_usd,
        "chars_line": chars.line("uz"),
        "chars_line_en": chars.line("en"),
        "characteristics": {
            "year": chars.year,
            "mileage_km": chars.mileage_km,
            "transmission": chars.transmission,
            "fuel": chars.fuel,
            "paint_parts": chars.paint_parts,
            "documents": chars.documents,
            "storage_gb": chars.storage_gb,
            "battery_pct": chars.battery_pct,
            "opened": chars.opened,
            "rooms": chars.rooms,
            "model_suffix": chars.model_suffix,
            "model_seen": chars.model_seen,
        },
        "condition_notes": list(listing.condition_notes or []),
        "damage_flags": damage_flags,
        "verdict": verdict_status,
        "missing_fields": missing_fields,
        "failed_fields": failed_fields,
        "phone_masked": phone_masked,
        "telegram_resolve": "pending_session",
        "first_message_uz": first_uz,
        "first_message_ru": first_ru,
        "opening_offer_uzs": opening,
        "max_offer_uzs": req.budget_uzs,
        "simulation": simulation,
        "priority_score": score,
        "priority_rank": None,
    }


# ------------------------------------------------------------------ outputs

def _outcome_bucket(outcome: str) -> str:
    return {
        "agreed": "deals",
        "walked_away": "walk_aways",
        "filter_fail": "filter_fails",
    }.get(outcome, "unconfirmed")  # unconfirmed + handoff


def build_outputs(items, specs=None, when: datetime | None = None,
                  label: str | None = None) -> dict:
    """Rank items, compute totals/queue/report. Pure: no I/O, no network."""
    specs = specs if specs is not None else build_requests()
    when = when or datetime.now(TASHKENT)
    generated_at = when.isoformat()
    generated_label = label or f"{when.strftime('%Y-%m-%d %H:%M')} +05, live OLX"

    ranked = sorted(
        items,
        key=lambda i: (-(i.get("priority_score") or 0),
                       -(i["simulation"]["savings_uzs"] or 0),
                       i.get("price_uzs") or 10**18,
                       i.get("title") or ""),
    )
    for rank, item in enumerate(ranked, 1):
        item["priority_rank"] = rank

    totals = {
        "analyzed": len(ranked),
        "processed": len(ranked),
        "passed": sum(1 for i in ranked if i["verdict"] in ("matches", "missing")),
        "matches": sum(1 for i in ranked if i["verdict"] == "matches"),
        "missing": sum(1 for i in ranked if i["verdict"] == "missing"),
        "deals": 0, "walk_aways": 0, "unconfirmed": 0, "filter_fails": 0,
        "with_phone_masked": sum(1 for i in ranked if i["phone_masked"]),
        "total_savings_uzs": 0, "total_savings_usd": 0.0,
        "total_commission_uzs": 0, "queue_ready": 0,
    }
    for item in ranked:
        totals[_outcome_bucket(item["simulation"]["outcome"])] += 1
        totals["total_savings_uzs"] += item["simulation"]["savings_uzs"] or 0
        totals["total_commission_uzs"] += item["simulation"]["commission_uzs"] or 0
    totals["total_savings_usd"] = round(totals["total_savings_uzs"] / uzs_per_usd(), 2)

    request_rows = []
    for spec in specs:
        mine = [i for i in ranked if i["request_id"] == spec.id]
        request_rows.append({
            "id": spec.id,
            "label": spec.label,
            "summary": spec.request.summary("en"),
            "budget_uzs": spec.request.budget_uzs,
            "supplementary": spec.supplementary,
            "analyzed": len(mine),
            "deals": sum(1 for i in mine if i["simulation"]["outcome"] == "agreed"),
            "total_savings_uzs": sum(i["simulation"]["savings_uzs"] or 0 for i in mine),
        })

    eligible = [i for i in ranked
                if i["phone_masked"] and i["verdict"] in ("matches", "missing")
                and not i["damage_flags"]]
    queue_items = []
    for rank, item in enumerate(eligible[:QUEUE_CAP_TODAY], 1):
        # Human voice layer: originals preserved verbatim, casual
        # humanized variants + detected seller language added.
        queue_items.append(humanize_first_message({
            "rank": rank,
            "listing_id": item["id"],
            "request_label": item["request_label"],
            "title": item["title"],
            "url": item["url"],
            "phone_masked": item["phone_masked"],
            "first_message_uz": item["first_message_uz"],
            "first_message_ru": item["first_message_ru"],
            "opening_offer_uzs": item["opening_offer_uzs"],
            "max_offer_uzs": item["max_offer_uzs"],
            "status": "queued_pending_approval",
        }))
    totals["queue_ready"] = len(queue_items)

    pipeline = {
        "generated_at": generated_at,
        "generated_label": generated_label,
        "totals": totals,
        "requests": request_rows,
        "items": ranked,
    }
    queue = {
        "generated_at": generated_at,
        "humanizer_version": HUMANIZER_VERSION,
        "rules": ANTI_SPAM_RULES,
        "cap_today": QUEUE_CAP_TODAY,
        "spacing_minutes": QUEUE_SPACING_MINUTES,
        "spacing_seconds": QUEUE_SPACING_SECONDS,
        "quiet_hours": QUEUE_QUIET_HOURS,
        "starts": QUEUE_STARTS,
        "first3_note": FIRST3_NOTE,
        "eligible_total": len(eligible),
        "items": queue_items,
    }
    # Enrich each row for outreach readiness: price, language,
    # clarification questions from missing characteristics, hard
    # max, and per-item safety metadata. Idempotent; also runnable
    # standalone via scripts/finalize_outreach_queue.py.
    queue = enrich_queue(queue, pipeline, when=when)
    return {"pipeline": pipeline, "queue": queue,
            "report": build_report(pipeline, queue)}


def _md_cell(text) -> str:
    return str(text or "").replace("|", "/").replace("\n", " ")


def _uzs(value) -> str:
    return fmt_uzs(value) or "0 so'm"


def build_report(pipeline: dict, queue: dict) -> str:
    totals = pipeline["totals"]
    items = pipeline["items"]
    lines = [
        "# Savdo AI: 100-listing pipeline",
        "",
        f"Generated {pipeline['generated_label']}. "
        f"Analyzed {totals['analyzed']} unique OLX listings "
        f"({totals['passed']} passed the filter, {totals['filter_fails']} filter fails).",
        "",
        "Selection: each category pool was ranked by filter verdict "
        "(matches first, then missing-data, then fails) with the existing "
        "search rank score breaking ties, then round-robin selected across "
        "requests to the target. Totals count everything selected through "
        "the filter, fails included.",
        "",
        "Honest status: haggle results below are **simulations** "
        "(ScriptedSeller floor at 90% of the seller's ask). "
        "**No seller has been contacted yet.** Telegram resolve is "
        "pending the session (QR scan).",
        "",
        "## Totals",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Analyzed (processed through filter) | {totals['analyzed']} |",
        f"| Passed filter (matches + missing) | {totals['passed']} "
        f"({totals['matches']} matches, {totals['missing']} missing data) |",
        f"| Deals (simulated) | {totals['deals']} |",
        f"| Walk-aways (simulated) | {totals['walk_aways']} |",
        f"| Unconfirmed (seller data still missing) | {totals['unconfirmed']} |",
        f"| Filter fails | {totals['filter_fails']} |",
        f"| With masked seller phone | {totals['with_phone_masked']} |",
        f"| Queue ready today (cap {queue['cap_today']}) | {totals['queue_ready']} "
        f"of {queue['eligible_total']} eligible |",
        f"| Total simulated savings | {_uzs(totals['total_savings_uzs'])} "
        f"({fmt_usd(totals['total_savings_usd'])}) |",
        f"| Total commission (10% of savings) | {_uzs(totals['total_commission_uzs'])} |",
        "",
        "## Per request",
        "",
        "| Request | Budget | Analyzed | Deals (sim) | Simulated savings |",
        "|---|---|---|---|---|",
    ]
    for row in pipeline["requests"]:
        lines.append(
            f"| {_md_cell(row['label'])} | {fmt_uzs(row['budget_uzs'])} | "
            f"{row['analyzed']} | {row['deals']} | {_uzs(row['total_savings_uzs'])} |"
        )
    top_savings = sorted(
        (i for i in items if (i["simulation"]["savings_uzs"] or 0) > 0),
        key=lambda i: -(i["simulation"]["savings_uzs"] or 0),
    )[:10]
    lines += ["", "## Top 10 by simulated savings", ""]
    if top_savings:
        lines += [
            "| # | Listing | Seller price | Agreed (sim) | Savings | Commission |",
            "|---|---|---|---|---|---|",
        ]
        for n, item in enumerate(top_savings, 1):
            sim = item["simulation"]
            lines.append(
                f"| {n} | [{_md_cell(_short_title(item['title'], 60))}]({item['url']}) | "
                f"{fmt_uzs(item['price_uzs'])} | {fmt_uzs(sim['agreed_price_uzs'])} | "
                f"{_uzs(sim['savings_uzs'])} | {_uzs(sim['commission_uzs'])} |"
            )
    else:
        lines.append("No simulated deals with savings in this run.")
    lines += [
        "",
        f"## Outreach queue (top {queue['cap_today']})",
        "",
        f"Queue order is by priority score (savings potential, match quality, "
        f"reachable phone, clean condition). {queue['first3_note']}: the first "
        f"3 slots go to the earlier approval sheet rows and must be re-approved "
        f"before anything sends. All rows are queued_pending_approval.",
        "",
    ]
    if queue["items"]:
        lines += [
            "| Rank | Listing | Request | Phone (masked) | Opening offer |",
            "|---|---|---|---|---|",
        ]
        for q in queue["items"]:
            lines.append(
                f"| {q['rank']} | [{_md_cell(_short_title(q['title'], 60))}]({q['url']}) | "
                f"{_md_cell(q['request_label'])} | {q['phone_masked']} | "
                f"{_uzs(q['opening_offer_uzs'])} |"
            )
    else:
        lines.append("No queue-ready listings in this run (need a masked phone, "
                     "a matches/missing verdict, and no damage flags).")
    lines += ["", "## Anti-spam rules", ""]
    for key, text in queue["rules"].items():
        lines.append(f"- **{key}**: {text}")
    lines += [
        "",
        "## Wake-up sequence",
        "",
        "1. David scans the Telegram QR code so the session exists "
        "(telegram_resolve is pending_session until then).",
        "2. David approves the first 3 queue rows "
        "(first 3 = earlier approval sheet rows, re-approve).",
        "3. Outreach starts: one first message every 10 minutes, "
        "cap 30 today, quiet hours 23:00-08:00 +05.",
        "4. Clarification first where data is missing; haggle only after "
        "the seller confirms. Never offer above the max offer in the queue.",
        "5. Stop the whole run on any Telegram flood/limit warning or a "
        "seller opt-out. Every transcript lands in the proof log.",
        "",
        "Full per-listing data: data/pipeline100.json. "
        "Machine-readable queue: data/outreach_queue.json.",
        "",
    ]
    return "\n".join(lines)


def write_outputs(outputs: dict, pipeline_path: str = DEFAULT_PIPELINE_PATH,
                  queue_path: str = DEFAULT_QUEUE_PATH,
                  report_path: str = DEFAULT_REPORT_PATH) -> dict:
    for path in (pipeline_path, queue_path, report_path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(pipeline_path, "w", encoding="utf-8") as fh:
        json.dump(outputs["pipeline"], fh, ensure_ascii=False, indent=2)
    with open(queue_path, "w", encoding="utf-8") as fh:
        json.dump(outputs["queue"], fh, ensure_ascii=False, indent=2)
    with open(report_path, "w", encoding="utf-8") as fh:
        fh.write(outputs["report"])
    return {"pipeline": pipeline_path, "queue": queue_path, "report": report_path}


# ------------------------------------------------------------------ pipeline

def run_pipeline(target: int = 100, search_fn=search_olx,
                 contact_fn=extract_seller_contact, sleep_fn=time.sleep,
                 delay_s: float = API_DELAY_S, specs=None,
                 when: datetime | None = None, label: str | None = None,
                 log=print) -> dict:
    """Fetch -> analyze -> outputs. Network fully injectable for tests."""
    specs = specs if specs is not None else build_requests()
    selected = collect_listings(specs, target=target, search_fn=search_fn,
                                sleep_fn=sleep_fn, delay_s=delay_s, log=log)
    contact_calls = {"n": 0}

    def delayed_contact(listing):
        if contact_calls["n"] > 0:
            sleep_fn(delay_s)
        contact_calls["n"] += 1
        return contact_fn(listing)

    items = []
    for spec, listing in selected:
        items.append(analyze_listing(spec, listing, contact_fn=delayed_contact))
    outputs = build_outputs(items, specs=specs, when=when, label=label)
    totals = outputs["pipeline"]["totals"]
    log(f"[pipeline100] analyzed {totals['analyzed']}, passed {totals['passed']}, "
        f"deals(sim) {totals['deals']}, walk-aways {totals['walk_aways']}, "
        f"unconfirmed {totals['unconfirmed']}, filter fails {totals['filter_fails']}, "
        f"phones {totals['with_phone_masked']}, queue {totals['queue_ready']}")
    if totals["analyzed"] < target:
        log(f"[pipeline100] SHORTFALL: {totals['analyzed']} unique listings "
            f"available, target was {target}")
    return outputs


# ------------------------------------------------------------------ offline fixtures

def _fixture_listing(query, title, url, price_uzs, description, offer_id,
                     location="Toshkent"):
    listing = Listing(source="olx", title=title, url=url, price_uzs=price_uzs,
                      description=description, location=location,
                      posted_at="2026-12-20T00:00:00+05:00", offer_id=offer_id,
                      olx_chat=True)
    return query, listing.fill_prices()


_FIXTURE_ROWS = [
    _fixture_listing("iPhone 15 Pro Max", "iPhone 15 Pro Max 256 GB",
                     "https://www.olx.uz/d/fixture-ip15pm-1.html", 6_200_000,
                     "iPhone 15 Pro Max 256 GB, batareya 91%, holati ideal, quti bor",
                     "fx-ip15-1"),
    _fixture_listing("iPhone 15 promax", "iPhone 15 Pro Max 256 GB",
                     "https://www.olx.uz/d/fixture-ip15pm-1.html", 6_200_000,
                     "iPhone 15 Pro Max 256 GB, batareya 91%, holati ideal, quti bor",
                     "fx-ip15-1"),  # duplicate URL: dedupe must drop it
    _fixture_listing("iPhone 15 Pro Max", "iPhone 15 Pro Max 256 GB ekrani almashtirilgan",
                     "https://www.olx.uz/d/fixture-ip15pm-2.html", 5_800_000,
                     "iPhone 15 Pro Max 256 GB, ekrani almashtirilgan, batareya 90%",
                     "fx-ip15-2"),
    _fixture_listing("iPhone 13", "iPhone 13 128 GB",
                     "https://www.olx.uz/d/fixture-ip13-1.html", 3_400_000,
                     "iPhone 13 128 GB, batareya 88%, ochilmagan, quti bor",
                     "fx-ip13-1"),
    _fixture_listing("iPhone 13", "iPhone 13 128 GB yaxshi holatda",
                     "https://www.olx.uz/d/fixture-ip13-2.html", 3_600_000,
                     "iPhone 13 128 GB, batareya 90%, holati yaxshi",
                     "fx-ip13-2"),
    _fixture_listing("Cobalt", "Cobalt 2021 avtomat",
                     "https://www.olx.uz/d/fixture-cobalt-1.html", 125_000_000,
                     "Cobalt 2021 avtomat, probeg 45 ming km, kraska yo'q, 125 mln",
                     "fx-cobalt-1"),
    _fixture_listing("Cobalt", "Cobalt 2021",
                     "https://www.olx.uz/d/fixture-cobalt-2.html", 110_000_000,
                     "Cobalt 2021, narxi 110 mln, Toshkent",
                     "fx-cobalt-2"),
    _fixture_listing("Cobalt", "Cobalt 2015",
                     "https://www.olx.uz/d/fixture-cobalt-3.html", 70_000_000,
                     "Cobalt 2015 mexanika, probeg 180 ming km, 70 mln",
                     "fx-cobalt-3"),
    _fixture_listing("Spark", "Spark 2019",
                     "https://www.olx.uz/d/fixture-spark-1.html", 55_000_000,
                     "Spark 2019, probeg 90 ming km, mexanika, 55 mln",
                     "fx-spark-1"),
    _fixture_listing("Malibu", "Malibu 2021",
                     "https://www.olx.uz/d/fixture-malibu-1.html", 280_000_000,
                     "Malibu 2021, probeg 60 ming km, avtomat, 280 mln",
                     "fx-malibu-1"),
    _fixture_listing("1 xonali kvartira arenda", "1 xonali kvartira arenda",
                     "https://www.olx.uz/d/fixture-rent-1.html", 3_500_000,
                     "1 xonali kvartira, arenda, Toshkent, 3 500 000 som",
                     "fx-rent-1"),
    _fixture_listing("Samsung Galaxy S23", "Samsung Galaxy S23 256 GB",
                     "https://www.olx.uz/d/fixture-s23-1.html", 4_500_000,
                     "Samsung Galaxy S23 256 GB, batareya 92%, quti bor",
                     "fx-s23-1"),
    _fixture_listing("Nexia", "Nexia 3 2020",
                     "https://www.olx.uz/d/fixture-nexia-1.html", 85_000_000,
                     "Nexia 3 2020, probeg 70 ming km, mexanika, 85 mln",
                     "fx-nexia-1"),
    _fixture_listing("Lacetti", "Lacetti 2016",
                     "https://www.olx.uz/d/fixture-lacetti-1.html", 70_000_000,
                     "Lacetti 2016, probeg 150 ming km, mexanika, 70 mln",
                     "fx-lacetti-1"),
]


def fixture_search(query: str, limit: int = 50) -> list:
    """Offline OLX stand-in: fixture listings tagged with this query."""
    return [listing for q, listing in _FIXTURE_ROWS if q == query][:limit]


def fixture_contact(listing: Listing) -> SellerContact:
    """Offline contact stand-in. The number is a fixture, masked on output."""
    if listing.offer_id == "fx-cobalt-2":
        return SellerContact(olx_offer_id=listing.offer_id, sources=["fixture"])
    return SellerContact(phone="+998900000001", olx_chat_available=True,
                         olx_offer_id=listing.offer_id, sources=["fixture"])


# ------------------------------------------------------------------ CLI

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Savdo AI 100-listing pipeline")
    parser.add_argument("--target", type=int, default=100,
                        help="unique listings to analyze (default 100)")
    parser.add_argument("--offline-fixtures", action="store_true",
                        help="run on built-in fixtures, no network")
    parser.add_argument("--data-dir", default=os.path.join(REPO_ROOT, "data"),
                        help="directory for pipeline100.json / outreach_queue.json")
    parser.add_argument("--report", default=DEFAULT_REPORT_PATH,
                        help="markdown report path")
    args = parser.parse_args(argv)

    when = datetime.now(TASHKENT)
    if args.offline_fixtures:
        outputs = run_pipeline(target=args.target, search_fn=fixture_search,
                               contact_fn=fixture_contact, sleep_fn=lambda s: None,
                               when=when,
                               label=f"{when.strftime('%Y-%m-%d %H:%M')} +05, offline fixtures")
    else:
        outputs = run_pipeline(target=args.target, when=when)
    paths = write_outputs(
        outputs,
        pipeline_path=os.path.join(args.data_dir, "pipeline100.json"),
        queue_path=os.path.join(args.data_dir, "outreach_queue.json"),
        report_path=args.report,
    )
    totals = outputs["pipeline"]["totals"]
    print(f"Analyzed {totals['analyzed']} (passed {totals['passed']}, "
          f"filter fails {totals['filter_fails']}), deals(sim) {totals['deals']}, "
          f"savings {fmt_uzs(totals['total_savings_uzs'])}, queue {totals['queue_ready']}")
    for name, path in paths.items():
        print(f"  {name}: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
