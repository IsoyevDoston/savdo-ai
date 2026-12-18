"""Savdo AI local demo: the 3 hackathon test items vs a simulated seller.

    python3 demo.py

No Telegram, no keys, no dependencies. Prints full transcripts and
saves them to demo-output.txt (the replay backup for the pitch).

Part 1 runs the engine templates. Part 2 runs the Gemini wording
layer with a MOCKED Gemini transport (canned human lines, no network,
no key) in Uzbek, Russian, and English, so the demo shows exactly
how live Gemini wording flows through the same guardrails.
"""

from __future__ import annotations

import os
import re

from engine import GeminiWriter, HaggleEngine, SimulatedSeller, State, fmt, run_haggle

_INTENT_BY_STATE = {
    State.COUNTER: "counter",
    State.CONCEDE: "concede",
    State.ACCEPT: "accept",
    State.WALK_AWAY: "walk",
}

# The 3 priced test items from the GO pack. Ask/floor are demo values:
# the seller starts at `ask` and never goes below `floor`.
TEST_ITEMS = [
    # item, buyer max, seller ask, seller floor, language
    ("iPhone 13", 3_500_000, 4_600_000, 3_400_000, "uz"),
    ("Cobalt", 105_000_000, 125_000_000, 112_000_000, "ru"),
    ("1-room rent", 5_000_000, 6_000_000, 4_900_000, "uz"),
]


# ------------------------------------------------------------ mocked Gemini

_FAKE_LINES = {
    "uz": {
        "open": "Assalomu alaykum aka, bu hali sotiladimi? Narxi qancha?",
        "counter": "Yaxshi ekan, lekin menga biroz qimmat. {offer} ga bersangiz, hozir olaman.",
        "concede": "Mayli, {offer} ga kelishaylik, shu oxirgi narxim.",
        "accept": "Kelishdik, {offer}. Qachon ko'rishamiz?",
        "walk": "Tushundim, rahmat. Narx tushsa yozing, olaman.",
    },
    "ru": {
        "open": "Здравствуйте, ещё продаётся? Какая цена?",
        "counter": "Хорошо, но дороговато для меня. Отдадите за {offer}? Заберу сегодня.",
        "concede": "Давайте на {offer} сойдёмся, это моя последняя цена.",
        "accept": "Договорились, {offer}. Когда можно встретиться?",
        "walk": "Понял, спасибо. Если цена снизится, напишите.",
    },
    "en": {
        "open": "Hi, is this still available? How much are you asking?",
        "counter": "That's a bit high for me. Would you take {offer}? I can pick it up today.",
        "concede": "Let's meet at {offer}, that's really my last price.",
        "accept": "Deal, {offer}. When can we meet?",
        "walk": "Got it, thanks. Let me know if the price drops.",
    },
}

_BRIEF_INTENTS = [
    ("Ask if the item is still for sale", "open"),
    ("Politely say the price is a bit high", "counter"),
    ("Move up a little", "concede"),
    ("Agree to buy", "accept"),
    ("Thank the seller politely", "walk"),
]


def _fake_gemini_post(url, payload, headers, timeout):
    """Mocked Gemini transport: canned human line per intent/language."""
    prompt = payload["contents"][0]["parts"][0]["text"]
    lang = "uz"
    if "Russian" in prompt:
        lang = "ru"
    elif "English" in prompt:
        lang = "en"
    intent = next(i for marker, i in _BRIEF_INTENTS if marker in prompt)
    m = re.search(r"Write the offer exactly as: (.+)", prompt)
    offer = m.group(1).strip() if m else ""
    text = _FAKE_LINES[lang][intent].format(offer=offer)
    return {"candidates": [{"content": {"parts": [{"text": text}]}}]}


def gemini_demo() -> list[str]:
    """Same engine, wording from mocked Gemini. Uzbek, Russian, English."""
    writer = GeminiWriter(api_key="mock-key", model="mock", http_post=_fake_gemini_post)
    lines = ["", "=== Mocked Gemini wording (no network, canned lines) ==="]
    cases = [
        ("iPhone 13", 3_500_000, 4_600_000, 3_400_000, "uz"),
        ("Cobalt", 105_000_000, 125_000_000, 112_000_000, "ru"),
        ("1-room rent", 5_000_000, 6_000_000, 4_900_000, "en"),
    ]
    for item, max_price, ask, floor, lang in cases:
        engine = HaggleEngine(item=item, max_price=max_price, lang=lang)
        seller = SimulatedSeller(ask=ask, floor=floor, lang=lang)
        lines.append(f"--- {item} | buyer max {fmt(max_price)} | lang {lang} ---")

        def say(intent, template, offer, seller_text=""):
            text, source = writer.write(
                intent, item=item, offer=offer, max_price=max_price,
                lang=lang, template=template, seller_text=seller_text,
            )
            assert source == "gemini", f"mocked line rejected for {intent}/{lang}"
            return text

        text = say("open", engine.start(), None)
        lines.append(f"BOT:    {text}")
        state = engine.state
        for _ in range(10):
            s_text, s_price = seller.respond(text)
            if s_text:
                lines.append(f"SELLER: {s_text}")
            text, state, ping = engine.reply(s_text, s_price)
            if text:
                offer = engine.best_seller_price if state is State.ACCEPT else engine.my_offer or None
                text = say(_INTENT_BY_STATE[state], text, offer, s_text)
                lines.append(f"BOT:    {text}   [{state.value}]")
            if ping:
                lines.append(f"PING:   {ping}")
                break
            if state in (State.ACCEPT, State.WALK_AWAY, State.HANDOFF):
                break
        assert engine.my_offer <= max_price, "bot offered above max"
        lines.append(f"Result: {state.value}, final offer {fmt(engine.my_offer)} (max {fmt(max_price)})")
        lines.append("")
    lines.append("Every line above passed the wording guardrail: exact engine offer, never above max.")
    return lines


def handoff_demo() -> list[str]:
    engine = HaggleEngine(item="iPhone 13", max_price=3_500_000, lang="uz")
    lines = ["", "=== Handoff demo: seller asks about delivery ==="]
    lines.append(f"BOT:    {engine.start()}")
    lines.append("SELLER: Yetkazib berish bormi?")
    _, state, ping = engine.reply("Yetkazib berish bormi?")
    lines.append(f"STATE:  {state.value}")
    lines.append(f"PING:   {ping}")
    return lines


def main() -> None:
    all_lines = ["Savdo AI demo (simulated seller, no Telegram)", ""]
    results = []
    for item, max_price, ask, floor, lang in TEST_ITEMS:
        engine, lines = run_haggle(item, max_price, ask, floor, lang)
        all_lines.extend(lines)
        all_lines.append("")
        if engine.state is State.ACCEPT:
            results.append(f"{item}: DEAL at {engine.best_seller_price:,} (max {max_price:,})")
        elif engine.state is State.WALK_AWAY:
            results.append(
                f"{item}: WALK AWAY, best seller price {engine.best_seller_price:,} "
                f"stayed above max {max_price:,}"
            )
        else:
            results.append(f"{item}: {engine.state.value}")

    all_lines.extend(handoff_demo())
    all_lines.extend(gemini_demo())
    all_lines.append("")
    all_lines.append("=== Summary ===")
    all_lines.extend(results)
    all_lines.append("Guardrail held in every run: the bot never offered above the buyer max.")

    output = "\n".join(all_lines)
    print(output)

    out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "demo-output.txt")
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(output + "\n")
    print(f"\nSaved to {out_path}")


if __name__ == "__main__":
    main()
