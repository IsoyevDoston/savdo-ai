"""Run Savdo AI: buyer bot + seller user client in one process.

    python3 -m bot

First run of the seller client asks for a phone number and login code
in the terminal (that is Telegram's own login; the session is stored
locally in a .session file, never in git). The buyer bot needs only
BOT_TOKEN.
"""

from __future__ import annotations

import asyncio

from .buyer_bot import register_handlers
from .config import Config
from .seller import run_seller_chat
from .store import HaggleTask, TaskStore


async def amain() -> None:
    config = Config.from_env()  # raises SystemExit naming missing variables
    from telethon import TelegramClient
    from telethon.sessions import StringSession

    store = TaskStore.from_env()

    buyer_client = TelegramClient(config.buyer_bot_session, config.api_id, config.api_hash)
    # Seller user account: StringSession env var on Railway (ephemeral
    # filesystem), local .session file otherwise. Generate the string
    # once with scripts/make_session.py.
    seller_session = (
        StringSession(config.session_string)
        if config.session_string
        else config.seller_session
    )
    seller_client = TelegramClient(seller_session, config.api_id, config.api_hash)

    await buyer_client.start(bot_token=config.bot_token)
    if config.session_string:
        await seller_client.connect()
        if not await seller_client.is_user_authorized():
            raise SystemExit(
                "TELEGRAM_SESSION_STRING is invalid or expired. "
                "Regenerate it locally with: python3 scripts/make_session.py"
            )
    else:
        # User-account login: interactive on first run (phone + code).
        await seller_client.start()

    async def notify_buyer(task: HaggleTask, text: str) -> None:
        await buyer_client.send_message(task.buyer_id, text)

    async def on_task_created(task: HaggleTask) -> None:
        asyncio.create_task(run_seller_chat(seller_client, task, store, notify_buyer))

    register_handlers(buyer_client, store, on_task_created)
    print("Savdo AI is live. Buyer bot listening; seller client ready.")

    # Resume open tasks from a previous run.
    for task in list(store.tasks.values()):
        if task.status.is_open:
            await on_task_created(task)

    await asyncio.gather(
        buyer_client.run_until_disconnected(),
        seller_client.run_until_disconnected(),
    )


def main() -> None:
    # Mentor test mode: when PORT is set (Railway), serve search over
    # HTTP alongside the bot. If Telegram credentials are not set yet,
    # the web mode still runs so mentors can test search in a browser.
    import threading

    from web import start_web_thread

    server = start_web_thread()
    try:
        asyncio.run(amain())
    except (SystemExit, ImportError) as exc:
        if server is None:
            raise
        print(f"[main] Telegram bot not started: {exc}")
        print("[main] Web test mode stays up. Set the Telegram variables to enable the bot.")
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            server.shutdown()


if __name__ == "__main__":
    main()
