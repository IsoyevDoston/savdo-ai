"""Pick the first 3 real outreach candidates and write the approval sheet.

Read-only: searches live OLX, filters by characteristics, checks
that a seller phone exists (masked in every output), and writes
~/workspace/your_files/savdo-first3-approval.md for David to approve
by name. Sends nothing, logs into nothing.

    python3 scripts/pick_first3.py

Requests (deck examples):
  - iPhone 15 Pro Max, budget $500 (6,400,000 so'm at 12,800)
  - Chevrolet Cobalt 2019-2022, automatic, up to 80,000 km,
    budget 120,000,000 so'm
"""

from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)

from bot.phones import extract_seller_contact  # noqa: E402
from search.agent import search_market  # noqa: E402
from search.characteristics import (  # noqa: E402
    characteristics_of,
    clarification_question,
    classify,
)
from search.normalize import fmt_uzs, fmt_usd, uzs_per_usd  # noqa: E402
from search.requests import BuyerRequest  # noqa: E402

TASHKENT = timezone(timedelta(hours=5))
DEFAULT_OUT = os.path.expanduser("~/workspace/your_files/savdo-first3-approval.md")

OPENING_OFFER_PCT = 0.88  # first offer = 88% of asking, capped by budget

# Parts/accessory listings must never become outreach candidates.
PARTS_KEYWORDS = (
    "amortizator", "амортизатор", "zapchast", "запчаст", "chexol",
    "чехол", "g'ilof", "displey", "дисплей", "ekran almashtirish",
    "motor zap", "dvigatel zap", "korobka zap", "shina", "шина",
    "disk", "диск", "faralar", "фары", "bamper", "бампер",
)
# A real car in Uzbekistan does not cost less than this; below it the
# listing is parts, rent-a-car bait, or an installment teaser.
CAR_PRICE_FLOOR_UZS = 15_000_000
PHONE_PRICE_FLOOR_UZS = 800_000


def looks_like_parts(listing, request: BuyerRequest) -> bool:
    text = listing.text.lower()
    if any(k in text for k in PARTS_KEYWORDS):
        return True
    floor = CAR_PRICE_FLOOR_UZS if request.category == "car" else PHONE_PRICE_FLOOR_UZS
    return bool(listing.price_uzs and listing.price_uzs < floor)


def default_requests() -> list[BuyerRequest]:
    rate = int(uzs_per_usd())
    return [
        BuyerRequest(category="phone", model="iPhone 15 Pro Max",
                     budget_uzs=500 * rate, lang="uz"),
        BuyerRequest(category="car", make="Chevrolet", model="Cobalt",
                     year_min=2019, year_max=2022, max_mileage_km=80000,
                     transmission="automatic", paint="any",
                     budget_uzs=120_000_000, lang="uz"),
    ]


@dataclass
class Candidate:
    request: BuyerRequest
    title: str
    url: str
    price_uzs: int | None
    price_usd: float | None
    location: str
    verdict_status: str            # matches | missing
    missing_fields: list = field(default_factory=list)
    chars_line: str = ""
    condition_notes: list = field(default_factory=list)
    phone_masked: str = ""
    seller_name: str = ""
    first_message_uz: str = ""
    first_message_ru: str = ""
    opening_offer_uzs: int | None = None
    relaxed: bool = False  # picked under the widened fallback request

    @property
    def max_offer_uzs(self) -> int | None:
        return self.request.budget_uzs


def first_messages(request: BuyerRequest, verdict) -> tuple[str, str]:
    """Exact first seller messages (uz, ru): clarify first, haggle after."""
    missing = verdict.missing_fields if verdict else []
    if missing:
        return (clarification_question(missing, "uz"),
                clarification_question(missing, "ru"))
    item = request.item_name
    uz = (f"Assalomu alaykum! {item} e'loningizni ko'rdim. "
          "Hali sotilyaptimi? Narxi bo'yicha gaplashsak bo'ladimi?")
    ru = (f"Здравствуйте! Видел ваше объявление: {item}. "
          "Ещё продаётся? Можно обсудить цену?")
    return uz, ru


def opening_offer(price_uzs: int | None, budget_uzs: int | None) -> int | None:
    if not price_uzs or not budget_uzs:
        return None
    offer = int(price_uzs * OPENING_OFFER_PCT)
    offer = min(offer, budget_uzs)
    return (offer // 100_000) * 100_000 or offer


def candidate_from_ranked(ranked, request: BuyerRequest,
                          contact_fn=extract_seller_contact) -> Candidate | None:
    """One ranked listing -> Candidate, or None when it must be skipped."""
    listing = ranked.listing
    if listing.source != "olx":
        return None
    if listing.damage_flags:
        return None  # damaged phones never become first outreach
    if looks_like_parts(listing, request):
        return None  # parts/accessories are not the item itself
    chars = characteristics_of(listing)
    verdict = classify(chars, request)
    if verdict.status == "fails":
        return None
    contact = contact_fn(listing)
    if not contact.phone:
        return None  # first 3 must be Telegram-reachable by phone
    uz, ru = first_messages(request, verdict)
    return Candidate(
        request=request,
        title=listing.title,
        url=listing.url,
        price_uzs=listing.price_uzs,
        price_usd=listing.price_usd,
        location=listing.location or "",
        verdict_status=verdict.status,
        missing_fields=list(verdict.missing_fields),
        chars_line=chars.line("uz"),
        condition_notes=list(listing.condition_notes),
        phone_masked=contact.phone_masked,
        seller_name=contact.seller_name,
        first_message_uz=uz,
        first_message_ru=ru,
        opening_offer_uzs=opening_offer(listing.price_uzs, request.budget_uzs),
    )


def relaxed_variant(request: BuyerRequest) -> BuyerRequest:
    """Widened fallback when the strict request finds nobody reachable."""
    data = request.to_dict()
    if request.category == "car":
        if data.get("year_max"):
            data["year_max"] = data["year_max"] + 2
        if data.get("max_mileage_km"):
            data["max_mileage_km"] = data["max_mileage_km"] + 20000
    if data.get("budget_uzs"):
        data["budget_uzs"] = int(data["budget_uzs"] * 1.08)
    return BuyerRequest.from_dict(data)


def _pool_for(request, search_fn, contact_fn, relaxed=False):
    ranked, _counts = search_fn(
        request.query_text(), budget_usd=request.budget_usd(), top_n=30)
    pool = []
    for item in ranked:
        cand = candidate_from_ranked(item, request, contact_fn=contact_fn)
        if cand is not None:
            cand.relaxed = relaxed
            pool.append(cand)
    return pool


def pick_candidates(requests, limit: int = 3, search_fn=search_market,
                    contact_fn=extract_seller_contact) -> list[Candidate]:
    """Round-robin across requests so the sheet mixes phone + car."""
    pools: list[list[Candidate]] = []
    for request in requests:
        pool = _pool_for(request, search_fn, contact_fn)
        if not pool:
            pool = _pool_for(relaxed_variant(request), search_fn,
                             contact_fn, relaxed=True)
        pools.append(pool)
    picked: list[Candidate] = []
    seen_urls = set()
    while len(picked) < limit and any(pools):
        for pool in pools:
            while pool and pool[0].url in seen_urls:
                pool.pop(0)
            if not pool:
                continue
            cand = pool.pop(0)
            seen_urls.add(cand.url)
            picked.append(cand)
            if len(picked) >= limit:
                break
    return picked


def build_sheet(candidates: list[Candidate], when: datetime | None = None) -> str:
    when = when or datetime.now(TASHKENT)
    lines = [
        "# Savdo AI: first 3 real sellers, approval sheet",
        "",
        f"Picked {when.strftime('%Y-%m-%d %H:%M')} +05 from live OLX. "
        "Read-only pick: no seller was contacted.",
        "",
        "Rules for this run: max 3 sellers, first messages 10 minutes "
        "apart, start 09:00 +05, stop on any Telegram limit warning, "
        "never offer above the max offer below. Approve each row by "
        "name before anything sends.",
        "",
    ]
    if not candidates:
        lines.append("No candidates passed the filters with a reachable "
                     "phone. Re-run the picker closer to 09:00.")
        return "\n".join(lines) + "\n"
    for i, c in enumerate(candidates, 1):
        price = fmt_uzs(c.price_uzs) if c.price_uzs else fmt_usd(c.price_usd)
        lines += [
            f"## {i}. {c.title}",
            "",
            f"- Request: {c.request.summary('en')}"
            + (" (relaxed fallback: strict request found nobody reachable)"
               if c.relaxed else ""),
            f"- Listing: {c.url}",
            f"- Seller price: {price}"
            + (f" ({fmt_usd(c.price_usd)})" if c.price_usd and c.price_uzs else ""),
            f"- Location: {c.location or 'not stated'}",
            f"- Characteristics: {c.chars_line or 'see listing'}",
            f"- Filter verdict: {c.verdict_status}"
            + (f" (will ask: {', '.join(c.missing_fields)})" if c.missing_fields else ""),
            f"- Condition notes: {'; '.join(c.condition_notes) if c.condition_notes else 'none flagged'}",
            f"- Seller: {c.seller_name or 'name not shown'}, phone {c.phone_masked} (masked)",
            f"- Budget (max offer, hard cap): {fmt_uzs(c.max_offer_uzs)}",
            f"- Planned opening offer (after clarification): {fmt_uzs(c.opening_offer_uzs)}",
            "",
            "First message (Uzbek):",
            f"> {c.first_message_uz}",
            "",
            "First message (Russian):",
            f"> {c.first_message_ru}",
            "",
            f"Approve #{i}?  [ ] Yes  [ ] No  [ ] Change budget/message",
            "",
        ]
    lines += [
        "After approval: run docs/OUTREACH-RUNBOOK.md from the 09:00 "
        "checklist. Every transcript lands in data/proof_log.jsonl.",
        "",
    ]
    return "\n".join(lines)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Pick first 3 outreach candidates")
    p.add_argument("--out", default=DEFAULT_OUT)
    p.add_argument("--limit", type=int, default=3)
    args = p.parse_args(argv)
    candidates = pick_candidates(default_requests(), limit=args.limit)
    sheet = build_sheet(candidates)
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(sheet)
    print(f"Picked {len(candidates)} candidate(s). Sheet: {args.out}")
    for c in candidates:
        print(f"  - {c.title} | {fmt_uzs(c.price_uzs)} | phone {c.phone_masked}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
