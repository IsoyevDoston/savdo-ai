"""Prepare local seller phones for the outreach queue. LOCAL ONLY.

Reads data/outreach_queue.json + data/pipeline100.json, fetches each
seller phone from the OLX per-offer phones endpoint (bot/phones.py
logic, read-only GET), and writes the full numbers ONLY to
data/outreach_phones.local.json (gitignored, mode 0600).

Hard rules enforced here:
- The output path must end in .local.json and must be gitignored
  (checked with `git check-ignore` when a .git dir exists); the
  script refuses to write full numbers anywhere else.
- Stdout carries counts and masked endings only. Full numbers are
  never printed, logged, or included in error messages.
- A listing whose phone cannot be fetched is recorded as
  status "missing_phone" with an empty phone. Numbers are never
  invented or guessed.
- Cross-check: each record carries the queue's masked phone and a
  masked_match flag. When OLX returns several numbers, the one whose
  mask matches the queue mask becomes the primary phone.

This script contacts no seller. It only reads the OLX phones
endpoint, the same read the pipeline already performs.

    python3 scripts/prepare_outreach_local.py [--delay 0.4]
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)

from bot.phones import (  # noqa: E402
    fetch_listing_html,
    fetch_olx_phones,
    mask_phone,
    normalize_phone,
    olx_offer_id_from_html,
)

TASHKENT = timezone(timedelta(hours=5))
DEFAULT_QUEUE_PATH = os.path.join(REPO_ROOT, "data", "outreach_queue.json")
DEFAULT_PIPELINE_PATH = os.path.join(REPO_ROOT, "data", "pipeline100.json")
DEFAULT_OUT_PATH = os.path.join(REPO_ROOT, "data", "outreach_phones.local.json")
API_DELAY_S = 0.4  # polite gap between OLX API calls


def _load_json(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _offer_id_for(item: dict, html_fetcher=None) -> str:
    """Numeric OLX offer id: listing_id when numeric, else from HTML."""
    listing_id = str(item.get("listing_id") or "")
    if listing_id.isdigit():
        return listing_id
    url = item.get("url") or ""
    if not url:
        return ""
    try:
        return olx_offer_id_from_html(fetch_listing_html(url, fetcher=html_fetcher))
    except Exception:
        return ""


def _primary_phone(phones: list[str], queue_masked: str) -> str:
    """Prefer the number whose mask matches the queue mask."""
    for phone in phones:
        if queue_masked and mask_phone(phone) == queue_masked:
            return phone
    return phones[0] if phones else ""


def build_local_phones(queue: dict, pipeline: dict, phones_fetcher=None,
                       html_fetcher=None, sleep_fn=time.sleep,
                       delay_s: float = API_DELAY_S,
                       when: datetime | None = None) -> dict:
    """Queue + pipeline -> local phone records. Network via fetcher.

    `phones_fetcher(offer_id) -> list[str]` is injectable for tests;
    the default is bot.phones.fetch_olx_phones (OLX read-only GET).
    """
    fetch = phones_fetcher or fetch_olx_phones
    pipeline_by_id = {str(i.get("id")): i for i in pipeline.get("items") or []}
    when = when or datetime.now(TASHKENT)

    records = []
    counts = {"total": 0, "found": 0, "missing_phone": 0,
              "masked_match": 0, "masked_mismatch": 0, "pipeline_missing": 0}
    for item in queue.get("items") or []:
        counts["total"] += 1
        listing_id = str(item.get("listing_id") or "")
        pipe_item = pipeline_by_id.get(listing_id)
        if pipe_item is None:
            counts["pipeline_missing"] += 1
        queue_masked = str(item.get("phone_masked") or "")

        offer_id = _offer_id_for(item, html_fetcher=html_fetcher)
        phones: list[str] = []
        if offer_id:
            try:
                raw_phones = fetch(offer_id) or []
            except Exception:
                raw_phones = []
            for raw in raw_phones:
                phone = normalize_phone(raw)
                if phone and phone not in phones:
                    phones.append(phone)
            if delay_s:
                sleep_fn(delay_s)

        primary = _primary_phone(phones, queue_masked)
        masked = mask_phone(primary) if primary else ""
        masked_match = bool(primary and queue_masked and masked == queue_masked)
        if primary:
            counts["found"] += 1
            counts["masked_match" if masked_match else "masked_mismatch"] += 1
            status = "found"
        else:
            counts["missing_phone"] += 1
            status = "missing_phone"

        records.append({
            "queue_id": item.get("rank"),
            "rank": item.get("rank"),
            "listing_id": listing_id,
            "listing_url": item.get("url") or (pipe_item or {}).get("url") or "",
            "title": item.get("title") or (pipe_item or {}).get("title") or "",
            "phone": primary,
            "phones": phones,
            "phone_masked": masked,
            "queue_phone_masked": queue_masked,
            "masked_match": masked_match,
            "status": status,
            "source": "olx_phones_endpoint" if primary else "olx_phones_endpoint_no_result",
        })

    return {
        "generated_at": when.isoformat(),
        "warning": ("LOCAL ONLY. Full seller phone numbers. Never commit, "
                    "print, paste into chat, or copy into reports. "
                    "Masked forms only outside this file."),
        "source": "olx_phones_endpoint via bot/phones.py",
        "counts": counts,
        "items": records,
    }


def assert_local_out_path(out_path: str) -> None:
    """Refuse to write full numbers anywhere that could be committed."""
    if not out_path.endswith(".local.json"):
        raise SystemExit(f"refusing to write phones to non-local path: {out_path}")
    git_dir = os.path.join(REPO_ROOT, ".git")
    if os.path.isdir(git_dir):
        rel = os.path.relpath(os.path.abspath(out_path), REPO_ROOT)
        proc = subprocess.run(
            ["git", "-C", REPO_ROOT, "check-ignore", "-q", rel],
            capture_output=True)
        if proc.returncode != 0:
            raise SystemExit(
                f"refusing to write phones: {rel} is not gitignored")


def write_local_phones(payload: dict, out_path: str) -> None:
    """Atomic write with owner-only permissions."""
    assert_local_out_path(out_path)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    tmp_path = out_path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    os.chmod(tmp_path, 0o600)
    os.replace(tmp_path, out_path)
    os.chmod(out_path, 0o600)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--queue", default=DEFAULT_QUEUE_PATH)
    ap.add_argument("--pipeline", default=DEFAULT_PIPELINE_PATH)
    ap.add_argument("--out", default=DEFAULT_OUT_PATH)
    ap.add_argument("--delay", type=float, default=API_DELAY_S,
                    help="seconds between OLX phones calls")
    args = ap.parse_args(argv)

    queue = _load_json(args.queue)
    pipeline = _load_json(args.pipeline)
    payload = build_local_phones(queue, pipeline, delay_s=args.delay)
    write_local_phones(payload, args.out)

    counts = payload["counts"]
    print(f"Outreach phones prepared (local file only): "
          f"total={counts['total']} found={counts['found']} "
          f"missing_phone={counts['missing_phone']} "
          f"masked_match={counts['masked_match']} "
          f"masked_mismatch={counts['masked_mismatch']} "
          f"pipeline_missing={counts['pipeline_missing']}")
    for record in payload["items"]:
        ending = record["phone_masked"][-2:] if record["phone_masked"] else "--"
        print(f"rank {record['rank']}: {record['status']} masked ..{ending}")
    print("Full numbers are only in the gitignored local file. "
          "Nothing was sent to any seller.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
