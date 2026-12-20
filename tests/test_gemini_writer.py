"""Gemini writer tests: guardrails, language detection, fallback.

The Gemini HTTP call is mocked; no network and no API key needed.
Run: pytest tests/  (or python3 tests/test_gemini_writer.py)
"""

import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from bot.seller import SellerConversation
from bot.store import TaskStore
from engine import GeminiWriter, State, detect_language, extract_prices, validate_wording

MAX = 3_500_000
OFFER = 2_625_000
TEMPLATE_COUNTER = "Yaxshi, lekin menga biroz qimmat. 2 625 000 ga bersangiz, hozir olaman."
# Fallbacks pass through the humanizer: same offer, casual voice.
HUMANIZED_COUNTER = "Yaxwi, lekin manga biroz qimmat. 2 625 000 ga bersangiz, hozir olaman da."


def fake_writer(response_text=None, raises=False):
    """Writer whose Gemini transport returns a canned response."""
    def http_post(url, payload, headers, timeout):
        assert "generativelanguage.googleapis.com" in url
        assert headers.get("x-goog-api-key") == "test-key"
        if raises:
            raise TimeoutError("simulated timeout")
        return {"candidates": [{"content": {"parts": [{"text": response_text}]}}]}

    return GeminiWriter(api_key="test-key", model="gemini-test", http_post=http_post)


def write_counter(writer):
    return writer.write(
        "counter", item="iPhone 13", offer=OFFER, max_price=MAX,
        lang="uz", template=TEMPLATE_COUNTER, seller_text="Narxi 4 600 000",
    )


# -- language detection -------------------------------------------------

def test_detect_language_trilingual():
    assert detect_language("Assalomu alaykum, narxi qancha?") == "uz"
    assert detect_language("Yaxshi, 3 400 000 ga beraman") == "uz"
    assert detect_language("Здравствуйте, какая цена?") == "ru"
    assert detect_language("Цена 125 000 000, торг уместен") == "ru"
    assert detect_language("Hi, is this still available? How much?") == "en"
    assert detect_language("Hello, what is the price?") == "en"
    assert detect_language("") == "uz"  # default


# -- price extraction ---------------------------------------------------

def test_extract_prices_formats():
    assert extract_prices("2 625 000 ga bersangiz") == [2_625_000]
    assert extract_prices("3.5 mln") == [3_500_000]
    assert extract_prices("3,5 млн") == [3_500_000]
    assert extract_prices("500 ming") == [500_000]
    assert extract_prices("iPhone 13, 2 ta bor") == []  # counts are not prices
    assert extract_prices("salom") == []


# -- wording validation -------------------------------------------------

def test_validate_accepts_exact_offer():
    ok, _ = validate_wording("2 625 000 ga bersangiz, hozir olaman.", "counter", OFFER, MAX)
    assert ok
    ok, _ = validate_wording("Would you take 2.625 mln?", "counter", OFFER, MAX)
    assert ok


def test_validate_rejects_price_above_max():
    ok, reason = validate_wording("4 000 000 ga olaman.", "counter", OFFER, MAX)
    assert not ok and reason == "price_above_max"
    # Even a valid offer plus a higher second price fails.
    ok, _ = validate_wording("2 625 000, yoki 3 600 000 ham bo'ladi.", "counter", OFFER, MAX)
    assert not ok


def test_validate_rejects_wrong_offer():
    ok, reason = validate_wording("3 000 000 ga bersangiz olaman.", "counter", OFFER, MAX)
    assert not ok and reason == "offer_not_stated"


def test_validate_rejects_price_in_open_and_walk():
    ok, _ = validate_wording("Salom, 3 000 000 ga olasizmi?", "open", None, MAX)
    assert not ok
    ok, _ = validate_wording("Rahmat, 3 000 000 dan tushmaysizmi?", "walk", None, MAX)
    assert not ok
    ok, _ = validate_wording("Tushundim, rahmat. Narx tushsa yozing.", "walk", None, MAX)
    assert ok


def test_validate_rejects_ai_mention_and_markdown():
    ok, _ = validate_wording("As an AI, I offer 2 625 000.", "counter", OFFER, MAX)
    assert not ok
    ok, _ = validate_wording("**2 625 000** ga olaman.", "counter", OFFER, MAX)
    assert not ok


# -- writer behavior ----------------------------------------------------

def test_writer_uses_gemini_when_valid():
    writer = fake_writer("Assalomu alaykum, 2 625 000 ga bersangiz hozir olaman.")
    text, source = write_counter(writer)
    assert source == "gemini"
    assert "2 625 000" in text


def test_writer_falls_back_when_gemini_offers_above_max():
    writer = fake_writer("Mayli, 9 999 999 ga olaman, kelishdik!")
    text, source = write_counter(writer)
    assert source == "template"
    assert text == HUMANIZED_COUNTER
    assert extract_prices(text) == [OFFER]  # humanizer kept the offer exact


def test_writer_falls_back_without_key():
    writer = GeminiWriter(api_key="")
    text, source = write_counter(writer)
    assert source == "template"
    assert text == HUMANIZED_COUNTER


def test_writer_falls_back_on_api_error():
    writer = fake_writer(raises=True)
    text, source = write_counter(writer)
    assert source == "template"
    assert text == HUMANIZED_COUNTER


def test_writer_never_returns_above_max_sweep():
    bad_texts = [
        "4 000 000 ga olaman",
        "3.6 mln bersangiz olaman",
        "100 mln, kelishdik",
        "2 625 000 dan 5 000 000 gacha beraman",
    ]
    for bad in bad_texts:
        text, source = write_counter(fake_writer(bad))
        assert source == "template", bad
        assert all(p <= MAX for p in extract_prices(text))


# -- conversation integration ------------------------------------------

def make_task(lang="uz"):
    fd, path = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    os.unlink(path)
    store = TaskStore(path)
    return store.create(buyer_id=42, item="iPhone 13", max_price=MAX,
                        seller="@seller", lang=lang)


def test_conversation_rewords_with_gemini():
    task = make_task("uz")
    writer = fake_writer("Assalomu alaykum, 2 625 000 ga bersangiz hozir olaman.")
    conv = SellerConversation(task, writer=writer)
    conv.opening_message()  # open intent: fake text has a price -> template
    action = conv.on_seller_message("Narxi 4 600 000")
    # Gemini wording passes the humanizer: casual greeting, same offer.
    assert action.reply_to_seller == "Salom, 2 625 000 ga bersangiz hozir olaman da."
    assert task.transcript[-1] == ("bot", action.reply_to_seller)
    assert conv.engine.my_offer <= MAX


def test_conversation_english_task_templates():
    task = make_task("en")
    conv = SellerConversation(task, writer=GeminiWriter(api_key=""))
    assert "still for sale" in conv.opening_message()
    action = conv.on_seller_message("Price is 4 600 000")
    assert action.reply_to_seller and "Would you take" in action.reply_to_seller
    assert "2 625 000" in action.reply_to_seller


def test_conversation_auto_mirrors_english():
    task = make_task("auto")
    conv = SellerConversation(task, writer=GeminiWriter(api_key=""))
    conv.opening_message()
    action = conv.on_seller_message("Hello, the price is 4 600 000")
    assert conv.engine.lang == "en"
    assert action.reply_to_seller and "Would you take" in action.reply_to_seller


def test_conversation_accept_uses_agreed_price():
    task = make_task("uz")
    writer = fake_writer("Kelishdik, 3 400 000. Qachon ko'rishamiz?")
    conv = SellerConversation(task, writer=writer)
    conv.opening_message()
    action = conv.on_seller_message("Mayli, 3 400 000 ga beraman, oxirgisi")
    assert action.state is State.ACCEPT
    # Humanized accept: casual letters, agreed price untouched.
    assert action.reply_to_seller == "Keliwdik, 3 400 000. Qacon koriwamiz?"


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
