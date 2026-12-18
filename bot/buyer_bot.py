"""Buyer-facing Telegram bot (Telethon, bot token).

Commands:
  /start            what Savdo AI does
  /new              create a haggle task (item, max price, seller, language)
  /status           list your tasks and their state
  /cancel <id>      cancel an open task

When a task is created, `on_task_created` (provided by main.py) starts
the seller chat. The bot itself only talks to buyers; seller chats run
from the user-account client in seller.py.
"""

from __future__ import annotations

from engine import fmt, parse_price

from .seller import normalize_seller_target
from .store import HaggleTask, TaskStatus, TaskStore

WELCOME = (
    "Salom! I am Savdo AI, your haggle bot.\n\n"
    "Tell me what you want and your max price. I chat with the seller in "
    "Uzbek or Russian, negotiate down to your price, and ping you only "
    "when the deal is at or under your max. I never offer above it.\n\n"
    "/new - start a haggle\n"
    "/status - your tasks\n"
    "/cancel <id> - cancel a task"
)

STATUS_LABEL = {
    TaskStatus.PENDING: "waiting to start",
    TaskStatus.NEGOTIATING: "haggling now",
    TaskStatus.ACCEPTED: "deal done",
    TaskStatus.WALKED_AWAY: "no deal, seller stayed above your max",
    TaskStatus.HANDOFF: "seller asked a question, needs you",
    TaskStatus.CANCELLED: "cancelled",
}


def format_task(task: HaggleTask) -> str:
    lines = [
        f"[{task.id}] {task.item}",
        f"  max {fmt(task.max_price)} | seller @{normalize_seller_target(task.seller)}",
        f"  status: {STATUS_LABEL[task.status]}",
    ]
    if task.best_seller_price:
        lines.append(f"  best seller price: {fmt(task.best_seller_price)}")
    if task.agreed_price:
        lines.append(f"  agreed: {fmt(task.agreed_price)}")
    if task.handoff_question:
        lines.append(f"  seller asks: {task.handoff_question}")
    return "\n".join(lines)


def parse_max_price_input(text: str) -> int | None:
    """Buyer typed a max price: '3500000', '3 500 000', '3.5 mln'."""
    return parse_price(text)


def register_handlers(client, store: TaskStore, on_task_created) -> None:
    """Attach buyer-bot handlers to a Telethon client.

    `on_task_created(task)` is an async callable that starts the seller
    chat for a fresh task.
    """
    from telethon import events

    @client.on(events.NewMessage(pattern=r"^/start"))
    async def start(event):
        await event.respond(WELCOME)

    @client.on(events.NewMessage(pattern=r"^/help"))
    async def help_cmd(event):
        await event.respond(WELCOME)

    @client.on(events.NewMessage(pattern=r"^/status"))
    async def status(event):
        tasks = store.for_buyer(event.sender_id)
        if not tasks:
            await event.respond("No tasks yet. /new starts your first haggle.")
            return
        await event.respond("\n\n".join(format_task(t) for t in tasks))

    @client.on(events.NewMessage(pattern=r"^/cancel(?:\s+(\S+))?"))
    async def cancel(event):
        task_id = (event.pattern_match.group(1) or "").strip()
        if not task_id:
            await event.respond("Usage: /cancel <task id>. See /status for ids.")
            return
        task = store.cancel(task_id, event.sender_id)
        if task is None:
            await event.respond("No open task with that id.")
        else:
            await event.respond(f"Cancelled: {task.item} [{task.id}].")

    @client.on(events.NewMessage(pattern=r"^/new"))
    async def new_task(event):
        async with client.conversation(event.chat_id, timeout=300) as conv:
            await conv.send_message("What are you buying? (for example: iPhone 13)")
            item = (await conv.get_response()).raw_text.strip()

            await conv.send_message(
                "Your max price in som? (3500000, 3 500 000 or 3.5 mln all work)"
            )
            max_price = parse_max_price_input((await conv.get_response()).raw_text)
            if not max_price:
                await conv.send_message("I could not read that price. Run /new again.")
                return

            await conv.send_message(
                "Seller username or listing link? (@seller or t.me/seller)"
            )
            seller = (await conv.get_response()).raw_text.strip()

            await conv.send_message("Chat language: uz, ru, en, or auto (mirror the seller)?")
            lang = (await conv.get_response()).raw_text.strip().lower()
            if lang not in ("uz", "ru", "en", "auto"):
                lang = "auto"

            task = store.create(
                buyer_id=event.sender_id, item=item, max_price=max_price,
                seller=seller, lang=lang,
            )
            await conv.send_message(
                f"Task created [{task.id}]: {task.item}, max {fmt(task.max_price)}, "
                f"seller @{normalize_seller_target(task.seller)}. "
                "I start the haggle now and ping you at your price."
            )
            await on_task_created(task)
