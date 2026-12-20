"""Buyer flow: clarify -> filter -> haggle (deck slides 3 and 7).

One listing, one seller, one buyer request. The order is the deck's:

1. Classify the listing text against the request characteristics.
2. Fails the filter -> polite exit, no haggle ever starts.
3. Data missing -> ask the seller first ("Probegi qancha, kraska
   bormi?"). If the answer breaks the filter, exit politely BEFORE
   haggling. Only confirmed listings reach the haggle.
4. Haggle with the engine (never above budget). Inspection and
   documents stay with the buyer (handoff), per the deck.

`ScriptedSeller` is the demo seller: it answers clarification from
known facts and haggles to a floor. The live Telethon path
(bot/seller.py) runs the same classify/clarify logic against real
seller messages.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from search.characteristics import (
    Characteristics,
    apply_seller_answer,
    characteristics_of,
    clarification_question,
    classify,
    polite_exit,
)
from search.normalize import Listing
from search.requests import BuyerRequest

from .haggle import HaggleEngine, State, TERMINAL_STATES, fmt, parse_price
from .humanizer import humanize_message


@dataclass
class FlowResult:
    listing: Listing
    verdict_status: str                    # matches | missing | fails (final)
    outcome: str                           # agreed | walked_away | filter_fail | handoff | unconfirmed
    agreed_price_uzs: int | None = None
    seller_price_uzs: int | None = None
    best_seller_price_uzs: int | None = None
    chars: Characteristics | None = None
    transcript: list = field(default_factory=list)  # [(who, text)]
    clarified: bool = False                # seller confirmed characteristics
    missing_fields: list = field(default_factory=list)

    @property
    def agreed(self) -> bool:
        return self.outcome == "agreed" and self.agreed_price_uzs is not None


class ScriptedSeller:
    """Demo seller with known facts and a price floor.

    `facts` answers clarification questions in the seller's own words,
    e.g. {"mileage_km": "45 ming km", "paint": "kraska yo'q"} — or a
    full sentence under "answer". Haggle replies mirror the deck demo:
    holds, then names a final price at the floor.
    """

    def __init__(self, ask_uzs: int, floor_uzs: int, facts: dict | None = None,
                 lang: str = "uz", final_word: bool = True):
        self.ask = ask_uzs
        self.floor = floor_uzs
        self.facts = facts or {}
        self.lang = lang if lang in ("uz", "ru", "en") else "uz"
        self.price = ask_uzs
        self.final_word = final_word
        self._final_said = False

    def answer_clarification(self, missing_fields: list[str]) -> str:
        if self.facts.get("answer"):
            return self.facts["answer"]
        parts = [str(self.facts[f]) for f in missing_fields if f in self.facts]
        return ", ".join(parts)

    def respond_haggle(self, bot_text: str | None) -> tuple[str, int | None]:
        if not bot_text:
            return "", None
        offer = parse_price(bot_text) or 0
        if offer:
            if offer >= self.floor:
                self.price = offer
                return self._price_line(final=False), self.price
            if offer >= self.floor * 0.75:
                # Close enough: name the floor as the final word
                # (deck demo: "112 mln, oxirgisi").
                self.price = self.floor
                if self.final_word and not self._final_said:
                    self._final_said = True
                    return self._price_line(final=True), self.price
                return self._price_line(final=False), self.price
            # Move partway toward the floor.
            step = int((self.price - self.floor) * 0.6)
            self.price = max(self.floor, self.price - step)
        return self._price_line(final=False), self.price

    def _price_line(self, final: bool) -> str:
        mln = self.price / 1_000_000
        price_text = f"{mln:g} mln" if self.price >= 1_000_000 else fmt(self.price)
        if self.lang == "ru":
            return f"{mln:g} млн, последнее слово" if final else f"Цена {fmt(self.price)}"
        if self.lang == "en":
            return f"{price_text}, final price" if final else f"Price is {fmt(self.price)}"
        return f"{price_text}, oxirgisi" if final else f"Narxi {fmt(self.price)}"


def run_flow(request: BuyerRequest, listing: Listing,
             seller: ScriptedSeller | None = None,
             lang: str | None = None, max_turns: int = 12) -> FlowResult:
    """Run clarify -> filter -> haggle for one listing.

    With no seller (live search results), missing-data listings stop
    at "unconfirmed": the bot would ask the seller in Telegram, and
    the card says so honestly instead of inventing an answer.
    """
    lang = lang or request.lang or "uz"
    chars = characteristics_of(listing)
    seller_price = listing.price_uzs
    transcript: list[tuple[str, str]] = []
    verdict = classify(chars, request)

    def result(outcome: str, agreed=None, best=None, clarified=False) -> FlowResult:
        return FlowResult(
            listing=listing, verdict_status=verdict.status, outcome=outcome,
            agreed_price_uzs=agreed, seller_price_uzs=seller_price,
            best_seller_price_uzs=best, chars=chars,
            transcript=transcript, clarified=clarified,
            missing_fields=list(verdict.missing_fields),
        )

    if verdict.status == "fails":
        transcript.append(("system", f"Filter: fails ({', '.join(verdict.failed_fields)}). No haggle."))
        return result("filter_fail")

    clarified = verdict.status == "matches"
    if verdict.status == "missing":
        # Human voice layer: casual wording, same questions asked.
        question = humanize_message(
            clarification_question(verdict.missing_fields, lang), language=lang)
        transcript.append(("bot", question))
        if seller is None:
            transcript.append(("system", "Waiting for the seller to confirm: "
                               + ", ".join(verdict.missing_fields)))
            return result("unconfirmed")
        answer = seller.answer_clarification(verdict.missing_fields)
        if answer:
            transcript.append(("seller", answer))
        verdict = apply_seller_answer(chars, request, answer)
        if verdict.status == "fails":
            transcript.append(("bot", humanize_message(polite_exit(lang), language=lang)))
            transcript.append(("system", f"Filter after seller answer: fails ({', '.join(verdict.failed_fields)}). Exited before haggle."))
            return result("filter_fail")
        if verdict.status == "missing":
            transcript.append(("system", "Seller did not confirm: " + ", ".join(verdict.missing_fields)))
            return result("unconfirmed")
        clarified = True
        transcript.append(("system", "Characteristics confirmed by seller. Haggle starts."))

    if seller is None or not seller_price or not request.budget_uzs:
        if not request.budget_uzs:
            # No budget is its own honest state (judge simulation
            # Dec 20): the card must not read as "seller did not
            # confirm" when no haggle was ever started.
            transcript.append(("system",
                               "No budget set: haggle not started. "
                               "Set a max budget and Savdo will haggle "
                               "without ever offering above it."))
        return result("unconfirmed", clarified=clarified)

    # Business model (deck slide 10): savings are measured against the
    # seller's ask, so the bot haggles even when the ask is already
    # inside the budget. The hard cap never moves: effective max is
    # the budget, or 95% of the ask when the ask is lower.
    effective_max = request.budget_uzs
    if seller_price and seller_price <= request.budget_uzs:
        effective_max = min(request.budget_uzs, int(seller_price * 0.95))
    engine = HaggleEngine(item=request.item_name, max_price=effective_max, lang=lang)
    text = engine.start()
    transcript.append(("bot", text))
    agreed = None
    for _ in range(max_turns):
        s_text, s_price = seller.respond_haggle(text)
        if s_text:
            transcript.append(("seller", s_text))
        text, state, ping = engine.reply(s_text, s_price)
        if text:
            transcript.append(("bot", text))
        if state is State.ACCEPT:
            agreed = engine.best_seller_price
            # Invariant guard: an agreed price above the buyer budget
            # can never leave this function as a deal, whatever the
            # engine or a future caller does.
            if agreed is None or agreed > request.budget_uzs:
                transcript.append(("system", "Guard: agreed price above budget rejected; walking away."))
                return result("walked_away", best=engine.best_seller_price,
                              clarified=clarified)
            transcript.append(("ping", ping or ""))
            return result("agreed", agreed=agreed, best=engine.best_seller_price,
                          clarified=clarified)
        if state in TERMINAL_STATES:
            outcome = "handoff" if state is State.HANDOFF else "walked_away"
            transcript.append(("ping", ping or ""))
            return result(outcome, best=engine.best_seller_price, clarified=clarified)
    return result("walked_away", best=engine.best_seller_price, clarified=clarified)
