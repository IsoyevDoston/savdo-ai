# Savdo AI

**A Telegram haggle bot that negotiates for the buyer and only pings them at their price.**

Tell Savdo AI what you want and your max price. It chats with the seller in Uzbek, Russian, or English from your own Telegram account, haggles down toward your max, and notifies you only when the deal is at or under it. It never offers above your max. If the seller asks about delivery, documents, meeting place, or payment terms, the bot stops and hands the conversation to you instead of guessing.

The haggle engine decides every price. Gemini only writes the human wording of each message, so the chat reads like a person negotiating, with natural phrasing and a human typing pace. Every Gemini message is validated in code before sending: the exact engine offer must be stated and no price above your max may appear, or the message falls back to a built-in template.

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

Part 2 of the demo runs the Gemini wording layer with a mocked Gemini transport (canned human lines, no network, no key) in Uzbek, Russian, and English, through the same guardrails as live mode.

## Tests

```bash
pip install -r requirements.txt
pytest tests/          # 34 tests
```

Covers: closes under max, walks away at max, never offers above max, delivery/payment questions trigger handoff, Uzbek/Russian/English flows and language mirroring, price parsing (`3 500 000`, `3.5 mln`, `500 ming`), task store, seller-conversation logic, and the Gemini writer guardrails (above-max wording rejected, wrong offer rejected, no-key and API-error fallback to templates, mocked HTTP, no network).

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
| `GEMINI_API_KEY` | https://aistudio.google.com/apikey (optional; templates used without it) |
| `GEMINI_MODEL` | optional override, default `gemini-2.5-flash` |
| `TELEGRAM_SESSION_STRING` | `python3 scripts/make_session.py` (needed on Railway, see below) |

First run: the seller client asks for a phone number and login code in the terminal (Telegram's own login). The session is stored in a local `.session` file, gitignored. Never put keys in code or chat; `.env` is gitignored too.

Buyer commands: `/start`, `/new` (item, max price, seller, language uz/ru/en/auto), `/status`, `/cancel <id>`.

Single-chat mode (one seller, from your own account, with transcript):

```bash
python3 -m bot.savdo_telethon --dry-run   # no keys needed
python3 -m bot.savdo_telethon --item "iPhone 13" --max 3500000 --seller @seller --lang auto
```

## Connect your Telegram account

Seller chats run from a real user account (bots cannot message users who never started them), so the haggling looks like a person chatting. Connect yours in four steps:

1. **API id/hash:** go to https://my.telegram.org, log in, open "API development tools", create an app. Copy `api_id` and `api_hash` into `.env` as `TELEGRAM_API_ID` / `TELEGRAM_API_HASH`.
2. **Bot token:** message @BotFather, send `/newbot`, follow the prompts. Put the token in `.env` as `BOT_TOKEN`. This bot only talks to buyers.
3. **Gemini key:** open https://aistudio.google.com/apikey, create a key, put it in `.env` as `GEMINI_API_KEY`. Without it the bot still works with template wording.
4. **Session:** run `python3 -m bot` locally once and complete the phone + code login, or generate a portable session string with `python3 scripts/make_session.py` and set `TELEGRAM_SESSION_STRING`. Treat the session string like a password.

## Deploy on Railway

Railway's filesystem is ephemeral, so the seller login must come from a session string, not a `.session` file.

1. Generate the session string on your own computer: `python3 scripts/make_session.py` (logs in interactively, prints the string).
2. In Railway, create a project from this GitHub repo (`IsoyevDoston/savdo-ai`). `railway.json` already sets the start command to `python -m bot` with Nixpacks.
3. In the service Variables, set: `TELEGRAM_API_ID`, `TELEGRAM_API_HASH`, `BOT_TOKEN`, `GEMINI_API_KEY`, `TELEGRAM_SESSION_STRING` (and optionally `GEMINI_MODEL`).
4. Deploy. The buyer bot starts from the token; the seller client connects with the session string and fails fast with a clear message if the string is invalid or expired (regenerate it with the script and update the variable).

Tasks are stored in a local JSON file, which resets on redeploy. That is fine for the hackathon. Moving to Supabase/Postgres later is a one-class change: `TaskStore.from_env()` already reads `DATABASE_URL` as a roadmap hook.

## Architecture

```
Buyer ──/new──▶ Buyer bot (BOT_TOKEN) ──creates──▶ HaggleTask (tasks.json)
                                                        │
Seller ◀──chat── Seller client (user account) ◀── SellerConversation
                                                        │
                                                  HaggleEngine
                                              (guardrails, UZ/RU/EN lines,
                                               price parsing, handoff)
                                                        │
                                                  GeminiWriter
                                              (human wording only,
                                               validated, template fallback)
```

- `engine/haggle.py` — pure-Python negotiation state machine. No dependencies, fully tested. Offers are clamped to the buyer max; round 4 is the final offer at full max; refusal after that means a polite walk-away. `parse_price` normalizes how sellers write prices; `detect_lang` mirrors Uzbek/Russian/English.
- `engine/gemini_writer.py` — Gemini wording layer (plain REST, stdlib only). The engine decides prices; Gemini writes the human text in the seller's language. Validates every generated message (exact offer stated, nothing above max, no AI mentions, no markdown/emoji spam) and falls back to templates on any failure. Logs which path was used, never the key.
- `bot/store.py` — `HaggleTask` + JSON-backed `TaskStore` (PENDING, NEGOTIATING, ACCEPTED, WALKED_AWAY, HANDOFF, CANCELLED).
- `bot/seller.py` — `SellerConversation` (pure logic, testable offline) and `run_seller_chat`, the Telethon wiring. Seller chats run from a user account because bots cannot message users who never started them.
- `bot/buyer_bot.py` — buyer-facing commands and the `/new` conversation flow.
- `bot/main.py` — runs both clients in one process, resumes open tasks on restart, routes buyer pings.
- `demo.py` — offline demo with a simulated seller.

## Guardrails (enforced in code, covered by tests)

- Never offer above the buyer's max price.
- Gemini wording is validated before sending: offer messages must state the exact engine offer, no parsed price may exceed the max, opening/walk-away messages carry no price. Failures fall back to templates.
- One chat per seller; stop when they say no (final offer, then walk away).
- Delivery, documents, meeting, or payment questions → HANDOFF to the buyer, bot says nothing.
- Replies mirror the seller's language (Uzbek, Russian, or English); the buyer can pin a language per task.
- Human pace: typing indicator plus a 2-6 second delay before each seller message.
- Only haggle with sellers who listed publicly and expect offers.

## 48h roadmap

- **Fri night (Dec 18):** engine + bot skeleton done. Wire to live Telegram, test with a teammate playing the seller, record the first clean haggle as replay backup.
- **Sat (Dec 19):** first real public listings, one chat per seller. Fix prompts from real replies. Add seller-reply edge cases (voice notes, "oxirgi narx" firm prices, multi-item listings).
- **Sun (Dec 20):** polish buyer UX (inline buttons, task cards), pitch rehearsal twice, live demo first with `demo-output.txt` replay ready if a seller goes silent.

## Pitch

`docs/savdo-pitch-dec18.pdf` — 8-slide deck with speaker notes.

## Status

Hackathon build. Engine, Gemini wording layer with guardrails, tests, demo (templates + mocked Gemini), Telethon wiring with human typing pace, and Railway deploy prep (session-string support, `railway.json`, `scripts/make_session.py`) are in the repo. Going live needs the env vars above and one Telegram user-account login by the team.
