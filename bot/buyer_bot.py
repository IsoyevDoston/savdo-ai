"""Buyer-facing Telegram bot (Telethon, bot token).

Commands:
  /start            what Savdo AI does
  /find <item> <budget>   search marketplaces, e.g. /find iPhone 15 Pro Max 500
  /new              create a haggle task (item, max price, seller, language)
  /status           list your tasks and their state
  /cancel <id>      cancel an open task

Plain text works too: "iPhone 15 Pro Max $500" runs a search, and
"Haggle on #1" starts negotiating the chosen listing.

When a task is created, `on_task_created` (provided by main.py) starts
the seller chat. The bot itself only talks to buyers; seller chats run
from the user-account client in seller.py.
"""

from __future__ import annotations

import asyncio

from engine import fmt, parse_price
from search import parse_find_command, present_results, search_market
from search.normalize import uzs_per_usd

from .seller import normalize_seller_target
from .store import HaggleTask, TaskStatus, TaskStore

WELCOME = (
    "Salom! I am Savdo AI, your buying agent.\n\n"
    "Tell me what you want and your budget. I search OLX, Birbir and "
    "Telegram market channels, rank the options by price and condition, "
    "then haggle with the seller down to your price. I never offer above it.\n\n"
    "/find iPhone 15 Pro Max 500 - search the market\n"
    "/new - haggle a seller you already know\n"
    "/status - your tasks\n"
    "/cancel <id> - cancel a task"
)

# buyer_id -> (ranked results, budget_usd, query) from their last /find
_LAST_SEARCH: dict[int, tuple] = {}
# buyer_id -> (listing, budget_usd) waiting for a seller username
_PENDING_HAGGLE: dict[int, tuple] = {}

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


def fmt_usd_note(budget_usd) -> str:
    return f"${budget_usd:,.0f}" if budget_usd else "budget set"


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

    async def run_search(event, item: str, budget_usd):
        await event.respond(f"Searching OLX, Birbir and Telegram channels for {item}...")
        ranked, _counts = await asyncio.to_thread(search_market, item, budget_usd)
        _LAST_SEARCH[event.sender_id] = (ranked, budget_usd, item)
        await event.respond(present_results(ranked, item, budget_usd))

    async def start_haggle(event, listing, budget_usd, seller_raw: str):
        max_price = int(round(budget_usd * uzs_per_usd())) if budget_usd else 0
        if not max_price:
            await event.respond("I need your budget first. Run /find <item> <budget>.")
            return
        task = store.create(
            buyer_id=event.sender_id, item=listing.title[:80],
            max_price=max_price, seller=seller_raw, lang="auto",
        )
        await event.respond(
            f"Haggle started [{task.id}]: {listing.title}\n"
            f"Max {fmt(task.max_price)} ({fmt_usd_note(budget_usd)}), "
            f"seller @{normalize_seller_target(seller_raw)}.\n"
            f"Listing: {listing.url}\n"
            "I ping you when the deal is at or under your budget."
        )
        await on_task_created(task)

    @client.on(events.NewMessage(pattern=r"^/find(?:@\w+)?\s+.+"))
    async def find_cmd(event):
        parsed = parse_find_command(event.raw_text)
        if not parsed:
            await event.respond("Usage: /find iPhone 15 Pro Max 500 (item, then budget in USD)")
            return
        item, budget_usd = parsed
        await run_search(event, item, budget_usd)

    @client.on(events.NewMessage(pattern=r"(?i)^haggle\s+(?:on\s+)?#?(\d+)"))
    async def haggle_on(event):
        idx = int(event.pattern_match.group(1))
        last = _LAST_SEARCH.get(event.sender_id)
        if not last or not (1 <= idx <= len(last[0])):
            await event.respond("Run /find first, then reply 'Haggle on #1'.")
            return
        ranked, budget_usd, _query = last
        listing = ranked[idx - 1].listing
        if listing.seller_contact:
            await start_haggle(event, listing, budget_usd, listing.seller_contact)
        else:
            _PENDING_HAGGLE[event.sender_id] = (listing, budget_usd)
            await event.respond(
                f"Option {idx}: {listing.title}\n{listing.url}\n"
                "This listing has no Telegram seller contact. Open it, tap the "
                "seller's Telegram username, and send it to me (@username). "
                "I start the haggle right away."
            )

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

    @client.on(events.NewMessage(incoming=True, func=lambda e: bool(e.raw_text) and not e.raw_text.startswith("/")))
    async def plain_text(event):
        text = event.raw_text.strip()
        # Pending haggle: buyer sends the seller's @username.
        pending = _PENDING_HAGGLE.get(event.sender_id)
        if pending and (text.startswith("@") or "t.me/" in text):
            listing, budget_usd = pending
            del _PENDING_HAGGLE[event.sender_id]
            await start_haggle(event, listing, budget_usd, text)
            return
        # Natural search: "iPhone 15 Pro Max $500"
        parsed = parse_find_command(text)
        if parsed:
            item, budget_usd = parsed
            await run_search(event, item, budget_usd)
            return
        await event.respond(
            "Send me an item and budget, for example: iPhone 15 Pro Max $500\n"
            "Or use /find, /new, /status."
        )
