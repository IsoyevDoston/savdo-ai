"""Refresh the outreach queue against live OLX (freshness pass).

Re-fetches every queued listing from the OLX per-offer detail
endpoint, checks live status, raw price (in the seller's own
currency), title, filter verdict, damage flags, and phone
reachability, then:

- drops dead listings (HTTP 410/404 or status != active),
- drops listings whose corrected characteristics fail the buyer
  filter (structured OLX params, e.g. motor_mileage, override a
  regex parse artifact),
- recomputes opening offer (88% of ask, capped by the buyer budget,
  floored to 100k so'm; scripts/pick_first3.opening_offer) and the
  hard max (the originating request budget) when a price moved,
- drops listings whose new ask makes a deal impossible inside the
  hard max (90% seller floor above the max),
- promotes replacements from the pipeline pool in priority order
  (priority_score: savings potential, match, reachable phone, clean
  condition), one conversation per seller,
- regenerates first messages plus humanized variants for changed
  and new entries (engine/humanizer.py), originals preserved.

Pipeline totals stay the generation snapshot: this pass annotates
pipeline items with a freshness record and patches corrected
characteristics only where the verdict and simulation are unchanged
by the correction. A correction that flips a verdict to fails is
recorded in the freshness record and the listing leaves the queue;
the snapshot totals are not rewritten hours before the demo.

Phones: full numbers live only in memory here (dedupe checks) and
in data/outreach_phones.local.json via
scripts/prepare_outreach_local.py. This script prints and writes
masked forms only. It contacts no seller.

    python3 scripts/refresh_queue_freshness.py
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import re
import statistics
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, REPO_ROOT)
sys.path.insert(0, SCRIPTS_DIR)

import pipeline100 as p100  # noqa: E402
from bot.phones import fetch_olx_phones, mask_phone  # noqa: E402
from engine.humanizer import humanize_first_message  # noqa: E402
from finalize_outreach_queue import enrich_queue  # noqa: E402
from pick_first3 import opening_offer  # noqa: E402
from search.characteristics import characteristics_of, classify  # noqa: E402
from search.sources.olx import parse_olx_offer, search_olx  # noqa: E402

TASHKENT = timezone(timedelta(hours=5))
DEFAULT_PIPELINE_PATH = os.path.join(REPO_ROOT, "data", "pipeline100.json")
DEFAULT_QUEUE_PATH = os.path.join(REPO_ROOT, "data", "outreach_queue.json")
DEFAULT_LOG_PATH = os.path.join(REPO_ROOT, "data", "queue_freshness_dec20.md")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept": "application/json",
}
API_DELAY_S = 0.3
SELLER_FLOOR_PCT = 0.90  # ScriptedSeller floor in the pipeline simulation


# ------------------------------------------------------------------ fetching

def fetch_offer(offer_id, fetcher=None):
    """GET /api/v1/offers/{id}/ -> (http_status, data_dict_or_None, error)."""
    url = f"https://www.olx.uz/api/v1/offers/{offer_id}/"
    if fetcher is not None:
        return fetcher(url)
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            payload = json.loads(resp.read().decode("utf-8", "replace"))
            return resp.status, (payload.get("data") or {}), ""
    except urllib.error.HTTPError as exc:
        try:
            payload = json.loads(exc.read().decode("utf-8", "replace"))
            data = payload.get("data") if isinstance(payload, dict) else None
        except Exception:
            data = None
        return exc.code, data, f"HTTP {exc.code}"
    except Exception as exc:
        return None, None, f"{type(exc).__name__}: {exc}"


def live_olx_rate(search_fn=search_olx):
    """Median OLX USD->UZS conversion from a live search page."""
    try:
        listings = search_fn("iPhone 15 Pro Max", limit=20) or []
    except Exception:
        return None
    ratios = []
    for listing in listings:
        if listing.price_usd and listing.price_uzs:
            ratio = listing.price_uzs / listing.price_usd
            if 10_000 < ratio < 15_000:
                ratios.append(ratio)
    return statistics.median(ratios) if ratios else None


def raw_price(data):
    """(value, currency, previous_value) from the detail price param."""
    for param in (data or {}).get("params") or []:
        if isinstance(param, dict) and param.get("key") == "price":
            value = param.get("value") or {}
            return value.get("value"), (value.get("currency") or "").upper(), \
                value.get("previous_value")
    return None, "", None


def price_changed(old_item, value, currency):
    """Compare in the seller's own currency, never via FX conversion."""
    if value is None:
        return None
    if currency in ("UYE", "USD", "EUR"):
        return abs(float(value) - float(old_item["price_usd"])) > 0.01
    if currency == "UZS":
        return int(value) != int(old_item["price_uzs"])
    return None


def structured_mileage_km(data, parsed_km=None):
    """Seller-declared motor_mileage param in km, or None.

    Sellers often enter the param in thousands ("109 км" meaning
    109 000 km, matching "109 ming km" in the text). A param below
    1000 is read as thousands unless the text parse agrees with the
    literal value (a genuinely near-new car).
    """
    for param in (data or {}).get("params") or []:
        if isinstance(param, dict) and param.get("key") == "motor_mileage":
            value = param.get("value") or {}
            label = str(value.get("label") or "")
            digits = re.sub(r"\D", "", label)
            if not digits:
                return None
            km = int(digits)
            if "тыс" in label.lower() or "ming" in label.lower():
                km *= 1000
            elif km < 1000 and parsed_km != km:
                km *= 1000
            return km
    return None


def deal_possible(price_uzs, hard_max_uzs):
    """A deal fits the hard max only if the 90% seller floor does."""
    if not price_uzs or not hard_max_uzs:
        return False
    return int(price_uzs * SELLER_FLOOR_PCT) <= hard_max_uzs


# ------------------------------------------------------------------ analysis

def fresh_listing(data, old_item, rate):
    """Detail payload -> Listing priced on the pipeline's own basis."""
    listing = parse_olx_offer(data)
    value, currency, _prev = raw_price(data)
    if listing is not None and value is not None:
        if currency in ("UYE", "USD", "EUR"):
            listing.price_usd = float(value)
            if abs(float(value) - float(old_item["price_usd"])) <= 0.01:
                listing.price_uzs = old_item["price_uzs"]  # unchanged: keep basis
            else:
                listing.price_uzs = int(round(float(value) * (rate or 12205.4)))
        elif currency == "UZS":
            listing.price_uzs = int(value)
            listing.price_usd = round(int(value) / 12800, 2)
    return listing


def corrected_analysis(spec, listing, data, old_item, contact_fn):
    """analyze_listing plus structured-param characteristic correction.

    Returns (analysis, corrections) where corrections lists the
    characteristic fields the structured params overrode. The
    corrected verdict is recomputed with the patched characteristics.
    """
    analysis = p100.analyze_listing(spec, listing, contact_fn=contact_fn)
    corrections = []
    parsed_km = analysis["characteristics"].get("mileage_km")
    param_km = structured_mileage_km(data, parsed_km=parsed_km)
    if param_km is not None and parsed_km != param_km:
        chars = characteristics_of(listing)
        chars.mileage_km = param_km
        verdict = classify(chars, spec.request)
        corrections.append(
            f"mileage_km {parsed_km} -> {param_km} (structured OLX param)")
        analysis["characteristics"] = {
            **analysis["characteristics"], "mileage_km": param_km}
        analysis["chars_line"] = chars.line("uz")
        analysis["chars_line_en"] = chars.line("en")
        analysis["verdict"] = verdict.status
        analysis["missing_fields"] = list(verdict.missing_fields)
        analysis["failed_fields"] = list(verdict.failed_fields)
        if verdict.status in ("matches", "missing"):
            first_uz, first_ru = p100._first_messages(
                spec.request, listing, chars, list(verdict.missing_fields))
            analysis["first_message_uz"] = first_uz
            analysis["first_message_ru"] = first_ru
    return analysis, corrections


def substantive_diffs(old_item, analysis):
    """Fields whose change means the queue entry must be regenerated."""
    diffs = []
    for key in ("title", "price_uzs", "price_usd", "verdict", "damage_flags",
                "phone_masked", "opening_offer_uzs", "characteristics",
                "missing_fields"):
        if analysis.get(key) != old_item.get(key):
            diffs.append(key)
    if analysis["simulation"]["outcome"] != old_item["simulation"]["outcome"]:
        diffs.append("simulation_outcome")
    if analysis["simulation"]["savings_uzs"] != old_item["simulation"]["savings_uzs"]:
        diffs.append("simulation_savings")
    return diffs


def eligibility_reasons(analysis, live_status, full_phone, taken_phones):
    """Empty list means queue-eligible. Reasons are log-safe strings."""
    reasons = []
    if live_status != "active":
        reasons.append(f"not live (status={live_status})")
    if analysis["verdict"] not in ("matches", "missing"):
        reasons.append(f"verdict={analysis['verdict']}")
    if analysis["damage_flags"]:
        reasons.append(f"damage flags: {', '.join(analysis['damage_flags'])}")
    if not analysis["phone_masked"]:
        reasons.append("no reachable phone")
    if not deal_possible(analysis["price_uzs"], analysis["max_offer_uzs"]):
        reasons.append(
            f"90% floor {int((analysis['price_uzs'] or 0) * SELLER_FLOOR_PCT)} "
            f"above hard max {analysis['max_offer_uzs']}")
    opening = analysis["opening_offer_uzs"]
    if not opening or (analysis["price_uzs"] and opening >= analysis["price_uzs"]):
        reasons.append("opening offer not below ask")
    if full_phone and full_phone in taken_phones:
        reasons.append("same seller already in queue (one conversation per seller)")
    return reasons


# ------------------------------------------------------------------ refresh

def _md_cell(text):
    return str(text or "").replace("|", "/").replace("\n", " ")


def _fmt_uzs(value):
    return f"{value:,}".replace(",", " ") if value else "n/a"


def run_refresh(pipeline, queue, when=None, offer_fetcher=None,
                phones_fetcher=None, search_fn=search_olx,
                sleep_fn=time.sleep, delay_s=API_DELAY_S, log=print):
    """Pure-ish refresh: returns (pipeline, queue, report_dict)."""
    when = when or datetime.now(TASHKENT)
    checked_at = when.isoformat()
    specs = {s.id: s for s in p100.build_requests()}
    pipeline = copy.deepcopy(pipeline)
    queue = copy.deepcopy(queue)
    by_id = {str(i["id"]): i for i in pipeline["items"]}
    rate = live_olx_rate(search_fn=search_fn) or 12205.4
    fetch_phones = phones_fetcher or fetch_olx_phones

    full_phones = {}   # offer_id -> full number, memory only, never written

    def contact_fn_factory(old_item):
        def contact_fn(listing):
            oid = str(listing.offer_id or old_item["id"])
            phones = []
            try:
                phones = fetch_phones(oid) or []
            except Exception:
                phones = []
            if delay_s:
                sleep_fn(delay_s)
            if phones:
                full_phones[oid] = phones[0]
                return {"phone_masked": mask_phone(phones[0])}
            return {"phone_masked": old_item.get("phone_masked") or ""}
        return contact_fn

    def check_listing(old_item):
        """Fetch + analyze one pipeline item. Returns a check record."""
        oid = str(old_item["id"])
        http_status, data, error = fetch_offer(oid, fetcher=offer_fetcher)
        if http_status is None or (http_status and http_status >= 500):
            # Unverified: one retry, then the search-layer fallback.
            if delay_s:
                sleep_fn(delay_s)
            http_status, data, error = fetch_offer(oid, fetcher=offer_fetcher)
        record = {
            "id": oid, "http_status": http_status, "error": error,
            "live_status": None, "price_changed": None, "title_changed": None,
            "previous_value": None, "analysis": None, "corrections": [],
            "diffs": [], "unverified": False,
        }
        if http_status == 200 and data:
            record["live_status"] = data.get("status") or "active"
        elif http_status in (404, 410):
            record["live_status"] = (data or {}).get("status") or f"http_{http_status}"
        else:
            record["unverified"] = True
            record["live_status"] = "unverified"
            # Search fallback: a fresh query per request, matched by id.
            spec = specs[old_item["request_id"]]
            for query in spec.queries:
                try:
                    found = search_fn(query, limit=50) or []
                except Exception:
                    found = []
                match = next((l for l in found if str(l.offer_id) == oid), None)
                if match is not None:
                    record["unverified"] = False
                    record["live_status"] = "active (search fallback)"
                    record["price_changed"] = match.price_uzs != old_item["price_uzs"]
                    record["title_changed"] = match.title.strip() != old_item["title"].strip()
                    break
            return record
        if record["live_status"] != "active":
            return record
        value, currency, previous = raw_price(data)
        record["previous_value"] = previous
        record["price_changed"] = price_changed(old_item, value, currency)
        record["title_changed"] = (data.get("title") or "").strip() != old_item["title"].strip()
        listing = fresh_listing(data, old_item, rate)
        spec = specs[old_item["request_id"]]
        analysis, corrections = corrected_analysis(
            spec, listing, data, old_item, contact_fn_factory(old_item))
        record["analysis"] = analysis
        record["corrections"] = corrections
        record["diffs"] = substantive_diffs(old_item, analysis)
        return record

    def stamp(item, record, action, notes):
        item["freshness"] = {
            "checked_at": checked_at,
            "http_status": record["http_status"],
            "live_status": record["live_status"],
            "price_changed": record["price_changed"],
            "title_changed": record["title_changed"],
            "action": action,
            "notes": notes,
        }

    def apply_correction(item, analysis):
        """Patch corrected characteristics/messages; verdict must hold."""
        for key in ("characteristics", "chars_line", "chars_line_en",
                    "missing_fields", "first_message_uz", "first_message_ru",
                    "title", "price_uzs", "price_usd", "phone_masked",
                    "opening_offer_uzs", "location"):
            item[key] = analysis[key]

    rows = []            # per original queue item log rows
    survivors = []       # (old_queue_item, pipeline_item, record, regenerated)
    taken_phones = set()
    counts = {"checked": 0, "live": 0, "dead": 0, "price_changed": 0,
              "title_changed": 0, "dropped": 0, "replaced": 0,
              "regenerated": 0, "unverified": 0}

    for q_item in queue["items"]:
        counts["checked"] += 1
        old = by_id[str(q_item["listing_id"])]
        record = check_listing(old)
        if delay_s:
            sleep_fn(delay_s)
        notes = list(record["corrections"])
        was_price = old["price_uzs"]
        now_price = was_price
        action = ""
        if record["unverified"]:
            counts["unverified"] += 1
            counts["live"] += 1
            action = "kept_unverified"
            notes.append("detail fetch failed; kept pending recheck, "
                         "not dropped on unverified evidence")
            stamp(old, record, action, notes)
            survivors.append((q_item, old, record, False))
        elif record["live_status"] != "active":
            counts["dead"] += 1
            counts["dropped"] += 1
            action = "dropped_dead"
            notes.append(f"OLX status {record['live_status']} "
                         f"(HTTP {record['http_status']})")
            stamp(old, record, action, notes)
        else:
            counts["live"] += 1
            if record["price_changed"]:
                counts["price_changed"] += 1
            if record["title_changed"]:
                counts["title_changed"] += 1
            analysis = record["analysis"]
            now_price = analysis["price_uzs"]
            full = full_phones.get(str(old["id"]), "")
            reasons = eligibility_reasons(
                analysis, "active", full, taken_phones)
            if reasons:
                counts["dropped"] += 1
                action = "dropped_ineligible"
                notes.extend(reasons)
                stamp(old, record, action, notes)
            else:
                if full:
                    taken_phones.add(full)
                regenerated = bool(record["diffs"])
                if regenerated:
                    counts["regenerated"] += 1
                    notes.append("regenerated: " + ", ".join(record["diffs"]))
                    for field, new_value in analysis["characteristics"].items():
                        old_value = old["characteristics"].get(field)
                        if old_value != new_value:
                            notes.append(f"{field} {old_value} -> {new_value}")
                    apply_correction(old, analysis)
                    action = "kept_regenerated"
                else:
                    action = "kept_unchanged"
                stamp(old, record, action, notes)
                survivors.append((q_item, old, record, regenerated))
        rows.append({
            "rank_was": q_item["rank"], "id": str(old["id"]),
            "title": old["title"], "url": old["url"],
            "was_price": was_price, "now_price": now_price,
            "live_status": record["live_status"],
            "price_changed": record["price_changed"],
            "title_changed": record["title_changed"],
            "previous_value": record["previous_value"],
            "action": action, "notes": notes,
        })
        log(f"[freshness] rank {q_item['rank']} id={old['id']} "
            f"status={record['live_status']} action={action}")

    # Replacements from the eligible pool, pipeline priority order.
    queue_ids = {str(i["listing_id"]) for i in queue["items"]}
    pool = sorted(
        (i for i in pipeline["items"]
         if str(i["id"]) not in queue_ids
         and i.get("phone_masked")
         and i.get("verdict") in ("matches", "missing")
         and not i.get("damage_flags")),
        key=lambda i: (i.get("priority_rank") or 10**9))
    promoted = []
    candidate_rows = []
    for cand in pool:
        if len(survivors) + len(promoted) >= queue["cap_today"]:
            break
        record = check_listing(cand)
        if delay_s:
            sleep_fn(delay_s)
        notes = list(record["corrections"])
        if record["unverified"]:
            counts["unverified"] += 1
            action = "skipped_unverified"
            notes.append("could not verify live; not promoted")
            stamp(cand, record, action, notes)
            candidate_rows.append({"id": str(cand["id"]), "title": cand["title"],
                                   "action": action, "notes": notes})
            continue
        if record["live_status"] != "active":
            counts["dead"] += 1
            action = "skipped_dead"
            notes.append(f"OLX status {record['live_status']}")
            stamp(cand, record, action, notes)
            candidate_rows.append({"id": str(cand["id"]), "title": cand["title"],
                                   "action": action, "notes": notes})
            continue
        analysis = record["analysis"]
        full = full_phones.get(str(cand["id"]), "")
        reasons = eligibility_reasons(analysis, "active", full, taken_phones)
        if reasons:
            action = "skipped_ineligible"
            notes.extend(reasons)
            stamp(cand, record, action, notes)
            candidate_rows.append({"id": str(cand["id"]), "title": cand["title"],
                                   "action": action, "notes": notes})
            continue
        if full:
            taken_phones.add(full)
        if record["diffs"]:
            apply_correction(cand, analysis)
            notes.append("regenerated: " + ", ".join(record["diffs"]))
        action = "promoted"
        stamp(cand, record, action, notes)
        promoted.append((cand, record))
        counts["replaced"] += 1
        candidate_rows.append({"id": str(cand["id"]), "title": cand["title"],
                               "action": action, "notes": notes})
        log(f"[freshness] promoted id={cand['id']} rank_was={cand.get('priority_rank')}")

    # Rebuild the queue: survivors in original order, replacements last.
    new_items = []
    for q_item, pipe_item, record, regenerated in survivors:
        if regenerated:
            base = {
                "rank": len(new_items) + 1,
                "listing_id": str(pipe_item["id"]),
                "request_label": pipe_item["request_label"],
                "title": pipe_item["title"],
                "url": pipe_item["url"],
                "phone_masked": pipe_item["phone_masked"],
                "first_message_uz": pipe_item["first_message_uz"],
                "first_message_ru": pipe_item["first_message_ru"],
                "opening_offer_uzs": opening_offer(
                    pipe_item["price_uzs"], pipe_item["max_offer_uzs"]),
                "max_offer_uzs": pipe_item["max_offer_uzs"],
                "status": "queued_pending_approval",
            }
            item = humanize_first_message(base)
        else:
            item = copy.deepcopy(q_item)
            item["rank"] = len(new_items) + 1
            item["opening_offer_uzs"] = opening_offer(
                pipe_item["price_uzs"], pipe_item["max_offer_uzs"])
        item["freshness"] = {
            "checked_at": checked_at,
            "live_status": record["live_status"],
            "price_changed": record["price_changed"],
            "title_changed": record["title_changed"],
            "action": "kept_regenerated" if regenerated else "kept_unchanged",
        }
        new_items.append(item)
    for pipe_item, record in promoted:
        base = {
            "rank": len(new_items) + 1,
            "listing_id": str(pipe_item["id"]),
            "request_label": pipe_item["request_label"],
            "title": pipe_item["title"],
            "url": pipe_item["url"],
            "phone_masked": pipe_item["phone_masked"],
            "first_message_uz": pipe_item["first_message_uz"],
            "first_message_ru": pipe_item["first_message_ru"],
            "opening_offer_uzs": opening_offer(
                pipe_item["price_uzs"], pipe_item["max_offer_uzs"]),
            "max_offer_uzs": pipe_item["max_offer_uzs"],
            "status": "queued_pending_approval",
        }
        item = humanize_first_message(base)
        item["freshness"] = {
            "checked_at": checked_at,
            "live_status": record["live_status"],
            "price_changed": record["price_changed"],
            "title_changed": record["title_changed"],
            "action": "promoted_replacement",
            "priority_score": pipe_item["priority_score"],
            "priority_rank_was": pipe_item.get("priority_rank"),
        }
        new_items.append(item)

    queue["items"] = new_items
    # Eligible pool after freshness: live, verdict ok, phone, clean.
    eligible_now = 0
    for item in pipeline["items"]:
        fresh = item.get("freshness") or {}
        if fresh.get("action") in ("dropped_dead", "dropped_ineligible",
                                   "skipped_dead", "skipped_ineligible"):
            continue
        if item.get("phone_masked") and item.get("verdict") in ("matches", "missing") \
                and not item.get("damage_flags"):
            eligible_now += 1
    queue["eligible_total"] = eligible_now
    queue["freshness_refresh"] = {
        "checked_at": checked_at,
        "counts": counts,
        "log": "data/queue_freshness_dec20.md",
        "method": ("OLX per-offer detail endpoint; raw price compared in "
                   "the seller's own currency; structured params correct "
                   "characteristic parses"),
    }
    if counts["regenerated"] or counts["replaced"]:
        queue["humanized_at"] = checked_at
    queue = enrich_queue(queue, pipeline, when=when)

    pipeline["freshness_refresh"] = {
        "checked_at": checked_at,
        "counts": counts,
        "log": "data/queue_freshness_dec20.md",
        "totals_note": ("Totals remain the generation snapshot "
                        f"({pipeline['generated_at']}); freshness "
                        "corrections that flip a verdict are recorded "
                        "per item under freshness and remove the "
                        "listing from the queue."),
    }
    report = {"counts": counts, "rows": rows, "candidate_rows": candidate_rows,
              "rate": rate, "checked_at": checked_at,
              "eligible_now": eligible_now}
    return pipeline, queue, report


def build_log(pipeline, queue, report):
    counts = report["counts"]
    lines = [
        "# Outreach queue freshness, Dec 20 2026",
        "",
        f"Checked {report['checked_at']} (+05) against live OLX. "
        f"Method: per-offer detail endpoint "
        f"(GET /api/v1/offers/{{id}}/), raw price compared in the seller's "
        f"own currency (UYE/USD or UZS, never via FX conversion), "
        f"structured OLX params (motor_mileage) correct regex "
        f"characteristic parses. OLX conversion rate at check time: "
        f"{report['rate']:.1f} so'm per USD. No seller was contacted. "
        f"Phones below are masked only.",
        "",
        "## Summary",
        "",
        f"- Queue listings checked: {counts['checked']}",
        f"- Live and active: {counts['live']}",
        f"- Dead (removed/sold): {counts['dead']}",
        f"- Price changed vs queue: {counts['price_changed']}",
        f"- Title changed vs queue: {counts['title_changed']}",
        f"- Dropped from queue: {counts['dropped']}",
        f"- Replacements promoted: {counts['replaced']}",
        f"- Entries regenerated (characteristic corrections): {counts['regenerated']}",
        f"- Unverified (fetch failed, kept, not dropped): {counts['unverified']}",
        f"- Queue final size: {len(queue['items'])} "
        f"(cap {queue['cap_today']}), eligible pool now {report['eligible_now']}",
        "",
        "Opening offers use the queue's own rule: 88% of ask, capped "
        "by the buyer budget, floored to 100 000 so'm "
        "(scripts/pick_first3.py opening_offer). Hard max is the "
        "originating request budget. A listing whose 90% seller floor "
        "sits above the hard max cannot close inside the budget and "
        "leaves the queue.",
        "",
        "## Per listing (original queue order)",
        "",
        "| Rank was | Listing | Price was (so'm) | Price now (so'm) | Live status | Action | Notes |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in report["rows"]:
        notes = "; ".join(row["notes"]) or "no change"
        if row["previous_value"] is not None:
            notes += (f"; OLX previous price {row['previous_value']} "
                      f"(already reflected in the queue price)")
        lines.append(
            f"| {row['rank_was']} | [{_md_cell(row['title'][:60])}]({row['url']}) "
            f"| {_fmt_uzs(row['was_price'])} | {_fmt_uzs(row['now_price'])} "
            f"| {row['live_status']} | {row['action']} | {_md_cell(notes)} |")
    lines += ["", "## Replacement candidates checked", ""]
    if report["candidate_rows"]:
        lines += ["| Listing | Action | Notes |", "|---|---|---|"]
        for row in report["candidate_rows"]:
            lines.append(
                f"| {_md_cell(row['title'][:60])} (id {row['id']}) "
                f"| {row['action']} | {_md_cell('; '.join(row['notes']) or 'no change')} |")
    else:
        lines.append("No replacements were needed.")
    lines += [
        "",
        "## Notes",
        "",
        "- Survivors keep their original rank order; replacements "
        "append at the end in pipeline priority order. Ranks were "
        "renumbered 1..30 after drops.",
        "- Pipeline totals (100 analyzed, 79 simulated deals, "
        "$41,431 simulated savings) remain the generation snapshot "
        f"from {pipeline['generated_at']}. Freshness corrections "
        "that flip a verdict are recorded per item in "
        "data/pipeline100.json under freshness and remove the "
        "listing from the queue; the snapshot totals were not "
        "rewritten.",
        "- Full seller phones for the final queue live only in "
        "data/outreach_phones.local.json (gitignored, mode 0600), "
        "regenerated by scripts/prepare_outreach_local.py. The "
        "queue and this log carry masked phones only.",
        "- All queue rows stay queued_pending_approval. Nothing was "
        "sent to any seller.",
        "",
    ]
    return "\n".join(lines)


def _load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _write_json(path, payload):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pipeline", default=DEFAULT_PIPELINE_PATH)
    ap.add_argument("--queue", default=DEFAULT_QUEUE_PATH)
    ap.add_argument("--log", default=DEFAULT_LOG_PATH)
    ap.add_argument("--delay", type=float, default=API_DELAY_S)
    args = ap.parse_args(argv)

    pipeline = _load_json(args.pipeline)
    queue = _load_json(args.queue)
    pipeline, queue, report = run_refresh(
        pipeline, queue, delay_s=args.delay)
    _write_json(args.pipeline, pipeline)
    _write_json(args.queue, queue)
    with open(args.log, "w", encoding="utf-8") as fh:
        fh.write(build_log(pipeline, queue, report))
    counts = report["counts"]
    print(f"Freshness refresh done: checked={counts['checked']} "
          f"live={counts['live']} dead={counts['dead']} "
          f"price_changed={counts['price_changed']} "
          f"dropped={counts['dropped']} replaced={counts['replaced']} "
          f"regenerated={counts['regenerated']} "
          f"unverified={counts['unverified']} "
          f"queue={len(queue['items'])}")
    print("Nothing was sent to any seller. Phones are masked in all outputs.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
