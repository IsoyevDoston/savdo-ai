"""Configuration from environment variables. Secrets live in .env only."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass
class Config:
    api_id: int
    api_hash: str
    bot_token: str
    seller_session: str = "savdo_seller"
    buyer_bot_session: str = "savdo_buyer_bot"
    tasks_file: str = "tasks.json"
    # Optional: Gemini wording layer (templates used when unset).
    gemini_api_key: str = ""
    gemini_model: str = ""
    # Optional: Telethon StringSession for the seller user account.
    # Required on hosts with an ephemeral filesystem (Railway).
    session_string: str = ""

    @classmethod
    def from_env(cls, require_bot_token: bool = True) -> "Config":
        try:
            from dotenv import load_dotenv

            load_dotenv()
        except ImportError:
            pass  # env vars may already be set by the shell

        missing = []
        api_id_raw = os.environ.get("TELEGRAM_API_ID", "").strip()
        api_hash = os.environ.get("TELEGRAM_API_HASH", "").strip()
        bot_token = os.environ.get("BOT_TOKEN", "").strip()
        if not api_id_raw:
            missing.append("TELEGRAM_API_ID")
        if not api_hash:
            missing.append("TELEGRAM_API_HASH")
        if require_bot_token and not bot_token:
            missing.append("BOT_TOKEN")
        if missing:
            raise SystemExit(
                "Missing environment variables: "
                + ", ".join(missing)
                + "\nCopy .env.example to .env and fill it in. "
                "Get api_id/api_hash at https://my.telegram.org, "
                "the bot token from @BotFather."
            )
        try:
            api_id = int(api_id_raw)
        except ValueError:
            raise SystemExit("TELEGRAM_API_ID must be a number (from my.telegram.org).")
        return cls(
            api_id=api_id,
            api_hash=api_hash,
            bot_token=bot_token,
            seller_session=os.environ.get("SELLER_SESSION", "savdo_seller"),
            buyer_bot_session=os.environ.get("BUYER_BOT_SESSION", "savdo_buyer_bot"),
            tasks_file=os.environ.get("TASKS_FILE", "tasks.json"),
            gemini_api_key=os.environ.get("GEMINI_API_KEY", "").strip(),
            gemini_model=os.environ.get("GEMINI_MODEL", "").strip(),
            session_string=os.environ.get("TELEGRAM_SESSION_STRING", "").strip(),
        )
