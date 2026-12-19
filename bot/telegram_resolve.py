"""Resolve a seller phone number to a Telegram user (Telethon).

Telegram only finds a user by phone when that user's privacy
settings allow it ("Who can find me by my number"). A NOT_FOUND
result is normal and final for that number: the pipeline falls back
to the OLX listing link handoff instead of retrying.

Resolution uses ImportContactsRequest (the only reliable phone
lookup for numbers not already in the account's contacts), then
deletes the imported contact again so David's address book stays
clean. The resolved entity info is kept; the contact entry is not.

No session, no resolution: when TELEGRAM_SESSION_STRING (or the API
credentials) are absent, every call returns SESSION_NEEDED and
nothing touches the network. This module never logs in
interactively; sessions come from scripts/make_session.py.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from enum import Enum

from .phones import mask_phone, normalize_phone


class ResolveStatus(Enum):
    FOUND = "found"
    NOT_FOUND = "not_found"            # privacy hides them, or no Telegram account
    SESSION_NEEDED = "session_needed"  # no Telethon session configured
    INVALID_PHONE = "invalid_phone"
    ERROR = "error"


@dataclass
class ResolveResult:
    status: ResolveStatus
    phone_masked: str = ""
    username: str = ""        # without @, may be empty (users can have none)
    user_id: int | None = None
    access_hash: int | None = None  # internal: builds InputUser for sending
    display_name: str = ""
    detail: str = ""
    flood: bool = False       # Telegram rate limit: caller must stop everything

    @property
    def found(self) -> bool:
        return self.status is ResolveStatus.FOUND

    def public_dict(self) -> dict:
        return {
            "status": self.status.value,
            "phone_masked": self.phone_masked,
            "username": self.username,
            "display_name": self.display_name,
            "detail": self.detail,
            "flood": self.flood,
        }


def is_flood_error(exc: BaseException) -> bool:
    """Duck-typed FloodWait detection (no Telethon import needed)."""
    name = type(exc).__name__.lower()
    return "flood" in name or "flood" in str(exc).lower() or hasattr(exc, "seconds") and "wait" in name


def session_configured() -> tuple[bool, str]:
    """(ready, missing-detail) for building a client from env."""
    missing = []
    if not os.environ.get("TELEGRAM_API_ID", "").strip():
        missing.append("TELEGRAM_API_ID")
    if not os.environ.get("TELEGRAM_API_HASH", "").strip():
        missing.append("TELEGRAM_API_HASH")
    if not os.environ.get("TELEGRAM_SESSION_STRING", "").strip():
        missing.append("TELEGRAM_SESSION_STRING")
    if missing:
        return False, "missing env: " + ", ".join(missing)
    return True, ""


def build_client_from_env():
    """(TelegramClient | None, reason). Never starts an interactive login."""
    ready, detail = session_configured()
    if not ready:
        return None, detail
    try:
        from telethon import TelegramClient
        from telethon.sessions import StringSession
    except ImportError:
        return None, "telethon is not installed (pip install -r requirements.txt)"
    client = TelegramClient(
        StringSession(os.environ["TELEGRAM_SESSION_STRING"].strip()),
        int(os.environ["TELEGRAM_API_ID"]),
        os.environ["TELEGRAM_API_HASH"].strip(),
    )
    return client, ""


def _result_from_user(user, phone_masked: str) -> ResolveResult:
    name = " ".join(
        p for p in [getattr(user, "first_name", ""), getattr(user, "last_name", "")] if p
    ).strip()
    return ResolveResult(
        status=ResolveStatus.FOUND,
        phone_masked=phone_masked,
        username=getattr(user, "username", "") or "",
        user_id=getattr(user, "id", None),
        access_hash=getattr(user, "access_hash", None),
        display_name=name,
        detail="resolved by phone",
    )


async def _resolve_with_client(client, phone: str) -> ResolveResult:
    """Import-contact lookup against a connected Telethon client.

    Falls back to duck-typed client methods when Telethon is not
    installed (offline tests): client.import_phone_contact(phone)
    returns a user-like object or None; client.delete_contact(user)
    cleans up.
    """
    masked = mask_phone(phone)
    if hasattr(client, "import_phone_contact"):
        # Duck-typed client (offline tests): same contract, no Telethon.
        user = await client.import_phone_contact(phone)
        if user is None:
            return ResolveResult(
                status=ResolveStatus.NOT_FOUND,
                phone_masked=masked,
                detail="no Telegram user findable by this number (privacy or no account)",
            )
        result = _result_from_user(user, masked)
        try:
            await client.delete_contact(user)
        except Exception:
            pass
        return result
    try:
        from telethon.tl.functions.contacts import (
            DeleteContactsRequest,
            ImportContactsRequest,
        )
        from telethon.tl.types import InputPhoneContact, InputUser
    except ImportError:
        user = await client.import_phone_contact(phone)
        if user is None:
            return ResolveResult(
                status=ResolveStatus.NOT_FOUND,
                phone_masked=masked,
                detail="no Telegram user findable by this number (privacy or no account)",
            )
        result = _result_from_user(user, masked)
        try:
            await client.delete_contact(user)
        except Exception:
            pass
        return result

    imported = await client(ImportContactsRequest(contacts=[
        InputPhoneContact(client_id=0, phone=phone, first_name="Savdo", last_name="Seller")
    ]))
    users = list(getattr(imported, "users", []) or [])
    if not users:
        return ResolveResult(
            status=ResolveStatus.NOT_FOUND,
            phone_masked=masked,
            detail="no Telegram user findable by this number (privacy or no account)",
        )
    user = users[0]
    result = _result_from_user(user, masked)
    # Keep David's address book clean: drop the imported contact.
    try:
        await client(DeleteContactsRequest(id=[
            InputUser(user_id=user.id, access_hash=getattr(user, "access_hash", 0) or 0)
        ]))
    except Exception:
        pass  # cleanup is best-effort; resolution already succeeded
    return result


async def resolve_phone_to_user(phone: str, client=None) -> ResolveResult:
    """Phone -> Telegram user. `client` injectable for tests.

    With no client and no env session: SESSION_NEEDED, no network.
    """
    normalized = normalize_phone(phone)
    if not normalized:
        return ResolveResult(
            status=ResolveStatus.INVALID_PHONE,
            phone_masked=mask_phone(phone),
            detail="not a valid Uzbek mobile number",
        )
    masked = mask_phone(normalized)
    own_client = False
    if client is None:
        client, detail = build_client_from_env()
        if client is None:
            return ResolveResult(
                status=ResolveStatus.SESSION_NEEDED,
                phone_masked=masked,
                detail=detail,
            )
        own_client = True
    try:
        if own_client:
            await client.connect()
            if not await client.is_user_authorized():
                return ResolveResult(
                    status=ResolveStatus.SESSION_NEEDED,
                    phone_masked=masked,
                    detail="session string present but not authorized; regenerate with scripts/make_session.py",
                )
        return await _resolve_with_client(client, normalized)
    except Exception as exc:
        return ResolveResult(
            status=ResolveStatus.ERROR,
            phone_masked=masked,
            detail=f"{type(exc).__name__}: {exc}"[:200],
            flood=is_flood_error(exc),
        )
    finally:
        if own_client:
            try:
                await client.disconnect()
            except Exception:
                pass


async def resolve_username(username: str, client=None) -> ResolveResult:
    """@username -> Telegram user (get_entity). Same session rules."""
    name = (username or "").strip().lstrip("@")
    if not name:
        return ResolveResult(status=ResolveStatus.INVALID_PHONE, detail="empty username")
    own_client = False
    if client is None:
        client, detail = build_client_from_env()
        if client is None:
            return ResolveResult(
                status=ResolveStatus.SESSION_NEEDED, username=name, detail=detail
            )
        own_client = True
    try:
        if own_client:
            await client.connect()
            if not await client.is_user_authorized():
                return ResolveResult(
                    status=ResolveStatus.SESSION_NEEDED,
                    username=name,
                    detail="session string present but not authorized",
                )
        entity = await client.get_entity(name)
        return _result_from_user(entity, "")
    except Exception as exc:
        return ResolveResult(
            status=ResolveStatus.ERROR,
            username=name,
            detail=f"{type(exc).__name__}: {exc}"[:200],
            flood=is_flood_error(exc),
        )
    finally:
        if own_client:
            try:
                await client.disconnect()
            except Exception:
                pass
