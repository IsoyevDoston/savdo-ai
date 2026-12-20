"""Create the public "Savdo AI Test" Telegram channel.

Dry-run is the default: prints the exact plan and touches nothing.

    python3 scripts/create_test_channel.py            # dry-run plan
    python3 scripts/create_test_channel.py --live     # really create

Live mode uses the seller-account session (TELEGRAM_SESSION_STRING
env, or the .session file from scripts/telegram_login.py). It:
  1. creates a public broadcast channel "Savdo AI Test",
  2. claims username savdo_ai_test (fallback savdoai_test_uz),
  3. sets the description,
  4. posts one welcome test listing (Cobalt fixture),
  5. prints the channel username for TEST_CHANNEL.

Public matters: the Savdo watcher reads t.me/s/<username>, which
only works for public channels.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)

CHANNEL_TITLE = "Savdo AI Test"
USERNAME_CANDIDATES = ["savdo_ai_test", "savdoai_test_uz"]
CHANNEL_DESCRIPTION = (
    "Savdo AI test channel. Test listings are posted here so the "
    "Savdo agent can practice finding, checking and haggling. "
    "Not real offers."
)

WELCOME_POST = """TEST LISTING (Savdo AI practice, not a real offer)

Chevrolet Cobalt 2021, avtomat, 45 ming km, kraska yo'q, Toshkent.
Narxi: 125 000 000 so'm. Savdo bo'ladi.
"""


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Create the Savdo AI Test channel")
    p.add_argument("--live", action="store_true",
                   help="actually create the channel (default: dry-run plan)")
    p.add_argument("--session-file", default=os.path.join(REPO_ROOT, ".session"),
                   help="session string file (default: .session in repo root)")
    return p.parse_args(argv)


def build_plan() -> dict:
    """The exact creation plan (pure, testable)."""
    return {
        "title": CHANNEL_TITLE,
        "username_candidates": list(USERNAME_CANDIDATES),
        "description": CHANNEL_DESCRIPTION,
        "welcome_post": WELCOME_POST,
        "public": True,
        "broadcast": True,
    }


def format_plan(plan: dict) -> str:
    return "\n".join([
        "DRY-RUN PLAN (nothing created; pass --live to create):",
        f"  Title:       {plan['title']}",
        f"  Usernames:   {' -> '.join(plan['username_candidates'])}",
        f"  Public:      {plan['public']}  Broadcast: {plan['broadcast']}",
        f"  Description: {plan['description']}",
        "  Welcome post:",
        "  " + plan["welcome_post"].replace("\n", "\n  "),
    ])


def load_session_string(session_file: str) -> str:
    env = os.environ.get("TELEGRAM_SESSION_STRING", "").strip()
    if env:
        return env
    try:
        with open(session_file, encoding="utf-8") as fh:
            return fh.read().strip()
    except OSError:
        return ""


async def create_live(session_string: str) -> str:
    """Create the channel; returns the claimed username."""
    from telethon import TelegramClient
    from telethon.errors import UsernameInvalidError, UsernameOccupiedError
    from telethon.sessions import StringSession
    from telethon.tl.functions.channels import (
        CreateChannelRequest,
        EditAboutChannelRequest,
        UpdateUsernameRequest,
    )

    api_id_raw = os.environ.get("TELEGRAM_API_ID", "").strip()
    api_hash = os.environ.get("TELEGRAM_API_HASH", "").strip()
    if not api_id_raw.isdigit() or not api_hash:
        raise SystemExit("TELEGRAM_API_ID / TELEGRAM_API_HASH env vars required.")

    client = TelegramClient(StringSession(session_string), int(api_id_raw), api_hash)
    await client.connect()
    try:
        if not await client.is_user_authorized():
            raise SystemExit("Session is not authorized. Run scripts/telegram_login.py first.")
        plan = build_plan()
        created = await client(CreateChannelRequest(
            title=plan["title"],
            about=plan["description"],
            broadcast=True,
            megagroup=False,
        ))
        channel = created.chats[0]
        claimed = ""
        for candidate in plan["username_candidates"]:
            try:
                await client(UpdateUsernameRequest(channel=channel, username=candidate))
                claimed = candidate
                break
            except (UsernameOccupiedError, UsernameInvalidError):
                continue
        if not claimed:
            raise SystemExit(
                "Both usernames are taken. Pick another and set TEST_CHANNEL manually."
            )
        await client(EditAboutChannelRequest(channel=channel, about=plan["description"]))
        await client.send_message(channel, plan["welcome_post"])
        return claimed
    finally:
        await client.disconnect()


async def main(argv=None) -> int:
    args = parse_args(argv)
    if not args.live:
        print(format_plan(build_plan()))
        return 0
    session_string = load_session_string(args.session_file)
    if not session_string:
        print("No session found (TELEGRAM_SESSION_STRING env or .session file). "
              "Run scripts/telegram_login.py first.")
        return 2
    try:
        username = await create_live(session_string)
    except ImportError:
        print("Telethon is not installed. Run: pip install -r requirements.txt")
        return 2
    print(f"CHANNEL CREATED: @{username}")
    print(f"Set TEST_CHANNEL={username} in Railway variables.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
