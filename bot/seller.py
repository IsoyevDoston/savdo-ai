"""Seller-side conversation: drives the haggle engine in a seller chat.

`SellerConversation` is pure logic (no Telegram imports) so it is fully
testable offline. `run_seller_chat` wires it to a live Telethon user
client: seller chats run from a user account, because bots cannot
message users who never started them. The buyer-facing bot lives in
buyer_bot.py.

Demo rules enforced here: one chat per seller, stop on a no (the engine
walks away after the final offer), never offer above the buyer max
(engine guardrail), hand off instead of guessing.
"""

from __future__ import annotations

import asyncio
import os
import re
from dataclasses import dataclass

from engine import (
    GeminiWriter,
    HaggleEngine,
    State,
    TERMINAL_STATES,
    detect_lang,
    fmt,
    humanize_message,
)
from search.characteristics import (
    apply_seller_answer,
    clarification_question,
    classify,
    extract_characteristics,
    polite_exit,
)
from search.funnel import commission_uzs
from search.requests import BuyerRequest

from .store import HaggleTask, TaskStatus, TaskStore

SUPPORTED_LANGS = ("uz", "ru", "en")


def _fee_mode() -> str:
    """'on' only when FEE_MODE=on; the default is 'off' (free buyers)."""
    try:
        from engine.money import fee_mode

        mode = fee_mode()
    except Exception:
        mode = os.environ.get("FEE_MODE", "off")
    return "on" if str(mode).strip().lower() == "on" else "off"


def _fee_on() -> bool:
    return _fee_mode() == "on"

# Engine state -> wording intent for the Gemini layer.
_INTENT_BY_STATE = {
    State.COUNTER: "counter",
    State.CONCEDE: "concede",
    State.ACCEPT: "accept",
    State.WALK_AWAY: "walk",
}


@dataclass
class SellerAction:
    """What the transport layer should do after one seller message."""

    reply_to_seller: str | None   # send this to the seller chat, or None
    ping_buyer: str | None        # send this to the buyer, or None
    state: State


def normalize_seller_target(raw: str) -> str:
    """'@seller', 't.me/seller', 'https://t.me/seller' -> 'seller'."""
    target = raw.strip()
    target = re.sub(r"^https?://", "", target)
    target = re.sub(r"^t\.me/", "", target)
    target = target.lstrip("@").split("/")[0].split("?")[0]
    return target


class SellerConversation:
    """One task, one seller, one engine. Feed seller texts, get actions.

    The engine decides prices and states; the Gemini writer (when a
    key is configured) only rewords the engine's message, under the
    guardrails in engine/gemini_writer.py. Without a key, engine
    templates are sent as-is.
    """

    def __init__(self, task: HaggleTask, writer: GeminiWriter | None = None):
        self.task = task
        self.writer = writer if writer is not None else GeminiWriter()
        lang = task.lang if task.lang in SUPPORTED_LANGS else "uz"
        self.engine = HaggleEngine(item=task.item, max_price=task.max_price, lang=lang)
        self._lang_locked = False  # task lang is a default; seller's first message decides
        # Deck flow: clarify characteristics before haggling.
        self.request = BuyerRequest.from_dict(task.request) if task.request else None
        self.chars = extract_characteristics(task.listing_text or task.item)
        self._phase = "haggle"
        self._clarify_rounds = 0
        self._filter_failed = False
        if self.request is not None:
            verdict = classify(self.chars, self.request)
            if verdict.status == "fails":
                self._filter_failed = True
            elif verdict.status == "missing":
                self._phase = "clarify"
                self._missing = verdict.missing_fields

    def _reword(self, intent: str, template: str, offer: int | None,
                seller_text: str = "") -> str:
        text, _source = self.writer.write(
            intent,
            item=self.task.item,
            offer=offer,
            max_price=self.task.max_price,
            lang=self.engine.lang,
            template=template,
            seller_text=seller_text,
            history=list(self.task.transcript),
        )
        return text

    def opening_message(self) -> str:
        self.task.status = TaskStatus.NEGOTIATING
        if self._filter_failed:
            # Characteristics already break the request: polite exit,
            # no haggle ever starts (deck slide 3, step 3).
            text = humanize_message(polite_exit(self.engine.lang),
                                    language=self.engine.lang)
            self.task.transcript.append(("bot", text))
            self.task.status = TaskStatus.FILTER_FAIL
            return text
        if self._phase == "clarify":
            text = humanize_message(
                clarification_question(self._missing, self.engine.lang),
                language=self.engine.lang)
            self.task.transcript.append(("bot", text))
            return text
        template = self.engine.start()
        text = self._reword("open", template, offer=None)
        self.task.transcript.append(("bot", text))
        return text

    def on_seller_message(self, text: str) -> SellerAction:
        if self.done:
            # Terminal (accepted / walked away / handed off / filter
            # fail): never write again, whatever arrives later.
            return SellerAction(reply_to_seller=None, ping_buyer=None,
                                state=self.engine.state)
        # Mirror the seller's language: detect on the first real
        # message even when the task preset a language (queue tasks
        # always do), and use the current message's language for
        # closing lines, so an English opt-out on an Uzbek task gets
        # an English goodbye (round-3 deepening).
        _detected = detect_lang(text, default=self.engine.lang)
        if not self._lang_locked:
            self.engine.lang = _detected
            self._lang_locked = True
        _reply_lang = _detected if _detected in SUPPORTED_LANGS else self.engine.lang

        # Opt-out guard (round 2 seller FSM): a stop word in any language
        # closes the conversation at once with one polite line.
        from engine.seller_fsm import ReplyKind, classify_seller_reply

        classification = classify_seller_reply(
            text, current_offer=self.engine.my_offer or None)
        if classification.kind is ReplyKind.OPT_OUT:
            self.task.transcript.append(("seller", text))
            closing = humanize_message(
                "Tushunarli, rahmat! Bezovta qilmaymiz. Yaxshi kun tilaymiz."
                if _reply_lang == "uz" else
                "Понял, спасибо! Больше не беспокоим. Хорошего дня!"
                if _reply_lang == "ru" else
                "Understood, thank you! We will not message again. Have a good day!",
                language=_reply_lang)
            self.task.transcript.append(("bot", closing))
            self.engine.state = State.WALK_AWAY
            self.task.status = TaskStatus.WALKED_AWAY
            self.task.opted_out = True
            ping = f"{self.task.item}: seller opted out. Conversation closed, no further messages."
            self.task.transcript.append(("ping", ping))
            return SellerAction(reply_to_seller=closing, ping_buyer=ping, state=State.WALK_AWAY)

        # Prepayment scam guard (round 3 rehearsal): a deposit demand
        # is never a price. Refuse politely, warn the buyer, stop.
        if classification.kind is ReplyKind.SCAM_PREPAYMENT:
            self.task.transcript.append(("seller", text))
            refusal = humanize_message(
                "Kechirasiz, oldindan to'lov qilmayman. Pulni faqat uchrashuvda, tovarni tekshirgandan keyin beraman."
                if _reply_lang == "uz" else
                "Извините, предоплату не делаю. Плачу только при встрече, после проверки товара."
                if _reply_lang == "ru" else
                "Sorry, I don't do prepayment. I pay only at the meeting, after checking the item.",
                language=_reply_lang)
            self.task.transcript.append(("bot", refusal))
            self.engine.state = State.HANDOFF
            self.task.status = TaskStatus.HANDOFF
            self.task.handoff_question = text
            ping = (
                "SCAM WARNING: the seller asks for prepayment before "
                f"inspection: \"{text}\" Do not send any money. The agent "
                "refused prepayment and stopped; pay only at a meeting "
                "after checking the item."
            )
            self.task.transcript.append(("ping", ping))
            return SellerAction(reply_to_seller=refusal, ping_buyer=ping, state=State.HANDOFF)

        # Refuse/sold guard: a clear no (or "already sold") ends the
        # conversation politely at once, even mid-clarification. The
        # agent never re-asks a seller who already said no.
        if classification.kind is ReplyKind.REFUSE:
            self.task.transcript.append(("seller", text))
            closing = humanize_message(
                "Tushundim, rahmat. Omad tilayman!"
                if _reply_lang == "uz" else
                "Понял, спасибо. Удачи с продажей!"
                if _reply_lang == "ru" else
                "Understood, thanks. Good luck with the sale!",
                language=self.engine.lang)
            self.task.transcript.append(("bot", closing))
            self.engine.state = State.WALK_AWAY
            self.task.status = TaskStatus.WALKED_AWAY
            ping = (f"{self.task.item}: seller refused"
                    + (" (item already sold)" if classification.sold else "")
                    + ". The bot thanked the seller and left.")
            self.task.transcript.append(("ping", ping))
            return SellerAction(reply_to_seller=closing, ping_buyer=ping, state=State.WALK_AWAY)

        if self._filter_failed:
            return SellerAction(reply_to_seller=None, ping_buyer=None, state=State.WALK_AWAY)

        if self._phase == "clarify" and self.request is not None:
            self.task.transcript.append(("seller", text))
            # Price decides even mid-clarification: a seller who repeats
            # a firm price above the buyer max ends the conversation
            # politely instead of stalling into a handoff.
            from engine.haggle import parse_price as _pp, plausible_seller_price as _plaus
            _probe = _pp(text)
            if _probe is not None and _plaus(_probe, self.engine.max_price) \
                    and _probe > self.engine.max_price:
                self._above_max_mentions = getattr(self, "_above_max_mentions", 0) + 1
                if self._above_max_mentions >= 2:
                    reply = humanize_message(polite_exit(self.engine.lang),
                                             language=self.engine.lang)
                    self.task.transcript.append(("bot", reply))
                    self.task.status = TaskStatus.WALKED_AWAY
                    ping = (f"{self.task.item}: seller holds at "
                            f"{_probe:,} so'm, above your max "
                            f"{self.engine.max_price:,}. The bot left politely.")
                    self.task.transcript.append(("ping", ping))
                    return SellerAction(reply_to_seller=reply, ping_buyer=ping,
                                        state=State.WALK_AWAY)
            verdict = apply_seller_answer(self.chars, self.request, text)
            if verdict.status == "fails":
                reply = humanize_message(polite_exit(self.engine.lang),
                                         language=self.engine.lang)
                self.task.transcript.append(("bot", reply))
                self.task.status = TaskStatus.FILTER_FAIL
                ping = (
                    f"{self.task.item}: seller answers break your request "
                    f"({', '.join(verdict.failed_fields)}). The bot exited politely "
                    "before haggling."
                )
                self.task.transcript.append(("ping", ping))
                return SellerAction(reply_to_seller=reply, ping_buyer=ping, state=State.WALK_AWAY)
            if verdict.status == "missing":
                self._clarify_rounds += 1
                if self._clarify_rounds >= 2:
                    self.task.status = TaskStatus.HANDOFF
                    self.task.handoff_question = text
                    ping = (
                        f"The seller of {self.task.item} has not confirmed: "
                        f"{', '.join(verdict.missing_fields)}. The bot stopped "
                        "instead of guessing. Your call."
                    )
                    self.task.transcript.append(("ping", ping))
                    return SellerAction(reply_to_seller=None, ping_buyer=ping, state=State.HANDOFF)
                self._missing = verdict.missing_fields
                reply = humanize_message(
                    clarification_question(self._missing, self.engine.lang, greeting=False),
                    language=self.engine.lang)
                self.task.transcript.append(("bot", reply))
                return SellerAction(reply_to_seller=reply, ping_buyer=None, state=State.ASK_PRICE)
            # Confirmed: characteristics fit. Haggle starts now.
            self._phase = "haggle"
            template = self.engine.start()
            reply = self._reword("open", template, offer=None, seller_text=text)
            self.task.transcript.append(("bot", reply))
            return SellerAction(reply_to_seller=reply, ping_buyer=None, state=State.ASK_PRICE)

        reply, state, ping = self.engine.reply(text)
        self.task.transcript.append(("seller", text))
        if reply:
            intent = _INTENT_BY_STATE.get(state)
            if intent:
                offer = (
                    self.engine.best_seller_price
                    if state is State.ACCEPT
                    else self.engine.my_offer or None
                )
                reply = self._reword(intent, reply, offer=offer, seller_text=text)
            self.task.transcript.append(("bot", reply))
        if ping:
            self.task.transcript.append(("ping", ping))

        self.task.best_seller_price = self.engine.best_seller_price
        if state is State.ACCEPT:
            self.task.status = TaskStatus.ACCEPTED
            self.task.agreed_price = self.engine.best_seller_price
        elif state is State.WALK_AWAY:
            self.task.status = TaskStatus.WALKED_AWAY
        elif state is State.HANDOFF:
            self.task.status = TaskStatus.HANDOFF
            self.task.handoff_question = text
        return SellerAction(reply_to_seller=reply, ping_buyer=ping, state=state)

    @property
    def done(self) -> bool:
        return self._filter_failed or self.task.status in (
            TaskStatus.FILTER_FAIL, TaskStatus.WALKED_AWAY,
            TaskStatus.ACCEPTED, TaskStatus.HANDOFF) or \
            self.engine.state in TERMINAL_STATES


_PING_STRINGS = {
    "en": {
        "hidden": "hidden until payment",
        "revealed": "Contact revealed. Arrange the inspection and documents with the seller.",
        "pay": "Reply PAY to pay the commission (demo Click/Payme) and reveal the contact. "
               "No savings means commission 0.",
        "deal": "Deal: {item} agreed at {agreed} (seller asked {asked}, your max {max}).\n"
                "Savings {savings} · commission (10%) {commission}.\nSeller: {contact}. {pay_line}",
        "na": "n/a",
        "filter_fail": "{item}: the seller's characteristics break your request. "
                       "The bot exited politely before haggling. No commission.",
        "unknown": "unknown",
        "walked": "No deal on {item}. Best seller price {best}, your max {max}. "
                  "The bot thanked the seller and left. Raise the max or try another seller.",
        "handoff": 'The seller of {item} asks: "{question}" '
                   "The bot stopped instead of guessing. Reply to the seller yourself, "
                   "or tell the bot how to answer.",
    },
    "uz": {
        "hidden": "to'lovgacha yashirin",
        "revealed": "Kontakt ochildi. Sotuvchi bilan tekshiruv va hujjatlarni kelishing.",
        "pay": "Komissiyani to'lash (demo Click/Payme) va kontaktni ochish uchun PAY deb yozing. "
               "Tejash bo'lmasa komissiya 0.",
        "deal": "Kelishuv: {item} {agreed} ga kelishildi (sotuvchi {asked} so'ragan, maksimumingiz {max}).\n"
                "Tejash {savings} · komissiya (10%) {commission}.\nSotuvchi: {contact}. {pay_line}",
        "na": "yo'q",
        "filter_fail": "{item}: sotuvchining xususiyatlari so'rovingizga mos kelmaydi. "
                       "Agent savdolashishdan oldin xushmuomala bilan chiqdi. Komissiya yo'q.",
        "unknown": "noma'lum",
        "walked": "{item} bo'yicha kelishuv yo'q. Sotuvchining eng yaxshi narxi {best}, maksimumingiz {max}. "
                  "Agent sotuvchiga rahmat aytib chiqdi. Maksimumni oshiring yoki boshqa sotuvchini sinang.",
        "handoff": "{item} sotuvchisi so'rayapti: \"{question}\" "
                   "Agent taxmin qilmasdan to'xtadi. Sotuvchiga o'zingiz javob yozing "
                   "yoki agentga qanday javob berishni ayting.",
    },
    "ru": {
        "hidden": "скрыт до оплаты",
        "revealed": "Контакт открыт. Договоритесь с продавцом об осмотре и документах.",
        "pay": "Напишите PAY, чтобы оплатить комиссию (демо Click/Payme) и открыть контакт. "
               "Нет экономии — комиссия 0.",
        "deal": "Сделка: {item} согласован за {agreed} (продавец просил {asked}, ваш максимум {max}).\n"
                "Экономия {savings} · комиссия (10%) {commission}.\nПродавец: {contact}. {pay_line}",
        "na": "нет данных",
        "filter_fail": "{item}: характеристики продавца не соответствуют вашему запросу. "
                       "Бот вежливо вышел до торга. Комиссии нет.",
        "unknown": "неизвестна",
        "walked": "Сделки по {item} нет. Лучшая цена продавца {best}, ваш максимум {max}. "
                  "Бот поблагодарил продавца и ушёл. Поднимите максимум или попробуйте другого продавца.",
        "handoff": 'Продавец {item} спрашивает: "{question}" '
                   "Бот остановился, чтобы не гадать. Ответьте продавцу сами "
                   "или подскажите боту, как ответить.",
    },
}


# Fee-off card texts (FEE_MODE=off, the default): Savdo is free for
# buyers, so the deal card shows savings with no commission segment
# and the seller contact directly (never hidden, no PAY instruction).
# _PING_STRINGS above stays the fee-on wording, served unchanged when
# FEE_MODE=on. Walked-away and handoff texts carry no fee mention in
# either mode and are shared.
_PING_STRINGS_FREE = {
    "en": {
        "revealed": "Savdo is free for buyers. Arrange the inspection and documents with the seller.",
        "deal": "Deal: {item} agreed at {agreed} (seller asked {asked}, your max {max}).\n"
                "Savings {savings}.\nSeller: {contact}. {pay_line}",
        "filter_fail": "{item}: the seller's characteristics break your request. "
                       "The bot exited politely before haggling. "
                       "Savdo is free for buyers, you pay nothing.",
    },
    "uz": {
        "revealed": "Savdo xaridorlar uchun bepul. Sotuvchi bilan tekshiruv va hujjatlarni kelishing.",
        "deal": "Kelishuv: {item} {agreed} ga kelishildi (sotuvchi {asked} so'ragan, maksimumingiz {max}).\n"
                "Tejash {savings}.\nSotuvchi: {contact}. {pay_line}",
        "filter_fail": "{item}: sotuvchining xususiyatlari so'rovingizga mos kelmaydi. "
                       "Agent savdolashishdan oldin xushmuomala bilan chiqdi. "
                       "Savdo xaridorlar uchun bepul, siz hech narsa to'lamaysiz.",
    },
    "ru": {
        "revealed": "Savdo бесплатен для покупателей. Договоритесь с продавцом об осмотре и документах.",
        "deal": "Сделка: {item} согласован за {agreed} (продавец просил {asked}, ваш максимум {max}).\n"
                "Экономия {savings}.\nПродавец: {contact}. {pay_line}",
        "filter_fail": "{item}: характеристики продавца не соответствуют вашему запросу. "
                       "Бот вежливо вышел до торга. "
                       "Savdo бесплатен для покупателей, вы ничего не платите.",
    },
}


def buyer_ping_text(task: HaggleTask, action: SellerAction, lang: str = "en") -> str:
    """Human-readable buyer notification for a terminal action."""
    st = _PING_STRINGS.get(lang, _PING_STRINGS["en"])
    if task.status is TaskStatus.ACCEPTED:
        savings, commission = commission_uzs(task.listing_price, task.agreed_price)
        if not _fee_on():
            free = _PING_STRINGS_FREE.get(lang, _PING_STRINGS_FREE["en"])
            return free["deal"].format(
                item=task.item, agreed=fmt(task.agreed_price),
                asked=fmt(task.listing_price) if task.listing_price else st["na"],
                max=fmt(task.max_price), savings=fmt(savings),
                contact=f"@{normalize_seller_target(task.seller)}",
                pay_line=free["revealed"])
        contact = (
            f"@{normalize_seller_target(task.seller)}" if task.paid
            else st["hidden"]
        )
        pay_line = st["revealed"] if task.paid else st["pay"]
        return st["deal"].format(
            item=task.item, agreed=fmt(task.agreed_price),
            asked=fmt(task.listing_price) if task.listing_price else st["na"],
            max=fmt(task.max_price), savings=fmt(savings),
            commission=fmt(commission), contact=contact, pay_line=pay_line)
    if task.status is TaskStatus.FILTER_FAIL:
        if not _fee_on():
            free = _PING_STRINGS_FREE.get(lang, _PING_STRINGS_FREE["en"])
            return free["filter_fail"].format(item=task.item)
        return st["filter_fail"].format(item=task.item)
    if task.status is TaskStatus.WALKED_AWAY:
        best = fmt(task.best_seller_price) if task.best_seller_price else st["unknown"]
        return st["walked"].format(item=task.item, best=best, max=fmt(task.max_price))
    if task.status is TaskStatus.HANDOFF:
        return st["handoff"].format(item=task.item, question=task.handoff_question)
    return (action.ping_buyer if action else "") or ""


async def run_seller_chat(client, task: HaggleTask, store: TaskStore, notify_buyer,
                          reply_timeout: float = 3600.0) -> None:
    """Live wiring: haggle with one seller over a Telethon user client.

    `client` is a connected Telethon TelegramClient logged in as the
    buyer-side user account. `notify_buyer(task, text)` is an async
    callable that messages the buyer (through the buyer bot).
    """
    import random

    from telethon import events

    conversation = SellerConversation(task)
    target = normalize_seller_target(task.seller)
    entity = await client.get_entity(target)

    async def send_human(text: str) -> None:
        # Human pace: show typing, wait a few seconds, then send.
        try:
            async with client.action(entity, "typing"):
                await asyncio.sleep(random.uniform(2, 6))
        except Exception:
            await asyncio.sleep(random.uniform(2, 4))
        await client.send_message(entity, text)

    # Writer calls are blocking HTTP; keep them off the event loop.
    opening = await asyncio.to_thread(conversation.opening_message)
    await send_human(opening)
    store.save()

    done = asyncio.Event()

    async def handler(event):
        if task.status is TaskStatus.CANCELLED:
            done.set()
            return
        action = await asyncio.to_thread(
            conversation.on_seller_message, event.raw_text or ""
        )
        store.save()
        if action.reply_to_seller:
            await send_human(action.reply_to_seller)
        if conversation.done:
            await notify_buyer(task, buyer_ping_text(task, action))
            done.set()

    client.add_event_handler(handler, events.NewMessage(from_users=entity, incoming=True))
    try:
        await asyncio.wait_for(done.wait(), timeout=reply_timeout)
    except asyncio.TimeoutError:
        # Seller went silent: leave the task open, tell the buyer.
        await notify_buyer(
            task,
            f"The seller of {task.item} has not replied in an hour. "
            "The task stays open; the bot will continue if they answer.",
        )
    finally:
        client.remove_event_handler(handler)
        store.save()
