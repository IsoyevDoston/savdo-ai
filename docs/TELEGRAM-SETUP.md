# Telegram setup for real seller outreach

Savdo negotiates with sellers from David's own Telegram account
(Telethon user session), because bots cannot message people who
never started them. Nothing sends until every step below is done
and live mode is switched on explicitly. Dry-run is the default.

## The 3 things David must do to go live

1. **Create the session** (one time, on your own computer):
   - Go to https://my.telegram.org -> API development tools.
     Create an app, copy `api_id` and `api_hash`.
   - Run: `pip install -r requirements.txt` then
     `python3 scripts/make_session.py`
   - It asks for your phone number and the login code Telegram
     sends you. It prints one long string: your session.
   - Treat that string like a password. Never paste it in chat,
     never commit it. If it leaks: Telegram Settings -> Devices ->
     terminate the session, then generate a new one.
2. **Create the test channel**:
   - In Telegram: New Channel -> make it **public** -> pick a
     username, for example `savdo_test_channel`.
   - Public matters: the watcher reads `t.me/s/<username>`, which
     only works for public channels.
   - Send the username to Atlas. It goes into `TEST_CHANNEL`.
3. **Approve the first 3 listings**:
   - Atlas shows you the exact listings, the exact first messages,
     and the budget guardrail for each. Nothing sends to a real
     seller until you approve those 3 by name.

## Railway variables (secure entry only)

Set these in Railway -> savdo-ai service -> Variables. Secrets go
through the secure entry page, never through chat text.

| Variable | Value |
|---|---|
| `TELEGRAM_API_ID` | from my.telegram.org |
| `TELEGRAM_API_HASH` | from my.telegram.org |
| `TELEGRAM_SESSION_STRING` | output of `scripts/make_session.py` |
| `TEST_CHANNEL` | your public test channel username, no @ |
| `SAVDO_OUTREACH_DRY_RUN` | `1` (keep until the first live run is approved) |

Optional tuning (defaults are safe):

| Variable | Default | Meaning |
|---|---|---|
| `SAVDO_ESCALATION_MINUTES` | 30 | OLX no-reply window before Telegram escalation |
| `SAVDO_MAX_CONVERSATIONS` | 3 | new seller conversations per run |
| `SAVDO_MIN_GAP_MINUTES` | 10 | spacing between first messages |
| `SAVDO_QUIET_START` / `SAVDO_QUIET_END` | 23 / 8 | no new outreach, Tashkent time |
| `SAVDO_PROOF_LOG` | `data/proof_log.jsonl` | outreach proof log path |

## How a live run works

1. A listing matches a buyer request (search or test-channel watcher).
2. Savdo reads the seller phone from OLX (per-offer phones endpoint)
   or the @username from the listing text.
3. OLX in-app chat has no programmatic API in our stack, so Savdo
   goes Telegram-first: it resolves the phone to a Telegram user.
   If the seller's privacy hides them by number, Savdo stops and
   hands you the listing link instead. No retries, no tricks.
4. First message asks the missing characteristics (mileage, paint,
   battery...). If the answers break the request, Savdo exits
   politely before any haggling.
5. Haggling runs under a hard guardrail: never above the buyer
   budget. Inspection, documents and payment questions hand off to
   you. Every conversation lands in the proof log with its full
   transcript.

## Safety limits (always on)

- Max 3 new seller conversations per run, 10 minutes between first
  messages.
- Quiet hours 23:00-08:00 Tashkent: no new outreach.
- Any Telegram flood/limit error stops the whole run immediately.
- Kill switch: set `SAVDO_OUTREACH_KILL=1` in Railway, or create a
  file named `STOP_OUTREACH`. Either stops all new outreach.
- Phone numbers are masked in every log and report.

## Test it safely first

Dry-run (sends nothing, prints intended messages):

```
python3 -m bot.outreach --offer-id <olx numeric id> \
  --request "Cobalt, 2019-2022, avtomat, 120 mln" --dry-run
```

Test channel (teammate posts, watcher reacts, dry-run outreach):

```
python3 -m bot.outreach --watch-test-channel \
  --request "iPhone 13, 128 GB, 3.5 mln" --cycles 5
```

Live (only after the 3 steps above):

```
python3 -m bot.outreach --offer-id <olx numeric id> \
  --request "Cobalt, 2019-2022, avtomat, 120 mln" --live
```
