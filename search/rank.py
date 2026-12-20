"""Ranking: cheapest + most convenient, condition-aware.

Within budget beats over budget. Inside that, a value score blends
price (cheaper wins), condition penalties (display/camera damage is
heavy, low battery medium, case scratches light), convenience
(buyer's city, Tashkent default), and freshness.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from .normalize import Listing

_DAMAGE_PENALTY = {"display": 45, "camera": 40, "faceid": 25, "case": 8, "bypass": 60, "imei": 35, "sim": 40, "speaker": 25}

# Phone queries: unlock services and accessories are not phones.
_SERVICE_MARKERS = (
    "разблокировка", "razblokirovka", "unlock", "отвязка icloud",
    "чехол", "chexol", "pitaka", "защитное стекло", "himoya oynasi",
    "зарядное устройство", "кабель", "kabel", "ремонт", "remont xizmati",
    "услуга", "xizmat",
)
_CASE_MARKERS = ("чехол", "chexol", "pitaka", "case |", "case for", "чехлы",
                 "keys", "g'ilof", "gilof", "qopqoq", "futlyar", "футляр",
                 "cover for", "himoya oynasi", "himoya shisha", "screen protector",
                 "zaryadka", "зарядк", "charger", "kabel", "кабель", "adapter",
                 "naushnik", "наушник", "plenka", "пленка", "плёнка")


def is_service_listing(listing: Listing) -> bool:
    title = (listing.title or "").lower()
    return any(m in title for m in _SERVICE_MARKERS)


def is_accessory_listing(listing: Listing) -> bool:
    title = (listing.title or "").lower()
    return any(m in title for m in _CASE_MARKERS)
_TASHKENT_WORDS = ("ташкент", "tashkent", "toshkent")

# Car queries: parts/accessories must not outrank actual cars.
_CAR_BRANDS = (
    "bmw", "mercedes", "benz", "audi", "toyota", "chevrolet", "chevy", "kia",
    "hyundai", "daewoo", "nexia", "cobalt", "spark", "matiz", "lacetti",
    "gentra", "malibu", "captiva", "tracker", "onix", "damas", "tico",
    "lada", "vaz", "nissan", "honda", "lexus", "volkswagen", "vw", "ford",
    "byd", "chery", "haval", "geely", "skoda", "renault", "opel", "mazda",
    "mitsubishi", "subaru", "porsche", "tesla", "uzavto", "ravon",
)
_CAR_WORDS = ("mashina", "avtomobil", "автомобил", "машин", "sedan", "седан",
              "hatchback", "хэтчбек", "crossover", "кроссовер")
_PARTS_MARKERS = (
    "запчаст", "ehtiyot qism", "ehtiyot qismlar", "fara", "фара", "disk",
    "диск", "shina", "шин", "balon", "ballon", "bamper", "бампер", "bumper",
    "komplekt", "комплект", "stop-fara", "stoyka", "амортизатор", "amortizator",
    "radiator", "радиатор", "generator", "генератор", "starter", "стартер",
    "kamera orqa", "chexol", "чехол", "polik", "коврик", "tuning", "тюнинг",
    "spoiler", "спойлер", "reshetka", "решетк", "krilo", "крыло", "kapot",
    "капот", "eshik", "двер", "salon qism", "разбор", "razbor",
)
_CAR_SIGNALS = (
    "probeg", "пробег", "yurgan", "mexanika", "механика", "avtomat",
    "автомат", "benzin", "бензин", "dizel", "дизель", "gaz ", "газ ",
    "metan", "метан", "propan", "пропан", "kpp", "кпп", "akpp", "акпп",
    "mexanik", "yili", "год выпуск", "km", "км",
)
_YEAR_RE = __import__("re").compile(r"\b(19[89]\d|20[0-2]\d)\b")


def is_car_query(query: str) -> bool:
    q = f" {(query or '').lower()} "
    return any(f" {b} " in q or f" {b}" in q for b in _CAR_BRANDS) or any(w in q for w in _CAR_WORDS)


def is_parts_listing(listing: Listing) -> bool:
    title = (listing.title or "").lower()
    if any(m in title for m in _PARTS_MARKERS):
        return True
    # Description markers alone are not enough: real car ads mention
    # disks/chexol as extras and OLX params add structured text. A
    # listing with a car year plus car signals (mileage/gearbox/fuel)
    # is a car, not parts.
    text = f"{listing.title} {listing.description}".lower()
    if not any(m in text for m in _PARTS_MARKERS):
        return False
    has_year = bool(_YEAR_RE.search(text))
    has_signal = any(s in text for s in _CAR_SIGNALS)
    return not (has_year and has_signal)


_MOTO_MARKERS = ("motosikl", "mototsikl", "мотоцикл", "мотоцыкл", "skuter", "скутер", "moped", "мопед")


def is_moto_listing(listing: Listing) -> bool:
    text = f"{listing.title} {listing.description}".lower()
    return any(m in text for m in _MOTO_MARKERS)


def has_car_signal(listing: Listing) -> bool:
    text = f"{listing.title} {listing.description}".lower()
    return bool(_YEAR_RE.search(text)) or any(s in text for s in _CAR_SIGNALS)


@dataclass
class RankedListing:
    listing: Listing
    score: float
    within_budget: bool
    reason: str
    below_market: bool = False


def _freshness_bonus(posted_at: str) -> float:
    if not posted_at:
        return 0.0
    try:
        ts = datetime.fromisoformat(posted_at.replace("Z", "+00:00"))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        days = (datetime.now(timezone.utc) - ts).days
    except (ValueError, TypeError):
        return 0.0
    if days <= 1:
        return 6.0
    if days <= 7:
        return 3.0
    if days <= 30:
        return 1.0
    return 0.0


def score_listing(
    listing: Listing, budget_usd: float | None, buyer_location: str = "",
    query: str = "",
) -> tuple[float, bool]:
    price = listing.price_usd
    if price is not None and price <= 0:
        price = None  # zero is "no price", never a free listing
    within = bool(budget_usd and price is not None and price <= budget_usd)
    score = 100.0

    if not is_car_query(query) and (is_service_listing(listing) or is_accessory_listing(listing)):
        score -= 90  # an unlock service or a case is not the phone asked for

    if is_car_query(query):
        if is_parts_listing(listing) or (price is not None and price < 300):
            score -= 90  # parts/accessory (or implausibly cheap for a car)
        elif is_moto_listing(listing):
            score -= 60  # a motorcycle is not the car the buyer asked for
        elif has_car_signal(listing):
            score += 15  # looks like an actual car: year, mileage, gearbox

    if price is None:
        score -= 30  # no price: cannot judge value
    elif budget_usd:
        ratio = price / budget_usd
        if ratio < 0.3 and budget_usd >= 100:
            # Far below market: installment/down-payment bait or a scam.
            score -= 35
        elif ratio <= 1:
            score += (1 - ratio) * 40          # cheaper inside budget wins
        else:
            score -= min(60, (ratio - 1) * 120)  # over budget sinks fast
    else:
        score -= min(30, price / 100)          # no budget: mild cheap bias

    for flag in listing.damage_flags:
        score -= _DAMAGE_PENALTY.get(flag, 10)
    if listing.battery_pct is not None:
        if listing.battery_pct < 80:
            score -= 18
        elif listing.battery_pct < 85:
            score -= 10
        elif listing.battery_pct >= 95:
            score += 4
    if "Like new / ideal condition" in listing.condition_notes:
        score += 5
    if "Warranty" in listing.condition_notes:
        score += 3

    location = (listing.location or "").lower()
    buyer_loc = (buyer_location or "").lower()
    if buyer_loc and buyer_loc in location:
        score += 8
    elif not buyer_loc and any(w in location for w in _TASHKENT_WORDS):
        score += 4

    score += _freshness_bonus(listing.posted_at)
    return score, within


def _reason(listing: Listing, within: bool, budget_usd: float | None, is_top: bool,
            query: str = "", below_market: bool = False) -> str:
    price = listing.price_usd
    damage = listing.damage_flags
    if not is_car_query(query) and is_service_listing(listing):
        return "Service, not a phone"
    if not is_car_query(query) and is_accessory_listing(listing):
        return "Accessory, not a phone"
    if is_car_query(query) and (is_parts_listing(listing) or (price is not None and price < 300)):
        return "Parts/accessory, not a car"
    if is_car_query(query) and is_moto_listing(listing):
        return "Motorcycle, not a car"
    # Concrete defects outrank budget labels: a broken phone above
    # budget is not a haggle target, it is a phone to avoid.
    if "bypass" in damage:
        return "iCloud bypass, locked-device risk"
    if "sim" in damage:
        return "SIM card not reading, check before buying"
    if "imei" in damage:
        return "No IMEI registration, check the SIM works"
    if price is not None and budget_usd and price > budget_usd:
        return "Above budget, haggle target"
    if price is not None and budget_usd and budget_usd >= 100 and price < 0.3 * budget_usd:
        return "Price looks too low, verify with seller"
    if below_market:
        return "Far below market, verify the full price"
    if "display" in damage:
        if "Display replaced" in listing.condition_notes:
            return "Screen replaced, price reflects it"
        return "Display damage, price reflects it"
    if "camera" in damage:
        return "Camera issue, check before buying"
    if listing.battery_pct is not None and listing.battery_pct < 85:
        return f"Low battery ({listing.battery_pct}%) but great price"
    if is_top and within and not damage:
        return "Cheapest clean option"
    if not damage and "Like new / ideal condition" in listing.condition_notes:
        return "Clean condition, fair price"
    if price is None:
        return "No price listed, ask the seller"
    return "Good value in budget" if within else "Worth a look"


def below_market_listings(listings: list[Listing], query: str = "") -> set:
    """Ids of listings priced far below the pool median (bait guard).

    A price under half the median of a pool of 5+ real listings is an
    installment/down-payment post, a mislabeled broken item, or bait,
    not a haggle target: haggling it would manufacture a fake deal.
    Services/accessories/parts never enter the median pool.
    """
    car_query = is_car_query(query)
    pool = sorted(
        l.price_usd for l in listings
        if l.price_usd and l.price_usd > 0
        and not (is_service_listing(l) or is_accessory_listing(l))
        and not (car_query and is_parts_listing(l))
    )
    if len(pool) < 3:
        return set()
    median = pool[len(pool) // 2]
    if median < 200:
        return set()
    return {
        id(l) for l in listings
        if l.price_usd and l.price_usd < 0.5 * median
        and not (is_service_listing(l) or is_accessory_listing(l))
    }


def rank_listings(
    listings: list[Listing],
    budget_usd: float | None = None,
    buyer_location: str = "",
    top_n: int = 5,
    query: str = "",
) -> list[RankedListing]:
    car_query = is_car_query(query)
    # Market sanity: a price under half the pool median is usually an
    # installment/down-payment post, not the full price.
    pool = sorted(
        l.price_usd for l in listings
        if l.price_usd and l.price_usd > 0
        and not (is_service_listing(l) or is_accessory_listing(l))
        and not (car_query and is_parts_listing(l))
    )
    median = pool[len(pool) // 2] if len(pool) >= 3 else None

    def below_market(listing: Listing) -> bool:
        return bool(
            median and median >= 200 and listing.price_usd
            and listing.price_usd < 0.5 * median
            and not (is_service_listing(listing) or is_accessory_listing(listing))
        )

    scored = []
    for listing in listings:
        score, within = score_listing(listing, budget_usd, buyer_location, query=query)
        bm = below_market(listing)
        if bm:
            score -= 30
        parts = car_query and (is_parts_listing(listing) or is_moto_listing(listing)
                               or (listing.price_usd is not None and listing.price_usd < 300))
        sink = parts or (not car_query and (is_service_listing(listing)
                                           or is_accessory_listing(listing)))
        scored.append((score, within, listing, sink, bm))
    # Real items before parts/services, then within budget, score,
    # cheaper. Round 5: URL/title break exact ties so ranking is
    # identical for any input order (stage determinism).
    scored.sort(key=lambda x: (x[3], not x[1], -x[0], x[2].price_usd or 9e9,
                               x[2].url or "", x[2].title or ""))
    ranked = []
    for i, (score, within, listing, sink, bm) in enumerate(scored[:top_n]):
        ranked.append(RankedListing(
            listing=listing,
            score=round(score, 1),
            within_budget=within,
            reason=_reason(listing, within, budget_usd, is_top=(i == 0),
                           query=query, below_market=bm),
            below_market=bm,
        ))
    return ranked
