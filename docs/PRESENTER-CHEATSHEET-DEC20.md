# Presenter cheat sheet, Dec 20 demo 18:00 +05 (one page, keep in hand)

Full script: docs/DEMO-SCRIPT-DEC20.md · Q&A: docs/MENTOR-QA-DEC20.md · If a run fails: docs/BACKUP-NUMBERS-CARD.md
Site: savdo-ai-production.up.railway.app · Offline mode: savdo-ai-production.up.railway.app/?demo=offline · Channel: t.me/savdo_ai_test

## Before you start (16:30 check)

1. Warm cache: `python3 scripts/warm_cache.py --url https://savdo-ai-production.up.railway.app`
2. Tabs in order: `/` (home), `/?demo=offline` (backup tab), `/proof`, `/demo`, t.me/savdo_ai_test
3. Also open local file `static/offline-fallback.html` in a tab (works with no network at all)
4. Phone charged, notifications off. Never redeploy mid-demo.

## Exact clicks, in order (2:00 total)

| Time | Click / screen | Say |
|---|---|---|
| 0:00-0:15 | Home, Agent Console visible. No click yet. | "You tell Savdo what to buy and your budget. It finds real listings, checks the condition, asks the seller what the listing does not say, and haggles. One hard rule: it never offers above your budget." |
| 0:15 | Click **iPhone 15 Pro Max · $500** example chip | Narrate stages as they appear: Understanding, Searching, Filtering, Asking sellers, Haggling, Best card. |
| 0:20-0:50 | Best card lands (~4-5s). Point at it. | "Seller asked 6,300,000. Savdo agreed **5,670,000**, saves **630,000**, fee **63,000**, only on success. Contact opens after payment. The listing is real; this negotiation is a simulation through the real engine, and the card says so." |
| 0:50 | Scroll up, click **Cobalt · 120 mln** chip | "This is where the filter earns its keep: year, mileage, gearbox, paint. If the listing does not say, Savdo asks first. A painted or over-mileage car exits before any haggling." |
| 0:55-1:20 | Cobalt Best card (~4s) | "Seller asked 124,495,080. Best card **112,045,572**, saves **12,449,510**, fee 1,245,000. Labeled simulation on a real listing." |
| 1:20 | Click **iPhone 17 Pro Max · $500** chip | "Sometimes the honest answer is: your budget cannot reach this yet." |
| 1:25-1:40 | Budget-gap panel (~4s) | "Market floor **$899**, your budget $500, gap **$399**. Savdo shows the floor and the gap. It does not fake a deal." |
| 1:40 | Switch to **/proof** tab | "Everything is checkable: **100** real listings analyzed, **79** deals simulated, **$41,431** simulated savings. Every card links to the real listing. Phones masked; full numbers open only after payment." |
| 1:55 | Switch to **channel** tab | "Today at 09:00 we started writing to real sellers, slowly: one message every 10 minutes, max 30, stop on any warning. Live updates here, labeled LIVE, separate from simulations." |
| 2:00 | Close | "Commission is 10% of savings, only on success. No savings, zero. Try it now: tell Savdo what to buy." |

## Corrected market stat (say this, not slide 6's 1-in-4)

- "14% of online shoppers name Telegram their most-used shopping service (RGCA survey, Feb 2024). OLX reports 5.4M monthly users and 2.2M listings in Uzbekistan (OLX Group, Aug 2025), and Telegram reaches over 70% of the population (U.S. ITA eCommerce guide, Dec 2025)."
- Slide 6's "1 in 4 buys via Telegram" has no primary source; if asked: "We could not verify it, so we replaced it with the sourced 14%."
- Real estate (slide 11): "Apartment purchase is in build: the structured request and waitlist are live at /realestate; the agent buys cars and phones and handles rent today."
- Tests: read the count on /proof before the demo (536 automated tests green, proof.json; round 6 venue checks passed Dec 20); one script recomputes every number.

## Numbers to say (exact, verified live Dec 20 morning)

- iPhone 15 Pro Max $500: Best **5,670,000** so'm, saves **630,000**, fee **63,000** (seller asked 6,300,000)
- Cobalt 120 mln: Best **112,045,572** so'm, saves **12,449,508**, fee **1,245,000** (seller asked 124,495,080)
- iPhone 17 $500: floor **$899**, gap **$399**, no deal (honest)
- Proof: **100** analyzed, **79** simulated deals, **$41,431** simulated savings. Always say "simulated".
- Commission: 10% of savings, only on success. No savings = 0. Demo payments move no real money.
- Never read a full phone number. Never quote site counters as traction.

## Rehearsal results, round 5 (Dec 20, 08:18-08:25 +05, production)

Three runs of the full flow. Run A fresh (first runs; agent runs always fetch live
sources, the 10-minute cache only covers /api/search), Run B warm (immediate repeat),
Run C slow-source (local mocked source: production cannot inject a slow source, so the
12s source deadline was exercised locally with a 20s source). Script: scripts/rehearsal_r5.py.

| Step | A fresh | B warm | Numbers (identical A and B) |
|---|---|---|---|
| Home load | 0.45s | 0.60s | n/a |
| iPhone 15 run (click to Best card, wall) | 4.84s (card step 3.87s) | 5.14s (card step 3.40s) | Best 5,670,000, saves 630,000, fee 63,000; backup 5,821,976 / 646,886 / 65,000 |
| Cobalt run | 5.08s (3.80s) | 5.15s (3.71s) | Best 112,045,572, saves 12,449,510, fee 1,245,000 |
| iPhone 17 run | 5.33s (3.63s) | 5.12s (3.63s) | floor $899, gap $399, no deal |
| Rent preset (not in the 2-min flow) | 4.41s | 5.07s | no agreed deal either run (see variance) |
| Results fragment | 0.53-0.70s | same | n/a |
| /proof load | 0.68s | 0.82s | 100 / 79 / $41,431 on screen |
| /demo + video Range start | 0.68s / 206 in 0.36s | 0.65s / 0.53s | fallback only |
| /api/search (3 demo queries) | cached, age ~170s; cache-bust probe 3.79s uncached | cached, age ~210s | 12 results each |

Run C, slow source (local, mocked): one source sleeping 20s against the 12s deadline
finished in 12.04s with an honest "OLX source slow, continuing" step and the correct
Best (5,670,000 / 630,000 / 63,000) from the remaining sources. All three sources slow:
12.0s total after the round-5 parallel-fetch fix (36.0s before it), done with zero
cards and no fake deal. Run-deadline path (45s in production; forced to 0 locally):
partial-results step plus unconfirmed cards for matches not reached. On stage, a hung
source costs at most about 15s; keep narrating, the run finishes on its own.

Variance notes (what moved, what did not):

- Best numbers were identical across fresh, warm, and offline runs for all three demo
  presets. Zero over-budget offers and zero phone leaks in every run.
- Cobalt funnel text_match moved 16 to 17 between runs (live pool churn); the Best
  card did not change. Funnel counts may wobble by one; read them off the screen.
- Rent preset: no agreed deal in either live run (3 sellers confirmed, all haggle
  floors stayed above the $400 budget). Do not promise a rent Best on stage; the rent
  chip honestly shows the watching/no-deal state. The 2-minute flow does not use it.
- Offline fallback (`/?demo=offline`): 0.94-1.18s per preset, Best numbers identical
  to live; the iPhone backup card is absent offline (snapshot captured one agreed
  card), and rent has no snapshot (honest empty state). Safe fallback for the 3 cases.
- Telegram channel previews are the latency driver (about 3s of the ~3.8s server
  time; OLX answers in 0.6-0.8s). Steps still land in one batch at 3.4-3.9s: narrate
  through the search seconds.
- Round 5 determinism fixes (Best/ranking tiebreakers, order-independent dedupe,
  fixed-order parallel source merge) are regression-tested: the same listing pool in
  any source order now picks the same Best.

Watcher (round 5, after deploy): /watch shows a "New matching posts" section fed by
the read-only daemon (60s polls of the 3 public channels, watching the iPhone 15,
Cobalt, iPhone 17, and rent requests; each post alerts once, titles phone-masked).
If asked: "The watcher only watches. It never writes to sellers; first contact is
supervised." A "stale" note on /watch means no poll cycle finished recently; say so
honestly and move on.

Total machine time is about 16s of the 120s. The demo is narration-bound, not load-bound.
No step risks overrun.

## Fallback lines (say exactly this, then move)

- Run slow (>10s): "The live sources take a few seconds; while it searches, here is what the filter is checking." Keep talking. Do not re-click.
- Run errors or sources down: "The venue connection to the live sources just dropped, so I am switching to the cached demo data we captured this morning. Same real listings, same engine results, labeled." Switch to the `/?demo=offline` tab and re-click the same chip. Offline runs return in under a second.
- Whole site unreachable: "The site is not reachable from here, so here is the same proof on the offline page." Switch to the local `static/offline-fallback.html` tab. All numbers on it are the verified ones above.
- Numbers on screen differ from this sheet: read the screen, not the sheet. Say: "Live listings move; the numbers on the card are the current ones." Never force the sheet numbers onto a different card.
- A judge asks for a live seller reply: "Live outreach started at 09:00 today under strict limits; replies land in the channel labeled LIVE. I will not invent one here." Show the channel.

## Q&A pointers

- Money, spam safety, seller consent, real vs simulation, Telethon vs Telegram Web, lying sellers, phone privacy, why 10%: short answers in docs/DEMO-SCRIPT-DEC20.md (Q&A section) and docs/MENTOR-QA-DEC20.md. Open MENTOR-QA on the second screen.
- If asked something not covered: "Honest answer: we have not measured that yet. The proof page shows what we have measured." Then stop. Do not guess.
