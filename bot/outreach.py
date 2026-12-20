"""Real seller outreach pipeline: OLX first when possible, Telegram fast.

David's spec: sellers answer slowly on OLX messenger, so find the
seller's Telegram from their phone number and negotiate there. If an
OLX message gets no reply inside a user-set window (default 30
minutes), escalate to Telegram.

Reality of the stack (verified 2026-12-20):
- OLX in-app chat needs a logged-in OLX account and has no public
  programmatic API in our stack, so `OlxTransport` reports
  unavailable and the pipeline goes Telegram-first, which is also
  David's stated preference. The escalation path is fully built and
  tested with a fake OLX transport, so wiring a real OLX channel
  later is a transport swap, not a rewrite.
- Seller phones come from bot/phones.py (OLX /phones/ endpoint).
- Phone -> Telegram user via bot/telegram_resolve.py (Telethon
  user session; privacy may legitimately return NOT_FOUND).
- The conversation itself is bot/seller.SellerConversation:
  clarification questions first, characteristic filter, then the
  haggle engine with its never-above-budget guardrail, polite exit,
  and handoff for inspection/payment questions.

Safety defaults (hard-coded, env-configurable):
- dry-run ON by default: intended messages are recorded, never sent
- max 3 new seller conversations per run
- min 10 minutes between first messages
- quiet hours 23:00-08:00 Asia/Tashkent: no new outreach
- any Telegram flood/limit error stops the whole run
- kill switch: env SAVDO_OUTREACH_KILL=1 or a STOP_OUTREACH file

CLI:
    python3 -m bot.outreach --listing-url <olx url> --request "Cobalt, 2019-2022, avtomat, 120 mln" --dry-run
    python3 -m bot.outreach --watch-test-channel --request "iPhone 13, 128 GB, 3.5 mln" --cycles 3
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from search.characteristics import characteristics_of, classify
from search.funnel import commission_uzs
from search.normalize import Listing
from search.requests import BuyerRequest

from .phones import SellerContact, extract_seller_contact, mask_phone
from .seller import SellerConversation
from .store import HaggleTask, TaskStatus
from .suppression import add_suppression, is_suppressed
from .telegram_resolve import (
    ResolveResult,
    ResolveStatus,
    build_client_from_env,
    is_flood_error,
    resolve_phone_to_user,
    resolve_username,
    session_configured,
)

TASHKENT = timezone(timedelta(hours=5))  # Asia/Tashkent, no DST


# ---------------------------------------------------------------- clock

class RealClock:
    def now(self) -> datetime:
        return datetime.now(TASHKENT)

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(seconds)


class SimulatedClock:
    """Dry-run/test clock: sleep() advances time instantly."""

    def __init__(self, start: datetime | None = None):
        self._now = start or datetime.now(TASHKENT)
        self.slept: list[float] = []

    def now(self) -> datetime:
        return self._now

    async def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self._now += timedelta(seconds=seconds)

    def advance(self, **kwargs) -> None:
        self._now += timedelta(**kwargs)


# ---------------------------------------------------------------- config

@dataclass
class OutreachConfig:
    dry_run: bool = True
    escalation_minutes: int = 30        # OLX no-reply window before Telegram
    max_conversations_per_run: int = 3
    min_gap_minutes: int = 10           # between first messages
    quiet_start_hour: int = 23          # Tashkent local, inclusive
    quiet_end_hour: int = 8             # Tashkent local, exclusive
    reply_timeout_s: float = 3600.0     # per seller reply, live mode
    silence_followup_hours: float = 24.0  # one polite follow-up after this silence
    max_silence_followups: int = 1      # then close silently, never nudge twice
    max_turns: int = 12
    kill_file: str = "STOP_OUTREACH"
    proof_log_path: str = "data/proof_log.jsonl"
    suppression_path: str = ""          # "" -> bot.suppression default path
    buyer_id: int = 0
    seller_script: list = field(default_factory=list)  # dry-run seller replies

    @classmethod
    def from_env(cls) -> "OutreachConfig":
        def _int(name, default):
            try:
                return int(os.environ.get(name, "") or default)
            except ValueError:
                return default

        def _float(name, default):
            try:
                return float(os.environ.get(name, "") or default)
            except ValueError:
                return default

        dry = os.environ.get("SAVDO_OUTREACH_DRY_RUN", "1").strip().lower()
        return cls(
            dry_run=dry not in ("0", "false", "no"),
            escalation_minutes=_int("SAVDO_ESCALATION_MINUTES", 30),
            silence_followup_hours=_float("SAVDO_SILENCE_FOLLOWUP_HOURS", 24.0),
            max_silence_followups=_int("SAVDO_MAX_SILENCE_FOLLOWUPS", 1),
            max_conversations_per_run=_int("SAVDO_MAX_CONVERSATIONS", 3),
            min_gap_minutes=_int("SAVDO_MIN_GAP_MINUTES", 10),
            quiet_start_hour=_int("SAVDO_QUIET_START", 23),
            quiet_end_hour=_int("SAVDO_QUIET_END", 8),
            kill_file=os.environ.get("SAVDO_KILL_FILE", "STOP_OUTREACH"),
            proof_log_path=os.environ.get("SAVDO_PROOF_LOG", "data/proof_log.jsonl"),
            suppression_path=os.environ.get("SAVDO_SUPPRESSION_PATH", ""),
        )


def in_quiet_hours(now: datetime, start_hour: int, end_hour: int) -> bool:
    hour = now.astimezone(TASHKENT).hour
    if start_hour == end_hour:
        return False
    if start_hour < end_hour:
        return start_hour <= hour < end_hour
    return hour >= start_hour or hour < end_hour  # wraps midnight (23 -> 8)


# ---------------------------------------------------------------- safety

class FloodStop(Exception):
    """Telegram flood/limit: stop everything, no retries."""


@dataclass
class GateDecision:
    ok: bool
    reason: str = ""
    wait_s: float = 0.0   # spacing wait that would make it ok


class SafetyGate:
    """Run-level limits. One gate per batch run."""

    def __init__(self, config: OutreachConfig):
        self.config = config
        self.started = 0
        self.last_first_message_at: datetime | None = None
        self.stopped_reason = ""

    def kill_switch_on(self) -> bool:
        if os.environ.get("SAVDO_OUTREACH_KILL", "").strip().lower() in ("1", "true", "yes"):
            return True
        return bool(self.config.kill_file) and os.path.exists(self.config.kill_file)

    def check_start(self, now: datetime) -> GateDecision:
        if self.stopped_reason:
            return GateDecision(False, f"run stopped: {self.stopped_reason}")
        if self.kill_switch_on():
            return GateDecision(False, "kill switch on")
        if in_quiet_hours(now, self.config.quiet_start_hour, self.config.quiet_end_hour):
            return GateDecision(
                False,
                f"quiet hours {self.config.quiet_start_hour:02d}:00-"
                f"{self.config.quiet_end_hour:02d}:00 Tashkent",
            )
        if self.started >= self.config.max_conversations_per_run:
            return GateDecision(
                False,
                f"max {self.config.max_conversations_per_run} conversations per run reached",
            )
        if self.last_first_message_at is not None:
            gap = (now - self.last_first_message_at).total_seconds()
            need = self.config.min_gap_minutes * 60
            if gap < need:
                return GateDecision(False, "spacing between first messages", wait_s=need - gap)
        return GateDecision(True)

    def record_first_message(self, now: datetime) -> None:
        self.started += 1
        self.last_first_message_at = now

    def stop(self, reason: str) -> None:
        self.stopped_reason = reason


# ---------------------------------------------------------------- transports

@dataclass
class SendResult:
    ok: bool
    detail: str = ""


class Transport:
    name = "transport"
    available = False

    async def send(self, text: str) -> SendResult:
        raise NotImplementedError

    async def recv(self, timeout_s: float) -> str | None:
        raise NotImplementedError


class OlxTransport(Transport):
    """OLX in-app chat: no programmatic channel in our stack.

    Sending would need a logged-in OLX account session; OLX offers
    no public messaging API. Reported honestly so the orchestrator
    goes Telegram-first (David's preference). `available` flips to
    True only when a real implementation lands.
    """

    name = "olx"
    available = False

    async def send(self, text: str) -> SendResult:
        return SendResult(False, "OLX messaging is not programmatically available")

    async def recv(self, timeout_s: float) -> str | None:
        return None


class DryRunTransport(Transport):
    """Records intended messages, sends nothing. Optional seller script
    plays replies back so a dry run exercises the full conversation."""

    name = "dry_run"
    available = True

    def __init__(self, script: list | None = None, channel_label: str = "telegram"):
        self.sent: list[str] = []
        self.script = list(script or [])
        self.channel_label = channel_label
        self.recv_timeouts: list[float] = []

    async def send(self, text: str) -> SendResult:
        self.sent.append(text)
        return SendResult(True, f"dry-run: recorded, not sent ({self.channel_label})")

    async def recv(self, timeout_s: float) -> str | None:
        self.recv_timeouts.append(timeout_s)
        if self.script:
            return self.script.pop(0)
        return None


class TelegramTransport(Transport):
    """Live Telethon transport to one resolved seller entity."""

    name = "telegram"
    available = True

    def __init__(self, client, entity):
        self.client = client
        self.entity = entity

    async def send(self, text: str) -> SendResult:
        try:
            await self.client.send_message(self.entity, text)
            return SendResult(True, "sent via Telegram user account")
        except Exception as exc:
            if is_flood_error(exc):
                raise FloodStop(f"Telegram flood/limit on send: {type(exc).__name__}") from exc
            return SendResult(False, f"{type(exc).__name__}: {exc}"[:200])

    async def recv(self, timeout_s: float) -> str | None:
        from telethon import events

        future: asyncio.Future = asyncio.get_event_loop().create_future()

        async def handler(event):
            if not future.done():
                future.set_result(event.raw_text or "")

        self.client.add_event_handler(
            handler, events.NewMessage(from_users=self.entity, incoming=True)
        )
        try:
            return await asyncio.wait_for(future, timeout=timeout_s)
        except asyncio.TimeoutError:
            return None
        except Exception as exc:
            if is_flood_error(exc):
                raise FloodStop(f"Telegram flood/limit on recv: {type(exc).__name__}") from exc
            return None
        finally:
            self.client.remove_event_handler(handler)


# ---------------------------------------------------------------- proof log

class ProofLog:
    """Append-only JSONL of outreach outcomes for the /proof page."""

    def __init__(self, path: str):
        self.path = path

    def append(self, record: dict) -> None:
        directory = os.path.dirname(self.path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    def read_all(self) -> list[dict]:
        if not os.path.exists(self.path):
            return []
        out = []
        with open(self.path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    out.append(json.loads(line))
        return out


# ---------------------------------------------------------------- results

@dataclass
class OutreachResult:
    listing_title: str
    listing_url: str
    listing_source: str
    outcome: str
    channel_used: str = ""
    dry_run: bool = True
    started_at: str = ""
    contact: dict = field(default_factory=dict)
    resolve: dict = field(default_factory=dict)
    transcript: list = field(default_factory=list)
    agreed_price_uzs: int | None = None
    best_seller_price_uzs: int | None = None
    savings_uzs: int = 0
    commission_uzs: int = 0
    steps: list = field(default_factory=list)
    detail: str = ""
    followup_plan: dict = field(default_factory=dict)
    # In-memory only, for the suppression write after a live opt-out.
    # Never serialized: to_record() builds its dict explicitly.
    _seller_phone: str = field(default="", repr=False)
    _seller_username: str = field(default="", repr=False)

    def to_record(self, listing: Listing, request: BuyerRequest) -> dict:
        return {
            "ts": self.started_at,
            "listing": {
                "title": listing.title, "url": listing.url,
                "source": listing.source, "price_uzs": listing.price_uzs,
                "price_usd": listing.price_usd, "location": listing.location,
            },
            "request": request.to_dict(),
            "outcome": self.outcome,
            "channel_used": self.channel_used,
            "dry_run": self.dry_run,
            "contact": self.contact,
            "resolve": self.resolve,
            "transcript": self.transcript,
            "agreed_price_uzs": self.agreed_price_uzs,
            "best_seller_price_uzs": self.best_seller_price_uzs,
            "savings_uzs": self.savings_uzs,
            "commission_uzs": self.commission_uzs,
            "steps": self.steps,
            "detail": self.detail,
            "followup_plan": self.followup_plan,
        }


# ---------------------------------------------------------------- runner

class OutreachRunner:
    """Drives listing + request -> seller conversation, safely.

    Injectable seams for tests: clock, olx_transport,
    telegram_factory(contact) -> (transport|None, ResolveResult),
    contact_extractor(listing) -> SellerContact.
    """

    def __init__(
        self,
        config: OutreachConfig | None = None,
        clock=None,
        olx_transport: Transport | None = None,
        telegram_factory=None,
        contact_extractor=None,
        proof_log: ProofLog | None = None,
    ):
        self.config = config or OutreachConfig.from_env()
        self.clock = clock or (SimulatedClock() if self.config.dry_run else RealClock())
        self.gate = SafetyGate(self.config)
        self.olx = olx_transport or OlxTransport()
        self.telegram_factory = telegram_factory or self._default_telegram_factory
        self.contact_extractor = contact_extractor or (
            lambda listing: extract_seller_contact(listing)
        )
        self.proof_log = proof_log or ProofLog(self.config.proof_log_path)
        self._tg_client = None
        self._tg_client_ready = False

    # -- Telegram wiring ------------------------------------------------

    async def _ensure_client(self):
        if self._tg_client_ready:
            return self._tg_client
        self._tg_client_ready = True
        client, _detail = build_client_from_env()
        if client is None:
            return None
        await client.connect()
        if not await client.is_user_authorized():
            await client.disconnect()
            return None
        self._tg_client = client
        return client

    async def _default_telegram_factory(self, contact: SellerContact):
        """(transport, resolve_result). Dry-run never builds a live client."""
        if self.config.dry_run:
            if contact.telegram_username:
                result = ResolveResult(
                    status=ResolveStatus.FOUND, username=contact.telegram_username,
                    detail="dry-run: username from listing, not verified live",
                )
            elif contact.phone:
                result = await resolve_phone_to_user(contact.phone, client=None) \
                    if not session_configured()[0] else ResolveResult(
                        status=ResolveStatus.SESSION_NEEDED,
                        phone_masked=mask_phone(contact.phone),
                        detail="dry-run: live resolution skipped",
                    )
            else:
                result = ResolveResult(
                    status=ResolveStatus.NOT_FOUND,
                    detail="no phone or username on the listing",
                )
            return DryRunTransport(self.config.seller_script), result

        client = await self._ensure_client()
        if client is None:
            ready, detail = session_configured()
            return None, ResolveResult(
                status=ResolveStatus.SESSION_NEEDED,
                phone_masked=contact.phone_masked,
                detail=detail or "session not authorized",
            )
        if contact.telegram_username:
            result = await resolve_username(contact.telegram_username, client=client)
        elif contact.phone:
            result = await resolve_phone_to_user(contact.phone, client=client)
        else:
            return None, ResolveResult(
                status=ResolveStatus.NOT_FOUND,
                detail="no phone or username on the listing",
            )
        if result.flood:
            raise FloodStop("Telegram flood/limit during resolve")
        if not result.found:
            return None, result
        if result.username:
            entity = await client.get_entity(result.username)
        else:
            from telethon.tl.types import InputUser

            entity = InputUser(user_id=result.user_id, access_hash=result.access_hash or 0)
        return TelegramTransport(client, entity), result

    async def close(self) -> None:
        if self._tg_client is not None:
            try:
                await self._tg_client.disconnect()
            except Exception:
                pass
            self._tg_client = None

    # -- silence follow-up plan (prepare-only scheduling data) ----------

    def _silence_followup_plan(self, conversation: SellerConversation,
                               result: OutreachResult) -> dict:
        """One polite follow-up after the silence window, then close.

        Prepare-only: this run never sends the follow-up itself. The
        plan (when, exact humanized text, offer clamped to buyer max)
        is recorded on the result/proof log so the scheduled outreach
        cycle can send exactly one nudge and then close silently.
        Wording comes from the seller FSM tick, the same source the
        live conversation uses.
        """
        from engine.seller_fsm import SellerFSM

        task = conversation.task
        now = self.clock.now()
        window_h = float(self.config.silence_followup_hours)
        offer = conversation.engine.my_offer or None
        fsm = SellerFSM(
            buyer_max=task.max_price, item=task.item,
            listing_price=task.listing_price, current_offer=offer,
            language=conversation.engine.lang,
            silence_followup_hours=window_h,
            clock=lambda: now - timedelta(hours=window_h + 1),
        )
        tick = fsm.tick(now=now)
        followup_at = now + timedelta(hours=window_h)
        close_at = followup_at + timedelta(hours=window_h)
        plan = {
            "kind": "silence_followup",
            "max_followups": int(self.config.max_silence_followups),
            "followups_sent": 0,
            "silence_window_hours": window_h,
            "followup_at": followup_at.isoformat(),
            "close_at": close_at.isoformat(),
            "followup_text": tick.outgoing_text or "",
            "offer_uzs": tick.offer_uzs,
            "offer_within_max": bool(
                tick.offer_uzs is None or tick.offer_uzs <= task.max_price),
            "after_followup": "second silence closes silently; no third message",
            "send_via": "scheduled outreach cycle (not this run)",
        }
        result.steps.append(
            f"silence: one follow-up planned at {plan['followup_at']}, "
            f"close at {plan['close_at']} if still silent")
        return plan

    # -- conversation ---------------------------------------------------

    async def _drive_conversation(self, conversation: SellerConversation,
                                  transport: Transport, opening: str,
                                  result: OutreachResult,
                                  first_reply: str | None = None) -> None:
        """Send opening (unless already sent), then loop replies."""
        if first_reply is None:
            sent = await transport.send(opening)
            if not sent.ok:
                result.outcome = "send_failed"
                result.detail = sent.detail
                return
            result.steps.append(f"opening sent via {transport.name}: {sent.detail}")
            reply = await transport.recv(self.config.reply_timeout_s)
        else:
            reply = first_reply
        turns = 0
        while reply is not None and turns < self.config.max_turns:
            turns += 1
            action = conversation.on_seller_message(reply)
            if action.reply_to_seller:
                sent = await transport.send(action.reply_to_seller)
                if not sent.ok:
                    result.outcome = "send_failed"
                    result.detail = sent.detail
                    return
            if conversation.done:
                break
            reply = await transport.recv(self.config.reply_timeout_s)
        task = conversation.task
        if task.opted_out:
            result.outcome = "opted_out"
            result.detail = "seller opted out; conversation closed"
        elif task.status is TaskStatus.ACCEPTED:
            result.outcome = "accepted"
        elif task.status is TaskStatus.WALKED_AWAY:
            result.outcome = "walked_away"
        elif task.status is TaskStatus.HANDOFF:
            result.outcome = "handoff"
        elif task.status is TaskStatus.FILTER_FAIL:
            result.outcome = "filter_fail"
        elif reply is None:
            result.outcome = "no_reply"
            result.detail = "seller did not reply within the timeout"
            if not conversation.done:
                result.followup_plan = self._silence_followup_plan(conversation, result)
        else:
            result.outcome = "turn_limit"
        result.agreed_price_uzs = task.agreed_price
        result.best_seller_price_uzs = task.best_seller_price
        savings, commission = commission_uzs(task.listing_price, task.agreed_price)
        result.savings_uzs = savings
        result.commission_uzs = commission

    # -- one listing ------------------------------------------------------

    async def run_one(self, listing: Listing, request: BuyerRequest) -> OutreachResult:
        now = self.clock.now()
        result = OutreachResult(
            listing_title=listing.title, listing_url=listing.url,
            listing_source=listing.source, outcome="pending",
            dry_run=self.config.dry_run, started_at=now.isoformat(),
        )
        try:
            await self._run_one_inner(listing, request, result)
        except FloodStop as exc:
            self.gate.stop(str(exc))
            result.outcome = "safety_stopped_flood"
            result.detail = str(exc)
            result.steps.append("FLOOD: run stopped, no retries")
        if result.outcome == "opted_out" and not self.config.dry_run:
            added = add_suppression(
                phone=result._seller_phone or None,
                username=result._seller_username or None,
                reason="opt_out",
                path=self.config.suppression_path or None,
            )
            result.steps.append(
                f"suppression: seller recorded ({', '.join(added) or 'already listed'}); "
                "never contacted again")
        self.proof_log.append(result.to_record(listing, request))
        return result

    async def _run_one_inner(self, listing, request, result) -> None:
        if not request.budget_uzs:
            result.outcome = "blocked_no_budget"
            result.detail = "buyer request has no budget; haggle guardrail needs a max"
            return

        verdict = classify(characteristics_of(listing), request)
        if verdict.status == "fails":
            result.outcome = "skipped_filter_fail"
            result.detail = (
                "listing characteristics already break the request "
                f"({', '.join(verdict.failed_fields)}); seller not contacted"
            )
            result.steps.append("filter: fails on listing text, outreach skipped")
            return
        result.steps.append(f"filter: {verdict.status}")

        contact = self.contact_extractor(listing)
        result.contact = contact.public_dict()
        result._seller_phone = contact.phone
        result._seller_username = contact.telegram_username
        result.steps.append(
            f"contact: phone {contact.phone_masked or 'none'}, "
            f"username @{contact.telegram_username or 'none'}, "
            f"olx_chat={contact.olx_chat_available}, via {contact.sources}"
        )

        # Suppression: a seller who opted out before is never contacted
        # again, on any channel, in any later batch.
        if is_suppressed(phone=contact.phone or None,
                         username=contact.telegram_username or None,
                         path=self.config.suppression_path or None):
            result.outcome = "blocked_suppressed"
            result.detail = "seller is on the suppression list (prior opt-out)"
            result.steps.append("suppression: blocked before any message")
            return

        # Safety gate before any first message.
        decision = self.gate.check_start(self.clock.now())
        if not decision.ok and decision.wait_s > 0:
            result.steps.append(f"safety: spacing wait {decision.wait_s:.0f}s")
            await self.clock.sleep(decision.wait_s)
            decision = self.gate.check_start(self.clock.now())
        if not decision.ok:
            result.outcome = "blocked_safety"
            result.detail = decision.reason
            return

        seller_label = (
            f"@{contact.telegram_username}" if contact.telegram_username
            else f"olx:{contact.olx_offer_id or listing.url}"
        )
        task = HaggleTask(
            buyer_id=self.config.buyer_id,
            item=request.item_name,
            max_price=request.budget_uzs,
            seller=seller_label,
            lang=request.lang,
            request=request.to_dict(),
            listing_text=listing.text,
            listing_price=listing.price_uzs,
        )
        conversation = SellerConversation(task)
        opening = conversation.opening_message()
        if task.status is TaskStatus.FILTER_FAIL:
            result.outcome = "skipped_filter_fail"
            result.detail = "filter failed at conversation start; seller not contacted"
            result.transcript = [list(t) for t in task.transcript]
            return

        # Channel order: OLX when a real channel exists, else Telegram.
        if self.olx.available:
            result.channel_used = "olx"
            sent = await self.olx.send(opening)
            self.gate.record_first_message(self.clock.now())
            if sent.ok:
                result.steps.append("olx: opening sent, waiting for reply")
                window_s = self.config.escalation_minutes * 60
                reply = await self.olx.recv(window_s)
                if reply is not None:
                    result.steps.append("olx: seller replied inside the window")
                    await self._drive_conversation(
                        conversation, self.olx, opening, result, first_reply=reply
                    )
                    result.transcript = [list(t) for t in task.transcript]
                    return
                result.steps.append(
                    f"olx: no reply in {self.config.escalation_minutes} min, escalating to Telegram"
                )
            else:
                result.steps.append(f"olx: send failed ({sent.detail}), escalating to Telegram")
        else:
            result.steps.append(
                "olx: messaging not programmatically available; Telegram-first"
            )

        transport, resolve = await self.telegram_factory(contact)
        result.resolve = resolve.public_dict()
        result.steps.append(f"telegram resolve: {resolve.status.value} ({resolve.detail})")
        if resolve.flood:
            raise FloodStop("Telegram flood/limit during resolve")
        if transport is None:
            result.outcome = {
                ResolveStatus.SESSION_NEEDED: "blocked_session_needed",
                ResolveStatus.NOT_FOUND: "telegram_not_found",
                ResolveStatus.INVALID_PHONE: "blocked_invalid_phone",
            }.get(resolve.status, "blocked_resolve_error")
            result.detail = resolve.detail
            result.transcript = [list(t) for t in task.transcript]
            return

        result.channel_used = "telegram" if not self.config.dry_run else "telegram (dry-run)"
        if not self.olx.available:
            self.gate.record_first_message(self.clock.now())
        await self._drive_conversation(conversation, transport, opening, result)
        result.transcript = [list(t) for t in task.transcript]

    async def run_batch(self, items: list) -> list[OutreachResult]:
        results = []
        for listing, request in items:
            results.append(await self.run_one(listing, request))
            if self.gate.stopped_reason:
                break
        return results


# ---------------------------------------------------------------- test channel

def test_channel_from_env() -> str:
    return os.environ.get("TEST_CHANNEL", "").strip().lstrip("@")


async def watch_test_channel(request: BuyerRequest, cycles: int = 1,
                             runner: OutreachRunner | None = None,
                             fetcher=None) -> list[OutreachResult]:
    """Poll David's test channel; new matching posts trigger outreach.

    Dry-run unless the runner config says otherwise. First poll primes
    the seen set, so use cycles >= 2 with a post landing in between,
    or run it continuously while a teammate posts.
    """
    from search.watcher import test_channel_watcher

    if not test_channel_from_env():
        raise SystemExit(
            "TEST_CHANNEL is not set. Create a public Telegram channel, "
            "then set TEST_CHANNEL=<username> (see docs/TELEGRAM-SETUP.md)."
        )
    runner = runner or OutreachRunner()
    watcher = test_channel_watcher([request], fetcher=fetcher)
    results: list[OutreachResult] = []
    for cycle in range(max(1, cycles)):
        for event in watcher.poll_once():
            results.append(await runner.run_one(event.listing, event.request))
        if cycle + 1 < cycles:
            await runner.clock.sleep(15)
    return results


# ---------------------------------------------------------------- CLI

def _fetch_offer(offer_id: str) -> dict | None:
    import urllib.request as _rq

    from .phones import _HEADERS

    url = f"https://www.olx.uz/api/v1/offers/{offer_id}/"
    req = _rq.Request(url, headers=_HEADERS)
    with _rq.urlopen(req, timeout=20) as resp:
        payload = json.loads(resp.read().decode("utf-8", "replace"))
    data = payload.get("data")
    return data if isinstance(data, dict) else None


def _listing_from_args(args) -> Listing:
    from search.sources.olx import parse_olx_offer

    from .phones import fetch_listing_html, olx_offer_id_from_html

    offer_id = (args.offer_id or "").strip()
    if not offer_id and args.listing_url:
        offer_id = olx_offer_id_from_html(fetch_listing_html(args.listing_url))
    if not offer_id:
        raise SystemExit(
            "Could not recover the OLX offer id. Pass --offer-id <numeric id> "
            "(visible in the offer API), or check the listing URL."
        )
    offer = _fetch_offer(offer_id)
    if not offer:
        raise SystemExit(f"OLX offer {offer_id} not found via the API.")
    listing = parse_olx_offer(offer)
    if listing is None:
        raise SystemExit(f"OLX offer {offer_id} could not be parsed.")
    return listing


def _print_result(result: OutreachResult) -> None:
    print(f"\n== {result.listing_title}")
    print(f"   {result.listing_url}")
    print(f"   outcome: {result.outcome} · channel: {result.channel_used or '-'}"
          f" · dry_run: {result.dry_run}")
    if result.contact:
        print(f"   contact: phone {result.contact.get('phone_masked') or 'none'}, "
              f"@{result.contact.get('telegram_username') or 'none'}")
    for step in result.steps:
        print(f"   - {step}")
    for who, text in result.transcript:
        print(f"   [{who}] {text}")
    if result.agreed_price_uzs:
        print(f"   agreed: {result.agreed_price_uzs:,} UZS · savings "
              f"{result.savings_uzs:,} · commission {result.commission_uzs:,}")
    if result.detail:
        print(f"   detail: {result.detail}")


async def _main_async(args) -> int:
    config = OutreachConfig.from_env()
    if args.live:
        config.dry_run = False
    if args.escalation_minutes is not None:
        config.escalation_minutes = args.escalation_minutes
    if args.max_conversations is not None:
        config.max_conversations_per_run = args.max_conversations
    if args.seller_script:
        config.seller_script = [s.strip() for s in args.seller_script.split("|") if s.strip()]

    if not config.dry_run:
        ready, detail = session_configured()
        if not ready:
            print("LIVE mode refused: no Telegram session configured.")
            print(f"  {detail}")
            print("  Follow docs/TELEGRAM-SETUP.md, then retry. Nothing was sent.")
            return 2
        print("LIVE mode: real messages will be sent from David's Telegram account.")
        print(f"  limits: max {config.max_conversations_per_run} conversations, "
              f"{config.min_gap_minutes} min spacing, quiet hours "
              f"{config.quiet_start_hour:02d}:00-{config.quiet_end_hour:02d}:00 Tashkent")

    request = BuyerRequest.parse_free_text(args.request or "")
    if args.budget_uzs:
        from search.requests import parse_budget_uzs

        request.budget_uzs = parse_budget_uzs(args.budget_uzs)

    runner = OutreachRunner(config=config)
    try:
        if args.watch_test_channel:
            results = await watch_test_channel(request, cycles=args.cycles, runner=runner)
            if not results:
                print("No new matching posts in the test channel this run.")
        else:
            listing = _listing_from_args(args)
            results = [await runner.run_one(listing, request)]
    finally:
        await runner.close()
    for result in results:
        _print_result(result)
    print(f"\nProof log: {config.proof_log_path}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Savdo seller outreach (dry-run by default)")
    parser.add_argument("--listing-url", default="", help="OLX listing URL")
    parser.add_argument("--offer-id", default="", help="OLX numeric offer id")
    parser.add_argument("--request", default="", help='buyer request, e.g. "Cobalt, 2019-2022, avtomat, 120 mln"')
    parser.add_argument("--budget-uzs", default="", help="override budget, e.g. 120000000 or '120 mln'")
    parser.add_argument("--dry-run", action="store_true", help="dry-run (default; explicit no-op)")
    parser.add_argument("--live", action="store_true", help="send real messages (needs Telegram session)")
    parser.add_argument("--escalation-minutes", type=int, default=None, help="OLX no-reply window before Telegram (default 30)")
    parser.add_argument("--max-conversations", type=int, default=None, help="max new seller conversations this run (default 3)")
    parser.add_argument("--seller-script", default="", help="dry-run seller replies, pipe-separated")
    parser.add_argument("--watch-test-channel", action="store_true", help="poll TEST_CHANNEL for new posts")
    parser.add_argument("--cycles", type=int, default=2, help="watcher poll cycles (default 2)")
    args = parser.parse_args(argv)
    if not args.watch_test_channel and not (args.listing_url or args.offer_id):
        parser.error("pass --listing-url or --offer-id, or --watch-test-channel")
    return asyncio.run(_main_async(args))


if __name__ == "__main__":
    raise SystemExit(main())
