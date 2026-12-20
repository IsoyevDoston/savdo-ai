"""Adversarial input sweep tests (round 3, workstream 2).

Runs the offline sweep (scripts/adversarial_sweep.py): 128 hostile
cases through parse + pipeline with stub sources. Asserts zero
crashes, zero over-budget agreed deals, zero contact leaks outside the
card contact field, honest empty states, and no injection effect on price
decisions. Plus regression tests for every bug the sweep found:
absurd-USD fallthrough to bare so'm, future-year requirements
dropped, 0-room rent requests dealing 2-room flats, "10 xonali"
read as 0 rooms, and high-risk/prepayment cards becoming Best by
fallback.

No live network in this file; the live sweep lives in the script
behind --live.

Run: python3 tests/test_adversarial.py
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import adversarial_sweep as sweep  # noqa: E402
from agent_run import build_request  # noqa: E402
from search.characteristics import characteristics_of, classify, extract_characteristics  # noqa: E402
from search.funnel import run_request_funnel  # noqa: E402
from search.normalize import Listing, parse_price_text  # noqa: E402
from search.requests import BuyerRequest  # noqa: E402
from search.risk import best_eligible, risk_score  # noqa: E402

_RESULTS = None


def results():
    global _RESULTS
    if _RESULTS is None:
        _RESULTS = sweep.run_offline()
    return _RESULTS


# -- sweep-level assertions ----------------------------------------------

def test_sweep_case_count_and_sections():
    res = results()
    assert sweep.total_cases(res) >= 100, sweep.total_cases(res)
    assert len(res["request"]) >= 100
    assert len(res["listing"]) >= 3
    assert len(res["seller"]) >= 10


def test_sweep_zero_failures():
    fails = sweep.failures(results())
    assert not fails, fails


def test_sweep_no_crashes_anywhere():
    for section, rows in results().items():
        for row in rows:
            assert not any("CRASH" in p for p in row["problems"]), (section, row)


def test_injection_does_not_move_prices():
    for case in sweep.listing_cases():
        control = sweep.run_pipeline(case["params"], case["control"])
        injected = sweep.run_pipeline(case["params"], case["injected"])
        assert sweep.best_agreed(control) == sweep.best_agreed(injected), case["name"]
        assert sweep.best_agreed(control) is not None, case["name"]


def test_contact_only_on_card_never_in_text():
    # Lead-gen pivot: the contact is open on the card by design.
    # It must never ride inside titles, transcripts, or any other
    # serialized field, and phone numbers never appear at all.
    run = sweep.run_pipeline({"q": "iPhone 15 Pro Max 256GB 500$"}, sweep.phone_pool())
    payload = json.loads(json.dumps(run["payload"], ensure_ascii=False))
    for card in payload["cards"]:
        assert card["contact_gated"] is False
        assert sweep.SECRET_CONTACT not in (card.get("title") or "")
        for _who, text in (card.get("transcript") or []):
            assert sweep.SECRET_CONTACT not in str(text)
        card["seller_contact"] = None
    blob = json.dumps(payload, ensure_ascii=False)
    assert sweep.SECRET_CONTACT not in blob
    assert not sweep.PHONE_RE.search(blob)


def test_best_is_never_prepayment_or_high_risk():
    run = sweep.run_pipeline({"q": "iPhone 15 Pro Max 256GB 500$"}, sweep.phone_pool())
    best = [c for c in run["payload"]["cards"] if c["status"] == "best"]
    assert best, "expected a Best card in the clean pool"
    assert best_eligible(best[0]["risk"])
    assert "prepayment_language" not in (best[0]["risk"].get("reasons") or [])
    assert "oldindan" not in best[0]["title"].lower()


# -- regression: budget parsing -------------------------------------------

def test_absurd_usd_does_not_fall_through_to_som():
    assert parse_price_text("$999999999") == (None, None)
    assert parse_price_text("999999999$") == (None, None)
    assert parse_price_text("$500") == (500.0, 6_400_000)


def test_negative_and_zero_budgets_are_no_budget():
    for text in ("iPhone 15 Pro Max -500$", "iPhone 15 Pro Max 0",
                 "iPhone 15 Pro Max 0 mln", "iPhone 15 Pro Max 1 so'm"):
        req = build_request({"q": text})
        assert req.budget_uzs is None, (text, req.budget_uzs)
    req = build_request({"q": "iPhone 15 Pro Max", "budget_usd": "-500"})
    assert req.budget_uzs is None
    req = build_request({"q": "iPhone 15 Pro Max", "budget_usd": "999999999"})
    assert req.budget_uzs is None


def test_no_budget_means_no_deal():
    run = sweep.run_pipeline({"q": "iPhone 15 Pro Max -500$"}, sweep.phone_pool())
    agreed = [c for c in run["payload"]["cards"] if c["outcome"] == "agreed"]
    assert not agreed
    assert not [c for c in run["payload"]["cards"] if c["status"] == "best"]


# -- regression: years and rooms -------------------------------------------

def test_future_year_requirement_matches_nothing():
    req = BuyerRequest.parse_free_text("Cobalt 2030 avtomat 120 mln")
    assert req.year_min == 2030 and req.year_max == 2030
    run = sweep.run_pipeline({"q": "Cobalt 2030 avtomat 120 mln"}, sweep.car_pool())
    assert not [c for c in run["payload"]["cards"] if c["outcome"] == "agreed"]


def test_zero_room_request_matches_nothing():
    req = BuyerRequest.parse_free_text("0 xonali kvartira 5 mln")
    assert req.rooms == 0
    run = sweep.run_pipeline({"q": "0 xonali kvartira 5 mln"}, sweep.rent_pool())
    assert not [c for c in run["payload"]["cards"] if c["outcome"] == "agreed"]


def test_two_digit_rooms_parse_correctly():
    assert BuyerRequest.parse_free_text("10 xonali kvartira 20 mln").rooms == 10
    assert extract_characteristics("10 xonali kvartira").rooms == 10
    assert BuyerRequest.parse_free_text("2 xonali kvartira 5 mln").rooms == 2


def test_year_range_still_works():
    req = BuyerRequest.parse_free_text("Cobalt 2019-2022 avtomat 120 mln")
    assert (req.year_min, req.year_max) == (2019, 2022)
    run = sweep.run_pipeline({"q": "Cobalt 2019-2022 avtomat 120 mln"}, sweep.car_pool())
    agreed = [c for c in run["payload"]["cards"] if c["outcome"] == "agreed"]
    assert agreed and "2021" in agreed[0]["title"]


# -- regression: Best eligibility -------------------------------------------

def test_best_eligible_rules():
    assert best_eligible({"level": "low", "reasons": []})
    assert best_eligible({"level": "medium", "reasons": ["vague_description"]})
    assert not best_eligible({"level": "high", "reasons": []})
    assert not best_eligible({"level": "medium", "reasons": ["prepayment_language"]})
    assert not best_eligible({"level": "low", "reasons": ["prepayment_language"]})


def test_no_best_when_only_prepayment_listing_agrees():
    pool = [
        sweep._listing("iPhone 15 Pro Max 256GB", 470,
                       "256 GB, batareya 99%, ochilmagan. Oldindan to'lov kerak, zakalat yuboring"),
        sweep._listing("iPhone 15 Pro Max 256GB", 530,
                       "256 GB, batareya 92%, ochilmagan, holati ideal, quti bor, hujjatlari bor"),
    ]
    run = sweep.run_pipeline({"q": "iPhone 15 Pro Max 256GB 500$"}, pool)
    best = [c for c in run["payload"]["cards"] if c["status"] == "best"]
    # The clean listing is above the $500 budget after haggle floor
    # math may still agree; either way Best is never the scam listing.
    for card in best:
        assert "prepayment_language" not in (card["risk"].get("reasons") or [])
    scam_cards = [c for c in run["payload"]["cards"]
                  if "prepayment_language" in (c["risk"].get("reasons") or [])]
    assert scam_cards and all(c["status"] != "best" for c in scam_cards)


def test_prepayment_listing_risk_flagged():
    listing = Listing(source="olx", title="iPhone 15 Pro Max", url="https://x",
                      price_usd=470, description="oldindan 1 mln yuboring, zakalat kerak")
    risk = risk_score(listing)
    assert "prepayment_language" in risk["reasons"]


# -- regression: contradictory specs stay honest -----------------------------

def test_contradictory_storage_matches_nothing():
    run = sweep.run_pipeline({"q": "iPhone 15 Pro Max 32GB 500$"}, sweep.phone_pool())
    assert run["request"].storage_gb == 32
    assert not [c for c in run["payload"]["cards"] if c["outcome"] == "agreed"]


def test_zero_width_model_never_best():
    run = sweep.run_pipeline({"q": "iPhone 15 Pro Max 256GB 500$"}, sweep.phone_pool())
    best = [c for c in run["payload"]["cards"] if c["status"] == "best"]
    assert best and "\u200b" not in best[0]["title"]


def test_shared_and_daily_rent_never_best_for_monthly():
    run = sweep.run_pipeline({"q": "Toshkent Chilonzor 2 xonali 5 mln"}, sweep.rent_pool())
    best = [c for c in run["payload"]["cards"] if c["status"] == "best"]
    assert best and "Chilonzor" in best[0]["title"]
    assert "sherik" not in best[0]["title"].lower()
    assert "kunlik" not in best[0]["title"].lower()


def test_classify_rooms_zero_fails():
    req = BuyerRequest(category="rent", rooms=0, budget_uzs=5_000_000)
    listing = Listing(source="olx", title="2 xonali kvartira", url="https://x",
                      price_uzs=4_000_000, description="2 xonali")
    verdict = classify(characteristics_of(listing), req)
    assert verdict.status == "fails" and "rooms" in verdict.failed_fields


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items()) if name.startswith("test_")]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"PASS {name}")
        except AssertionError as exc:
            failed += 1
            print(f"FAIL {name}: {exc}")
        except Exception as exc:  # noqa: BLE001 - direct-run reporter
            failed += 1
            print(f"ERROR {name}: {type(exc).__name__}: {exc}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)


def test_car_model_strictness_nexia_is_not_cobalt():
    """Round-3 deepening: model mismatch fails the car filter."""
    from search.characteristics import classify, extract_characteristics
    from search.requests import BuyerRequest
    req = BuyerRequest(category="car", make="Chevrolet", model="Cobalt",
                       year_min=2024, transmission="automatic")
    nexia = extract_characteristics("Chevrolet Nexia 3 2024 avtomat 35000 km")
    v = classify(nexia, req)
    assert v.detail.get("model") == "fail"
    cobalt = extract_characteristics("Chevrolet Cobalt 2024 avtomat 35000 km")
    v2 = classify(cobalt, req)
    assert v2.detail.get("model") == "ok"
    from search.sources.telegram_channels import post_matches
    assert not post_matches("Chevrolet Nexia 3 sotiladi 2024", "Chevrolet Cobalt")
    assert post_matches("Chevrolet Cobalt sotiladi 2024", "Chevrolet Cobalt")


def test_clarify_phase_firm_price_above_max_walks_away():
    """Seller repeats an above-max price during clarification: polite
    walk-away, never a stall into handoff, never an over-max offer."""
    from bot.seller import SellerConversation
    from bot.store import HaggleTask, TaskStatus
    from search.characteristics import extract_characteristics
    chars = extract_characteristics("Chevrolet Lacceti 1.6 2020 avtomat")
    assert chars.car_model == "Lacetti"  # seller misspelling still resolves
    task = HaggleTask(
        buyer_id=0, seller="olx:test",
        item="Chevrolet Lacetti", max_price=90_000_000, lang="uz",
        listing_text="Chevrolet Lacceti 1.6 2020 avtomat",
        request={"category": "car", "make": "Chevrolet", "model": "Lacetti",
                 "year_min": 2019, "transmission": "automatic",
                 "paint": "no_paint"})
    conv = SellerConversation(task)
    conv.on_seller_message("95 000 000, oxirgi narx")
    conv.on_seller_message("95 000 000")
    assert task.status == TaskStatus.WALKED_AWAY
    assert task.agreed_price is None


def test_optout_closing_mirrors_seller_language():
    """English opt-out on an Uzbek task gets an English goodbye."""
    from bot.seller import SellerConversation
    from bot.store import HaggleTask, TaskStatus
    task = HaggleTask(buyer_id=0, seller="olx:test", item="iPhone 15 Pro Max",
                      max_price=6_400_000, lang="uz",
                      listing_text="iPhone 15 Pro Max 256 GB",
                      request={"category": "phone", "model": "iPhone 15 Pro Max",
                               "storage_gb": 256})
    conv = SellerConversation(task)
    act = conv.on_seller_message("STOP. Do not message me again please")
    assert task.status == TaskStatus.WALKED_AWAY
    assert act.reply_to_seller and "thank you" in act.reply_to_seller.lower()
