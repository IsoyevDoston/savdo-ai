"""Generate a Telethon StringSession for the seller user account.

Run this ONCE on your own computer, logged in as the Telegram account
that will chat with sellers (your own account):

    pip install -r requirements.txt
    python3 scripts/make_session.py

It asks for your phone number and the login code Telegram sends you
(that is Telegram's own login). It then prints one long string.
Paste that string into Railway as the TELEGRAM_SESSION_STRING
environment variable (or into your local .env).

Treat the string like a password: anyone holding it can act as your
Telegram account. Never commit it, never paste it in chat. If it ever
leaks, terminate the session in Telegram Settings -> Devices and
generate a new one.
"""

import asyncio
import os
import sys


async def main() -> None:
    try:
        from telethon import TelegramClient
        from telethon.sessions import StringSession
    except ImportError:
        sys.exit("Telethon is not installed. Run: pip install -r requirements.txt")

    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:
        pass

    api_id = os.environ.get("TELEGRAM_API_ID", "").strip()
    api_hash = os.environ.get("TELEGRAM_API_HASH", "").strip()
    if not api_id:
        api_id = input("TELEGRAM_API_ID (from my.telegram.org): ").strip()
    if not api_hash:
        api_hash = input("TELEGRAM_API_HASH (from my.telegram.org): ").strip()
    if not api_id.isdigit() or not api_hash:
        sys.exit("API id must be a number and API hash must not be empty.")

    client = TelegramClient(StringSession(), int(api_id), api_hash)
    await client.start()  # interactive: phone number + login code
    me = await client.get_me()
    session_string = client.session.save()
    await client.disconnect()

    print(f"\nLogged in as {me.first_name} (@{me.username}).")
    print("Your TELEGRAM_SESSION_STRING (treat it like a password):\n")
    print(session_string)
    print("\nPaste it into Railway -> your service -> Variables, "
          "or into your local .env. Never commit it.")


if __name__ == "__main__":
    asyncio.run(main())
