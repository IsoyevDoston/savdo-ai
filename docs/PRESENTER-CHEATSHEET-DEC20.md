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
| 0:55-1:20 | Cobalt Best card (~4s) | "Seller asked 124,495,080. Best card **112,045,572**, saves **12,449,508**, fee 1,245,000. Labeled simulation on a real listing." |
| 1:20 | Click **iPhone 17 Pro Max · $500** chip | "Sometimes the honest answer is: your budget cannot reach this yet." |
| 1:25-1:40 | Budget-gap panel (~4s) | "Market floor **$899**, your budget $500, gap **$399**. Savdo shows the floor and the gap. It does not fake a deal." |
| 1:40 | Switch to **/proof** tab | "Everything is checkable: **100** real listings analyzed, **79** deals simulated, **$41,431** simulated savings. Every card links to the real listing. Phones masked; full numbers open only after payment." |
| 1:55 | Switch to **channel** tab | "Today at 09:00 we started writing to real sellers, slowly: one message every 10 minutes, max 30, stop on any warning. Live updates here, labeled LIVE, separate from simulations." |
| 2:00 | Close | "Commission is 10% of savings, only on success. No savings, zero. Try it now: tell Savdo what to buy." |

## Corrected market stat (say this, not slide 6's 1-in-4)

- "14% of online shoppers name Telegram their most-used shopping service (RGCA survey, Feb 2024). OLX reports 5.4M monthly users and 2.2M listings in Uzbekistan (OLX Group, Aug 2025), and Telegram reaches over 70% of the population (U.S. ITA eCommerce guide, Dec 2025)."
- Slide 6's "1 in 4 buys via Telegram" has no primary source; if asked: "We could not verify it, so we replaced it with the sourced 14%."
- Real estate (slide 11): "Apartment purchase is in build: the structured request and waitlist are live at /realestate; the agent buys cars and phones and handles rent today."
- Tests: 463 automated tests pass; one script recomputes every number.

## Numbers to say (exact, verified live Dec 20 morning)

- iPhone 15 Pro Max $500: Best **5,670,000** so'm, saves **630,000**, fee **63,000** (seller asked 6,300,000)
- Cobalt 120 mln: Best **112,045,572** so'm, saves **12,449,508**, fee **1,245,000** (seller asked 124,495,080)
- iPhone 17 $500: floor **$899**, gap **$399**, no deal (honest)
- Proof: **100** analyzed, **79** simulated deals, **$41,431** simulated savings. Always say "simulated".
- Commission: 10% of savings, only on success. No savings = 0. Demo payments move no real money.
- Never read a full phone number. Never quote site counters as traction.

## Rehearsal timings (measured Dec 20, live site, warm cache)

| Step | Measured | Script budget | Risk |
|---|---|---|---|
| Home load | 0.46s | instant | none |
| iPhone 15 run (click to Best card) | 4.2s (steps land together at ~4s; narrate during search) | 35s slot | none |
| Results fragment under console | 0.3s | n/a | none |
| Cobalt run | 4.1s | 30s slot | none |
| iPhone 17 run | 4.1s | 20s slot | none |
| /proof load | 0.60s | 15s slot | none |
| /demo load, video start (Range) | 0.52s / 0.24s | fallback only | none |

Total machine time is about 13s of the 120s. The demo is narration-bound, not load-bound.
One adjustment from rehearsal: filtering/asking/haggling steps appear in one batch at about
4s, so keep narrating through the search seconds instead of waiting for each stage to tick.
Cold (first) runs measured 4.5s / 4.3s / 3.5s, same shape. No step risks overrun.

## Fallback lines (say exactly this, then move)

- Run slow (>10s): "The live sources take a few seconds; while it searches, here is what the filter is checking." Keep talking. Do not re-click.
- Run errors or sources down: "The venue connection to the live sources just dropped, so I am switching to the cached demo data we captured this morning. Same real listings, same engine results, labeled." Switch to the `/?demo=offline` tab and re-click the same chip. Offline runs return in under a second.
- Whole site unreachable: "The site is not reachable from here, so here is the same proof on the offline page." Switch to the local `static/offline-fallback.html` tab. All numbers on it are the verified ones above.
- Numbers on screen differ from this sheet: read the screen, not the sheet. Say: "Live listings move; the numbers on the card are the current ones." Never force the sheet numbers onto a different card.
- A judge asks for a live seller reply: "Live outreach started at 09:00 today under strict limits; replies land in the channel labeled LIVE. I will not invent one here." Show the channel.

## Q&A pointers

- Money, spam safety, seller consent, real vs simulation, Telethon vs Telegram Web, lying sellers, phone privacy, why 10%: short answers in docs/DEMO-SCRIPT-DEC20.md (Q&A section) and docs/MENTOR-QA-DEC20.md. Open MENTOR-QA on the second screen.
- If asked something not covered: "Honest answer: we have not measured that yet. The proof page shows what we have measured." Then stop. Do not guess.
