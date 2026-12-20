"""Money flow tests (DEMO mode only). Run: python3 tests/test_money.py

Also runs under pytest: pytest tests/test_money.py
"""

import os
import re
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from engine.money import (
    DISPUTE_REASONS,
    commission_quote,
    make_invoice,
    open_dispute,
    pay_invoice_demo,
    refund_eligibility,
    refund_policy,
    resolve_dispute,
    review_dispute,
    savings_proof_card,
)
from search.funnel import commission_uzs

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)


# Lead-gen pivot (Dec 20, 2026): these tests cover the FEE_MODE=on
# demo flow, kept working behind the flag. Fee-off behavior is
# covered in tests/test_leadgen.py.
def setup_module():
    os.environ["FEE_MODE"] = "on"


def teardown_module():
    os.environ.pop("FEE_MODE", None)

DEAL = {
    "item": "Cobalt 2021 avtomat",
    "listing_price": 125_000_000,
    "agreed_price": 112_000_000,
    "mode": "simulated",
    "id": "card123",
}


def _paid_invoice(deal=None, now=NOW):
    invoice = make_invoice(deal or DEAL, now=now)
    receipt = pay_invoice_demo(invoice, now=now)
    return receipt["invoice"], receipt


# -- fee math -----------------------------------------------------------


def test_fee_math_matches_funnel_and_deck_example():
    savings, fee = commission_quote(125_000_000, 112_000_000)
    assert savings == 13_000_000
    assert fee == 1_300_000
    # Same numbers the existing funnel code produces.
    assert (savings, fee) == commission_uzs(125_000_000, 112_000_000)


def test_fee_rounding_to_nearest_1000():
    # 576,000 saved -> 57,600 raw fee -> 58,000 (web pricing example).
    assert commission_quote(6_000_000, 5_424_000).fee == 58_000
    # Exact thousands stay exact.
    assert commission_quote(3_500_000, 3_400_000).fee == 10_000
    # Matches funnel rounding (Python round-half-to-even at 1,000 step).
    for listing, agreed in [(1_000_000, 985_000), (1_000_000, 975_000),
                            (4_600_000, 3_476_800), (9_999_999, 1_234_567)]:
        assert tuple(commission_quote(listing, agreed)) == commission_uzs(listing, agreed)


def test_zero_savings_means_zero_fee():
    for listing, agreed in [(100_000, 100_000), (100_000, 120_000),
                            (None, 50_000), (50_000, None), (0, 0)]:
        savings, fee = commission_quote(listing, agreed)
        assert savings == 0 and fee == 0, (listing, agreed)


def test_quote_supports_tuple_dict_and_attr_access():
    quote = commission_quote(125_000_000, 112_000_000)
    assert quote.savings == 13_000_000 and quote.fee == 1_300_000
    assert quote["fee_uzs"] == 1_300_000 and quote["commission_uzs"] == 1_300_000
    assert quote.to_dict()["demo"] is True


# -- invoice ------------------------------------------------------------


def test_invoice_fields_and_demo_labels_three_languages():
    inv = make_invoice(DEAL, now=NOW)
    assert re.fullmatch(r"SAV-20261220-[0-9A-F]{4}", inv["id"]), inv["id"]
    assert inv["status"] == "demo_unpaid"
    assert inv["demo"] is True
    assert inv["item"] == DEAL["item"] and inv["buyer_item"] == DEAL["item"]
    assert inv["listing_price_uzs"] == 125_000_000
    assert inv["agreed_price_uzs"] == 112_000_000
    assert inv["savings_uzs"] == 13_000_000
    assert inv["fee_uzs"] == 1_300_000
    assert inv["total_due_uzs"] == 1_300_000  # fee only; item price goes to seller
    assert inv["created_ts"] and inv["created_at"] == inv["created_ts"]
    codes = [line["code"] for line in inv["lines"]]
    assert codes == ["listing_price", "agreed_price", "savings", "savdo_fee"]
    for lang in ("uz", "ru", "en"):
        assert "DEMO" in inv["demo_notice"][lang], lang
    assert "No real money moves" in inv["demo_notice"]["en"]


def test_invoice_id_is_deterministic_for_same_deal():
    a = make_invoice(DEAL, now=NOW)
    b = make_invoice(dict(DEAL), now=NOW)
    assert a["id"] == b["id"]


def test_invoice_never_leaks_seller_contact():
    deal = dict(DEAL, seller_contact="+998 90 123 45 67", seller_phone="+998901234567")
    inv = make_invoice(deal, now=NOW)
    blob = repr(inv)
    assert "123 45 67" not in blob and "901234567" not in blob
    assert inv["seller_contact_masked"] == "+998 ** *** ** **"
    for lang in ("uz", "ru", "en"):
        assert "+998 ** *** ** **" in inv["seller_contact_placeholder"][lang]


def test_invoice_accepts_funnel_card_dict_and_string_prices():
    card = {
        "id": "abc", "title": "iPhone 13", "seller_price_uzs": 4_600_000,
        "agreed_price_uzs": 3_476_800, "simulated_haggle": True,
        "haggle_mode": "simulated",
    }
    inv = make_invoice(card, now=NOW)
    assert inv["item"] == "iPhone 13"
    assert inv["mode"] == "simulated"
    assert (inv["savings_uzs"], inv["fee_uzs"]) == commission_uzs(4_600_000, 3_476_800)
    inv2 = make_invoice({"item": "X", "listing_price": "125 000 000 so'm",
                         "agreed_price": "112 000 000"}, now=NOW)
    assert inv2["fee_uzs"] == 1_300_000


def test_invoice_zero_savings_fee_zero():
    inv = make_invoice({"item": "X", "listing_price": 100_000, "agreed_price": 100_000}, now=NOW)
    assert inv["savings_uzs"] == 0 and inv["fee_uzs"] == 0 and inv["fee_due"] is False
    assert inv["status"] == "demo_unpaid"


# -- demo payment ---------------------------------------------------------


def test_receipt_after_demo_pay():
    invoice = make_invoice(DEAL, now=NOW)
    receipt = pay_invoice_demo(invoice, now=NOW)
    assert receipt["status"] == "paid_demo"
    assert receipt["demo"] is True
    assert receipt["invoice_id"] == invoice["id"]
    assert re.fullmatch(r"SAV-R-20261220-[0-9A-F]{4}", receipt["receipt_id"])
    assert receipt["amount_uzs"] == 1_300_000
    assert receipt["timestamp"] and receipt["paid_ts"] == receipt["timestamp"]
    assert receipt["note"]["en"] == "Demo payment. No real money moved."
    assert "Haqiqiy pul o'tkazilmadi" in receipt["note"]["uz"]
    assert "Реальные деньги не переводились" in receipt["note"]["ru"]
    # Updated invoice rides along; the input invoice is not mutated.
    assert receipt["invoice"]["status"] == "paid_demo"
    assert invoice["status"] == "demo_unpaid"


def test_demo_pay_is_idempotent():
    invoice, first = _paid_invoice()
    second = pay_invoice_demo(invoice, now=NOW + timedelta(hours=2))
    assert second["receipt_id"] == first["receipt_id"]
    assert second["status"] == "paid_demo"


def test_demo_pay_zero_fee_invoice():
    inv = make_invoice({"item": "X", "listing_price": 100_000, "agreed_price": 100_000}, now=NOW)
    receipt = pay_invoice_demo(inv, now=NOW)
    assert receipt["status"] == "paid_demo" and receipt["amount_uzs"] == 0
    assert "No real money moved" in receipt["note"]["en"]


# -- proof card -----------------------------------------------------------


def test_proof_card_text_contains_before_after_saved_and_fee():
    card = savings_proof_card(DEAL, now=NOW)
    for lang in ("uz", "ru", "en"):
        text = card["text"][lang]
        assert "125 000 000" in text, lang
        assert "112 000 000" in text, lang
        assert "13 000 000" in text, lang
        assert "1 300 000" in text, lang
        assert "11 700 000" in text, lang  # buyer keeps savings - fee
        assert "DEMO" in text, lang
        assert "Savdo AI" in text, lang
    assert "Negotiated by Savdo AI" in card["text_en"]
    assert card["text_uz"] == card["text"]["uz"]


def test_proof_card_simulated_label_is_honest():
    card = savings_proof_card(DEAL, now=NOW)
    assert card["mode"] == "simulated"
    assert "Simulated negotiation" in card["text_en"]
    assert "not a live haggle" in card["text_en"]
    assert "Simulated negotiation" in card["html"]
    # Default without a mode field is simulated, never claimed live.
    bare = savings_proof_card({"item": "X", "listing_price": 200_000, "agreed_price": 100_000})
    assert bare["mode"] == "simulated"


def test_proof_card_live_label_only_on_explicit_live_mode():
    card = savings_proof_card(dict(DEAL, mode="live"), now=NOW)
    assert card["mode"] == "live"
    assert "Live negotiation" in card["text_en"]
    assert "Simulated negotiation" not in card["text_en"]
    card2 = savings_proof_card(dict(DEAL, mode=None, simulated_haggle=False), now=NOW)
    assert card2["mode"] == "live"


def test_proof_card_html_self_contained_and_escaped():
    card = savings_proof_card(dict(DEAL, item="<script>alert(1)</script>"), now=NOW)
    html_snippet = card["html"]
    assert "DEMO" in html_snippet
    assert "Negotiated by Savdo AI" in html_snippet
    assert "125 000 000" in html_snippet and "13 000 000" in html_snippet
    assert "no real money moved" in html_snippet
    # Self-contained: inline styles only, no external assets.
    assert "style=" in html_snippet
    assert "http://" not in html_snippet and "https://" not in html_snippet
    assert "<link" not in html_snippet and "<script" not in html_snippet
    # Item name is escaped, not injected.
    assert "&lt;script&gt;" in html_snippet


# -- refund policy --------------------------------------------------------


def test_refund_policy_covers_all_rules_three_languages():
    policy = refund_policy()
    assert policy["demo"] is True
    assert policy["dispute_window_days"] == 7
    en = policy["en"]
    assert "No savings means no commission" in en
    assert "seller does not show up" in en and "refunded in full" in en
    assert "buyer changes their mind after the contact unlock" in en
    assert "no refund" in en
    assert "within 7 days" in en
    assert "DEMO" in en and "no real money moves" in en
    for lang in ("uz", "ru"):
        text = policy[lang]
        assert "DEMO" in text, lang
        assert "seller_no_show" in text and "buyer_changed_mind" in text, lang
        assert "7" in text, lang
    assert "7 kun" in policy["uz"]
    assert "7 дней" in policy["ru"]


# -- disputes -------------------------------------------------------------


def test_dispute_refund_eligibility_per_reason_code():
    invoice, _ = _paid_invoice()
    expected = {
        "seller_no_show": True,
        "wrong_item": True,
        "price_not_honored": True,
        "buyer_changed_mind": False,
    }
    assert set(expected) == set(DISPUTE_REASONS)
    for reason, eligible in expected.items():
        result = refund_eligibility(invoice, reason, now=NOW)
        assert result["eligible"] is eligible, reason
        assert result["refund_amount_uzs"] == (1_300_000 if eligible else 0), reason


def test_dispute_open_review_refund_flow():
    invoice, _ = _paid_invoice()
    dispute = open_dispute(invoice, "seller_no_show", now=NOW)
    assert dispute["status"] == "open" and dispute["state"] == "open"
    assert dispute["refund_eligible"] is True
    assert dispute["refund_amount_uzs"] == 1_300_000
    assert dispute["demo"] is True
    assert re.fullmatch(r"SAV-D-20261220-[0-9A-F]{4}", dispute["id"])
    reviewed = review_dispute(dispute, now=NOW + timedelta(hours=1))
    assert reviewed["status"] == "under_review"
    resolved = resolve_dispute(reviewed, now=NOW + timedelta(hours=2))
    assert resolved["status"] == "refunded"
    assert resolved["refund_amount_uzs"] == 1_300_000
    assert resolved["resolved_ts"]
    states = [h["state"] for h in resolved["history"]]
    assert states == ["open", "under_review", "refunded"]


def test_dispute_buyer_changed_mind_is_rejected():
    invoice, _ = _paid_invoice()
    dispute = open_dispute(invoice, "buyer_changed_mind", now=NOW)
    assert dispute["refund_eligible"] is False
    assert dispute["eligibility_reason"] == "buyer_changed_mind_no_refund"
    resolved = resolve_dispute(dispute, now=NOW)
    assert resolved["status"] == "rejected"
    assert resolved["refund_amount_uzs"] == 0


def test_dispute_window_seven_days():
    invoice, _ = _paid_invoice()
    inside = open_dispute(invoice, "seller_no_show", now=NOW + timedelta(days=7))
    assert inside["refund_eligible"] is True and inside["within_window"] is True
    late = open_dispute(invoice, "seller_no_show", now=NOW + timedelta(days=8))
    assert late["refund_eligible"] is False
    assert late["eligibility_reason"] == "dispute_window_expired"
    assert resolve_dispute(late, now=NOW + timedelta(days=8))["status"] == "rejected"


def test_dispute_unpaid_invoice_has_nothing_to_refund():
    invoice = make_invoice(DEAL, now=NOW)  # demo_unpaid
    dispute = open_dispute(invoice, "seller_no_show", now=NOW)
    assert dispute["refund_eligible"] is False
    assert dispute["eligibility_reason"] == "fee_not_paid_yet"
    assert resolve_dispute(dispute, now=NOW)["status"] == "rejected"


def test_dispute_terminal_states_cannot_transition():
    invoice, _ = _paid_invoice()
    resolved = resolve_dispute(open_dispute(invoice, "wrong_item", now=NOW), now=NOW)
    assert resolved["status"] == "refunded"
    for action in (review_dispute, resolve_dispute):
        try:
            action(resolved, now=NOW)
        except ValueError:
            pass
        else:
            raise AssertionError(f"{action.__name__} accepted a terminal dispute")


def test_dispute_unknown_reason_raises():
    invoice, _ = _paid_invoice()
    try:
        open_dispute(invoice, "just_because", now=NOW)
    except ValueError as exc:
        assert "seller_no_show" in str(exc)
    else:
        raise AssertionError("unknown reason code was accepted")


def test_every_money_artifact_says_demo():
    invoice, receipt = _paid_invoice()
    card = savings_proof_card(DEAL, now=NOW)
    dispute = open_dispute(invoice, "price_not_honored", now=NOW)
    policy = refund_policy()
    for artifact in (invoice, receipt, card, dispute, policy):
        assert artifact["demo"] is True
    assert "DEMO" in invoice["demo_notice"]["en"]
    assert "Demo payment. No real money moved." == receipt["note"]["en"]
    assert "DEMO" in card["html"] and "DEMO" in card["text_en"]
    assert "DEMO" in dispute["demo_notice"]["en"]
    assert "DEMO" in policy["en"]


if __name__ == "__main__":
    setup_module()
    tests = [(name, fn) for name, fn in sorted(globals().items()) if name.startswith("test_")]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"PASS {name}")
        except AssertionError as exc:
            failed += 1
            print(f"FAIL {name}: {exc}")
        except Exception as exc:  # noqa: BLE001 - direct-run reporting
            failed += 1
            print(f"ERROR {name}: {type(exc).__name__}: {exc}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
