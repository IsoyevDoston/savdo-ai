"""Human voice layer tests: casual transforms, preservation, guardrails.

Deterministic and offline. Covers David's Uzbek casual spec
(sh->w, ch->c, o'->o, g'->g), Russian casualization, English
simplification, language detection from listing text, outreach
queue regeneration, and the haggle price guardrail (humanizing must
never move an offer).
Run: pytest tests/  (or python3 tests/test_humanizer.py)
"""

import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from engine import HaggleEngine, State, extract_prices, parse_price, run_haggle
from engine.humanizer import (
    HUMANIZER_VERSION,
    detect_language,
    humanize_first_message,
    humanize_message,
)

MAX = 3_500_000
OFFER = 2_625_000


def offers_made(engine):
    return [p for who, text in engine.log if who == "bot"
            for p in [parse_price(text)] if p]


# -- Uzbek casual transforms (David's spec) -----------------------------

def test_uzbek_sh_ch_transforms():
    assert humanize_message("Yaxshi", language="uz") == "Yaxwi"
    assert humanize_message("uchun", language="uz") == "ucun"
    out = humanize_message("Narxi qancha? Qachon ko'rishamiz?", language="uz")
    assert out == "Narxi qanca? Qacon koriwamiz?"
    assert "sh" not in out.lower().replace("salom", "")
    assert "ch" not in out.lower()


def test_uzbek_apostrophe_transforms():
    # o'->o and g'->g, every apostrophe variant.
    assert humanize_message("bo'ladimi", language="uz") == "boladimi"
    assert humanize_message("ko'rdim", language="uz") == "kordim"
    assert humanize_message("to'g'ri", language="uz") == "togri"
    assert humanize_message("yo'q", language="uz") == "yoq"
    assert humanize_message("bo’ladimi", language="uz") == "boladimi"
    assert humanize_message("g'olib", language="uz") == "golib"


def test_uzbek_casual_full_messages():
    assert humanize_message(
        "Assalomu alaykum, bu hali sotiladimi? Narxi qancha?",
        language="uz") == "Salom, bu hali sotiladimi? Narxi qanca?"
    assert humanize_message(
        "Yaxshi, lekin menga biroz qimmat. 2 625 000 ga bersangiz, hozir olaman.",
        language="uz") == \
        "Yaxwi, lekin manga biroz qimmat. 2 625 000 ga bersangiz, hozir olaman da."
    assert humanize_message(
        "Mayli, 3 500 000 ga kelishaylik, oxirgi narx shu.",
        language="uz") == "Mayli, 3 500 000 ga keliwaylik da, oxirgi narx wu."
    assert humanize_message(
        "Tushundim, rahmat. Agar narx tushsa, yozing.",
        language="uz") == "Tuwundim, rahmat. Agar narx tuwsa, yozing."


def test_uzbek_mixed_script_location_detail():
    # Uzbek Latin message with a Cyrillic location detail (real queue
    # shape): Latin casualization applies and the place is written in
    # Latin Uzbek so the message reads like one person.
    out = humanize_message(
        "Assalomu alaykum! «Iphone 15 pro max» e'loningizni ko'rdim "
        "(Ташкент, Чиланзарский район). Hali sotilyaptimi? "
        "Narxi bo'yicha gaplashsak bo'ladimi?", language="uz")
    assert out.startswith("Salom!")
    assert "(Toshkent, Chilonzor tumani)" in out
    assert "boyica gaplawsak boladimi?" in out


def test_uzbek_formal_filler_removed():
    out = humanize_message("Iltimos, narxi qancha?", language="uz")
    assert "iltimos" not in out.lower()
    assert out == "Narxi qanca?"


def test_uzbek_case_preserved():
    assert humanize_message("YAXSHI", language="uz") == "YAXWI"
    assert humanize_message("Shu narx", language="uz") == "Wu narx"


# -- preservation: numbers, prices, models, URLs, phones ----------------

def test_price_and_number_preservation():
    cases = [
        ("Yaxshi, 2 625 000 ga bersangiz, hozir olaman.", "uz", [OFFER]),
        ("Mayli, 3 500 000 ga kelishaylik.", "uz", [MAX]),
        ("Отдадите за 2 625 000, заберу сегодня.", "ru", [OFFER]),
        ("Would you take 2 625 000? I can buy today.", "en", [OFFER]),
        ("3.5 mln ga olaman, yaxshi holatda", "uz", [3_500_000]),
        ("Batareya 100%, 256 GB, narxi 6 400 000", "uz", [6_400_000]),
    ]
    for text, lang, expected in cases:
        out = humanize_message(text, language=lang)
        assert extract_prices(out) == expected, (text, out)
        for price in expected:
            assert f"{price:,}".replace(",", " ") in out or "3.5 mln" in out


def test_models_places_urls_phones_preserved():
    text = ("Chevrolet Cobalt uchun yaxshi narx, Toshkent. "
            "Tel +998 90 000 00 01, https://www.olx.uz/d/x.html")
    out = humanize_message(text, language="uz")
    assert "Chevrolet Cobalt" in out          # ch in Chevrolet untouched
    assert "Toshkent" in out                  # sh in place name untouched
    assert "ucun yaxwi" in out                # casual letters still applied
    assert "+998 90 000 00 01" in out
    assert "https://www.olx.uz/d/x.html" in out


def test_quoted_listing_title_preserved():
    text = ("Assalomu alaykum! «Nexia 3 mexanika 2018 | Kraska toza» "
            "e'loningizni ko'rdim. Hali sotilyaptimi?")
    out = humanize_message(text, language="uz")
    assert "«Nexia 3 mexanika 2018 | Kraska toza»" in out
    assert out.startswith("Salom!")
    assert "elonizni kordim" in out


def test_humanizer_idempotent():
    samples = [
        ("Assalomu alaykum, narxi qancha?", "uz"),
        ("Yaxshi, 2 625 000 ga bersangiz, hozir olaman.", "uz"),
        ("Хорошо, но для меня дороговато. Отдадите за 2 625 000?", "ru"),
        ("Hi, is this still for sale? How much is it?", "en"),
    ]
    for text, lang in samples:
        once = humanize_message(text, language=lang)
        assert humanize_message(once, language=lang) == once


def test_formal_tone_only_normalizes_whitespace():
    text = "Yaxshi,  narxi   qancha?"
    assert humanize_message(text, language="uz", tone="formal") == \
        "Yaxshi, narxi qancha?"


def test_empty_and_blank_input():
    assert humanize_message("", language="uz") == ""
    assert humanize_message("   ", language="uz") == "   "


# -- Russian casualization ------------------------------------------------

def test_russian_casualization():
    assert humanize_message(
        "Хорошо, но для меня дороговато. Отдадите за 2 625 000, заберу сегодня.",
        language="ru") == \
        "Хорошо, ну дороговато для меня. Отдадите за 2 625 000, заберу сегодня."
    # "это моя последняя цена" casualizes to "это последняя цена" so the
    # FSM final template ("...последняя цена. Больше не потяну.") never
    # duplicates the closing phrase (round 4 fix).
    assert humanize_message(
        "Давайте на 3 500 000 сойдёмся, это моя последняя цена.",
        language="ru") == "Давайте на 3 500 000 сойдёмся, это последняя цена."
    assert humanize_message(
        "Договорились, 3 400 000. Когда можно встретиться?",
        language="ru") == "Договорились, 3 400 000. Когда встретимся?"
    assert humanize_message(
        "Понял, спасибо. Если цена снизится, напишите.",
        language="ru") == "Понял, спасибо. Если цена упадёт, напишите."


def test_russian_first_message_casual():
    out = humanize_message(
        "Здравствуйте! Видел ваше объявление «Nexia 3» (автомат · 109 тыс. км). "
        "Ещё продаётся? Можно обсудить цену?", language="ru")
    assert "Видел объявление «Nexia 3»" in out
    assert "ваше" not in out
    assert "По цене договоримся?" in out
    assert "109 тыс. км" in out  # numbers untouched


def test_russian_no_slang_overload():
    out = humanize_message(
        "Здравствуйте, ещё продаётся? Какая цена?", language="ru")
    assert out == "Здравствуйте, ещё продаётся? Какая цена?"


# -- English simplification -------------------------------------------------

def test_english_simplification():
    assert humanize_message(
        "Hi, is this still for sale? How much is it?", language="en") == \
        "Hi, still for sale? How much?"
    assert humanize_message(
        "That's a bit high for me. Would you take 2 625 000? I can buy today.",
        language="en") == \
        "Bit high for me. Would you take 2 625 000? Can buy today."
    assert humanize_message(
        "Let's meet at 3 500 000, that's my last price.", language="en") == \
        "Can do 3 500 000, that's my last price."
    assert humanize_message(
        "Understood, thanks. Let me know if the price drops.",
        language="en") == "Got it, thanks. Let me know if price drops."
    assert humanize_message(
        "Hello! I saw your listing.", language="en") == "Hi! Saw your listing."


# -- language detection ------------------------------------------------------

def test_detect_language_messages():
    assert detect_language("Assalomu alaykum, narxi qancha?") == "uz"
    assert detect_language("Yaxwi, 3 400 000 ga beraman") == "uz"
    assert detect_language("Здравствуйте, какая цена?") == "ru"
    assert detect_language("Цена 125 000 000, торг уместен") == "ru"
    assert detect_language("Hi, is this still available? How much?") == "en"
    assert detect_language("") == "uz"  # home-market default


def test_detect_language_from_listing_text():
    # Real queue titles: seller language mirrors the listing.
    assert detect_language("СРОЧНО Спарк мокрый 2016") == "ru"
    assert detect_language("NEXIA 3 нексия выкуп") == "ru"
    assert detect_language(
        "Продаётся кобалт 4 позиция автомат 2022год пробег 55 500 состояние") == "ru"
    assert detect_language(
        "Nexia 3 mexanika 2018 | 60 000 km | Kraska toza, urilmagan") == "uz"
    assert detect_language("Gentra 2016. Qora yaxwi holatda. GEN BOR") == "uz"
    assert detect_language("Cobalt 2022 yil, 108 000 yurgan") == "uz"
    assert detect_language("Iphone 15 pro max") == "uz"  # neutral -> default
    assert detect_language(
        {"title": "Spark 2019", "description": "probeg 90 ming km, mexanika"}) == "uz"
    assert detect_language(
        {"title": "Кобалт 2021", "description": "Автомат 4-позиция"}) == "ru"
    # Listing context resolves a neutral message.
    assert detect_language("Ok", listing_text="Спарк мокрый, срочно") == "ru"


def test_humanize_auto_detects_language():
    out = humanize_message("Здравствуйте! Видел ваше объявление. Можно обсудить цену?")
    assert "По цене договоримся?" in out
    out = humanize_message("Assalomu alaykum, narxi qancha?")
    assert out == "Salom, narxi qanca?"


# -- haggle guardrail unchanged ----------------------------------------------

def test_haggle_guardrail_unchanged_by_humanizer():
    scenarios = [
        ("iPhone 13", 3_500_000, 4_600_000, 3_400_000, "uz"),
        ("Cobalt", 105_000_000, 125_000_000, 112_000_000, "ru"),
        ("iPhone 13", 3_500_000, 4_600_000, 3_400_000, "en"),
        ("Stubborn item", 1_000_000, 9_999_999, 9_999_999, "uz"),
    ]
    for item, max_price, ask, floor, lang in scenarios:
        engine, _ = run_haggle(item, max_price, ask, floor, lang)
        for offer in offers_made(engine):
            assert offer <= max_price, f"{item}/{lang}: {offer} above {max_price}"
        assert engine.my_offer <= max_price


def test_haggle_outcomes_unchanged():
    # Same prices/states as the pre-humanizer engine tests.
    engine, _ = run_haggle("iPhone 13", 3_500_000, ask=4_600_000,
                           floor=3_400_000, lang="uz")
    assert engine.state is State.ACCEPT
    assert engine.best_seller_price == 3_476_800
    engine, _ = run_haggle("Cobalt", 105_000_000, ask=125_000_000,
                           floor=112_000_000, lang="ru")
    assert engine.state is State.WALK_AWAY
    assert engine.my_offer == 105_000_000
    engine, _ = run_haggle("iPhone 13", 3_500_000, ask=4_600_000,
                           floor=3_400_000, lang="en")
    assert engine.state is State.ACCEPT
    assert engine.best_seller_price <= 3_500_000


def test_engine_bot_lines_are_casual():
    engine = HaggleEngine(item="iPhone 13", max_price=MAX, lang="uz")
    assert engine.start() == "Salom, bu hali sotiladimi? Narxi qanca?"
    text, state, _ = engine.reply("Narxi 4 600 000")
    assert state is State.COUNTER
    assert text == "Yaxwi, lekin manga biroz qimmat. 2 625 000 ga bersangiz, hozir olaman da."
    assert extract_prices(text) == [OFFER]


# -- outreach queue regeneration ----------------------------------------------

def _queue_item():
    return {
        "rank": 1,
        "listing_id": "67190875",
        "request_label": "iPhone 15 Pro Max ($500)",
        "title": "Iphone 15 pro max",
        "url": "https://www.olx.uz/d/obyavlenie/iphone-15-pro-max-ID4xWpN.html",
        "phone_masked": "+998 ** *** ** 00",
        "first_message_uz": (
            "Assalomu alaykum! «Iphone 15 pro max» e'loningizni ko'rdim "
            "(256 GB). Hali sotilyaptimi? Narxi bo'yicha gaplashsak bo'ladimi?"),
        "first_message_ru": (
            "Здравствуйте! Видел ваше объявление «Iphone 15 pro max» "
            "(256 GB). Ещё продаётся? Можно обсудить цену?"),
        "opening_offer_uzs": 6_100_000,
        "max_offer_uzs": 6_400_000,
        "status": "queued_pending_approval",
    }


def test_queue_regeneration_preserves_originals():
    item = _queue_item()
    out = humanize_first_message(item)
    # Originals preserved verbatim, both in place and in *_original_*.
    assert out["first_message_uz"] == item["first_message_uz"]
    assert out["first_message_ru"] == item["first_message_ru"]
    assert out["first_message_original_uz"] == item["first_message_uz"]
    assert out["first_message_original_ru"] == item["first_message_ru"]
    # Humanized fields added.
    assert out["humanizer_version"] == HUMANIZER_VERSION
    assert out["language_detected"] == "uz"  # neutral title -> uz default
    assert out["first_message_humanized"] == out["first_message_humanized_uz"]
    assert out["first_message_humanized"].startswith("Salom!")
    assert "boyica gaplawsak boladimi?" in out["first_message_humanized"]
    assert "«Iphone 15 pro max»" in out["first_message_humanized"]
    assert "По цене договоримся?" in out["first_message_humanized_ru"]
    # Masked phone untouched; no full number anywhere.
    assert out["phone_masked"] == "+998 ** *** ** 00"
    assert not re.search(r"\+?998\d{9}", json.dumps(out, ensure_ascii=False))
    # Offers untouched.
    assert out["opening_offer_uzs"] == 6_100_000
    assert out["max_offer_uzs"] == 6_400_000


def test_queue_russian_listing_picks_russian_humanized():
    item = _queue_item()
    item["title"] = "СРОЧНО Спарк мокрый 2016"
    out = humanize_first_message(item)
    assert out["language_detected"] == "ru"
    assert out["first_message_humanized"] == out["first_message_humanized_ru"]
    assert out["first_message_humanized"].startswith("Здравствуйте!")


def test_uzbek_message_transliterates_cyrillic_location():
    out = humanize_message(
        "Assalomu alaykum! «Iphone 15 pro max» e'loningizni ko'rdim "
        "(Ташкент, Чиланзарский район). Hali sotilyaptimi?",
        language="uz")
    assert "Toshkent" in out and "Chilonzor tumani" in out
    assert not re.search(r"[А-Яа-яЁё]", out)


def test_committed_queue_file_is_humanized():
    path = os.path.join(os.path.dirname(__file__), "..", "data", "outreach_queue.json")
    with open(path, encoding="utf-8") as fh:
        queue = json.load(fh)
    assert queue["humanizer_version"] == HUMANIZER_VERSION
    assert queue["items"], "queue must not be empty"
    for item in queue["items"]:
        assert item["first_message_original_uz"] == item["first_message_uz"]
        assert item["first_message_original_ru"] == item["first_message_ru"]
        assert item["first_message_humanized"]
        assert item["language_detected"] in ("uz", "ru", "en")
        assert item["humanizer_version"] == HUMANIZER_VERSION
        assert item["phone_masked"].startswith("+998 **")
        # Humanized text differs from the formal original.
        assert item["first_message_humanized_uz"] != item["first_message_uz"]
    blob = json.dumps(queue, ensure_ascii=False)
    assert not re.search(r"\+?998\d{9}", blob)  # masked phones only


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
