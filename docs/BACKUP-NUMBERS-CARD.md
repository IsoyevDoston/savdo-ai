# Backup numbers card, Dec 20 demo

Use only if a live run fails mid-demo. For each failure: say the honest line, then show the
verified number instead. Every number here is verified (pipeline100 totals + live runs captured
Dec 20, 2026 morning). Simulations stay labeled simulation. Demo money stays labeled demo.
Printable wallet card: docs/backup-numbers-card.html (print, fold, keep in pocket).

## Failure 1: iPhone 15 run fails or hangs

Say: "That live run just stalled. I will not fake it: here is the same case from this morning's
captured run, labeled cached demo data."
Show: switch to `/?demo=offline`, click iPhone 15 Pro Max $500. Best **5,670,000** so'm,
saves **630,000**, fee **63,000**, seller asked 6,300,000. Negotiation = engine simulation on a
real listing. (Funnel from the captured run: 27 seen, 21 match, 19 confirmed, 1 agreed.)

## Failure 2: Cobalt run fails

Say: "Same switch for the car case: cached demo data, captured this morning."
Show: offline Cobalt chip. Best **112,045,572** so'm, saves **12,449,508**, fee **1,245,000**,
seller asked 124,495,080, budget 120 mln. (Funnel: 25 seen, 15 match, 1 confirmed, 1 agreed.
Simulation on a real listing.)

## Failure 3: iPhone 17 budget-gap run fails

Say: "The honest-answer case still works from cache: the budget cannot reach this phone yet."
Show: offline iPhone 17 chip. Floor **$899**, budget $500, gap **$399**. No deal, by design.

## Failure 4: live numbers differ from the sheet

Say: "Live listings move during the day, so I am reading the card on screen, not my notes.
The structure is the same: real listing, simulated negotiation, labeled, never above budget."
Show: the on-screen card only. Do not quote 5,670,000 / 112,045,572 against a different card.

## Failure 5: whole site unreachable

Say: "The site is not reachable from this network, so here is the offline proof page with the
same verified numbers."
Show: local `static/offline-fallback.html` tab (or /offline if the app answers). Numbers:
100 analyzed, 79 simulated deals, $41,431.06 simulated savings (530,317,564 so'm), 10 simulated
walk-aways, 94 of 100 with masked phone, 30-seller queue.

## Failure 6: proof page fails

Say: "The proof page is down, so here are its verified totals from the pipeline run."
Show: this card. 100 real OLX listings analyzed (89 matches, 11 missing data, 0 filter fails),
79 deals simulated, 10 walk-aways simulated, $41,431.06 simulated savings, total commission
53,035,000 so'm simulated. Source: data/pipeline100.json totals.

## Failure 7: video will not play

Say: "The video is a backup, not the demo. The live console above is the product."
Show: skip /demo, go straight to /proof and the channel. Video facts if asked: 72 seconds (v3),
1280x720, at /demo. The video was recorded at 463 tests; the suite
is 569 now (proof.json), quote 569 for the suite.

## Failure 8: channel shows no live replies yet

Say: "Live outreach started at 09:00 with one message every 10 minutes and a 30 cap, so replies
arrive slowly by design. Zero replies at this hour is a real zero, and we post it as zero."
Show: the channel safety post (b). Never invent a reply, a deal, or a seller quote.

## Never say, even under pressure

- Never call simulated savings real money earned.
- Never read or show a full seller phone number (masked only).
- Never promise a seller will agree; Savdo walks away above budget.
- Never quote site counters (searches/haggles) as users or traction.
- Never claim full Telegram automation today: outreach runs via Telegram Web, supervised;
  the Telethon session still needs David's one secure setup step.

## Wallet summary (same content as docs/backup-numbers-card.html)

| Case | Say this number | Label |
|---|---|---|
| iPhone 15 Pro Max $500 | Best 5,670,000 · saves 630,000 · fee 63,000 | simulation on real listing |
| Cobalt 120 mln | Best 112,045,572 · saves 12,449,508 · fee 1,245,000 | simulation on real listing |
| iPhone 17 $500 | floor $899 · gap $399 · no deal | honest budget gap |
| Proof | 100 analyzed · 79 deals · $41,431.06 saved | all simulated |
| Model | 10% of savings, only on success, else 0 | demo payments, no real money |
| Safety | 1 msg / 10 min · max 30/day · stop on warning | live outreach |
| Fallback | /?demo=offline, then static/offline-fallback.html | cached demo data |
