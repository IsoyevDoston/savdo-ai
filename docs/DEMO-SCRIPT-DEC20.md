# Savdo AI demo script, Sun Dec 20, 2026, 18:00 +05

Presenter: David. Main flow: 2 minutes. Then Q&A.
Site: https://savdo-ai-production.up.railway.app
Channel: https://t.me/savdo_ai_test

## Numbers to say (exact)

Say these, with the word "simulated" attached every time:

- 100 real OLX listings analyzed (89 matches, 11 missing data, 0 filter fails)
- 79 deals simulated, 10 walk-aways simulated
- $41,431 simulated savings (about 530 mln so'm)
- 30 sellers in today's outreach queue, 94 of 100 listings had a reachable masked phone
- Money: free for buyers (search, checks and haggling cost 0 so'm; seller contact and listing link open immediately). Revenue comes from partners: finance partners pay for leads when a buyer chooses installments or an auto loan; stores pay for labeled Partner · Ad placements shown separately after buyer results, never affecting ranking. Pilot targets we will approach: Alif, Uzum Nasiya, TBC, Ishonch, Texnomart (not signed partners). No CPL/CPA rate is agreed; rates are set at pilot.

Live numbers only after outreach. Fill these in at 16:30 from the channel log and say them as LIVE:

- Sellers contacted today: {live_contacted}
- Replies: {live_replies}
- Live deals in budget: {live_deals}
- Best live result: {live_best}

Never say:

- Never call simulated savings real money earned. It is a simulation on real listings, labeled on every card.
- Never quote the site counters (searches, haggles) as users or traction. They count real site events only and reset on redeploy.
- Never show or read a full seller phone number. Masked only, like +998 ** *** ** 00.
- Never promise a seller will agree. Savdo walks away above budget, by design.
- Never present pilot targets (Alif, Uzum Nasiya, TBC, Ishonch, Texnomart) as signed partners, and never quote a CPL/CPA rate; rates are set at pilot.

## Pre-demo checklist (16:30 final check)

- [ ] Warm the live cache: `python3 scripts/warm_cache.py --url https://savdo-ai-production.up.railway.app`
- [ ] Open tabs in this order: home `/`, `/demo`, `/proof`, t.me/savdo_ai_test
- [ ] Play the /demo video for 5 seconds, check picture and sound, then pause at the start
- [ ] Run the iPhone agent example once so the console path is warm, read the best card numbers out loud once
- [ ] Confirm /proof shows the band: 100 real listings analyzed, 79 deals simulated, $41,431 simulated savings
- [ ] Counters note: counters reset on redeploy, so no redeploy after testers start using the site. At 05:36 today they read searches 5, haggles 0. They will move during the day. That is fine, do not quote them.
- [ ] Fill the LIVE numbers above from the channel posts (contacted, replies, deals)
- [ ] Fallback ready: /demo-video.mp4 direct link and the local file static/demo-video.mp4 openable offline
- [ ] Phone charged, notifications off, water nearby

Verified at 05:36 +05 today (v2), superseded by v3: static/demo-video.mp4 is now 72 seconds, 1280x720, h264 + aac, 7,261,962 bytes (ffprobe, round 5). Live /demo returned 200, /demo-video.mp4 returned 200 with the same byte size, /proof returned 200 with the 100 / 79 / $41,431 simulated band.

## The 2-minute flow

### 0:00-0:15 Hook (home page, Agent Console visible)

"You tell Savdo what to buy and your budget. It finds real listings, checks the condition, asks the seller what the listing does not say, and haggles for you. One hard rule: it never offers above your budget."

### 0:15-0:50 iPhone case (click the iPhone 15 Pro Max $500 example)

Narrate the streaming stages as they appear: Understanding, Searching, Filtering, Asking sellers, Haggling, Best card.

Point at the best card and read its numbers off the screen. Expected shape (verified live Dec 20, 2026, about 06:40 +05): a real listing at 6.3 mln so'm, simulated agreement at 5.67 mln so'm inside the 6.4 mln budget, saved 630 ming so'm in this simulation. Backup card: 6.9 mln down to 6.21 mln, saved 690 ming in this simulation. All haggles are simulated on real listings; say so. If the numbers differ, read the screen, not this script.

Say: "Free for the buyer: this search, the checks and the haggling cost 0 so'm, and the seller contact and listing link open immediately."

Say the market anchor line: "Above the results is the market price anchor: the median and typical range from this search's listings, for orientation only, not a valuation."

Say the honest line: "The listing is real. This negotiation is a simulation through the real engine, and the card says so."

### 0:50-1:20 Cobalt case (click the Cobalt 120 mln example, or open the Cobalt proof card)

"This is where the filter earns its keep. Year, mileage, gearbox, paint. If the listing does not say, Savdo asks first: Probegi qancha, kraska bormi? A painted or over-mileage car exits before any haggling."

Numbers, read off the card on screen. Proof card: Cobalt 2022 listed at 113 mln so'm, simulated agreement 101.7 mln so'm, saved 11.3 mln so'm. Deck case on the home page: 125 mln down to 112 mln, saved 13 mln in this simulation. Also verified live Dec 20 (agent run, about 06:40 +05): a real Cobalt listing at 124.5 mln so'm simulated to 112.0 mln, saving 12.4 mln in this simulation. All are labeled simulations through the same pipeline.

Say the partner line: "Below the buyer results, separately, are labeled Partner · Ad placements. They never affect the ranking, and clicks are tracked via /go. If the buyer chooses installments or an auto loan, that lead is what finance partners pay for."

### 1:20-1:40 Budget-gap case (click the iPhone 17 Pro Max $500 example)

"Sometimes the honest answer is: your budget cannot reach this yet. Savdo shows the market floor, the gap, and the nearest real alternatives with a haggle target. It does not fake a deal."

Optional 5-second line: "Searches and haggles earn Savdo Coins. Early access is +50. Coins are a demo loyalty layer, not money."

### 1:40-1:55 Proof page (/proof)

"Everything is checkable. 100 real listings analyzed, 79 deals simulated, $41,431 simulated savings. Every card links to the real OLX listing and opens the negotiation transcript, and seller contact opens immediately. Phones stay masked on public surfaces."

### 1:55-2:00 Channel and close

"Today at 09:00 we started writing to real sellers, slowly: one message every 10 minutes, max 30, stop on any warning. Live updates are in t.me/savdo_ai_test, labeled LIVE, separate from simulations. Free for buyers; Savdo earns from partner leads and labeled placements. Try it now: tell Savdo what to buy."

## Fallback if a source is slow

1. Keep narrating the stages for up to about 20 seconds. The warmed cache makes the three demo queries return fast; a slow first source is normal. Rehearsal note (measured Dec 20): a full run lands in about 4-4.5s and the filtering/asking/haggling steps appear in one batch at the end, so narrate through the search seconds instead of waiting for each stage.
2. If a run stalls or sources are down, switch to the offline tab `/?demo=offline` and re-click the same chip. It replays the 3 demo cases captured from live runs on Dec 20, labeled "cached demo data" on screen, and returns in under a second. Say the label out loud.
3. If a run stalls, switch to /proof. It is precomputed from the pipeline run and renders instantly. Walk the iPhone and Cobalt cards there.
4. If the network itself is the problem, open the local `static/offline-fallback.html` (same page at /offline when the app answers): proof numbers and the 3 cases, no network needed. Or play the 66-second video on /demo (or the local static/demo-video.mp4) and narrate over it.
5. Never restart or redeploy mid-demo. Counters and caches reset on redeploy.

Presenter one-pager with measured timings: docs/PRESENTER-CHEATSHEET-DEC20.md.
If a run fails mid-demo, exact lines + verified numbers: docs/BACKUP-NUMBERS-CARD.md.

## Honest edge cases to say out loud if asked

- Battery minimums: "iPhone 15 Pro Max, batareya 90" parses the 90% floor even without a % sign. Listings that do not state battery go to clarification and stay unconfirmed; Savdo does not invent a battery number to force a deal.
- Rent: shared/roommate listings fail a normal flat request; per-day rentals (kunlik/sutka) fail a monthly budget. They only pass when the buyer explicitly asks for shared or daily.
- Strict filters can honestly find no deal (for example some Nexia/Spark budgets). Then the budget-gap panel shows the market floor and the gap instead of a fake agreement.

## Q&A answers

**How do you make money?**
"Savdo is free for buyers: search, checks and haggling cost 0 so'm, and the seller contact and listing link open immediately. Revenue comes from partners. Finance partners pay for leads when a buyer chooses installments or an auto loan. Stores pay for labeled Partner · Ad placements shown separately after buyer results, never affecting ranking. Alif, Uzum Nasiya, TBC, Ishonch and Texnomart are pilot targets we will approach, not signed partners. No CPL/CPA rate is agreed; rates are set at pilot."

**Is this spam? How is it safe for sellers?**
"Outreach is approval-gated and slow by design: one first message every 10 minutes, maximum 30 sellers today, at most 3 new conversations per run, quiet hours 23:00 to 08:00 Tashkent, one conversation per seller. Any Telegram limit warning stops the whole run immediately."

**Did sellers agree to this? What if they say no?**
"Sellers posted these listings publicly to sell. The first message is a normal buyer inquiry in their language, clarification first. If a seller says no or asks to stop, Savdo apologizes once, stops, and marks them do-not-contact. If a seller asks if it is a bot, we answer honestly: Savdo helps a buyer, and a human reviews every deal before meeting or payment."

**Is the haggling real or a simulation?**
"Both, labeled separately. The listings are real OLX listings. The proof page negotiations are engine simulations with a scripted seller floor, labeled simulation on every card. Live seller conversations started today at 09:00 and are posted to the channel labeled LIVE. We never mix the two numbers."

**Telethon or Telegram Web, which is it really?**
"Honest answer: today outreach runs through Telegram Web on David's account, supervised, because that transport is live. The Telethon automation is built and dry-run tested; its session login needs one secure setup step from David, so today we do not claim full automation. The haggle engine and safety limits are the same code either way."

**What if the seller lies about condition?**
"Savdo asks for the missing characteristics before haggling and filters answers against the request. Inspection, documents, meeting and payment always hand off to the human buyer. Savdo never pays and never meets; it negotiates and pings the buyer at the agreed price."

**What about phone privacy?**
"Full numbers never appear in reports or posts. Public surfaces carry a masked form; the buyer gets the seller contact and listing link immediately, with no payment step. The working numbers live in one local, gitignored file on the operator machine."

**Why will partners pay, and why is it free for buyers?**
"Buyers pay 0 so'm because Savdo does the legwork they would otherwise spend hours on, and free search brings the volume partners value. Finance partners pay only for a buyer who chooses installments or an auto loan, and stores pay only for clearly labeled placements after the buyer results. Ranking stays buyer-first and unaffected by ads."

## After the demo

- Post the demo outcome to t.me/savdo_ai_test (use the batch summary template in data/channel_posts.md)
- 19:30 check: how the demo went, live counters, any seller replies to continue
- No new outreach after 23:00. Quiet hours hold even on demo day.

## Round 2 additions (show if time allows)

- **Seller page** (/seller): what a seller sees when Savdo writes: why the agent writes, accept/counter/ask options, one-word STOP opt-out, safety (Savdo never asks prepayment, buyer pays seller directly). One sentence: "Sellers can stop us with one word, and the state machine honors it instantly."
- **Risk check on every card**: score + plain flags (too cheap vs floor, prepayment language, vague listing). High-risk listings can never become Best. "Why this is the best option" lines explain the pick.
- **Market price anchor**: median and typical range shown above results, from this search's listings, for orientation only, not a valuation. Credible pool only; bait prices excluded.
- **Money flow (lead-gen)**: free for buyers, 0 so'm, contact and listing link open immediately, no buyer payment step. Finance partners pay for leads when a buyer chooses installments or an auto loan; stores pay for labeled Partner · Ad placements after buyer results, clicks tracked via /go, ranking unaffected. Pilot targets: Alif, Uzum Nasiya, TBC, Ishonch, Texnomart (not signed). Rates set at pilot.
- **MCP now 7 tools**: search_listings, haggle_simulate, buyer_request_search, listing_condition, price_floor, risk_check, commission_quote. Live-tested against production.
- **Numbers**: 586 tests green (463 at video recording; suite grew Dec 20). Agent end-to-end p50 about 4s live. Mentor Q&A sheet: docs/MENTOR-QA-DEC20.md.
