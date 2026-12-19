#!/usr/bin/env python3
"""Sunday live demo (deck slide 7), terminal version.

Flow: buyer request -> teammate posts in the test channel -> watcher
detects in seconds -> bot clarifies -> haggles -> buyer card.

The post is a fixture (FixtureFeed): no real channel is written to.
The watcher, filter, clarification and haggle are the real code.
Live seller chats run through Telethon when a session is connected
(bot/seller.py uses the same classify/clarify logic).

Run: python3 scripts/demo_live.py
"""

import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from engine.flow import ScriptedSeller, run_flow
from search.deck_demo import cobalt_request
from search.funnel import make_card
from search.watcher import ChannelWatcher, FixtureFeed


def main() -> int:
    request = cobalt_request(paint="no_paint")
    print("STEP 1 · Buyer request")
    print(f"  {request.summary('ru')}  (budget {request.budget_uzs:,} so'm)".replace(",", " "))

    feed = FixtureFeed()
    watcher = ChannelWatcher(channels=[feed.channel], requests=[request], fetcher=feed.fetch)
    watcher.poll_once()  # prime: history is not news

    print("\nSTEP 2 · Teammate posts in the test channel (fixture)")
    feed.post("Cobalt 2021 avtomat benzin sotiladi. Narxi 125 mln. Toshkent. @seller_1")
    started = time.time()
    events = watcher.poll_once()
    detected = time.time() - started
    if not events:
        print("  Watcher missed the post. FAIL")
        return 1
    event = events[0]
    print(f"  Watcher detected {event.post_url} in {detected:.2f}s "
          f"(verdict before clarification: {event.verdict_status})")

    print("\nSTEP 3 · Bot writes first: clarify, then haggle")
    seller = ScriptedSeller(125_000_000, 112_000_000, lang="uz", facts={
        "mileage_km": "45 ming km", "paint": "kraska yo'q",
        "answer": "45 ming km, kraska yo'q",
    })
    flow = run_flow(request, event.listing, seller=seller)
    for who, text in flow.transcript:
        print(f"  {who.upper()}: {text}")

    card = make_card(request, flow, status="best")
    print("\nBUYER CARD")
    print(f"  {card.title}")
    print(f"  Characteristics: {card.characteristics_line}")
    print(f"  Seller price: {card.seller_price_uzs:,} -> after haggle: {card.agreed_price_uzs:,}".replace(",", " "))
    print(f"  Savings {card.savings_uzs:,} · commission (10%) {card.commission_uzs:,}".replace(",", " "))
    print(f"  Seller contact: {card.visible_contact} (opens after payment)")
    ok = flow.agreed and card.agreed_price_uzs == 112_000_000 and card.commission_uzs == 1_300_000
    print("\nDEMO", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
