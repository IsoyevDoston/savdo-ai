"""Seller suppression list tests (round 5 deepening).

An opt-out must survive the conversation: the seller is recorded by
hash and never contacted again in any later batch. All offline.
Run: python3 -m pytest tests/test_suppression.py
"""

import asyncio
import json
import os
import sys
import tempfile
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from bot.outreach import (
    DryRunTransport,
    OutreachConfig,
    OutreachRunner,
    ProofLog,
    SimulatedClock,
    TASHKENT,
)
from bot.phones import SellerContact
from bot.suppression import add_suppression, is_suppressed, load_suppressions
from bot.telegram_resolve import ResolveResult, ResolveStatus
from search.normalize import Listing
from search.requests import BuyerRequest

# Fixture number assembled in pieces so no full-phone literal sits in git.
PHONE = "+998" + "90" + "000" + "00" + "77"
PHONE_SPACED = "+998 90 000 00 77"


def run(coro):
    return asyncio.run(coro)


def _listing():
    return Listing(
        source="olx", title="Cobalt 2021", url="https://www.olx.uz/d/c.html",
        price_uzs=125_000_000, description="Cobalt 2021 avtomat, 125 mln",
        offer_id="12345678", olx_chat=True,
    ).fill_prices()


def _request():
    return BuyerRequest(
        category="car", make="Chevrolet", model="Cobalt",
        year_min=2019, year_max=2022, max_mileage_km=80_000,
        transmission="automatic", paint="no_paint",
        budget_uzs=120_000_000, lang="uz",
    )


def _contact(_listing):
    return SellerContact(phone=PHONE, telegram_username="Seller_Uz",
                         olx_chat_available=True, olx_offer_id="12345678",
                         sources=["test"])


def _runner(tmp, dry_run=True, script=None, **kwargs):
    cfg = OutreachConfig(
        dry_run=dry_run,
        proof_log_path=os.path.join(tmp, "proof.jsonl"),
        kill_file=os.path.join(tmp, "STOP_OUTREACH"),
        suppression_path=os.path.join(tmp, "suppression.jsonl"),
        seller_script=list(script or []),
    )
    return OutreachRunner(
        config=cfg,
        clock=SimulatedClock(datetime(2026, 12, 20, 10, 0, tzinfo=TASHKENT)),
        proof_log=ProofLog(cfg.proof_log_path),
        contact_extractor=_contact,
        **kwargs,
    )


# ------------------------------------------------------------------ module

def test_add_and_match_by_phone_and_username():
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "suppression.jsonl")
        assert not is_suppressed(phone=PHONE, path=path)
        added = add_suppression(phone=PHONE, username="@Seller_Uz", path=path)
        assert added == ["phone", "username"]
        assert is_suppressed(phone=PHONE_SPACED, path=path)
        assert is_suppressed(username="seller_uz", path=path)
        assert not is_suppressed(phone="+998" + "91" + "000" + "00" + "78",
                                 path=path)


def test_suppression_file_holds_hashes_only():
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "suppression.jsonl")
        add_suppression(phone=PHONE, username="seller_uz", path=path)
        blob = open(path, encoding="utf-8").read()
        assert PHONE not in blob and "900000077" not in blob
        assert "seller_uz" not in blob
        recs = [json.loads(line) for line in blob.splitlines()]
        assert {r["kind"] for r in recs} == {"phone", "username"}
        assert all(len(r["sha256"]) == 64 for r in recs)


def test_add_suppression_is_idempotent_and_tolerant():
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "suppression.jsonl")
        add_suppression(phone=PHONE, path=path)
        assert add_suppression(phone=PHONE, path=path) == []
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("not json\n")
        assert is_suppressed(phone=PHONE, path=path)
        assert len(load_suppressions(path)) == 1


# ------------------------------------------------------------------ runner

def test_suppressed_seller_blocked_before_any_message():
    with tempfile.TemporaryDirectory() as tmp:
        runner = _runner(tmp)
        add_suppression(phone=PHONE, path=runner.config.suppression_path)
        result = run(runner.run_one(_listing(), _request()))
        assert result.outcome == "blocked_suppressed"
        assert runner.gate.started == 0
        assert result.transcript == []
        records = ProofLog(runner.config.proof_log_path).read_all()
        assert records[0]["outcome"] == "blocked_suppressed"
        assert PHONE not in json.dumps(records)


def test_live_opt_out_writes_suppression_and_blocks_next_batch():
    async def factory(contact):
        transport = DryRunTransport(script=["yo'q kerak emas"])
        return transport, ResolveResult(
            status=ResolveStatus.FOUND, phone_masked=contact.phone_masked,
            username="seller_uz", detail="test")

    with tempfile.TemporaryDirectory() as tmp:
        runner = _runner(tmp, dry_run=False, telegram_factory=factory)
        result = run(runner.run_one(_listing(), _request()))
        assert result.outcome == "opted_out"
        assert is_suppressed(phone=PHONE,
                             path=runner.config.suppression_path)
        assert is_suppressed(username="seller_uz",
                             path=runner.config.suppression_path)

        # Next batch, fresh runner: same seller is blocked, factory unused.
        calls = []

        async def counting_factory(contact):
            calls.append(contact.phone_masked)
            return await factory(contact)

        runner2 = _runner(tmp, dry_run=False,
                          telegram_factory=counting_factory)
        result2 = run(runner2.run_one(_listing(), _request()))
        assert result2.outcome == "blocked_suppressed"
        assert calls == []
        assert runner2.gate.started == 0


def test_dry_run_opt_out_never_writes_suppression():
    with tempfile.TemporaryDirectory() as tmp:
        runner = _runner(tmp, dry_run=True, script=["yo'q kerak emas"])
        result = run(runner.run_one(_listing(), _request()))
        assert result.outcome == "opted_out"
        assert not os.path.exists(runner.config.suppression_path)
