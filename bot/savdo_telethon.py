"""Savdo AI live Telegram wrapper, night 1 wiring, Dec 18 2026.

Wraps savdo_engine.HaggleEngine in a real Telegram chat via Telethon.
The engine still decides every offer, so the bot never offers above the
buyer's max price. This file only moves messages and parses prices.

Dry run first (no Telegram, no credentials needed):

    python3 savdo_telethon.py --dry-run

Live run (one seller chat, stops on ACCEPT / WALK_AWAY / HANDOFF):

    pip install telethon
    # put TELEGRAM_API_ID and TELEGRAM_API_HASH in a local .env file
    # (from my.telegram.org). Never put them in code or chat.
    python3 savdo_telethon.py --item "iPhone 13" --max 3500000 \
        --seller @seller_username --buyer me --lang uz

Every live run writes a transcript file (transcript-<item>.txt) in this
folder. That file is your replay backup for the Sunday demo.

Safety rules built in: one seller chat per run, the bot stops the moment
the engine reaches a terminal state, and a HANDOFF (delivery, documents,
meeting questions) pings the buyer instead of guessing.
"""

import argparse
import asyncio
import os
import re
import sys
from pathlib import Path

from savdo_engine import HaggleEngine, SimulatedSeller, State, fmt

HERE = Path(__file__).resolve().parent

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
    # Grouped thousands with spaces or dots: 3 500 000 / 3.500.000
    if re.fullmatch(r"\d{1,3}([ .]\d{3})+", t):
        return float(re.sub(r"[ .]", "", t))
    # Decimal comma or dot: 3,5 / 3.5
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
        # Ignore small numbers (counts, years, quantities) unless a
        # multiplier made them a real price.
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


# ---------------------------------------------------------------- dry run

def dry_run():
    """Run the wrapper logic against the simulated seller. No Telegram."""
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
    engine = HaggleEngine(item="iPhone 13", max_price=3_500_000, lang="uz")
    seller = SimulatedSeller(ask=4_600_000, floor=3_400_000, lang="uz")
    tr = Transcript("iphone-13-dry-run")
    text = engine.start()
    tr.add("BOT", text)
    for _ in range(10):
        s_text, _ = seller.respond(text)
        if not s_text:
            break
        tr.add("SELLER", s_text)
        text, state, ping = engine.reply(s_text, parse_price(s_text))
        if text:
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
    env_path = HERE / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip())


async def live(item, max_price, seller_id, buyer_id, lang):
    try:
        from telethon import TelegramClient, events
    except ImportError:
        sys.exit("Telethon is not installed. Run: pip install telethon")

    load_env()
    api_id = os.environ.get("TELEGRAM_API_ID")
    api_hash = os.environ.get("TELEGRAM_API_HASH")
    if not api_id or not api_hash:
        sys.exit("Set TELEGRAM_API_ID and TELEGRAM_API_HASH in a local .env file (my.telegram.org).")

    engine = HaggleEngine(item=item, max_price=max_price, lang=lang)
    tr = Transcript(item)
    done = asyncio.Event()

    client = TelegramClient(str(HERE / "savdo_session"), int(api_id), api_hash)

    @client.on(events.NewMessage(from_users=seller_id))
    async def on_seller(event):
        s_text = event.raw_text or ""
        tr.add("SELLER", s_text)
        text, state, ping = engine.reply(s_text, parse_price(s_text))
        if text:
            await asyncio.sleep(2)  # human pace, not instant-fire
            await event.respond(text)
            tr.add("BOT", f"{text}   [{state.value}]")
        if ping:
            await client.send_message(buyer_id, f"Savdo AI ping, {item}: {ping}")
            tr.add("PING", ping)
        if state in (State.ACCEPT, State.WALK_AWAY, State.HANDOFF):
            tr.save()
            done.set()

    async with client:
        opener = engine.start()
        await client.send_message(seller_id, opener)
        tr.add("BOT", opener)
        print(f"Haggling with {seller_id} for {item}, max {fmt(max_price)}. Ctrl+C to stop.")
        try:
            await done.wait()
        except KeyboardInterrupt:
            pass
        tr.save()
        print(f"Done. Final state {engine.state.value}. Transcript: {tr.path}")


def main():
    ap = argparse.ArgumentParser(description="Savdo AI Telegram haggle wrapper")
    ap.add_argument("--dry-run", action="store_true", help="test parser + simulated haggle, no Telegram")
    ap.add_argument("--item", default="iPhone 13")
    ap.add_argument("--max", type=int, default=3_500_000, dest="max_price")
    ap.add_argument("--seller", help="seller username or id, e.g. @seller")
    ap.add_argument("--buyer", default="me", help="who gets the ping, default: me (Saved Messages)")
    ap.add_argument("--lang", default="uz", choices=["uz", "ru"])
    args = ap.parse_args()

    if args.dry_run:
        dry_run()
        return
    if not args.seller:
        sys.exit("Live run needs --seller @username. Or test first with --dry-run.")
    asyncio.run(live(args.item, args.max_price, args.seller, args.buyer, args.lang))


if __name__ == "__main__":
    main()
