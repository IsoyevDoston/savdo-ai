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
        "ping": "Topdim: {item} {x} ga kelishildi. Sotuvchi bilan bog'laning.",
    },
    "ru": {
        "open": "Здравствуйте, ещё продаётся? Какая цена?",
        "counter": "Хорошо, но для меня дороговато. Отдадите за {x}, заберу сегодня.",
        "concede": "Давайте на {x} сойдёмся, это моя последняя цена.",
        "accept": "Договорились, {x}. Когда можно встретиться?",
        "walk": "Понял, спасибо. Если цена снизится, напишите.",
        "ping": "Нашёл: {item} договорились за {x}. Свяжитесь с продавцом.",
    },
    "en": {
        "open": "Hi, is this still for sale? How much is it?",
        "counter": "That's a bit high for me. Would you take {x}? I can buy today.",
        "concede": "Let's meet at {x}, that's my last price.",
        "accept": "Deal, {x}. When can we meet?",
        "walk": "Understood, thanks. Let me know if the price drops.",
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


def parse_price(text: str) -> int | None:
    """Extract a UZS price from free seller text.

    Handles the ways sellers actually write prices:
    "3 500 000", "3500000", "3.5 mln", "3,5 млн", "105 mln",
    "500 ming", "Цена 125 000 000". Returns None when no price found.
    """
    if not text:
        return None
    low = text.lower().replace("\u00a0", " ")

    # "3.5 mln" / "3,5 млн" / "105 mln" style.
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:mln|млн|million|миллион)\b", low)
    if m:
        return int(float(m.group(1).replace(",", ".")) * 1_000_000)
    # "500 ming" / "500 тыс" style.
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:ming|тыс|тысяч)\b", low)
    if m:
        return int(float(m.group(1).replace(",", ".")) * 1_000)

    # Plain numbers, possibly space-grouped: "3 500 000", "3500000".
    # Take the longest digit run (with internal spaces) in the text.
    candidates = re.findall(r"\d[\d ]*\d|\d", low)
    best = None
    for cand in candidates:
        digits = cand.replace(" ", "")
        if len(digits) < 4:  # ignore years, counts, phone fragments
            continue
        value = int(digits)
        if best is None or value > best:
            best = value
    return best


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

        if any(w in low for w in HANDOFF_WORDS):
            self.state = State.HANDOFF
            ping = self._ping(f"Seller asks: '{seller_text}' Buyer, your call.")
            return None, self.state, ping

        if seller_price is None:
            seller_price = parse_price(seller_text)
        if seller_price is None:
            return None, self.state, None

        if self.best_seller_price is None:
            self.best_seller_price = seller_price
        else:
            self.best_seller_price = min(self.best_seller_price, seller_price)

        if seller_price <= self.max_price:
            self.state = State.ACCEPT
            text = self.say("accept", seller_price)
            ping = self._ping(
                LINES[self.lang]["ping"].format(item=self.item, x=fmt(seller_price))
            )
            return text, self.state, ping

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
