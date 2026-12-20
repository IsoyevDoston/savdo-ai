"""Finalize data/outreach_queue.json for outreach readiness.

Enriches every queue item from data/pipeline100.json so the parent
agent (Telegram Web outreach from 09:00 +05) has everything in one
place per seller:

- rank, listing URL, title, seller price (UZS + USD), masked phone
- opening offer and hard max (never offer above the hard max)
- language (title heuristic; mirror the seller's reply language)
- clarification questions generated from the characteristics the
  listing does not state (paint, documents, battery, storage, ...)
- status queued_pending_approval (existing statuses are preserved)
- safety metadata: 600s spacing, cap 30 today, quiet hours
  23:00-08:00 +05, one conversation per seller, stop on any
  Telegram limit warning, honor opt-outs

Preservation rule: existing item fields are kept. In particular
first_message_uz / first_message_ru are never overwritten, and any
humanized message fields added by the humanizer worker survive a
re-run. This script is idempotent and sends nothing to anyone.

    python3 scripts/finalize_outreach_queue.py
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import sys
from datetime import datetime, timedelta, timezone

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)

from engine.haggle import detect_lang  # noqa: E402
from search.characteristics import clarification_question  # noqa: E402

TASHKENT = timezone(timedelta(hours=5))
DEFAULT_QUEUE_PATH = os.path.join(REPO_ROOT, "data", "outreach_queue.json")
DEFAULT_PIPELINE_PATH = os.path.join(REPO_ROOT, "data", "pipeline100.json")

QUEUE_STARTS = ("2026-12-20 09:00 +05 via Telegram Web, approval-gated; "
                "first 3 re-approved")

SAFETY = {
    "spacing_seconds": 600,
    "spacing_minutes": 10,
    "cap_today": 30,
    "max_new_conversations_per_run": 3,
    "quiet_hours": "23:00-08:00 +05",
    "quiet_hours_start": "23:00",
    "quiet_hours_end": "08:00",
    "timezone": "Asia/Tashkent",
    "one_conversation_per_seller": True,
    "stop_on_telegram_limit_warning": True,
    "honor_opt_out": True,
    "never_offer_above_hard_max": True,
    "approval_required": True,
}

_REQUEST_CATEGORY = {
    "iphone-15-pro-max": "phone",
    "iphone-13": "phone",
    "supp-samsung-galaxy": "phone",
    "cobalt": "car",
    "spark": "car",
    "malibu": "car",
    "supp-nexia": "car",
    "supp-lacetti": "car",
    "rent-1-room": "rent",
}

# Characteristic fields worth asking about per category, in ask order.
_ASK_FIELDS = {
    "car": ("year", "mileage_km", "transmission", "fuel", "paint", "documents"),
    "phone": ("storage_gb", "battery_pct", "opened"),
    "rent": ("rooms", "documents"),
}


def _category_of(pipe_item: dict) -> str:
    category = _REQUEST_CATEGORY.get(str(pipe_item.get("request_id") or ""))
    if category:
        return category
    chars = pipe_item.get("characteristics") or {}
    if chars.get("rooms") is not None:
        return "rent"
    if chars.get("model_seen"):
        return "phone"
    return "car"


def _is_missing(field: str, chars: dict) -> bool:
    if field == "paint":
        return chars.get("paint_parts") is None
    if field == "mileage_km":
        mileage = chars.get("mileage_km")
        # A mileage equal to the model year is a parse artifact
        # (the year was read as kilometres), not a real odometer.
        return mileage is None or mileage == chars.get("year")
    value = chars.get(field)
    return value is None or value == ""


def missing_characteristics(pipe_item: dict) -> list[str]:
    """Fields the listing does not state, filter-required ones first."""
    chars = pipe_item.get("characteristics") or {}
    category = _category_of(pipe_item)
    fields: list[str] = []
    for field in pipe_item.get("missing_fields") or []:
        if field in _ASK_FIELDS[category] and field not in fields:
            fields.append(field)
    for field in _ASK_FIELDS[category]:
        if field not in fields and _is_missing(field, chars):
            fields.append(field)
    return fields


def clarification_questions_for(fields: list[str], lang: str) -> list[str]:
    questions = [clarification_question([field], lang, greeting=False)
                 for field in fields]
    if not questions:
        questions = [clarification_question([], lang, greeting=False)]
    return questions


def seller_language(pipe_item: dict) -> str:
    """Title heuristic: Cyrillic -> ru, Uzbek markers -> uz, else uz.

    Location text is deliberately excluded: OLX district names are
    Russian for almost every Tashkent listing and would skew the
    guess. The chat mirrors the seller's first reply language.
    """
    return detect_lang(str(pipe_item.get("title") or ""), default="uz")


def _humanized_present(queue_item: dict, pipe_item: dict) -> bool:
    for key in queue_item:
        lowered = key.lower()
        if "human" in lowered or "slang" in lowered:
            return True
    for key in ("first_message_uz", "first_message_ru"):
        if queue_item.get(key) and pipe_item.get(key) and \
                queue_item[key] != pipe_item[key]:
            return True
    return False


def enrich_queue(queue: dict, pipeline: dict,
                 when: datetime | None = None) -> dict:
    """Return an enriched copy of the queue. Pure: no I/O, no sends."""
    when = when or datetime.now(TASHKENT)
    out = copy.deepcopy(queue)
    pipeline_by_id = {str(i.get("id")): i for i in pipeline.get("items") or []}

    humanized_any = False
    for item in out.get("items") or []:
        pipe_item = pipeline_by_id.get(str(item.get("listing_id") or "")) or {}
        if _humanized_present(item, pipe_item):
            humanized_any = True

        lang = item.get("language") or seller_language(pipe_item or item)
        fields = missing_characteristics(pipe_item) if pipe_item else []
        hard_max = item.get("max_offer_uzs") or pipe_item.get("max_offer_uzs")

        item.setdefault("first_message_uz", pipe_item.get("first_message_uz") or "")
        item.setdefault("first_message_ru", pipe_item.get("first_message_ru") or "")
        item["request_id"] = pipe_item.get("request_id") or item.get("request_id") or ""
        item["price_uzs"] = pipe_item.get("price_uzs")
        item["price_usd"] = pipe_item.get("price_usd")
        item["location"] = pipe_item.get("location") or item.get("location") or ""
        item["verdict"] = pipe_item.get("verdict") or item.get("verdict") or ""
        item["characteristics"] = pipe_item.get("characteristics") or \
            item.get("characteristics") or {}
        item["hard_max_uzs"] = hard_max
        item["max_offer_uzs"] = hard_max
        item["language"] = lang
        item["language_note"] = ("Heuristic from the listing title; "
                                 "mirror the seller's reply language.")
        item["missing_characteristics"] = fields
        item["clarification_questions"] = clarification_questions_for(fields, lang)
        item["clarification_questions_by_lang"] = {
            code: clarification_questions_for(fields, code)
            for code in ("uz", "ru", "en")
        }
        item["clarification_message"] = clarification_question(
            fields, lang, greeting=True)
        item.setdefault("status", "queued_pending_approval")
        item["safety"] = dict(SAFETY)

    out["spacing_seconds"] = SAFETY["spacing_seconds"]
    out["spacing_minutes"] = SAFETY["spacing_minutes"]
    out["cap_today"] = SAFETY["cap_today"]
    out["quiet_hours"] = SAFETY["quiet_hours"]
    out["timezone"] = SAFETY["timezone"]
    out["safety"] = dict(SAFETY)
    out["starts"] = QUEUE_STARTS
    out["starts_at"] = "2026-12-20T09:00:00+05:00"
    out["finalized_at"] = when.isoformat()
    out["humanized_fields_present"] = humanized_any
    out["humanizer_note"] = (
        "Humanized message fields are present and were preserved; "
        "finalize did not overwrite them."
        if humanized_any else
        "No humanized fields yet; first_message_uz/ru are left exactly "
        "as the pipeline wrote them. Parent humanizes before sending.")
    out["phones_note"] = (
        "Full seller numbers live only in data/outreach_phones.local.json "
        "(gitignored). This queue carries masked phones only.")
    return out


def _load_json(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--queue", default=DEFAULT_QUEUE_PATH)
    ap.add_argument("--pipeline", default=DEFAULT_PIPELINE_PATH)
    args = ap.parse_args(argv)

    queue = _load_json(args.queue)
    pipeline = _load_json(args.pipeline)
    enriched = enrich_queue(queue, pipeline)

    tmp_path = args.queue + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as fh:
        json.dump(enriched, fh, ensure_ascii=False, indent=2)
    os.replace(tmp_path, args.queue)

    items = enriched.get("items") or []
    languages: dict[str, int] = {}
    for item in items:
        languages[item["language"]] = languages.get(item["language"], 0) + 1
    with_questions = sum(1 for i in items if i["clarification_questions"])
    print(f"Queue finalized: {len(items)} items, languages={languages}, "
          f"with_clarification_questions={with_questions}, "
          f"humanized_fields_present={enriched['humanized_fields_present']}")
    print("All statuses preserved; nothing was sent to any seller.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
