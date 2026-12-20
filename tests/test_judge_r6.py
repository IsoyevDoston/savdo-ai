"""Judge simulation round 6 regressions (Dec 20).

Each test pins a finding from the skeptical-judge pass over the
live site: sub-budget counters haggled not accepted, contact/link
gating, cross-category filter leaks, zero-price listings, the
no-budget honest state, budget_uzs literal semantics, must-have
contradictions, and activity-feed privacy.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import agent_run
from engine.flow import run_flow
from engine.haggle import HaggleEngine, State
from search.characteristics import characteristics_of, classify
from search.funnel import ResultCard, demo_pay, make_card, register_cards
from search.normalize import Listing, redact_contacts
from search.rank import score_listing
from search.requests import BuyerRequest
from search.sources.olx import parse_olx_offer
from search.sources.telegram_channels import post_matches


# -- haggle quality ----------------------------------------------------

def test_engine_counters_sub_budget_counter_then_accepts_offer():
    engine = HaggleEngine(item="iPhone 13", max_price=3_500_000, lang="en")
    engine.start()
    _text, state, _ping = engine.reply("Price is 3 400 000")
    assert state is State.COUNTER
    assert engine.my_offer < 3_400_000
    _text, state, _ping = engine.reply("Ok, 2 600 000")
    assert state is State.ACCEPT
    assert engine.best_seller_price == 2_600_000


def test_engine_never_accepts_above_max_after_counters():
    engine = HaggleEngine(item="Cobalt", max_price=120_000_000, lang="uz")
    engine.start()
    state = None
    for price in ("125 mln", "124 mln", "123 mln", "122 mln", "121 mln"):
        _text, state, _ping = engine.reply(price)
        assert engine.my_offer <= 120_000_000
    assert state is State.WALK_AWAY


# -- contact / link gating ----------------------------------------------

def _agreed_card():
    req = BuyerRequest(category="phone", model="iPhone 15",
                       budget_uzs=6_400_000, lang="uz")
    listing = Listing(
        source="telegram:telefon_bozor",
        title="iPhone 15 sotiladi +998 90 123 45 67 @seller_test",
        url="https://t.me/telefon_bozor/1",
        price_uzs=5_200_000, seller_contact="@seller_test",
        description="iPhone 15 128 GB batareya 90% ochilmagan",
    ).fill_prices()
    from engine.flow import ScriptedSeller
    flow = run_flow(req, listing,
                    seller=ScriptedSeller(5_200_000, 4_680_000, lang="uz",
                                          facts={"answer": "128 GB, batareya 90%, ochilmagan"}))
    assert flow.agreed, flow.outcome
    return make_card(req, flow, status="best")


def test_agreed_card_gates_contact_link_and_title_contacts(monkeypatch):
    # Gating is the FEE_MODE=on flow; fee-off openness is covered in
    # tests/test_leadgen.py.
    monkeypatch.setenv("FEE_MODE", "on")
    card = _agreed_card()
    d = card.to_dict()
    assert d["seller_contact"] is None
    assert d["url"] is None and d["url_gated"] is True
    assert "+998" not in d["title"] and "@seller_test" not in d["title"]
    assert "[phone hidden]" in d["title"]


def test_demo_pay_reveals_contact_and_link():
    card = _agreed_card()
    register_cards([card])
    paid = demo_pay(card.id)
    assert paid is not None
    d = paid.to_dict()
    assert d["seller_contact"] == "@seller_test"
    assert d["url"] == "https://t.me/telefon_bozor/1"
    assert d["url_gated"] is False


def test_tiny_savings_deal_unlocks_free_not_locked_forever(monkeypatch):
    # Savings of 4,000 so'm round the 10% fee to 0; the contact
    # must still open through the commission step (judge R6).
    monkeypatch.setenv("FEE_MODE", "on")
    card = ResultCard(
        id="judge-tiny", title="iPhone 15", characteristics_line="",
        seller_price_uzs=5_200_000, agreed_price_uzs=5_196_000,
        seller_contact="@seller_test", savings_uzs=4_000,
        commission_uzs=0, status="best", outcome="agreed",
        url="https://www.olx.uz/x")
    register_cards([card])
    paid = demo_pay("judge-tiny")
    assert paid is not None and paid.paid
    assert paid.to_dict()["seller_contact"] == "@seller_test"
    assert "rounds to 0" in paid.to_dict()["commission_note"]


def test_redact_contacts_masks_phone_and_username():
    out = redact_contacts("Qo'ng'iroq qiling 90 123 45 67 yoki @seller_test")
    assert "90 123" not in out and "@seller_test" not in out
    assert redact_contacts("iPhone 15 256 GB") == "iPhone 15 256 GB"


# -- cross-category leaks ------------------------------------------------

def test_post_matches_requires_phone_brand():
    apartment = "Новостройка сотилади, 15 этаж, 3 xonali, 85 m2"
    assert not post_matches(apartment, "iPhone 15")
    assert post_matches("iPhone 15 sotiladi, batareya 90%", "iPhone 15")
    assert post_matches("Айфон 15 продаётся", "iPhone 15")


def test_classify_apartment_fails_phone_request():
    listing = Listing(
        source="telegram:bozoruz",
        title="Новостройка сотилади",
        url="https://t.me/bozoruz/1", price_uzs=1_996_800_000,
        description="3 xonali kvartira, 85 m2, 5 qavat, новостройка",
    ).fill_prices()
    req = BuyerRequest(category="phone", model="iPhone 15",
                       budget_uzs=6_400_000)
    verdict = classify(characteristics_of(listing), req)
    assert verdict.status == "fails"
    assert "category" in verdict.failed_fields


# -- zero price -----------------------------------------------------------

def test_olx_zero_price_is_no_price():
    offer = {
        "title": "Iphone 15 pro 128 gb", "url": "https://www.olx.uz/x",
        "description": "iPhone 15 Pro 128 GB",
        "params": [{"key": "price", "value": {"value": 0, "currency": "UZS",
                                              "label": "0 so'm"}}],
        "location": {}, "contact": {},
    }
    listing = parse_olx_offer(offer)
    assert listing is not None
    assert listing.price_usd is None and listing.price_uzs is None
    _score, within = score_listing(listing, 500.0, query="iPhone 15")
    assert within is False


# -- budget semantics -----------------------------------------------------

def test_budget_uzs_is_literal_not_millions():
    req = agent_run.build_request({"q": "iPhone 15", "budget_uzs": "500"})
    assert req.budget_uzs == 500
    req = agent_run.build_request({"q": "Cobalt", "budget": "120"})
    assert req.budget_uzs == 120_000_000


def test_absurd_budgets_become_no_budget():
    for raw in ("-500", "0", "999999999"):
        req = agent_run.build_request({"q": "iPhone 15", "budget_usd": raw})
        assert req.budget_uzs is None, raw


# -- no-budget honest state ----------------------------------------------

def test_no_budget_run_says_so_plainly():
    def fake_source(_q):
        return [Listing(source="olx", title="iPhone 15 128 GB",
                        url="https://www.olx.uz/y", price_uzs=5_200_000,
                        description="iPhone 15 128 GB batareya 90% ochilmagan").fill_prices()]

    run = agent_run.start_run(
        {"q": "iPhone 15", "budget_usd": "-5"},
        sources={"olx": fake_source}, sync=True)
    assert run["status"] == "done", run["error"]
    assert run["result"]["no_budget"] is True
    card_step = [s for s in run["steps"] if s["kind"] == "card"][-1]
    assert card_step["data"]["no_budget"] is True
    assert "byudjet" in card_step["title"].lower() or \
        "budget" in card_step["title"].lower()
    haggle_step = [s for s in run["steps"] if s["kind"] == "haggling"][-1]
    assert haggle_step["data"]["no_budget"] is True


# -- must-have contradictions ---------------------------------------------

def test_must_haves_contradictions_warn_and_resolve():
    text = "512GB, 64GB, battery 100%+, never opened, opened repaired"
    parsed = agent_run.parse_must_haves(text, "phone")
    assert parsed["storage_gb"] == "512"
    assert parsed["battery_min_pct"] == "100"
    warnings = agent_run.must_haves_warnings(text)
    assert "storage_conflict" in warnings
    assert "battery_100" in warnings
    assert "repair_conflict" in warnings
    assert agent_run.must_haves_warnings("256GB, battery 85%+") == []


def test_budget_usd_decimal_comma_and_finite():
    # "500,50" is $500.50 in decimal-comma locales, never $50,050.
    req = agent_run.build_request({"q": "iPhone 15", "budget_usd": "500,50"})
    assert req.budget_usd() == 500.5
    req = agent_run.build_request({"q": "iPhone 15", "budget_usd": "1,000"})
    assert req.budget_usd() == 1000.0
    req = agent_run.build_request({"q": "iPhone 15", "budget_usd": "1 000"})
    assert req.budget_usd() == 1000.0
    for raw in ("inf", "nan", "-inf"):
        req = agent_run.build_request({"q": "iPhone 15", "budget_usd": raw})
        assert req.budget_uzs is None, raw


def test_from_params_budget_uzs_literal():
    req = BuyerRequest.from_params({"category": "phone", "model": "iPhone 15",
                                    "budget_uzs": "6400000"})
    assert req.budget_uzs == 6_400_000
    req = BuyerRequest.from_params({"category": "phone", "model": "iPhone 15",
                                    "budget_uzs": "500"})
    assert req.budget_uzs == 500


def test_mcp_haggle_simulate_rejects_nonfinite():
    from mcp_server import tool_haggle_simulate

    for bad in (float("inf"), float("nan")):
        try:
            tool_haggle_simulate({"listing_title": "x",
                                  "seller_price_usd": bad,
                                  "max_price_usd": 500})
            raise AssertionError("non-finite accepted")
        except ValueError:
            pass


def test_shared_roommate_post_fails_solo_rent_request():
    listing = Listing(
        source="olx", title="Kvartira arenda 4 bola olamiz",
        url="https://www.olx.uz/z", price_uzs=650_000,
        description="2 xonali kvartira arenda, 4 bola olamiz, Toshkent",
    ).fill_prices()
    req = BuyerRequest(category="rent", rooms=2, budget_uzs=640_000,
                       shared_ok=False)
    verdict = classify(characteristics_of(listing), req)
    assert verdict.status == "fails"
    assert "shared" in verdict.failed_fields


def test_budget_gap_suppressed_when_deal_exists():
    def fake_source(_q):
        return [Listing(source="olx", title="iPhone 15 128 GB",
                        url="https://www.olx.uz/y", price_uzs=5_200_000,
                        description="iPhone 15 128 GB batareya 90% ochilmagan").fill_prices()]

    run = agent_run.start_run(
        {"q": "iPhone 15", "budget_usd": "500"},
        sources={"olx": fake_source}, sync=True)
    assert run["status"] == "done", run["error"]
    assert any(c["outcome"] == "agreed" for c in run["result"]["cards"])
    assert run["result"]["budget_gap"] is None
    for row in run["result"]["search"]["results"]:
        assert "matches_request" in row


# -- activity privacy ------------------------------------------------------

def test_recent_runs_exposes_no_id_or_raw_query():
    def fake_source(_q):
        return []

    run = agent_run.start_run(
        {"q": "iPhone 15 +998 90 123 45 67", "budget_usd": "500"},
        sources={"olx": fake_source}, sync=True)
    assert run["status"] == "done", run["error"]
    recent = agent_run.recent_runs()
    assert recent
    top = recent[0]
    assert "id" not in top and "query" not in top
    assert "90 123" not in top["summary"]
    assert len(top["summary"]) <= 60
