#!/usr/bin/env python3
"""Export a masked public snapshot of live outreach for the proof page.

Reads data/proof_log.jsonl (local runtime state) and writes
data/live_outreach.json with outreach event rows only. Full phone
numbers must never appear: every string is masked and the output is
asserted free of unmasked +998 numbers before writing.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "data", "proof_log.jsonl")
DST = os.path.join(ROOT, "data", "live_outreach.json")

KEEP_EVENTS = {
    "first_contact_sent", "clarification_observed", "clarification_sent",
    "offer_sent", "counter_sent", "agent_message", "seller_reply",
    "reply_send_failed", "deal_agreed", "deal", "walk_away",
    "opt_out", "scam_blocked", "session_lost",
}
KEEP_FIELDS = ("ts", "event", "rank", "phone_masked", "listing",
               "sent_at", "at", "attempted_at", "message", "text", "note")

FULL_PHONE = re.compile(r"\+?998[\s\-]?\d{2}[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2}")


def mask(text: str) -> str:
    return FULL_PHONE.sub("+998 ** *** ** **", str(text or ""))


def main() -> int:
    records = []
    if os.path.exists(SRC):
        with open(SRC, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if row.get("event") not in KEEP_EVENTS:
                    continue
                records.append({k: (mask(row[k]) if isinstance(row.get(k), str)
                                    else row.get(k))
                                for k in KEEP_FIELDS if k in row})
    payload = {"generated_from": "data/proof_log.jsonl",
               "note": "Masked live outreach snapshot for the proof page. "
                       "Simulations are labeled separately and never mixed in.",
               "records": records}
    text = json.dumps(payload, ensure_ascii=False, indent=1)
    # Masked forms contain asterisks, so any remaining full number fails.
    if FULL_PHONE.search(text):
        print("REFUSING: unmasked phone number in export", file=sys.stderr)
        return 1
    with open(DST, "w", encoding="utf-8") as fh:
        fh.write(text + "\n")
    contacted = len({r.get("rank") for r in records
                     if r.get("event") == "first_contact_sent"})
    replies = len({r.get("rank") for r in records
                   if r.get("event") == "seller_reply"})
    print(f"live_outreach.json: {len(records)} events, "
          f"{contacted} contacted, {replies} replied")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
