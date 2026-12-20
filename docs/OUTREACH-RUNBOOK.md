# Outreach runbook: first real seller negotiations

Start: Sunday Dec 20, 2026, 09:00 Asia/Tashkent. Low volume, no
spam. David's account also talks to other people: Savdo stays quiet,
polite, and slow.

## Before 09:00 (setup checklist)

- [ ] `TELEGRAM_API_ID` / `TELEGRAM_API_HASH` in Railway variables
      (my.telegram.org -> API development tools).
- [ ] Session created: `python3 scripts/telegram_login.py --mode qr`,
      QR scanned, "SESSION OK" printed.
- [ ] Session string moved into Railway `TELEGRAM_SESSION_STRING`
      via secure entry; local `.session` file deleted.
- [ ] Test channel created: `python3 scripts/create_test_channel.py --live`;
      `TEST_CHANNEL` set in Railway.
- [ ] Watcher sanity: post a test listing in the channel, confirm
      `python3 -m bot.outreach --watch-test-channel --dry-run`
      sees it and produces a dry-run transcript.
- [ ] First-3 approval sheet reviewed and approved by David by name
      (`~/workspace/your_files/savdo-first3-approval.md`).
- [ ] `SAVDO_OUTREACH_DRY_RUN=1` still on. Kill switch known:
      `SAVDO_OUTREACH_KILL=1` or a `STOP_OUTREACH` file stops all.

## Safety limits (hard defaults, do not raise on day one)

| Limit | Value |
|---|---|
| New seller conversations per run | max 3 |
| Gap between first messages | min 10 minutes |
| Quiet hours (Tashkent) | 23:00-08:00, no new outreach |
| Offer cap | never above the buyer's max, enforced in code |
| Telegram flood/limit error | stop the whole run immediately |
| Kill switch | env `SAVDO_OUTREACH_KILL=1` or `STOP_OUTREACH` file |
| Dry-run | default ON; live only after David's approval |

One chat per seller. No repeated nudges: one follow-up maximum,
only after 24 hours, only if the seller replied at least once.

## Run order at 09:00

1. Re-run the picker (`python3 scripts/pick_first3.py`) so prices
   and listings are fresh; David re-approves if anything changed.
2. Dry-run each approved listing end to end; read the intended
   first message and opening offer once more.
3. Go live for seller 1 only. Watch the first exchange live.
4. Seller 2 after 10+ minutes, seller 3 after another 10+ minutes.
5. Log every message to `data/proof_log.jsonl` (automatic) and
   note outcomes in the end-of-day report.

## First-3 approval sheet (template)

One block per seller, filled by `scripts/pick_first3.py`:

```
## N. <listing title>
- Request: <buyer request summary>
- Listing: <OLX URL>
- Seller price: <price>
- Characteristics: <parsed characteristics>
- Filter verdict: matches | missing (will ask: <fields>)
- Seller: <name>, phone +998 ** *** ** NN (masked)
- Budget (max offer, hard cap): <UZS>
- Planned opening offer (after clarification): <UZS>

First message (Uzbek):
> <exact text>

First message (Russian):
> <exact text>

Approve #N?  [ ] Yes  [ ] No  [ ] Change budget/message
```

## Conversation flow per seller

1. **Resolve**: phone -> Telegram user. NOT_FOUND (privacy) is a
   final, honest outcome: mark the listing unreachable, move on.
2. **Clarify first**: ask every missing characteristic in one
   polite message (mileage? paint? battery? opened?). No haggling
   before the answers pass the filter.
3. **Filter**: an answer that fails the request (painted, high
   mileage, opened phone) ends the chat with the polite exit.
4. **Haggle**: engine offers, capped at budget. Inspection,
   documents, meeting and payment questions hand off to David;
   the agent never invents answers.
5. **Escalation timing**: OLX in-app chat has no programmatic API
   in our stack, so Savdo goes Telegram-first. If an OLX channel
   is ever wired: no OLX reply in 30 minutes (configurable,
   `SAVDO_ESCALATION_MINUTES`) -> escalate to Telegram.
6. **Close**: deal agreed in budget -> buyer card with price
   before/after, savings, 10% commission, seller contact after
   payment. No deal -> polite exit, transcript kept as proof.

## When things happen

- **Seller replies**: continue the engine flow; answer only what
  the engine decides. Anything personal or off-script: hand off
  to David, do not improvise.
- **No reply**: the run records a silence plan in the proof log
  (`followup_plan`): exactly ONE polite follow-up after 24 hours
  (configurable, `SAVDO_SILENCE_FOLLOWUP_HOURS`), sent by the
  scheduled outreach cycle, never twice. If the seller is still
  silent after a second 24-hour window, the conversation closes
  silently with no third message. The follow-up restates the last
  offer only if it is within the buyer max.
- **Seller says no / final price above budget**: one polite exit
  message, then silence. Never argue, never re-offer above cap.
- **Seller angry or asks to stop**: apologize once, stop, mark
  the seller do-not-contact in the log notes.
- **Telegram limit warning (flood/spam)**: STOP the run at once.
  Report to David. Do not retry that day.
- **Seller asks "are you a bot?"**: answer honestly and briefly:
  Savdo helps a buyer find and negotiate; a human reviews every
  deal before meeting or payment. Then continue only if the
  seller is fine with it.

## Transcript logging

Every conversation appends one JSON record to
`data/proof_log.jsonl`: listing, request, channel, masked contact,
resolve state, full transcript, outcome, agreed price, savings,
commission. Full phone numbers never appear in the log.

## End-of-day report format (to David)

```
Outreach report, <date>
- Sellers contacted: N (names + masked phones)
- Replies: N | Deals in budget: N | Walk-aways: N | No reply: N
- Best result: <item> <seller price> -> <agreed price>, saved <UZS>
- Any limit warnings: none / <details>
- Transcripts: data/proof_log.jsonl (N records)
- Next: <one line: continue tomorrow / fix X / stop>
```

## After day one

- Review transcripts with David before raising any limit.
- Only then consider: more sellers per run, shorter gaps,
  watcher-driven outreach on new channel posts.
- The proof page reads `data/proof_log.jsonl`; real transcripts
  replace simulations there, labeled with dates.
