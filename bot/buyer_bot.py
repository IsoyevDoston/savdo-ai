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
from search.requests import BuyerRequest, parse_budget_uzs

from .seller import buyer_ping_text, normalize_seller_target
from .store import HaggleTask, TaskStatus, TaskStore

WELCOME = (
    "Salom! I am Savdo AI, your buying agent.\n\n"
    "Describe the car, phone or flat once, with characteristics. I watch "
    "Telegram channels and OLX, filter by your characteristics, ask the "
    "seller about anything missing, haggle in Uzbek or Russian, and bring "
    "you result cards. I never offer above your budget. You pay 10% of "
    "savings, only on success. No savings, commission 0.\n\n"
    "/new - structured request (car, phone, rent)\n"
    "/find iPhone 15 Pro Max 500 - quick market search\n"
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
    TaskStatus.FILTER_FAIL: "characteristics do not fit, exited before haggle",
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
    if task.request:
        lines.append(f"  request: {task.request.get('summary', '')}")
    if task.agreed_price:
        lines.append(f"  agreed: {fmt(task.agreed_price)}")
        from search.funnel import commission_uzs

        savings, commission = commission_uzs(task.listing_price, task.agreed_price)
        lines.append(f"  savings {fmt(savings)} · commission (10%) {fmt(commission)}"
                     + (" · paid" if task.paid else " · reply PAY to reveal contact"))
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
        # Structured request from the search query, so the seller chat
        # clarifies missing characteristics before haggling.
        request = BuyerRequest.parse_free_text(listing.title)
        request.budget_uzs = max_price
        task = store.create(
            buyer_id=event.sender_id, item=listing.title[:80],
            max_price=max_price, seller=seller_raw, lang="auto",
            request=request.to_dict(), listing_text=listing.text,
            listing_price=listing.price_uzs,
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
        """Structured request (deck slide 3): characteristics first."""
        async with client.conversation(event.chat_id, timeout=600) as conv:
            async def ask(question: str) -> str:
                await conv.send_message(question)
                return (await conv.get_response()).raw_text.strip()

            category = (await ask(
                "What are you buying? Reply: car, phone, or rent."
            )).lower()
            if category not in ("car", "phone", "rent"):
                await conv.send_message("Please run /new again and reply car, phone, or rent.")
                return
            req = BuyerRequest(category=category)

            if category == "car":
                make_model = await ask("Make and model? (for example: Chevrolet Cobalt)")
                parsed = BuyerRequest.parse_free_text(make_model)
                req.make, req.model = parsed.make, parsed.model or make_model
                years = await ask("Year range? (for example: 2019-2022)")
                year_parsed = BuyerRequest.parse_free_text(years)
                req.year_min, req.year_max = year_parsed.year_min, year_parsed.year_max
                mileage = await ask("Max mileage? (for example: 80 ming km)")
                req.max_mileage_km = BuyerRequest.parse_free_text(mileage).max_mileage_km
                trans = (await ask("Gearbox: avtomat or mexanika?")).lower()
                req.transmission = "automatic" if "avtomat" in trans or "автомат" in trans else \
                    "manual" if "mexan" in trans or "механ" in trans else ""
                fuel = (await ask("Fuel: benzin, dizel, gaz, or any?")).lower()
                req.fuel = {"benzin": "petrol", "бензин": "petrol", "dizel": "diesel",
                            "дизель": "diesel", "gaz": "gas", "газ": "gas"}.get(fuel, "")
                paint = (await ask("Paint: no paint (kraska yo'q) or any?")).lower()
                req.paint = "no_paint" if "no" in paint or "yo" in paint or "без" in paint else "any"
            elif category == "phone":
                req.model = await ask("Phone model? (for example: iPhone 13)")
                storage = await ask("Storage GB? (64, 128, 256, 512, or any)")
                req.storage_gb = BuyerRequest.parse_free_text(f"{storage} GB").storage_gb
                battery = await ask("Battery at least %? (for example: 85)")
                digits = "".join(ch for ch in battery if ch.isdigit())
                req.battery_min_pct = int(digits) if digits else None
                repair = (await ask("Repair: never opened (ochilmagan) or any?")).lower()
                req.repair = "never_opened" if "never" in repair or "ochil" in repair or "не" in repair else "any"
            else:
                rooms = await ask("How many rooms? (for example: 2)")
                digits = "".join(ch for ch in rooms if ch.isdigit())
                req.rooms = int(digits) if digits else None

            req.city = await ask("City? (for example: Tashkent)")
            budget_raw = await ask("Budget in so'm? (120 mln, 3.5 mln, or 120000000 all work)")
            req.budget_uzs = parse_budget_uzs(budget_raw)
            if not req.budget_uzs:
                await conv.send_message("I could not read that budget. Run /new again.")
                return
            seller = await ask("Seller username or listing link? (@seller or t.me/seller)")
            lang = (await ask("Chat language: uz, ru, en, or auto (mirror the seller)?")).lower()
            if lang not in ("uz", "ru", "en", "auto"):
                lang = "auto"
            req.lang = lang if lang in ("uz", "ru", "en") else "uz"

            task = store.create(
                buyer_id=event.sender_id, item=req.item_name,
                max_price=req.budget_uzs, seller=seller, lang=lang,
                request=req.to_dict(),
            )
            await conv.send_message(
                f"Request created [{task.id}]: {req.summary()}.\n"
                f"Seller @{normalize_seller_target(task.seller)}. "
                "I check the characteristics with the seller first, exit before "
                "haggling if they do not fit, then haggle. You pay 10% of "
                "savings only on success."
            )
            await on_task_created(task)

    @client.on(events.NewMessage(incoming=True, func=lambda e: bool(e.raw_text) and not e.raw_text.startswith("/")))
    async def plain_text(event):
        text = event.raw_text.strip()
        # Demo payment: reveal the seller contact after PAY.
        if text.lower() in ("pay", "pay 10%", "оплатить"):
            accepted = [t for t in store.for_buyer(event.sender_id)
                        if t.status is TaskStatus.ACCEPTED and not t.paid]
            if accepted:
                task = accepted[-1]
                task.paid = True
                store.save()
                await event.respond(
                    "Demo payment successful (Click/Payme simulation, no real money).\n"
                    + buyer_ping_text(task, None)
                )
            else:
                await event.respond("No unpaid deal waiting. Deals appear here after a haggle.")
            return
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
