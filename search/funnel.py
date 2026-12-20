"""Request funnel + result cards (deck slides 4, 5 and 10).

One buyer request runs the deck pipeline and reports REAL counts:

  new listings seen -> match by text -> confirmed with seller
  -> agreed within budget

(The deck's 20 -> 8 -> 4 -> 2 is an illustrative example; every
number here is counted from the actual run and labeled as such.)

Cards carry the deck format: title, characteristics line, seller
price, price after haggle, seller Telegram contact (gated until
payment), savings, and commission = 10% of savings. No savings
means 0 commission, stated on the card.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .characteristics import characteristics_of, classify

if TYPE_CHECKING:  # engine.flow imports search.characteristics; keep lazy
    from engine.flow import FlowResult
from .condition import extract_condition
from .normalize import Listing, fmt_uzs, redact_contacts
from .requests import BuyerRequest

COMMISSION_RATE = 0.10


def commission_uzs(seller_price_uzs: int | None, agreed_price_uzs: int | None) -> tuple[int, int]:
    """(savings, commission). 10% of savings; no savings -> 0."""
    if not seller_price_uzs or not agreed_price_uzs:
        return 0, 0
    savings = seller_price_uzs - agreed_price_uzs
    if savings <= 0:
        return 0, 0
    commission = int(round(savings * COMMISSION_RATE / 1000.0)) * 1000
    return savings, commission


@dataclass
class ResultCard:
    id: str
    title: str
    characteristics_line: str
    seller_price_uzs: int | None
    agreed_price_uzs: int | None
    seller_contact: str
    savings_uzs: int
    commission_uzs: int
    status: str                    # best | backup | no_deal | unconfirmed
    outcome: str                   # agreed | walked_away | filter_fail | unconfirmed | handoff
    url: str = ""
    source: str = ""
    location: str = ""
    contact_gated: bool = True
    paid: bool = False             # demo payment state (in-memory)
    simulated_haggle: bool = True
    transcript: list = field(default_factory=list)
    missing_fields: list = field(default_factory=list)
    risk: dict = field(default_factory=dict)
    why_best_lines: list = field(default_factory=list)

    @property
    def visible_contact(self) -> str:
        """Contact stays hidden until payment (deck slide 10 risk note).

        Lead-gen pivot: with FEE_MODE=off there is no payment step,
        so the contact is open right away.
        """
        from engine.money import fee_enabled

        if self.paid or not self.contact_gated or not fee_enabled():
            return self.seller_contact or "via listing link"
        return "hidden until payment"

    def to_dict(self, reveal_contact: bool = False) -> dict:
        from engine.money import fee_enabled, fee_mode

        fee_on = fee_enabled()
        revealed = reveal_contact or self.paid or not fee_on
        # The listing link is part of the gated contact route on an
        # agreed deal (judge simulation Dec 20): an ungated "Open
        # listing" link let the buyer reach the seller and skip the
        # commission the card exists to collect. Search-grid links
        # for non-deal listings stay open; agreed-card links open
        # with the contact, after the commission step. With
        # FEE_MODE=off there is no commission step: contact and link
        # are open immediately (lead-gen pivot).
        url_gated = bool(fee_on and self.contact_gated and not revealed
                         and self.outcome == "agreed")
        transcript = self.transcript
        # Transcripts stay contact-redacted even when the card contact
        # is open: the contact belongs on the card, not inside chat
        # text that gets copied around.
        if not (reveal_contact or self.paid):
            transcript = [[who, redact_contacts(text)]
                          for who, text in (self.transcript or [])]
        buyer_fee = self.commission_uzs if fee_on else 0
        return {
            "id": self.id,
            "title": redact_contacts(self.title),
            "characteristics": self.characteristics_line,
            "seller_price_uzs": self.seller_price_uzs,
            "seller_price": fmt_uzs(self.seller_price_uzs),
            "agreed_price_uzs": self.agreed_price_uzs,
            "agreed_price": fmt_uzs(self.agreed_price_uzs),
            "seller_contact": self.seller_contact if revealed else None,
            "contact_gated": bool(fee_on and self.contact_gated and not self.paid),
            "paid": self.paid,
            "savings_uzs": self.savings_uzs,
            "savings": fmt_uzs(self.savings_uzs),
            "fee_mode": fee_mode(),
            "buyer_fee_uzs": buyer_fee,
            "commission_uzs": buyer_fee,
            "commission": fmt_uzs(buyer_fee),
            "commission_note": (
                ("10% of savings, pay only on success" if self.commission_uzs
                 else "Savings are small, so the 10% commission rounds to 0"
                 if self.savings_uzs else "No savings, commission 0")
                if fee_on else "Free for buyers; partners pay Savdo"
            ),
            "status": self.status,
            "outcome": self.outcome,
            "url": None if url_gated else self.url,
            "url_gated": url_gated,
            "source": self.source,
            "location": self.location,
            "simulated_haggle": self.simulated_haggle,
            "haggle_mode": "simulated" if self.simulated_haggle else "live",
            "haggle_label": (
                "Engine simulation on a real listing (scripted seller)"
                if self.simulated_haggle else "Live seller haggle"),
            "missing_fields": self.missing_fields,
            "transcript": transcript,
            "risk": self.risk,
            "why_best": self.why_best_lines,
        }


def _card_id(request: BuyerRequest, listing: Listing) -> str:
    raw = f"{request.category}|{request.item_name}|{listing.url}|{listing.title}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def make_card(request: BuyerRequest, flow: "FlowResult", status: str = "backup") -> ResultCard:
    from search.risk import risk_score

    listing = flow.listing
    chars = flow.chars or characteristics_of(listing)
    savings, commission = commission_uzs(flow.seller_price_uzs, flow.agreed_price_uzs)
    return ResultCard(
        id=_card_id(request, listing),
        title=listing.title,
        characteristics_line=chars.line(request.lang, request.category),
        seller_price_uzs=flow.seller_price_uzs,
        agreed_price_uzs=flow.agreed_price_uzs,
        # Telegram listings carry @username; OLX listings reveal their
        # listing link as the contact route after payment.
        seller_contact=listing.seller_contact or listing.url,
        savings_uzs=savings,
        commission_uzs=commission,
        status=status,
        outcome=flow.outcome,
        url=listing.url,
        source=listing.source,
        location=listing.location,
        transcript=flow.transcript,
        missing_fields=list(flow.missing_fields),
        risk=risk_score(listing),
    )


@dataclass
class FunnelResult:
    request: BuyerRequest
    counts: dict                   # seen, text_match, confirmed, agreed
    cards: list = field(default_factory=list)
    flows: list = field(default_factory=list)
    sources: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "request": self.request.to_dict(),
            "funnel": {
                "seen": self.counts.get("seen", 0),
                "text_match": self.counts.get("text_match", 0),
                "confirmed": self.counts.get("confirmed", 0),
                "agreed": self.counts.get("agreed", 0),
                "note": "Real counts from this run (the deck's 20/8/4/2 is an illustrative example).",
            },
            "sources": self.sources,
            "cards": [c.to_dict() for c in self.cards],
        }


_PARTS_TITLE_MARKERS = (
    "запчаст", "ehtiyot qism", "амортизатор", "amortizator", "fara", "фара",
    "bamper", "бампер", "bumper", "shina", "шин", "radiator", "радиатор",
    "generator", "генератор", "starter", "стартер", "chexol", "чехол",
    "polik", "коврик", "spoiler", "спойлер", "kapot", "капот", "разбор",
    "razbor", "disklar", "диски", "balon", "ballon",
)


_SERVICE_TITLE_MARKERS = (
    "разблокировка", "unlock", "услуга", "xizmat", "icloud unlock",
    "ремонт", "remont", "замена", "almashtirish",
)


def _is_service_title(listing: Listing) -> bool:
    title = (listing.title or "").lower()
    return any(m in title for m in _SERVICE_TITLE_MARKERS)


_ACCESSORY_TITLE_MARKERS = (
    "chexol", "чехол", "чехлы", "case for", "case |", "cover for", "pitaka",
    "keys", "g'ilof", "gilof", "qopqoq", "futlyar", "футляр",
    "zaryadka", "zaryad", "зарядк", "зарядное", "charger", "kabel", "кабель",
    "himoya oynasi", "защитное стекло", "himoya shisha", "screen protector",
    "steklo himoya", "bamper chexol", "бампер чехол", "adapter", "адаптер",
    "naushnik", "наушник", "airpods case", "stoyka", "подставка",
    "ekran himoya", "plenka", "плёнка", "пленка",
)

# A real phone in this market does not sell for a few dollars; below
# this floor the listing is an accessory, a part, or installment bait.
_PHONE_MIN_PRICE_USD = 30.0


def _is_accessory_title(listing: Listing) -> bool:
    title = (listing.title or "").lower()
    return any(m in title for m in _ACCESSORY_TITLE_MARKERS)


def is_phone_accessory(listing: Listing) -> bool:
    """Accessory/part/bait listings never reach haggle or Best for phones."""
    if _is_accessory_title(listing) or _is_service_title(listing):
        return True
    if listing.price_usd is not None and listing.price_usd < _PHONE_MIN_PRICE_USD:
        return True
    return False


def is_flagged_listing(listing: Listing) -> bool:
    """Condition-flagged listings never become the 'best option'."""
    return bool(getattr(listing, "damage_flags", None)) or _is_service_title(listing)


def _is_parts_title(listing: Listing) -> bool:
    """Parts/accessory detection on the TITLE only.

    Car ads legitimately mention disks/chexol as extras in the
    description; a parts listing announces itself in the title
    ("Амортизаторы Chevrolet Cobalt").
    """
    title = (listing.title or "").lower()
    return any(m in title for m in _PARTS_TITLE_MARKERS)


def _default_seller_factory(request: BuyerRequest, listing: Listing):
    """Simulation seller for live listings: floor at 90% of ask.

    Honest simulation: the haggle outcome is labeled simulated on the
    card; the live Telegram path replaces this with the real seller.
    """
    from engine.flow import ScriptedSeller

    if not listing.price_uzs:
        return None
    floor = int(round(listing.price_uzs * 0.90))
    return ScriptedSeller(ask_uzs=listing.price_uzs, floor_uzs=floor, lang=request.lang)


def run_request_funnel(request: BuyerRequest, sources: dict | None = None,
                       seller_factory=None, max_cards: int = 3) -> FunnelResult:
    """Deck pipeline for one request. Counts are real, from this run."""
    from engine.flow import FlowResult, run_flow

    from .agent import dedupe
    from .sources import search_birbir, search_olx, search_telegram_channels
    from .sources.telegram_channels import post_matches

    fns = sources or {
        "olx": search_olx,
        "birbir": search_birbir,
        "telegram": search_telegram_channels,
    }
    listings: list[Listing] = []
    source_counts: dict[str, int] = {}
    for name, fn in fns.items():
        try:
            found = fn(request.query_text())
        except Exception as exc:
            print(f"[funnel] source {name} crashed: {type(exc).__name__}: {exc}")
            found = []
        source_counts[name] = len(found)
        listings.extend(found)

    listings = dedupe(listings)
    relevant = [l for l in listings if post_matches(l.text, request.query_text())]
    if relevant:
        listings = relevant
    seen = len(listings)

    for listing in listings:
        extract_condition(listing)

    factory = seller_factory or _default_seller_factory
    from .rank import below_market_listings
    bait_ids = below_market_listings(listings, query=request.query_text())
    flows: list[FlowResult] = []
    text_match = confirmed = agreed = 0
    for listing in listings:
        chars = characteristics_of(listing)
        if request.category == "car":
            from .rank import is_moto_listing

            if _is_parts_title(listing) or is_moto_listing(listing) or \
                    (listing.price_usd is not None and listing.price_usd < 300):
                flows.append(FlowResult(
                    listing=listing, verdict_status="fails", outcome="filter_fail",
                    seller_price_uzs=listing.price_uzs, chars=chars,
                    transcript=[("system", "Filter: parts/accessory or motorcycle, not a car. No haggle.")],
                ))
                continue
        if request.category == "phone" and is_phone_accessory(listing):
            flows.append(FlowResult(
                listing=listing, verdict_status="fails", outcome="filter_fail",
                seller_price_uzs=listing.price_uzs, chars=chars,
                transcript=[("system", "Filter: accessory/service/part or bait price, not a phone for sale. No haggle.")],
            ))
            continue
        if id(listing) in bait_ids:
            flows.append(FlowResult(
                listing=listing, verdict_status="fails", outcome="filter_fail",
                seller_price_uzs=listing.price_uzs, chars=chars,
                transcript=[("system", "Filter: price far below market (likely installment or part payment). Verify the full price with the seller. No haggle.")],
            ))
            continue
        verdict = classify(chars, request)
        if verdict.status == "fails":
            flows.append(FlowResult(
                listing=listing, verdict_status="fails", outcome="filter_fail",
                seller_price_uzs=listing.price_uzs, chars=chars,
                transcript=[("system", f"Filter: fails ({', '.join(verdict.failed_fields)}). No haggle.")],
            ))
            continue
        text_match += 1
        seller = factory(request, listing)
        flow = run_flow(request, listing, seller=seller)
        flows.append(flow)
        if flow.clarified or flow.verdict_status == "matches":
            if flow.outcome != "unconfirmed":
                confirmed += 1
        if flow.agreed:
            agreed += 1

    def _quality(flow):
        # Deck slide 5: "best" is the cleanest car, not just cheapest:
        # no paint first, then lower mileage / higher battery, then price.
        # Round 5: seller ask, URL, and title break remaining ties so
        # Best selection never depends on source return order.
        chars = flow.chars
        paint = chars.paint_parts if chars and chars.paint_parts is not None else 1
        mileage = chars.mileage_km if chars and chars.mileage_km is not None else 10**9
        battery = -(chars.battery_pct or 0) if chars else 0
        return (paint, mileage, battery, flow.agreed_price_uzs or 10**18,
                flow.seller_price_uzs or 10**18,
                flow.listing.url or "", flow.listing.title or "")

    agreed_flows = sorted((f for f in flows if f.agreed), key=_quality)
    clean_agreed = [f for f in agreed_flows if not is_flagged_listing(f.listing)]
    flagged_agreed = [f for f in agreed_flows if is_flagged_listing(f.listing)]
    other_flows = [f for f in flows if not f.agreed and f.outcome != "filter_fail"]
    cards: list[ResultCard] = []
    for i, flow in enumerate(clean_agreed[:max_cards]):
        cards.append(make_card(request, flow, status="best" if i == 0 else "backup"))
    for flow in flagged_agreed:
        if len(cards) >= max_cards + 2:
            break
        cards.append(make_card(request, flow, status="flagged"))
    for flow in other_flows:
        if len(cards) >= max_cards + 2:
            break
        status = "no_deal" if flow.outcome in ("walked_away", "handoff") else "unconfirmed"
        cards.append(make_card(request, flow, status=status))

    # Buyer-trust enrichment: pool-aware risk, high-risk never Best,
    # plain-language "why this is best" on the Best card.
    from search.risk import pool_stats_from_listings, risk_score, why_best

    pool = pool_stats_from_listings([f.listing for f in flows])
    flow_by_card = {}
    for card in cards:
        flow = next((f for f in flows if _card_id(request, f.listing) == card.id), None)
        if flow is not None:
            flow_by_card[card.id] = flow
            card.risk = risk_score(flow.listing, pool)
    agreed_cards = [c for c in cards if c.outcome == "agreed" and c.status in ("best", "backup")]
    if agreed_cards:
        from search.risk import best_eligible

        safe = [c for c in agreed_cards if best_eligible(c.risk)]
        # No safe card -> no Best at all. A high-risk or prepayment
        # card is never dressed up as the recommendation.
        chosen = safe[0] if safe else None
        for c in agreed_cards:
            c.status = "best" if c is chosen else "backup"
        if chosen is not None:
            chosen.why_best_lines = why_best(
                chosen.to_dict(),
                [c.to_dict() for c in agreed_cards if c is not chosen],
                lang=request.lang or "uz",
            )

    return FunnelResult(
        request=request,
        counts={"seen": seen, "text_match": text_match,
                "confirmed": confirmed, "agreed": agreed},
        cards=cards, flows=flows, sources=source_counts,
    )


# -- demo payment + card registry (in-memory; resets on redeploy) -----

_CARD_REGISTRY: dict[str, ResultCard] = {}


def register_cards(cards: list[ResultCard]) -> None:
    for card in cards:
        _CARD_REGISTRY[card.id] = card


def get_card(card_id: str) -> ResultCard | None:
    return _CARD_REGISTRY.get(card_id)


def demo_pay(card_id: str) -> ResultCard | None:
    """Simulate a Click/Payme success: reveals the seller contact.

    Demo only: no real money moves. The card is labeled accordingly
    everywhere it is shown.
    """
    card = _CARD_REGISTRY.get(card_id)
    if card is None:
        return None
    # The contact opens only through the commission step on a real
    # agreed deal. A no-deal or unconfirmed card has no commission to
    # pay, so a direct POST must not reveal its contact for free.
    # An agreed deal whose tiny savings round the 10% fee to 0
    # (savings under ~5,000 so'm) unlocks free through the same
    # step: the fee is honestly 0, not a locked contact (judge R6).
    if card.outcome != "agreed":
        return None
    card.paid = True
    return card
