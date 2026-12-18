# Savdo AI

**A Telegram haggle bot that negotiates for the buyer and only pings them at their price.**

Tell Savdo AI what you want and your max price. It chats with the seller in Uzbek or Russian, haggles down toward your max, and notifies you only when the deal is at or under it. It never offers above your max. If the seller asks about delivery, documents, meeting place, or payment terms, the bot stops and hands the conversation to you instead of guessing.

Built at the Zero to One 48h AI Hackathon, Founders Hub, Tashkent, Dec 18-20, 2026.

## Team

- **David (Doston Isoev)** — product, demo, pitch
- **Rustam Imamov** — seller flow, test listings
- **Shohjahon Zikirov** — bot logic, language prompts

## Quick start: local demo (no keys needed)

```bash
python3 demo.py
```

Runs the 3 test items against a simulated seller and prints full transcripts (also saved to `demo-output.txt`):

| Item | Buyer max | Result |
| --- | --- | --- |
| iPhone 13 | 3,500,000 UZS | Deal at 3,476,800 (Uzbek) |
| Cobalt | 105,000,000 UZS | Polite walk-away, seller stayed at 112,332,800 (Russian) |
| 1-room rent | 5,000,000 UZS/mo | Deal at 4,970,400 (Uzbek) |

Plus a handoff case: a delivery question stops the bot and pings the buyer.

## Tests

```bash
pip install -r requirements.txt
pytest tests/          # 18 tests
```

Covers: closes under max, walks away at max, never offers above max, delivery/payment questions trigger handoff, Uzbek and Russian flows, price parsing (`3 500 000`, `3.5 mln`, `500 ming`), task store, and seller-conversation logic.

## Run the Telegram bot

```bash
pip install -r requirements.txt
cp .env.example .env   # then fill it in
python3 -m bot
```

Environment variables:

| Variable | Where to get it |
| --- | --- |
| `TELEGRAM_API_ID` | https://my.telegram.org → API development tools |
| `TELEGRAM_API_HASH` | same page |
| `BOT_TOKEN` | @BotFather → /newbot |

First run: the seller client asks for a phone number and login code in the terminal (Telegram's own login). The session is stored in a local `.session` file, gitignored. Never put keys in code or chat; `.env` is gitignored too.

Buyer commands: `/start`, `/new` (item, max price, seller, language), `/status`, `/cancel <id>`.

## Architecture

```
Buyer ──/new──▶ Buyer bot (BOT_TOKEN) ──creates──▶ HaggleTask (tasks.json)
                                                        │
Seller ◀──chat── Seller client (user account) ◀── SellerConversation
                                                        │
                                                  HaggleEngine
                                              (guardrails, UZ/RU lines,
                                               price parsing, handoff)
```

- `engine/haggle.py` — pure-Python negotiation state machine. No dependencies, fully tested. Offers are clamped to the buyer max; round 4 is the final offer at full max; refusal after that means a polite walk-away. `parse_price` normalizes how sellers write prices; `detect_lang` mirrors Uzbek/Russian.
- `bot/store.py` — `HaggleTask` + JSON-backed `TaskStore` (PENDING, NEGOTIATING, ACCEPTED, WALKED_AWAY, HANDOFF, CANCELLED).
- `bot/seller.py` — `SellerConversation` (pure logic, testable offline) and `run_seller_chat`, the Telethon wiring. Seller chats run from a user account because bots cannot message users who never started them.
- `bot/buyer_bot.py` — buyer-facing commands and the `/new` conversation flow.
- `bot/main.py` — runs both clients in one process, resumes open tasks on restart, routes buyer pings.
- `demo.py` — offline demo with a simulated seller.

## Guardrails (enforced in code, covered by tests)

- Never offer above the buyer's max price.
- One chat per seller; stop when they say no (final offer, then walk away).
- Delivery, documents, meeting, or payment questions → HANDOFF to the buyer, bot says nothing.
- Replies mirror the seller's language (Uzbek or Russian).
- Only haggle with sellers who listed publicly and expect offers.

## 48h roadmap

- **Fri night (Dec 18):** engine + bot skeleton done. Wire to live Telegram, test with a teammate playing the seller, record the first clean haggle as replay backup.
- **Sat (Dec 19):** first real public listings, one chat per seller. Fix prompts from real replies. Add seller-reply edge cases (voice notes, "oxirgi narx" firm prices, multi-item listings).
- **Sun (Dec 20):** polish buyer UX (inline buttons, task cards), pitch rehearsal twice, live demo first with `demo-output.txt` replay ready if a seller goes silent.

## Pitch

`docs/savdo-pitch-dec18.pdf` — 8-slide deck with speaker notes.

## Status

Hackathon build. Engine, tests, demo, and bot skeleton are complete and committed locally. Going live needs the three env vars above and one Telegram user-account login by the team.
