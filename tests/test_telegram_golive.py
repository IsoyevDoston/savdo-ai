"""Telegram go-live tooling tests: login args, channel dry-run, picker.

All offline: no Telegram login, no sends, no network. The picker is
exercised with fake search/contact functions.
Run: python3 -m pytest tests/test_telegram_golive.py
"""

import os
import stat
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import create_test_channel as channel
import pick_first3 as picker
import telegram_login as login

from bot.phones import SellerContact
from search.normalize import Listing
from search.rank import RankedListing
from search.requests import BuyerRequest


# ------------------------------------------------------------- login script

def test_login_parse_args_defaults():
    args = login.parse_args([])
    assert args.mode == "qr"
    assert args.code_file == ""
    assert args.password_file == ""
    assert args.qr_out.endswith("telegram-qr.png")
    assert args.session_out.endswith(".session")
    assert args.timeout == 300


def test_login_parse_args_code_mode():
    args = login.parse_args(["--mode", "code", "--code-file", "/tmp/c.txt",
                             "--password-file", "/tmp/p.txt", "--timeout", "60"])
    assert args.mode == "code"
    assert args.code_file == "/tmp/c.txt"
    assert args.password_file == "/tmp/p.txt"
    assert args.timeout == 60


def test_read_secret_file_strips_and_tolerates_missing():
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "code.txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("  12345\n")
        assert login.read_secret_file(path) == "12345"
        assert login.read_secret_file(os.path.join(td, "nope.txt")) == ""
        assert login.read_secret_file("") == ""


def test_wait_for_secret_file_timeout_and_hit():
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "code.txt")
        ticks = {"t": 0.0}

        def fake_now():
            return ticks["t"]

        def fake_sleep(_s):
            ticks["t"] += 1.0
            if ticks["t"] >= 2.0:
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write("777")

        assert login.wait_for_secret_file(path, 10, poll_s=1,
                                          _sleep=fake_sleep, _now=fake_now) == "777"
        empty = os.path.join(td, "empty.txt")
        ticks["t"] = 0.0
        assert login.wait_for_secret_file(empty, 3, poll_s=1,
                                          _sleep=fake_sleep, _now=fake_now) == ""


def test_write_session_file_is_0600():
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, ".session")
        login.write_session_file(path, "fake-session-string")
        mode = stat.S_IMODE(os.stat(path).st_mode)
        assert mode == 0o600
        with open(path, encoding="utf-8") as fh:
            assert fh.read().strip() == "fake-session-string"


def test_env_credentials_missing_names_vars(monkeypatch):
    monkeypatch.delenv("TELEGRAM_API_ID", raising=False)
    monkeypatch.delenv("TELEGRAM_API_HASH", raising=False)
    try:
        login.env_credentials()
        raise AssertionError("expected SystemExit")
    except SystemExit as exc:
        assert "TELEGRAM_API_ID" in str(exc)
        assert "TELEGRAM_API_HASH" in str(exc)


def test_env_credentials_ok(monkeypatch):
    monkeypatch.setenv("TELEGRAM_API_ID", "123456")
    monkeypatch.setenv("TELEGRAM_API_HASH", "deadbeef")
    monkeypatch.setenv("TELEGRAM_PHONE", "+998900000000")
    api_id, api_hash, phone = login.env_credentials()
    assert api_id == 123456
    assert api_hash == "deadbeef"
    assert phone == "+998900000000"


# ----------------------------------------------------------- channel script

def test_channel_plan_shape():
    plan = channel.build_plan()
    assert plan["title"] == "Savdo AI Test"
    assert plan["username_candidates"] == ["savdo_ai_test", "savdoai_test_uz"]
    assert plan["public"] is True
    assert "Cobalt 2021" in plan["welcome_post"]
    assert "TEST LISTING" in plan["welcome_post"]


def test_channel_dry_run_creates_nothing(capsys):
    args = channel.parse_args([])
    assert args.live is False
    text = channel.format_plan(channel.build_plan())
    assert "DRY-RUN" in text
    assert "savdo_ai_test" in text


def test_channel_load_session_prefers_env(monkeypatch):
    monkeypatch.setenv("TELEGRAM_SESSION_STRING", "env-session")
    assert channel.load_session_string("/nonexistent/.session") == "env-session"
    monkeypatch.delenv("TELEGRAM_SESSION_STRING")
    assert channel.load_session_string("/nonexistent/.session") == ""


# ------------------------------------------------------------------- picker

def _listing(title, price_uzs, url, description=""):
    item = Listing(source="olx", title=title, url=url,
                   price_uzs=price_uzs, description=description,
                   location="Toshkent", offer_id="12345")
    return item.fill_prices()


def _ranked(listing):
    return RankedListing(listing=listing, score=1.0, within_budget=True,
                         reason="test")


def _fake_contact(listing):
    return SellerContact(phone="+998901234567", seller_name="Test Seller",
                         olx_offer_id="12345")


def _no_phone_contact(listing):
    return SellerContact(olx_offer_id="12345")


def test_picker_sheet_format_masked_and_complete():
    request = BuyerRequest(category="phone", model="iPhone 15 Pro Max",
                           budget_uzs=6_400_000, lang="uz")
    listing = _listing(
        "iPhone 15 Pro Max 256 GB", 6_300_000,
        "https://www.olx.uz/d/test-1",
        "Batareya 91%, ochilmagan, xotira 256 GB")
    cand = picker.candidate_from_ranked(_ranked(listing), request,
                                        contact_fn=_fake_contact)
    assert cand is not None
    sheet = picker.build_sheet([cand])
    assert "+998 ** *** ** 67" in sheet
    assert "+998901234567" not in sheet          # raw number never printed
    assert "https://www.olx.uz/d/test-1" in sheet
    assert "First message (Uzbek)" in sheet
    assert "First message (Russian)" in sheet
    assert "Approve #1?" in sheet
    assert cand.opening_offer_uzs <= request.budget_uzs
    assert cand.max_offer_uzs == 6_400_000


def test_picker_skips_no_phone_and_damaged():
    request = BuyerRequest(category="phone", model="iPhone 15 Pro Max",
                           budget_uzs=6_400_000, lang="uz")
    listing = _listing("iPhone 15 Pro Max", 6_000_000,
                       "https://www.olx.uz/d/test-2", "256 GB, batareya 90%")
    assert picker.candidate_from_ranked(_ranked(listing), request,
                                        contact_fn=_no_phone_contact) is None
    damaged = _listing("iPhone 15 Pro Max singan", 3_000_000,
                       "https://www.olx.uz/d/test-3", "ekrani singan")
    damaged.damage_flags = {"display"}
    assert picker.candidate_from_ranked(_ranked(damaged), request,
                                        contact_fn=_fake_contact) is None


def test_picker_first_messages_clarify_missing_fields():
    request = BuyerRequest(category="car", make="Chevrolet", model="Cobalt",
                           year_min=2019, year_max=2022,
                           max_mileage_km=80000, transmission="automatic",
                           budget_uzs=120_000_000, lang="uz")
    listing = _listing("Cobalt 2021 avtomat", 125_000_000,
                       "https://www.olx.uz/d/test-4", "Cobalt 2021, avtomat")
    cand = picker.candidate_from_ranked(_ranked(listing), request,
                                        contact_fn=_fake_contact)
    assert cand is not None
    assert cand.verdict_status == "missing"
    assert "probegi qancha" in cand.first_message_uz.lower()
    assert "пробег" in cand.first_message_ru
    # Opening offer capped at budget even though asking price is above it.
    assert cand.opening_offer_uzs <= 120_000_000


def test_picker_round_robin_mixes_categories():
    phone_req, car_req = picker.default_requests()

    def fake_search(query, budget_usd=None, top_n=12):
        if "iPhone" in query:
            return [_ranked(_listing("iPhone 15 Pro Max 256", 6_300_000,
                                     "https://www.olx.uz/d/p1",
                                     "batareya 92%, ochilmagan, 256 GB"))], {}
        return [_ranked(_listing("Cobalt 2021 avtomat", 118_000_000,
                                 "https://www.olx.uz/d/c1",
                                 "2021, avtomat, 45 ming km, kraska yo'q"))], {}

    picked = picker.pick_candidates([phone_req, car_req], limit=2,
                                    search_fn=fake_search,
                                    contact_fn=_fake_contact)
    assert len(picked) == 2
    assert {p.request.category for p in picked} == {"phone", "car"}


def test_picker_rejects_parts_listings():
    request = BuyerRequest(category="car", make="Chevrolet", model="Cobalt",
                           year_min=2019, year_max=2022,
                           max_mileage_km=80000, transmission="automatic",
                           budget_uzs=120_000_000, lang="uz")
    parts = _listing("Amortizatorlar Chevrolet Cobalt", 600_000,
                     "https://www.olx.uz/d/parts-1", "amortizator sotiladi")
    assert picker.looks_like_parts(parts, request) is True
    assert picker.candidate_from_ranked(_ranked(parts), request,
                                        contact_fn=_fake_contact) is None
    cheap_car = _listing("Cobalt 2021", 5_000_000,
                         "https://www.olx.uz/d/parts-2", "Cobalt 2021 avtomat")
    assert picker.looks_like_parts(cheap_car, request) is True  # price floor


def test_picker_relaxed_variant_widens_car_request():
    strict = BuyerRequest(category="car", make="Chevrolet", model="Cobalt",
                          year_min=2019, year_max=2022, max_mileage_km=80000,
                          budget_uzs=120_000_000, lang="uz")
    relaxed = picker.relaxed_variant(strict)
    assert relaxed.year_max == 2024
    assert relaxed.max_mileage_km == 100000
    assert relaxed.budget_uzs == 129_600_000


def test_picker_empty_sheet_is_honest():
    sheet = picker.build_sheet([])
    assert "No candidates" in sheet
