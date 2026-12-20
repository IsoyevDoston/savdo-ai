"""Seller-reply state machine for Savdo AI.

Pure Python, no Telegram/network imports. `bot/seller.py` owns the
transport; this module owns what a seller reply *means* and what the
buyer agent may say next:

- Classifies a seller reply as accept / counter (price extracted) /
  refuse / opt-out / question / unclear, in Uzbek, Russian, English.
- Price decisions are made here, in code. Every outgoing offer is
  clamped with min(offer, buyer_max); no path can offer above the
  buyer's max, whatever the seller (or a relayed buyer answer) says.
- Counter above max: concede in shrinking steps, then ONE final
  offer at the max, then a polite walk-away. A firm ("no haggling")
  counter above max gets the polite walk-away immediately.
- Opt-out ("STOP", "YO'Q", "НЕТ", "kerak emas", "не надо", ...)
  closes the conversation at once: one short polite closing is
  sent, and no further message is ever produced for that seller.
- Seller questions the agent must not guess at (delivery, payment,
  documents, location, meeting, condition) park the conversation in
  `question_pending` and ping the buyer; `resume_with_answer()`
  relays the buyer's answer and returns to haggling.
- Unclear replies go to `clarifying`; after repeated unclear
  replies the conversation parks in `question_pending` instead of
  guessing.
- Silence: after `silence_followup_hours` (configurable) exactly
  ONE polite follow-up is produced (`silent_escalated`); a second
  silence window closes the conversation silently (`closed`).

Outgoing wording is built from templates below and passed through
engine/humanizer.humanize_message; the humanizer preserves numbers,
so wording never moves a price. Prices in seller text are parsed
with engine/haggle.parse_price ("3.5 mln", "3 500 000", ...).

States:
    awaiting_reply    opening sent, waiting for the seller
    clarifying        we asked the seller to clarify something
    haggling          price exchange in progress
    countered         seller countered above max, we countered back
    accepted          deal at or under buyer max (terminal)
    refused           seller refused / we walked away (terminal)
    opted_out         seller said stop (terminal, never write again)
    question_pending  seller question parked for the buyer
    silent_escalated  one silence follow-up sent, waiting again
    closed            second silence / conversation ended (terminal)
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum

from .haggle import (
    detect_lang,
    detect_prepayment_scam,
    fmt,
    parse_price,
    plausible_seller_price,
)
from .humanizer import humanize_message

SUPPORTED_LANGS = ("uz", "ru", "en")


class SellerState(Enum):
    AWAITING_REPLY = "awaiting_reply"
    CLARIFYING = "clarifying"
    HAGGLING = "haggling"
    COUNTERED = "countered"
    ACCEPTED = "accepted"
    REFUSED = "refused"
    OPTED_OUT = "opted_out"
    QUESTION_PENDING = "question_pending"
    SILENT_ESCALATED = "silent_escalated"
    CLOSED = "closed"


TERMINAL_SELLER_STATES = (
    SellerState.ACCEPTED,
    SellerState.REFUSED,
    SellerState.OPTED_OUT,
    SellerState.CLOSED,
)


class ReplyKind(Enum):
    ACCEPT = "accept"
    COUNTER = "counter"
    REFUSE = "refuse"
    OPT_OUT = "opt_out"
    QUESTION = "question"
    UNCLEAR = "unclear"
    SCAM_PREPAYMENT = "scam_prepayment"


@dataclass
class Classification:
    kind: ReplyKind
    price_uzs: int | None = None      # seller price extracted, if any
    question_topic: str | None = None  # delivery/payment/... when QUESTION
    is_firm: bool = False              # seller says price is final
    sold: bool = False                 # item already sold
    language: str = "uz"
    reason: str = ""                   # which rule matched (for logs/tests)


@dataclass
class ConversationContext:
    """Everything the FSM needs to decide prices. All money in UZS."""

    buyer_max: int
    current_offer: int | None = None   # last offer we sent (<= buyer_max)
    listing_price: int | None = None   # seller ask from the listing
    language: str = "uz"               # uz / ru / en
    item: str = ""
    seller_last_price: int | None = None
    offers_made: int = 0
    final_offer_sent: bool = False
    clarify_attempts: int = 0
    silence_followups_sent: int = 0
    agreed_price: int | None = None
    last_activity_at: datetime | None = None  # last message either way

    def __post_init__(self):
        if self.buyer_max <= 0:
            raise ValueError("buyer_max must be positive")
        if self.language not in SUPPORTED_LANGS:
            self.language = "uz"
        if self.current_offer is not None:
            # Guardrail at the door: a context can never carry an
            # offer above the buyer max into the machine.
            self.current_offer = min(self.current_offer, self.buyer_max)
            if self.offers_made == 0:
                self.offers_made = 1


@dataclass
class FSMResult:
    state: SellerState
    previous_state: SellerState
    classification: Classification | None = None
    outgoing_text: str | None = None    # humanized, ready to send
    raw_text: str | None = None         # template before humanizing
    offer_uzs: int | None = None        # offer inside outgoing_text
    agreed_price_uzs: int | None = None
    seller_price_uzs: int | None = None
    ping_buyer: str | None = None
    question_topic: str | None = None
    price_guard_applied: bool = False   # a >max price was kept out
    language: str = "uz"
    reason: str = ""

    @property
    def should_send(self) -> bool:
        return bool(self.outgoing_text)

    @property
    def is_terminal(self) -> bool:
        return self.state in TERMINAL_SELLER_STATES

    def to_dict(self) -> dict:
        return {
            "state": self.state.value,
            "previous_state": self.previous_state.value,
            "classification": self.classification.kind.value if self.classification else None,
            "outgoing_text": self.outgoing_text,
            "offer_uzs": self.offer_uzs,
            "agreed_price_uzs": self.agreed_price_uzs,
            "seller_price_uzs": self.seller_price_uzs,
            "ping_buyer": self.ping_buyer,
            "question_topic": self.question_topic,
            "price_guard_applied": self.price_guard_applied,
            "is_terminal": self.is_terminal,
            "language": self.language,
            "reason": self.reason,
        }


# ------------------------------------------------------------------ wording
# Templates are written plain; humanize_message() casualizes them.
# {x} is always a code-decided price (fmt of an offer <= buyer_max,
# or an agreed seller price <= buyer_max).

LINES = {
    "uz": {
        "open": "Assalomu alaykum, bu hali sotiladimi? Narxi qancha?",
        "counter": "Yaxshi, lekin menga biroz qimmat. {x} ga bersangiz, hozir olaman.",
        "final": "Mayli, {x} ga kelishaylik, oxirgi narx shu. Bundan ortiq bera olmayman.",
        "accept": "Kelishdik, {x}. Qachon ko'rishamiz?",
        "walk": "Tushundim, rahmat. Agar narx tushsa, yozing.",
        "scam_refuse": "Kechirasiz, oldindan to'lov qilmayman. Pulni faqat uchrashuvda, tovarni tekshirgandan keyin beraman.",
        "optout": "Tushundim, rahmat. Boshqa yozmayman.",
        "question_ack": "Yaxshi savol, aniqlashtirib yozaman. Bir daqiqa.",
        "clarify": "Kechirasiz, aniq tushunmadim. Narxni aniq ayta olasizmi?",
        "ask_price": "Yaxshi, rahmat. Narxi qancha bo'ladi?",
        "price_answer": "{x} ga olaman. Shu narxga kelishsak bo'ladimi?",
        "followup": "Salom, bu hali sotiladimi? Javobingizni kutaman.",
        "followup_offer": "Salom, {x} taklifim hali kuchda. Nima deysiz?",
    },
    "ru": {
        "open": "Здравствуйте, ещё продаётся? Какая цена?",
        "counter": "Хорошо, но для меня дороговато. Отдадите за {x}, заберу сегодня.",
        "final": "Давайте на {x} сойдёмся, это моя последняя цена. Больше не потяну.",
        "accept": "Договорились, {x}. Когда можно встретиться?",
        "walk": "Понял, спасибо. Если цена снизится, напишите.",
        "scam_refuse": "Извините, предоплату не делаю. Плачу только при встрече, после проверки товара.",
        "optout": "Понял, спасибо. Больше не напишу.",
        "question_ack": "Хороший вопрос, уточню и напишу. Минуту.",
        "clarify": "Извините, не совсем понял. Уточните цену, пожалуйста.",
        "ask_price": "Хорошо, спасибо. Какая будет цена?",
        "price_answer": "Могу взять за {x}. Подойдёт?",
        "followup": "Здравствуйте, ещё продаётся? Жду ваш ответ.",
        "followup_offer": "Здравствуйте, моё предложение {x} ещё в силе. Что скажете?",
    },
    "en": {
        "open": "Hi, is this still for sale? How much is it?",
        "counter": "That's a bit high for me. Would you take {x}? I can buy today.",
        "final": "Let's meet at {x}, that's my last price. I can't go higher.",
        "accept": "Deal, {x}. When can we meet?",
        "walk": "Understood, thanks. Let me know if the price drops.",
        "scam_refuse": "Sorry, I don't do prepayment. I pay only at the meeting, after checking the item.",
        "optout": "Understood, thanks. I won't message again.",
        "question_ack": "Good question, let me check and reply. One moment.",
        "clarify": "Sorry, I didn't quite get that. Could you confirm the price?",
        "ask_price": "Great, thanks. What would the price be?",
        "price_answer": "I can do {x}. Would that work?",
        "followup": "Hi, is this still for sale? Waiting for your reply.",
        "followup_offer": "Hi, my offer of {x} still stands. What do you think?",
    },
}


# --------------------------------------------------------------- word lists

_APOSTROPHES = "'‘’`ʼ"


def _normalize(text: str) -> str:
    low = (text or "").lower()
    for ap in _APOSTROPHES:
        low = low.replace(ap, "'")
    return re.sub(r"\s+", " ", low).strip()


# One-word opt-outs the seller FAQ teaches: STOP / YO'Q / НЕТ.
_STANDALONE_OPTOUT = {"stop", "yo'q", "yoq", "нет", "стоп", "no"}

_OPTOUT_PHRASES = (
    # English
    "stop messaging", "stop texting", "stop writing", "do not contact",
    "don't contact", "leave me alone", "unsubscribe", "no more messages",
    "quit messaging", "don't message", "do not message",
    # Uzbek (formal + casual spellings)
    "yo'q kerak emas", "yoq kerak emas", "kerak emas", "keragi yo'q",
    "keragi yoq", "yozmang", "yozavermang", "bezovta qilmang",
    "bezovta qilma", "to'xtat", "toxtat", "yozmay qo'ying", "spam",
    # Russian
    "не надо", "отстань", "отстаньте", "не пишите", "не пиши",
    "больше не пишите", "перестаньте писать", "хватит писать",
    "не беспокоить", "не беспокойте", "отписаться", "не тревожьте",
)

_SOLD_PHRASES = (
    "sotildi", "sotib ketishdi", "sotib ketdi", "allaqachon sotilgan",
    "продано", "уже продал", "уже продала", "уже продали", "продал уже",
    "already sold", "sold already", "it's sold", "it is sold",
)

_REFUSE_STRONG = (
    "sotmayman", "sotilmaydi", "sotmaymiz", "bermayman",
    "не продам", "не продаётся", "не продается", "не отдам",
    "not selling", "won't sell", "wont sell", "not for sale",
)

_FIRM_PHRASES = (
    "torg yo'q", "torg yoq", "savdo yo'q", "oxirgi narx", "oxirgisi",
    "kamiga bermayman",
    "kam bermayman", "narx tushmaydi", "торга нет", "торг нет",
    "последняя цена", "последнее слово", "цена окончательная",
    "окончательная цена",
    "не уступлю", "no haggling", "firm price", "final price",
    "last price", "price is firm", "no negotiation",
)

_ACCEPT_PHRASES = (
    # Uzbek
    "kelishdik", "kelishamiz", "roziman", "bo'ladi", "boladi",
    "mayli", "oling", "sotaman", "beraman", "yaxshi bo'ladi",
    # Russian
    "договорились", "договоримся", "согласен", "согласна", "согласны",
    "забирайте", "берите", "ладно", "продам за", "отдам за", "идёт", "идет",
    # English
    "deal", "agreed", "sounds good", "you can have it", "works for me",
    "i accept", "take it", "sold to you", "i'll take",
)

# Short affirmations count as accepting OUR offer only when an offer
# is on the table; alone with no offer they are just acknowledgements.
_ACCEPT_STANDALONE = {
    "ha", "ok", "okay", "yaxshi", "yaxwi", "да", "хорошо", "ок",
    "yes", "yeah", "sure", "fine",
}

_REFUSE_WEAK = (
    "bo'lmaydi", "bolmaydi", "не получится", "не выйдет", "no deal",
    "can't do", "cannot do", "won't do",
)

_QUESTION_TOPICS = {
    "delivery": (
        "yetkaz", "dostavka", "доставка", "достав", "привез", "привезти",
        "delivery", "deliver", "shipping", "yetkazib",
    ),
    "payment": (
        "to'lov", "tolov", "karta", "naqd", "payme", "click",
        "оплата", "оплатить", "карт", "налич", "рассроч", "перевод",
        "payment", "pay by", "card", "cash", "installment",
    ),
    "documents": (
        "hujjat", "notarius", "ishonchnoma", "документ", "нотариус",
        "доверенность", "documents", "paperwork",
    ),
    "location": (
        "qayer", "manzil", "qayerda", "qayerdasiz", "qaysi tuman",
        "где", "адрес", "откуда", "район", "location", "where",
        "address", "which district",
    ),
    "condition": (
        "holat", "batareya", "probeg", "yurgan", "kraska", "ochilgan",
        "состояние", "батарея", "пробег", "краск", "ремонт",
        "condition", "battery", "mileage", "damage", "repaired",
    ),
    "meeting": (
        "uchrash", "ko'rish", "koriw", "qachon kel", "kelolasizmi",
        "встреч", "встрет", "когда приедете", "приехать",
        "meet", "meeting", "when can you come",
    ),
    "price_offer": (
        "qancha berasiz", "qancha berasan", "qancha olasan", "nechpul ber",
        "сколько дадите", "сколько дашь", "вашу цену", "ваша цена",
        "how much will you pay", "your offer", "what is your offer",
        "how much can you pay",
    ),
}

_QUESTION_STARTERS = (
    "qachon", "qayer", "qanday", "qancha", "nechta", "kim", "nima",
    "сколько", "когда", "где", "как", "что", "можно", "когда",
    "when", "where", "how", "what", "can you", "could you", "do you",
)


def _contains(low: str, phrases) -> str | None:
    for phrase in phrases:
        if phrase in low:
            return phrase
    return None


def _contains_word(low: str, phrases) -> str | None:
    """Word-boundary phrase match. Keeps the question form
    "bo'ladimi?" (would it work?) from matching the accept word
    "bo'ladi" (okay), and "dealer" from matching "deal"."""
    for phrase in phrases:
        if re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", low):
            return phrase
    return None


# Characteristic vocabulary: a seller answering a clarification with
# specs ("Пробег 60 000, краска родная", "batareya 92%, 256 GB")
# must not have those numbers read as a price.
_CHAR_WORDS = (
    "batareya", "probeg", "yurgan", "kraska", "holat", "ochilgan",
    "avtomat", "mexanika", "benzin", "qora", "oq", "rang", "yil",
    "gb", "km", "foiz", "батарея", "пробег", "краск", "состояние",
    "автомат", "механика", "бензин", "год", "км", "цвет",
    "battery", "mileage", "condition", "automatic", "manual",
)
_PRICE_MARKERS = (
    "narx", "цена", "цену", "price", "mln", "млн",
    "so'm", "som", "сум", "beraman", "отдам", "продам", "ga ber",
)
# "109 ming km" / "132 тыс км" is mileage, not a price: the thousand
# words only count as price markers when no km context is present.
_THOUSAND_MARKERS = ("ming", "тыс")


def _is_characteristic_answer(text: str, price: int | None,
                              buyer_max: int) -> bool:
    """True when a clarifying-state reply carries item specs rather
    than a price: characteristic words present, no price markers,
    and any number in it is far below a plausible price."""
    low = _normalize(text)
    if _contains(low, _PRICE_MARKERS):
        return False
    if _contains(low, _THOUSAND_MARKERS) and not _contains(low, ("km", "км")):
        return False
    if price is not None and price >= buyer_max * 0.25:
        return False
    return bool(_contains(low, _CHAR_WORDS))


def classify_seller_reply(text: str, *, current_offer: int | None = None,
                          language: str = "uz") -> Classification:
    """Classify one seller reply. Pure; price math happens in the FSM.

    Precedence (safety first): sold/refuse-strong, opt-out,
    prepayment scam, firm price, non-price question, accept, price
    counter, weak refuse, unclear. A bare price is a counter; the
    FSM accepts it when it is at or under the buyer max. A scam
    deposit amount is never a price (price_uzs stays None).
    """
    raw = text or ""
    low = _normalize(raw)
    lang = detect_lang(raw, default=language if language in SUPPORTED_LANGS else "uz")
    price = parse_price(raw)
    stripped = low.strip(" .,!?…:;()\"«»")

    if not stripped:
        return Classification(ReplyKind.UNCLEAR, language=lang, reason="empty reply")

    hit = _contains(low, _SOLD_PHRASES)
    if hit:
        return Classification(ReplyKind.REFUSE, price_uzs=price, sold=True,
                              language=lang, reason=f"sold: {hit}")

    hit = _contains(low, _REFUSE_STRONG)
    if hit and price is None:
        return Classification(ReplyKind.REFUSE, language=lang,
                              reason=f"refuse: {hit}")

    if stripped in _STANDALONE_OPTOUT:
        return Classification(ReplyKind.OPT_OUT, language=lang,
                              reason=f"standalone opt-out: {stripped}")
    hit = _contains(low, _OPTOUT_PHRASES)
    if hit:
        return Classification(ReplyKind.OPT_OUT, language=lang,
                              reason=f"opt-out: {hit}")

    if detect_prepayment_scam(raw):
        return Classification(ReplyKind.SCAM_PREPAYMENT, language=lang,
                              reason="prepayment demand (scam)")

    firm_hit = _contains(low, _FIRM_PHRASES)
    if firm_hit and price is not None:
        return Classification(ReplyKind.COUNTER, price_uzs=price, is_firm=True,
                              language=lang, reason=f"firm counter: {firm_hit}")
    if firm_hit:
        return Classification(ReplyKind.REFUSE, is_firm=True, language=lang,
                              reason=f"firm refusal: {firm_hit}")
    hit = _contains(low, _REFUSE_STRONG)
    if hit:  # refuse-strong WITH a price: firm counter at that price
        return Classification(ReplyKind.COUNTER, price_uzs=price, is_firm=True,
                              language=lang, reason=f"firm counter: {hit}")

    # Questions: topic word + ("?" or a question starter), or a
    # price-offer question. A price in the text ("4 mln bo'ladimi?")
    # is a counter, not a question to park.
    topic = None
    for name, words in _QUESTION_TOPICS.items():
        if _contains(low, words):
            topic = name
            break
    is_question = "?" in raw or bool(_contains(low, _QUESTION_STARTERS))
    if topic == "price_offer" and (is_question or price is None):
        return Classification(ReplyKind.QUESTION, price_uzs=price,
                              question_topic="price_offer", language=lang,
                              reason="seller asks our offer")
    if topic and is_question and price is None:
        return Classification(ReplyKind.QUESTION, question_topic=topic,
                              language=lang, reason=f"question: {topic}")
    if topic and is_question and price is not None and topic != "price_offer":
        # "Yetkazish bilan 4 mln?" — price decides; topic rides along
        # for the buyer ping but the haggle continues.
        return Classification(ReplyKind.COUNTER, price_uzs=price,
                              question_topic=topic, language=lang,
                              reason=f"counter with {topic} mention")

    hit = _contains_word(low, _ACCEPT_PHRASES)
    if hit:
        return Classification(ReplyKind.ACCEPT, price_uzs=price, language=lang,
                              reason=f"accept: {hit}")
    if stripped in _ACCEPT_STANDALONE and current_offer:
        return Classification(ReplyKind.ACCEPT, language=lang,
                              reason=f"accepts current offer: {stripped}")

    if price is not None:
        return Classification(ReplyKind.COUNTER, price_uzs=price,
                              question_topic=topic, language=lang,
                              reason="seller price")

    hit = _contains(low, _REFUSE_WEAK)
    if hit:
        return Classification(ReplyKind.REFUSE, language=lang,
                              reason=f"refuse: {hit}")

    if is_question:
        return Classification(ReplyKind.QUESTION, question_topic=topic or "general",
                              language=lang, reason="general question")

    return Classification(ReplyKind.UNCLEAR, question_topic=topic,
                          language=lang, reason="no rule matched")


# --------------------------------------------------------------------- FSM

class SellerFSM:
    """Seller-reply state machine for one buyer task / one seller.

    Typical wiring (see bot/seller.py SellerConversation):
        fsm = SellerFSM(buyer_max=task.max_price, item=task.item,
                        listing_price=task.listing_price, language=lang)
        opening = fsm.opening_message()          # -> send to seller
        result = fsm.handle_reply(seller_text)   # per seller message
        if result.should_send: send(result.outgoing_text)
        if result.ping_buyer: notify_buyer(result.ping_buyer)
        result = fsm.tick()                      # periodic silence check
        result = fsm.resume_with_answer(text)    # buyer answered a question
    """

    def __init__(self, buyer_max: int | None = None, *,
                 context: ConversationContext | None = None,
                 current_offer: int | None = None,
                 listing_price: int | None = None,
                 language: str = "uz",
                 item: str = "",
                 silence_followup_hours: float = 24.0,
                 max_clarify_attempts: int = 2,
                 lock_language: bool = False,
                 clock=None):
        if context is not None:
            self.ctx = context
        else:
            if buyer_max is None:
                raise ValueError("buyer_max or context is required")
            self.ctx = ConversationContext(
                buyer_max=buyer_max, current_offer=current_offer,
                listing_price=listing_price, language=language, item=item,
            )
        self.state = SellerState.AWAITING_REPLY
        self.silence_followup_hours = float(silence_followup_hours)
        self.max_clarify_attempts = max(1, int(max_clarify_attempts))
        self.lock_language = lock_language
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self.pending_question: str | None = None
        self.pending_topic: str | None = None
        if self.ctx.last_activity_at is None:
            self.ctx.last_activity_at = self._clock()
        self.history: list[FSMResult] = []

    # -- helpers -----------------------------------------------------

    @property
    def buyer_max(self) -> int:
        return self.ctx.buyer_max

    @property
    def language(self) -> str:
        return self.ctx.language

    @property
    def is_terminal(self) -> bool:
        return self.state in TERMINAL_SELLER_STATES

    def _clamp(self, offer: int) -> int:
        """Hard guardrail: an offer can never exceed the buyer max."""
        return min(int(offer), self.ctx.buyer_max)

    def _say(self, key: str, offer: int | None = None) -> tuple[str, str, int | None]:
        """(raw, humanized, offer). Offer is clamped before wording."""
        clamped = self._clamp(offer) if offer is not None else None
        raw = LINES[self.ctx.language][key]
        if clamped is not None:
            raw = raw.format(x=fmt(clamped))
        return raw, humanize_message(raw, language=self.ctx.language), clamped

    def _result(self, previous, *, classification=None, raw=None, outgoing=None,
                offer=None, agreed=None, seller_price=None, ping=None,
                topic=None, guard=False, reason="") -> FSMResult:
        result = FSMResult(
            state=self.state, previous_state=previous,
            classification=classification, outgoing_text=outgoing,
            raw_text=raw, offer_uzs=offer, agreed_price_uzs=agreed,
            seller_price_uzs=seller_price, ping_buyer=ping,
            question_topic=topic, price_guard_applied=guard,
            language=self.ctx.language, reason=reason,
        )
        self.history.append(result)
        return result

    def _terminal_noop(self, previous, reason="already terminal") -> FSMResult:
        return self._result(previous, reason=reason)

    def _next_offer(self) -> tuple[int, bool]:
        """Next code-decided offer and whether it is the final one.

        75% of max first, one halfway concede, then the full max as
        the final offer (mirrors HaggleEngine's shrinking steps with
        a round-4 final). Always <= buyer_max by construction.
        """
        max_price = self.ctx.buyer_max
        current = self.ctx.current_offer
        if current is None or self.ctx.offers_made == 0:
            return self._clamp(int(max_price * 0.75)), False
        if current >= max_price or self.ctx.offers_made >= 2:
            return max_price, True
        step = (max_price - current) // 2
        nxt = current + step if step > 0 else max_price
        return self._clamp(nxt), nxt >= max_price

    def _accept(self, previous, classification, agreed: int) -> FSMResult:
        agreed = self._clamp(agreed)
        self.ctx.agreed_price = agreed
        self.ctx.seller_last_price = agreed
        self.state = SellerState.ACCEPTED
        raw, text, _ = self._say("accept", offer=agreed)
        ping = (
            f"Deal: {self.ctx.item or 'item'} agreed at {fmt(agreed)} "
            f"(your max {fmt(self.ctx.buyer_max)}). "
            "Arrange the meeting and inspection with the seller; "
            "pay the seller directly."
        )
        return self._result(previous, classification=classification, raw=raw,
                            outgoing=text, offer=agreed, agreed=agreed,
                            seller_price=agreed, ping=ping,
                            reason="accepted at or under buyer max")

    def _walk_away(self, previous, classification, reason: str) -> FSMResult:
        self.state = SellerState.REFUSED
        raw, text, _ = self._say("walk")
        best = self.ctx.seller_last_price
        best_txt = fmt(best) if best else "unknown"
        ping = (
            f"No deal on {self.ctx.item or 'item'}. Best seller price "
            f"{best_txt}, your max {fmt(self.ctx.buyer_max)}. "
            "The agent thanked the seller and left."
        )
        return self._result(previous, classification=classification, raw=raw,
                            outgoing=text, seller_price=best, ping=ping,
                            reason=reason)

    # -- opening / clarification --------------------------------------

    def opening_message(self, clarify_fields: list | None = None) -> FSMResult:
        """First message to the seller. With clarify_fields, asks the
        seller to confirm characteristics first (state clarifying)."""
        previous = self.state
        if self.is_terminal:
            return self._terminal_noop(previous)
        self.ctx.last_activity_at = self._clock()
        if clarify_fields:
            self.state = SellerState.CLARIFYING
            self.ctx.clarify_attempts += 1
            fields = ", ".join(str(f) for f in clarify_fields)
            raw_templates = {
                "uz": f"Assalomu alaykum, e'loningizni ko'rdim. {fields} haqida aniq ayta olasizmi?",
                "ru": f"Здравствуйте, видел ваше объявление. Уточните, пожалуйста: {fields}?",
                "en": f"Hi, I saw your listing. Could you confirm: {fields}?",
            }
            raw = raw_templates[self.ctx.language]
            text = humanize_message(raw, language=self.ctx.language)
            return self._result(previous, raw=raw, outgoing=text,
                                reason="clarification opening")
        self.state = SellerState.AWAITING_REPLY
        raw, text, _ = self._say("open")
        return self._result(previous, raw=raw, outgoing=text, reason="opening")

    # -- seller replies -------------------------------------------------

    def handle_reply(self, text: str, *, now: datetime | None = None) -> FSMResult:
        """Feed one seller message; returns what to send / ping."""
        previous = self.state
        if self.is_terminal:
            # Accepted/refused/opted_out/closed: never write again.
            return self._terminal_noop(previous)

        self.ctx.last_activity_at = now or self._clock()
        self.ctx.silence_followups_sent = 0  # seller is alive again

        classification = classify_seller_reply(
            text, current_offer=self.ctx.current_offer,
            language=self.ctx.language)
        if not self.lock_language:
            self.ctx.language = classification.language
        price = classification.price_uzs

        if classification.kind is ReplyKind.SCAM_PREPAYMENT:
            # Refuse prepayment, warn the buyer, close. The deposit
            # amount is never a price and never agreed.
            self.state = SellerState.REFUSED
            raw, out, _ = self._say("scam_refuse")
            ping = (
                "SCAM WARNING: the seller of "
                f"{self.ctx.item or 'item'} asks for prepayment before "
                f"inspection: \"{text}\" Do not send any money. The "
                "agent refused prepayment and closed the conversation; "
                "pay only at a meeting after checking the item."
            )
            return self._result(previous, classification=classification,
                                raw=raw, outgoing=out, ping=ping,
                                guard=True,
                                reason="prepayment scam blocked; refused and closed")

        if previous is SellerState.CLARIFYING and classification.kind in (
                ReplyKind.COUNTER, ReplyKind.UNCLEAR) and \
                _is_characteristic_answer(text, price, self.ctx.buyer_max):
            # Seller answered our clarification with specs; numbers
            # like mileage ("60 000") are not a price. Ask the price.
            self.state = SellerState.HAGGLING
            raw, out, _ = self._say("ask_price")
            return self._result(previous, classification=classification,
                                raw=raw, outgoing=out,
                                topic=classification.question_topic,
                                reason="clarification answered; asking price")
        if price is not None and classification.kind in (
                ReplyKind.COUNTER, ReplyKind.ACCEPT) and \
                not plausible_seller_price(price, self.ctx.buyer_max):
            # A year, mileage or bait number is not a counter. Ask
            # for the real price; never agree at a misparsed number.
            return self._clarify(previous, classification,
                                 "implausible seller price; asking to confirm")
        if price is not None:
            prev_best = self.ctx.seller_last_price
            self.ctx.seller_last_price = (
                price if prev_best is None else min(prev_best, price))

        kind = classification.kind

        if kind is ReplyKind.OPT_OUT:
            self.state = SellerState.OPTED_OUT
            raw, out, _ = self._say("optout")
            ping = (f"The seller of {self.ctx.item or 'item'} asked to stop "
                    "messages. Conversation closed; no further messages "
                    "will be sent.")
            return self._result(previous, classification=classification,
                                raw=raw, outgoing=out, ping=ping,
                                reason="opt-out: closing once, then silence")

        if kind is ReplyKind.REFUSE:
            reason = "item already sold" if classification.sold else "seller refused"
            return self._walk_away(previous, classification, reason)

        if kind is ReplyKind.QUESTION:
            if classification.question_topic == "price_offer":
                offer, is_final = self._next_offer()
                self.ctx.current_offer = offer
                self.ctx.offers_made += 1
                self.ctx.final_offer_sent = self.ctx.final_offer_sent or is_final
                self.state = SellerState.HAGGLING
                raw, out, offer = self._say("price_answer", offer=offer)
                return self._result(previous, classification=classification,
                                    raw=raw, outgoing=out, offer=offer,
                                    topic="price_offer",
                                    reason="answered with code-decided offer")
            self.state = SellerState.QUESTION_PENDING
            self.pending_question = text
            self.pending_topic = classification.question_topic
            raw, out, _ = self._say("question_ack")
            ping = (f"The seller of {self.ctx.item or 'item'} asks: "
                    f"\"{text}\" ({classification.question_topic}). "
                    "The agent stopped instead of guessing. Your call.")
            return self._result(previous, classification=classification,
                                raw=raw, outgoing=out, ping=ping,
                                topic=classification.question_topic,
                                reason="question parked for buyer")

        if kind is ReplyKind.ACCEPT:
            agreed = price
            if agreed is None:
                agreed = self.ctx.current_offer
            if agreed is None and self.ctx.listing_price is not None \
                    and self.ctx.listing_price <= self.ctx.buyer_max:
                agreed = self.ctx.listing_price
            if agreed is not None and agreed <= self.ctx.buyer_max:
                # "Ok, 4 mln" while our standing offer is lower is a
                # counter at 4 mln, not an acceptance of our offer:
                # haggle on instead of accepting the higher price.
                current = self.ctx.current_offer
                if current is not None and agreed > current \
                        and not classification.is_firm \
                        and not self.ctx.final_offer_sent:
                    offer, is_final = self._next_offer()
                    if offer < agreed:
                        self.ctx.current_offer = offer
                        self.ctx.offers_made += 1
                        self.ctx.final_offer_sent = \
                            self.ctx.final_offer_sent or is_final
                        self.state = SellerState.COUNTERED
                        raw, out, offer = self._say(
                            "final" if is_final else "counter", offer=offer)
                        return self._result(
                            previous, classification=classification,
                            raw=raw, outgoing=out, offer=offer,
                            seller_price=agreed,
                            topic=classification.question_topic,
                            reason="accept wording above standing offer; "
                                   "treated as counter")
                return self._accept(previous, classification, agreed)
            if agreed is not None and agreed > self.ctx.buyer_max:
                # "Ok, 4 mln" is a counter at 4 mln, not an acceptance.
                return self._counter_above_max(previous, classification, agreed)
            return self._clarify(previous, classification,
                                 "acceptance without a price to confirm")

        if kind is ReplyKind.COUNTER:
            assert price is not None
            if price <= self.ctx.buyer_max:
                # A sub-budget counter is not automatically a deal
                # (judge-simulation finding, Dec 20): accept at once
                # only when the seller meets our standing offer,
                # states a final price, or comes under the max after
                # our final offer. Otherwise counter once more with
                # the next ladder offer below their price.
                current = self.ctx.current_offer
                if (current is not None and price <= current) \
                        or classification.is_firm \
                        or self.ctx.final_offer_sent:
                    return self._accept(previous, classification, price)
                offer, is_final = self._next_offer()
                if offer >= price:
                    return self._accept(previous, classification, price)
                self.ctx.current_offer = offer
                self.ctx.offers_made += 1
                self.ctx.final_offer_sent = self.ctx.final_offer_sent or is_final
                self.state = SellerState.COUNTERED
                raw, out, offer = self._say(
                    "final" if is_final else "counter", offer=offer)
                return self._result(
                    previous, classification=classification, raw=raw,
                    outgoing=out, offer=offer, seller_price=price,
                    topic=classification.question_topic,
                    reason="counter under buyer max; haggling continues")
            return self._counter_above_max(previous, classification, price)

        # UNCLEAR (characteristic answers were handled above; plain
        # gibberish in clarifying state re-clarifies, then parks).
        return self._clarify(previous, classification, "unclear reply")

    def _counter_above_max(self, previous, classification, price: int) -> FSMResult:
        """Seller price is above buyer max: final offer or walk away.

        Never offers above max: offers come from _next_offer() and
        are clamped again in _say().
        """
        if classification.is_firm:
            return self._walk_away(
                previous, classification,
                "firm seller price above buyer max; walked away politely")
        if self.ctx.final_offer_sent and \
                (self.ctx.current_offer or 0) >= self.ctx.buyer_max:
            return self._walk_away(
                previous, classification,
                "seller still above max after final offer; walked away")
        offer, is_final = self._next_offer()
        # A counter must improve on our last offer or be the final max.
        if self.ctx.current_offer is not None and offer <= self.ctx.current_offer:
            offer, is_final = self.ctx.buyer_max, True
        self.ctx.current_offer = offer
        self.ctx.offers_made += 1
        self.ctx.final_offer_sent = self.ctx.final_offer_sent or is_final
        self.state = SellerState.COUNTERED
        raw, out, offer = self._say("final" if is_final else "counter", offer=offer)
        return self._result(previous, classification=classification, raw=raw,
                            outgoing=out, offer=offer, seller_price=price,
                            topic=classification.question_topic,
                            reason="final offer at buyer max" if is_final
                            else "counter-offer under buyer max")

    def _clarify(self, previous, classification, reason: str) -> FSMResult:
        self.ctx.clarify_attempts += 1
        if self.ctx.clarify_attempts >= self.max_clarify_attempts and \
                previous is SellerState.CLARIFYING:
            self.state = SellerState.QUESTION_PENDING
            self.pending_question = None
            self.pending_topic = "unclear"
            ping = (f"The seller of {self.ctx.item or 'item'} replied "
                    "unclearly twice. The agent stopped instead of "
                    "guessing. Your call.")
            return self._result(previous, classification=classification,
                                ping=ping, topic="unclear",
                                reason="repeated unclear replies; parked for buyer")
        self.state = SellerState.CLARIFYING
        raw, out, _ = self._say("clarify")
        return self._result(previous, classification=classification, raw=raw,
                            outgoing=out, reason=reason)

    # -- buyer answers a parked question --------------------------------

    def resume_with_answer(self, answer_text: str, *,
                           now: datetime | None = None) -> FSMResult:
        """Relay the buyer's answer to a parked seller question.

        Price guard: if the answer text carries a price above the
        buyer max, that price is never relayed; the code-decided
        current offer (or the max) is stated instead.
        """
        previous = self.state
        if self.is_terminal:
            return self._terminal_noop(previous)
        self.ctx.last_activity_at = now or self._clock()
        self.ctx.silence_followups_sent = 0
        self.pending_question = None
        self.pending_topic = None

        answer_price = parse_price(answer_text or "")
        guard = bool(answer_price and answer_price > self.ctx.buyer_max)
        offer = self.ctx.current_offer
        if guard:
            offer, is_final = self._next_offer()
            self.ctx.current_offer = offer
            self.ctx.offers_made += 1
            self.ctx.final_offer_sent = self.ctx.final_offer_sent or is_final
            raw, out, offer = self._say("price_answer", offer=offer)
            self.state = SellerState.HAGGLING
            return self._result(previous, raw=raw, outgoing=out, offer=offer,
                                guard=True,
                                reason="buyer answer price above max kept out; "
                                       "code-decided offer stated instead")
        raw = (answer_text or "").strip()
        out = humanize_message(raw, language=self.ctx.language) if raw else None
        self.state = SellerState.HAGGLING if offer else SellerState.AWAITING_REPLY
        return self._result(previous, raw=raw or None, outgoing=out,
                            offer=offer, guard=False,
                            reason="buyer answer relayed")

    # -- silence ----------------------------------------------------------

    def tick(self, now: datetime | None = None, *,
             elapsed_hours: float | None = None) -> FSMResult:
        """Silence check. Call periodically (or with elapsed_hours in
        tests). First silence window: ONE polite follow-up. Second:
        close silently. No follow-up while a buyer answer is pending.
        """
        previous = self.state
        if self.is_terminal:
            return self._terminal_noop(previous)
        if self.state is SellerState.QUESTION_PENDING:
            return self._result(previous,
                                reason="waiting on buyer, not seller; no follow-up")
        moment = now or self._clock()
        if elapsed_hours is None:
            last = self.ctx.last_activity_at or moment
            elapsed_hours = (moment - last).total_seconds() / 3600.0
        if elapsed_hours < self.silence_followup_hours:
            return self._result(previous, reason="silence window not reached")

        if self.ctx.silence_followups_sent >= 1:
            self.state = SellerState.CLOSED
            ping = (f"The seller of {self.ctx.item or 'item'} did not reply "
                    "after one follow-up. Conversation closed; no further "
                    "messages will be sent.")
            return self._result(previous, ping=ping,
                                reason="second silence; closed without messaging")

        self.ctx.silence_followups_sent += 1
        self.ctx.last_activity_at = moment
        self.state = SellerState.SILENT_ESCALATED
        offer = self.ctx.current_offer
        if offer:
            raw, out, offer = self._say("followup_offer", offer=offer)
        else:
            raw, out, _ = self._say("followup")
        return self._result(previous, raw=raw, outgoing=out, offer=offer,
                            reason="one polite silence follow-up")

    # Alias matching the spec wording.
    handle_silence = tick

    def close(self, reason: str = "closed by caller") -> FSMResult:
        previous = self.state
        if self.is_terminal:
            return self._terminal_noop(previous)
        self.state = SellerState.CLOSED
        return self._result(previous, reason=reason)


__all__ = [
    "SellerState",
    "TERMINAL_SELLER_STATES",
    "ReplyKind",
    "Classification",
    "ConversationContext",
    "FSMResult",
    "SellerFSM",
    "classify_seller_reply",
    "LINES",
    "SUPPORTED_LANGS",
]
