"""Agentic workflow end-to-end tests: buyer request -> search -> filter
-> clarification -> haggle -> result card -> commission -> gated contact.

Real-case scenarios with fixture listings (no network, no seller is
contacted; haggle sellers are scripted simulations on fixture data).
An optional live smoke runs only when SAVDO_LIVE_SMOKE=1.

Run directly: python3 tests/test_agentic_e2e.py
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import agent_run
import web
from engine.flow import ScriptedSeller, run_flow
from engine.haggle import parse_price
from search import ranked_to_dicts
from search.characteristics import characteristics_of, classify
from search.condition import extract_condition
from search.funnel import commission_uzs, demo_pay, register_cards, run_request_funnel
from search.normalize import Listing, uzs_per_usd
from search.requests import BuyerRequest

RATE = int(uzs_per_usd())
MLN = 1_000_000


def _listing(title, price_usd=None, price_uzs=None, desc="", url=None,
             contact="@seller_uz", location="Tashkent"):
    listing = Listing(
        source="olx", title=title,
        url=url or f"https://olx.test/{abs(hash(title)) % 10**8}",
        price_usd=price_usd, price_uzs=price_uzs,
        description=desc, seller_contact=contact, location=location,
    ).fill_prices()
    return extract_condition(listing)


def _sources(listings, captured=None):
    def olx(query):
        if captured is not None:
            captured.append(query)
        return list(listings)
    return {"olx": olx, "birbir": lambda q: [], "telegram": lambda q: []}


def _run(params, listings, seller_factory=None, captured=None):
    run = agent_run.start_run(params, sources=_sources(listings, captured),
                              seller_factory=seller_factory, sync=True)
    assert run["status"] == "done", run["error"]
    return run


def _facts_factory(answers):
    """Scripted seller factory: floor 90% of ask, facts by title fragment."""
    def factory(request, listing):
        answer = ""
        for fragment, text in answers.items():
            if fragment.lower() in listing.title.lower():
                answer = text
                break
        return ScriptedSeller(
            ask_uzs=listing.price_uzs, floor_uzs=int(listing.price_uzs * 0.9),
            facts={"answer": answer} if answer else {}, lang=request.lang)
    return factory


def _step(run, kind):
    return next(s for s in run["steps"] if s["kind"] == kind)


def _assert_offers_within_budget(transcript, budget_uzs):
    for who, text in transcript:
        if who != "bot":
            continue
        price = parse_price(text)
        if price:
            assert price <= budget_uzs, (text, price, budget_uzs)


def _card_by_title(run, fragment):
    for card in run["result"]["cards"]:
        if fragment.lower() in card["title"].lower():
            return card
    return None


# -- Cobalt free text (coordinator regression) -------------------------

def test_cobalt_freetext_parse_and_search_query():
    params = {"query": "Cobalt 2024 avtomat 120 mln", "budget_uzs": 120_000_000}
    req = agent_run.build_request(params)
    assert req.category == "car"
    assert req.model == "Cobalt", req.model
    assert req.make == "Chevrolet"
    assert (req.year_min, req.year_max) == (2024, 2024)
    assert req.transmission == "automatic"
    assert req.budget_uzs == 120 * MLN
    query = req.query_text()
    assert query == "Chevrolet Cobalt", query
    assert "avtomat" not in query and "mln" not in query

    captured = []
    listings = [
        _listing("Cobalt 2024 avtomat benzin probeg 30 ming km", price_uzs=125 * MLN),
        _listing("Cobalt 2022 avtomat benzin probeg 40 ming km", price_uzs=110 * MLN),
        _listing("Cobalt 2024 mexanika benzin probeg 20 ming km", price_uzs=115 * MLN),
        _listing("Cobalt fara komplekt zapchast", price_uzs=500_000),
        _listing("Cobalt 2024 avtomat sotiladi", price_uzs=118 * MLN),
    ]
    run = _run(params, listings, captured=captured)
    assert captured and captured[0] == "Chevrolet Cobalt", captured
    filt = _step(run, "filtering")
    verdicts = {v["title"]: v for v in filt["data"]["verdicts"]}
    assert verdicts["Cobalt 2022 avtomat benzin probeg 40 ming km"]["verdict"] == "fails"
    assert verdicts["Cobalt 2024 mexanika benzin probeg 20 ming km"]["verdict"] == "fails"
    assert verdicts["Cobalt fara komplekt zapchast"]["verdict"] == "fails"
    # Missing mileage/fuel: clarification first, unconfirmed, no haggle deal.
    hag = _step(run, "haggling")
    missing_haggle = next(h for h in hag["data"]["haggles"]
                          if h["title"] == "Cobalt 2024 avtomat sotiladi")
    assert missing_haggle["outcome"] == "unconfirmed"
    assert "probeg" in missing_haggle["first_question"].lower()
    assert hag["data"]["over_budget_offers"] == 0
    best = _step(run, "card")["data"]["best"]
    assert best and "2024 avtomat benzin" in best["title"], best
    assert best["agreed_price_uzs"] <= 120 * MLN
    _assert_offers_within_budget(best["transcript"], 120 * MLN)

    # With a seller who answers the clarification, the same listing haggles.
    factory = _facts_factory({"avtomat sotiladi": "30 ming km, benzin"})
    run2 = _run(params, listings, seller_factory=factory)
    card = _card_by_title(run2, "avtomat sotiladi")
    assert card and card["outcome"] == "agreed", card
    assert card["agreed_price_uzs"] <= 120 * MLN
    bot_texts = [t for who, t in card["transcript"] if who == "bot"]
    assert "probeg" in bot_texts[0].lower()  # clarification came before the haggle


def test_structured_payloads_still_work():
    # Structured Cobalt form payload (UI precise-request form).
    req = agent_run.build_request({
        "q": "Cobalt", "category": "car", "make": "Chevrolet", "model": "Cobalt",
        "year_min": "2019", "year_max": "2022", "max_mileage_km": "80",
        "transmission": "automatic", "fuel": "petrol", "paint": "any",
        "city": "Tashkent", "budget": "120", "lang": "uz",
    })
    assert (req.year_min, req.year_max) == (2019, 2022)
    assert req.max_mileage_km == 80_000 and req.budget_uzs == 120 * MLN
    payload = web.request_payload(
        {"category": "car", "make": "Chevrolet", "model": "Cobalt",
         "year_min": "2019", "year_max": "2022", "max_mileage_km": "80",
         "transmission": "automatic", "fuel": "petrol", "paint": "any",
         "city": "Tashkent", "budget": "120", "lang": "uz"},
        sources=_sources([_listing("Cobalt 2021 avtomat benzin probeg 45 ming km",
                                    price_uzs=125 * MLN)]))
    assert payload["funnel"]["agreed"] == 1, payload["funnel"]
    assert payload["cards"][0]["status"] == "best"

    # Warm-cache / UI agent payload shape.
    req = agent_run.build_request(
        {"q": "iPhone 15 Pro Max", "budget_usd": "500", "category": "phone"})
    assert req.category == "phone" and req.model == "iPhone 15 Pro Max"
    assert req.budget_uzs == 500 * RATE
    assert req.query_text() == "iPhone 15 Pro Max"


# -- iPhone 15 Pro Max $500 --------------------------------------------

def _iphone15_listings():
    return [
        _listing("iPhone 15 Pro Max 256GB battery 95% ochilmagan quti bor",
                 price_usd=540, contact="@seller_clean"),
        _listing("iPhone 14 Pro Max 256GB battery 95% ochilmagan",
                 price_usd=420),
        _listing("iPhone 15 Pro Max 128GB battery 95% ochilmagan",
                 price_usd=450),
        _listing("iPhone 15 Pro Max 256GB battery 80% ochilmagan",
                 price_usd=440),
        _listing("iPhone 15 Pro Max 256GB ochilmagan sotiladi",
                 price_usd=500),
    ]


def test_iphone15_strict_filter_commission_and_gate():
    params = {"q": "iPhone 15 Pro Max", "budget_usd": "500", "category": "phone",
              "storage_gb": "256", "battery_min_pct": "85", "repair": "never_opened"}
    run = _run(params, _iphone15_listings())
    filt = _step(run, "filtering")
    verdicts = {v["title"]: v for v in filt["data"]["verdicts"]}
    # Wrong generation: excluded at search relevance and fails the
    # characteristic filter directly (14 Pro Max is not 15 Pro Max).
    assert "iPhone 14 Pro Max 256GB battery 95% ochilmagan" not in verdicts
    req15 = agent_run.build_request(params)
    wrong_gen = _iphone15_listings()[1]
    gen_verdict = classify(characteristics_of(wrong_gen), req15)
    assert gen_verdict.status == "fails" and "model" in gen_verdict.failed_fields
    assert _card_by_title(run, "14 Pro Max") is None
    assert verdicts["iPhone 15 Pro Max 128GB battery 95% ochilmagan"]["verdict"] == "fails"
    assert verdicts["iPhone 15 Pro Max 256GB battery 80% ochilmagan"]["verdict"] == "fails"
    assert verdicts["iPhone 15 Pro Max 256GB ochilmagan sotiladi"]["verdict"] == "missing"

    best = _step(run, "card")["data"]["best"]
    assert best and best["status"] == "best" and "battery 95%" in best["title"]
    assert best["agreed_price_uzs"] <= 500 * RATE
    _assert_offers_within_budget(best["transcript"], 500 * RATE)
    savings, _math_fee = commission_uzs(best["seller_price_uzs"], best["agreed_price_uzs"])
    # Lead-gen pivot: savings math unchanged, buyer fee is 0.
    assert best["savings_uzs"] == savings and best["commission_uzs"] == 0
    assert _math_fee == int(round(savings * 0.10 / 1000)) * 1000 and _math_fee > 0

    # Contact and listing link are open (no payment step).
    assert best["contact_gated"] is False and best["seller_contact"]
    assert best["url"] and best["url_gated"] is False
    assert best["haggle_mode"] == "simulated" and "simulation" in best["haggle_label"]
    # Step text follows the run language (uz by default).
    assert "simulyatsiya qilingan sotuvchilar" in _step(run, "haggling")["detail"]
    paid = demo_pay(best["id"])
    assert paid is not None and paid.to_dict()["seller_contact"] == "@seller_clean"
    assert paid.to_dict()["contact_gated"] is False

    # Missing battery: clarification question first, unconfirmed.
    # Lead-gen pivot: the contact is open on the card (no payment
    # step), but demo_pay still refuses non-agreed cards.
    card = _card_by_title(run, "ochilmagan sotiladi")
    assert card and card["status"] == "unconfirmed", card
    assert card["missing_fields"] == ["battery_pct"]
    bot_texts = [t for who, t in card["transcript"] if who == "bot"]
    assert bot_texts and "batareya" in bot_texts[0].lower()
    assert not any("bersangiz" in t for t in bot_texts)  # no haggle offer yet
    assert demo_pay(card["id"]) is None
    assert card["seller_contact"] and card["contact_gated"] is False

    # Search results never leak the gated contact either.
    for result in run["result"]["search"]["results"]:
        assert result["seller_contact"] is None and result["contact_gated"] is True

    # Seller answers the battery question -> clarified -> haggle proceeds.
    factory = _facts_factory({"ochilmagan sotiladi": "batareya 92%"})
    run2 = _run(params, _iphone15_listings(), seller_factory=factory)
    card2 = _card_by_title(run2, "ochilmagan sotiladi")
    assert card2 and card2["outcome"] == "agreed", card2
    assert card2["agreed_price_uzs"] <= 500 * RATE


def test_flagged_listing_never_best():
    listings = [
        _listing("iPhone 15 Pro Max 256GB battery 90% ekrani almashtirilgan",
                 price_usd=430),
        _listing("iPhone 15 Pro Max 256GB battery 95% quti bor kafolat",
                 price_usd=540),
    ]
    run = _run({"q": "iPhone 15 Pro Max", "budget_usd": "500", "category": "phone"},
               listings)
    cards = run["result"]["cards"]
    best = next(c for c in cards if c["status"] == "best")
    assert "battery 95%" in best["title"], cards
    flagged = next(c for c in cards if "almashtirilgan" in c["title"])
    assert flagged["status"] == "flagged" and flagged["outcome"] == "agreed"
    # Flagged is cheaper after haggle, yet still not Best.
    assert flagged["agreed_price_uzs"] < best["agreed_price_uzs"]


def test_bare_storage_parsing_filter_and_clarify():
    req = BuyerRequest.parse_free_text("iPhone 15 Pro Max 256")
    assert req.storage_gb == 256 and req.model == "iPhone 15 Pro Max"
    req = BuyerRequest.parse_free_text("Samsung Galaxy S23 256")
    assert req.storage_gb == 256 and "S23" in req.model

    request = BuyerRequest(category="phone", model="iPhone 15 Pro Max",
                           storage_gb=256, budget_uzs=500 * RATE)
    bare = _listing("iPhone 15 Pro Max 256", price_usd=480)
    assert characteristics_of(bare).storage_gb == 256
    assert classify(characteristics_of(bare), request).status == "matches"
    no_storage = _listing("iPhone 15 Pro Max sotiladi", price_usd=480)
    verdict = classify(characteristics_of(no_storage), request)
    assert verdict.status == "missing" and "storage_gb" in verdict.missing_fields
    flow = run_flow(request, no_storage, seller=None)
    assert flow.outcome == "unconfirmed"
    assert "xotira" in flow.transcript[0][1].lower()
    wrong = _listing("iPhone 15 Pro Max 128", price_usd=480)
    assert classify(characteristics_of(wrong), request).status == "fails"


def test_russian_phone_query_parses_and_filters_generation():
    req = BuyerRequest.parse_free_text("Айфон 15 Про Макс 256")
    assert req.category == "phone" and req.model == "iPhone 15 Pro Max", req.model
    assert req.storage_gb == 256 and req.lang == "ru"
    older = _listing("айфон 12 про сотилади 256", price_usd=300)
    assert classify(characteristics_of(older), req).status == "fails"
    right = _listing("Айфон 15 Про Макс 256 батарея 95%", price_usd=480)
    assert classify(characteristics_of(right), req).status == "matches"


# -- iPhone 17 Pro Max $500 budget gap ---------------------------------

def test_iphone17_gap_no_fake_deal_accessory_excluded():
    listings = [
        _listing("iPhone 17 Pro Max uchun chexol keys", price_uzs=179_000),
        _listing("Razblokirovka iCloud Unlock iPhone 17 Pro Max", price_usd=202),
        _listing("iPhone 17 Pro Max 256 sim karta oqimaydi", price_usd=700),
        _listing("iPhone 17 Pro Max 256GB battery 100% quti bor kafolat",
                 price_usd=1280),
        _listing("iPhone 17 Pro Max 512GB battery 98% holati ideal",
                 price_usd=1350),
        _listing("iPhone 17 Pro Max 256GB battery 99% warranty box included",
                 price_usd=1420),
    ]
    run = _run({"q": "iPhone 17 Pro Max", "budget_usd": "500", "category": "phone"},
               listings)
    cards = run["result"]["cards"]
    assert all("chexol" not in c["title"].lower() for c in cards), cards
    assert all(c["status"] != "best" for c in cards), cards
    assert all(c["agreed_price_uzs"] is None for c in cards), cards
    assert run["result"]["funnel"]["agreed"] == 0
    assert _step(run, "card")["data"]["best"] is None
    gap = run["result"]["budget_gap"]
    assert gap and gap["floor_usd"] == 1280 and gap["gap_usd"] == 780, gap
    assert _step(run, "card")["data"]["budget_gap"] == gap
    assert "Bozor chegarasi $1,280" in _step(run, "card")["detail"]
    assert _step(run, "haggling")["data"]["over_budget_offers"] == 0
    filt = _step(run, "filtering")
    verdicts = {v["title"]: v for v in filt["data"]["verdicts"]}
    assert verdicts["iPhone 17 Pro Max uchun chexol keys"]["verdict"] == "fails"

    results = run["result"]["search"]["results"]
    assert "chexol" not in results[0]["title"].lower()
    floor = web._market_floor(results)
    assert floor == 1280, floor
    payload = {"query": "iPhone 17 Pro Max", "budget_usd": 500, "results": results}
    panel = web._budget_gap_panel(payload, "en")
    assert "$1,280" in panel and "$780" in panel and "$500" in panel, panel

    # The funnel path excludes the accessory from haggling too.
    request = BuyerRequest(category="phone", model="iPhone 17 Pro Max",
                           budget_uzs=500 * RATE)
    result = run_request_funnel(request, sources=_sources(listings))
    accessory_flow = next(f for f in result.flows if "chexol" in f.listing.title.lower())
    assert accessory_flow.outcome == "filter_fail"
    assert result.counts["agreed"] == 0


def test_below_market_bait_phone_never_deals():
    # Live shape (Dec 20): a $390 "iPhone 17 Pro Max" whose text is a
    # broken 14 Pro Max, in a pool of $1,100+ real listings. Haggling
    # it would manufacture a fake deal under a $500 budget.
    listings = [
        _listing("Iphone 17 pro max", price_usd=390,
                 desc="14 pro max yomkost 79 orqa krishkasi singan spichkasi ishlamaydi"),
        _listing("iPhone 17 Pro Max 256GB battery 100% quti bor", price_usd=1150),
        _listing("iPhone 17 Pro Max 256GB battery 99% kafolat", price_usd=1250),
        _listing("iPhone 17 Pro Max 512GB battery 98% ideal", price_usd=1350),
        _listing("iPhone 17 Pro Max 256GB battery 100% warranty", price_usd=1420),
        _listing("iPhone 17 Pro Max 1TB battery 100% quti bor", price_usd=1600),
    ]
    run = _run({"q": "iPhone 17 Pro Max", "budget_usd": "500", "category": "phone"},
               listings)
    assert run["result"]["funnel"]["agreed"] == 0, run["result"]["funnel"]
    assert _step(run, "card")["data"]["best"] is None
    assert _card_by_title(run, "Iphone 17 pro max") is None or \
        _card_by_title(run, "Iphone 17 pro max")["status"] != "best"
    filt = _step(run, "filtering")
    bait = next(v for v in filt["data"]["verdicts"] if v["title"] == "Iphone 17 pro max")
    assert bait["verdict"] == "fails" and "below market" in bait["why"]
    floor = web._market_floor(run["result"]["search"]["results"])
    assert floor and floor > 500, floor
    # The broken back cover / speaker are condition flags, not clean.
    bait_listing = listings[0]
    assert "case" in bait_listing.damage_flags
    assert "speaker" in bait_listing.damage_flags


# -- Rent in Tashkent ----------------------------------------------------

def test_rent_tashkent_filters_shared_and_clarification():
    req = agent_run.build_request(
        {"q": "2 xonali kvartira Toshkent", "budget_usd": "500", "category": "rent"})
    assert req.category == "rent" and req.rooms == 2 and req.city == "Tashkent"

    params = {"q": "2 xonali kvartira Toshkent", "budget_usd": "500",
              "category": "rent", "rooms": "2", "min_area_sqm": "50",
              "district": "Yunusobod", "furnished": "true", "floor": "3"}
    listings = [
        _listing("2 xonali kvartira arenda", price_usd=450,
                 desc="Yunusobod tumani, 65 m2, 3-qavat, mebel bilan, "
                      "kir yuvish mashinasi avtomat",
                 location="Ташкент, Юнусабадский район"),
        _listing("3 xonali kvartira arenda", price_usd=480,
                 desc="Yunusobod, 80 m2, 3-qavat, mebel bilan"),
        _listing("2 xonali kvartira Chilonzor", price_usd=440,
                 desc="Chilonzor, 60 m2, 3-qavat, mebel bilan"),
        _listing("2 xonali kvartira kichik", price_usd=420,
                 desc="Yunusobod, 35 m2, 3-qavat, mebel bilan"),
        _listing("2 xonali kvartira sherik bilan", price_usd=200,
                 desc="Yunusobod, 65 m2, 3-qavat, mebel bilan, sherik bilan yashash"),
        _listing("2 xonali kvartira arenda Toshkent", price_usd=480, desc=""),
    ]
    run = _run(params, listings)
    filt = _step(run, "filtering")
    verdicts = {v["title"]: v for v in filt["data"]["verdicts"]}
    assert verdicts["3 xonali kvartira arenda"]["verdict"] == "fails"
    # Wrong district: the district is part of the search query, so the
    # listing is excluded at relevance; the filter also fails it directly.
    assert _card_by_title(run, "Chilonzor") is None
    req_rent = agent_run.build_request(params)
    wrong_district = listings[2]
    dist_verdict = classify(characteristics_of(wrong_district), req_rent)
    assert dist_verdict.status == "fails" and "district" in dist_verdict.failed_fields
    assert verdicts["2 xonali kvartira kichik"]["verdict"] == "fails"
    assert verdicts["2 xonali kvartira sherik bilan"]["verdict"] == "fails"
    assert verdicts["2 xonali kvartira arenda Toshkent"]["verdict"] == "missing"

    best = _step(run, "card")["data"]["best"]
    assert best and best["title"] == "2 xonali kvartira arenda", best
    chars = best["characteristics"]
    for expected in ("2 xonali", "65 m²", "Yunusobod", "3-qavat", "mebel bilan"):
        assert expected in chars, chars
    assert "avtomat" not in chars, chars  # no car fields leak into rent
    assert _card_by_title(run, "sherik") is None

    # Missing area/district/furnished/floor: questions before any haggle.
    card = _card_by_title(run, "arenda Toshkent")
    assert card and card["status"] == "unconfirmed", card
    for field in ("area_sqm", "district", "furnished", "floor"):
        assert field in card["missing_fields"], card["missing_fields"]
    bot_texts = [t for who, t in card["transcript"] if who == "bot"]
    assert bot_texts and "maydoni" in bot_texts[0].lower() and "tumanda" in bot_texts[0].lower()
    assert not any("bersangiz" in t for t in bot_texts)

    factory = _facts_factory(
        {"arenda Toshkent": "65 m2, Yunusobod, 3-qavat, mebel bilan"})
    run2 = _run(params, listings, seller_factory=factory)
    card2 = _card_by_title(run2, "arenda Toshkent")
    assert card2 and card2["outcome"] == "agreed", card2
    assert card2["agreed_price_uzs"] <= 500 * RATE

    # Live shape (Dec 20): a girls-only shared flat ("3 ta qiz olamiz")
    # with OLX's 579 m² param glitch must not become Best, and the
    # implausible area reads as missing, not as a fact.
    girls = _listing(
        "Qizlarga kvartira. Arenda kvartira. Bezmakler", price_usd=100,
        desc="Qizlarga kvartira. 2 xonali. Srochno 3 ta qiz olamiz (zalga). "
             "Общая площадь: 579; Этаж: 3",
        location="Ташкент, Юнусабадский район")
    chars = characteristics_of(girls)
    assert chars.shared is True
    assert chars.area_sqm is None, chars.area_sqm
    plain_req = agent_run.build_request(
        {"q": "2 xonali kvartira Toshkent", "budget_usd": "500", "category": "rent"})
    assert classify(chars, plain_req).status == "fails"
    run3 = _run({"q": "2 xonali kvartira Toshkent", "budget_usd": "500",
                 "category": "rent"}, [girls] + listings[:1])
    assert _card_by_title(run3, "Qizlarga") is None
    best3 = _step(run3, "card")["data"]["best"]
    assert best3 and "Qizlarga" not in best3["title"]


# -- Samsung -------------------------------------------------------------

def test_samsung_storage_ram_battery_condition():
    req = BuyerRequest.parse_free_text("Samsung Galaxy S24 Ultra 12/512")
    assert req.storage_gb == 512 and req.ram_gb == 12
    assert "Ultra" in req.model

    params = {"q": "Samsung Galaxy S24 Ultra", "budget_usd": "900",
              "category": "phone", "storage_gb": "512", "ram_gb": "12",
              "battery_min_pct": "85"}
    listings = [
        _listing("Samsung Galaxy S24 Ultra 12/512GB battery 96% holati ideal quti bor",
                 price_usd=850),
        _listing("Samsung Galaxy S23 Ultra 12/512GB battery 96%", price_usd=700),
        _listing("Samsung Galaxy S24 Ultra 12/256GB battery 96%", price_usd=780),
        _listing("Samsung Galaxy S24 Ultra 8/512GB battery 96%", price_usd=800),
        _listing("Samsung Galaxy S24 Ultra 512GB sotiladi", price_usd=820),
        _listing("Samsung Galaxy S24 Ultra 12/512GB battery 95% kamera ishlamaydi",
                 price_usd=600),
    ]
    run = _run(params, listings)
    filt = _step(run, "filtering")
    verdicts = {v["title"]: v for v in filt["data"]["verdicts"]}
    assert verdicts["Samsung Galaxy S23 Ultra 12/512GB battery 96%"]["verdict"] == "fails"
    assert verdicts["Samsung Galaxy S24 Ultra 12/256GB battery 96%"]["verdict"] == "fails"
    assert verdicts["Samsung Galaxy S24 Ultra 8/512GB battery 96%"]["verdict"] == "fails"
    assert verdicts["Samsung Galaxy S24 Ultra 512GB sotiladi"]["verdict"] == "missing"

    best = _step(run, "card")["data"]["best"]
    assert best and "battery 96%" in best["title"] and "holati ideal" in best["title"]
    assert "RAM 12 GB" in best["characteristics"], best["characteristics"]
    damaged = _card_by_title(run, "kamera ishlamaydi")
    assert damaged and damaged["status"] == "flagged", damaged

    card = _card_by_title(run, "512GB sotiladi")
    assert card and card["status"] == "unconfirmed", card
    assert "ram_gb" in card["missing_fields"] and "battery_pct" in card["missing_fields"]
    bot_texts = [t for who, t in card["transcript"] if who == "bot"]
    assert bot_texts and "ram" in bot_texts[0].lower() and "batareya" in bot_texts[0].lower()

    factory = _facts_factory({"512GB sotiladi": "RAM 12 GB, batareya 95%"})
    run2 = _run(params, listings, seller_factory=factory)
    card2 = _card_by_title(run2, "512GB sotiladi")
    assert card2 and card2["outcome"] == "agreed", card2


# -- Agent console streaming ---------------------------------------------

def test_agent_console_streaming_counts_and_source_failure():
    listings = [
        _listing("iPhone 15 Pro Max 256GB battery 95% quti bor", price_usd=540),
        _listing("iPhone 15 Pro Max 256GB sotiladi", price_usd=500),
        _listing("iPhone 15 Pro Max uchun chexol", price_uzs=150_000),
    ]

    def boom(query):
        raise RuntimeError("source down")

    def slow(query):
        time.sleep(2)
        return []

    old_timeout = agent_run.SOURCE_TIMEOUT_S
    agent_run.SOURCE_TIMEOUT_S = 0.2
    try:
        run = agent_run.start_run(
            {"q": "iPhone 15 Pro Max", "budget_usd": "500", "category": "phone",
             "battery_min_pct": "85"},
            sources={"olx": lambda q: list(listings), "birbir": boom,
                     "telegram": slow},
            sync=True)
    finally:
        agent_run.SOURCE_TIMEOUT_S = old_timeout
    assert run["status"] == "done", run["error"]

    kinds = [s["kind"] for s in run["steps"]]
    for expected in ("understanding", "searching", "filtering", "asking",
                     "haggling", "card"):
        assert expected in kinds, kinds
    assert kinds.index("understanding") < kinds.index("filtering") \
        < kinds.index("asking") < kinds.index("haggling") < kinds.index("card")

    searching = [s for s in run["steps"] if s["kind"] == "searching"]
    slow_step = next(s for s in searching if s["data"].get("source") == "telegram"
                     and s["data"].get("timed_out"))
    assert "sekin" in slow_step["title"]  # uz step title: source slow
    birbir_step = next(s for s in searching if s["data"].get("source") == "birbir")
    assert birbir_step["data"]["count"] == 0  # honest zero after retries

    filt = _step(run, "filtering")
    assert filt["data"]["seen"] == 3 and filt["data"]["text_match"] == 2
    funnel = run["result"]["funnel"]
    assert funnel == {"seen": 3, "text_match": 2, "confirmed": 1, "agreed": 1}, funnel
    asking = _step(run, "asking")
    assert asking["data"]["questions"] and any(
        "batareya" in q.lower() for q in asking["data"]["questions"])
    hag = _step(run, "haggling")
    assert hag["data"]["over_budget_offers"] == 0
    assert hag["data"]["budget_uzs"] == 500 * RATE
    best = _step(run, "card")["data"]["best"]
    assert best and best["status"] == "best"
    assert best["haggle_label"].startswith("Engine simulation")


def test_live_smoke_optional():
    if os.environ.get("SAVDO_LIVE_SMOKE") != "1":
        print("SKIP live smoke (set SAVDO_LIVE_SMOKE=1 to run)")
        return
    run = agent_run.start_run(
        {"q": "iPhone 15 Pro Max", "budget_usd": "500", "category": "phone"},
        sync=True)
    assert run["status"] == "done", run["error"]
    kinds = [s["kind"] for s in run["steps"]]
    for expected in ("understanding", "searching", "filtering", "card"):
        assert expected in kinds, kinds
    for card in run["result"]["cards"]:
        if card["agreed_price_uzs"]:
            assert card["agreed_price_uzs"] <= 500 * RATE
        assert card["seller_contact"] is None


if __name__ == "__main__":
    fns = [(n, f) for n, f in sorted(globals().items())
           if n.startswith("test_") and callable(f)]
    failed = 0
    for name, fn in fns:
        try:
            fn()
            print(f"PASS {name}")
        except AssertionError as exc:
            failed += 1
            print(f"FAIL {name}: {exc}")
        except Exception as exc:  # surface unexpected errors as failures
            failed += 1
            print(f"FAIL {name}: {type(exc).__name__}: {exc}")
    print(f"\n{len(fns) - failed}/{len(fns)} passed")
    sys.exit(1 if failed else 0)
