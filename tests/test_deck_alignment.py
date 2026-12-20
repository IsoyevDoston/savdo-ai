"""Deck-alignment tests: every pitch claim, verified in code.

Run: pytest tests/  (or python3 tests/test_deck_alignment.py)
Network is mocked everywhere.
"""

import json
import os
import sys
import threading
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from engine.flow import ScriptedSeller, run_flow
from search import Listing
from search.characteristics import (
    apply_seller_answer,
    characteristics_of,
    clarification_question,
    classify,
    extract_characteristics,
)
from search.deck_demo import (
    cobalt_fixtures,
    cobalt_request,
    iphone13_request,
    run_cobalt_demo,
    run_iphone13_demo,
)
from search.funnel import commission_uzs, demo_pay, register_cards, run_request_funnel
from search.requests import BuyerRequest, parse_budget_uzs
from search.watcher import ChannelWatcher, FixtureFeed
from web import make_server, request_payload

MLN = 1_000_000


def _listing(text, price_uzs=None, contact="@seller_x"):
    return Listing(source="test", title=text, url="https://t.me/x/1",
                   price_uzs=price_uzs, description=text,
                   seller_contact=contact).fill_prices()


# -- 1. structured requests -------------------------------------------

def test_parse_deck_car_request_ru():
    req = BuyerRequest.parse_free_text("Cobalt, 2019–2022, автомат, до 80 тыс. км, до 120 млн")
    assert req.category == "car"
    assert req.model == "Cobalt"
    assert (req.year_min, req.year_max) == (2019, 2022)
    assert req.transmission == "automatic"
    assert req.max_mileage_km == 80_000
    assert req.budget_uzs == 120 * MLN


def test_parse_deck_phone_request():
    req = BuyerRequest.parse_free_text("iPhone 13, 128 GB, batareya 85% dan yuqori, ochilmagan, 3,5 mln")
    assert req.category == "phone"
    assert req.model == "iPhone 13"
    assert req.storage_gb == 128
    assert req.battery_min_pct == 85
    assert req.repair == "never_opened"
    assert req.budget_uzs == 3_500_000


def test_parse_rent_request():
    req = BuyerRequest.parse_free_text("2 xonali kvartira arenda, 5 mln")
    assert req.category == "rent"
    assert req.rooms == 2
    assert req.budget_uzs == 5 * MLN


def test_request_from_params_and_budget_forms():
    req = BuyerRequest.from_params({
        "category": "car", "make": "Chevrolet", "model": "Cobalt",
        "year_min": "2019", "year_max": "2022", "max_mileage_km": "80",
        "transmission": "automatic", "fuel": "petrol", "paint": "no_paint",
        "city": "Tashkent", "budget": "120", "lang": "uz",
    })
    assert req.max_mileage_km == 80_000
    assert req.budget_uzs == 120 * MLN
    assert parse_budget_uzs("3.5") == 3_500_000
    assert parse_budget_uzs("120000000") == 120 * MLN


# -- 2. characteristic filter ------------------------------------------

def test_car_characteristics_parse():
    chars = extract_characteristics(
        "Cobalt 2021 avtomat benzin, probeg 45 ming km, kraska yo'q, hujjatlari tayyor")
    assert chars.year == 2021
    assert chars.mileage_km == 45_000
    assert chars.transmission == "automatic"
    assert chars.fuel == "petrol"
    assert chars.paint_parts == 0
    assert chars.documents is True


def test_filter_matches_missing_fails():
    req = cobalt_request(paint="no_paint")
    ok = _listing("Cobalt 2021 avtomat benzin, probeg 45 ming km, kraska yo'q", 125 * MLN)
    assert classify(characteristics_of(ok), req).status == "matches"

    missing = _listing("Cobalt 2021 avtomat benzin sotiladi", 125 * MLN)
    verdict = classify(characteristics_of(missing), req)
    assert verdict.status == "missing"
    assert "mileage_km" in verdict.missing_fields
    assert "paint" in verdict.missing_fields

    bad_year = _listing("Cobalt 2017 avtomat benzin, probeg 50 ming km, kraska yo'q", 95 * MLN)
    assert classify(characteristics_of(bad_year), req).status == "fails"

    painted = _listing("Cobalt 2020 avtomat benzin, probeg 68 ming km, 1 detal krashen", 118 * MLN)
    verdict = classify(characteristics_of(painted), req)
    assert verdict.status == "fails" and "paint" in verdict.failed_fields


def test_phone_model_strictness():
    req = iphone13_request()
    mini = _listing("iPhone 13 mini 128 GB, batareya 90%, ochilmagan", 3_200_000)
    verdict = classify(characteristics_of(mini), req)
    assert verdict.status == "fails" and "model" in verdict.failed_fields
    pro = _listing("iPhone 13 Pro 128 GB, batareya 90%, ochilmagan", 3_400_000)
    assert classify(characteristics_of(pro), req).status == "fails"
    base = _listing("iPhone 13 128 GB, batareya 90%, ochilmagan", 3_400_000)
    assert classify(characteristics_of(base), req).status == "matches"


def test_phone_filter_battery_and_opened():
    req = iphone13_request()
    low_battery = _listing("iPhone 13 128 GB, batareya 80%, ochilmagan", 3_400_000)
    verdict = classify(characteristics_of(low_battery), req)
    assert verdict.status == "fails" and "battery_pct" in verdict.failed_fields

    opened = _listing("iPhone 13 128 GB, batareya 90%, ekrani almashtirilgan", 3_400_000)
    verdict = classify(characteristics_of(opened), req)
    assert verdict.status == "fails" and "opened" in verdict.failed_fields


# -- 3. clarification before haggle ------------------------------------

def test_clarification_question_generated_when_mileage_missing():
    question = clarification_question(["mileage_km", "paint"], "uz")
    assert "Probegi qancha?" in question
    assert "Kraska bormi?" in question
    question_ru = clarification_question(["mileage_km", "paint"], "ru")
    assert "пробег" in question_ru.lower()


def test_filter_fail_exits_before_haggle():
    req = cobalt_request(paint="no_paint")
    listing = _listing("Cobalt 2021 avtomat benzin sotiladi. Narxi 110 mln", 110 * MLN)
    seller = ScriptedSeller(110 * MLN, 105 * MLN, lang="uz", facts={
        "answer": "150 ming km, kraska yo'q",
    })
    flow = run_flow(req, listing, seller=seller)
    assert flow.outcome == "filter_fail"
    assert flow.agreed_price_uzs is None
    # No haggle offer was ever sent: no bot line carries a price offer.
    bot_lines = [t for who, t in flow.transcript if who == "bot"]
    assert not any("bersangiz" in t or "kelishaylik" in t for t in bot_lines)
    assert any("omad" in t for t in bot_lines)  # polite exit


def test_clarification_then_haggle_deck_cobalt():
    req = cobalt_request(paint="no_paint")
    listing = _listing("Cobalt 2021 avtomat benzin sotiladi. Narxi 125 mln", 125 * MLN)
    seller = ScriptedSeller(125 * MLN, 112 * MLN, lang="uz", facts={
        "answer": "45 ming km, kraska yo'q",
    })
    flow = run_flow(req, listing, seller=seller)
    assert flow.clarified is True
    assert flow.outcome == "agreed"
    assert flow.agreed_price_uzs == 112 * MLN
    bot_lines = [t for who, t in flow.transcript if who == "bot"]
    # Human voice layer casualizes the clarification (qancha -> qanca).
    assert "Probegi qanca?" in bot_lines[0]


def test_seller_answer_merges_characteristics():
    req = cobalt_request(paint="no_paint")
    chars = extract_characteristics("Cobalt 2021 avtomat benzin")
    verdict = apply_seller_answer(chars, req, "45 ming km, kraska yo'q")
    assert verdict.status == "matches"
    assert chars.mileage_km == 45_000 and chars.paint_parts == 0


# -- 4. haggle guardrail ------------------------------------------------

def test_haggle_never_above_budget_in_flow():
    req = cobalt_request(paint="no_paint")
    listing = _listing("Cobalt 2021 avtomat benzin, probeg 45 ming km, kraska yo'q. Narxi 125 mln", 125 * MLN)
    seller = ScriptedSeller(125 * MLN, 112 * MLN, lang="uz", facts={})
    flow = run_flow(req, listing, seller=seller)
    from engine.haggle import parse_price

    offers = [parse_price(t) for who, t in flow.transcript if who == "bot"]
    offers = [o for o in offers if o]
    assert offers and all(o <= req.budget_uzs for o in offers)
    assert flow.agreed_price_uzs <= req.budget_uzs


# -- 5. cards, savings, commission, contact gating ---------------------

def test_commission_math_deck_examples():
    assert commission_uzs(125 * MLN, 112 * MLN) == (13 * MLN, 1_300_000)
    assert commission_uzs(4_600_000, 3_480_000) == (1_120_000, 112_000)
    assert commission_uzs(118 * MLN, 109 * MLN) == (9 * MLN, 900_000)
    # No savings -> 0 commission.
    assert commission_uzs(120 * MLN, 120 * MLN) == (0, 0)
    assert commission_uzs(120 * MLN, None) == (0, 0)
    assert commission_uzs(100 * MLN, 110 * MLN) == (0, 0)


def test_cobalt_demo_cards_match_deck():
    payload = run_cobalt_demo()
    cards = payload["cards"]
    best, backup, no_deal = cards[0], cards[1], cards[2]
    assert best["status"] == "best"
    assert best["seller_price_uzs"] == 125 * MLN
    assert best["agreed_price_uzs"] == 112 * MLN
    assert best["savings_uzs"] == 13 * MLN
    # Lead-gen pivot: buyer fee is 0 (FEE_MODE=off); the 10% math
    # stays covered by test_commission_math_deck_examples above.
    assert best["commission_uzs"] == 0 and best["fee_mode"] == "off"
    assert "45 ming km" in best["characteristics"]
    assert backup["agreed_price_uzs"] == 109 * MLN
    assert backup["commission_uzs"] == 0
    assert no_deal["agreed_price_uzs"] is None
    assert no_deal["commission_uzs"] == 0
    assert "Free for buyers" in no_deal["commission_note"]


def test_iphone13_demo_card_matches_deck():
    payload = run_iphone13_demo()
    card = payload["cards"][0]
    assert card["seller_price_uzs"] == 4_600_000
    assert card["agreed_price_uzs"] == 3_480_000
    assert card["savings_uzs"] == 1_120_000
    assert card["commission_uzs"] == 0  # free for buyers (FEE_MODE=off)


def test_contact_hidden_before_demo_payment_shown_after(monkeypatch):
    # Contact gating is the FEE_MODE=on flow; fee-off openness is
    # covered in tests/test_leadgen.py.
    monkeypatch.setenv("FEE_MODE", "on")
    req = cobalt_request(paint="no_paint")
    result = run_request_funnel(
        req,
        sources={"telegram": lambda _q: cobalt_fixtures()[:1]},
        seller_factory=lambda _r, _l: ScriptedSeller(
            125 * MLN, 112 * MLN, lang="uz",
            facts={"answer": "45 ming km, kraska yo'q"}),
    )
    register_cards(result.cards)
    card = result.cards[0]
    before = card.to_dict()
    assert before["seller_contact"] is None
    assert before["contact_gated"] is True
    assert card.visible_contact == "hidden until payment"

    paid = demo_pay(card.id)
    assert paid is not None and paid.paid is True
    after = paid.to_dict()
    assert after["seller_contact"] == "@seller_1"
    assert after["contact_gated"] is False


# -- 2b. funnel counts ---------------------------------------------------

def test_funnel_counts_computed_from_run():
    payload = run_cobalt_demo()
    funnel = payload["funnel"]
    assert funnel["seen"] == 5
    assert funnel["text_match"] == 4
    assert funnel["confirmed"] == 3
    assert funnel["agreed"] == 2
    assert funnel["seen"] >= funnel["text_match"] >= funnel["confirmed"] >= funnel["agreed"]


def test_funnel_strict_paint_filters_backup_out():
    payload = run_cobalt_demo(paint="no_paint")
    titles = [c["title"] for c in payload["cards"]]
    assert not any("2020" in t for t in titles)  # 1 painted part: filtered out


# -- 6. watcher ------------------------------------------------------------

def test_watcher_detects_fixture_new_post():
    req = cobalt_request(paint="no_paint")
    feed = FixtureFeed()
    watcher = ChannelWatcher(channels=[feed.channel], requests=[req], fetcher=feed.fetch)
    assert watcher.poll_once() == []  # prime: history is not news
    feed.post("Cobalt 2021 avtomat benzin sotiladi. Narxi 125 mln. Toshkent. @seller_1")
    events = watcher.poll_once()
    assert len(events) == 1
    assert events[0].verdict_status == "missing"  # mileage/paint absent
    assert events[0].listing.price_uzs == 125 * MLN
    assert watcher.poll_once() == []  # same post is not news twice


def test_watcher_ignores_non_matching_post():
    req = cobalt_request(paint="no_paint")
    feed = FixtureFeed()
    watcher = ChannelWatcher(channels=[feed.channel], requests=[req], fetcher=feed.fetch)
    watcher.poll_once()
    feed.post("iPhone 15 Pro Max 256 GB, 500$ ga sotiladi")
    assert watcher.poll_once() == []


# -- 7/8. web endpoints -----------------------------------------------------

def _serve():
    server = make_server(0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{port}"


def _get(base, path):
    with urllib.request.urlopen(base + path, timeout=20) as resp:
        return resp.status, resp.read().decode("utf-8", "replace")


def _post(base, path, data=b""):
    req = urllib.request.Request(base + path, data=data, method="POST")
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.status, resp.read().decode("utf-8", "replace")


def test_demo_page_three_step_flow_renders():
    server, base = _serve()
    try:
        status, body = _get(base, "/demo")
        assert status == 200
        assert "Step 1" in body and "Step 2" in body and "Step 3" in body
        assert "112" in body and "13 000 000" in body
        assert "simulation" in body.lower()
    finally:
        server.shutdown()


def test_request_endpoint_and_demo_payment_flow():
    server, base = _serve()
    try:
        status, body = _get(base, "/api/request?category=phone&model=iPhone+13&storage_gb=128"
                                   "&battery_min_pct=85&repair=never_opened&budget=3.5&lang=uz")
        assert status == 200
        payload = json.loads(body)
        assert "funnel" in payload and "cards" in payload
        assert payload["request"]["category"] == "phone"
        # Pay flow: register a known card, pay via HTTP, contact appears.
        from search.deck_demo import run_cobalt_demo as _demo  # noqa: F401
        from search.funnel import get_card

        payload2 = request_payload({"category": "car", "make": "Chevrolet", "model": "Cobalt",
                                    "budget": "120", "paint": "any", "lang": "uz"})
        card_id = None
        for card in payload2["cards"]:
            if card["agreed_price_uzs"]:
                card_id = card["id"]
                break
        if card_id:
            status, body = _post(base, "/card/pay?format=json", f"card_id={card_id}".encode())
            assert status == 200
            paid = json.loads(body)
            # Lead-gen pivot: no payment step; contact already open.
            assert paid["ok"] is True and paid["fee_mode"] == "off"
            assert paid["demo_payment"] is False
            assert paid["card"]["seller_contact"] is not None
            assert paid["card"]["contact_gated"] is False
    finally:
        server.shutdown()


def test_watch_simulate_endpoint():
    server, base = _serve()
    try:
        status, body = _post(base, "/watch/simulate?format=json")
        assert status == 200
        data = json.loads(body)
        assert data["ok"] is True
        assert data["agreed_price_uzs"] == 112 * MLN
        assert data["card"]["commission_uzs"] == 0  # free for buyers
        assert data["card"]["seller_contact"] is not None  # open, no gating
    finally:
        server.shutdown()


def test_homepage_has_structured_request_form():
    server, base = _serve()
    try:
        status, body = _get(base, "/")
        assert status == 200
        assert "Find, check and haggle" in body
        assert "fields-car" in body and "fields-phone" in body and "fields-rent" in body
        assert "Free for buyers" in body
    finally:
        server.shutdown()


def test_proof_page_and_retired_routes():
    server, base = _serve()
    try:
        status, proof = _get(base, "/proof")
        assert status == 200
        # pipeline100 rendering supersedes proof_listings when present
        assert ("real listings, real negotiations" in proof
                or "100 real listings" in proof)
        assert ("simulated by the Savdo engine" in proof
                or "Engine simulation on a real listing" in proof)
        assert "Open the real listing" in proof
        # retired hackathon pages redirect to the product home
        _, mentors = _get(base, "/mentors")
        assert "We find it. We haggle." in mentors
        assert "Test Savdo in 2 minutes" not in mentors
        _, pitch = _get(base, "/pitch")
        assert "3-minute pitch" not in pitch
    finally:
        server.shutdown()


# -- bot seller clarification -------------------------------------------

def test_seller_conversation_clarifies_then_haggles():
    from bot.seller import SellerConversation
    from bot.store import HaggleTask, TaskStatus

    req = cobalt_request(paint="no_paint")
    task = HaggleTask(
        buyer_id=1, item="Cobalt 2021", max_price=120 * MLN, seller="@seller_1",
        lang="uz", request=req.to_dict(),
        listing_text="Cobalt 2021 avtomat benzin sotiladi. Narxi 125 mln",
        listing_price=125 * MLN,
    )
    conv = SellerConversation(task)
    opening = conv.opening_message()
    assert "Probegi qanca?" in opening  # humanized clarification
    action = conv.on_seller_message("45 ming km, kraska yo'q")
    assert action.reply_to_seller and "sotiladimi" in action.reply_to_seller
    action = conv.on_seller_message("Narxi 125 000 000")
    assert action.reply_to_seller and "90 000 000" in action.reply_to_seller
    action = conv.on_seller_message("112 mln, oxirgisi")
    assert task.status is TaskStatus.ACCEPTED
    assert task.agreed_price == 112 * MLN


def test_seller_conversation_filter_fail_exits():
    from bot.seller import SellerConversation
    from bot.store import HaggleTask, TaskStatus

    req = cobalt_request(paint="no_paint")
    task = HaggleTask(
        buyer_id=1, item="Cobalt 2021", max_price=120 * MLN, seller="@seller_5",
        lang="uz", request=req.to_dict(),
        listing_text="Cobalt 2021 avtomat benzin sotiladi. Narxi 110 mln",
        listing_price=110 * MLN,
    )
    conv = SellerConversation(task)
    conv.opening_message()
    action = conv.on_seller_message("150 ming km, kraska yo'q")
    assert task.status is TaskStatus.FILTER_FAIL
    assert action.ping_buyer and "break your request" in action.ping_buyer
    assert conv.done is True


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items()) if name.startswith("test_")]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"PASS {name}")
        except Exception as exc:
            failed += 1
            print(f"FAIL {name}: {exc!r}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    raise SystemExit(1 if failed else 0)
