"""Suppression backfill tests: proof-log opt-outs seed the store."""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bot.suppression import is_suppressed
from scripts.backfill_suppression import backfill


def _write_log(path, records):
    with open(path, "w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec) + "\n")


def test_backfill_opted_out_and_legacy_walked_away(tmp_path):
    log = tmp_path / "proof.jsonl"
    supp = tmp_path / "suppression.jsonl"
    _write_log(log, [
        {"outcome": "opted_out", "dry_run": False,
         "contact": {"telegram_username": "seller_a"}, "transcript": []},
        {"outcome": "walked_away", "dry_run": False,
         "contact": {"telegram_username": "seller_b"},
         "transcript": [["ping", "Cobalt: seller opted out. "
                                  "Conversation closed."]]},
        {"outcome": "walked_away", "dry_run": False,
         "contact": {"telegram_username": "seller_c"},
         "transcript": [["ping", "Cobalt: seller stayed above max."]]},
        {"outcome": "opted_out", "dry_run": True,
         "contact": {"telegram_username": "seller_d"}, "transcript": []},
        {"outcome": "opted_out", "dry_run": False,
         "contact": {}, "transcript": []},
    ])
    stats = backfill(str(log), str(supp))
    assert stats == {"records": 5, "opt_outs": 3, "added": 2,
                     "already": 0, "no_username": 1}
    assert is_suppressed(username="seller_a", path=str(supp))
    assert is_suppressed(username="seller_b", path=str(supp))
    assert not is_suppressed(username="seller_c", path=str(supp))
    assert not is_suppressed(username="seller_d", path=str(supp))
    # Idempotent second run.
    stats2 = backfill(str(log), str(supp))
    assert stats2["added"] == 0 and stats2["already"] == 2


def test_backfill_dry_run_writes_nothing(tmp_path):
    log = tmp_path / "proof.jsonl"
    supp = tmp_path / "suppression.jsonl"
    _write_log(log, [
        {"outcome": "opted_out", "dry_run": False,
         "contact": {"telegram_username": "seller_a"}, "transcript": []},
    ])
    stats = backfill(str(log), str(supp), dry_run=True)
    assert stats["added"] == 1
    assert not supp.exists()
