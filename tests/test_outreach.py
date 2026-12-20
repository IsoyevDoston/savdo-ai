"""Seller outreach pipeline tests: phones, resolve, safety, escalation.

All offline: fake transports, fake Telethon client, fake clock.
No real message is ever sent; dry-run is asserted explicitly.
Run: python3 -m pytest tests/test_outreach.py
"""

import asyncio
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from bot.outreach import (
    DryRunTransport,
    FloodStop,
    OlxTransport,
    OutreachConfig,
    OutreachRunner,
    ProofLog,
    SafetyGate,
    SimulatedClock,
    TASHKENT,
    Transport,
    in_quiet_hours,
    watch_test_channel,
)
from bot.phones import (
    SellerContact,
    contact_from_olx_offer,
    extract_phones_from_text,
    extract_seller_contact,
    fetch_olx_phones,
    mask_phone,
    normalize_phone,
    olx_offer_id_from_html,
    phones_from_olx_payload,
)
from bot.telegram_resolve import (
    ResolveResult,
    ResolveStatus,
    resolve_phone_to_user,
    resolve_username,
)
from search.normalize import Listing
from search.requests import BuyerRequest
from search.sources.olx import parse_olx_offer

FAKE_PHONE = "+998900000001"  # fixture number, not a real subscriber


def run(coro):
    return asyncio.run(coro)


# ------------------------------------------------------------------ phones

def test_normalize_phone_variants():
    assert normalize_phone("+998 90 000 00 01") == FAKE_PHONE
    assert normalize_phone("998900000001") == FAKE_PHONE
    assert normalize_phone("90 000-00-01") == FAKE_PHONE
    assert normalize_phone("8 90 000 00 01") == FAKE_PHONE
    assert normalize_phone(True) is None          # OLX boolean flag
    assert normalize_phone("6 400 000") is None    # a price, not a phone
    assert normalize_phone("12345") is None
    assert normalize_phone(None) is None


def test_mask_phone_never_leaks_number():
    masked = mask_phone(FAKE_PHONE)
    assert masked == "+998 ** *** ** 01"
    assert "900000001" not in masked
    assert mask_phone("") == ""


def test_extract_phones_from_text():
    text = "Cobalt 2021, 125 mln. Tel: +998 90 000 00 01, qo'ng'iroq qiling"
    assert extract_phones_from_text(text) == [FAKE_PHONE]
    # prices and mileage must not become phones
    assert extract_phones_from_text("Narxi 6 400 000 som, probeg 45000 km") == []
    assert extract_phones_from_text("iPhone 13, 128 GB, 4 600 000") == []


def test_phones_endpoint_payload_parse():
    payload = {"data": {"phones": ["+998 90 0000001", "+998 91 0000002"]}}
    assert phones_from_olx_payload(payload) == [FAKE_PHONE, "+998910000002"]
    assert phones_from_olx_payload({"data": {"phones": []}}) == []
    assert phones_from_olx_payload({}) == []


def test_fetch_olx_phones_uses_offer_endpoint():
    seen = {}

    def fetcher(url):
        seen["url"] = url
        return {"data": {"phones": ["+998 90 0000001"]}}

    assert fetch_olx_phones("66676853", fetcher=fetcher) == [FAKE_PHONE]
    assert seen["url"] == "https://www.olx.uz/api/v1/offers/66676853/phones/"
    assert fetch_olx_phones("", fetcher=fetcher) == []


def test_contact_from_olx_offer_boolean_phone():
    offer = {
        "id": 12345678, "title": "Cobalt 2021", "description": "Yaxshi holatda",
        "contact": {"name": "Seller", "phone": True, "chat": True},
        "user": {"name": "Seller"},
    }
    contact = contact_from_olx_offer(offer)
    assert contact.phone == ""              # boolean means "exists", not the number
    assert contact.olx_chat_available is True
    assert contact.olx_offer_id == "12345678"
    assert contact.seller_name == "Seller"


def test_parse_olx_offer_carries_outreach_fields():
    offer = {
        "id": 87654321, "title": "iPhone 13", "url": "https://www.olx.uz/d/x.html",
        "description": "128 GB", "params": [],
        "contact": {"name": "A", "phone": True, "chat": True},
    }
    listing = parse_olx_offer(offer)
    assert listing.offer_id == "87654321"
    assert listing.olx_chat is True
    assert listing.seller_name == "A"


def test_offer_id_from_html_fixtures():
    assert olx_offer_id_from_html('<a href="/api/v1/offers/66676853/phones/">x</a>') == "66676853"
    assert olx_offer_id_from_html('{"offer_id": 12345678}') == "12345678"
    assert olx_offer_id_from_html("<html>no id here</html>") == ""


def test_extract_seller_contact_layered():
    listing = Listing(
        source="olx", title="Cobalt 2021", url="https://www.olx.uz/d/cobalt.html",
        description="Avtomat, 125 mln", offer_id="12345678", olx_chat=True,
    )
    contact = extract_seller_contact(
        listing, phones_fetcher=lambda url: {"data": {"phones": ["+998 90 0000001"]}}
    )
    assert contact.phone == FAKE_PHONE
    assert "olx_phones_endpoint" in contact.sources
    public = contact.public_dict()
    assert public["phone_masked"] == "+998 ** *** ** 01"
    assert FAKE_PHONE not in json.dumps(public)


# ------------------------------------------------------------------ resolve

class FakeUser:
    def __init__(self, username="seller_test"):
        self.id = 424242
        self.access_hash = 777
        self.username = username
        self.first_name = "Test"
        self.last_name = "Seller"


class FakeClient:
    """Duck-typed Telethon stand-in (offline)."""

    def __init__(self, user=None, flood=False):
        self.user = user
        self.flood = flood
        self.deleted = []

    async def import_phone_contact(self, phone):
        if self.flood:
            raise FloodWaitErrorFake("flood wait")
        return self.user

    async def delete_contact(self, user):
        self.deleted.append(user.id)

    async def get_entity(self, name):
        if self.user is None:
            raise ValueError("No user has username")
        return self.user


class FloodWaitErrorFake(Exception):
    seconds = 60


def test_resolve_session_needed_without_client_or_env(monkeypatch):
    for var in ("TELEGRAM_API_ID", "TELEGRAM_API_HASH", "TELEGRAM_SESSION_STRING"):
        monkeypatch.delenv(var, raising=False)
    result = run(resolve_phone_to_user(FAKE_PHONE, client=None))
    assert result.status is ResolveStatus.SESSION_NEEDED
    assert result.phone_masked == "+998 ** *** ** 01"


def test_resolve_found_and_contact_cleaned():
    client = FakeClient(user=FakeUser())
    result = run(resolve_phone_to_user(FAKE_PHONE, client=client))
    assert result.status is ResolveStatus.FOUND
    assert result.username == "seller_test"
    assert result.user_id == 424242
    assert client.deleted == [424242]  # imported contact removed again
    assert FAKE_PHONE not in json.dumps(result.public_dict())


def test_resolve_not_found_privacy():
    result = run(resolve_phone_to_user(FAKE_PHONE, client=FakeClient(user=None)))
    assert result.status is ResolveStatus.NOT_FOUND
    assert "privacy" in result.detail


def test_resolve_invalid_phone_never_calls_client():
    client = FakeClient(user=FakeUser())
    result = run(resolve_phone_to_user("12345", client=client))
    assert result.status is ResolveStatus.INVALID_PHONE
    assert client.deleted == []


def test_resolve_flood_flagged():
    result = run(resolve_phone_to_user(FAKE_PHONE, client=FakeClient(flood=True)))
    assert result.status is ResolveStatus.ERROR
    assert result.flood is True


def test_resolve_username_states():
    found = run(resolve_username("@seller_test", client=FakeClient(user=FakeUser())))
    assert found.status is ResolveStatus.FOUND
    missing = run(resolve_username("nobody", client=FakeClient(user=None)))
    assert missing.status is ResolveStatus.ERROR


# ------------------------------------------------------------------ safety

def _config(tmpdir, **overrides):
    cfg = OutreachConfig(
        dry_run=True,
        proof_log_path=os.path.join(tmpdir, "proof.jsonl"),
        kill_file=os.path.join(tmpdir, "STOP_OUTREACH"),
    )
    for key, value in overrides.items():
        setattr(cfg, key, value)
    return cfg


def test_quiet_hours_wrap_midnight():
    at = lambda h: datetime(2026, 12, 20, h, 30, tzinfo=TASHKENT)
    assert in_quiet_hours(at(23), 23, 8) is True
    assert in_quiet_hours(at(2), 23, 8) is True
    assert in_quiet_hours(at(7), 23, 8) is True
    assert in_quiet_hours(at(8), 23, 8) is False
    assert in_quiet_hours(at(15), 23, 8) is False


def test_gate_max_conversations_and_spacing():
    with tempfile.TemporaryDirectory() as tmp:
        gate = SafetyGate(_config(tmp))
        t0 = datetime(2026, 12, 20, 10, 0, tzinfo=TASHKENT)
        assert gate.check_start(t0).ok
        gate.record_first_message(t0)
        decision = gate.check_start(t0 + timedelta(minutes=3))
        assert not decision.ok and decision.wait_s == 7 * 60  # 10 min spacing
        assert gate.check_start(t0 + timedelta(minutes=10)).ok
        gate.record_first_message(t0 + timedelta(minutes=10))
        gate.record_first_message(t0 + timedelta(minutes=20))
        blocked = gate.check_start(t0 + timedelta(minutes=30))
        assert not blocked.ok and "max 3" in blocked.reason  # 4th blocked


def test_gate_quiet_hours_and_kill_switch():
    with tempfile.TemporaryDirectory() as tmp:
        cfg = _config(tmp)
        gate = SafetyGate(cfg)
        night = datetime(2026, 12, 20, 23, 30, tzinfo=TASHKENT)
        assert not gate.check_start(night).ok
        with open(cfg.kill_file, "w") as fh:
            fh.write("stop")
        day = datetime(2026, 12, 20, 10, 0, tzinfo=TASHKENT)
        decision = gate.check_start(day)
        assert not decision.ok and "kill switch" in decision.reason


# ------------------------------------------------------------------ pipeline

def _cobalt_listing():
    return Listing(
        source="olx", title="Cobalt 2021", url="https://www.olx.uz/d/cobalt.html",
        price_uzs=125_000_000, description="Cobalt 2021 avtomat, 125 mln",
        offer_id="12345678", olx_chat=True,
    ).fill_prices()


def _cobalt_request():
    return BuyerRequest(
        category="car", make="Chevrolet", model="Cobalt",
        year_min=2019, year_max=2022, max_mileage_km=80_000,
        transmission="automatic", paint="no_paint",
        budget_uzs=120_000_000, lang="uz",
    )


def _runner(tmp, clock=None, **kwargs):
    cfg = _config(tmp, **kwargs.pop("config", {}))
    return OutreachRunner(
        config=cfg,
        clock=clock or SimulatedClock(datetime(2026, 12, 20, 10, 0, tzinfo=TASHKENT)),
        proof_log=ProofLog(cfg.proof_log_path),
        **kwargs,
    )


def _contact_with_phone(_listing):
    return SellerContact(phone=FAKE_PHONE, olx_chat_available=True,
                         olx_offer_id="12345678", sources=["test"])


def test_dry_run_full_deal_never_sends_live():
    script = ["45 ming km, kraska yo'q", "125 mln", "122 mln", "112 mln, oxirgisi"]
    with tempfile.TemporaryDirectory() as tmp:
        runner = _runner(
            tmp, config={"seller_script": script},
            contact_extractor=_contact_with_phone,
        )
        result = run(runner.run_one(_cobalt_listing(), _cobalt_request()))
        assert result.outcome == "accepted"
        assert result.agreed_price_uzs == 112_000_000
        assert result.savings_uzs == 13_000_000
        assert result.commission_uzs == 1_300_000
        assert result.dry_run is True
        assert "dry-run" in result.channel_used
        # clarification came before any price offer
        bot_lines = [t for who, t in result.transcript if who == "bot"]
        assert "Probegi" in bot_lines[0] or "probeg" in bot_lines[0].lower()
        # guardrail: no bot offer above the 120 mln budget
        for line in bot_lines:
            assert "125" not in line.replace("125 mln?", "")
        # proof log written, phone masked everywhere
        records = ProofLog(runner.config.proof_log_path).read_all()
        assert len(records) == 1
        blob = json.dumps(records)
        assert FAKE_PHONE not in blob and "900000001" not in blob
        assert records[0]["outcome"] == "accepted"
        assert records[0]["contact"]["phone_masked"] == "+998 ** *** ** 01"


def test_filter_fail_skips_outreach():
    listing = _cobalt_listing()
    listing.description = "Cobalt 2015 avtomat, 125 mln"  # year breaks request
    listing.title = "Cobalt 2015"
    with tempfile.TemporaryDirectory() as tmp:
        runner = _runner(tmp, contact_extractor=_contact_with_phone)
        result = run(runner.run_one(listing, _cobalt_request()))
        assert result.outcome == "skipped_filter_fail"
        assert result.transcript == []
        assert runner.gate.started == 0


def test_no_budget_blocked():
    request = _cobalt_request()
    request.budget_uzs = None
    with tempfile.TemporaryDirectory() as tmp:
        runner = _runner(tmp, contact_extractor=_contact_with_phone)
        result = run(runner.run_one(_cobalt_listing(), request))
        assert result.outcome == "blocked_no_budget"


def test_batch_fourth_conversation_blocked():
    with tempfile.TemporaryDirectory() as tmp:
        runner = _runner(tmp, contact_extractor=_contact_with_phone)
        items = [(_cobalt_listing(), _cobalt_request()) for _ in range(4)]
        results = run(runner.run_batch(items))
        assert len(results) == 4
        assert results[3].outcome == "blocked_safety"
        assert "max 3" in results[3].detail
        assert runner.gate.started == 3


def test_spacing_wait_advances_clock():
    clock = SimulatedClock(datetime(2026, 12, 20, 10, 0, tzinfo=TASHKENT))
    with tempfile.TemporaryDirectory() as tmp:
        runner = _runner(tmp, clock=clock, contact_extractor=_contact_with_phone)
        run(runner.run_one(_cobalt_listing(), _cobalt_request()))
        run(runner.run_one(_cobalt_listing(), _cobalt_request()))
        assert clock.slept and clock.slept[0] == 600  # 10 min spacing waited
        assert runner.gate.started == 2


def test_quiet_hours_blocks_run():
    clock = SimulatedClock(datetime(2026, 12, 20, 23, 45, tzinfo=TASHKENT))
    with tempfile.TemporaryDirectory() as tmp:
        runner = _runner(tmp, clock=clock, contact_extractor=_contact_with_phone)
        result = run(runner.run_one(_cobalt_listing(), _cobalt_request()))
        assert result.outcome == "blocked_safety"
        assert "quiet hours" in result.detail


class FakeOlxTransport(Transport):
    name = "olx"
    available = True

    def __init__(self, replies):
        self.replies = list(replies)
        self.sent = []
        self.recv_timeouts = []

    async def send(self, text):
        from bot.outreach import SendResult

        self.sent.append(text)
        return SendResult(True, "fake olx send")

    async def recv(self, timeout_s):
        self.recv_timeouts.append(timeout_s)
        return self.replies.pop(0) if self.replies else None


def test_escalation_after_olx_window():
    clock = SimulatedClock(datetime(2026, 12, 20, 10, 0, tzinfo=TASHKENT))
    olx = FakeOlxTransport(replies=[])  # seller silent on OLX
    script = ["45 ming km, kraska yo'q", "112 mln, oxirgisi"]
    with tempfile.TemporaryDirectory() as tmp:
        runner = _runner(
            tmp, clock=clock, olx_transport=olx,
            config={"seller_script": script, "escalation_minutes": 30},
            contact_extractor=_contact_with_phone,
        )
        result = run(runner.run_one(_cobalt_listing(), _cobalt_request()))
        assert olx.recv_timeouts == [30 * 60]          # waited the full window
        assert any("escalating to Telegram" in s for s in result.steps)
        assert result.outcome == "accepted"            # deal closed on Telegram
        assert result.agreed_price_uzs == 112_000_000


def test_olx_reply_inside_window_stays_on_olx():
    olx = FakeOlxTransport(replies=["45 ming km, kraska yo'q", "112 mln, oxirgisi"])
    with tempfile.TemporaryDirectory() as tmp:
        runner = _runner(tmp, olx_transport=olx, contact_extractor=_contact_with_phone)
        result = run(runner.run_one(_cobalt_listing(), _cobalt_request()))
        assert result.channel_used == "olx"
        assert result.outcome == "accepted"
        assert not any("escalating" in s for s in result.steps)


def test_olx_unavailable_goes_telegram_first_without_wait():
    clock = SimulatedClock(datetime(2026, 12, 20, 10, 0, tzinfo=TASHKENT))
    with tempfile.TemporaryDirectory() as tmp:
        runner = _runner(
            tmp, clock=clock, olx_transport=OlxTransport(),
            config={"seller_script": ["45 ming km, kraska yo'q", "112 mln, oxirgisi"]},
            contact_extractor=_contact_with_phone,
        )
        result = run(runner.run_one(_cobalt_listing(), _cobalt_request()))
        assert result.outcome == "accepted"
        assert clock.slept == []  # no escalation wait when OLX cannot send
        assert any("Telegram-first" in s for s in result.steps)


def test_flood_stops_whole_run():
    async def flood_factory(contact):
        raise FloodStop("Telegram flood/limit during resolve")

    with tempfile.TemporaryDirectory() as tmp:
        runner = _runner(
            tmp, telegram_factory=flood_factory,
            contact_extractor=_contact_with_phone,
        )
        items = [(_cobalt_listing(), _cobalt_request()) for _ in range(3)]
        results = run(runner.run_batch(items))
        assert len(results) == 1  # batch halted after flood
        assert results[0].outcome == "safety_stopped_flood"
        assert runner.gate.stopped_reason


def test_session_needed_outcome_live_mode(monkeypatch):
    for var in ("TELEGRAM_API_ID", "TELEGRAM_API_HASH", "TELEGRAM_SESSION_STRING"):
        monkeypatch.delenv(var, raising=False)
    with tempfile.TemporaryDirectory() as tmp:
        runner = _runner(tmp, config={"dry_run": False},
                         contact_extractor=_contact_with_phone)
        result = run(runner.run_one(_cobalt_listing(), _cobalt_request()))
        assert result.outcome == "blocked_session_needed"


def test_telegram_not_found_outcome():
    async def not_found_factory(contact):
        return None, ResolveResult(
            status=ResolveStatus.NOT_FOUND, phone_masked=contact.phone_masked,
            detail="no Telegram user findable by this number (privacy or no account)",
        )

    with tempfile.TemporaryDirectory() as tmp:
        runner = _runner(tmp, telegram_factory=not_found_factory,
                         contact_extractor=_contact_with_phone)
        result = run(runner.run_one(_cobalt_listing(), _cobalt_request()))
        assert result.outcome == "telegram_not_found"


def test_silence_plans_one_followup_then_close_without_sending():
    with tempfile.TemporaryDirectory() as tmp:
        runner = _runner(
            tmp, config={"seller_script": [], "silence_followup_hours": 24},
            contact_extractor=_contact_with_phone,
        )
        result = run(runner.run_one(_cobalt_listing(), _cobalt_request()))
        assert result.outcome == "no_reply"
        plan = result.followup_plan
        assert plan["kind"] == "silence_followup"
        assert plan["max_followups"] == 1 and plan["followups_sent"] == 0
        assert plan["followup_at"].startswith("2026-12-21T10:00")
        assert plan["close_at"].startswith("2026-12-22T10:00")
        assert plan["offer_within_max"] is True
        assert plan["followup_text"]  # FSM wording ready, not sent in this run
        bot_lines = [t for who, t in result.transcript if who == "bot"]
        assert len(bot_lines) == 1  # opening only; follow-up is scheduled data
        records = ProofLog(runner.config.proof_log_path).read_all()
        assert records[0]["followup_plan"]["followup_at"] == plan["followup_at"]


def test_dry_run_transport_sends_nothing():
    transport = DryRunTransport(script=["112 mln"])
    result = run(transport.send("Salom"))
    assert result.ok and "not sent" in result.detail
    assert transport.sent == ["Salom"]
    assert run(transport.recv(5)) == "112 mln"
    assert run(transport.recv(5)) is None


# ------------------------------------------------------------------ watcher

def test_watch_test_channel_triggers_dry_run(monkeypatch):
    from search.watcher import FixtureFeed

    monkeypatch.setenv("TEST_CHANNEL", "savdo_test_channel")
    feed = FixtureFeed("savdo_test_channel")
    request = BuyerRequest(
        category="phone", model="iPhone 13", storage_gb=128,
        battery_min_pct=85, budget_uzs=3_500_000, lang="uz",
    )
    with tempfile.TemporaryDirectory() as tmp:
        runner = _runner(
            tmp, config={"seller_script": ["88%, ochilmagan, 128 GB", "3 480 000, oxirgisi"]},
            contact_extractor=lambda listing: SellerContact(
                telegram_username="seller_test", sources=["test"]
            ),
        )
        # Cycle 1 primes the watcher; the teammate post lands before cycle 2.
        calls = {"n": 0}

        def fetcher(url):
            calls["n"] += 1
            if calls["n"] == 2:
                feed.post(
                    "iPhone 13, 128 GB, batareya 88%, ochilmagan, "
                    "4 600 000 som. @seller_test"
                )
            return feed.fetch(url)

        results = run(watch_test_channel(request, cycles=2, runner=runner, fetcher=fetcher))
        assert len(results) == 1
        assert results[0].outcome == "accepted"
        assert results[0].agreed_price_uzs == 3_480_000
        assert results[0].dry_run is True
