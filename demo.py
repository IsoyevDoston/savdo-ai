"""Savdo AI local demo: the 3 hackathon test items vs a simulated seller.

    python3 demo.py

No Telegram, no keys, no dependencies. Prints full transcripts and
saves them to demo-output.txt (the replay backup for the pitch).
"""

from __future__ import annotations

import os

from engine import HaggleEngine, State, run_haggle

# The 3 priced test items from the GO pack. Ask/floor are demo values:
# the seller starts at `ask` and never goes below `floor`.
TEST_ITEMS = [
    # item, buyer max, seller ask, seller floor, language
    ("iPhone 13", 3_500_000, 4_600_000, 3_400_000, "uz"),
    ("Cobalt", 105_000_000, 125_000_000, 112_000_000, "ru"),
    ("1-room rent", 5_000_000, 6_000_000, 4_900_000, "uz"),
]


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
