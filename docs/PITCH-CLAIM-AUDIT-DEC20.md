# Pitch claim audit, Dec 20, 2026

Source deck: `Savdo_AI_Final_Pitch.pptx` (13 slides, Russian, read-only,
never edited). Every claim below was checked against the live product
(https://savdo-ai-production.up.railway.app), the repo, and
`scripts/verify_numbers.py` on Dec 20, 2026. Verdicts:

- **BACKED**: true today, evidence named.
- **PARTIAL**: partly true today; presenter line given, use it.
- **NOT BACKED TODAY**: do not present as fact; presenter line given.

Summary: 22 claims. BACKED 12, PARTIAL 8, NOT BACKED TODAY 2.

## Claim table

| # | Slide | Claim | Verdict | Evidence |
|---|-------|-------|---------|----------|
| 1 | 3.1, 4 | Structured request: buyer sets item, characteristics, hard budget | BACKED | Live request form and agent run accept model, year, mileage, storage, battery, repair, city, budget. `search/requests.py`, `agent_run.build_request`, live POST /api/agent/run Dec 20. |
| 2 | 3.3 | Characteristic filter: missing data is asked from the seller, mismatch exits before haggle | BACKED | `search/characteristics.py` verdicts (pass/missing/fails); clarification questions generated before any haggle; polite exit lines in `engine/seller_fsm.py`. Tests: test_agentic_e2e, test_deck_alignment. |
| 3 | 3.4 | Haggle in Uzbek and Russian, never above budget; inspection and documents stay with the buyer | BACKED | Budget cap enforced in `engine/haggle.py` (offers never exceed budget; asserted in tests, over_budget_offers=0). Buyer inspection line on every card (`card_sim_note`, haggle page next steps). |
| 4 | 5 | Result cards: Best option, Backup, No-deal with budget-gap explanation | BACKED | Live agent runs Dec 20 (about 06:40 +05) returned Best and Backup cards with agreed price, savings, commission; budget-gap card renders market floor and gap (`ui.budget_gap_html`). |
| 5 | 5 | Cobalt case: 125 mln down to 112 mln, saved 13 mln, commission 1.3 mln | BACKED (labeled simulation) | Reproduced through the real pipeline in `search/deck_demo.py` with a scripted seller floor of 112 mln; the deck itself labels it a demo simulation. Near-twin on a real listing verified live Dec 20: 124.5 mln to 112.0 mln, saved 12.4 mln, commission 1.245 mln (simulated haggle). |
| 6 | 5 | iPhone 13 case: 4.6 mln down to 3.48 mln, saved 1.12 mln, commission 112k | BACKED (labeled simulation) | Same pipeline, scripted floor 3,480,000; dry-run transcript `bot/transcript-iphone-13-dry-run.txt` ends at 3,476,800. Presenter must not call this a real iPhone 13 deal: real iPhone 13 listings in the pipeline were all 11 "missing data" cases, unconfirmed, not deals. |
| 7 | 5 | Funnel numbers 20 seen, 8 match, 4 confirmed, 2 agreed | BACKED as labeled illustration | The funnel feature is real (live runs stream seen, match, confirmed, agreed counts). The 20/8/4/2 figures are illustrative in the deck itself. Live example Dec 20: pipeline 100 analyzed, 89 matched, 79 simulated deals, 10 walk-aways, 11 unconfirmed. |
| 8 | 10 | Commission is 10% of savings, 0 if no savings | BACKED | `engine/money.py` commission math (10% of savings, rounded to 1,000 so'm, 0 when savings are 0), covered by test_money (25 tests). Every card shows the same rule. |
| 9 | 10 | Contact opens only after payment, so nobody takes the contact and skips the commission | BACKED | Cards gate the seller contact until the commission step completes (`render_card_html` contact_gated branch); demo payment reveals it. Slide 5 shows the contact openly: that is the unlocked state, say so if asked. |
| 10 | 6 | Market: OLX Uzbekistan 5.4M monthly users, 2.2M listings | BACKED | OLX Group press release, Aug 21, 2025 (olxgroup.com): 5.4M MAU, 2.2M listings. Exact match. |
| 11 | 6 | Telegram is used by more than 70% of the population | BACKED | U.S. ITA Uzbekistan eCommerce guide, Dec 15, 2025: Telegram used by over 70% of the population. |
| 12 | 6 | CarEdge: average savings over $1,000 and five hours saved (per its CEO) | BACKED as attributed claim | Fortune coverage quotes the CarEdge CEO figure; repeated by dealerweek.com and mraa.com. Keep the "(per its CEO)" attribution when presenting. |
| 13 | 12 | Team roles: David product, demo, pitch; Rustam seller flow, test listings; Shohjahon bot logic, language prompts | BACKED | Matches the README Team section exactly. |
| 14 | 2, 3, 13 | The bot sees a new post in seconds and writes first; 24/7 monitoring | PARTIAL | The watcher exists (`search/watcher.py` polls t.me/s/ previews every 30s; the /watch demo runs on fixtures), but no production daemon runs it today, and the Telethon seller session is still pending setup. Today first contact is supervised Telegram Web outreach from 09:00. Presenter line below. |
| 15 | 7 | Live demo: the agent writes to the seller within seconds | PARTIAL | A staged seller script and the /watch replay fallback exist (`docs/staged-seller-script.md`). Rule: never present staged as real; if a live seller is silent for 60 seconds, switch to the replay and say so. Presenter line below. |
| 16 | 10 | Payment through Click and Payme | PARTIAL | Today payment is a labeled demo simulation (`engine/money.py` DEMO_NOTICE; no real Click/Payme integration in the repo). The flow, invoice, receipt, and contact unlock are real; money movement is not. Presenter line below. |
| 17 | 3 | "OLX later" (OLX as a future source) | PARTIAL (deck understates) | OLX is already the live primary source (pipeline ran on live OLX Dec 20). Birbir currently returns 403 and the product shows that honestly instead of hiding it. Presenter line below. |
| 18 | 11 | Rent is a future category | PARTIAL (deck understates) | Rent already works: the agent routes rent requests (rooms, district, shared-room rules) and test_deck_alignment covers rent cases. Presenter line below. |
| 19 | 2, 6, 9 | Problem and competition claims (buyers overpay, sellers ignore weak offers, no direct local competitor does this) | PARTIAL | Team-sourced qualitative claims; the deck labels them as team observations. No external study backs the numbers. Presenter line below. |
| 20 | (absent) | 100-listing pipeline proof: 79 deals, $41,431 simulated savings, 30-seller queue; test count | PARTIAL (not in deck) | Numbers verified by `scripts/verify_numbers.py` (PASS, 0 failures): analyzed 100, deals 79, walk-aways 10, unconfirmed 11, simulated savings 530,317,564 UZS ($41,431.06), queue 30. Simulated saving is exactly 10.00% of asking on all 79 deals (scripted floor assumption). Test count: 381 on branch ws35-i18n-pitch (proof.json regenerated Dec 20). The deck does not carry these; the presenter adds them verbally from docs/DEMO-SCRIPT-DEC20.md. |
| 21 | 11 | Real-estate purchase as a category | NOT BACKED TODAY | Roadmap only. Live categories are car, phone, rent. Do not present real-estate purchase as available. Presenter line below. |
| 22 | 6 | "1 in 4 residents buys online through Telegram" (attributed to Uzum) | NOT BACKED TODAY | No precise source found. The closest survey (RGCA, Feb 2024, via Afisha) puts Telegram at 14% as most-used shopping service, which does not support 1 in 4. Do not present this figure. Presenter line below. |

## Presenter lines for PARTIAL and NOT BACKED claims

- Monitoring (slides 2, 3, 13): "The watcher code polls Telegram channel
  previews every 30 seconds and you can see it on the /watch page.
  In production today, first contact runs supervised from Telegram Web
  while we finish the automated session setup. The engine that checks
  and haggles is the same either way."
- Live demo (slide 7): "This seller is staged so the demo cannot stall.
  The haggle logic, budget cap, and card math are the production code.
  Live outreach to real sellers started this morning; results go to our
  channel log."
- Click/Payme (slide 10): "Payment today is a labeled demo simulation:
  invoice, receipt, and contact unlock are real, money does not move
  yet. Click and Payme integration is the next step after the demo."
- OLX (slide 3): "The slide says OLX later; in fact OLX is already our
  live primary source. The 100-listing proof run today is live OLX data."
- Rent (slide 11): "Rent already works in the product: rooms, district,
  and shared-room rules are handled. The slide lists it as future; we
  shipped it early."
- Problem/competition (slides 2, 6, 9): "These are our own observations
  from selling and buying in this market, labeled as such. The numbers
  we stake the demo on are the recomputable ones: listings, deals,
  savings, tests."
- Pipeline proof (not in deck): "100 real listings analyzed, 79 simulated
  deals, $41,431 of simulated savings. Simulated means a scripted seller
  with a floor at 90% of asking, so savings land at exactly 10%: an
  assumption we state, not measured seller behavior. 381 automated tests
  pass; one script recomputes every number."
- Real-estate purchase (slide 11): "Real-estate purchase is roadmap.
  Today the agent buys cars, phones, and handles rent."
- "1 in 4 via Telegram" (slide 6): do not use the figure. If asked:
  "We could not verify that number to a primary source, so we dropped
  it. What is sourced: OLX reports 5.4M monthly users and 2.2M listings
  in Uzbekistan, and Telegram reaches over 70% of the population."

## Fixes made to back claims (Dec 20, branch ws35-i18n-pitch)

- Demo script iPhone expected numbers replaced with the verified live
  run (5.67 mln agreed, 630k saved, 63k commission), so presenter lines
  match the live product (docs/DEMO-SCRIPT-DEC20.md).
- Cobalt live near-twin added to the demo script (124.5 to 112.0 mln).
- Test counts in channel posts and the demo script updated to 381;
  proof.json regenerated. Parent must re-verify the count after merge
  (parallel workstreams add tests).
- Localization pass made the uz/ru surfaces match the deck's language
  claims (haggle in Uzbek and Russian is now visible in the UI chrome
  too, not only in seller messages). See tests/test_i18n_parity.py.
- No watcher daemon was wired up to "back" the monitoring claim: doing
  so today would risk unsupervised seller contact. The honest flag and
  presenter line above are the fix for this demo.

## Round 4 updates (Dec 20, about 08:30 +05)

Verdict changes after product work. Pptx still untouched.

- Claim 21 (real-estate purchase): NOT BACKED TODAY -> PARTIAL, "in
  build with waitlist". Live now: /realestate structured request page
  (city, district, rooms, area, floor, building, budget, must-haves)
  feeding the real waitlist with category=realestate and stored
  structured details; agent runs for apartment-purchase intent return
  an honest roadmap card (no fake search); homepage roadmap card and
  waitlist category option. Still not backed: agent search/haggle for
  apartments does not run today. Presenter line: "in build, waitlist
  live."
- Claim 22 ("1 in 4 via Telegram"): NOT BACKED TODAY -> CORRECTED.
  The figure stays unusable, but the presenter now has a sourced
  replacement line (RGCA Feb 2024: 14% most-used shopping service;
  OLX Group Aug 2025: 5.4M MAU, 2.2M listings; U.S. ITA Dec 2025:
  Telegram over 70% of population) in PRESENTER-CHEATSHEET and
  MENTOR-QA, and the same sourced stats render on /proof.
- Claim 14 (monitoring 24/7): PARTIAL, strengthened. A read-only
  watcher daemon now runs in production (60s polls of public channel
  previews, status on /watch and /api/watcher/status). It never
  messages sellers; first contact stays supervised. Still partial:
  automated first contact needs the Telethon session (David's
  api_hash paste + QR).
- Claim 15 (live demo writes within seconds): PARTIAL, strengthened.
  /proof now has a live-transcript slot fed by the outreach proof log
  (dry_run=false only, phones masked); it stays honestly empty until
  the first live reply. Still partial: no live reply exists yet.
- Claim 16 (Click/Payme): PARTIAL, strengthened. Card pay form now
  shows a payment-method selector: demo unlock active, Click and
  Payme disabled and labeled "integration next". Still partial: no
  real money movement.
- Claim 17 (OLX later): PARTIAL (deck understates), strengthened.
  Homepage sources-status strip and /api/sources state OLX live,
  Telegram live, Birbir degraded with the reason.
- Claim 18 (rent future): PARTIAL (deck understates), strengthened.
  Rent preset chip on the homepage console runs the live rent flow.
- Claim 19 (problem/competition): PARTIAL, strengthened. /proof
  market-numbers section carries the three sourced stats with source
  labels; team observations stay labeled as observations.
- Claim 20 (pipeline proof not in deck): PARTIAL, strengthened.
  Test count updated to 463 (proof.json regenerated, verify_numbers
  PASS); presenter adds numbers verbally as before.

Updated summary: BACKED 12, PARTIAL 9 (claims 14-21 minus none),
CORRECTED 1 (claim 22 figure replaced by sourced line). No claim is
presented as fact without evidence or an honest label.

## Round 6 judge-simulation updates (Dec 20)

Adversarial pass over the live site (see
your_files/savdo-judge-simulation-dec20.md). Verdict changes:

- Claim 9 (contact opens only after payment): BACKED, strengthened.
  The judge found the agreed card's "Open listing" link ungated,
  a one-click commission bypass. Agreed-card links are now gated
  with the contact in the card and the search grid; seller phones
  and usernames are redacted from titles and transcripts until
  payment. Presenter line unchanged.
- Claim 3 (haggle never above budget): BACKED, strengthened.
  The engine accepted the first sub-budget counter; it now
  counters below the seller price and accepts only a met offer,
  a stated final price, or a sub-max counter after the final
  offer. Deck numbers unchanged.
- Claim 2 (characteristic filter): BACKED, strengthened. An
  apartment post reached iPhone results and a $0 listing ranked
  within budget; brand terms are now strict, cross-category
  listings fail outright, and zero price is no price.
- Claim 20 (pipeline proof, test count): test count is 563 in
  proof.json after round 6 (was 463 in the round 4 note above;
  the demo video still shows 463 at recording). Coordinator
  re-runs the numbers lock across README, demo script, channel
  posts, and cheat sheet at merge.
- Site wording: the cases heading "Real savings" contradicted
  the simulated-savings labels under it; it now reads "Honest
  savings math" in all three languages. No claim verdict changes.
