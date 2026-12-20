"""Buyer-bot localization tests (uz/ru/en), no network.

Asserts: STRINGS key parity across the three languages, identical
numbers and {placeholders} per key, no English leakage in Uzbek or
Russian UI strings (brand names, commands and the neutral PAY keyword
excepted), clean Uzbek with no seller-chat slang, language detection
(Russian -> ru, English -> en, neutral -> Uzbek default, neutral text
never locks a buyer in), and handler wiring through fake Telethon
events. Telethon is stubbed when the package is absent; handlers only
ever see the fakes below, so nothing here can message anyone.

Run directly: python3 tests/test_buyer_bot_i18n.py
"""

import asyncio
import contextlib
import os
import re
import sys
import tempfile
import types

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# Stub Telethon when absent: register_handlers only needs
# events.NewMessage(pattern=.../func=...) builders.
try:
    import telethon  # noqa: F401
except ModuleNotFoundError:
    _tg = types.ModuleType("telethon")

    class _NewMessage:
        def __init__(self, pattern=None, incoming=None, func=None):
            self.pattern = re.compile(pattern) if isinstance(pattern, str) else pattern
            self.incoming = incoming
            self.func = func

    _events = types.ModuleType("telethon.events")
    _events.NewMessage = _NewMessage
    _tg.events = _events
    sys.modules["telethon"] = _tg
    sys.modules["telethon.events"] = _events

from bot import buyer_bot
from bot.buyer_bot import STRINGS, buyer_lang, format_task, t
from bot.store import TaskStatus, TaskStore
from search.normalize import uzs_per_usd

LANGS = ("uz", "ru", "en")


@contextlib.contextmanager
def _fee_env(mode):
    """Run with FEE_MODE set to `mode` (None = unset, the default)."""
    old = os.environ.get("FEE_MODE")
    if mode is None:
        os.environ.pop("FEE_MODE", None)
    else:
        os.environ["FEE_MODE"] = mode
    try:
        yield
    finally:
        if old is None:
            os.environ.pop("FEE_MODE", None)
        else:
            os.environ["FEE_MODE"] = old


# ------------------------------------------------------------------ fakes

class FakeEvent:
    def __init__(self, sender_id, raw_text, chat_id=1):
        self.sender_id = sender_id
        self.raw_text = raw_text
        self.chat_id = chat_id
        self.pattern_match = None
        self.responses = []

    async def respond(self, text):
        self.responses.append(text)


class _Answer:
    def __init__(self, raw_text):
        self.raw_text = raw_text


class FakeConversation:
    def __init__(self, client):
        self.client = client

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def send_message(self, text):
        self.client.sent.append(text)

    async def get_response(self):
        return _Answer(self.client.answers.pop(0))


class FakeClient:
    """Captures handlers; dispatch = first builder that matches."""

    def __init__(self, answers=None):
        self.handlers = []
        self.answers = list(answers or [])
        self.sent = []

    def on(self, builder):
        def deco(func):
            self.handlers.append((builder, func))
            return func
        return deco

    def conversation(self, chat_id, timeout=None):
        return FakeConversation(self)

    @staticmethod
    async def _run(func, event):
        try:
            await func(event)
        except Exception as exc:
            # Real Telethon handlers raise StopPropagation to end
            # dispatch; the production client swallows it, so do we.
            if type(exc).__name__ != "StopPropagation":
                raise

    async def dispatch(self, event):
        for builder, func in self.handlers:
            pattern = getattr(builder, "pattern", None)
            if pattern is not None:
                # Real Telethon stores the bound match method itself;
                # the stub above stores a compiled pattern.
                match = (pattern(event.raw_text or "") if callable(pattern)
                         else pattern.match(event.raw_text or ""))
                if match:
                    event.pattern_match = match
                    await self._run(func, event)
                    return func.__name__
            elif getattr(builder, "func", None) is not None:
                if builder.func(event):
                    await self._run(func, event)
                    return func.__name__
        return None


def make_bot(answers=None):
    buyer_bot._BUYER_LANG.clear()
    buyer_bot._LAST_SEARCH.clear()
    buyer_bot._PENDING_HAGGLE.clear()
    fd, path = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    os.unlink(path)
    store = TaskStore(path)
    client = FakeClient(answers)
    created = []

    async def on_task_created(task):
        created.append(task)

    buyer_bot.register_handlers(client, store, on_task_created)
    return client, store, created


def run(coro):
    return asyncio.run(coro)


def send(client, sender_id, text):
    event = FakeEvent(sender_id, text)
    run(client.dispatch(event))
    return event


# ------------------------------------------------------------ STRINGS parity

def _numbers(text):
    """Normalized number multiset: thousand separators stripped."""
    t = text.lower().replace("foiz", "%")
    t = re.sub(r"(\d)[\s,](\d{3}\b)", r"\1\2", t)
    t = re.sub(r"(\d),(\d)", r"\1.\2", t)
    return sorted(re.findall(r"\d+(?:\.\d+)?", t))


def test_strings_key_parity():
    sets = {lang: set(STRINGS[lang]) for lang in LANGS}
    assert sets["uz"] == sets["ru"] == sets["en"], (
        f"uz-only={sorted(sets['uz'] - sets['en'])} "
        f"ru-only={sorted(sets['ru'] - sets['en'])} "
        f"en-only={sorted(sets['en'] - sets['uz'])}")
    assert len(sets["uz"]) == 50


def test_strings_nonempty_placeholders_and_render():
    for key in STRINGS["uz"]:
        placeholders = {lang: set(re.findall(r"\{(\w+)\}", STRINGS[lang][key]))
                        for lang in LANGS}
        assert placeholders["uz"] == placeholders["ru"] == placeholders["en"], (
            f"{key}: placeholder mismatch {placeholders}")
        for lang in LANGS:
            value = STRINGS[lang][key]
            assert isinstance(value, str) and value.strip(), f"{lang}.{key} empty"
            rendered = value.format(**{name: "X" for name in placeholders[lang]})
            assert "{" not in rendered and "}" not in rendered, f"{lang}.{key} render"


def test_numbers_identical_across_languages():
    bad = []
    for key in STRINGS["uz"]:
        nums = {lang: _numbers(STRINGS[lang][key]) for lang in LANGS}
        if not (nums["uz"] == nums["ru"] == nums["en"]):
            bad.append((key, nums))
    assert not bad, f"number mismatches: {bad[:5]}"


# Fee-off (lead-gen pivot) wording: no commission mention in any
# buyer text, in any language. The fee-on texts keep the old wording.
_FEE_WORDS = ("10%", "komissiya", "комисси", "commission",
              "only on success", "только при успехе", "muvaffaqiyatda")


def test_fee_off_strings_parity_and_no_commission_mentions():
    overrides = buyer_bot._FEE_OFF_STRINGS
    sets = {lang: set(overrides[lang]) for lang in LANGS}
    assert sets["uz"] == sets["ru"] == sets["en"]
    for key in overrides["uz"]:
        placeholders = {lang: set(re.findall(r"\{(\w+)\}", overrides[lang][key]))
                        for lang in LANGS}
        assert placeholders["uz"] == placeholders["ru"] == placeholders["en"], key
        nums = {lang: _numbers(overrides[lang][key]) for lang in LANGS}
        assert nums["uz"] == nums["ru"] == nums["en"], (key, nums)
        for lang in LANGS:
            low = overrides[lang][key].lower()
            for word in _FEE_WORDS:
                assert word not in low, f"{lang}.{key} fee-off mentions {word!r}"
    # The fee-off welcome is the default (FEE_MODE unset) and says free.
    with _fee_env(None):
        assert "bepul" in t("uz", "welcome")
        assert "бесплатен" in t("ru", "welcome")
        assert "free for buyers" in t("en", "welcome")
    # Fee-on keeps the exact old 10% wording.
    with _fee_env("on"):
        for lang in LANGS:
            assert t(lang, "welcome") == STRINGS[lang]["welcome"]
            assert "10%" in t(lang, "welcome")
            assert "10%" in t(lang, "new_created", id="x", summary="y", seller="s")


# English words that must never appear in uz/ru UI strings. Brand names,
# commands, codes (USD, GB, auto, id) and the neutral PAY keyword are
# stripped before the scan, so they are not leakage.
_EN_LEAK_WORDS = {
    "the", "and", "with", "your", "you", "savings", "commission",
    "seller", "buyer", "listing", "listings", "search", "searching",
    "budget", "only", "success", "found", "ready", "check", "fee",
    "price", "deal", "cancel", "cancelled", "status", "request",
    "task", "tasks", "example", "reply", "send", "run", "first",
    "open", "contact", "payment", "paid", "agreed", "best", "above",
    "under", "below", "when", "what", "how", "please", "usage",
    "haggle", "car", "phone", "rent", "city", "rooms", "storage",
    "battery", "repair", "fuel", "paint", "gearbox", "manual",
    "automatic", "petrol", "diesel", "gas", "any", "never", "opened",
    "make", "model", "year", "range", "max", "min", "starts", "start",
    "option", "created", "asks", "ask", "waiting", "done", "now",
    "yet", "more", "than", "from", "this", "that", "will", "would",
    "can", "could", "all", "work", "works",
}

_ALLOWED_SUBSTRINGS = (
    "iphone 15 pro max", "iphone 13", "chevrolet cobalt", "savdo ai",
    "click/payme", "@seller", "t.me/seller", "@username",
    "/find", "/new", "/status", "/cancel", "pay", "telegram", "olx",
    "birbir", "usd", "gb",
)


def test_no_english_leakage_in_uz_ru():
    bad = []
    for lang in ("uz", "ru"):
        for key, value in STRINGS[lang].items():
            # {placeholder} names are code, not UI text.
            text = re.sub(r"\{\w+\}", " ", value.lower())
            for allowed in _ALLOWED_SUBSTRINGS:
                text = text.replace(allowed, " ")
            tokens = set(re.findall(r"[a-z']+", text))
            leaks = tokens & _EN_LEAK_WORDS
            if leaks:
                bad.append((lang, key, sorted(leaks)))
    assert not bad, f"English leakage: {bad[:8]}"


def test_uz_strings_clean_no_slang():
    """Seller slang (sh->w, ch->c, o'->o) never appears in buyer UI text.

    Clean Uzbek Latin has no letter w at all, which makes the sh->w
    half of the slang directly checkable; the token list covers the
    ch->c / o'->o forms.
    """
    slang_tokens = {"qanca", "yaxwi", "ucun", "tuwun", "koriwamiz",
                    "boladimi", "gaplaw", "sotilyaptimi"}
    for key, value in STRINGS["uz"].items():
        # Commands (/new) and placeholders are not Uzbek prose.
        low = re.sub(r"/\w+|\{\w+\}", " ", value.lower())
        assert "w" not in low, f"uz.{key} contains w (slang?): {value!r}"
        tokens = set(re.findall(r"[a-z']+", low))
        assert not (tokens & slang_tokens), f"uz.{key} slang token: {value!r}"


def test_t_fallback_and_format():
    assert t("xx", "no_tasks") == STRINGS["uz"]["no_tasks"]
    assert t("ru", "cancelled", item="Cobalt", id="a1") == "Отменено: Cobalt [a1]."
    assert t("en", "welcome").startswith("Hello!")


# --------------------------------------------------------- language detection

def test_detect_russian_english_uzbek_and_default():
    buyer_bot._BUYER_LANG.clear()
    assert buyer_lang(1, "Здравствуйте, какая цена?") == "ru"
    assert buyer_lang(2, "Hello, what is the price?") == "en"
    assert buyer_lang(3, "Assalomu alaykum, narxi qancha?") == "uz"
    assert buyer_lang(4, "iPhone 15 Pro Max $500") == "uz"  # neutral -> default
    assert buyer_lang(5) == "uz"
    assert buyer_lang(6, "/start") == "uz"


def test_neutral_text_never_locks_language():
    buyer_bot._BUYER_LANG.clear()
    assert buyer_lang(7, "/start") == "uz"
    assert buyer_lang(7, "Здравствуйте, какая цена?") == "ru"  # clear signal switches
    assert buyer_lang(7, "/status") == "ru"                    # stored persists
    assert buyer_lang(7, "iPhone 15 $500") == "ru"             # neutral keeps stored
    assert buyer_lang(7, "Hello, what is the price?") == "en"  # clear signal switches
    # A seller username carries no language signal ("@seller" must not
    # trip the detector's "sell" marker).
    assert buyer_lang(8, "@seller") == "uz"
    assert buyer_lang(7, "@seller1") == "en"


# ------------------------------------------------------------- task formatting

def test_format_task_localized():
    fd, path = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    os.unlink(path)
    store = TaskStore(path)
    task = store.create(buyer_id=42, item="iPhone 13", max_price=3_500_000,
                        seller="@seller")
    task.listing_price = 4_600_000
    task.agreed_price = 3_400_000
    task.status = TaskStatus.ACCEPTED

    # Fee-off (default): savings only, seller contact shown directly,
    # no commission segment and no PAY instruction.
    with _fee_env("off"):
        en = format_task(task, "en")
        ru = format_task(task, "ru")
        uz = format_task(task, "uz")
        assert "status: deal done" in en and "seller contact: @seller" in en
        assert "статус: сделка готова" in ru and "контакт продавца: @seller" in ru
        assert "holat: kelishuv tayyor" in uz and "sotuvchi kontakti: @seller" in uz
        for text in (en, ru, uz):
            assert task.id in text and "@seller" in text
            assert "PAY" not in text and "10%" not in text
            low = text.lower()
            assert "commission" not in low and "komissiya" not in low
            assert "комисси" not in low
        assert format_task(task) == uz  # Uzbek is the default

    # Fee-on: the exact old savings + commission + PAY hint lines.
    with _fee_env("on"):
        en = format_task(task, "en")
        ru = format_task(task, "ru")
        uz = format_task(task, "uz")
        assert "status: deal done" in en and "reply PAY" in en
        assert "commission (10%) 120 000" in en
        assert "статус: сделка готова" in ru and "ответьте PAY" in ru
        assert "комиссия (10%) 120 000" in ru
        assert "holat: kelishuv tayyor" in uz and "PAY deb yozing" in uz
        assert "komissiya (10%) 120 000" in uz
        for text in (en, ru, uz):
            assert task.id in text and "@seller" in text


# ------------------------------------------------------------------- handlers

def test_start_defaults_to_uzbek():
    client, _store, _created = make_bot()
    with _fee_env("off"):
        event = send(client, 11, "/start")
        assert event.responses == [t("uz", "welcome")]
        assert event.responses[0].startswith("Salom!")
        assert "bepul" in event.responses[0]
        assert "10%" not in event.responses[0]
        assert "komissiya" not in event.responses[0].lower()
        event = send(client, 11, "/help")
        assert event.responses == [t("uz", "welcome")]
    with _fee_env("on"):
        event = send(client, 11, "/start")
        assert event.responses == [STRINGS["uz"]["welcome"]]


def test_russian_buyer_gets_russian_ui():
    client, _store, _created = make_bot()
    with _fee_env("off"):
        event = send(client, 12, "Здравствуйте, какая цена?")
        assert event.responses == [STRINGS["ru"]["plain_help"]]
        event = send(client, 12, "/start")
        assert event.responses == [t("ru", "welcome")]
        assert "бесплатен" in event.responses[0]
        assert "10%" not in event.responses[0]
        event = send(client, 12, "/status")
        assert event.responses == [STRINGS["ru"]["no_tasks"]]


def test_english_buyer_gets_english_ui():
    client, _store, _created = make_bot()
    event = send(client, 13, "Hello, what is the price?")
    assert event.responses == [STRINGS["en"]["plain_help"]]
    event = send(client, 13, "/status")
    assert event.responses == [STRINGS["en"]["no_tasks"]]


def test_cancel_localized():
    client, store, _created = make_bot()
    send(client, 14, "Здравствуйте, какая цена?")
    event = send(client, 14, "/cancel")
    assert event.responses == [STRINGS["ru"]["cancel_usage"]]
    event = send(client, 14, "/cancel abc123")
    assert event.responses == [STRINGS["ru"]["cancel_not_found"]]
    task = store.create(buyer_id=14, item="Cobalt", max_price=100_000_000,
                        seller="@seller")
    event = send(client, 14, f"/cancel {task.id}")
    assert event.responses == [t("ru", "cancelled", item="Cobalt", id=task.id)]


def test_find_usage_localized():
    client, _store, _created = make_bot()
    send(client, 15, "Hello, what is the price?")
    event = send(client, 15, "/find x")
    assert event.responses == [STRINGS["en"]["find_usage"]]


def test_find_searching_localized():
    client, _store, _created = make_bot()
    real_search, real_present = buyer_bot.search_market, buyer_bot.present_results
    buyer_bot.search_market = lambda item, budget: ([], {})
    buyer_bot.present_results = lambda ranked, item, budget, **kw: "RESULTS"
    try:
        send(client, 16, "Здравствуйте, какая цена?")
        event = send(client, 16, "/find iPhone 15 Pro Max 500")
    finally:
        buyer_bot.search_market, buyer_bot.present_results = real_search, real_present
    assert event.responses[0].startswith("Ищу")
    assert "iPhone 15 Pro Max" in event.responses[0]
    assert event.responses[1] == "RESULTS"
    assert 16 in buyer_bot._LAST_SEARCH


def test_haggle_started_localized_and_creates_task():
    client, _store, created = make_bot()
    listing = types.SimpleNamespace(
        title="iPhone 15 Pro Max 256GB", text="iPhone 15 Pro Max 256GB, 91%",
        price_uzs=6_400_000, url="https://olx.uz/example", seller_contact="@seller1")
    buyer_bot._LAST_SEARCH[17] = ([types.SimpleNamespace(listing=listing)], 500.0, "iPhone")
    event = send(client, 17, "Торг #1")
    assert event.responses[0].startswith("Торг начат")
    assert "@seller1" in event.responses[0]
    assert len(created) == 1
    assert created[0].max_price == int(round(500 * uzs_per_usd()))
    assert created[0].seller == "@seller1"

    # No prior search: the hint names the trigger in the buyer's language.
    send(client, 18, "Hello, what is the price?")
    event = send(client, 18, "Haggle on #1")
    assert event.responses == [STRINGS["en"]["haggle_first"]]


def test_new_flow_russian():
    answers = ["машина", "Chevrolet Cobalt", "2019-2022", "80 000 км",
               "автомат", "бензин", "без краски", "Ташкент", "120 млн",
               "@seller", "ru"]
    client, _store, created = make_bot(answers)
    with _fee_env("off"):
        send(client, 19, "/new")
    assert client.sent[0] == STRINGS["uz"]["new_category"]  # default until a signal
    assert client.sent[1] == STRINGS["ru"]["new_car_make"]  # Russian answer switches
    assert client.sent[-1].startswith("Запрос создан")
    assert "бесплатен" in client.sent[-1] and "10%" not in client.sent[-1]
    assert len(created) == 1
    task = created[0]
    assert task.max_price == 120_000_000
    assert task.lang == "ru"
    assert "Cobalt" in task.item
    assert task.request["transmission"] == "automatic"
    assert task.request["fuel"] == "petrol"
    assert task.request["paint"] == "no_paint"
    assert task.request["year_min"] == 2019 and task.request["year_max"] == 2022


def test_new_flow_uzbek_phone():
    answers = ["telefon", "iPhone 13", "128", "85", "ochilmagan",
               "Toshkent", "3.5 mln", "@seller", "auto"]
    client, _store, created = make_bot(answers)
    with _fee_env("off"):
        send(client, 20, "/new")
    assert client.sent[0] == STRINGS["uz"]["new_category"]
    assert client.sent[1] == STRINGS["uz"]["new_phone_model"]
    assert client.sent[-1].startswith("So'rov yaratildi")
    assert "bepul" in client.sent[-1] and "10%" not in client.sent[-1]
    assert len(created) == 1
    task = created[0]
    assert task.max_price == 3_500_000
    assert task.lang == "auto"
    assert task.request["storage_gb"] == 128
    assert task.request["battery_min_pct"] == 85
    assert task.request["repair"] == "never_opened"


def test_pay_flow_fee_off_free_reply():
    client, store, _created = make_bot()
    task = store.create(buyer_id=21, item="iPhone 13", max_price=3_500_000,
                        seller="@seller")
    task.listing_price = 4_600_000
    task.agreed_price = 3_400_000
    task.status = TaskStatus.ACCEPTED
    store.save()
    with _fee_env("off"):
        send(client, 21, "Здравствуйте, какая цена?")
        event = send(client, 21, "оплатить")
        # Free for buyers: no demo payment runs, the reply says so and
        # re-shows the deal card with the seller contact.
        assert event.responses[0].startswith(t("ru", "pay_free"))
        assert "@seller" in event.responses[0]
        assert STRINGS["ru"]["pay_success"] not in event.responses[0]
        assert "10%" not in event.responses[0]
        assert task.paid is False

        event = send(client, 22, "PAY")
        assert event.responses == [t("uz", "pay_free")]


def test_pay_flow_localized_prefix():
    client, store, _created = make_bot()
    task = store.create(buyer_id=21, item="iPhone 13", max_price=3_500_000,
                        seller="@seller")
    task.listing_price = 4_600_000
    task.agreed_price = 3_400_000
    task.status = TaskStatus.ACCEPTED
    store.save()
    with _fee_env("on"):
        send(client, 21, "Здравствуйте, какая цена?")
        event = send(client, 21, "оплатить")
        # The payment line is localized here; the deal card after it comes
        # from bot.seller.buyer_ping_text (outside this file's scope).
        assert event.responses[0].startswith(STRINGS["ru"]["pay_success"])
        assert task.paid is True

        event = send(client, 22, "PAY")
        assert event.responses == [STRINGS["uz"]["no_unpaid_deal"]]


def test_ping_localized_fee_modes():
    from bot.seller import buyer_ping_text
    fd, path = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    os.unlink(path)
    store = TaskStore(path)
    task = store.create(buyer_id=42, item="iPhone 13", max_price=3_500_000,
                        seller="@seller")
    task.listing_price = 4_600_000
    task.agreed_price = 3_400_000
    task.status = TaskStatus.ACCEPTED

    with _fee_env("off"):
        en = buyer_ping_text(task, None, lang="en")
        ru = buyer_ping_text(task, None, lang="ru")
        uz = buyer_ping_text(task, None, lang="uz")
        assert "Savings 1 200 000." in en and "free for buyers" in en
        assert "Экономия 1 200 000." in ru and "бесплатен" in ru
        assert "Tejash 1 200 000." in uz and "bepul" in uz
        for text in (en, ru, uz):
            assert "@seller" in text
            assert "PAY" not in text and "10%" not in text
            low = text.lower()
            assert "commission" not in low and "komissiya" not in low
            assert "комисси" not in low
        assert "hidden" not in en.lower()
        assert "yashirin" not in uz.lower()
        assert "скрыт" not in ru.lower()

    with _fee_env("on"):
        en = buyer_ping_text(task, None, lang="en")
        ru = buyer_ping_text(task, None, lang="ru")
        uz = buyer_ping_text(task, None, lang="uz")
        assert "hidden until payment" in en and "Reply PAY" in en
        assert "commission (10%) 120 000" in en
        assert "скрыт до оплаты" in ru and "комиссия (10%) 120 000" in ru
        assert "to'lovgacha yashirin" in uz and "komissiya (10%) 120 000" in uz
        task.paid = True
        en = buyer_ping_text(task, None, lang="en")
        assert "@seller" in en and "Contact revealed" in en

    task.status = TaskStatus.FILTER_FAIL
    with _fee_env("off"):
        for lang in LANGS:
            low = buyer_ping_text(task, None, lang=lang).lower()
            assert "commission" not in low and "komissiya" not in low
            assert "комисси" not in low
    with _fee_env("on"):
        assert "No commission." in buyer_ping_text(task, None, lang="en")
        assert "Komissiya yo'q." in buyer_ping_text(task, None, lang="uz")
        assert "Комиссии нет." in buyer_ping_text(task, None, lang="ru")


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items())
             if name.startswith("test_")]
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


def test_present_results_and_ping_localized():
    from search.agent import format_ranked
    assert "topilmadi" in format_ranked([], "iPhone 15", 500, lang="uz")
    assert "объявлений нет" in format_ranked([], "iPhone 15", 500, lang="ru")
    from bot.seller import buyer_ping_text
    from bot.store import HaggleTask, TaskStatus
    task = HaggleTask(buyer_id=0, seller="olx:x", item="Cobalt",
                      max_price=120_000_000, lang="uz")
    task.status = TaskStatus.WALKED_AWAY
    assert "kelishuv yo'q" in buyer_ping_text(task, None, lang="uz")
    assert "Сделки" in buyer_ping_text(task, None, lang="ru")
    assert "No deal" in buyer_ping_text(task, None, lang="en")
