"""Deck demo scenarios (slides 1, 5, 6, 7) as labeled simulations.

The pitch deck's Cobalt and iPhone 13 numbers are illustrative
examples. This module reproduces them through the real pipeline
(structured request -> characteristic filter -> seller clarification
-> haggle -> card) with scripted sellers, so the demo shows the
actual code path and the exact deck math:

  Cobalt 2021: 125 -> 112 mln, savings 13 mln, commission 1.3 mln
  iPhone 13:   4.6 -> 3.48 mln, savings 1.12 mln, commission 112k

Funnel counts are computed from the fixture run, never hardcoded.
"""

from __future__ import annotations

from engine.flow import ScriptedSeller

from .funnel import run_request_funnel
from .normalize import Listing
from .requests import BuyerRequest

MLN = 1_000_000


def cobalt_request(paint: str = "no_paint") -> BuyerRequest:
    """Deck slide 4 request."""
    return BuyerRequest(
        category="car", make="Chevrolet", model="Cobalt",
        year_min=2019, year_max=2022, max_mileage_km=80_000,
        transmission="automatic", fuel="petrol", paint=paint,
        city="Tashkent", budget_uzs=120 * MLN, lang="uz",
    )


def iphone13_request() -> BuyerRequest:
    """Deck slide 6 request."""
    return BuyerRequest(
        category="phone", model="iPhone 13", storage_gb=128,
        battery_min_pct=85, repair="never_opened",
        city="Tashkent", budget_uzs=3_500_000, lang="uz",
    )


_POST_SEQ = [100]


def _listing(title: str, price_uzs: int, contact: str, desc: str = "") -> Listing:
    _POST_SEQ[0] += 1
    return Listing(
        source="telegram:savdo_test_channel", title=title,
        url=f"https://t.me/savdo_test_channel/{_POST_SEQ[0]}",
        price_uzs=price_uzs,
        location="Tashkent", description=desc or title,
        seller_contact=contact,
    ).fill_prices()


def cobalt_fixtures() -> list[Listing]:
    return [
        # Best (slide 5): mileage/paint missing in text -> clarification.
        _listing("Cobalt 2021 avtomat, 125 mln", 125 * MLN, "@seller_1",
                 "Cobalt 2021 avtomat benzin sotiladi. Narxi 125 mln. Toshkent."),
        # Backup (slide 5): 1 painted part; needs paint=any to pass.
        _listing("Cobalt 2020 avtomat, 68 ming km, 118 mln", 118 * MLN, "@seller_2",
                 "Cobalt 2020 avtomat benzin, probeg 68 ming km, 1 detal krashen. Narxi 118 mln."),
        # No deal (slide 5): seller floor stays above the 120 budget.
        _listing("Cobalt 2022 avtomat, 30 ming km, kraska yo'q, 135 mln", 135 * MLN, "@seller_3",
                 "Cobalt 2022 avtomat benzin, probeg 30 ming km, kraska yo'q. Narxi 135 mln."),
        # Filter fails: year outside 2019-2022.
        _listing("Cobalt 2017 avtomat, 50 ming km, 95 mln", 95 * MLN, "@seller_4",
                 "Cobalt 2017 avtomat benzin, probeg 50 ming km, kraska yo'q. Narxi 95 mln."),
        # Filter fails after clarification: mileage 150k > 80k limit.
        _listing("Cobalt 2021 avtomat, 110 mln", 110 * MLN, "@seller_5",
                 "Cobalt 2021 avtomat benzin sotiladi. Narxi 110 mln."),
    ]


def _cobalt_seller_factory(request: BuyerRequest, listing: Listing) -> ScriptedSeller | None:
    title = listing.title
    if "2021" in title and "125" in title:
        return ScriptedSeller(125 * MLN, 112 * MLN, lang="uz", facts={
            "mileage_km": "45 ming km", "paint": "kraska yo'q",
            "answer": "45 ming km, kraska yo'q",
        })
    if "2020" in title:
        return ScriptedSeller(118 * MLN, 109 * MLN, lang="uz", facts={})
    if "2022" in title:
        return ScriptedSeller(135 * MLN, 128 * MLN, lang="uz", facts={})
    if "seller_5" in (listing.seller_contact or ""):
        return ScriptedSeller(110 * MLN, 105 * MLN, lang="uz", facts={
            "mileage_km": "150 ming km", "paint": "kraska yo'q",
            "answer": "150 ming km, kraska yo'q",
        })
    return None


def run_cobalt_demo(paint: str = "any") -> dict:
    """Deck Cobalt funnel. paint='any' reproduces slide 5's backup
    card (1 painted part); paint='no_paint' is the strict slide 4
    request, where that car is filtered out instead."""
    request = cobalt_request(paint=paint)
    fixtures = cobalt_fixtures()
    result = run_request_funnel(
        request,
        sources={"telegram": lambda _q: list(fixtures)},
        seller_factory=_cobalt_seller_factory,
        max_cards=3,
    )
    return result.to_dict()


def run_iphone13_demo() -> dict:
    request = iphone13_request()
    listing = _listing(
        "iPhone 13 128 GB, 4,6 mln", 4_600_000, "@seller",
        "iPhone 13 128 GB sotiladi. Narxi 4,6 mln. Toshkent.",
    )
    seller = ScriptedSeller(4_600_000, 3_480_000, lang="uz", facts={
        "battery_pct": "batareya 88%", "opened": "ochilmagan, qutisi bor",
        "answer": "Batareya 88%, ochilmagan, qutisi bor",
    })
    result = run_request_funnel(
        request,
        sources={"telegram": lambda _q: [listing]},
        seller_factory=lambda _r, _l: seller,
        max_cards=1,
    )
    return result.to_dict()
