"""Engine tests. Run: pytest tests/  (or python3 tests/test_engine.py)"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from engine import HaggleEngine, State, detect_lang, parse_price, run_haggle


def offers_made(engine):
    """All numeric offers the bot put in its messages."""
    return [p for who, text in engine.log if who == "bot" for p in [parse_price(text)] if p]


# -- price parsing ----------------------------------------------------

def test_parse_price_formats():
    assert parse_price("Narxi 3 500 000") == 3_500_000
    assert parse_price("3500000") == 3_500_000
    assert parse_price("3.5 mln") == 3_500_000
    assert parse_price("3,5 млн") == 3_500_000
    assert parse_price("105 mln") == 105_000_000
    assert parse_price("Цена 125 000 000") == 125_000_000
    assert parse_price("500 ming") == 500_000
    assert parse_price("salom, hali bormi?") is None


def test_detect_lang():
    assert detect_lang("Здравствуйте, ещё продаётся?") == "ru"
    assert detect_lang("Assalomu alaykum, hali sotiladimi?") == "uz"


# -- core flows -------------------------------------------------------

def test_closes_under_max_uzbek():
    engine, _ = run_haggle("iPhone 13", 3_500_000, ask=4_600_000, floor=3_400_000, lang="uz")
    assert engine.state is State.ACCEPT
    assert engine.best_seller_price == 3_476_800
    assert engine.best_seller_price <= engine.max_price


def test_closes_under_max_rent():
    engine, _ = run_haggle("1-room rent", 5_000_000, ask=6_000_000, floor=4_900_000, lang="uz")
    assert engine.state is State.ACCEPT
    assert engine.best_seller_price == 4_970_400


def test_walks_away_at_max_russian():
    engine, _ = run_haggle("Cobalt", 105_000_000, ask=125_000_000, floor=112_000_000, lang="ru")
    assert engine.state is State.WALK_AWAY
    # Final offer was exactly the max, never above it.
    assert engine.my_offer == 105_000_000
    assert engine.best_seller_price > engine.max_price


def test_never_offers_above_max():
    scenarios = [
        ("iPhone 13", 3_500_000, 4_600_000, 3_400_000, "uz"),
        ("Cobalt", 105_000_000, 125_000_000, 112_000_000, "ru"),
        ("1-room rent", 5_000_000, 6_000_000, 4_900_000, "uz"),
        ("Stubborn item", 1_000_000, 9_999_999, 9_999_999, "uz"),
        ("Cheap item", 2_000_000, 2_100_000, 1_900_000, "ru"),
    ]
    for item, max_price, ask, floor, lang in scenarios:
        engine, _ = run_haggle(item, max_price, ask, floor, lang)
        for offer in offers_made(engine):
            assert offer <= max_price, f"{item}: offered {offer} above max {max_price}"


def test_seller_below_max_gets_counter_not_instant_accept():
    # Judge simulation Dec 20: accepting the first sub-budget counter
    # leaves the buyer's money on the table. The engine counters
    # below the seller's price instead, then accepts when the seller
    # meets the standing offer.
    engine = HaggleEngine(item="iPhone 13", max_price=3_500_000, lang="uz")
    engine.start()
    text, state, ping = engine.reply("Narxi 3 200 000")
    assert state is State.COUNTER
    assert engine.my_offer == int(3_500_000 * 0.75)
    assert engine.my_offer < 3_200_000
    text, state, ping = engine.reply("Narxi 2 600 000")
    assert state is State.ACCEPT
    assert text is not None and "2 600 000" in text
    assert ping is not None and "iPhone 13" in ping


def test_seller_final_price_below_max_accepts_immediately():
    engine = HaggleEngine(item="iPhone 13", max_price=3_500_000, lang="uz")
    engine.start()
    text, state, ping = engine.reply("3,2 mln, oxirgisi")
    assert state is State.ACCEPT
    assert text is not None and "3 200 000" in text


# -- handoff guardrails -----------------------------------------------

def test_delivery_question_triggers_handoff():
    engine = HaggleEngine(item="iPhone 13", max_price=3_500_000, lang="uz")
    engine.start()
    text, state, ping = engine.reply("Yetkazib berish bormi?")
    assert state is State.HANDOFF
    assert text is None  # bot says nothing to the seller, buyer decides
    assert ping is not None


def test_payment_question_triggers_handoff_russian():
    engine = HaggleEngine(item="Cobalt", max_price=105_000_000, lang="ru")
    engine.start()
    text, state, ping = engine.reply("Оплата картой или наличными?")
    assert state is State.HANDOFF
    assert text is None
    assert ping is not None


def test_terminal_state_stays_terminal():
    engine, _ = run_haggle("iPhone 13", 3_500_000, ask=4_600_000, floor=3_400_000, lang="uz")
    assert engine.state is State.ACCEPT
    text, state, ping = engine.reply("Narxi 9 999 999")
    assert state is State.ACCEPT
    assert text is None and ping is None


def test_russian_flow_uses_russian_lines():
    engine, lines = run_haggle("Cobalt", 105_000_000, ask=125_000_000, floor=112_000_000, lang="ru")
    bot_lines = [l for l in lines if l.startswith("BOT:")]
    assert any("Здравствуйте" in l for l in bot_lines)
    assert any("Понял, спасибо" in l for l in bot_lines)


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
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
