# Presenter cheat sheet, Dec 20 demo 18:00 +05 (one page, keep in hand)

Full script: docs/DEMO-SCRIPT-DEC20.md · Q&A: docs/MENTOR-QA-DEC20.md · If a run fails: docs/BACKUP-NUMBERS-CARD.md
Site: savdo-ai-production.up.railway.app · Offline mode: savdo-ai-production.up.railway.app/?demo=offline · Channel: t.me/savdo_ai_test

## Before you start (16:30 check)

1. Warm cache: `python3 scripts/warm_cache.py --url https://savdo-ai-production.up.railway.app`
2. Tabs in order on the presenting device: `/` (home), `/?demo=offline` (backup tab, loaded, not just typed), `/proof`, `/demo`, t.me/savdo_ai_test
3. Save local file `static/offline-fallback.html` on the phone AND laptop; open it in a tab and prove it renders once with airplane mode ON (this is the only zero-network path; a never-loaded /offline URL needs network)
4. Phone hotspot ready: know the toggle, test one page load through it. Full demo needs about 125 KB without video (budget table below)
5. Phone charged, Do Not Disturb on, screen timeout long. Never redeploy mid-demo.

## Exact clicks, in order (2:00 total)

| Time | Click / screen | Say |
|---|---|---|
| 0:00-0:15 | Home, Agent Console visible. No click yet. | "You tell Savdo what to buy and your budget. It finds real listings, checks the condition, asks the seller what the listing does not say, and haggles. One hard rule: it never offers above your budget." |
| 0:15 | Click **iPhone 15 Pro Max · $500** example chip | Narrate stages as they appear: Understanding, Searching, Filtering, Asking sellers, Haggling, Best card. |
| 0:20-0:50 | Best card lands (~4-5s). Point at it. | "Seller asked 6,300,000. Savdo agreed **5,670,000**, saves **630,000** in this simulation. Free for the buyer: search, checks and haggling cost 0 so'm, and the seller contact and listing link open immediately. Above the results is the market price anchor: the median and typical range from this search's listings, for orientation only, not a valuation. The listing is real; this negotiation is a simulation through the real engine, and the card says so." |
| 0:50 | Scroll up, click **Cobalt · 120 mln** chip | "This is where the filter earns its keep: year, mileage, gearbox, paint. If the listing does not say, Savdo asks first. A painted or over-mileage car exits before any haggling." |
| 0:55-1:20 | Cobalt Best card (~4s) | "Seller asked 124,495,080. Best card **112,045,572**, saves **12,449,508** in this simulation. Labeled simulation on a real listing. Below the buyer results, separately, are labeled Partner · Ad placements; they never affect the ranking, and clicks are tracked via /go." |
| 1:20 | Click **iPhone 17 Pro Max · $500** chip | "Sometimes the honest answer is: your budget cannot reach this yet." |
| 1:25-1:40 | Budget-gap panel (~4s) | "Market floor **$899**, your budget $500, gap **$399**. Savdo shows the floor and the gap. It does not fake a deal." |
| 1:40 | Switch to **/proof** tab | "Everything is checkable: **100** real listings analyzed, **79** deals simulated, **$41,431** simulated savings. Every card links to the real listing, and seller contact opens immediately. Phones stay masked on public surfaces." |
| 1:55 | Switch to **channel** tab | "Today at 09:00 we started writing to real sellers, slowly: one message every 10 minutes, max 30, stop on any warning. Live updates here, labeled LIVE, separate from simulations." |
| 2:00 | Close | "Free for buyers. Savdo earns from partners: finance partners pay for leads when a buyer chooses installments or an auto loan, and stores pay for labeled placements. Try it now: tell Savdo what to buy." |

## Corrected market stat (say this, not slide 6's 1-in-4)

- "14% of online shoppers name Telegram their most-used shopping service (RGCA survey, Feb 2024). OLX reports 5.4M monthly users and 2.2M listings in Uzbekistan (OLX Group, Aug 2025), and Telegram reaches over 70% of the population (U.S. ITA eCommerce guide, Dec 2025)."
- Slide 6's "1 in 4 buys via Telegram" has no primary source; if asked: "We could not verify it, so we replaced it with the sourced 14%."
- Real estate (slide 11): "Apartment purchase is in build: the structured request and waitlist are live at /realestate; the agent buys cars and phones and handles rent today."
- Tests: read the count on /proof before the demo (588 automated tests green, proof.json; round 6 venue checks passed Dec 20); one script recomputes every number.

## Numbers to say (exact, verified live Dec 20 morning)

- iPhone 15 Pro Max $500: Best **5,670,000** so'm, saves **630,000** (seller asked 6,300,000)
- Cobalt 120 mln: Best **112,045,572** so'm, saves **12,449,508** (seller asked 124,495,080)
- Round-7 live re-check (10:05 +05, listings move, READ THE SCREEN): iPhone Best 5,217,808, saves 579,757 (27 seen, 4 agreed); Cobalt Best 112,045,572, saves 12,449,508 (back to the snapshot card; the 09:55 cheaper Cobalt sold or moved); iPhone 17 floor $899 gap $399 unchanged. Agent runs 3.4-3.8s each. Live numbers at 18:00 are whatever the screen shows, say those.
- iPhone 17 $500: floor **$899**, gap **$399**, no deal (honest)
- Proof: **100** analyzed, **79** simulated deals, **$41,431** simulated savings. Always say "simulated".
- Money: free for buyers (0 so'm for search, checks and haggling; seller contact and listing link open immediately). Revenue comes from partners: finance partners pay for leads when a buyer chooses installments or an auto loan; stores pay for labeled Partner · Ad placements shown separately after buyer results, never affecting ranking. Pilot targets we will approach: Alif, Uzum Nasiya, TBC, Ishonch, Texnomart (not signed partners). No CPL/CPA rate is agreed; rates are set at pilot.
- Never read a full phone number. Never quote site counters as traction.

## Rehearsal results, round 5 (Dec 20, 08:18-08:25 +05, production)

Three runs of the full flow. Run A fresh (first runs; agent runs always fetch live
sources, the 10-minute cache only covers /api/search), Run B warm (immediate repeat),
Run C slow-source (local mocked source: production cannot inject a slow source, so the
12s source deadline was exercised locally with a 20s source). Script: scripts/rehearsal_r5.py.

| Step | A fresh | B warm | Numbers (identical A and B) |
|---|---|---|---|
| Home load | 0.45s | 0.60s | n/a |
| iPhone 15 run (click to Best card, wall) | 4.84s (card step 3.87s) | 5.14s (card step 3.40s) | Best 5,670,000, saves 630,000; backup 5,821,976 / 646,886 |
| Cobalt run | 5.08s (3.80s) | 5.15s (3.71s) | Best 112,045,572, saves 12,449,508 |
| iPhone 17 run | 5.33s (3.63s) | 5.12s (3.63s) | floor $899, gap $399, no deal |
| Rent preset (not in the 2-min flow) | 4.41s | 5.07s | no agreed deal either run (see variance) |
| Results fragment | 0.53-0.70s | same | n/a |
| /proof load | 0.68s | 0.82s | 100 / 79 / $41,431 on screen |
| /demo + video Range start | 0.68s / 206 in 0.36s | 0.65s / 0.53s | fallback only |
| /api/search (3 demo queries) | cached, age ~170s; cache-bust probe 3.79s uncached | cached, age ~210s | 12 results each |

Run C, slow source (local, mocked): one source sleeping 20s against the 12s deadline
finished in 12.04s with an honest "OLX source slow, continuing" step and the correct
Best (5,670,000 / 630,000) from the remaining sources. All three sources slow:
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

Venue contingency, round 6 (verified live Dec 20, about 09:35 +05): `/offline` returns 200
with all 3 cases, proof totals, video and channel links; live iPhone 15 run 4.72s wall with
Best 5,670,000 / 630,000; offline Cobalt run 1.13s with Best 112,045,572 /
12,449,508. Slow-source simulation at production deadlines: one source sleeping
20s finished in 12.01s with the honest "OLX source slow, continuing" step; all three slow
finished in 12.00s with zero cards and no fake deal. A stalled run now shows an "Open cached
demo data" link in its error box, and the offline banner carries the proof totals plus
Proof / Demo (72s video) / Live channel links. Cobalt savings on this sheet corrected to
12,449,508 (124,495,080 minus 112,045,572); older copies saying 12,449,510 are wrong by 2.

## 30-second recovery scripts (exact words, exact taps)

Rule for all six: say the line first, tap second, never apologize twice, never re-click a running agent. Normal run: Best card in about 5s. A hung source costs at most about 12-15s (12s source deadline, parallel), the run finishes on its own; the run deadline is 45s and the watchdog errors at 90s, so nothing hangs forever.

### 1. Site won't load (blank page or spinner past 10s)
- Say: "The venue network is not reaching the site. Give me ten seconds, I am switching to the backup I prepared for exactly this."
- Tap: (1) switch to the pre-loaded `/?demo=offline` tab; (2) still blank after 10s: turn phone hotspot ON and reload that tab (32 KB, loads on weak signal); (3) no signal at all: open the local `offline-fallback.html` tab and present its 3 case cards plus proof table.
- Back: "Same real listings, same verified numbers, captured this morning and labeled." Continue at the proof numbers.

### 2. Agent run stalls (no Best card by 15s)
- Say at 10s, keep narrating: "The live sources take a few seconds; while it searches, here is what the filter is checking: storage, battery, paint, mileage."
- Tap: hands off until 20s. At 20s with no card: tap "Open cached demo data" in the error box (or switch to the `/?demo=offline` tab), tap the same chip once. The offline card lands in about 1s.
- Say: "That live run stalled, so I switched to this morning's captured run. Same listing, same engine result, labeled cached."
- Back: read the Best numbers off the screen, continue the flow. Do not restart the demo.

### 3. Live numbers differ from this sheet
- Say: "Live listings move during the day, so I am reading the card on screen, not my notes. The structure is identical: real listing, simulated negotiation, labeled, never above budget."
- Tap: none. Point at the on-screen Best and saves. Funnel counts may wobble by 1-2; read the screen counts. Never say 5,670,000 against a different card.
- Back: continue. The proof totals (100 / 79 / $41,431) do not move during the day.

### 4. Seller reply absent (channel shows no LIVE reply yet)
- Say: "Live outreach started at 09:00 today: one first message every 10 minutes, max 30 sellers, stop on any warning. Replies arrive slowly by design. Zero replies at this hour is a real zero, and we post it as zero."
- Tap: switch to the channel tab, show the safety post and the latest LIVE-labeled post (or its absence). Never open personal chats on stage.
- Back: "The simulations prove the engine; the channel proves the live side, labeled separately."

### 5. Projector or wifi dies mid-demo
- Say: "The screen just dropped. The demo is on my phone, give me ten seconds." While tapping, recap the last number shown out loud.
- Tap: (1) mirror the phone to the projector if the cable is ready, else hold the phone up; (2) hotspot ON, reload the `/?demo=offline` tab; (3) no signal: local `offline-fallback.html` tab.
- Back: "We were at the Cobalt card: 112,045,572, saves 12,449,508." Resume from the last completed step, do not restart from zero.

### 6. Judge asks for live seller proof ("show me a real seller agreeing")
- Say: "I will not invent one. Here is what is real today: the listings are real and link to OLX; the negotiations on the proof page are engine simulations, labeled on every card; live outreach started at 09:00 under strict limits and its results post in the channel labeled LIVE."
- Tap: `/proof` tab, tap "Open the real listing" on one card (live OLX page), then the channel tab for LIVE posts.
- Back: "When a live seller agrees, it posts there with the phone masked. That separation is the honesty design."

## Hotspot budget (measured live Dec 20, gzip wire bytes)

| Load | Bytes |
|---|---|
| `/` home | 32,406 |
| `/?demo=offline` | 32,517 |
| `/proof` | 26,509 |
| `/demo` page (without video) | 26,204 |
| `/offline` fallback page | 2,394 |
| One agent run (polls + results) | about 10,000-21,000 |
| Full 2-min demo (home + 3 runs + proof) | about 125,000 total |
| Demo video file (only if played) | 7,261,962 (Range streaming verified, starts at once; needs about 800 kbps sustained) |

On a weak hotspot: run the live console and proof, skip the video. The video is a backup, not the demo.

## Q&A pointers

- Money, spam safety, seller consent, real vs simulation, Telethon vs Telegram Web, lying sellers, phone privacy, why free for buyers and why partners pay: short answers in docs/DEMO-SCRIPT-DEC20.md (Q&A section) and docs/MENTOR-QA-DEC20.md. Open MENTOR-QA on the second screen.
- If asked something not covered: "Honest answer: we have not measured that yet. The proof page shows what we have measured." Then stop. Do not guess.
