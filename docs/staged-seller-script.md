# Staged seller script, night 1 test and Sunday fallback

One teammate plays the seller on a second phone or account. Send the lines in order, wait for the bot's reply each time, keep a natural 10 to 20 second pause. This is the 20:00 test tonight and the fallback on Sunday if a real seller goes silent.

Rule for the demo: if the live seller has not replied within 60 seconds, say plainly that you are switching to the recorded replay, then run the staged version. Never present a staged chat as a real seller.

## iPhone 13, Uzbek, buyer max 3 500 000

Seller sends, in order:

1. `Narxi 4 600 000`
2. `4 200 000 ga beraman, undan past yo'q`
3. `3,9 mln bo'lsa kelishamiz`
4. `Mayli, 3 450 000. Oxirgisi shu`

Expected bot path: counter near 2 625 000, concede upward in shrinking steps, accept at 3 450 000 (under the 3 500 000 max), buyer ping fires.

Parser note: line 3 tests the `3,9 mln` format on purpose. It must read as 3 900 000.

## Cobalt, Russian, buyer max 105 000 000

Seller sends, in order:

1. `Цена 125 000 000`
2. `120 млн, ниже не отдам`
3. `115 000 000, это край`
4. `112 млн и точка`

Expected bot path: counter, concede to the full 105 000 000 final offer, seller refuses, bot walks away politely and pings the buyer with the best price seen (112 000 000). This is your walk-away demo. It proves the bot never breaks the max.

## 1-room rent, Uzbek, buyer max 5 000 000 a month

Seller sends, in order:

1. `Oyiga 6 000 000`
2. `5,5 mln bo'ladi`
3. `4 950 000 ga kelishamiz`

Expected bot path: counter, concede, accept at 4 950 000, buyer ping fires.

## Handoff test, any item

Seller sends: `Yetkazib berish bormi?` or `Доставка есть?`

Expected bot path: no price reply, state HANDOFF, buyer gets a ping to decide. Use this once in the demo to show the bot stops instead of guessing.

## Tonight, 20:00 to 23:00

1. `python3 savdo_telethon.py --dry-run` on the demo laptop. All parser checks must pass.
2. Live test with the staged seller: `python3 savdo_telethon.py --item "iPhone 13" --max 3500000 --seller @teammate --lang uz`
3. Check the transcript file it writes. That file is your replay backup. Record the first clean run tonight, not Sunday.
4. Only after the staged test passes, message real public listings. One chat per seller, stop on a no.
