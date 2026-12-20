"""Savdo AI haggle engine.

Pure Python, no dependencies. The engine is a small state machine that
negotiates with a seller on the buyer's behalf:

- It never offers above the buyer's max price (hard guardrail, enforced
  with min() on every offer and covered by tests).
- It concedes in shrinking steps toward the max. Round 4 is the final
  offer at the full max; if the seller still refuses, it walks away
  politely and reports the best seller price to the buyer.
- Questions it cannot answer (delivery, documents, meeting place,
  payment terms) trigger HANDOFF: the bot stops and pings the buyer
  instead of guessing.
- Replies mirror the seller's language: Uzbek, Russian, or English.
- Message wording can be rewritten by the Gemini layer
  (engine/gemini_writer.py); prices and states stay engine-decided.

The engine knows nothing about Telegram. `bot/seller.py` wires it to a
real seller chat; `demo.py` wires it to a simulated seller.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum

from .humanizer import humanize_message


class State(Enum):
    ASK_PRICE = "ASK_PRICE"
    COUNTER = "COUNTER"
    CONCEDE = "CONCEDE"
    ACCEPT = "ACCEPT"
    WALK_AWAY = "WALK_AWAY"
    HANDOFF = "HANDOFF"


TERMINAL_STATES = (State.ACCEPT, State.WALK_AWAY, State.HANDOFF)

LINES = {
    "uz": {
        "open": "Assalomu alaykum, bu hali sotiladimi? Narxi qancha?",
        "counter": "Yaxshi, lekin menga biroz qimmat. {x} ga bersangiz, hozir olaman.",
        "concede": "Mayli, {x} ga kelishaylik, oxirgi narx shu.",
        "accept": "Kelishdik, {x}. Qachon ko'rishamiz?",
        "walk": "Tushundim, rahmat. Agar narx tushsa, yozing.",
        "scam_refuse": "Kechirasiz, oldindan to'lov qilmayman. Pulni faqat uchrashuvda, tovarni tekshirgandan keyin beraman.",
        "clarify_price": "Kechirasiz, narxni aniq ayta olasizmi?",
        "ping": "Topdim: {item} {x} ga kelishildi. Sotuvchi bilan bog'laning.",
    },
    "ru": {
        "open": "Здравствуйте, ещё продаётся? Какая цена?",
        "counter": "Хорошо, но для меня дороговато. Отдадите за {x}, заберу сегодня.",
        "concede": "Давайте на {x} сойдёмся, это моя последняя цена.",
        "accept": "Договорились, {x}. Когда можно встретиться?",
        "walk": "Понял, спасибо. Если цена снизится, напишите.",
        "scam_refuse": "Извините, предоплату не делаю. Плачу только при встрече, после проверки товара.",
        "clarify_price": "Извините, уточните цену, пожалуйста.",
        "ping": "Нашёл: {item} договорились за {x}. Свяжитесь с продавцом.",
    },
    "en": {
        "open": "Hi, is this still for sale? How much is it?",
        "counter": "That's a bit high for me. Would you take {x}? I can buy today.",
        "concede": "Let's meet at {x}, that's my last price.",
        "accept": "Deal, {x}. When can we meet?",
        "walk": "Understood, thanks. Let me know if the price drops.",
        "scam_refuse": "Sorry, I don't do prepayment. I pay only at the meeting, after checking the item.",
        "clarify_price": "Sorry, could you confirm the price?",
        "ping": "Found it: {item} agreed at {x}. Message the seller.",
    },
}

# Latin-script markers for language mirroring. Cyrillic is Russian.
_UZ_MARKERS = (
    "assalomu", "alaykum", "narx", "qancha", "sotiladimi", "sotiladi",
    "kelish", "rahmat", "yaxshi", "so'm", "ming", "aka", "kerak",
    "beraman", "yozing", "hali", "bormi", "oxirgi", "o'", "g'",
    "tushundim", "mayli", "qimmat", "arzon",
)
_EN_MARKERS = (
    "hello", "hi ", "hey", "price", "how much", "still available",
    "for sale", "thanks", "thank you", "please", "would you",
    "can you", "today", "sell",
)

# Seller questions the bot must not answer on its own: delivery,
# documents, meeting place, payment terms. Any hit -> HANDOFF.
HANDOFF_WORDS = [
    "доставка", "yetkaz", "документ", "hujjat", "встреч", "uchrash",
    "адрес", "manzil", "оплата", "to'lov", "tolov", "карта", "karta",
    "налич", "naqd", "рассроч", "rassrochka", "перевод", "o'tkazma",
]

_MLN_WORDS = ("mln", "млн", "million", "миллион", "mln.", "млн.")
_THOUSAND_WORDS = ("ming", "тыс", "тысяч")


def fmt(n: int) -> str:
    """3500000 -> '3 500 000' (how prices are written locally)."""
    return f"{n:,}".replace(",", " ")


# Phone-shaped digit runs ("90 123 45 67", "+998 90 123 45 67") are
# contact details, never prices. They are stripped before price
# extraction so a seller sharing a number cannot set the price.
_PHONE_SHAPE_RE = re.compile(
    r"\+\d[\d\s\-()]{7,}\d"
    r"|(?:\+?998[\s\-]?)?\b\d{2}[\s\-]\d{3}[\s\-]\d{2}[\s\-]\d{2}\b"
    r"|\b998\d{9}\b"
)

_PRICE_MARKER_RE = re.compile(
    r"narx|цена|цену|price|mln|млн|ming|тыс|so['ʼ’]?m|сум|beraman|отдам|продам|ga ber|som\b"
)


def parse_price(text: str) -> int | None:
    """Extract a UZS price from free seller text.

    Handles the ways sellers actually write prices:
    "3 500 000", "3500000", "3.5 mln", "3,5 млн", "105 mln",
    "500 ming", "Цена 125 000 000". Returns None when no price found.

    Hardening (round 3 adversarial sweep): phone-shaped numbers are
    stripped first (a seller's phone number is not a price), a bare
    model year ("2024 yil") is not a price, and a minus-signed amount
    is not a price.
    """
    if not text:
        return None
    low = text.lower().replace("\u00a0", " ")
    low = _PHONE_SHAPE_RE.sub(" ", low)

    # "3.5 mln" / "3,5 млн" / "105 mln" style.
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:mln|млн|million|миллион)\b", low)
    if m and not _minus_before(low, m.start(1)):
        return int(float(m.group(1).replace(",", ".")) * 1_000_000)
    # "500 ming" / "500 тыс" style.
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:ming|тыс|тысяч)\b", low)
    if m and not _minus_before(low, m.start(1)):
        return int(float(m.group(1).replace(",", ".")) * 1_000)

    # Plain numbers, possibly space-grouped: "3 500 000", "3500000".
    # Take the largest plausible digit run (with internal spaces).
    has_marker = bool(_PRICE_MARKER_RE.search(low))
    best = None
    for m in re.finditer(r"\d[\d ]*\d|\d", low):
        cand = m.group(0)
        digits = cand.replace(" ", "")
        if len(digits) < 4:  # ignore counts, phone fragments
            continue
        if _minus_before(low, m.start()):
            continue
        value = int(digits)
        # A bare 4-digit year is a model year, not a price, unless
        # the text actually talks about price ("narxi 2024" stays
        # implausible either way; the FSM floor guard clarifies).
        if len(digits) == 4 and 1900 <= value <= 2099 and not has_marker:
            continue
        if best is None or value > best:
            best = value
    return best


def _minus_before(text: str, start: int) -> bool:
    """True when a '-' or unicode minus directly precedes position."""
    i = start - 1
    while i >= 0 and text[i] == " ":
        i -= 1
    return i >= 0 and text[i] in "-−–"


# ------------------------------------------------------------------ scams

# Prepayment demands: money before the goods change hands. Strong
# markers are scams in any phrasing; weak card-transfer imperatives
# are scams unless phrased as a payment-method question ("karta
# orqali bo'ladimi?" asks about method, it does not demand money).
_SCAM_STRONG_RES = (
    re.compile(r"oldindan\s*(to['ʼ’]?lov|tolov|yubor|tashla|o['ʼ’]?tkaz|ber|pul)"),
    re.compile(r"oldindan\s+\d"),
    re.compile(r"pulni\s*oldin|oldin\s*pul|avval\s*pul|avval\s*to['ʼ’]?la"),
    re.compile(r"\b(avans|zakalat)\b|аванс|задаток|предоплат\w*"),
    re.compile(r"сначала\s*деньги|оплата\s*впер[её]д|скинь\s*на\s*карту|переведи\s*на\s*карту"),
    re.compile(r"prepayment|pay\s*(in\s*)?advance|deposit\s*first|pay\s*first|send\s*(the\s*)?money\s*first|wire\s*(the\s*)?money|card\s*transfer\s*first"),
    re.compile(r"(oldin|avval|сначала|first).{0,25}(kartaga|на\s*карту|pul|деньги|money)"),
    re.compile(r"(kartaga|на\s*карту).{0,25}(oldin|avval|сначала|first)"),
)
_SCAM_WEAK_RES = (
    re.compile(r"kartaga\s*(tashla|yubor|o['ʼ’]?tkaz|otkaz)"),
    re.compile(r"karta\s*orqali\s*(yubor|tashla|o['ʼ’]?tkaz|otkaz)"),
    re.compile(r"(скинь|переведи|переведите).{0,15}карт"),
)
_SCAM_QUESTION_GUARD_RE = re.compile(
    r"bo['ʼ’]?ladimi|boladimi|mumkinmi|можно\s*ли|можно\?|ok\?|bo['ʼ’]?ladi\?"
)


def detect_prepayment_scam(text: str) -> bool:
    """True when a seller message demands money before inspection.

    Covers Uzbek (oldindan to'lov, avans, zakalat, kartaga tashlang),
    Russian (предоплата, задаток, скинь на карту) and English
    (deposit first, pay in advance). A payment-method question
    ("karta orqali bo'ladimi?", "оплата как будет?") is not a scam.
    """
    low = (text or "").lower().replace("\u00a0", " ")
    if not low.strip():
        return False
    if any(rx.search(low) for rx in _SCAM_STRONG_RES):
        return True
    if _SCAM_QUESTION_GUARD_RE.search(low):
        return False
    return any(rx.search(low) for rx in _SCAM_WEAK_RES)


_FINAL_PRICE_RE = re.compile(
    r"oxirgisi|oxirgi\s*narx|yakuniy|final\s*price|last\s*price|"
    r"последн\w*\s*(?:слово|цена)|окончательн\w*\s*цена|"
    r"меньше\s*не\s*(?:отдам|будет)|arzon\s*bermayman|tushmayman",
    re.I,
)


def _seller_says_final(text: str) -> bool:
    """True when the seller names their price as final ("oxirgisi").

    A final sub-budget price is accepted at once: countering a
    stated final price only risks losing a deal already inside the
    buyer's budget.
    """
    return bool(_FINAL_PRICE_RE.search(text or ""))


def plausible_seller_price(price: int | None, buyer_max: int) -> bool:
    """A seller price the agent may treat as a real counter.

    Prices under 5% of the buyer max (or under 10 000 so'm) are
    misparses (mileage, year, battery) or bait, never a counter to
    accept. The caller clarifies instead of agreeing.
    """
    if not price or price <= 0:
        return False
    floor = max(10_000, int(buyer_max * 0.05))
    return price >= floor


def detect_lang(text: str, default: str = "uz") -> str:
    """Cyrillic -> Russian, Uzbek markers -> Uzbek, English markers ->
    English, otherwise the default. Mirrors the seller's language."""
    if not text:
        return default
    cyr = sum(1 for ch in text if "\u0400" <= ch <= "\u04ff")
    if cyr >= 2:
        return "ru"
    low = " " + text.lower() + " "
    uz_hits = sum(1 for m in _UZ_MARKERS if m in low)
    en_hits = sum(1 for m in _EN_MARKERS if m in low)
    if uz_hits and uz_hits >= en_hits:
        return "uz"
    if en_hits:
        return "en"
    return default


@dataclass
class HaggleEngine:
    item: str
    max_price: int
    lang: str = "uz"
    state: State = State.ASK_PRICE
    rounds: int = 0
    stuck: int = 0
    my_offer: int = 0
    best_seller_price: int | None = None
    log: list = field(default_factory=list)

    def __post_init__(self):
        if self.max_price <= 0:
            raise ValueError("max_price must be positive")
        if self.lang not in LINES:
            self.lang = "uz"

    # -- helpers -----------------------------------------------------

    def _offer(self, value: int) -> int:
        """Hard guardrail: an offer can never exceed the buyer's max."""
        self.my_offer = min(value, self.max_price)
        return self.my_offer

    def say(self, key: str, x: int | None = None) -> str:
        text = LINES[self.lang][key]
        if x is not None:
            text = text.format(x=fmt(x))
        # Human voice layer: casual wording only. The offer in `x`
        # was already clamped by _offer(); the humanizer preserves
        # numbers exactly, so price decisions never change here.
        text = humanize_message(text, language=self.lang)
        self.log.append(("bot", text))
        return text

    def _ping(self, text: str) -> str:
        self.log.append(("ping", text))
        return text

    # -- conversation ------------------------------------------------

    def start(self) -> str:
        """Opening message to the seller."""
        return self.say("open")

    def reply(self, seller_text: str, seller_price: int | None = None):
        """Feed one seller message.

        Returns (bot_text_or_None, state, buyer_ping_or_None).
        When seller_price is None it is parsed from seller_text.
        """
        if self.state in TERMINAL_STATES:
            return None, self.state, None

        low = (seller_text or "").lower()
        self.log.append(("seller", seller_text))

        # Prepayment scam: refuse politely, warn the buyer, never
        # treat the deposit amount as a price and never agree.
        if detect_prepayment_scam(seller_text):
            self.state = State.HANDOFF
            text = self.say("scam_refuse")
            ping = self._ping(
                "SCAM WARNING: the seller asks for prepayment before "
                f"inspection: '{seller_text}' Do not send any money. "
                "The agent refused prepayment and stopped; pay only at "
                "a meeting after checking the item."
            )
            return text, self.state, ping

        if any(w in low for w in HANDOFF_WORDS):
            # Handoff is for questions the bot must not guess at. A
            # statement that merely mentions documents/payment while
            # naming a price is a counter (price decides, mirroring
            # the seller FSM); a specs statement with no price gets
            # a polite price ask, not a dead conversation.
            probe = seller_price if seller_price is not None else parse_price(seller_text)
            question_like = "?" in (seller_text or "") or any(
                w in low for w in ("qachon", "qayer", "qanday", "qancha",
                                   "сколько", "когда", "где", "как", "можно",
                                   "when", "where", "how", "can you"))
            if probe is not None and plausible_seller_price(probe, self.max_price):
                seller_price = probe
            elif question_like:
                self.state = State.HANDOFF
                ping = self._ping(f"Seller asks: '{seller_text}' Buyer, your call.")
                return None, self.state, ping
            else:
                return self.say("clarify_price"), self.state, None

        if seller_price is None:
            seller_price = parse_price(seller_text)
        if seller_price is None:
            return None, self.state, None
        if not plausible_seller_price(seller_price, self.max_price):
            # Mileage/year/battery numbers and bait prices are not
            # counters: ask for the real price instead of agreeing.
            return self.say("clarify_price"), self.state, None

        if self.best_seller_price is None:
            self.best_seller_price = seller_price
        else:
            self.best_seller_price = min(self.best_seller_price, seller_price)

        if seller_price <= self.max_price:
            # A counter under the max is not automatically a deal
            # (judge-simulation finding, Dec 20): accepting the first
            # sub-budget counter leaves the buyer's money on the
            # table. Accept at once only when the seller meets our
            # standing offer, names a final price, or comes under
            # the max after our final offer. Otherwise counter with
            # the next ladder offer, which is always below the
            # seller's price (or we accept theirs instead).
            if (self.my_offer and seller_price <= self.my_offer) \
                    or _seller_says_final(seller_text) \
                    or self.my_offer >= self.max_price \
                    or self.rounds >= 3:
                return self._accept(seller_price)
            nxt = self._next_offer_value()
            if nxt >= seller_price:
                return self._accept(seller_price)
            self.rounds += 1
            self.state = State.COUNTER if self.rounds == 1 else State.CONCEDE
            key = "counter" if self.rounds == 1 else "concede"
            return self.say(key, self._offer(nxt)), self.state, None

        self.rounds += 1

        if self.rounds == 1:
            self.state = State.COUNTER
            return self.say("counter", self._offer(int(self.max_price * 0.75))), self.state, None

        # Round 4 is the final offer: the full max, take it or leave it.
        if self.rounds == 4:
            self.state = State.CONCEDE
            return self.say("concede", self._offer(self.max_price)), self.state, None

        # Seller refused the final offer: walk away politely.
        if self.rounds > 4:
            return self._walk_away()

        # Concede in shrinking steps toward max, never above it.
        gap = self.max_price - self.my_offer
        step = gap // 2
        if step == 0:
            self.stuck += 1
        else:
            self._offer(self.my_offer + step)
        if self.stuck >= 1:
            return self._walk_away()
        self.state = State.CONCEDE
        return self.say("concede", self.my_offer), self.state, None

    def _accept(self, seller_price: int):
        self.state = State.ACCEPT
        text = self.say("accept", seller_price)
        ping = self._ping(
            LINES[self.lang]["ping"].format(item=self.item, x=fmt(seller_price))
        )
        return text, self.state, ping

    def _next_offer_value(self) -> int:
        """Next ladder offer against a sub-budget counter.

        First offer 75% of max, then halfway steps toward the max,
        then the max itself. Always <= max_price.
        """
        if not self.my_offer:
            return int(self.max_price * 0.75)
        gap = self.max_price - self.my_offer
        if gap <= 0:
            return self.max_price
        return self.my_offer + max(1, gap // 2)

    def _walk_away(self):
        self.state = State.WALK_AWAY
        text = self.say("walk")
        ping = self._ping(
            f"No deal. Best seller price {fmt(self.best_seller_price)}, "
            f"your max {fmt(self.max_price)}. Buyer decides."
        )
        return text, self.state, ping


class SimulatedSeller:
    """Demo seller: starts high, meets the bot partway.

    Used by demo.py and the tests. Swap for a real Telegram chat in
    bot/seller.py. `floor` is the lowest price the seller accepts.
    """

    def __init__(self, ask: int, floor: int, lang: str = "uz"):
        self.ask, self.floor, self.lang, self.price = ask, floor, lang, ask

    def respond(self, bot_text: str | None):
        if bot_text is None:
            return "", None
        # Offer markers in both template and humanized spellings
        # (kelishaylik -> keliwaylik, meet at -> can do).
        if any(k in bot_text for k in ("kelishaylik", "keliwaylik", "сойдёмся",
                                        "bersangiz", "Отдадите", "отдадите",
                                        "Would you take", "would you take",
                                        "meet at", "Can do", "can do")):
            offer = parse_price(bot_text) or 0
            if offer >= self.floor:
                self.price = offer  # seller takes an offer at or above floor
            else:
                self.price = max(self.floor, self.price - int((self.price - self.floor) * 0.6))
        words = {
            "uz": f"Narxi {fmt(self.price)}",
            "ru": f"Цена {fmt(self.price)}",
            "en": f"Price is {fmt(self.price)}",
        }
        return words[self.lang], self.price


def run_haggle(item: str, max_price: int, ask: int, floor: int, lang: str, max_turns: int = 10):
    """Run one full simulated haggle. Returns (engine, transcript_lines)."""
    engine = HaggleEngine(item=item, max_price=max_price, lang=lang)
    seller = SimulatedSeller(ask=ask, floor=floor, lang=lang)
    lines = [f"=== {item} | buyer max {fmt(max_price)} | seller ask {fmt(ask)} | lang {lang} ==="]
    text = engine.start()
    lines.append(f"BOT:    {text}")
    for _ in range(max_turns):
        s_text, s_price = seller.respond(text)
        if s_text:
            lines.append(f"SELLER: {s_text}")
        text, state, ping = engine.reply(s_text, s_price)
        if text:
            lines.append(f"BOT:    {text}   [{state.value}]")
        if ping:
            lines.append(f"PING:   {ping}")
            break
        if state in TERMINAL_STATES:
            break
    return engine, lines
