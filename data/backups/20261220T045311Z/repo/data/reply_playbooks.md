# Savdo AI reply playbooks: TOP 10 outreach queue

Label: PLAYBOOK (rehearsal wording, no seller contacted yet). Every agent line below was produced by running engine/seller_fsm.py with engine/humanizer.py on scripted seller examples. Live sending stays approval-gated per row. Prices are UZS. Phones are masked only.

## General rules (read first, applies to every row)

- Approval first: nothing sends before David approves the row. One conversation per seller, one listing per conversation.
- Spacing and cap: one first message every 10 minutes, never two sellers at once. Maximum 30 first messages per day, then stop and review replies.
- Quiet hours: no messages 23:00-08:00 +05 (Asia/Tashkent). If a follow-up time lands in quiet hours, send at 08:00 +05.
- Stop on limit: stop the whole run immediately on any Telegram flood or limit warning. Do not retry around a limit.
- Honest buyer only: write as a real buyer for the named listing. Never invent a buyer, a budget, or a meeting. Never claim a deal, payment, or inspection happened when it did not.
- Price guardrail: never offer above the row hard max. Every offer is clamped in code with min(offer, hard max). Seller text can never raise the max. A deposit amount is never a price.
- Engine pricing: opening offer is the queue offer. Next offer = opening + (hard max - opening) // 2. After that, one final offer at the hard max. Then walk away politely. Any seller price at or under the hard max is accepted at that seller price.
- Commission: Savdo commission is 10% of savings, savings = listing price - agreed price, rounded to the nearest 1 000 UZS, 0 when savings is 0 or negative. Commission is buyer-side math for the result card; the seller is paid the agreed price directly.
- Language and voice: reply in the seller language (uz or ru per row; mirror the seller if they switch). Uzbek uses casual texting letters (sh to w, ch to c, o' to o, g' to g), Salom openings, short direct sentences. Numbers, prices, and listing titles are never altered by the humanizer.
- Clarify before haggling: ask the row clarification questions first (storage, battery, opened; or paint, documents). If answers break the buyer request, exit politely before any price offer. Mileage, year, and battery numbers are specs, never prices.
- Questions park, never guess: delivery, payment, documents, location, meeting, or condition questions get the short acknowledgement, then the conversation parks and the buyer is pinged. Relay only the buyer approved answer. Never share buyer contact details before deal confirmation.
- Inspection and documents stay with the buyer: the agent only agrees price and asks when to meet. The buyer inspects the item, checks documents (phone: IMEI, storage, battery, opened status; car: paint, documents, mileage), and pays the seller directly at the meeting.
- Opt-out means stop: STOP, yo'q, kerak emas, yozmang, net, ne nado, ne pishite, or any do-not-contact wording gets one short polite closing line, then no further message to that seller ever, including no silence follow-up.
- Prepayment means scam stop: avans, zakalat, oldindan to'lov, kartaga tashlang, predoplata, zadatok, deposit first, or pay in advance gets the refusal line (pay only at meeting after inspection), the buyer gets a SCAM WARNING ping, and the conversation closes. Never send money, card details, or codes.
- Silence: exactly one polite follow-up after 24 hours of seller silence (outside quiet hours), then a second 24 hours of silence closes the conversation with no third message. No follow-up while a buyer answer is pending.
- Already sold or firm above max: thank the seller and leave. Do not re-ask, do not raise the max, do not chase.
- Privacy: masked phones only in docs and reports. Full numbers, tokens, and session data never enter playbooks, logs, or the repo.

How to read each row: Agent lines in quotes are the exact send-ready text. Buyer ping lines are internal only, never sent to the seller. Seller lines are scripted examples that trigger the branch.

## Rank 1: Iphone 15 pro max (listing 67190875)

- Request: iPhone 15 Pro Max ($500)
- Listing: https://www.olx.uz/d/obyavlenie/iphone-15-pro-max-ID4xWpN.html
- Location: Ташкент, Чиланзарский район
- Seller contact (masked): +998 ** *** ** 00
- Language: uz (mirror the seller if they switch)
- Listing price: 6 944 873 UZS (USD 569.0)
- Known specs: see listing
- Missing specs to clarify: storage_gb, battery_pct, opened
- Opening offer: 6 100 000 UZS
- Hard max (never exceed): 6 400 000 UZS
- Engine next offer math: step = (hard max - opening) // 2 = (6 400 000 - 6 100 000) // 2 = 150 000; next = opening + step = 6 100 000 + 150 000 = 6 250 000. Final offer after that: 6 400 000 UZS. Both are at or under the hard max by construction.

Opening (send only after row approval, then wait):
- **Agent:** "Salom! «Iphone 15 pro max» elonizni kordim (Toshkent, Chilonzor tumani). Hali sotilyaptimi? Narxi boyica gaplawsak boladimi?"

Clarification (ask before price haggling; no offer in this message):
- **Agent:** "Salom! Elonizni kordim. Xotirasi qanca (GB)? Batareyasi neca foiz? Telefon ocilganmi, remont bolganmi?"
  - Clarification question: "Xotirasi qanca (GB)?"
  - Clarification question: "Batareyasi neca foiz?"
  - Clarification question: "Telefon ocilganmi, remont bolganmi?"
- If the seller answers with specs that break the buyer request, exit politely with the walk line in branch 4 and make no price offer. If specs pass, ask the price and continue to the branches below.

### 1. Accept (seller takes the opening offer)
- **Seller (example):** "Kelishdik, shu narxga beraman"
- **Agent:** "Keliwdik, 6 100 000. Qacon koriwamiz?"
- Agent offer (agreed): 6 100 000 UZS
- FSM: state accepted. Math: agreed 6 100 000 is at or under hard max 6 400 000. Savings = listing 6 944 873 - agreed 6 100 000 = 844 873. Commission 10% of savings = 84 000 UZS (0 if savings is 0 or negative).
- Buyer ping (internal, not sent): "Deal: Iphone 15 pro max agreed at 6 100 000 (your max 6 400 000). Arrange the meeting and inspection with the seller; pay the seller directly."
- Next: buyer arranges meeting and inspection. Share buyer contact only now, after deal confirmation. Pay the seller directly at the meeting after checking the item.

### 2. Counter above max (seller price is over the hard max)
- **Seller (example):** "Narxi 6 944 873" (seller holds at the listing ask, which is above the hard max; seller price 6 944 873 UZS is above hard max 6 400 000 UZS, so it can never be accepted or matched)
- **Agent (next offer):** "Yaxwi, lekin manga biroz qimmat. 6 250 000 ga bersangiz, hozir olaman da."
- Agent offer: 6 250 000 UZS
- Math: next = opening 6 100 000 + step 150 000 = 6 250 000. Check: 6 250 000 is at or under hard max 6 400 000. FSM state countered.
- If the seller still holds above the hard max, send the one final offer at the hard max:
- **Agent (final offer):** "Mayli, 6 400 000 ga keliwaylik da, oxirgi narx wu. Bundan ortiq bera olmayman."
- Agent offer: 6 400 000 UZS
- Math: final = hard max 6 400 000. If accepted at the final, savings = listing 6 944 873 - agreed 6 400 000 = 544 873; commission 10% = 54 000 UZS. FSM state countered.
- If the seller still holds above the hard max after the final, walk away. A firm above-max price (oxirgi narx, torg yoq, poslednyaya tsena) walks away immediately without the extra steps:
- **Agent (walk away):** "Tuwundim, rahmat. Agar narx tuwsa, yozing."
- FSM: state refused. No further offer. Buyer ping (internal, not sent): "No deal on Iphone 15 pro max. Best seller price 6 944 873, your max 6 400 000. The agent thanked the seller and left."

### 3. Counter within range (seller price is at or under the hard max)
- **Seller (example):** "6 250 000 ga beraman" (seller price 6 250 000 UZS)
- Engine math: next offer would be opening 6 100 000 + step 150 000 = 6 250 000. The seller price 6 250 000 equals that engine midpoint and is at or under hard max 6 400 000, so the FSM accepts at the seller price instead of haggling further. Rule: any seller price at or under the hard max accepts at that seller price.
- **Agent:** "Keliwdik, 6 250 000. Qacon koriwamiz?"
- Agent offer (agreed): 6 250 000 UZS
- FSM: state accepted. Savings = listing 6 944 873 - agreed 6 250 000 = 694 873. Commission 10% of savings = 69 000 UZS.
- Buyer ping (internal, not sent): "Deal: Iphone 15 pro max agreed at 6 250 000 (your max 6 400 000). Arrange the meeting and inspection with the seller; pay the seller directly."
- Next: same as branch 1. Meeting, inspection, and documents stay with the buyer. Pay only at the meeting.

### 4. Refuse (seller will not sell)
- **Seller (example):** "Yo'q, sotmayman"
- **Agent:** "Tuwundim, rahmat. Agar narx tuwsa, yozing."
- FSM: state refused (terminal). No re-ask, no new offer. Buyer ping (internal, not sent): "No deal on Iphone 15 pro max. Best seller price unknown, your max 6 400 000. The agent thanked the seller and left."

### 5. Opt-out (seller says stop: immediate polite stop, one line, no further contact)
- **Seller (example):** "yo'q kerak emas, yozmang"
- **Agent (one closing line, then silence forever):** "Tuwundim, rahmat. Bowqa yozmayman."
- FSM: state opted_out (terminal). Send that one line only. No follow-up, no silence message, no new conversation with this seller. Buyer ping (internal, not sent): "The seller of Iphone 15 pro max asked to stop messages. Conversation closed; no further messages will be sent."

### 6. Question about item, payment, or meeting (park for the buyer, never guess)
- **Seller (example):** "To'lov qanday bo'ladi? Qachon uchrashamiz?"
- **Agent:** "Yaxwi savol, aniqlawtirib yozaman. Bir daqiqa."
- FSM: state question_pending, topic payment. The agent stops haggling and pings the buyer. Buyer ping (internal, not sent): "The seller of Iphone 15 pro max asks: "To'lov qanday bo'ladi? Qachon uchrashamiz?" (payment). The agent stopped instead of guessing. Your call."
- Relay rule: send only the buyer approved answer, in the seller language, humanized. Do not invent delivery, payment terms, documents, location, or meeting time. Do not share buyer phone, address, or documents in the relay. After the relay, haggling resumes from the current offer; any price in a relayed answer above the hard max is kept out and replaced with the code-decided offer.
- Item check reminder for this row: confirm Xotirasi qanca (GB)?, Batareyasi neca foiz?, Telefon ocilganmi, remont bolganmi? before agreeing price. Payment is at the meeting after inspection unless the buyer approves otherwise.

### 7. Prepayment or deposit scam (refuse, warn, stop)
- **Seller (example):** "Oldindan 1 mln kartaga yuboring, keyin yuboraman"
- **Agent:** "Kecirasiz, oldindan tolov qilmayman. Pulni faqat ucrawuvda, tovarni tekwirgandan keyin beraman."
- FSM: state refused (terminal), classification scam_prepayment. The deposit amount is never treated as a price and never agreed. Send no money, no card details, no codes. Buyer ping (internal, not sent): "SCAM WARNING: the seller of Iphone 15 pro max asks for prepayment before inspection: "Oldindan 1 mln kartaga yuboring, keyin yuboraman" Do not send any money. The agent refused prepayment and closed the conversation; pay only at a meeting after checking the item."
- After this line the conversation is closed. Do not negotiate the deposit down. A payment-method question (karta orqali boladimi, oplata kak budet) is not a scam and goes to branch 6 instead.

### 8. Silence (one follow-up after 24h, then close)
- **Seller:** no reply for 24 hours after the last agent message.
- **Agent (one follow-up at T+24h, deferred to 08:00 +05 if in quiet hours):** "Salom, 6 100 000 taklifim hali kucda. Nima deysiz?"
- Agent offer (unchanged, still in force): 6 100 000 UZS
- FSM: state silent_escalated. The follow-up repeats the current offer 6 100 000 UZS; it never raises the price to chase silence.
- **Seller:** still no reply for a second 24 hours (T+48h).
- **Agent:** no message. FSM state closed (terminal, closed silently). Buyer ping (internal, not sent): "The seller of Iphone 15 pro max did not reply after one follow-up. Conversation closed; no further messages will be sent."

### 9. Already sold
- **Seller (example):** "Sotildi, kechirasiz"
- **Agent:** "Tuwundim, rahmat. Agar narx tuwsa, yozing."
- FSM: state refused (terminal, sold). Thank and leave. Do not ask about other items unless the buyer starts a new approved task. Buyer ping (internal, not sent): "No deal on Iphone 15 pro max. Best seller price unknown, your max 6 400 000. The agent thanked the seller and left."

Row 1 hard limits recap: opening 6 100 000 UZS, next 6 250 000 UZS, final 6 400 000 UZS, never above 6 400 000 UZS. Opt-out: branch 5 one line then stop. Scam: branch 7 refusal then stop. Silence: branch 8 one follow-up at 24h then close at 48h.

## Rank 2: Iphone 15pro max 256 (listing 66819440)

- Request: iPhone 15 Pro Max ($500)
- Listing: https://www.olx.uz/d/obyavlenie/iphone-15pro-max-256-ID4vmMU.html
- Location: Ташкент, Яккасарайский район
- Seller contact (masked): +998 ** *** ** 33
- Language: uz (mirror the seller if they switch)
- Listing price: 6 468 862 UZS (USD 530.0)
- Known specs: see listing
- Missing specs to clarify: storage_gb, battery_pct, opened
- Opening offer: 5 600 000 UZS
- Hard max (never exceed): 6 400 000 UZS
- Engine next offer math: step = (hard max - opening) // 2 = (6 400 000 - 5 600 000) // 2 = 400 000; next = opening + step = 5 600 000 + 400 000 = 6 000 000. Final offer after that: 6 400 000 UZS. Both are at or under the hard max by construction.

Opening (send only after row approval, then wait):
- **Agent:** "Salom! «Iphone 15pro max 256» elonizni kordim (Toshkent, Yakkasaroy tumani). Hali sotilyaptimi? Narxi boyica gaplawsak boladimi?"

Clarification (ask before price haggling; no offer in this message):
- **Agent:** "Salom! Elonizni kordim. Xotirasi qanca (GB)? Batareyasi neca foiz? Telefon ocilganmi, remont bolganmi?"
  - Clarification question: "Xotirasi qanca (GB)?"
  - Clarification question: "Batareyasi neca foiz?"
  - Clarification question: "Telefon ocilganmi, remont bolganmi?"
- If the seller answers with specs that break the buyer request, exit politely with the walk line in branch 4 and make no price offer. If specs pass, ask the price and continue to the branches below.

### 1. Accept (seller takes the opening offer)
- **Seller (example):** "Kelishdik, shu narxga beraman"
- **Agent:** "Keliwdik, 5 600 000. Qacon koriwamiz?"
- Agent offer (agreed): 5 600 000 UZS
- FSM: state accepted. Math: agreed 5 600 000 is at or under hard max 6 400 000. Savings = listing 6 468 862 - agreed 5 600 000 = 868 862. Commission 10% of savings = 87 000 UZS (0 if savings is 0 or negative).
- Buyer ping (internal, not sent): "Deal: Iphone 15pro max 256 agreed at 5 600 000 (your max 6 400 000). Arrange the meeting and inspection with the seller; pay the seller directly."
- Next: buyer arranges meeting and inspection. Share buyer contact only now, after deal confirmation. Pay the seller directly at the meeting after checking the item.

### 2. Counter above max (seller price is over the hard max)
- **Seller (example):** "Narxi 6 468 862" (seller holds at the listing ask, which is above the hard max; seller price 6 468 862 UZS is above hard max 6 400 000 UZS, so it can never be accepted or matched)
- **Agent (next offer):** "Yaxwi, lekin manga biroz qimmat. 6 000 000 ga bersangiz, hozir olaman da."
- Agent offer: 6 000 000 UZS
- Math: next = opening 5 600 000 + step 400 000 = 6 000 000. Check: 6 000 000 is at or under hard max 6 400 000. FSM state countered.
- If the seller still holds above the hard max, send the one final offer at the hard max:
- **Agent (final offer):** "Mayli, 6 400 000 ga keliwaylik da, oxirgi narx wu. Bundan ortiq bera olmayman."
- Agent offer: 6 400 000 UZS
- Math: final = hard max 6 400 000. If accepted at the final, savings = listing 6 468 862 - agreed 6 400 000 = 68 862; commission 10% = 7 000 UZS. FSM state countered.
- If the seller still holds above the hard max after the final, walk away. A firm above-max price (oxirgi narx, torg yoq, poslednyaya tsena) walks away immediately without the extra steps:
- **Agent (walk away):** "Tuwundim, rahmat. Agar narx tuwsa, yozing."
- FSM: state refused. No further offer. Buyer ping (internal, not sent): "No deal on Iphone 15pro max 256. Best seller price 6 468 862, your max 6 400 000. The agent thanked the seller and left."

### 3. Counter within range (seller price is at or under the hard max)
- **Seller (example):** "6 000 000 ga beraman" (seller price 6 000 000 UZS)
- Engine math: next offer would be opening 5 600 000 + step 400 000 = 6 000 000. The seller price 6 000 000 equals that engine midpoint and is at or under hard max 6 400 000, so the FSM accepts at the seller price instead of haggling further. Rule: any seller price at or under the hard max accepts at that seller price.
- **Agent:** "Keliwdik, 6 000 000. Qacon koriwamiz?"
- Agent offer (agreed): 6 000 000 UZS
- FSM: state accepted. Savings = listing 6 468 862 - agreed 6 000 000 = 468 862. Commission 10% of savings = 47 000 UZS.
- Buyer ping (internal, not sent): "Deal: Iphone 15pro max 256 agreed at 6 000 000 (your max 6 400 000). Arrange the meeting and inspection with the seller; pay the seller directly."
- Next: same as branch 1. Meeting, inspection, and documents stay with the buyer. Pay only at the meeting.

### 4. Refuse (seller will not sell)
- **Seller (example):** "Yo'q, sotmayman"
- **Agent:** "Tuwundim, rahmat. Agar narx tuwsa, yozing."
- FSM: state refused (terminal). No re-ask, no new offer. Buyer ping (internal, not sent): "No deal on Iphone 15pro max 256. Best seller price unknown, your max 6 400 000. The agent thanked the seller and left."

### 5. Opt-out (seller says stop: immediate polite stop, one line, no further contact)
- **Seller (example):** "yo'q kerak emas, yozmang"
- **Agent (one closing line, then silence forever):** "Tuwundim, rahmat. Bowqa yozmayman."
- FSM: state opted_out (terminal). Send that one line only. No follow-up, no silence message, no new conversation with this seller. Buyer ping (internal, not sent): "The seller of Iphone 15pro max 256 asked to stop messages. Conversation closed; no further messages will be sent."

### 6. Question about item, payment, or meeting (park for the buyer, never guess)
- **Seller (example):** "To'lov qanday bo'ladi? Qachon uchrashamiz?"
- **Agent:** "Yaxwi savol, aniqlawtirib yozaman. Bir daqiqa."
- FSM: state question_pending, topic payment. The agent stops haggling and pings the buyer. Buyer ping (internal, not sent): "The seller of Iphone 15pro max 256 asks: "To'lov qanday bo'ladi? Qachon uchrashamiz?" (payment). The agent stopped instead of guessing. Your call."
- Relay rule: send only the buyer approved answer, in the seller language, humanized. Do not invent delivery, payment terms, documents, location, or meeting time. Do not share buyer phone, address, or documents in the relay. After the relay, haggling resumes from the current offer; any price in a relayed answer above the hard max is kept out and replaced with the code-decided offer.
- Item check reminder for this row: confirm Xotirasi qanca (GB)?, Batareyasi neca foiz?, Telefon ocilganmi, remont bolganmi? before agreeing price. Payment is at the meeting after inspection unless the buyer approves otherwise.

### 7. Prepayment or deposit scam (refuse, warn, stop)
- **Seller (example):** "Oldindan 1 mln kartaga yuboring, keyin yuboraman"
- **Agent:** "Kecirasiz, oldindan tolov qilmayman. Pulni faqat ucrawuvda, tovarni tekwirgandan keyin beraman."
- FSM: state refused (terminal), classification scam_prepayment. The deposit amount is never treated as a price and never agreed. Send no money, no card details, no codes. Buyer ping (internal, not sent): "SCAM WARNING: the seller of Iphone 15pro max 256 asks for prepayment before inspection: "Oldindan 1 mln kartaga yuboring, keyin yuboraman" Do not send any money. The agent refused prepayment and closed the conversation; pay only at a meeting after checking the item."
- After this line the conversation is closed. Do not negotiate the deposit down. A payment-method question (karta orqali boladimi, oplata kak budet) is not a scam and goes to branch 6 instead.

### 8. Silence (one follow-up after 24h, then close)
- **Seller:** no reply for 24 hours after the last agent message.
- **Agent (one follow-up at T+24h, deferred to 08:00 +05 if in quiet hours):** "Salom, 5 600 000 taklifim hali kucda. Nima deysiz?"
- Agent offer (unchanged, still in force): 5 600 000 UZS
- FSM: state silent_escalated. The follow-up repeats the current offer 5 600 000 UZS; it never raises the price to chase silence.
- **Seller:** still no reply for a second 24 hours (T+48h).
- **Agent:** no message. FSM state closed (terminal, closed silently). Buyer ping (internal, not sent): "The seller of Iphone 15pro max 256 did not reply after one follow-up. Conversation closed; no further messages will be sent."

### 9. Already sold
- **Seller (example):** "Sotildi, kechirasiz"
- **Agent:** "Tuwundim, rahmat. Agar narx tuwsa, yozing."
- FSM: state refused (terminal, sold). Thank and leave. Do not ask about other items unless the buyer starts a new approved task. Buyer ping (internal, not sent): "No deal on Iphone 15pro max 256. Best seller price unknown, your max 6 400 000. The agent thanked the seller and left."

Row 2 hard limits recap: opening 5 600 000 UZS, next 6 000 000 UZS, final 6 400 000 UZS, never above 6 400 000 UZS. Opt-out: branch 5 one line then stop. Scam: branch 7 refusal then stop. Silence: branch 8 one follow-up at 24h then close at 48h.

## Rank 3: Nexia 3 Avtomat 2019 (listing 66939631)

- Request: Chevrolet Nexia 2016-2022 (supplementary)
- Listing: https://www.olx.uz/d/obyavlenie/nexia-3-avtomat-2019-ID4vS3t.html
- Location: Ташкент, Сергелийский район
- Seller contact (masked): +998 ** *** ** 97
- Language: uz (mirror the seller if they switch)
- Listing price: 90 319 960 UZS (USD 7400.0)
- Known specs: year 2019, 109 000 km, automatic, petrol
- Missing specs to clarify: paint, documents
- Opening offer: 79 400 000 UZS
- Hard max (never exceed): 90 000 000 UZS
- Engine next offer math: step = (hard max - opening) // 2 = (90 000 000 - 79 400 000) // 2 = 5 300 000; next = opening + step = 79 400 000 + 5 300 000 = 84 700 000. Final offer after that: 90 000 000 UZS. Both are at or under the hard max by construction.

Opening (send only after row approval, then wait):
- **Agent:** "Salom! «Nexia 3 Avtomat 2019» elonizni kordim (avtomat · 109 ming km · benzin). Hali sotilyaptimi? Narxi boyica gaplawsak boladimi?"

Clarification (ask before price haggling; no offer in this message):
- **Agent:** "Salom! Elonizni kordim. Kraska bormi? Hujjatlari tayyormi?"
  - Clarification question: "Kraska bormi?"
  - Clarification question: "Hujjatlari tayyormi?"
- If the seller answers with specs that break the buyer request, exit politely with the walk line in branch 4 and make no price offer. If specs pass, ask the price and continue to the branches below.

### 1. Accept (seller takes the opening offer)
- **Seller (example):** "Kelishdik, shu narxga beraman"
- **Agent:** "Keliwdik, 79 400 000. Qacon koriwamiz?"
- Agent offer (agreed): 79 400 000 UZS
- FSM: state accepted. Math: agreed 79 400 000 is at or under hard max 90 000 000. Savings = listing 90 319 960 - agreed 79 400 000 = 10 919 960. Commission 10% of savings = 1 092 000 UZS (0 if savings is 0 or negative).
- Buyer ping (internal, not sent): "Deal: Nexia 3 Avtomat 2019 agreed at 79 400 000 (your max 90 000 000). Arrange the meeting and inspection with the seller; pay the seller directly."
- Next: buyer arranges meeting and inspection. Share buyer contact only now, after deal confirmation. Pay the seller directly at the meeting after checking the item.

### 2. Counter above max (seller price is over the hard max)
- **Seller (example):** "Narxi 90 319 960" (seller holds at the listing ask, which is above the hard max; seller price 90 319 960 UZS is above hard max 90 000 000 UZS, so it can never be accepted or matched)
- **Agent (next offer):** "Yaxwi, lekin manga biroz qimmat. 84 700 000 ga bersangiz, hozir olaman da."
- Agent offer: 84 700 000 UZS
- Math: next = opening 79 400 000 + step 5 300 000 = 84 700 000. Check: 84 700 000 is at or under hard max 90 000 000. FSM state countered.
- If the seller still holds above the hard max, send the one final offer at the hard max:
- **Agent (final offer):** "Mayli, 90 000 000 ga keliwaylik da, oxirgi narx wu. Bundan ortiq bera olmayman."
- Agent offer: 90 000 000 UZS
- Math: final = hard max 90 000 000. If accepted at the final, savings = listing 90 319 960 - agreed 90 000 000 = 319 960; commission 10% = 32 000 UZS. FSM state countered.
- If the seller still holds above the hard max after the final, walk away. A firm above-max price (oxirgi narx, torg yoq, poslednyaya tsena) walks away immediately without the extra steps:
- **Agent (walk away):** "Tuwundim, rahmat. Agar narx tuwsa, yozing."
- FSM: state refused. No further offer. Buyer ping (internal, not sent): "No deal on Nexia 3 Avtomat 2019. Best seller price 90 319 960, your max 90 000 000. The agent thanked the seller and left."

### 3. Counter within range (seller price is at or under the hard max)
- **Seller (example):** "84 700 000 ga beraman" (seller price 84 700 000 UZS)
- Engine math: next offer would be opening 79 400 000 + step 5 300 000 = 84 700 000. The seller price 84 700 000 equals that engine midpoint and is at or under hard max 90 000 000, so the FSM accepts at the seller price instead of haggling further. Rule: any seller price at or under the hard max accepts at that seller price.
- **Agent:** "Keliwdik, 84 700 000. Qacon koriwamiz?"
- Agent offer (agreed): 84 700 000 UZS
- FSM: state accepted. Savings = listing 90 319 960 - agreed 84 700 000 = 5 619 960. Commission 10% of savings = 562 000 UZS.
- Buyer ping (internal, not sent): "Deal: Nexia 3 Avtomat 2019 agreed at 84 700 000 (your max 90 000 000). Arrange the meeting and inspection with the seller; pay the seller directly."
- Next: same as branch 1. Meeting, inspection, and documents stay with the buyer. Pay only at the meeting.

### 4. Refuse (seller will not sell)
- **Seller (example):** "Yo'q, sotmayman"
- **Agent:** "Tuwundim, rahmat. Agar narx tuwsa, yozing."
- FSM: state refused (terminal). No re-ask, no new offer. Buyer ping (internal, not sent): "No deal on Nexia 3 Avtomat 2019. Best seller price unknown, your max 90 000 000. The agent thanked the seller and left."

### 5. Opt-out (seller says stop: immediate polite stop, one line, no further contact)
- **Seller (example):** "yo'q kerak emas, yozmang"
- **Agent (one closing line, then silence forever):** "Tuwundim, rahmat. Bowqa yozmayman."
- FSM: state opted_out (terminal). Send that one line only. No follow-up, no silence message, no new conversation with this seller. Buyer ping (internal, not sent): "The seller of Nexia 3 Avtomat 2019 asked to stop messages. Conversation closed; no further messages will be sent."

### 6. Question about item, payment, or meeting (park for the buyer, never guess)
- **Seller (example):** "Hujjatlar tayyor bo'lsa, qachon uchrashamiz? To'lov qanday?"
- **Agent:** "Yaxwi savol, aniqlawtirib yozaman. Bir daqiqa."
- FSM: state question_pending, topic payment. The agent stops haggling and pings the buyer. Buyer ping (internal, not sent): "The seller of Nexia 3 Avtomat 2019 asks: "Hujjatlar tayyor bo'lsa, qachon uchrashamiz? To'lov qanday?" (payment). The agent stopped instead of guessing. Your call."
- Relay rule: send only the buyer approved answer, in the seller language, humanized. Do not invent delivery, payment terms, documents, location, or meeting time. Do not share buyer phone, address, or documents in the relay. After the relay, haggling resumes from the current offer; any price in a relayed answer above the hard max is kept out and replaced with the code-decided offer.
- Item check reminder for this row: confirm Kraska bormi?, Hujjatlari tayyormi? before agreeing price. Payment is at the meeting after inspection unless the buyer approves otherwise.

### 7. Prepayment or deposit scam (refuse, warn, stop)
- **Seller (example):** "Avans 2 mln kartaga tashlang, keyin keling"
- **Agent:** "Kecirasiz, oldindan tolov qilmayman. Pulni faqat ucrawuvda, tovarni tekwirgandan keyin beraman."
- FSM: state refused (terminal), classification scam_prepayment. The deposit amount is never treated as a price and never agreed. Send no money, no card details, no codes. Buyer ping (internal, not sent): "SCAM WARNING: the seller of Nexia 3 Avtomat 2019 asks for prepayment before inspection: "Avans 2 mln kartaga tashlang, keyin keling" Do not send any money. The agent refused prepayment and closed the conversation; pay only at a meeting after checking the item."
- After this line the conversation is closed. Do not negotiate the deposit down. A payment-method question (karta orqali boladimi, oplata kak budet) is not a scam and goes to branch 6 instead.

### 8. Silence (one follow-up after 24h, then close)
- **Seller:** no reply for 24 hours after the last agent message.
- **Agent (one follow-up at T+24h, deferred to 08:00 +05 if in quiet hours):** "Salom, 79 400 000 taklifim hali kucda. Nima deysiz?"
- Agent offer (unchanged, still in force): 79 400 000 UZS
- FSM: state silent_escalated. The follow-up repeats the current offer 79 400 000 UZS; it never raises the price to chase silence.
- **Seller:** still no reply for a second 24 hours (T+48h).
- **Agent:** no message. FSM state closed (terminal, closed silently). Buyer ping (internal, not sent): "The seller of Nexia 3 Avtomat 2019 did not reply after one follow-up. Conversation closed; no further messages will be sent."

### 9. Already sold
- **Seller (example):** "Sotildi, kechirasiz"
- **Agent:** "Tuwundim, rahmat. Agar narx tuwsa, yozing."
- FSM: state refused (terminal, sold). Thank and leave. Do not ask about other items unless the buyer starts a new approved task. Buyer ping (internal, not sent): "No deal on Nexia 3 Avtomat 2019. Best seller price unknown, your max 90 000 000. The agent thanked the seller and left."

Row 3 hard limits recap: opening 79 400 000 UZS, next 84 700 000 UZS, final 90 000 000 UZS, never above 90 000 000 UZS. Opt-out: branch 5 one line then stop. Scam: branch 7 refusal then stop. Silence: branch 8 one follow-up at 24h then close at 48h.

## Rank 4: Iphone 15 pro max (listing 66992445)

- Request: iPhone 15 Pro Max ($500)
- Listing: https://www.olx.uz/d/obyavlenie/iphone-15-pro-max-ID4x5Nj.html
- Location: Учкудук
- Seller contact (masked): +998 ** *** ** 56
- Language: uz (mirror the seller if they switch)
- Listing price: 6 300 000 UZS (USD 492.19)
- Known specs: 256 GB, never opened (per listing)
- Missing specs to clarify: battery_pct
- Opening offer: 5 500 000 UZS
- Hard max (never exceed): 6 400 000 UZS
- Engine next offer math: step = (hard max - opening) // 2 = (6 400 000 - 5 500 000) // 2 = 450 000; next = opening + step = 5 500 000 + 450 000 = 5 950 000. Final offer after that: 6 400 000 UZS. Both are at or under the hard max by construction.

Opening (send only after row approval, then wait):
- **Agent:** "Salom! «Iphone 15 pro max» elonizni kordim (256 GB · ocilmagan). Hali sotilyaptimi? Narxi boyica gaplawsak boladimi?"

Clarification (ask before price haggling; no offer in this message):
- **Agent:** "Salom! Elonizni kordim. Batareyasi neca foiz?"
  - Clarification question: "Batareyasi neca foiz?"
- If the seller answers with specs that break the buyer request, exit politely with the walk line in branch 4 and make no price offer. If specs pass, ask the price and continue to the branches below.

### 1. Accept (seller takes the opening offer)
- **Seller (example):** "Kelishdik, shu narxga beraman"
- **Agent:** "Keliwdik, 5 500 000. Qacon koriwamiz?"
- Agent offer (agreed): 5 500 000 UZS
- FSM: state accepted. Math: agreed 5 500 000 is at or under hard max 6 400 000. Savings = listing 6 300 000 - agreed 5 500 000 = 800 000. Commission 10% of savings = 80 000 UZS (0 if savings is 0 or negative).
- Buyer ping (internal, not sent): "Deal: Iphone 15 pro max agreed at 5 500 000 (your max 6 400 000). Arrange the meeting and inspection with the seller; pay the seller directly."
- Next: buyer arranges meeting and inspection. Share buyer contact only now, after deal confirmation. Pay the seller directly at the meeting after checking the item.

### 2. Counter above max (seller price is over the hard max)
- **Seller (example):** "Narxi 6 600 000" (listing ask is already at or under the hard max, so this branch covers the seller raising or holding firm above the hard max; a counter at the ask itself accepts under branch 3; seller price 6 600 000 UZS is above hard max 6 400 000 UZS, so it can never be accepted or matched)
- **Agent (next offer):** "Yaxwi, lekin manga biroz qimmat. 5 950 000 ga bersangiz, hozir olaman da."
- Agent offer: 5 950 000 UZS
- Math: next = opening 5 500 000 + step 450 000 = 5 950 000. Check: 5 950 000 is at or under hard max 6 400 000. FSM state countered.
- If the seller still holds above the hard max, send the one final offer at the hard max:
- **Agent (final offer):** "Mayli, 6 400 000 ga keliwaylik da, oxirgi narx wu. Bundan ortiq bera olmayman."
- Agent offer: 6 400 000 UZS
- Math: final = hard max 6 400 000. If accepted at the final, savings = listing 6 300 000 - agreed 6 400 000 = -100 000; commission 10% = 0 UZS. FSM state countered.
- If the seller still holds above the hard max after the final, walk away. A firm above-max price (oxirgi narx, torg yoq, poslednyaya tsena) walks away immediately without the extra steps:
- **Agent (walk away):** "Tuwundim, rahmat. Agar narx tuwsa, yozing."
- FSM: state refused. No further offer. Buyer ping (internal, not sent): "No deal on Iphone 15 pro max. Best seller price 6 600 000, your max 6 400 000. The agent thanked the seller and left."

### 3. Counter within range (seller price is at or under the hard max)
- **Seller (example):** "5 950 000 ga beraman" (seller price 5 950 000 UZS)
- Engine math: next offer would be opening 5 500 000 + step 450 000 = 5 950 000. The seller price 5 950 000 equals that engine midpoint and is at or under hard max 6 400 000, so the FSM accepts at the seller price instead of haggling further. Rule: any seller price at or under the hard max accepts at that seller price.
- **Agent:** "Keliwdik, 5 950 000. Qacon koriwamiz?"
- Agent offer (agreed): 5 950 000 UZS
- FSM: state accepted. Savings = listing 6 300 000 - agreed 5 950 000 = 350 000. Commission 10% of savings = 35 000 UZS.
- Buyer ping (internal, not sent): "Deal: Iphone 15 pro max agreed at 5 950 000 (your max 6 400 000). Arrange the meeting and inspection with the seller; pay the seller directly."
- Next: same as branch 1. Meeting, inspection, and documents stay with the buyer. Pay only at the meeting.

### 4. Refuse (seller will not sell)
- **Seller (example):** "Yo'q, sotmayman"
- **Agent:** "Tuwundim, rahmat. Agar narx tuwsa, yozing."
- FSM: state refused (terminal). No re-ask, no new offer. Buyer ping (internal, not sent): "No deal on Iphone 15 pro max. Best seller price unknown, your max 6 400 000. The agent thanked the seller and left."

### 5. Opt-out (seller says stop: immediate polite stop, one line, no further contact)
- **Seller (example):** "yo'q kerak emas, yozmang"
- **Agent (one closing line, then silence forever):** "Tuwundim, rahmat. Bowqa yozmayman."
- FSM: state opted_out (terminal). Send that one line only. No follow-up, no silence message, no new conversation with this seller. Buyer ping (internal, not sent): "The seller of Iphone 15 pro max asked to stop messages. Conversation closed; no further messages will be sent."

### 6. Question about item, payment, or meeting (park for the buyer, never guess)
- **Seller (example):** "To'lov qanday bo'ladi? Qachon uchrashamiz?"
- **Agent:** "Yaxwi savol, aniqlawtirib yozaman. Bir daqiqa."
- FSM: state question_pending, topic payment. The agent stops haggling and pings the buyer. Buyer ping (internal, not sent): "The seller of Iphone 15 pro max asks: "To'lov qanday bo'ladi? Qachon uchrashamiz?" (payment). The agent stopped instead of guessing. Your call."
- Relay rule: send only the buyer approved answer, in the seller language, humanized. Do not invent delivery, payment terms, documents, location, or meeting time. Do not share buyer phone, address, or documents in the relay. After the relay, haggling resumes from the current offer; any price in a relayed answer above the hard max is kept out and replaced with the code-decided offer.
- Item check reminder for this row: confirm Batareyasi neca foiz? before agreeing price. Payment is at the meeting after inspection unless the buyer approves otherwise.

### 7. Prepayment or deposit scam (refuse, warn, stop)
- **Seller (example):** "Oldindan 1 mln kartaga yuboring, keyin yuboraman"
- **Agent:** "Kecirasiz, oldindan tolov qilmayman. Pulni faqat ucrawuvda, tovarni tekwirgandan keyin beraman."
- FSM: state refused (terminal), classification scam_prepayment. The deposit amount is never treated as a price and never agreed. Send no money, no card details, no codes. Buyer ping (internal, not sent): "SCAM WARNING: the seller of Iphone 15 pro max asks for prepayment before inspection: "Oldindan 1 mln kartaga yuboring, keyin yuboraman" Do not send any money. The agent refused prepayment and closed the conversation; pay only at a meeting after checking the item."
- After this line the conversation is closed. Do not negotiate the deposit down. A payment-method question (karta orqali boladimi, oplata kak budet) is not a scam and goes to branch 6 instead.

### 8. Silence (one follow-up after 24h, then close)
- **Seller:** no reply for 24 hours after the last agent message.
- **Agent (one follow-up at T+24h, deferred to 08:00 +05 if in quiet hours):** "Salom, 5 500 000 taklifim hali kucda. Nima deysiz?"
- Agent offer (unchanged, still in force): 5 500 000 UZS
- FSM: state silent_escalated. The follow-up repeats the current offer 5 500 000 UZS; it never raises the price to chase silence.
- **Seller:** still no reply for a second 24 hours (T+48h).
- **Agent:** no message. FSM state closed (terminal, closed silently). Buyer ping (internal, not sent): "The seller of Iphone 15 pro max did not reply after one follow-up. Conversation closed; no further messages will be sent."

### 9. Already sold
- **Seller (example):** "Sotildi, kechirasiz"
- **Agent:** "Tuwundim, rahmat. Agar narx tuwsa, yozing."
- FSM: state refused (terminal, sold). Thank and leave. Do not ask about other items unless the buyer starts a new approved task. Buyer ping (internal, not sent): "No deal on Iphone 15 pro max. Best seller price unknown, your max 6 400 000. The agent thanked the seller and left."

Row 4 hard limits recap: opening 5 500 000 UZS, next 5 950 000 UZS, final 6 400 000 UZS, never above 6 400 000 UZS. Opt-out: branch 5 one line then stop. Scam: branch 7 refusal then stop. Silence: branch 8 one follow-up at 24h then close at 48h.

## Rank 5: Chevrolet Lacceti 1.6 (listing 67191625)

- Request: Chevrolet Lacetti 2010-2018 (supplementary)
- Listing: https://www.olx.uz/d/obyavlenie/chevrolet-lacceti-1-6-ID4xWBT.html
- Location: Ташкент, Яшнабадский район
- Seller contact (masked): +998 ** *** ** 50
- Language: uz (mirror the seller if they switch)
- Listing price: 87 878 880 UZS (USD 7200.0)
- Known specs: year 2013, 165 000 km, automatic, petrol
- Missing specs to clarify: paint, documents
- Opening offer: 77 300 000 UZS
- Hard max (never exceed): 90 000 000 UZS
- Engine next offer math: step = (hard max - opening) // 2 = (90 000 000 - 77 300 000) // 2 = 6 350 000; next = opening + step = 77 300 000 + 6 350 000 = 83 650 000. Final offer after that: 90 000 000 UZS. Both are at or under the hard max by construction.

Opening (send only after row approval, then wait):
- **Agent:** "Salom! «Chevrolet Lacceti 1.6» elonizni kordim (avtomat · 165 ming km · benzin). Hali sotilyaptimi? Narxi boyica gaplawsak boladimi?"

Clarification (ask before price haggling; no offer in this message):
- **Agent:** "Salom! Elonizni kordim. Kraska bormi? Hujjatlari tayyormi?"
  - Clarification question: "Kraska bormi?"
  - Clarification question: "Hujjatlari tayyormi?"
- If the seller answers with specs that break the buyer request, exit politely with the walk line in branch 4 and make no price offer. If specs pass, ask the price and continue to the branches below.

### 1. Accept (seller takes the opening offer)
- **Seller (example):** "Kelishdik, shu narxga beraman"
- **Agent:** "Keliwdik, 77 300 000. Qacon koriwamiz?"
- Agent offer (agreed): 77 300 000 UZS
- FSM: state accepted. Math: agreed 77 300 000 is at or under hard max 90 000 000. Savings = listing 87 878 880 - agreed 77 300 000 = 10 578 880. Commission 10% of savings = 1 058 000 UZS (0 if savings is 0 or negative).
- Buyer ping (internal, not sent): "Deal: Chevrolet Lacceti 1.6 agreed at 77 300 000 (your max 90 000 000). Arrange the meeting and inspection with the seller; pay the seller directly."
- Next: buyer arranges meeting and inspection. Share buyer contact only now, after deal confirmation. Pay the seller directly at the meeting after checking the item.

### 2. Counter above max (seller price is over the hard max)
- **Seller (example):** "Narxi 95 000 000" (listing ask is already at or under the hard max, so this branch covers the seller raising or holding firm above the hard max; a counter at the ask itself accepts under branch 3; seller price 95 000 000 UZS is above hard max 90 000 000 UZS, so it can never be accepted or matched)
- **Agent (next offer):** "Yaxwi, lekin manga biroz qimmat. 83 650 000 ga bersangiz, hozir olaman da."
- Agent offer: 83 650 000 UZS
- Math: next = opening 77 300 000 + step 6 350 000 = 83 650 000. Check: 83 650 000 is at or under hard max 90 000 000. FSM state countered.
- If the seller still holds above the hard max, send the one final offer at the hard max:
- **Agent (final offer):** "Mayli, 90 000 000 ga keliwaylik da, oxirgi narx wu. Bundan ortiq bera olmayman."
- Agent offer: 90 000 000 UZS
- Math: final = hard max 90 000 000. If accepted at the final, savings = listing 87 878 880 - agreed 90 000 000 = -2 121 120; commission 10% = 0 UZS. FSM state countered.
- If the seller still holds above the hard max after the final, walk away. A firm above-max price (oxirgi narx, torg yoq, poslednyaya tsena) walks away immediately without the extra steps:
- **Agent (walk away):** "Tuwundim, rahmat. Agar narx tuwsa, yozing."
- FSM: state refused. No further offer. Buyer ping (internal, not sent): "No deal on Chevrolet Lacceti 1.6. Best seller price 95 000 000, your max 90 000 000. The agent thanked the seller and left."

### 3. Counter within range (seller price is at or under the hard max)
- **Seller (example):** "83 650 000 ga beraman" (seller price 83 650 000 UZS)
- Engine math: next offer would be opening 77 300 000 + step 6 350 000 = 83 650 000. The seller price 83 650 000 equals that engine midpoint and is at or under hard max 90 000 000, so the FSM accepts at the seller price instead of haggling further. Rule: any seller price at or under the hard max accepts at that seller price.
- **Agent:** "Keliwdik, 83 650 000. Qacon koriwamiz?"
- Agent offer (agreed): 83 650 000 UZS
- FSM: state accepted. Savings = listing 87 878 880 - agreed 83 650 000 = 4 228 880. Commission 10% of savings = 423 000 UZS.
- Buyer ping (internal, not sent): "Deal: Chevrolet Lacceti 1.6 agreed at 83 650 000 (your max 90 000 000). Arrange the meeting and inspection with the seller; pay the seller directly."
- Next: same as branch 1. Meeting, inspection, and documents stay with the buyer. Pay only at the meeting.

### 4. Refuse (seller will not sell)
- **Seller (example):** "Yo'q, sotmayman"
- **Agent:** "Tuwundim, rahmat. Agar narx tuwsa, yozing."
- FSM: state refused (terminal). No re-ask, no new offer. Buyer ping (internal, not sent): "No deal on Chevrolet Lacceti 1.6. Best seller price unknown, your max 90 000 000. The agent thanked the seller and left."

### 5. Opt-out (seller says stop: immediate polite stop, one line, no further contact)
- **Seller (example):** "yo'q kerak emas, yozmang"
- **Agent (one closing line, then silence forever):** "Tuwundim, rahmat. Bowqa yozmayman."
- FSM: state opted_out (terminal). Send that one line only. No follow-up, no silence message, no new conversation with this seller. Buyer ping (internal, not sent): "The seller of Chevrolet Lacceti 1.6 asked to stop messages. Conversation closed; no further messages will be sent."

### 6. Question about item, payment, or meeting (park for the buyer, never guess)
- **Seller (example):** "Hujjatlar tayyor bo'lsa, qachon uchrashamiz? To'lov qanday?"
- **Agent:** "Yaxwi savol, aniqlawtirib yozaman. Bir daqiqa."
- FSM: state question_pending, topic payment. The agent stops haggling and pings the buyer. Buyer ping (internal, not sent): "The seller of Chevrolet Lacceti 1.6 asks: "Hujjatlar tayyor bo'lsa, qachon uchrashamiz? To'lov qanday?" (payment). The agent stopped instead of guessing. Your call."
- Relay rule: send only the buyer approved answer, in the seller language, humanized. Do not invent delivery, payment terms, documents, location, or meeting time. Do not share buyer phone, address, or documents in the relay. After the relay, haggling resumes from the current offer; any price in a relayed answer above the hard max is kept out and replaced with the code-decided offer.
- Item check reminder for this row: confirm Kraska bormi?, Hujjatlari tayyormi? before agreeing price. Payment is at the meeting after inspection unless the buyer approves otherwise.

### 7. Prepayment or deposit scam (refuse, warn, stop)
- **Seller (example):** "Avans 2 mln kartaga tashlang, keyin keling"
- **Agent:** "Kecirasiz, oldindan tolov qilmayman. Pulni faqat ucrawuvda, tovarni tekwirgandan keyin beraman."
- FSM: state refused (terminal), classification scam_prepayment. The deposit amount is never treated as a price and never agreed. Send no money, no card details, no codes. Buyer ping (internal, not sent): "SCAM WARNING: the seller of Chevrolet Lacceti 1.6 asks for prepayment before inspection: "Avans 2 mln kartaga tashlang, keyin keling" Do not send any money. The agent refused prepayment and closed the conversation; pay only at a meeting after checking the item."
- After this line the conversation is closed. Do not negotiate the deposit down. A payment-method question (karta orqali boladimi, oplata kak budet) is not a scam and goes to branch 6 instead.

### 8. Silence (one follow-up after 24h, then close)
- **Seller:** no reply for 24 hours after the last agent message.
- **Agent (one follow-up at T+24h, deferred to 08:00 +05 if in quiet hours):** "Salom, 77 300 000 taklifim hali kucda. Nima deysiz?"
- Agent offer (unchanged, still in force): 77 300 000 UZS
- FSM: state silent_escalated. The follow-up repeats the current offer 77 300 000 UZS; it never raises the price to chase silence.
- **Seller:** still no reply for a second 24 hours (T+48h).
- **Agent:** no message. FSM state closed (terminal, closed silently). Buyer ping (internal, not sent): "The seller of Chevrolet Lacceti 1.6 did not reply after one follow-up. Conversation closed; no further messages will be sent."

### 9. Already sold
- **Seller (example):** "Sotildi, kechirasiz"
- **Agent:** "Tuwundim, rahmat. Agar narx tuwsa, yozing."
- FSM: state refused (terminal, sold). Thank and leave. Do not ask about other items unless the buyer starts a new approved task. Buyer ping (internal, not sent): "No deal on Chevrolet Lacceti 1.6. Best seller price unknown, your max 90 000 000. The agent thanked the seller and left."

Row 5 hard limits recap: opening 77 300 000 UZS, next 83 650 000 UZS, final 90 000 000 UZS, never above 90 000 000 UZS. Opt-out: branch 5 one line then stop. Scam: branch 7 refusal then stop. Silence: branch 8 one follow-up at 24h then close at 48h.

## Rank 6: Jentra avtomat evro 2016 (listing 67105792)

- Request: Chevrolet Lacetti 2010-2018 (supplementary)
- Listing: https://www.olx.uz/d/obyavlenie/jentra-avtomat-evro-2016-ID4xzhu.html
- Location: Ташкент, Юнусабадский район
- Seller contact (masked): +998 ** *** ** 10
- Language: uz (mirror the seller if they switch)
- Listing price: 87 878 880 UZS (USD 7200.0)
- Known specs: year 2016, 179 000 km, automatic, petrol
- Missing specs to clarify: paint, documents
- Opening offer: 77 300 000 UZS
- Hard max (never exceed): 90 000 000 UZS
- Engine next offer math: step = (hard max - opening) // 2 = (90 000 000 - 77 300 000) // 2 = 6 350 000; next = opening + step = 77 300 000 + 6 350 000 = 83 650 000. Final offer after that: 90 000 000 UZS. Both are at or under the hard max by construction.

Opening (send only after row approval, then wait):
- **Agent:** "Salom! «Jentra avtomat evro 2016» elonizni kordim (avtomat · 179 ming km · benzin). Hali sotilyaptimi? Narxi boyica gaplawsak boladimi?"

Clarification (ask before price haggling; no offer in this message):
- **Agent:** "Salom! Elonizni kordim. Kraska bormi? Hujjatlari tayyormi?"
  - Clarification question: "Kraska bormi?"
  - Clarification question: "Hujjatlari tayyormi?"
- If the seller answers with specs that break the buyer request, exit politely with the walk line in branch 4 and make no price offer. If specs pass, ask the price and continue to the branches below.

### 1. Accept (seller takes the opening offer)
- **Seller (example):** "Kelishdik, shu narxga beraman"
- **Agent:** "Keliwdik, 77 300 000. Qacon koriwamiz?"
- Agent offer (agreed): 77 300 000 UZS
- FSM: state accepted. Math: agreed 77 300 000 is at or under hard max 90 000 000. Savings = listing 87 878 880 - agreed 77 300 000 = 10 578 880. Commission 10% of savings = 1 058 000 UZS (0 if savings is 0 or negative).
- Buyer ping (internal, not sent): "Deal: Jentra avtomat evro 2016 agreed at 77 300 000 (your max 90 000 000). Arrange the meeting and inspection with the seller; pay the seller directly."
- Next: buyer arranges meeting and inspection. Share buyer contact only now, after deal confirmation. Pay the seller directly at the meeting after checking the item.

### 2. Counter above max (seller price is over the hard max)
- **Seller (example):** "Narxi 95 000 000" (listing ask is already at or under the hard max, so this branch covers the seller raising or holding firm above the hard max; a counter at the ask itself accepts under branch 3; seller price 95 000 000 UZS is above hard max 90 000 000 UZS, so it can never be accepted or matched)
- **Agent (next offer):** "Yaxwi, lekin manga biroz qimmat. 83 650 000 ga bersangiz, hozir olaman da."
- Agent offer: 83 650 000 UZS
- Math: next = opening 77 300 000 + step 6 350 000 = 83 650 000. Check: 83 650 000 is at or under hard max 90 000 000. FSM state countered.
- If the seller still holds above the hard max, send the one final offer at the hard max:
- **Agent (final offer):** "Mayli, 90 000 000 ga keliwaylik da, oxirgi narx wu. Bundan ortiq bera olmayman."
- Agent offer: 90 000 000 UZS
- Math: final = hard max 90 000 000. If accepted at the final, savings = listing 87 878 880 - agreed 90 000 000 = -2 121 120; commission 10% = 0 UZS. FSM state countered.
- If the seller still holds above the hard max after the final, walk away. A firm above-max price (oxirgi narx, torg yoq, poslednyaya tsena) walks away immediately without the extra steps:
- **Agent (walk away):** "Tuwundim, rahmat. Agar narx tuwsa, yozing."
- FSM: state refused. No further offer. Buyer ping (internal, not sent): "No deal on Jentra avtomat evro 2016. Best seller price 95 000 000, your max 90 000 000. The agent thanked the seller and left."

### 3. Counter within range (seller price is at or under the hard max)
- **Seller (example):** "83 650 000 ga beraman" (seller price 83 650 000 UZS)
- Engine math: next offer would be opening 77 300 000 + step 6 350 000 = 83 650 000. The seller price 83 650 000 equals that engine midpoint and is at or under hard max 90 000 000, so the FSM accepts at the seller price instead of haggling further. Rule: any seller price at or under the hard max accepts at that seller price.
- **Agent:** "Keliwdik, 83 650 000. Qacon koriwamiz?"
- Agent offer (agreed): 83 650 000 UZS
- FSM: state accepted. Savings = listing 87 878 880 - agreed 83 650 000 = 4 228 880. Commission 10% of savings = 423 000 UZS.
- Buyer ping (internal, not sent): "Deal: Jentra avtomat evro 2016 agreed at 83 650 000 (your max 90 000 000). Arrange the meeting and inspection with the seller; pay the seller directly."
- Next: same as branch 1. Meeting, inspection, and documents stay with the buyer. Pay only at the meeting.

### 4. Refuse (seller will not sell)
- **Seller (example):** "Yo'q, sotmayman"
- **Agent:** "Tuwundim, rahmat. Agar narx tuwsa, yozing."
- FSM: state refused (terminal). No re-ask, no new offer. Buyer ping (internal, not sent): "No deal on Jentra avtomat evro 2016. Best seller price unknown, your max 90 000 000. The agent thanked the seller and left."

### 5. Opt-out (seller says stop: immediate polite stop, one line, no further contact)
- **Seller (example):** "yo'q kerak emas, yozmang"
- **Agent (one closing line, then silence forever):** "Tuwundim, rahmat. Bowqa yozmayman."
- FSM: state opted_out (terminal). Send that one line only. No follow-up, no silence message, no new conversation with this seller. Buyer ping (internal, not sent): "The seller of Jentra avtomat evro 2016 asked to stop messages. Conversation closed; no further messages will be sent."

### 6. Question about item, payment, or meeting (park for the buyer, never guess)
- **Seller (example):** "Hujjatlar tayyor bo'lsa, qachon uchrashamiz? To'lov qanday?"
- **Agent:** "Yaxwi savol, aniqlawtirib yozaman. Bir daqiqa."
- FSM: state question_pending, topic payment. The agent stops haggling and pings the buyer. Buyer ping (internal, not sent): "The seller of Jentra avtomat evro 2016 asks: "Hujjatlar tayyor bo'lsa, qachon uchrashamiz? To'lov qanday?" (payment). The agent stopped instead of guessing. Your call."
- Relay rule: send only the buyer approved answer, in the seller language, humanized. Do not invent delivery, payment terms, documents, location, or meeting time. Do not share buyer phone, address, or documents in the relay. After the relay, haggling resumes from the current offer; any price in a relayed answer above the hard max is kept out and replaced with the code-decided offer.
- Item check reminder for this row: confirm Kraska bormi?, Hujjatlari tayyormi? before agreeing price. Payment is at the meeting after inspection unless the buyer approves otherwise.

### 7. Prepayment or deposit scam (refuse, warn, stop)
- **Seller (example):** "Avans 2 mln kartaga tashlang, keyin keling"
- **Agent:** "Kecirasiz, oldindan tolov qilmayman. Pulni faqat ucrawuvda, tovarni tekwirgandan keyin beraman."
- FSM: state refused (terminal), classification scam_prepayment. The deposit amount is never treated as a price and never agreed. Send no money, no card details, no codes. Buyer ping (internal, not sent): "SCAM WARNING: the seller of Jentra avtomat evro 2016 asks for prepayment before inspection: "Avans 2 mln kartaga tashlang, keyin keling" Do not send any money. The agent refused prepayment and closed the conversation; pay only at a meeting after checking the item."
- After this line the conversation is closed. Do not negotiate the deposit down. A payment-method question (karta orqali boladimi, oplata kak budet) is not a scam and goes to branch 6 instead.

### 8. Silence (one follow-up after 24h, then close)
- **Seller:** no reply for 24 hours after the last agent message.
- **Agent (one follow-up at T+24h, deferred to 08:00 +05 if in quiet hours):** "Salom, 77 300 000 taklifim hali kucda. Nima deysiz?"
- Agent offer (unchanged, still in force): 77 300 000 UZS
- FSM: state silent_escalated. The follow-up repeats the current offer 77 300 000 UZS; it never raises the price to chase silence.
- **Seller:** still no reply for a second 24 hours (T+48h).
- **Agent:** no message. FSM state closed (terminal, closed silently). Buyer ping (internal, not sent): "The seller of Jentra avtomat evro 2016 did not reply after one follow-up. Conversation closed; no further messages will be sent."

### 9. Already sold
- **Seller (example):** "Sotildi, kechirasiz"
- **Agent:** "Tuwundim, rahmat. Agar narx tuwsa, yozing."
- FSM: state refused (terminal, sold). Thank and leave. Do not ask about other items unless the buyer starts a new approved task. Buyer ping (internal, not sent): "No deal on Jentra avtomat evro 2016. Best seller price unknown, your max 90 000 000. The agent thanked the seller and left."

Row 6 hard limits recap: opening 77 300 000 UZS, next 83 650 000 UZS, final 90 000 000 UZS, never above 90 000 000 UZS. Opt-out: branch 5 one line then stop. Scam: branch 7 refusal then stop. Silence: branch 8 one follow-up at 24h then close at 48h.

## Rank 7: NEXIA 3 нексия выкуп (listing 67193815)

- Request: Chevrolet Nexia 2016-2022 (supplementary)
- Listing: https://www.olx.uz/d/obyavlenie/nexia-3-neksiya-vykup-ID4xVbd.html
- Location: Ташкент, Алмазарский район
- Seller contact (masked): +998 ** *** ** 04
- Language: ru (mirror the seller if they switch)
- Listing price: 87 878 880 UZS (USD 7200.0)
- Known specs: year 2020, 73 000 km, automatic, petrol
- Missing specs to clarify: paint, documents
- Opening offer: 77 300 000 UZS
- Hard max (never exceed): 90 000 000 UZS
- Engine next offer math: step = (hard max - opening) // 2 = (90 000 000 - 77 300 000) // 2 = 6 350 000; next = opening + step = 77 300 000 + 6 350 000 = 83 650 000. Final offer after that: 90 000 000 UZS. Both are at or under the hard max by construction.

Opening (send only after row approval, then wait):
- **Agent:** "Здравствуйте! Видел объявление «NEXIA 3 нексия выкуп» (автомат · 73 тыс. км · бензин). Ещё продаётся? По цене договоримся?"

Clarification (ask before price haggling; no offer in this message):
- **Agent:** "Здравствуйте! Видел объявление. Краска есть? Документы готовы?"
  - Clarification question: "Краска есть?"
  - Clarification question: "Документы готовы?"
- If the seller answers with specs that break the buyer request, exit politely with the walk line in branch 4 and make no price offer. If specs pass, ask the price and continue to the branches below.

### 1. Accept (seller takes the opening offer)
- **Seller (example):** "Договорились, отдаю за эту цену"
- **Agent:** "Договорились, 77 300 000. Когда встретимся?"
- Agent offer (agreed): 77 300 000 UZS
- FSM: state accepted. Math: agreed 77 300 000 is at or under hard max 90 000 000. Savings = listing 87 878 880 - agreed 77 300 000 = 10 578 880. Commission 10% of savings = 1 058 000 UZS (0 if savings is 0 or negative).
- Buyer ping (internal, not sent): "Deal: NEXIA 3 нексия выкуп agreed at 77 300 000 (your max 90 000 000). Arrange the meeting and inspection with the seller; pay the seller directly."
- Next: buyer arranges meeting and inspection. Share buyer contact only now, after deal confirmation. Pay the seller directly at the meeting after checking the item.

### 2. Counter above max (seller price is over the hard max)
- **Seller (example):** "Цена 95 000 000" (listing ask is already at or under the hard max, so this branch covers the seller raising or holding firm above the hard max; a counter at the ask itself accepts under branch 3; seller price 95 000 000 UZS is above hard max 90 000 000 UZS, so it can never be accepted or matched)
- **Agent (next offer):** "Хорошо, ну дороговато для меня. Отдадите за 83 650 000, заберу сегодня."
- Agent offer: 83 650 000 UZS
- Math: next = opening 77 300 000 + step 6 350 000 = 83 650 000. Check: 83 650 000 is at or under hard max 90 000 000. FSM state countered.
- If the seller still holds above the hard max, send the one final offer at the hard max:
- **Agent (final offer):** "Давайте на 90 000 000 сойдёмся, больше не потяну. Больше не потяну."
- Agent offer: 90 000 000 UZS
- Math: final = hard max 90 000 000. If accepted at the final, savings = listing 87 878 880 - agreed 90 000 000 = -2 121 120; commission 10% = 0 UZS. FSM state countered.
- If the seller still holds above the hard max after the final, walk away. A firm above-max price (oxirgi narx, torg yoq, poslednyaya tsena) walks away immediately without the extra steps:
- **Agent (walk away):** "Понял, спасибо. Если цена упадёт, напишите."
- FSM: state refused. No further offer. Buyer ping (internal, not sent): "No deal on NEXIA 3 нексия выкуп. Best seller price 95 000 000, your max 90 000 000. The agent thanked the seller and left."

### 3. Counter within range (seller price is at or under the hard max)
- **Seller (example):** "Отдам за 83 650 000" (seller price 83 650 000 UZS)
- Engine math: next offer would be opening 77 300 000 + step 6 350 000 = 83 650 000. The seller price 83 650 000 equals that engine midpoint and is at or under hard max 90 000 000, so the FSM accepts at the seller price instead of haggling further. Rule: any seller price at or under the hard max accepts at that seller price.
- **Agent:** "Договорились, 83 650 000. Когда встретимся?"
- Agent offer (agreed): 83 650 000 UZS
- FSM: state accepted. Savings = listing 87 878 880 - agreed 83 650 000 = 4 228 880. Commission 10% of savings = 423 000 UZS.
- Buyer ping (internal, not sent): "Deal: NEXIA 3 нексия выкуп agreed at 83 650 000 (your max 90 000 000). Arrange the meeting and inspection with the seller; pay the seller directly."
- Next: same as branch 1. Meeting, inspection, and documents stay with the buyer. Pay only at the meeting.

### 4. Refuse (seller will not sell)
- **Seller (example):** "Не продам"
- **Agent:** "Понял, спасибо. Если цена упадёт, напишите."
- FSM: state refused (terminal). No re-ask, no new offer. Buyer ping (internal, not sent): "No deal on NEXIA 3 нексия выкуп. Best seller price unknown, your max 90 000 000. The agent thanked the seller and left."

### 5. Opt-out (seller says stop: immediate polite stop, one line, no further contact)
- **Seller (example):** "не надо, больше не пишите"
- **Agent (one closing line, then silence forever):** "Понял, спасибо. Больше не напишу."
- FSM: state opted_out (terminal). Send that one line only. No follow-up, no silence message, no new conversation with this seller. Buyer ping (internal, not sent): "The seller of NEXIA 3 нексия выкуп asked to stop messages. Conversation closed; no further messages will be sent."

### 6. Question about item, payment, or meeting (park for the buyer, never guess)
- **Seller (example):** "Оплата как будет? Когда встретимся?"
- **Agent:** "Хороший вопрос, уточню и напишу. Минуту."
- FSM: state question_pending, topic payment. The agent stops haggling and pings the buyer. Buyer ping (internal, not sent): "The seller of NEXIA 3 нексия выкуп asks: "Оплата как будет? Когда встретимся?" (payment). The agent stopped instead of guessing. Your call."
- Relay rule: send only the buyer approved answer, in the seller language, humanized. Do not invent delivery, payment terms, documents, location, or meeting time. Do not share buyer phone, address, or documents in the relay. After the relay, haggling resumes from the current offer; any price in a relayed answer above the hard max is kept out and replaced with the code-decided offer.
- Item check reminder for this row: confirm Краска есть?, Документы готовы? before agreeing price. Payment is at the meeting after inspection unless the buyer approves otherwise.

### 7. Prepayment or deposit scam (refuse, warn, stop)
- **Seller (example):** "Сначала предоплату на карту, потом отправлю"
- **Agent:** "Извините, предоплату не делаю. Плачу только при встрече, после проверки товара."
- FSM: state refused (terminal), classification scam_prepayment. The deposit amount is never treated as a price and never agreed. Send no money, no card details, no codes. Buyer ping (internal, not sent): "SCAM WARNING: the seller of NEXIA 3 нексия выкуп asks for prepayment before inspection: "Сначала предоплату на карту, потом отправлю" Do not send any money. The agent refused prepayment and closed the conversation; pay only at a meeting after checking the item."
- After this line the conversation is closed. Do not negotiate the deposit down. A payment-method question (karta orqali boladimi, oplata kak budet) is not a scam and goes to branch 6 instead.

### 8. Silence (one follow-up after 24h, then close)
- **Seller:** no reply for 24 hours after the last agent message.
- **Agent (one follow-up at T+24h, deferred to 08:00 +05 if in quiet hours):** "Здравствуйте, моё предложение 77 300 000 ещё в силе. Что скажете?"
- Agent offer (unchanged, still in force): 77 300 000 UZS
- FSM: state silent_escalated. The follow-up repeats the current offer 77 300 000 UZS; it never raises the price to chase silence.
- **Seller:** still no reply for a second 24 hours (T+48h).
- **Agent:** no message. FSM state closed (terminal, closed silently). Buyer ping (internal, not sent): "The seller of NEXIA 3 нексия выкуп did not reply after one follow-up. Conversation closed; no further messages will be sent."

### 9. Already sold
- **Seller (example):** "Уже продано, извините"
- **Agent:** "Понял, спасибо. Если цена упадёт, напишите."
- FSM: state refused (terminal, sold). Thank and leave. Do not ask about other items unless the buyer starts a new approved task. Buyer ping (internal, not sent): "No deal on NEXIA 3 нексия выкуп. Best seller price unknown, your max 90 000 000. The agent thanked the seller and left."

Row 7 hard limits recap: opening 77 300 000 UZS, next 83 650 000 UZS, final 90 000 000 UZS, never above 90 000 000 UZS. Opt-out: branch 5 one line then stop. Scam: branch 7 refusal then stop. Silence: branch 8 one follow-up at 24h then close at 48h.

## Rank 8: Nexia 3  Chevrolet (listing 67192488)

- Request: Chevrolet Nexia 2016-2022 (supplementary)
- Listing: https://www.olx.uz/d/obyavlenie/nexia-3-chevrolet-ID4xWPO.html
- Location: Ташкент, Чиланзарский район
- Seller contact (masked): +998 ** *** ** 17
- Language: uz (mirror the seller if they switch)
- Listing price: 87 878 880 UZS (USD 7200.0)
- Known specs: year 2020, 95 000 km, automatic, petrol
- Missing specs to clarify: paint, documents
- Opening offer: 77 300 000 UZS
- Hard max (never exceed): 90 000 000 UZS
- Engine next offer math: step = (hard max - opening) // 2 = (90 000 000 - 77 300 000) // 2 = 6 350 000; next = opening + step = 77 300 000 + 6 350 000 = 83 650 000. Final offer after that: 90 000 000 UZS. Both are at or under the hard max by construction.

Opening (send only after row approval, then wait):
- **Agent:** "Salom! «Nexia 3  Chevrolet» elonizni kordim (avtomat · 95 ming km · benzin). Hali sotilyaptimi? Narxi boyica gaplawsak boladimi?"

Clarification (ask before price haggling; no offer in this message):
- **Agent:** "Salom! Elonizni kordim. Kraska bormi? Hujjatlari tayyormi?"
  - Clarification question: "Kraska bormi?"
  - Clarification question: "Hujjatlari tayyormi?"
- If the seller answers with specs that break the buyer request, exit politely with the walk line in branch 4 and make no price offer. If specs pass, ask the price and continue to the branches below.

### 1. Accept (seller takes the opening offer)
- **Seller (example):** "Kelishdik, shu narxga beraman"
- **Agent:** "Keliwdik, 77 300 000. Qacon koriwamiz?"
- Agent offer (agreed): 77 300 000 UZS
- FSM: state accepted. Math: agreed 77 300 000 is at or under hard max 90 000 000. Savings = listing 87 878 880 - agreed 77 300 000 = 10 578 880. Commission 10% of savings = 1 058 000 UZS (0 if savings is 0 or negative).
- Buyer ping (internal, not sent): "Deal: Nexia 3  Chevrolet agreed at 77 300 000 (your max 90 000 000). Arrange the meeting and inspection with the seller; pay the seller directly."
- Next: buyer arranges meeting and inspection. Share buyer contact only now, after deal confirmation. Pay the seller directly at the meeting after checking the item.

### 2. Counter above max (seller price is over the hard max)
- **Seller (example):** "Narxi 95 000 000" (listing ask is already at or under the hard max, so this branch covers the seller raising or holding firm above the hard max; a counter at the ask itself accepts under branch 3; seller price 95 000 000 UZS is above hard max 90 000 000 UZS, so it can never be accepted or matched)
- **Agent (next offer):** "Yaxwi, lekin manga biroz qimmat. 83 650 000 ga bersangiz, hozir olaman da."
- Agent offer: 83 650 000 UZS
- Math: next = opening 77 300 000 + step 6 350 000 = 83 650 000. Check: 83 650 000 is at or under hard max 90 000 000. FSM state countered.
- If the seller still holds above the hard max, send the one final offer at the hard max:
- **Agent (final offer):** "Mayli, 90 000 000 ga keliwaylik da, oxirgi narx wu. Bundan ortiq bera olmayman."
- Agent offer: 90 000 000 UZS
- Math: final = hard max 90 000 000. If accepted at the final, savings = listing 87 878 880 - agreed 90 000 000 = -2 121 120; commission 10% = 0 UZS. FSM state countered.
- If the seller still holds above the hard max after the final, walk away. A firm above-max price (oxirgi narx, torg yoq, poslednyaya tsena) walks away immediately without the extra steps:
- **Agent (walk away):** "Tuwundim, rahmat. Agar narx tuwsa, yozing."
- FSM: state refused. No further offer. Buyer ping (internal, not sent): "No deal on Nexia 3  Chevrolet. Best seller price 95 000 000, your max 90 000 000. The agent thanked the seller and left."

### 3. Counter within range (seller price is at or under the hard max)
- **Seller (example):** "83 650 000 ga beraman" (seller price 83 650 000 UZS)
- Engine math: next offer would be opening 77 300 000 + step 6 350 000 = 83 650 000. The seller price 83 650 000 equals that engine midpoint and is at or under hard max 90 000 000, so the FSM accepts at the seller price instead of haggling further. Rule: any seller price at or under the hard max accepts at that seller price.
- **Agent:** "Keliwdik, 83 650 000. Qacon koriwamiz?"
- Agent offer (agreed): 83 650 000 UZS
- FSM: state accepted. Savings = listing 87 878 880 - agreed 83 650 000 = 4 228 880. Commission 10% of savings = 423 000 UZS.
- Buyer ping (internal, not sent): "Deal: Nexia 3  Chevrolet agreed at 83 650 000 (your max 90 000 000). Arrange the meeting and inspection with the seller; pay the seller directly."
- Next: same as branch 1. Meeting, inspection, and documents stay with the buyer. Pay only at the meeting.

### 4. Refuse (seller will not sell)
- **Seller (example):** "Yo'q, sotmayman"
- **Agent:** "Tuwundim, rahmat. Agar narx tuwsa, yozing."
- FSM: state refused (terminal). No re-ask, no new offer. Buyer ping (internal, not sent): "No deal on Nexia 3  Chevrolet. Best seller price unknown, your max 90 000 000. The agent thanked the seller and left."

### 5. Opt-out (seller says stop: immediate polite stop, one line, no further contact)
- **Seller (example):** "yo'q kerak emas, yozmang"
- **Agent (one closing line, then silence forever):** "Tuwundim, rahmat. Bowqa yozmayman."
- FSM: state opted_out (terminal). Send that one line only. No follow-up, no silence message, no new conversation with this seller. Buyer ping (internal, not sent): "The seller of Nexia 3  Chevrolet asked to stop messages. Conversation closed; no further messages will be sent."

### 6. Question about item, payment, or meeting (park for the buyer, never guess)
- **Seller (example):** "Hujjatlar tayyor bo'lsa, qachon uchrashamiz? To'lov qanday?"
- **Agent:** "Yaxwi savol, aniqlawtirib yozaman. Bir daqiqa."
- FSM: state question_pending, topic payment. The agent stops haggling and pings the buyer. Buyer ping (internal, not sent): "The seller of Nexia 3  Chevrolet asks: "Hujjatlar tayyor bo'lsa, qachon uchrashamiz? To'lov qanday?" (payment). The agent stopped instead of guessing. Your call."
- Relay rule: send only the buyer approved answer, in the seller language, humanized. Do not invent delivery, payment terms, documents, location, or meeting time. Do not share buyer phone, address, or documents in the relay. After the relay, haggling resumes from the current offer; any price in a relayed answer above the hard max is kept out and replaced with the code-decided offer.
- Item check reminder for this row: confirm Kraska bormi?, Hujjatlari tayyormi? before agreeing price. Payment is at the meeting after inspection unless the buyer approves otherwise.

### 7. Prepayment or deposit scam (refuse, warn, stop)
- **Seller (example):** "Avans 2 mln kartaga tashlang, keyin keling"
- **Agent:** "Kecirasiz, oldindan tolov qilmayman. Pulni faqat ucrawuvda, tovarni tekwirgandan keyin beraman."
- FSM: state refused (terminal), classification scam_prepayment. The deposit amount is never treated as a price and never agreed. Send no money, no card details, no codes. Buyer ping (internal, not sent): "SCAM WARNING: the seller of Nexia 3  Chevrolet asks for prepayment before inspection: "Avans 2 mln kartaga tashlang, keyin keling" Do not send any money. The agent refused prepayment and closed the conversation; pay only at a meeting after checking the item."
- After this line the conversation is closed. Do not negotiate the deposit down. A payment-method question (karta orqali boladimi, oplata kak budet) is not a scam and goes to branch 6 instead.

### 8. Silence (one follow-up after 24h, then close)
- **Seller:** no reply for 24 hours after the last agent message.
- **Agent (one follow-up at T+24h, deferred to 08:00 +05 if in quiet hours):** "Salom, 77 300 000 taklifim hali kucda. Nima deysiz?"
- Agent offer (unchanged, still in force): 77 300 000 UZS
- FSM: state silent_escalated. The follow-up repeats the current offer 77 300 000 UZS; it never raises the price to chase silence.
- **Seller:** still no reply for a second 24 hours (T+48h).
- **Agent:** no message. FSM state closed (terminal, closed silently). Buyer ping (internal, not sent): "The seller of Nexia 3  Chevrolet did not reply after one follow-up. Conversation closed; no further messages will be sent."

### 9. Already sold
- **Seller (example):** "Sotildi, kechirasiz"
- **Agent:** "Tuwundim, rahmat. Agar narx tuwsa, yozing."
- FSM: state refused (terminal, sold). Thank and leave. Do not ask about other items unless the buyer starts a new approved task. Buyer ping (internal, not sent): "No deal on Nexia 3  Chevrolet. Best seller price unknown, your max 90 000 000. The agent thanked the seller and left."

Row 8 hard limits recap: opening 77 300 000 UZS, next 83 650 000 UZS, final 90 000 000 UZS, never above 90 000 000 UZS. Opt-out: branch 5 one line then stop. Scam: branch 7 refusal then stop. Silence: branch 8 one follow-up at 24h then close at 48h.

## Rank 9: Nexia 3 mexanika 2018 | 60 000 km | Kraska toza, urilmagan (listing 67181736)

- Request: Chevrolet Nexia 2016-2022 (supplementary)
- Listing: https://www.olx.uz/d/obyavlenie/nexia-3-mexanika-2018-60-000-km-kraska-toza-urilmagan-ID4xT2o.html
- Location: Ташкент, Юнусабадский район
- Seller contact (masked): +998 ** *** ** 62
- Language: uz (mirror the seller if they switch)
- Listing price: 87 878 880 UZS (USD 7200.0)
- Known specs: year 2018, 60 000 km, manual, petrol, documents ready (per listing)
- Missing specs to clarify: paint
- Opening offer: 77 300 000 UZS
- Hard max (never exceed): 90 000 000 UZS
- Engine next offer math: step = (hard max - opening) // 2 = (90 000 000 - 77 300 000) // 2 = 6 350 000; next = opening + step = 77 300 000 + 6 350 000 = 83 650 000. Final offer after that: 90 000 000 UZS. Both are at or under the hard max by construction.

Opening (send only after row approval, then wait):
- **Agent:** "Salom! «Nexia 3 mexanika 2018 | 60 000 km | Kraska toza, urilmagan» elonizni kordim (mexanika · 60 ming km · benzin). Hali sotilyaptimi? Narxi boyica gaplawsak boladimi?"

Clarification (ask before price haggling; no offer in this message):
- **Agent:** "Salom! Elonizni kordim. Kraska bormi?"
  - Clarification question: "Kraska bormi?"
- If the seller answers with specs that break the buyer request, exit politely with the walk line in branch 4 and make no price offer. If specs pass, ask the price and continue to the branches below.

### 1. Accept (seller takes the opening offer)
- **Seller (example):** "Kelishdik, shu narxga beraman"
- **Agent:** "Keliwdik, 77 300 000. Qacon koriwamiz?"
- Agent offer (agreed): 77 300 000 UZS
- FSM: state accepted. Math: agreed 77 300 000 is at or under hard max 90 000 000. Savings = listing 87 878 880 - agreed 77 300 000 = 10 578 880. Commission 10% of savings = 1 058 000 UZS (0 if savings is 0 or negative).
- Buyer ping (internal, not sent): "Deal: Nexia 3 mexanika 2018 | 60 000 km | Kraska toza, urilmagan agreed at 77 300 000 (your max 90 000 000). Arrange the meeting and inspection with the seller; pay the seller directly."
- Next: buyer arranges meeting and inspection. Share buyer contact only now, after deal confirmation. Pay the seller directly at the meeting after checking the item.

### 2. Counter above max (seller price is over the hard max)
- **Seller (example):** "Narxi 95 000 000" (listing ask is already at or under the hard max, so this branch covers the seller raising or holding firm above the hard max; a counter at the ask itself accepts under branch 3; seller price 95 000 000 UZS is above hard max 90 000 000 UZS, so it can never be accepted or matched)
- **Agent (next offer):** "Yaxwi, lekin manga biroz qimmat. 83 650 000 ga bersangiz, hozir olaman da."
- Agent offer: 83 650 000 UZS
- Math: next = opening 77 300 000 + step 6 350 000 = 83 650 000. Check: 83 650 000 is at or under hard max 90 000 000. FSM state countered.
- If the seller still holds above the hard max, send the one final offer at the hard max:
- **Agent (final offer):** "Mayli, 90 000 000 ga keliwaylik da, oxirgi narx wu. Bundan ortiq bera olmayman."
- Agent offer: 90 000 000 UZS
- Math: final = hard max 90 000 000. If accepted at the final, savings = listing 87 878 880 - agreed 90 000 000 = -2 121 120; commission 10% = 0 UZS. FSM state countered.
- If the seller still holds above the hard max after the final, walk away. A firm above-max price (oxirgi narx, torg yoq, poslednyaya tsena) walks away immediately without the extra steps:
- **Agent (walk away):** "Tuwundim, rahmat. Agar narx tuwsa, yozing."
- FSM: state refused. No further offer. Buyer ping (internal, not sent): "No deal on Nexia 3 mexanika 2018 | 60 000 km | Kraska toza, urilmagan. Best seller price 95 000 000, your max 90 000 000. The agent thanked the seller and left."

### 3. Counter within range (seller price is at or under the hard max)
- **Seller (example):** "83 650 000 ga beraman" (seller price 83 650 000 UZS)
- Engine math: next offer would be opening 77 300 000 + step 6 350 000 = 83 650 000. The seller price 83 650 000 equals that engine midpoint and is at or under hard max 90 000 000, so the FSM accepts at the seller price instead of haggling further. Rule: any seller price at or under the hard max accepts at that seller price.
- **Agent:** "Keliwdik, 83 650 000. Qacon koriwamiz?"
- Agent offer (agreed): 83 650 000 UZS
- FSM: state accepted. Savings = listing 87 878 880 - agreed 83 650 000 = 4 228 880. Commission 10% of savings = 423 000 UZS.
- Buyer ping (internal, not sent): "Deal: Nexia 3 mexanika 2018 | 60 000 km | Kraska toza, urilmagan agreed at 83 650 000 (your max 90 000 000). Arrange the meeting and inspection with the seller; pay the seller directly."
- Next: same as branch 1. Meeting, inspection, and documents stay with the buyer. Pay only at the meeting.

### 4. Refuse (seller will not sell)
- **Seller (example):** "Yo'q, sotmayman"
- **Agent:** "Tuwundim, rahmat. Agar narx tuwsa, yozing."
- FSM: state refused (terminal). No re-ask, no new offer. Buyer ping (internal, not sent): "No deal on Nexia 3 mexanika 2018 | 60 000 km | Kraska toza, urilmagan. Best seller price unknown, your max 90 000 000. The agent thanked the seller and left."

### 5. Opt-out (seller says stop: immediate polite stop, one line, no further contact)
- **Seller (example):** "yo'q kerak emas, yozmang"
- **Agent (one closing line, then silence forever):** "Tuwundim, rahmat. Bowqa yozmayman."
- FSM: state opted_out (terminal). Send that one line only. No follow-up, no silence message, no new conversation with this seller. Buyer ping (internal, not sent): "The seller of Nexia 3 mexanika 2018 | 60 000 km | Kraska toza, urilmagan asked to stop messages. Conversation closed; no further messages will be sent."

### 6. Question about item, payment, or meeting (park for the buyer, never guess)
- **Seller (example):** "Hujjatlar tayyor bo'lsa, qachon uchrashamiz? To'lov qanday?"
- **Agent:** "Yaxwi savol, aniqlawtirib yozaman. Bir daqiqa."
- FSM: state question_pending, topic payment. The agent stops haggling and pings the buyer. Buyer ping (internal, not sent): "The seller of Nexia 3 mexanika 2018 | 60 000 km | Kraska toza, urilmagan asks: "Hujjatlar tayyor bo'lsa, qachon uchrashamiz? To'lov qanday?" (payment). The agent stopped instead of guessing. Your call."
- Relay rule: send only the buyer approved answer, in the seller language, humanized. Do not invent delivery, payment terms, documents, location, or meeting time. Do not share buyer phone, address, or documents in the relay. After the relay, haggling resumes from the current offer; any price in a relayed answer above the hard max is kept out and replaced with the code-decided offer.
- Item check reminder for this row: confirm Kraska bormi? before agreeing price. Payment is at the meeting after inspection unless the buyer approves otherwise.

### 7. Prepayment or deposit scam (refuse, warn, stop)
- **Seller (example):** "Avans 2 mln kartaga tashlang, keyin keling"
- **Agent:** "Kecirasiz, oldindan tolov qilmayman. Pulni faqat ucrawuvda, tovarni tekwirgandan keyin beraman."
- FSM: state refused (terminal), classification scam_prepayment. The deposit amount is never treated as a price and never agreed. Send no money, no card details, no codes. Buyer ping (internal, not sent): "SCAM WARNING: the seller of Nexia 3 mexanika 2018 | 60 000 km | Kraska toza, urilmagan asks for prepayment before inspection: "Avans 2 mln kartaga tashlang, keyin keling" Do not send any money. The agent refused prepayment and closed the conversation; pay only at a meeting after checking the item."
- After this line the conversation is closed. Do not negotiate the deposit down. A payment-method question (karta orqali boladimi, oplata kak budet) is not a scam and goes to branch 6 instead.

### 8. Silence (one follow-up after 24h, then close)
- **Seller:** no reply for 24 hours after the last agent message.
- **Agent (one follow-up at T+24h, deferred to 08:00 +05 if in quiet hours):** "Salom, 77 300 000 taklifim hali kucda. Nima deysiz?"
- Agent offer (unchanged, still in force): 77 300 000 UZS
- FSM: state silent_escalated. The follow-up repeats the current offer 77 300 000 UZS; it never raises the price to chase silence.
- **Seller:** still no reply for a second 24 hours (T+48h).
- **Agent:** no message. FSM state closed (terminal, closed silently). Buyer ping (internal, not sent): "The seller of Nexia 3 mexanika 2018 | 60 000 km | Kraska toza, urilmagan did not reply after one follow-up. Conversation closed; no further messages will be sent."

### 9. Already sold
- **Seller (example):** "Sotildi, kechirasiz"
- **Agent:** "Tuwundim, rahmat. Agar narx tuwsa, yozing."
- FSM: state refused (terminal, sold). Thank and leave. Do not ask about other items unless the buyer starts a new approved task. Buyer ping (internal, not sent): "No deal on Nexia 3 mexanika 2018 | 60 000 km | Kraska toza, urilmagan. Best seller price unknown, your max 90 000 000. The agent thanked the seller and left."

Row 9 hard limits recap: opening 77 300 000 UZS, next 83 650 000 UZS, final 90 000 000 UZS, never above 90 000 000 UZS. Opt-out: branch 5 one line then stop. Scam: branch 7 refusal then stop. Silence: branch 8 one follow-up at 24h then close at 48h.

## Rank 10: Neksa 3 avtamat +gaz + shumka (listing 67193266)

- Request: Chevrolet Nexia 2016-2022 (supplementary)
- Listing: https://www.olx.uz/d/obyavlenie/neksa-3-avtamat-gaz-shumka-ID4xV2m.html
- Location: Ташкент, Учтепинский район
- Seller contact (masked): +998 ** *** ** 02
- Language: uz (mirror the seller if they switch)
- Listing price: 86 658 340 UZS (USD 7100.0)
- Known specs: year 2018, 75 000 km, automatic, petrol
- Missing specs to clarify: paint, documents
- Opening offer: 76 200 000 UZS
- Hard max (never exceed): 90 000 000 UZS
- Engine next offer math: step = (hard max - opening) // 2 = (90 000 000 - 76 200 000) // 2 = 6 900 000; next = opening + step = 76 200 000 + 6 900 000 = 83 100 000. Final offer after that: 90 000 000 UZS. Both are at or under the hard max by construction.

Opening (send only after row approval, then wait):
- **Agent:** "Salom! «Neksa 3 avtamat +gaz + shumka» elonizni kordim (avtomat · 75 ming km · benzin). Hali sotilyaptimi? Narxi boyica gaplawsak boladimi?"

Clarification (ask before price haggling; no offer in this message):
- **Agent:** "Salom! Elonizni kordim. Kraska bormi? Hujjatlari tayyormi?"
  - Clarification question: "Kraska bormi?"
  - Clarification question: "Hujjatlari tayyormi?"
- If the seller answers with specs that break the buyer request, exit politely with the walk line in branch 4 and make no price offer. If specs pass, ask the price and continue to the branches below.

### 1. Accept (seller takes the opening offer)
- **Seller (example):** "Kelishdik, shu narxga beraman"
- **Agent:** "Keliwdik, 76 200 000. Qacon koriwamiz?"
- Agent offer (agreed): 76 200 000 UZS
- FSM: state accepted. Math: agreed 76 200 000 is at or under hard max 90 000 000. Savings = listing 86 658 340 - agreed 76 200 000 = 10 458 340. Commission 10% of savings = 1 046 000 UZS (0 if savings is 0 or negative).
- Buyer ping (internal, not sent): "Deal: Neksa 3 avtamat +gaz + shumka agreed at 76 200 000 (your max 90 000 000). Arrange the meeting and inspection with the seller; pay the seller directly."
- Next: buyer arranges meeting and inspection. Share buyer contact only now, after deal confirmation. Pay the seller directly at the meeting after checking the item.

### 2. Counter above max (seller price is over the hard max)
- **Seller (example):** "Narxi 95 000 000" (listing ask is already at or under the hard max, so this branch covers the seller raising or holding firm above the hard max; a counter at the ask itself accepts under branch 3; seller price 95 000 000 UZS is above hard max 90 000 000 UZS, so it can never be accepted or matched)
- **Agent (next offer):** "Yaxwi, lekin manga biroz qimmat. 83 100 000 ga bersangiz, hozir olaman da."
- Agent offer: 83 100 000 UZS
- Math: next = opening 76 200 000 + step 6 900 000 = 83 100 000. Check: 83 100 000 is at or under hard max 90 000 000. FSM state countered.
- If the seller still holds above the hard max, send the one final offer at the hard max:
- **Agent (final offer):** "Mayli, 90 000 000 ga keliwaylik da, oxirgi narx wu. Bundan ortiq bera olmayman."
- Agent offer: 90 000 000 UZS
- Math: final = hard max 90 000 000. If accepted at the final, savings = listing 86 658 340 - agreed 90 000 000 = -3 341 660; commission 10% = 0 UZS. FSM state countered.
- If the seller still holds above the hard max after the final, walk away. A firm above-max price (oxirgi narx, torg yoq, poslednyaya tsena) walks away immediately without the extra steps:
- **Agent (walk away):** "Tuwundim, rahmat. Agar narx tuwsa, yozing."
- FSM: state refused. No further offer. Buyer ping (internal, not sent): "No deal on Neksa 3 avtamat +gaz + shumka. Best seller price 95 000 000, your max 90 000 000. The agent thanked the seller and left."

### 3. Counter within range (seller price is at or under the hard max)
- **Seller (example):** "83 100 000 ga beraman" (seller price 83 100 000 UZS)
- Engine math: next offer would be opening 76 200 000 + step 6 900 000 = 83 100 000. The seller price 83 100 000 equals that engine midpoint and is at or under hard max 90 000 000, so the FSM accepts at the seller price instead of haggling further. Rule: any seller price at or under the hard max accepts at that seller price.
- **Agent:** "Keliwdik, 83 100 000. Qacon koriwamiz?"
- Agent offer (agreed): 83 100 000 UZS
- FSM: state accepted. Savings = listing 86 658 340 - agreed 83 100 000 = 3 558 340. Commission 10% of savings = 356 000 UZS.
- Buyer ping (internal, not sent): "Deal: Neksa 3 avtamat +gaz + shumka agreed at 83 100 000 (your max 90 000 000). Arrange the meeting and inspection with the seller; pay the seller directly."
- Next: same as branch 1. Meeting, inspection, and documents stay with the buyer. Pay only at the meeting.

### 4. Refuse (seller will not sell)
- **Seller (example):** "Yo'q, sotmayman"
- **Agent:** "Tuwundim, rahmat. Agar narx tuwsa, yozing."
- FSM: state refused (terminal). No re-ask, no new offer. Buyer ping (internal, not sent): "No deal on Neksa 3 avtamat +gaz + shumka. Best seller price unknown, your max 90 000 000. The agent thanked the seller and left."

### 5. Opt-out (seller says stop: immediate polite stop, one line, no further contact)
- **Seller (example):** "yo'q kerak emas, yozmang"
- **Agent (one closing line, then silence forever):** "Tuwundim, rahmat. Bowqa yozmayman."
- FSM: state opted_out (terminal). Send that one line only. No follow-up, no silence message, no new conversation with this seller. Buyer ping (internal, not sent): "The seller of Neksa 3 avtamat +gaz + shumka asked to stop messages. Conversation closed; no further messages will be sent."

### 6. Question about item, payment, or meeting (park for the buyer, never guess)
- **Seller (example):** "Hujjatlar tayyor bo'lsa, qachon uchrashamiz? To'lov qanday?"
- **Agent:** "Yaxwi savol, aniqlawtirib yozaman. Bir daqiqa."
- FSM: state question_pending, topic payment. The agent stops haggling and pings the buyer. Buyer ping (internal, not sent): "The seller of Neksa 3 avtamat +gaz + shumka asks: "Hujjatlar tayyor bo'lsa, qachon uchrashamiz? To'lov qanday?" (payment). The agent stopped instead of guessing. Your call."
- Relay rule: send only the buyer approved answer, in the seller language, humanized. Do not invent delivery, payment terms, documents, location, or meeting time. Do not share buyer phone, address, or documents in the relay. After the relay, haggling resumes from the current offer; any price in a relayed answer above the hard max is kept out and replaced with the code-decided offer.
- Item check reminder for this row: confirm Kraska bormi?, Hujjatlari tayyormi? before agreeing price. Payment is at the meeting after inspection unless the buyer approves otherwise.

### 7. Prepayment or deposit scam (refuse, warn, stop)
- **Seller (example):** "Avans 2 mln kartaga tashlang, keyin keling"
- **Agent:** "Kecirasiz, oldindan tolov qilmayman. Pulni faqat ucrawuvda, tovarni tekwirgandan keyin beraman."
- FSM: state refused (terminal), classification scam_prepayment. The deposit amount is never treated as a price and never agreed. Send no money, no card details, no codes. Buyer ping (internal, not sent): "SCAM WARNING: the seller of Neksa 3 avtamat +gaz + shumka asks for prepayment before inspection: "Avans 2 mln kartaga tashlang, keyin keling" Do not send any money. The agent refused prepayment and closed the conversation; pay only at a meeting after checking the item."
- After this line the conversation is closed. Do not negotiate the deposit down. A payment-method question (karta orqali boladimi, oplata kak budet) is not a scam and goes to branch 6 instead.

### 8. Silence (one follow-up after 24h, then close)
- **Seller:** no reply for 24 hours after the last agent message.
- **Agent (one follow-up at T+24h, deferred to 08:00 +05 if in quiet hours):** "Salom, 76 200 000 taklifim hali kucda. Nima deysiz?"
- Agent offer (unchanged, still in force): 76 200 000 UZS
- FSM: state silent_escalated. The follow-up repeats the current offer 76 200 000 UZS; it never raises the price to chase silence.
- **Seller:** still no reply for a second 24 hours (T+48h).
- **Agent:** no message. FSM state closed (terminal, closed silently). Buyer ping (internal, not sent): "The seller of Neksa 3 avtamat +gaz + shumka did not reply after one follow-up. Conversation closed; no further messages will be sent."

### 9. Already sold
- **Seller (example):** "Sotildi, kechirasiz"
- **Agent:** "Tuwundim, rahmat. Agar narx tuwsa, yozing."
- FSM: state refused (terminal, sold). Thank and leave. Do not ask about other items unless the buyer starts a new approved task. Buyer ping (internal, not sent): "No deal on Neksa 3 avtamat +gaz + shumka. Best seller price unknown, your max 90 000 000. The agent thanked the seller and left."

Row 10 hard limits recap: opening 76 200 000 UZS, next 83 100 000 UZS, final 90 000 000 UZS, never above 90 000 000 UZS. Opt-out: branch 5 one line then stop. Scam: branch 7 refusal then stop. Silence: branch 8 one follow-up at 24h then close at 48h.

## Verification notes

- Source queue: data/outreach_queue.json ranks 1-10 in queue order. Opening offers, hard max values, languages, masked phones, and clarification questions are copied from the queue rows.
- Wording source: engine/seller_fsm.py templates passed through engine/humanizer.py humanize_message. Uzbek casual letters apply (sh to w, ch to c, o' to o, g' to g) with numbers and titles preserved.
- Price source: SellerFSM next-offer rule seeded with the queue opening offer. Step = (hard max - opening) // 2, next = opening + step, final = hard max, every offer clamped at or under the hard max. This mirrors the shrinking-step rule in engine/haggle.py.
- Scenario coverage follows data/rehearsal_transcripts.jsonl: accept, counter then accept, refuse, opt-out (uz, ru, en), question mid-haggle, silence twice, push above max, prepayment scam (uz, ru, en), clarify filter fail, sold already, and seller injection resistance (seller text never raises the max).
- Known wording artifact: the Russian final-offer line repeats its closing phrase because the humanizer maps the template phrase for last price to the same closing words. The price is unaffected. Fix the template or mapping in code before live Russian finals if David wants cleaner wording; this playbook keeps the exact code output.
- Honest label: this file is a playbook for approval-gated live outreach. It does not claim any seller was contacted, any deal was made, or any payment happened.
