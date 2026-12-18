"""Savdo AI live Telegram wrapper (single seller chat).

Wraps the haggle engine in a real Telegram chat via Telethon, from
David's own user account, so the negotiation reads like a person
chatting, not a bot. The engine decides every offer (never above the
buyer max); the Gemini writer (engine/gemini_writer.py) only words
the messages, in Uzbek, Russian, or English, mirroring the seller.
Without GEMINI_API_KEY the engine templates are used.

Dry run first (no Telegram, no credentials needed):

    python3 -m bot.savdo_telethon --dry-run

Live run (one seller chat, stops on ACCEPT / WALK_AWAY / HANDOFF):

    pip install -r requirements.txt
    # .env: TELEGRAM_API_ID, TELEGRAM_API_HASH (my.telegram.org),
    # optional GEMINI_API_KEY (Google AI Studio),
    # optional TELEGRAM_SESSION_STRING (scripts/make_session.py)
    python3 -m bot.savdo_telethon --item "iPhone 13" --max 3500000 \
        --seller @seller_username --buyer me --lang uz

Every live run writes a transcript file (transcript-<item>.txt) next
to this file: the replay backup for the demo.

Safety rules built in: one seller chat per run, human typing pace,
the run stops the moment the engine reaches a terminal state, and a
HANDOFF (delivery, documents, meeting questions) pings the buyer
instead of guessing.
"""

import argparse
import asyncio
import os
import random
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine import GeminiWriter, HaggleEngine, SimulatedSeller, State, detect_lang, fmt

_INTENT_BY_STATE = {
    State.COUNTER: "counter",
    State.CONCEDE: "concede",
    State.ACCEPT: "accept",
    State.WALK_AWAY: "walk",
}

# ---------------------------------------------------------------- price parsing

_MULTIPLIERS = [
    (r"mln|million|млн|миллион\w*", 1_000_000),
    (r"ming|тыс\w*|тысяч\w*", 1_000),
]

_NUM_RE = re.compile(r"\d[\d\s.,]*\d|\d")


def _parse_number_token(token):
    """Turn '3 500 000', '3.500.000', '3,5' or '3500000' into a float."""
    t = token.strip().replace("\u00a0", " ")
    if not t:
        return None
    if re.fullmatch(r"\d{1,3}([ .]\d{3})+", t):
        return float(re.sub(r"[ .]", "", t))
    if re.fullmatch(r"\d+[.,]\d{1,2}", t):
        return float(t.replace(",", "."))
    digits = re.sub(r"\D", "", t)
    return float(digits) if digits else None


def parse_price(text):
    """Extract a som price from a seller message, or return None.

    Handles: '3 500 000', '3500000', '3.500.000', '3.5 mln', '3,5 mln',
    '105 mln', '500 ming', 'Narxi 4 600 000 som'.
    """
    if not text:
        return None
    low = text.lower()
    best = None
    for m in _NUM_RE.finditer(low):
        value = _parse_number_token(m.group())
        if value is None:
            continue
        tail = low[m.end():m.end() + 14]
        mult = 1
        for pattern, factor in _MULTIPLIERS:
            if re.match(rf"\s*(?:{pattern})\b", tail):
                mult = factor
                break
        value *= mult
        if value < 10_000:
            continue
        if best is None or value > best:
            best = value
    return int(best) if best is not None else None


# ---------------------------------------------------------------- transcript

class Transcript:
    def __init__(self, item):
        safe = re.sub(r"[^a-z0-9]+", "-", item.lower()).strip("-") or "item"
        self.path = HERE / f"transcript-{safe}.txt"
        self.lines = []

    def add(self, who, text):
        line = f"{who}: {text}"
        self.lines.append(line)
        print(line, flush=True)

    def save(self):
        self.path.write_text("\n".join(self.lines) + "\n", encoding="utf-8")
        return self.path


def reword(writer, engine, intent, template, offer, seller_text=""):
    """Gemini wording for an engine decision, template fallback."""
    text, source = writer.write(
        intent,
        item=engine.item,
        offer=offer,
        max_price=engine.max_price,
        lang=engine.lang,
        template=template,
        seller_text=seller_text,
        history=list(engine.log),
    )
    return text, source


# ---------------------------------------------------------------- dry run

def dry_run():
    """Parser checks + simulated haggle through the writer path.

    No keys needed: with no GEMINI_API_KEY the writer falls back to
    templates, which is exactly the live fallback behavior.
    """
    cases = [
        ("Narxi 4 600 000", 4_600_000),
        ("3500000", 3_500_000),
        ("3.500.000 som", 3_500_000),
        ("3.5 mln", 3_500_000),
        ("3,5 mln, oxirgi narx", 3_500_000),
        ("105 mln", 105_000_000),
        ("500 ming", 500_000),
        ("Цена 125 000 000", 125_000_000),
        ("Yetkazib berish bormi?", None),
        ("2 ta bor", None),
    ]
    print("Price parser checks:")
    ok = True
    for text, expected in cases:
        got = parse_price(text)
        mark = "ok " if got == expected else "FAIL"
        if got != expected:
            ok = False
        print(f"  [{mark}] {text!r} -> {got} (expected {expected})")
    if not ok:
        sys.exit(1)

    print("\nSimulated haggle through the wrapper path (iPhone 13, uz):")
    writer = GeminiWriter()
    print(f"Writer path: {'gemini' if writer.enabled else 'template (no GEMINI_API_KEY)'}")
    engine = HaggleEngine(item="iPhone 13", max_price=3_500_000, lang="uz")
    seller = SimulatedSeller(ask=4_600_000, floor=3_400_000, lang="uz")
    tr = Transcript("iphone-13-dry-run")
    text, _ = reword(writer, engine, "open", engine.start(), offer=None)
    tr.add("BOT", text)
    state = engine.state
    for _ in range(10):
        s_text, _ = seller.respond(text)
        if not s_text:
            break
        tr.add("SELLER", s_text)
        text, state, ping = engine.reply(s_text, parse_price(s_text))
        if text:
            offer = engine.best_seller_price if state is State.ACCEPT else engine.my_offer or None
            text, _ = reword(writer, engine, _INTENT_BY_STATE[state], text, offer, s_text)
            tr.add("BOT", f"{text}   [{state.value}]")
        if ping:
            tr.add("PING", ping)
        if state in (State.ACCEPT, State.WALK_AWAY, State.HANDOFF):
            break
    assert engine.my_offer <= engine.max_price, "bot offered above max"
    print(f"\nDry run passed. Final state {state.value}, bot never offered above {fmt(engine.max_price)}.")
    print(f"Transcript saved: {tr.save()}")


# ---------------------------------------------------------------- live run

def load_env():
    for env_path in (ROOT / ".env", HERE / ".env"):
        if env_path.exists():
            for line in env_path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    os.environ.setdefault(key.strip(), value.strip())


async def live(item, max_price, seller_id, buyer_id, lang):
    try:
        from telethon import TelegramClient, events
        from telethon.sessions import StringSession
    except ImportError:
        sys.exit("Telethon is not installed. Run: pip install -r requirements.txt")

    load_env()
    api_id = os.environ.get("TELEGRAM_API_ID")
    api_hash = os.environ.get("TELEGRAM_API_HASH")
    if not api_id or not api_hash:
        sys.exit("Set TELEGRAM_API_ID and TELEGRAM_API_HASH in .env (my.telegram.org).")

    writer = GeminiWriter()
    engine = HaggleEngine(item=item, max_price=max_price, lang=lang)
    lang_locked = lang in ("uz", "ru", "en")
    tr = Transcript(item)
    done = asyncio.Event()

    session_string = os.environ.get("TELEGRAM_SESSION_STRING", "").strip()
    session = StringSession(session_string) if session_string else str(HERE / "savdo_session")
    client = TelegramClient(session, int(api_id), api_hash)

    async def send_human(entity, text):
        try:
            async with client.action(entity, "typing"):
                await asyncio.sleep(random.uniform(2, 6))
        except Exception:
            await asyncio.sleep(random.uniform(2, 4))
        await client.send_message(entity, text)

    @client.on(events.NewMessage(from_users=seller_id))
    async def on_seller(event):
        nonlocal lang_locked
        s_text = event.raw_text or ""
        tr.add("SELLER", s_text)
        if not lang_locked:
            engine.lang = detect_lang(s_text, default=engine.lang)
            lang_locked = True
        text, state, ping = engine.reply(s_text, parse_price(s_text))
        if text:
            offer = engine.best_seller_price if state is State.ACCEPT else engine.my_offer or None
            text, _ = await asyncio.to_thread(
                reword, writer, engine, _INTENT_BY_STATE[state], text, offer, s_text
            )
            entity = await event.get_chat()
            await send_human(entity, text)
            tr.add("BOT", f"{text}   [{state.value}]")
        if ping:
            await client.send_message(buyer_id, f"Savdo AI ping, {item}: {ping}")
            tr.add("PING", ping)
        if state in (State.ACCEPT, State.WALK_AWAY, State.HANDOFF):
            tr.save()
            done.set()

    await client.connect()
    if not await client.is_user_authorized():
        if session_string:
            await client.disconnect()
            sys.exit("TELEGRAM_SESSION_STRING is invalid or expired. "
                     "Regenerate it with: python3 scripts/make_session.py")
        await client.start()  # local first run: phone + code login
    try:
        opener, _ = await asyncio.to_thread(
            reword, writer, engine, "open", engine.start(), None
        )
        entity = await client.get_entity(seller_id)
        await send_human(entity, opener)
        tr.add("BOT", opener)
        print(f"Haggling with {seller_id} for {item}, max {fmt(max_price)}. Ctrl+C to stop.")
        try:
            await done.wait()
        except KeyboardInterrupt:
            pass
        tr.save()
        print(f"Done. Final state {engine.state.value}. Transcript: {tr.path}")
    finally:
        await client.disconnect()


def main():
    ap = argparse.ArgumentParser(description="Savdo AI Telegram haggle wrapper")
    ap.add_argument("--dry-run", action="store_true", help="test parser + simulated haggle, no Telegram")
    ap.add_argument("--item", default="iPhone 13")
    ap.add_argument("--max", type=int, default=3_500_000, dest="max_price")
    ap.add_argument("--seller", help="seller username or id, e.g. @seller")
    ap.add_argument("--buyer", default="me", help="who gets the ping, default: me (Saved Messages)")
    ap.add_argument("--lang", default="uz", choices=["uz", "ru", "en", "auto"],
                    help="chat language; auto mirrors the seller")
    args = ap.parse_args()

    if args.dry_run:
        dry_run()
        return
    if not args.seller:
        sys.exit("Live run needs --seller @username. Or test first with --dry-run.")
    lang = "uz" if args.lang == "auto" else args.lang
    asyncio.run(live(args.item, args.max_price, args.seller, args.buyer, lang))


if __name__ == "__main__":
    main()
