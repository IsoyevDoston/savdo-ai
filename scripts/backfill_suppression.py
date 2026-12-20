#!/usr/bin/env python3
"""Backfill the suppression list from proof-log opt-out outcomes.

Live opt-outs write suppression at conversation time (bot/outreach.py).
This script covers records written before that shipped: outcome
"opted_out", plus legacy "walked_away" records whose transcript carries
the opt-out ping. Only usernames can be backfilled: proof records store
masked phones by design, so phone suppression for those sellers relies
on the username match and the manual batch check.

Dry-run records are ignored. Usage:
    python3 scripts/backfill_suppression.py [--proof-log PATH]
                                            [--suppression-path PATH]
                                            [--dry-run]
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from bot.outreach import ProofLog
from bot.suppression import add_suppression, is_suppressed


def _is_opt_out_record(record: dict) -> bool:
    if record.get("dry_run"):
        return False
    if record.get("outcome") == "opted_out":
        return True
    if record.get("outcome") == "walked_away":
        for who, text in record.get("transcript") or []:
            if who == "ping" and "opted out" in str(text):
                return True
    return False


def _username_of(record: dict) -> str:
    contact = record.get("contact") or {}
    resolve = record.get("resolve") or {}
    return (contact.get("telegram_username")
            or resolve.get("username") or "").strip()


def backfill(proof_log_path: str, suppression_path: str | None = None,
             dry_run: bool = False) -> dict:
    records = ProofLog(proof_log_path).read_all()
    stats = {"records": len(records), "opt_outs": 0, "added": 0,
             "already": 0, "no_username": 0}
    for record in records:
        if not _is_opt_out_record(record):
            continue
        stats["opt_outs"] += 1
        username = _username_of(record)
        if not username:
            stats["no_username"] += 1
            continue
        if is_suppressed(username=username, path=suppression_path):
            stats["already"] += 1
            continue
        if not dry_run:
            add_suppression(username=username, reason="opt_out_backfill",
                            path=suppression_path)
        stats["added"] += 1
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--proof-log", default=os.environ.get(
        "SAVDO_PROOF_LOG", "data/proof_log.jsonl"))
    parser.add_argument("--suppression-path", default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    stats = backfill(args.proof_log, args.suppression_path, args.dry_run)
    print(json.dumps(stats))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
