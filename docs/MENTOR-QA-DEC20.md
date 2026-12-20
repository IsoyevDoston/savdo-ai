# Savdo AI mentor Q&A, Dec 20, 2026 demo (18:00 +05)

Ten hard questions, honest answers. Every number below is recomputed
from source data by `scripts/verify_numbers.py`. Simulations are
labeled simulation. Live outreach results are pending until today's
09:00 run produces them; fill live numbers from the channel log at
the 16:30 pre-demo check, never from this file.

## Q1. How do you make money if sellers refuse?

**20-second answer:** We earn only when a deal lands inside the
buyer's budget: 10% of the savings, and zero when there is no deal.
A refusal costs us almost nothing, because the engine and the
template wording run without paid calls, so a walk-away is a
near-zero-cost event. We make money on the portfolio: enough
categories where sellers do concede, and we stop spending effort
where they do not.

**Evidence:** In the pipeline run, all 10 simulated walk-aways are
one request, Chevrolet Spark at a 60 mln budget: 1 of 11 agreed, 10
walked away, commission 0 on every walk-away card
(data/pipeline100.json, totals.walk_aways=10). The budget was below
the market, and the engine walked away instead of overpaying. That
is the model working, not failing.

**If pushed:** The real question is the live close rate per
category. Today we start measuring it with 30 sellers. If a
category refuses at scale, we raise the recommended budget floor
for that category or drop it; the budget-gap helper already tells
the buyer when a budget cannot reach the market.

## Q2. Why won't OLX block you?

**20-second answer:** Honest answer: they could, and we plan for
it. Today we read OLX's public offers API at low rate with caching,
read-only, the same data any visitor sees. We are multi-source from
day one: OLX, Birbir, and Telegram market channels, so no single
source is a single point of failure. The durable answer is a
partnership or official API route, and buyer-side traffic that
sends OLX completed sales is a reason for them to say yes.

**Evidence:** Sources live in search/sources/olx.py (public offers
API), search/sources/birbir.py (defensive; currently answers bots
with 403 and degrades to empty instead of crashing), and
search/sources/telegram_channels.py (public t.me/s/ previews).
Losing one source degrades ranking, it does not stop the product.

**If pushed:** We do not scrape behind logins, we do not rotate
identities to evade limits, and we cache aggressively (the demo
cache warm-up is scripts/warm_cache.py). If OLX blocks us, we say
so publicly, lean on the other sources, and open the partnership
conversation with usage data in hand.

## Q3. What about Telegram spam and ban risk?

**20-second answer:** The limits are in code, not in a promise: one
first message every 10 minutes, at most 30 sellers today, at most 3
new conversations per run, quiet hours 23:00 to 08:00 Tashkent, one
conversation per seller. A seller who says no gets one polite
goodbye and a do-not-contact mark. Any Telegram limit warning stops
the whole run immediately. The risk is not zero, and we will not
claim it is; the design keeps us far below bulk-messaging behavior.

**Evidence:** bot/outreach.py config (quiet hours 23:00-08:00
Asia/Tashkent), docs/OUTREACH-RUNBOOK.md limits table,
data/outreach_queue.json (cap_today=30, spacing 600 seconds, 30
items). Outreach today runs supervised through Telegram Web on
David's account; the Telethon automation is built and dry-run
tested, and its session login still needs one secure setup step
from David, so we do not claim full automation today.

**If pushed:** If the account is warned, we stop for the day and
post the stop in the channel (the template is already written in
data/channel_posts.md). Long term, seller contact moves to
consent-based routes: sellers who opt in, and official channels
where they exist.

## Q4. What stops fake listings and scams?

**20-second answer:** Savdo filters before it haggles. It extracts
condition signals from the listing text (display or camera damage,
battery percent, opened or repaired, iCloud risk), flags prices
that look like bait, and asks the seller for missing
characteristics before any price talk. A failing answer exits the
listing. Inspection, documents, meeting, and payment always hand
off to the human buyer: Savdo never pays, never meets, and never
holds money.

**Evidence:** search/condition.py (damage and battery extraction),
search/characteristics.py (matches / missing data / fails), and the
pipeline run itself: 89 of 100 real listings matched their request,
11 had missing data, 0 failed outright (data/pipeline100.json).
The 11 missing-data listings are exactly the iPhone 13 request,
where battery and repair status were absent, so Savdo asked instead
of guessing.

**If pushed:** We cannot prove a seller is honest from text alone,
and we do not claim to. We reduce the buyer's exposure: verified
characteristics, a budget cap, a gated contact that opens only
after the commission step, and a human inspection before any money
moves.

## Q5. What are the unit economics at 10% of savings?

**20-second answer:** On the simulated run, the average deal saves
6,712,881 so'm, about $524, so the average commission is 671,329
so'm, about $52 per deal. Cars carry the model: $45 to $152 of
commission per car deal. Phones and rent are thin: $2.44 to $4.00
per deal. And here is the honest caveat: the simulation assumes
the seller concedes exactly 10% of the asking price, so these are
assumption economics until today's live outreach measures real
concessions.

**Evidence:** data/pipeline100.json recomputed by
scripts/verify_numbers.py: 79 simulated deals, total simulated
savings 530,317,564 UZS ($41,431.06 at 12,800 UZS/USD), total
simulated commission 53,035,000 UZS. Average saving per deal
6,712,881 UZS ($524.44), average commission 671,329 UZS ($52.45).
Simulated saving is exactly 10.00% of asking price on all 79 deals
(min 10.00%, max 10.00%), which means commission equals 1% of the
asking price in simulation. Per category, average commission:
Malibu $151.97, Cobalt $83.08, Nexia $65.89, Lacetti $62.30, Spark
$44.84, iPhone 15 Pro Max $4.00, Samsung Galaxy $2.56, 1-room rent
$2.44.

**If pushed:** At the blended simulated $52 per deal, 100 deals a
month is about $5,245 in gross commission before costs, labeled
simulated. If live concessions come in at 5% instead of 10, the
per-deal commission halves, and the answer is volume in cars plus
a possible minimum fee on small tickets. Today's 30-seller run is
the first real data point on the concession rate.

## Q6. Why would sellers talk to a bot?

**20-second answer:** Because the first message is not a pitch, it
is a buyer inquiry about their own listing, in their language,
asking a real question the listing does not answer: mileage, paint,
battery. Sellers posted these listings to sell, and a specific
question from a ready buyer is the message they want. If a seller
asks whether it is a bot, we answer honestly: Savdo helps a buyer,
and a human reviews every deal before meeting or payment.

**Evidence:** Every pipeline item carries a ready first message in
Uzbek and Russian that names the listing and asks to discuss price
(data/pipeline100.json, first_message_uz / first_message_ru), and
the humanizer in engine/humanizer.py writes in casual local style
while never altering numbers. Clarification comes before price
talk by design (engine/flow.py).

**If pushed:** Some sellers will refuse, and that is fine: refusal
is cheap for us and final for them. The 10 simulated Spark
walk-aways show the engine accepting no. What we will not do is
pretend to be a specific human person or keep messaging after a
no.

## Q7. What if Gemini or the LLM fails?

**20-second answer:** The product keeps working. The haggle engine
is pure Python and decides every price. Gemini only writes the
human wording, and every generated message is validated in code:
the exact engine offer must appear and no price above the buyer's
max may appear. If Gemini errors, times out, or fails validation,
the message falls back to a built-in template in the seller's
language. No key at all also means templates. The LLM can make us
sound better; it can never move a price.

**Evidence:** engine/gemini_writer.py returns the template on
no_api_key, api_error, and rejected wording (lines 296-318), and
engine/haggle.py clamps every offer to the buyer max before wording
is requested. tests/test_gemini_writer.py covers the guardrails
(16 tests in proof.json).

**If pushed:** The failure mode we designed against is a fluent
message that promises the wrong price. Validation rejects it and
the template goes out instead. Slower and plainer beats wrong.

## Q8. What is the legal status of negotiating as an agent?

**20-second answer:** Savdo acts on the buyer's instructions: the
buyer sets the item, the characteristics, and a hard maximum price,
and Savdo negotiates inside that mandate. The sale itself is
between buyer and seller: they meet, inspect, and pay each other
directly. Savdo never holds the purchase money. The commission is
for the negotiation service, and the seller contact opens after
that step. Honest limit: we are a hackathon build, not a law firm;
formal terms, consent flows, and entity setup are post-hackathon
work, and we will do them before charging real money at scale.

**Evidence:** The mandate is structural: 0 of 79 simulated deals
exceed the buyer budget (scripts/verify_numbers.py), delivery,
documents, meeting, and payment questions trigger a handoff to the
buyer instead of a bot answer (engine/haggle.py, bot/seller.py),
and the demo payment simulates Click/Payme with no real money
moving (README.md, deck pipeline section).

**If pushed:** Seller-side consent is handled by conduct: public
listings, one conversation, immediate stop on request, masked
phone numbers everywhere public, full numbers only in one local
gitignored file. If a regulator or a platform asks for more, the
consent-first roadmap in Q3 is the answer.

## Q9. What is your moat if OLX adds AI?

**20-second answer:** OLX serves sellers and advertising; its AI
would help listings sell faster at higher prices. Savdo serves the
buyer: a hard budget, a walk-away when the price is wrong, and
ranking across OLX, Birbir, and Telegram channels, not just one
marketplace. Our wedge is buyer-side trust, Uzbek and Russian
haggling norms, and cross-source search. The moat we build over
time is negotiation outcome data: what sellers in each category
and city actually accept. Today that moat is thin, and we say so;
speed and the buyer-side position are what we have now.

**Evidence:** The engine's budget discipline is the product: it
walked away from 10 of 11 Spark listings rather than exceed a
60 mln budget (data/pipeline100.json). A seller-side assistant
cannot credibly do that for a buyer. Cross-source ranking is live
in search/agent.py and search/rank.py.

**If pushed:** If OLX ships buyer AI, we become the independent
layer across all sources, including theirs, the way price
comparison outlives any single store. The asset that compounds is
the outcome dataset from live negotiations, which starts today.

## Q10. What did you actually validate, and what is simulated?

**20-second answer:** Validated on real data: 100 real OLX listings
fetched live, characteristic parsing on real listing text (89
matches, 11 missing data, 0 fails), 94 of 100 listings with a
reachable masked phone, an engine that never offers above budget,
and a live site backed by the test suite counted in proof.json.
Simulated, and labeled on
every card: all 79 deals, the $41,431 savings, the 10 walk-aways,
and the 11 unconfirmed. Live seller outreach starts at 09:00
today with a 30-seller queue; those results are pending, and the
channel posts them labeled LIVE, separate from simulations.

**Evidence:** data/pipeline100.json (generated 2026-12-20 05:23
+05, live OLX): analyzed 100, deals 79, walk_aways 10, unconfirmed
11, total simulated savings 530,317,564 UZS ($41,431.06),
queue_ready 30. The simulation's seller floor sits at 90% of
asking price on every deal, so simulated savings are exactly 10%
of asking: an assumption, stated here so nobody mistakes it for
measured seller behavior. proof.json records 563 tests, counted as
`^def test_` lines per file by scripts/gen_proof.py and recomputed
by scripts/verify_numbers.py (round 5 numbers lock, Dec 20). The
demo video was recorded at 463 tests; the suite grew the same day,
so quote 563 for the suite and 463 only as the video's recording
fact. Live numbers
(contacted, replies, deals) come from the channel log at the 16:30
check in docs/DEMO-SCRIPT-DEC20.md.

**If pushed:** The one number we refuse to quote is traction: site
counters count events, reset on redeploy, and are not users. What
we claim is narrower and checkable: real listings in, labeled
simulations out, live outreach running today, every figure
recomputable with one script.

## Pitch claim audit Dec 20

Full audit: docs/PITCH-CLAIM-AUDIT-DEC20.md. 22 claims checked against
the live product and repo on Dec 20, 2026; after the round 4
repairs the summary is 12 BACKED, 9 PARTIAL, 1 CORRECTED. The deck file was not edited. Flags and the exact
presenter lines:

- **Monitoring, "sees a post in seconds, writes first" (slides 2, 3, 13),
  PARTIAL.** A read-only watcher daemon runs in production, polling
  public channel previews every 60s (status on /watch and
  /api/watcher/status); it never messages sellers, and automated
  first contact still waits on the Telethon session. Say: "The
  watcher polls Telegram channel previews every minute in production
  and you can see its live status on the /watch page. First contact
  today runs supervised from Telegram Web while we finish the
  automated session setup. The engine that checks and haggles is the
  same either way."
- **Live demo writes to the seller in seconds (slide 7), PARTIAL.** The
  demo seller is staged; the haggle logic is production code. Say:
  "This seller is staged so the demo cannot stall. The haggle logic,
  budget cap, and card math are the production code. Live outreach to
  real sellers started this morning; results go to our channel log."
  If a live seller is silent for 60 seconds, switch to the replay and
  say so. Never present staged as real.
- **Click/Payme payment (slide 10), PARTIAL.** Today it is a labeled
  demo simulation: invoice, receipt, and contact unlock are real, money
  does not move. Say: "Payment today is a labeled demo simulation:
  invoice, receipt, and contact unlock are real, money does not move
  yet. Click and Payme integration is the next step after the demo."
- **"OLX later" (slide 3), PARTIAL, deck understates.** OLX is already
  the live primary source. Say: "The slide says OLX later; in fact OLX
  is already our live primary source. The 100-listing proof run today
  is live OLX data."
- **Rent as future (slide 11), PARTIAL, deck understates.** Rent works
  today. Say: "Rent already works in the product: rooms, district, and
  shared-room rules are handled. The slide lists it as future; we
  shipped it early."
- **Problem and competition claims (slides 2, 6, 9), PARTIAL.** Team
  observations, no external study. Say: "These are our own observations
  from selling and buying in this market, labeled as such. The numbers
  we stake the demo on are the recomputable ones: listings, deals,
  savings, tests."
- **Pipeline proof and test count (not in deck), PARTIAL.** Add verbally:
  "100 real listings analyzed, 79 simulated deals, $41,431 of simulated
  savings. Simulated means a scripted seller with a floor at 90% of
  asking, so savings land at exactly 10%: an assumption we state, not
  measured seller behavior. 563 automated tests pass; one script
  recomputes every number."
- **Real-estate purchase (slide 11), IN BUILD WITH WAITLIST (round 4).**
  The structured apartment-purchase request is live at /realestate and
  feeds a real waitlist; agent search and haggle for real estate are in
  build, no apartment search runs today. Say: "Real-estate purchase is
  in build: the structured request and waitlist are live, the agent
  buys cars and phones and handles rent today."
- **"1 in 4 buys online through Telegram" (slide 6), CORRECTED (round 4).**
  Do not use the 1-in-4 figure; no primary source supports it. Use the
  corrected sourced line instead: "14% of online shoppers name Telegram
  their most-used shopping service (RGCA survey, Feb 2024). OLX reports
  5.4M monthly users and 2.2M listings in Uzbekistan (OLX Group, Aug
  2025), and Telegram reaches over 70% of the population (U.S. ITA
  eCommerce guide, Dec 2025)." If asked about 1-in-4: "We could not
  verify that number to a primary source, so we replaced it with the
  sourced 14%."
- **Case cards (slide 5), BACKED as labeled simulations.** Cobalt
  125 to 112 and iPhone 13 4.6 to 3.48 run through the real pipeline
  with scripted seller floors. Do not call the iPhone 13 case a real
  deal: real iPhone 13 listings were unconfirmed (missing data), not
  deals. Live near-twin verified Dec 20: Cobalt 124.5 to 112.0 mln,
  saved 12.4 mln, commission 1.245 mln, simulated on a real listing.

## Judge simulation round 6 (Dec 20, adversarial pass over the live site)

Five more hard questions from a skeptical-judge simulation that
attacked the live agent console (empty, emoji, script, injection,
negative and decimal-comma budgets, contradictory must-haves,
category mismatches). Every hole found was fixed the same day;
regressions live in tests/test_judge_r6.py.

## Q11. Your card shows an "Open listing" link before payment. Why would anyone pay the commission?

**20-second answer:** They would not have, and we closed that.
On an agreed deal the listing link is now gated together with the
seller contact: the card and the search grid show "Listing link
opens after payment" until the commission step completes. Search
results for listings without a deal stay open, because discovery
is free; the negotiated deal, its link, and the contact are the
paid product.

**Evidence:** ResultCard.to_dict sets url to None with
url_gated=true for unpaid agreed cards, agent_run redacts the
same listing's link in the search grid, and demo_pay reveals both
after the (demo) payment. test_judge_r6 covers gate and reveal.

**If pushed:** A determined buyer can still find the same public
listing on OLX themselves; no software can prevent that. What
they cannot get for free is the negotiated price and the seller
confirmation Savdo produced, and the seller agreed that price
with Savdo's buyer. The gate removes the one-click bypass on our
own surface, which is the part we control.

## Q12. Does your engine actually haggle, or just accept anything under budget?

**20-second answer:** It haggles. A seller counter under the
budget gets a counter-offer below the seller's price: 75% of max
first, then shrinking steps, then the max as the final offer.
Instant accept happens only when the seller meets our standing
offer, names a final price ("oxirgisi"), or comes under the max
after our final offer. Offers never exceed the max, and after the
final offer the engine walks away politely.

**Evidence:** engine/haggle.py and engine/seller_fsm.py share
this ladder; tests/test_engine.py and tests/test_seller_fsm.py
pin counter-then-accept and firm-accept paths. The deck cases
are unchanged because the scripted sellers name final prices.

**If pushed:** Accepting a stated final price inside budget is
deliberate: countering "oxirgisi" risks losing a deal the buyer
already accepts. The simulation's 10% savings assumption is
separate and still labeled (Q5, Q10).

## Q13. How often does your filter let junk through: wrong category, bait prices, $0 listings?

**20-second answer:** It did let junk through in testing today,
and we fixed the specific holes: an apartment post reached
iPhone results because the phone brand term could miss, "85 m2"
parsed as a Samsung model, and a $0 OLX offer ranked "within
budget". Now brand terms are strict, cross-category listings
fail the filter outright, the square-metre unit is not a phone
model, and zero price means no price at every layer. Bait and
damage flags still route to flagged cards, never Best.

**Evidence:** search/sources/telegram_channels.py post_matches,
search/characteristics.py classify category guard,
search/sources/olx.py zero-price handling, tests/test_judge_r6.py.
Live re-check after the fix: category-mismatch runs return zero
matches instead of 26 false matches.

**If pushed:** Text filters cannot be perfect on free-form
listings. The defense in depth is: strict model matching,
characteristic filter, clarification before haggle, risk flags
on every card, and human inspection before money moves (Q4).

## Q14. What personal data leaks through your public surfaces?

**20-second answer:** Seller phones and usernames are masked in
every public serialization: listing titles and chat transcripts
are redacted until payment, search results carry
seller_contact=null, and the contact field is the only reveal
path. The public activity strip no longer exposes raw user
queries or run ids; it shows a redacted, truncated summary
label with funnel counts only.

**Evidence:** search/normalize.py redact_contacts, applied in
ResultCard.to_dict, ranked_to_dicts, and agent_run step rows;
agent_run.recent_runs returns no id or raw query.
tests/test_judge_r6.py and tests/test_reliability.py pin this.

**If pushed:** Listing links to public OLX and Telegram posts
are public by nature and stay visible for non-deal listings;
that is the marketplace's own public data, not private contact
data. Phone numbers from OLX offers are never fetched into
public responses; full numbers live only in one local
gitignored outreach file (Q8).

## Q15. What happens with a broken budget: empty, negative, "500,50", contradictory must-haves?

**20-second answer:** The run says so plainly instead of faking
a result. Empty, zero, negative, or absurd budgets become an
explicit "Set a budget to start haggling" state: listings are
still searched and filtered, no haggle starts, and no card
implies a seller refused. Decimal commas parse correctly
("500,50" is $500.50, never $50,050), budget_uzs is literal
so'm, and contradictory must-haves warn on screen with the
resolution used (largest storage, never-opened wins, battery
100% means brand-new only).

**Evidence:** agent_run._parse_usd_amount, no_budget flags in
steps and results, must_haves_warnings surfaced in the
understanding step, tests/test_judge_r6.py.

**If pushed:** A budget under the market floor still gets the
budget-gap panel with the credible floor and the exact gap, and
a deal inside budget suppresses that panel so the screen never
contradicts itself.
