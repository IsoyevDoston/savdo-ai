# Savdo AI post-demo launch plan: week 1 (Dec 21-27, 2026)

Written Dec 20, 2026 (round 5, workstream C), before the 18:00 demo.
Grounded in the product as verified live that morning: site + MCP live,
463 tests green, pipeline 100 analyzed / 79 simulated deals / $41,431
simulated savings (labeled simulation), 30-seller outreach queue ready
(masked phones; full numbers local-only), watcher read-only live,
waitlist durable on the Railway volume (stored 0 at backup time),
Click/Payme demo-only, Telethon session pending David's
`TELEGRAM_API_HASH` paste + QR login. Outreach safety limits come from
`docs/OUTREACH-RUNBOOK.md` and `docs/TELEGRAM-SETUP.md` and do not
change in week 1 without David's explicit approval.

Assumptions are labeled **[ASSUMPTION]**. Nothing here invents a
partnership, a user count, or revenue. Money figures from the pipeline
are simulations until a live deal closes and is labeled LIVE.

## Week-1 shape

| Day | Focus | Exit check |
|---|---|---|
| Mon Dec 21 | Demo results recap on channel; first outreach batch review; Telethon session live (David's paste + QR) | Batch-1 outcomes logged in proof log; session verified with one dry-run |
| Tue Dec 22 | How-it-works post; batch 2 if batch 1 healthy; build persistent seller suppression list | Suppression check wired before first contact; opt-out rate reviewed |
| Wed Dec 23 | Seller story post (only if a real live conversation exists); waitlist invite batch 1 (5 buyers) | Invite criteria applied; no placeholder post |
| Thu Dec 24 | Buyer savings card post (LIVE or labeled SIMULYATSIYA); Click/Payme merchant path decision | Entity/bank route chosen or explicitly parked |
| Fri Dec 25 | FAQ post; batch review; metrics checkpoint | Week-1 numbers published from proof log only |
| Sat Dec 26 | Waitlist push + referral post; invite batch 2 if metrics hold | Batch gates checked (see below) |
| Sun Dec 27 | Roadmap post; week-1 retro; decide week-2 caps with David | Written retro; cap changes only with David's yes |

## 1. Telegram channel content cadence (t.me/savdo_ai_test)

Week 1 reuses `data/channel_calendar.md` as written (Dec 21-27, Uzbek
first + short Russian, one post per day, two on Dec 21 and Dec 26):

- Mon Dec 21: live results recap + demo outcome post.
- Tue Dec 22: how it works (4 steps, commission rule).
- Wed Dec 23: seller story template, posted **only** after a real live
  conversation; if none exists, the slot stays empty or carries an
  honest "no live seller story yet" note. Never fill it with a
  simulation dressed as live.
- Thu Dec 24: buyer savings card, labeled LIVE or SIMULYATSIYA.
- Fri Dec 25: FAQ (budget cap, STOP, commission, no money held,
  simulation labeling).
- Sat Dec 26: waitlist push (real stored count from `/api/waitlist`) +
  referral coins post (coins are demo points, no cash value).
- Sun Dec 27: roadmap (live results, consent-based seller contact,
  Click/Payme next, categories).

Rules that carry over from demo week:

- Every bracketed placeholder is filled from the proof log / live API
  before posting; a placeholder is never posted, and a live number of
  0 is posted as 0.
- Simulations are labeled SIMULYATSIYA, live outreach LIVE. The two
  never mix in one number.
- Sellers are always masked (`+998 ** *** ** NN`); no full phone
  numbers, no seller names without consent.
- After each outreach batch: one short results post (contacted,
  replies, deals, walk-aways, no-reply), same format as the runbook
  end-of-day report.
- Posting time **[ASSUMPTION]**: late morning Tashkent (10:00-12:00)
  for the daily post, batch updates whenever a batch finishes outside
  quiet hours. Adjust after week 1 based on channel view stats.

Week 2+ rhythm **[ASSUMPTION]**: 3 posts/week (results, one
educational, one product/roadmap) plus batch updates. Cadence grows
only when there is real material; an empty week posts honest zeros.

## 2. Waitlist invite batches

The waitlist is the buyer funnel: entries land in `waitlist.jsonl` on
the volume with category (car / phone / rent / realestate / other) and
contact kind. Invites convert a waitlist entry into an active buyer
request. Seller-side capacity is the binding constraint, so buyer
invites pace behind outreach health, never ahead of it.

Batch plan:

| Batch | Size | When | Gate to proceed |
|---|---|---|---|
| 1 | 5 buyers | Wed Dec 23 | Batch-1 outreach reviewed; no flood warnings; opt-out rate under kill threshold |
| 2 | 10 buyers | Sat Dec 26 | Batch-1 buyers activated (first search done); reply rate holding |
| 3 | 20 buyers | Week 2 | Deal or walk-away outcomes recorded for batch 1-2 requests; Telethon session stable |

Selection criteria, in order:

1. Category phone or car first (engine strongest; rent next;
   real-estate stays waitlist-only until the category ships).
2. Complete request: item + budget + must-haves present (the onboarding
   flow already collects these; incomplete entries get one clarifying
   message, not an invite slot).
3. Reachable contact (Telegram handle preferred; phone contacts are
   invited via Telegram resolve, never by SMS blast).
4. Earliest signup first within the same category (FIFO fairness).

Pacing rules:

- One batch per day maximum; review activation before the next batch.
- Each invited buyer gets: welcome message (uz/ru/en matching their
  signup language), one concrete first-request prompt, and the honest
  commission rule (10% of savings, 0 if no savings, demo payment today
  until Click/Payme goes live).
- Invite codes / referral coins: the referral engine exists
  (`engine/referral.py`, +30 welcome / +50 first search / +100 first
  deal, 20 rewarded invites/month cap, self-referral blocked). Coins
  are demo points with no cash value; say so in every invite.
- Anyone who does not respond to the invite within 7 days stays on the
  waitlist; no repeated invite nudges in week 1.

## 3. Seller onboarding, opt-in and opt-out

Today's model (demo week): Savdo writes to sellers who listed publicly
on OLX, as a genuine buyer, in the seller's language, clarify-first,
never above the buyer budget, one conversation per seller, one
follow-up maximum after 24h of silence, then silent close. The
`/seller` page explains this in uz/ru/en.

Opt-out (live today, enforced in `engine/seller_fsm.py`):

- One word stops everything: `STOP` (universal), `YO'Q` / `kerak emas`
  / `yozmang` (uz), `НЕТ` / `не надо` / `не пишите` (ru), `stop
  messaging` / `leave me alone` (en).
- The FSM treats opt-out as terminal: one short polite closing, then
  silence forever in that conversation. Refusals and firm above-max
  prices get one polite exit, never an argument, never a re-offer.
- "Are you a bot?" is answered honestly: Savdo helps a buyer; a human
  reviews every deal before meeting or payment.

**Known gap to close in week 1 (Tue Dec 22):** opt-out is terminal
inside a conversation, but there is no persistent cross-conversation
suppression list in code yet. Build before any scale-up:

- A suppression store on the volume (`suppression.jsonl`): hashed
  phone/Telegram id + masked display + reason (opt_out / refuse /
  angry / sold) + timestamp. Hashes only; raw numbers stay in the
  local-only phones file.
- Pre-contact check in the outreach runner: a suppressed seller is
  skipped before resolve, and the skip is logged.
- Backfill from existing proof-log outcomes.
- Interim rule until it ships: before each batch, manually check the
  batch list against proof-log opt-out/refuse outcomes. No batch runs
  without that check.

Opt-in (to build in week 1, **[ASSUMPTION]** on wording): after a
completed conversation, a seller may opt in to receive future Savdo
buyer requests by replying `HA` / `ДА` / `YES`, or via the `/seller`
page. Opted-in sellers are contacted first for matching requests and
can opt out with the same one word at any time. Until opt-in ships,
every seller contact stays a one-off buyer conversation under the
runbook limits; no seller is marketed to.

Seller safety promises that stay public: Savdo never asks a seller for
prepayment or card details (prepayment requests are treated as scam
signals and stop the chat), never holds money, and hands meeting,
inspection, documents, and payment questions to the buyer.

## 4. Click / Payme integration

State today: demo only. `engine/money.py` implements the full demo
story (commission quote 10% of savings rounded to 1,000 so'm, demo
invoice/receipt, savings proof card, refund policy, dispute states)
and the site payment selector shows Click/Payme disabled with
"integration next". No real money moves; the demo unlock reveals the
seller contact and is labeled a simulation everywhere.

Integration steps, in dependency order:

1. **Merchant entity decision (David).** Click and Payme merchant
   onboarding requires a registered business with a bank account and a
   signed merchant agreement **[ASSUMPTION: Uzbek legal entity or
   individual entrepreneur is required; verify with each provider
   whether Horizn's US entity can contract directly or a local entity
   is needed]**. This is the long pole and sits outside engineering.
   Thu Dec 24 target: choose the route or park it explicitly.
2. **Merchant applications.** Apply to Click and Payme in parallel;
   collect merchant/service ids and test credentials. Timeline is the
   providers' review queue: **[ASSUMPTION] days to a few weeks**; do
   not promise users a date until test credentials exist.
3. **Sandbox integration (2-4 dev days after test credentials
   [ASSUMPTION]).** Create-payment call from the existing invoice
   object; hosted checkout redirect (no card data ever touches Savdo);
   return URL handling.
4. **Callback/webhook handling (the part that must be right).**
   Server-to-server payment confirmation with signature verification
   per provider docs, idempotency on the invoice id (a replayed
   callback must not double-unlock or double-count), amount equality
   check against the quoted commission, status polling as fallback
   when a callback is missed, and a payment ledger on the volume
   (invoice id, amount, state, timestamps; no card data).
5. **Contact gating.** Seller contact reveals only on a confirmed
   paid state from step 4, never on redirect return alone. The demo
   unlock path stays available, clearly labeled, until the first
   end-to-end real test transaction passes; then demo unlock is
   removed for live deals.
6. **Refunds and disputes.** Wire the existing refund policy (no
   savings = no fee; seller no-show = fee refunded; 7-day dispute
   window) to provider refund APIs; manual review queue for disputes;
   every refund writes a ledger entry.
7. **Reconciliation and receipts.** Daily check: ledger vs provider
   reports; receipt to the buyer after payment; commission income
   records handed to David's accounting (tax treatment is David's
   call with his accountant; nothing here assumes a rate).
8. **Go-live gate.** Three consecutive end-to-end test transactions
   (pay, callback, unlock, refund) on production credentials with
   team money, then a 5-buyer paid pilot before general enablement.

Until step 8 passes, every user-facing surface keeps the honest demo
labeling that ships today. No revenue is claimed anywhere until a real
commission settles.

## 5. Telethon production session plan

State today: outreach runs through David's signed-in Telegram Web
session (supervised). Railway `TELEGRAM_API_ID` is set;
`TELEGRAM_API_HASH` is still empty (browser paste failed twice; the
field is prepared). Dry-run is the default (`SAVDO_OUTREACH_DRY_RUN=1`);
the kill switch is `SAVDO_OUTREACH_KILL=1` or a `STOP_OUTREACH` file.

Go-live sequence (Mon Dec 21, David + parent):

1. David pastes `TELEGRAM_API_HASH` into Railway Variables (secure
   entry only; never chat, never git).
2. Create the session: `python3 scripts/telegram_login.py --mode qr`,
   David scans the QR; confirm "SESSION OK".
3. Move the session string into Railway `TELEGRAM_SESSION_STRING` via
   secure entry; delete any local `.session` file.
4. Verify with a dry-run against the test channel
   (`python3 -m bot.outreach --watch-test-channel --dry-run`), then one
   supervised live conversation before any batch runs on Telethon.

Session storage and rotation:

- The session string lives only in Railway variables. It is a
  password: never in chat, git, logs, or backups (the backup leak
  scan covers the git tier).
- Rotation: if a session is suspected exposed, or every 90 days
  **[ASSUMPTION]**: Telegram Settings -> Devices -> terminate the
  session, regenerate with `scripts/make_session.py`, update the
  Railway variable, re-verify with a dry-run. Old string dies the
  moment the device session is terminated.
- Account choice (David's decision, week 1): keep outreach on David's
  own account under strict caps (current model; risk: a limit on the
  account affects David personally) or move to a dedicated Savdo
  account (needs its own registration by David; cleaner blast radius,
  but a new account has lower trust limits and must ramp slower).
  Recommendation: stay on David's account for week 1 at runbook caps,
  decide after the first week of flood/opt-out data.

Flood-limit discipline (already in code, do not loosen in week 1):

- Max 3 new seller conversations per run, minimum 10 minutes between
  first messages, quiet hours 23:00-08:00 Tashkent, cap 30 first
  contacts per day.
- Any Telegram flood/limit error stops the whole run immediately
  (`FloodStop`); no retry that day; report to David.
- One conversation per seller; one follow-up after 24h silence; second
  silence closes silently.
- Human pace: typing indicator + 2-6s delay; humanized wording with
  engine-validated prices.
- Ramp rule: caps rise only after 3 consecutive clean days (no
  warnings, opt-out rate under threshold) and only with David's yes.
  The watcher stays read-only; it never messages sellers.

## 6. Metrics to watch

Reviewed daily by the parent, posted to the channel in the batch
update, sourced from the proof log and live APIs only.

| Area | Metric | Source | Healthy direction |
|---|---|---|---|
| Activation | waitlist stored; invites sent; invite -> first search rate; first search -> request rate | `/api/waitlist`, proof log, counters | rising counts, activation > 50% **[ASSUMPTION threshold]** |
| Deals | sellers contacted; reply rate; deals in budget; walk-aways; no-reply; avg savings (UZS); commission quoted (demo vs real, always labeled) | proof log | reply and deal rates stable or rising; savings real, not simulated |
| Seller health | opt-outs / contacted; refusals; angry or report signals; silence rate; suppression skips | proof log, suppression store | opt-outs low and falling; zero reports |
| Safety invariants | over-budget offers (must be 0); contact leaks before payment (must be 0); flood/limit warnings (must be 0) | invariant tests + proof log review | zero, always |
| Reliability | sources status (OLX/Telegram/Birbir); watcher polls and errors; agent run latency; site errors | `/api/sources`, `/api/watcher/status`, soak tooling | no silent degradation |
| Money (once live) | paid invoices; callback failures; refunds; disputes opened/resolved | payment ledger | callbacks reconcile 100% |

Week-1 checkpoint (Fri Dec 25): publish the table with real numbers,
including zeros. Simulated pipeline numbers stay in their labeled
section and never merge with live counts.

## 7. Kill criteria and rollback

Pause outreach immediately (kill switch on, dry-run restored) when
any of these fires:

- Any Telegram flood/limit/spam warning, on any account.
- Opt-out rate above 20% of contacted sellers in a batch
  **[ASSUMPTION threshold; tighten after week-1 data]** or any seller
  complaint that reaches David through another channel.
- Any over-budget offer, gated-contact leak, or message sent outside
  quiet-hours/spacing rules. These are code-invariant failures: stop,
  fix, add a regression test, re-run the invariant sweep before
  resuming.
- A seller reports the account, or OLX/Telegram blocks a source.
- Payment (once live): a callback mismatch, double-unlock, or ledger
  vs provider divergence. Pause paid unlocks; demo path stays labeled.
- Data incident: volume loss or a backup leak-scan failure. Restore
  per `docs/DATA-SAFETY.md`; do not improvise.

Rollback steps:

1. `SAVDO_OUTREACH_KILL=1` (or `STOP_OUTREACH` file); confirm the
   runner stops; set `SAVDO_OUTREACH_DRY_RUN=1`.
2. Post a short channel note: paused, why, what happens next. Honest
   zeros over silence.
3. If the cause is a deploy: redeploy the last known-good commit
   (parent owns deploys), re-run the live invariant sweep, warm demo
   caches.
4. If the cause is data: restore the volume snapshot (see
   `docs/DATA-SAFETY.md` production restore), verify counts against
   the backup manifest before lifting the kill switch.
5. Resume only with David's yes, at the previous caps or lower, with
   one supervised conversation first.

## Decisions for David (week 1)

1. Telethon: paste `TELEGRAM_API_HASH` + QR on Mon Dec 21 (recommended)
   or stay on supervised Telegram Web for week 1.
2. Outreach account: keep David's account at runbook caps, or register
   a dedicated Savdo account and ramp it slowly.
3. Click/Payme: which entity contracts with the providers, or park
   real payments until after week 1.
4. Invite batch 1 (5 buyers, Wed Dec 23) go/no-go after batch-1
   outreach review.
5. Cap changes: none in week 1 without his yes; week-2 caps decided at
   the Sun Dec 27 retro.

## Appendix: data safety

Backup/restore inventory, procedures, and the first pre-demo snapshot
(`data/backups/20261220T031835Z`, leak scan clean, restore tested
end-to-end) live in `docs/DATA-SAFETY.md`. Week-1 rule: masked backup
after every outreach day and before every deploy; Railway volume
snapshot before any volume operation.
