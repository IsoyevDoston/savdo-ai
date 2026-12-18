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
import re
from dataclasses import dataclass

from engine import GeminiWriter, HaggleEngine, State, TERMINAL_STATES, detect_lang, fmt

from .store import HaggleTask, TaskStatus, TaskStore

SUPPORTED_LANGS = ("uz", "ru", "en")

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
        self._lang_locked = task.lang in SUPPORTED_LANGS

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
        template = self.engine.start()
        text = self._reword("open", template, offer=None)
        self.task.transcript.append(("bot", text))
        self.task.status = TaskStatus.NEGOTIATING
        return text

    def on_seller_message(self, text: str) -> SellerAction:
        if not self._lang_locked:
            # Mirror the seller's language from their first real message.
            self.engine.lang = detect_lang(text, default=self.engine.lang)
            self._lang_locked = True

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
        return self.engine.state in TERMINAL_STATES


def buyer_ping_text(task: HaggleTask, action: SellerAction) -> str:
    """Human-readable buyer notification for a terminal action."""
    if task.status is TaskStatus.ACCEPTED:
        return (
            f"Deal: {task.item} agreed at {fmt(task.agreed_price)} "
            f"(your max {fmt(task.max_price)}). Seller: @{normalize_seller_target(task.seller)}. "
            "Message them to arrange the meeting."
        )
    if task.status is TaskStatus.WALKED_AWAY:
        best = fmt(task.best_seller_price) if task.best_seller_price else "unknown"
        return (
            f"No deal on {task.item}. Best seller price {best}, your max {fmt(task.max_price)}. "
            "The bot thanked the seller and left. Raise the max or try another seller."
        )
    if task.status is TaskStatus.HANDOFF:
        return (
            f"The seller of {task.item} asks: \"{task.handoff_question}\" "
            "The bot stopped instead of guessing. Reply to the seller yourself, "
            "or tell the bot how to answer."
        )
    return action.ping_buyer or ""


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
