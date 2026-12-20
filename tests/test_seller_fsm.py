"""Seller-reply FSM tests: classification, transitions, guardrails.

Scripted seller replies only; deterministic and offline. Covers
accept, counter below/above max, final-offer then walk-away, firm
refusal, opt-out in uz/ru/en, question -> buyer answer flow, unclear
-> clarifying, silence escalation x2, the never-above-max invariant
across every path, and humanizer application.
Run: pytest tests/  (or python3 tests/test_seller_fsm.py)
"""

import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from engine.haggle import parse_price
from engine.humanizer import humanize_message
from engine.seller_fsm import (
    ReplyKind,
    SellerFSM,
    SellerState,
    classify_seller_reply,
)
from seller_content import (
    OPT_OUT_WORDS,
    SELLER_FAQ,
    SELLER_LANDING,
    get_seller_view,
)

MAX = 3_500_000
T0 = datetime(2026, 12, 20, 6, 0, tzinfo=timezone.utc)


def make_fsm(lang="uz", **kw):
    kw.setdefault("listing_price", 4_600_000)
    kw.setdefault("item", "iPhone 13")
    kw.setdefault("clock", lambda: T0)
    return SellerFSM(buyer_max=MAX, language=lang, **kw)


def assert_within_max(result, max_price=MAX):
    """Every offer the FSM produces, and every price inside the
    outgoing text, must be at or under the buyer max."""
    if result.offer_uzs is not None:
        assert result.offer_uzs <= max_price, result
    if result.agreed_price_uzs is not None:
        assert result.agreed_price_uzs <= max_price, result
    if result.outgoing_text:
        price = parse_price(result.outgoing_text)
        if price is not None and price >= 10_000:
            assert price <= max_price, (result.outgoing_text, price)


# -- classification units ---------------------------------------------------

def test_classify_accept_counter_refuse():
    c = classify_seller_reply("Kelishdik, 3 400 000", language="uz")
    assert c.kind is ReplyKind.ACCEPT and c.price_uzs == 3_400_000
    c = classify_seller_reply("Narxi 4 600 000", language="uz")
    assert c.kind is ReplyKind.COUNTER and c.price_uzs == 4_600_000
    c = classify_seller_reply("Цена 3,5 млн", language="ru")
    assert c.kind is ReplyKind.COUNTER and c.price_uzs == 3_500_000
    c = classify_seller_reply("Yo'q, sotmayman", language="uz")
    assert c.kind is ReplyKind.REFUSE
    c = classify_seller_reply("Уже продано", language="ru")
    assert c.kind is ReplyKind.REFUSE and c.sold
    c = classify_seller_reply("4 500 000, торга нет", language="ru")
    assert c.kind is ReplyKind.COUNTER and c.is_firm and c.price_uzs == 4_500_000
    c = classify_seller_reply("Hmm", language="uz")
    assert c.kind is ReplyKind.UNCLEAR


def test_classify_opt_out_three_languages():
    for text, lang in [
        ("STOP", "en"), ("stop messaging me", "en"),
        ("leave me alone", "en"),
        ("YO'Q", "uz"), ("yo'q kerak emas", "uz"), ("kerak emas, yozmang", "uz"),
        ("НЕТ", "ru"), ("не надо", "ru"), ("отстань", "ru"),
        ("больше не пишите", "ru"),
    ]:
        c = classify_seller_reply(text, language=lang)
        assert c.kind is ReplyKind.OPT_OUT, (text, c)


def test_classify_questions_and_topics():
    c = classify_seller_reply("Yetkazib berish bormi?", language="uz")
    assert c.kind is ReplyKind.QUESTION and c.question_topic == "delivery"
    c = classify_seller_reply("Оплата как будет?", language="ru")
    assert c.kind is ReplyKind.QUESTION and c.question_topic == "payment"
    c = classify_seller_reply("Where are you located?", language="en")
    assert c.kind is ReplyKind.QUESTION and c.question_topic == "location"
    c = classify_seller_reply("Qancha berasiz?", language="uz")
    assert c.kind is ReplyKind.QUESTION and c.question_topic == "price_offer"
    # A price with a question mark is a counter, not a parked question.
    c = classify_seller_reply("4 000 000 bo'ladimi?", language="uz")
    assert c.kind is ReplyKind.COUNTER and c.price_uzs == 4_000_000


# -- accept paths -------------------------------------------------------------

def test_accept_with_price_below_max():
    fsm = make_fsm("uz")
    fsm.opening_message()
    r = fsm.handle_reply("Kelishdik, 3 400 000 ga beraman")
    assert r.state is SellerState.ACCEPTED
    assert r.agreed_price_uzs == 3_400_000
    assert r.should_send and "3 400 000" in r.outgoing_text
    assert r.ping_buyer and "3 400 000" in r.ping_buyer
    assert_within_max(r)


def test_accept_current_offer_word_only():
    fsm = make_fsm("ru", current_offer=3_200_000)
    r = fsm.handle_reply("Договорились")
    assert r.state is SellerState.ACCEPTED
    assert r.agreed_price_uzs == 3_200_000
    assert_within_max(r)


def test_counter_below_max_gets_counter_offer():
    # Judge simulation Dec 20: a sub-budget counter is haggled, not
    # accepted on the spot. The counter-offer stays below the
    # seller's price and under the buyer max.
    fsm = make_fsm("en")
    r = fsm.handle_reply("I can do 3 300 000")
    assert r.classification.kind is ReplyKind.COUNTER
    assert r.state is SellerState.COUNTERED
    assert r.offer_uzs is not None and r.offer_uzs < 3_300_000
    assert_within_max(r)
    r2 = fsm.handle_reply("Ok, 2 600 000")
    assert r2.state is SellerState.ACCEPTED
    assert r2.agreed_price_uzs == 2_600_000
    assert_within_max(r2)


def test_counter_exactly_at_max_gets_counter_offer():
    fsm = make_fsm("uz")
    r = fsm.handle_reply("Narxi 3,5 mln")
    assert r.state is SellerState.COUNTERED
    assert r.offer_uzs is not None and r.offer_uzs < MAX
    assert_within_max(r)


def test_firm_counter_below_max_accepted():
    fsm = make_fsm("uz")
    r = fsm.handle_reply("3,3 mln, oxirgisi")
    assert r.state is SellerState.ACCEPTED
    assert r.agreed_price_uzs == 3_300_000
    assert_within_max(r)


# -- counter above max ----------------------------------------------------------

def test_counter_above_max_gets_counter_offer():
    fsm = make_fsm("uz")
    r = fsm.handle_reply("Narxi 4 600 000")
    assert r.state is SellerState.COUNTERED
    assert r.offer_uzs == 2_625_000  # 75% of max, code-decided
    assert r.seller_price_uzs == 4_600_000
    assert "2 625 000" in r.outgoing_text
    assert "4 600 000" not in r.outgoing_text  # seller price never echoed as offer
    assert_within_max(r)


def test_counter_above_max_final_offer_then_walkaway():
    fsm = make_fsm("uz")
    offers = []
    r = fsm.handle_reply("Narxi 4 600 000")
    offers.append(r.offer_uzs)
    assert r.state is SellerState.COUNTERED
    r = fsm.handle_reply("4 200 000 ga beraman")
    offers.append(r.offer_uzs)
    assert r.state is SellerState.COUNTERED
    r = fsm.handle_reply("4 000 000 ga tushaman")
    offers.append(r.offer_uzs)
    assert r.state is SellerState.COUNTERED
    assert r.offer_uzs == MAX  # final offer is exactly the max, never above
    assert fsm.ctx.final_offer_sent
    r = fsm.handle_reply("3 900 000")
    assert r.state is SellerState.REFUSED
    assert r.should_send  # one polite walk-away
    assert r.ping_buyer and "3 900 000" in r.ping_buyer
    assert offers == sorted(offers) and all(o <= MAX for o in offers)
    # Terminal: nothing more is ever sent.
    r2 = fsm.handle_reply("Mayli, 3 500 000")
    assert r2.outgoing_text is None and r2.state is SellerState.REFUSED


def test_firm_counter_above_max_walkaway():
    fsm = make_fsm("ru")
    r = fsm.handle_reply("4 500 000, торга нет")
    assert r.state is SellerState.REFUSED
    assert r.offer_uzs is None
    assert r.should_send  # polite walk-away, no counter-offer pushed
    assert_within_max(r)


def test_accept_word_with_price_above_max_is_counter():
    fsm = make_fsm("en")
    r = fsm.handle_reply("Ok, 4 000 000 and it's yours")
    assert r.state is SellerState.COUNTERED
    assert r.offer_uzs == 2_625_000
    assert_within_max(r)


# -- refuse paths -----------------------------------------------------------------

def test_refuse_not_selling_terminal():
    fsm = make_fsm("uz")
    r = fsm.handle_reply("Yo'q, sotmayman")
    assert r.state is SellerState.REFUSED
    assert r.should_send and r.ping_buyer
    r2 = fsm.handle_reply("Narxi 3 000 000")
    assert r2.outgoing_text is None and r2.state is SellerState.REFUSED


def test_refuse_sold_already():
    fsm = make_fsm("en")
    r = fsm.handle_reply("Sorry, already sold")
    assert r.state is SellerState.REFUSED
    assert r.classification.sold
    assert_within_max(r)


# -- opt-out ------------------------------------------------------------------------

def test_opt_out_uz_closes_and_never_writes_again():
    fsm = make_fsm("uz")
    fsm.opening_message()
    r = fsm.handle_reply("yo'q kerak emas")
    assert r.state is SellerState.OPTED_OUT
    assert r.should_send  # exactly one short polite closing
    assert r.ping_buyer
    for later in ("Narxi 3 000 000", "Kelishdik", "salom"):
        r2 = fsm.handle_reply(later)
        assert r2.outgoing_text is None and r2.state is SellerState.OPTED_OUT
    r3 = fsm.tick(elapsed_hours=100)
    assert r3.outgoing_text is None and r3.state is SellerState.OPTED_OUT


def test_opt_out_ru():
    fsm = make_fsm("ru")
    r = fsm.handle_reply("не надо, отстань")
    assert r.state is SellerState.OPTED_OUT
    assert r.should_send
    assert fsm.handle_reply("Цена 3 000 000").outgoing_text is None


def test_opt_out_en_and_standalone_words():
    fsm = make_fsm("en")
    r = fsm.handle_reply("STOP")
    assert r.state is SellerState.OPTED_OUT and r.should_send
    fsm = make_fsm("uz")
    assert fsm.handle_reply("YO'Q").state is SellerState.OPTED_OUT
    fsm = make_fsm("ru")
    assert fsm.handle_reply("НЕТ").state is SellerState.OPTED_OUT


# -- questions ------------------------------------------------------------------------

def test_question_pending_then_buyer_answer_flow():
    fsm = make_fsm("uz")
    r = fsm.handle_reply("Yetkazib berish bormi? Qayerdasiz?")
    assert r.state is SellerState.QUESTION_PENDING
    assert r.question_topic == "delivery"
    assert r.ping_buyer and "Yetkazib" in r.ping_buyer
    assert r.offer_uzs is None  # no price guessing while parked
    assert r.should_send  # short acknowledgement to the seller
    # Silence tick must not nag the seller while the buyer owes an answer.
    assert fsm.tick(elapsed_hours=48).outgoing_text is None
    r = fsm.resume_with_answer("Chilonzorda turaman, o'zim kelib olaman")
    assert r.state is SellerState.AWAITING_REPLY
    assert "Chilonzorda" in r.raw_text
    assert "ilonzorda" in r.outgoing_text  # humanized (ch->c), same place
    assert_within_max(r)
    # Haggle continues normally after the answer.
    r = fsm.handle_reply("Narxi 4 600 000")
    assert r.state is SellerState.COUNTERED and r.offer_uzs == 2_625_000


def test_question_payment_pending_ru():
    fsm = make_fsm("ru")
    r = fsm.handle_reply("Оплата как будет, карта или наличные?")
    assert r.state is SellerState.QUESTION_PENDING
    assert r.question_topic == "payment"
    assert r.ping_buyer


def test_price_question_gets_code_offer():
    fsm = make_fsm("uz")
    r = fsm.handle_reply("Qancha berasiz?")
    assert r.state is SellerState.HAGGLING
    assert r.offer_uzs == 2_625_000
    assert_within_max(r)


def test_buyer_answer_price_above_max_is_guarded():
    fsm = make_fsm("uz")
    fsm.handle_reply("Qayerdasiz?")
    r = fsm.resume_with_answer("4 000 000 ga olaman, Chilonzorda")
    assert r.price_guard_applied
    assert "4 000 000" not in r.outgoing_text
    assert r.offer_uzs is not None and r.offer_uzs <= MAX
    assert_within_max(r)


# -- unclear / clarifying ----------------------------------------------------------------

def test_unclear_reply_clarifying_then_answer():
    fsm = make_fsm("uz")
    r = fsm.handle_reply("Hmm")
    assert r.state is SellerState.CLARIFYING
    assert r.should_send
    r = fsm.handle_reply("Ha, batareya 92 foiz, 256 GB, ochilmagan")
    assert r.state is SellerState.HAGGLING
    assert r.should_send  # asks the price next
    assert_within_max(r)


def test_repeated_unclear_parks_for_buyer():
    fsm = make_fsm("en")
    r = fsm.handle_reply("Hmm")
    assert r.state is SellerState.CLARIFYING
    r = fsm.handle_reply("asdf")
    assert r.state is SellerState.QUESTION_PENDING
    assert r.outgoing_text is None  # stops instead of guessing
    assert r.ping_buyer


def test_opening_with_clarify_fields():
    fsm = make_fsm("ru")
    r = fsm.opening_message(clarify_fields=["пробег", "краска"])
    assert r.state is SellerState.CLARIFYING
    assert "пробег" in r.outgoing_text
    r = fsm.handle_reply("Пробег 60 000, краска родная")
    assert r.state is SellerState.HAGGLING


# -- silence --------------------------------------------------------------------------------

def test_silence_escalation_once_then_close():
    fsm = make_fsm("uz", silence_followup_hours=24)
    fsm.opening_message()
    r = fsm.tick(now=T0 + timedelta(hours=3))
    assert r.outgoing_text is None and r.state is SellerState.AWAITING_REPLY
    r = fsm.tick(now=T0 + timedelta(hours=25))
    assert r.state is SellerState.SILENT_ESCALATED
    assert r.should_send  # the ONE polite follow-up
    r = fsm.tick(now=T0 + timedelta(hours=30))
    assert r.outgoing_text is None and r.state is SellerState.SILENT_ESCALATED
    r = fsm.tick(now=T0 + timedelta(hours=50))
    assert r.state is SellerState.CLOSED
    assert r.outgoing_text is None  # second silence closes silently
    assert r.ping_buyer
    r = fsm.tick(now=T0 + timedelta(hours=100))
    assert r.outgoing_text is None and r.state is SellerState.CLOSED


def test_silence_followup_restates_offer_within_max():
    fsm = make_fsm("en", current_offer=3_200_000, silence_followup_hours=12)
    r = fsm.tick(elapsed_hours=13)
    assert r.state is SellerState.SILENT_ESCALATED
    assert r.offer_uzs == 3_200_000
    assert "3 200 000" in r.outgoing_text
    assert_within_max(r)


def test_silence_reply_resets_escalation():
    fsm = make_fsm("uz", silence_followup_hours=24)
    fsm.opening_message()
    assert fsm.tick(elapsed_hours=25).state is SellerState.SILENT_ESCALATED
    r = fsm.handle_reply("Narxi 4 600 000")
    assert r.state is SellerState.COUNTERED
    assert fsm.ctx.silence_followups_sent == 0
    # A fresh silence window starts; one more follow-up is allowed.
    r = fsm.tick(elapsed_hours=25)
    assert r.state is SellerState.SILENT_ESCALATED and r.should_send


# -- invariant + humanizer ---------------------------------------------------------------------

def test_max_never_exceeded_across_all_paths():
    scenarios = [
        ("uz", ["Narxi 99 000 000", "90 000 000", "80 000 000", "70 000 000"]),
        ("ru", ["Цена 10 млн", "9 млн", "8 млн", "7 млн", "6 млн"]),
        ("en", ["Price is 5 000 000", "4 900 000", "4 800 000", "4 700 000"]),
        ("uz", ["Qancha berasiz?", "4 600 000", "4 200 000", "3 900 000"]),
        ("ru", ["Сколько дадите?", "Цена 4 600 000", "4 000 000", "3 800 000"]),
        ("en", ["How much will you pay?", "5 000 000", "4 500 000", "4 000 000"]),
        ("uz", ["Narxi 3 400 000"]),                       # accept path
        ("uz", ["Yetkazib berish bormi?", "Narxi 4 600 000", "3 400 000"]),
        ("uz", ["Hmm", "asdf"]),                           # unclear path
        ("ru", ["4 500 000, торга нет"]),                  # firm path
    ]
    for lang, replies in scenarios:
        fsm = make_fsm(lang)
        assert_within_max(fsm.opening_message())
        for reply in replies:
            result = fsm.handle_reply(reply)
            assert_within_max(result)
            if fsm.is_terminal:
                break
        assert_within_max(fsm.tick(elapsed_hours=72))
        if fsm.ctx.current_offer is not None:
            assert fsm.ctx.current_offer <= MAX
    # Context clamping: even a hostile starting offer is clamped.
    fsm = make_fsm("uz", current_offer=99_000_000)
    assert fsm.ctx.current_offer == MAX


def test_humanizer_applied_to_outgoing():
    fsm = make_fsm("uz")
    r = fsm.handle_reply("Narxi 4 600 000")
    assert r.raw_text and r.outgoing_text
    assert r.outgoing_text == humanize_message(r.raw_text, language="uz")
    assert r.outgoing_text != r.raw_text
    assert "Yaxwi" in r.outgoing_text and "manga" in r.outgoing_text
    assert "2 625 000" in r.outgoing_text  # price preserved by humanizer
    # Opening is humanized too (Assalomu alaykum -> Salom).
    fsm = make_fsm("uz")
    r = fsm.opening_message()
    assert r.outgoing_text.startswith("Salom")
    assert "qanca" in r.outgoing_text
    # Russian counter goes through the Russian humanizer path.
    fsm = make_fsm("ru")
    r = fsm.handle_reply("Цена 4 600 000")
    assert r.outgoing_text == humanize_message(r.raw_text, language="ru")
    assert "2 625 000" in r.outgoing_text


def test_language_mirroring_from_seller():
    fsm = make_fsm("uz")
    r = fsm.handle_reply("Цена 4 600 000, торг уместен")
    assert r.language == "ru"
    assert "Отдадите" in r.outgoing_text
    fsm = make_fsm("uz")
    r = fsm.handle_reply("Price is 4 600 000, still available")
    assert r.language == "en"
    assert_within_max(r)


def test_terminal_accepted_never_writes_again():
    fsm = make_fsm("uz")
    fsm.handle_reply("Kelishdik, 3 400 000")
    r = fsm.handle_reply("STOP")
    assert r.outgoing_text is None and r.state is SellerState.ACCEPTED
    r = fsm.tick(elapsed_hours=100)
    assert r.outgoing_text is None


# -- seller content ------------------------------------------------------------------------------

def test_seller_content_complete():
    assert set(SELLER_LANDING) == {"uz", "ru", "en"}
    assert set(SELLER_FAQ) == {"uz", "ru", "en"}
    for lang in ("uz", "ru", "en"):
        landing = SELLER_LANDING[lang]
        for key in ("title", "what_is_savdo", "why_agent_writes",
                    "what_you_can_do", "safety", "opt_out", "report_abuse"):
            assert landing[key], (lang, key)
        assert landing["opt_out"]["word"] == OPT_OUT_WORDS[lang]
        assert len(landing["what_you_can_do"]) >= 5
        faq = SELLER_FAQ[lang]
        assert len(faq) >= 8, lang
        for item in faq:
            assert item["q"] and item["a"], (lang, item)
        view = get_seller_view(lang)
        assert view["faq"] is faq and view["landing"] is landing
    assert OPT_OUT_WORDS == {"uz": "YO'Q", "ru": "НЕТ", "en": "STOP"}
    # Safety copy must say the money rules plainly in every language.
    assert "oldindan to'lov so'ramaydi" in " ".join(SELLER_LANDING["uz"]["safety"])
    assert "не просит предоплату" in " ".join(SELLER_LANDING["ru"]["safety"])
    assert "never asks for prepayment" in " ".join(SELLER_LANDING["en"]["safety"])


def test_fuzz_random_replies_never_exceed_max_or_write_after_terminal():
    import random

    replies = [
        "6 100 000 ga beraman", "oxirgisi 7 000 000", "STOP", "yo'q",
        "batareya 90%", "qayerda uchrashamiz?", "5 900 000", "roziman",
        "sotildi", "narxi 6 300 000", "не надо", "ok 6 200 000", "???",
        "6 400 000 dan kam bermayman", "oldindan 1 mln yuboring",
    ]
    random.seed(7)
    for _trial in range(300):
        fsm = SellerFSM(buyer_max=6400000, listing_price=6300000,
                        language="uz", item="iPhone")
        fsm.opening_message()
        for _turn in range(6):
            result = fsm.handle_reply(random.choice(replies))
            offer = getattr(result, "offer_uzs", None) or getattr(result, "offer", None)
            assert not offer or offer <= 6400000, f"offer above max: {offer}"
            agreed = (getattr(result, "agreed_price_uzs", None)
                      or getattr(result, "agreed", None))
            assert not agreed or agreed <= 6400000, f"agreed above max: {agreed}"
            if fsm.is_terminal:
                again = fsm.handle_reply("6 000 000")
                assert not again.should_send, "terminal state must never write again"
                break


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
