"""Characteristic extraction + filter (deck slides 3-4).

Listings rarely state everything. This module parses what the text
does say (year, mileage, transmission, fuel, paint for cars; storage,
battery, opened/repaired for phones; rooms for rent) and classifies
each listing against a BuyerRequest:

  matches  every required characteristic is present and fits
  missing  nothing contradicts the request, but data is absent
           -> the bot asks the seller (clarification, slide 3 step 3)
  fails    a stated characteristic breaks the request
           -> the bot exits politely BEFORE haggling

Seller answers to clarification questions are parsed with the same
extractors, so the live Telethon path and the simulation share logic.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .condition import extract_battery_pct, extract_ram_gb, extract_storage_gb
from .normalize import Listing
from .requests import BuyerRequest, _CAR_MODELS

_YEAR_RE = re.compile(r"\b(19\d\d|20\d\d)\b")
_MILEAGE_RES = [
    re.compile(r"(?:probeg|пробег|yurgan|пробега)\D{0,12}?(\d[\d\s.,]*)\s*(ming|тыс\w*|тысяч\w*)?\s*(?:km|км)?", re.I),
    re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:ming|тыс\w*\.?|тысяч\w*)\s*\.?\s*(?:km|км)", re.I),
    re.compile(r"(\d[\d\s]{3,})\s*(?:km|км)\b", re.I),
]
_AUTO_RE = re.compile(r"avtomat|автомат|automatic|akpp|акпп|а/?т\b", re.I)
_MANUAL_RE = re.compile(r"mexanika|механика|manual|mkpp|мкпп|м/?т\b", re.I)
_FUEL_RES = [
    ("petrol", re.compile(r"benzin|бензин|petrol", re.I)),
    ("diesel", re.compile(r"dizel|дизель|diesel", re.I)),
    ("gas", re.compile(r"metan|метан|propan|пропан|gaz\b|газ\b|gbo|гбо", re.I)),
    ("electric", re.compile(r"elektro|электро|electric", re.I)),
]
_NO_PAINT_RE = re.compile(
    r"kraska\s*yo['ʼ’]?q|kraskasiz|без\s*краски|не\s*крашен\w*|no\s*paint|"
    r"kraska\s*bor\s*emas|rodnoy\s*kraska|родн\w*\s*краск\w*|kraska\s*tegm\w*|"
    r"краск\w*\s*нет|без\s*покраски", re.I)
_PAINT_PARTS_RE = re.compile(
    r"(\d+)\s*(?:detal|детал\w*|qism|часть|части)\w*\s*(?:krashen|kraska|крашен\w*|покрашен\w*)|"
    r"(?:krashen|крашен\w*|покрашен\w*)\w*\s*(\d+)\s*(?:detal|детал\w*)", re.I)
_PAINT_ANY_RE = re.compile(
    r"kraska\s*bor|краска\s*есть|krashen|крашен\w*|покрашен\w*|kraska\s*tegan|"
    r"подкрашен\w*|красили|bo['ʼ’]?yalgan", re.I)
_DOCS_RE = re.compile(r"hujjat\w*\s*(?:bor|tayyor|to['ʼ’]?liq)|документ\w*\s*(?:есть|готовы|в порядке)|documents?\s*(?:ready|ok)", re.I)
_OPENED_YES_RE = re.compile(
    r"ochilgan|ochilib|вскрывал\w*|вскрыт\w*|remont\s*(?:bo['ʼ’]?lgan|qilingan)|"
    r"ремонт\s*(?:был|делали)|был\s*в\s*ремонте|opened|repaired|"
    r"ekran\w*\s*almashtirilgan|дисплей\s*менял|экран\s*менял|display\s*replaced", re.I)
_OPENED_NO_RE = re.compile(
    r"ochilmagan|вскрывался\s*нет|не\s*вскрывал\w*|never\s*opened|"
    r"remont\s*bo['ʼ’]?lmagan|без\s*ремонта|не\s*ремонтировался|"
    r"ochilmasdan|zavodskoy|заводск\w*", re.I)
_ROOMS_RE = re.compile(r"\b(\d{1,2})\s*(?:xonali|комнат\w*|rooms?|komnata|комн\.)", re.I)
_AREA_RES = [
    re.compile(r"(\d{2,4}(?:[.,]\d)?)\s*(?:m2|м2|m²|кв\.?\s*м|kv\.?\s*m|kvadrat\w*|квадрат\w*)", re.I),
    re.compile(r"(?:maydon\w*|площад\w*|area)\D{0,10}?(\d{2,4}(?:[.,]\d)?)", re.I),
]
_FLOOR_RES = [
    re.compile(r"(\d{1,2})\s*/\s*\d{1,2}\s*(?:qavat|этаж\w*)", re.I),
    re.compile(r"(\d{1,2})\s*-?\s*(?:qavat|этаж\w*|floor)", re.I),
    re.compile(r"(?:qavat|этаж)\D{0,6}?(\d{1,2})", re.I),
]
_FURNISHED_YES_RE = re.compile(
    r"mebel\w*\s*(?:bilan|bor)|mebellangan|mebelirovann\w*|с\s*мебелью|мебелирован\w*|furnished|mebel\s*bor", re.I)
_FURNISHED_NO_RE = re.compile(r"mebelsiz|mebel\s*yo['ʼ’]?q|без\s*мебели|unfurnished", re.I)
_SHARED_MARKERS = (
    "sherik", "birga yashash", "подселен", "сосед", "roommate", "shared room",
    "yotoqxona", "общежит", "hostel", "xostel", "xona ijaraga",
    "комната в квартире", "komnata v kvartire", "studentlar uchun xona",
    # Gender/student roommate posts: "Qizlarga kvartira, 3 ta qiz olamiz"
    "qizlarga", "qizlar uchun", "qiz olamiz", "qizlarni olamiz",
    "девушкам", "для девушек", "девушек бер", "yigitlarga", "парням",
    "для парней", "studentlarga", "talabalarga", "для студентов", "студентам",
    # "4 bola olamiz" (we take 4 guys) roommate posts (judge R6).
    "bola olamiz", "bolalarni olamiz", "yigit olamiz", "yigitlarni olamiz",
    "sheriklikka", "sherik olamiz", "birga turish", "birga yashashga",
)
# Tashkent districts: variant spellings (Latin/Cyrillic) -> canonical name.
_DISTRICT_VARIANTS = {
    "Yunusobod": ("yunusobod", "yunusabad", "юнусабад"),
    "Mirzo Ulugbek": ("mirzo ulugbek", "mirzo-ulugbek", "мирзо улугбек", "мирзо-улугбек"),
    "Shayxontohur": ("shayxontohur", "shayhantahur", "шайхантахур"),
    "Olmazor": ("olmazor", "almazar", "алмазар"),
    "Chilonzor": ("chilonzor", "chilanzar", "чиланзар"),
    "Yakkasaroy": ("yakkasaroy", "yakkasaray", "яккасарай"),
    "Mirobod": ("mirobod", "mirabad", "мирабад"),
    "Sergeli": ("sergeli", "сергели"),
    "Uchtepa": ("uchtepa", "учтепа"),
    "Bektemir": ("bektemir", "бектемир"),
    "Yashnobod": ("yashnobod", "yashnabad", "яшнабад"),
    "Yangihayot": ("yangihayot", "yangihayat", "янгихаёт", "янгихает"),
}


def canonical_district(text: str) -> str:
    low = (text or "").lower()
    for canonical, variants in _DISTRICT_VARIANTS.items():
        if any(v in low for v in variants):
            return canonical
    return ""


def extract_area_sqm(text: str) -> int | None:
    for rx in _AREA_RES:
        m = rx.search(text or "")
        if m:
            value = float(m.group(1).replace(",", "."))
            # Flats, not warehouses: OLX params render 57.9 m² as 579,
            # and an implausible area must read as missing, not fact.
            if 8 <= value <= 350:
                return int(round(value))
    return None


def extract_floor(text: str) -> int | None:
    for rx in _FLOOR_RES:
        m = rx.search(text or "")
        if m:
            value = int(m.group(1))
            if 1 <= value <= 60:
                return value
    return None


def extract_furnished(text: str) -> bool | None:
    low = (text or "").lower()
    if _FURNISHED_NO_RE.search(low):
        return False
    if _FURNISHED_YES_RE.search(low):
        return True
    return None


def is_shared_listing_text(text: str) -> bool:
    low = (text or "").lower()
    return any(m in low for m in _SHARED_MARKERS)


@dataclass
class Characteristics:
    year: int | None = None
    mileage_km: int | None = None
    transmission: str = ""          # automatic | manual | ""
    fuel: str = ""                  # petrol | diesel | gas | electric | ""
    paint_parts: int | None = None  # 0 = no paint, >=1 painted parts
    documents: bool | None = None
    storage_gb: int | None = None
    ram_gb: int | None = None
    battery_pct: int | None = None
    opened: bool | None = None      # phone opened/repaired
    rooms: int | None = None
    area_sqm: int | None = None     # rent: living area in square metres
    district: str = ""              # rent: canonical Tashkent district
    furnished: bool | None = None   # rent: furniture included
    floor: int | None = None        # rent: floor number
    shared: bool = False            # rent: room in a shared flat / roommate post
    daily_rental: bool = False      # rent: priced per day (kunlik/sutka), not monthly
    model_suffix: str = ""          # phone: pro max | pro | mini | plus | ultra | fe | ""
    model_seen: bool = False        # a phone model pattern was found in text
    model_brand: str = ""           # phone: iphone | samsung | redmi | ...
    model_generation: str = ""      # phone: 15 | s24 | note13 | ...
    car_model: str = ""             # car: canonical model (Cobalt, Nexia, ...)

    def get(self, name: str):
        return getattr(self, name, None)

    def merge(self, other: "Characteristics") -> "Characteristics":
        """Fill still-empty fields from a seller answer."""
        for name in ("year", "mileage_km", "transmission", "fuel",
                     "paint_parts", "documents", "storage_gb", "ram_gb",
                     "battery_pct", "opened", "rooms", "area_sqm",
                     "district", "furnished", "floor"):
            current = getattr(self, name)
            incoming = getattr(other, name)
            if (current is None or current == "") and incoming not in (None, ""):
                setattr(self, name, incoming)
        return self

    def line(self, lang: str = "uz", category: str = "") -> str:
        """Deck card characteristics line: 'автомат · 45 тыс. км · без краски'.

        Category-aware: a rent card never shows car fields (a washing
        machine 'avtomat' in a flat ad is not a gearbox), a phone card
        never shows rent fields, and so on.
        """
        parts: list[str] = []
        show_car = category in ("", "car")
        show_phone = category in ("", "phone")
        show_rent = category in ("", "rent")
        if show_car and self.transmission:
            parts.append({"uz": {"automatic": "avtomat", "manual": "mexanika"},
                          "ru": {"automatic": "автомат", "manual": "механика"},
                          "en": {"automatic": "automatic", "manual": "manual"}}[lang][self.transmission])
        if show_car and self.mileage_km is not None:
            parts.append(f"{self.mileage_km // 1000} ming km" if lang == "uz"
                         else f"{self.mileage_km // 1000} тыс. км" if lang == "ru"
                         else f"{self.mileage_km:,} km")
        if show_car and self.paint_parts is not None:
            if self.paint_parts == 0:
                parts.append({"uz": "kraska yo'q", "ru": "без краски", "en": "no paint"}[lang])
            else:
                parts.append({"uz": f"{self.paint_parts} detal bo'yalgan",
                              "ru": f"{self.paint_parts} деталь крашена" if self.paint_parts == 1 else f"{self.paint_parts} детали крашены",
                              "en": f"{self.paint_parts} part(s) painted"}[lang])
        if show_car and self.fuel:
            parts.append({"uz": {"petrol": "benzin", "diesel": "dizel", "gas": "gaz", "electric": "elektro"},
                          "ru": {"petrol": "бензин", "diesel": "дизель", "gas": "газ", "electric": "электро"},
                          "en": {"petrol": "petrol", "diesel": "diesel", "gas": "gas", "electric": "electric"}}[lang][self.fuel])
        if show_phone and self.storage_gb:
            parts.append(f"{self.storage_gb} GB")
        if show_phone and self.ram_gb:
            parts.append(f"RAM {self.ram_gb} GB")
        if show_phone and self.battery_pct is not None:
            parts.append(f"batareya {self.battery_pct}%" if lang == "uz"
                         else f"батарея {self.battery_pct}%" if lang == "ru"
                         else f"battery {self.battery_pct}%")
        if show_phone and self.opened is False:
            parts.append({"uz": "ochilmagan", "ru": "не вскрывался", "en": "never opened"}[lang])
        elif show_phone and self.opened is True:
            parts.append({"uz": "ochilgan", "ru": "вскрывался", "en": "opened/repaired"}[lang])
        if show_rent and self.rooms:
            parts.append(f"{self.rooms} xonali" if lang == "uz" else f"{self.rooms}-комнатная" if lang == "ru" else f"{self.rooms} rooms")
        if show_rent and self.area_sqm:
            parts.append(f"{self.area_sqm} m²")
        if show_rent and self.district:
            parts.append(self.district)
        if show_rent and self.floor:
            parts.append(f"{self.floor}-qavat" if lang == "uz" else f"{self.floor} этаж" if lang == "ru" else f"floor {self.floor}")
        if show_rent and self.furnished is True:
            parts.append({"uz": "mebel bilan", "ru": "с мебелью", "en": "furnished"}[lang])
        elif show_rent and self.furnished is False:
            parts.append({"uz": "mebelsiz", "ru": "без мебели", "en": "unfurnished"}[lang])
        if show_rent and self.shared:
            parts.append({"uz": "sherik bilan", "ru": "совместное проживание", "en": "shared"}[lang])
        return " · ".join(parts)


def extract_mileage_km(text: str) -> int | None:
    for rx in _MILEAGE_RES:
        m = rx.search(text or "")
        if not m:
            continue
        raw = m.group(1).replace(" ", "").replace(",", ".")
        try:
            value = float(raw)
        except ValueError:
            continue
        thousands = len(m.groups()) > 1 and bool(m.group(2))
        if thousands or value < 1000:
            value *= 1000
        km = int(value)
        if 0 < km < 2_000_000:
            return km
    return None


def extract_paint_parts(text: str) -> int | None:
    low = (text or "").lower()
    m = _PAINT_PARTS_RE.search(low)
    if m:
        return int(m.group(1) or m.group(2))
    if _NO_PAINT_RE.search(low):
        return 0
    if _PAINT_ANY_RE.search(low):
        return 1  # painted, count unstated: treat as at least one part
    return None


def extract_opened(text: str) -> bool | None:
    low = (text or "").lower()
    if _OPENED_NO_RE.search(low):
        return False
    if _OPENED_YES_RE.search(low):
        return True
    return None


def extract_characteristics(text: str) -> Characteristics:
    low = (text or "").lower()
    chars = Characteristics()
    year_m = _YEAR_RE.search(low)
    if year_m:
        chars.year = int(year_m.group(1))
    chars.mileage_km = extract_mileage_km(low)
    if _AUTO_RE.search(low):
        chars.transmission = "automatic"
    elif _MANUAL_RE.search(low):
        chars.transmission = "manual"
    for fuel, rx in _FUEL_RES:
        if rx.search(low):
            chars.fuel = fuel
            break
    chars.paint_parts = extract_paint_parts(low)
    if _DOCS_RE.search(low):
        chars.documents = True
    chars.storage_gb = extract_storage_gb(low)
    chars.ram_gb = extract_ram_gb(low)
    chars.battery_pct = extract_battery_pct(low)
    chars.opened = extract_opened(low)
    rooms_m = _ROOMS_RE.search(low)
    if rooms_m:
        chars.rooms = int(rooms_m.group(1))
    chars.area_sqm = extract_area_sqm(low)
    chars.district = canonical_district(low)
    chars.furnished = extract_furnished(low)
    chars.floor = extract_floor(low)
    chars.shared = is_shared_listing_text(low)
    chars.daily_rental = bool(re.search(
        r"kunlik|sutka|посуточн\w*|сутк\w*|per day|daily rental|kuniga", low))
    suffix, seen = extract_model_suffix(low)
    chars.model_suffix = suffix
    chars.model_seen = seen
    chars.model_brand, chars.model_generation = extract_model_signature(low)
    chars.car_model = next(
        (v for k, v in _CAR_MODELS.items() if re.search(rf"\b{re.escape(k)}\b", low)), "")
    return chars


_PHONE_MODEL_RE = re.compile(
    r"(?:iphone|айфон|samsung|galaxy|redmi|poco|pixel|honor|realme|oppo|vivo)\s*\w*\s*\d+", re.I)
_SUFFIX_RES = [
    ("pro max", re.compile(r"pro\s*max|про\s*макс", re.I)),
    ("pro", re.compile(r"(?:\b|\d)(?:pro|про)\b", re.I)),
    ("ultra", re.compile(r"(?:\b|\d)(?:ultra|ультра)\b", re.I)),
    ("mini", re.compile(r"(?:\b|\d)(?:mini|мини)\b", re.I)),
    ("plus", re.compile(r"(?:\b|\d)(?:plus|плюс)\b", re.I)),
    ("fe", re.compile(r"\bfe\b", re.I)),
]


def extract_model_suffix(text: str) -> tuple[str, bool]:
    """(suffix, model_seen): 'pro max'|'pro'|'mini'|...|'' (base model)."""
    low = (text or "").lower()
    seen = bool(_PHONE_MODEL_RE.search(low))
    for suffix, rx in _SUFFIX_RES:
        if rx.search(low):
            return suffix, seen
    return "", seen


# Generation capture uses (?!\d), not \b: sellers write "15pro" and
# "s23ultra" with no space, and \b after the digits fails there,
# which left the model "missing" forever (rehearsal09 finding).
_MODEL_SIGNATURE_RES = [
    ("iphone", re.compile(r"(?:iphone|айфон)\s*(\d{1,2})(?!\d)", re.I)),
    ("samsung", re.compile(r"(?:samsung\s*)?(?:galaxy\s*)?(fold|flip)\s*(\d{1,2})(?!\d)", re.I)),
    ("samsung", re.compile(r"(?:samsung\s*)?(?:galaxy\s*)?([sazm])\s?(\d{1,2})(?!\d)", re.I)),
    ("redmi", re.compile(r"redmi\s*(note\s*)?(\d{1,2})(?!\d)", re.I)),
    ("poco", re.compile(r"poco\s*([a-z]\d{1,2}|\d{1,2})(?!\d)", re.I)),
    ("pixel", re.compile(r"pixel\s*(\d{1,2})(?!\d)", re.I)),
    ("honor", re.compile(r"honor\s*(\d{1,3})(?!\d)", re.I)),
    ("realme", re.compile(r"realme\s*(\d{1,2})(?!\d)", re.I)),
]


def extract_model_signature(text: str) -> tuple[str, str]:
    """(brand, generation): ('iphone','15'), ('samsung','s24'), ...

    Generation is part of strictness: an iPhone 14 Pro Max is not an
    iPhone 15 Pro Max, and a Galaxy S23 Ultra is not an S24 Ultra,
    even though the suffixes match.
    """
    low = (text or "").lower()
    for brand, rx in _MODEL_SIGNATURE_RES:
        m = rx.search(low)
        if not m:
            continue
        if brand == "samsung" and m.group(0).replace(" ", "") == "m2" \
                and re.search(r"\d\s*m2\b", low):
            # "85 m2" is a flat's area, not a Samsung M2 (judge
            # simulation Dec 20): the bare-letter signature must
            # not fire on the square-metre unit.
            continue
        if brand == "samsung" and m.re.pattern.startswith("(?:samsung"):
            if m.lastindex and m.lastindex >= 2:
                gen = f"{m.group(1)}{m.group(2)}".replace(" ", "")
            else:
                gen = m.group(1)
            return brand, gen.lower()
        if brand == "redmi":
            gen = f"{(m.group(1) or '').strip()}{m.group(2)}"
            return brand, gen.lower()
        return brand, m.group(1).lower()
    return "", ""


def _phone_model_verdict(chars: Characteristics, request: BuyerRequest) -> str | None:
    if not chars.model_seen and not chars.model_brand:
        return "missing"
    req_brand, req_gen = extract_model_signature(request.model.lower())
    if req_brand:
        if not chars.model_brand:
            return "missing"
        if chars.model_brand != req_brand or (req_gen and chars.model_generation != req_gen):
            return "fail"
    req_suffix, _ = extract_model_suffix(request.model.lower())
    return "ok" if chars.model_suffix == req_suffix else "fail"


def characteristics_of(listing: Listing) -> Characteristics:
    """Parse + cache characteristics on the listing object."""
    cached = getattr(listing, "chars", None)
    if cached is None:
        # Location carries rent district / city data on OLX, so it is
        # part of the characteristic text.
        cached = extract_characteristics(listing.text + "\n" + (listing.location or ""))
        listing.chars = cached  # type: ignore[attr-defined]
    return cached


@dataclass
class FilterVerdict:
    status: str                              # matches | missing | fails
    missing_fields: list = field(default_factory=list)
    failed_fields: list = field(default_factory=list)
    detail: dict = field(default_factory=dict)  # field -> ok|missing|fail


def classify(chars: Characteristics, request: BuyerRequest) -> FilterVerdict:
    """Deck slide 4 filter: text match / missing data / fails."""
    detail: dict[str, str] = {}

    def check(name: str, verdict: str):
        detail[name] = verdict

    # Cross-category guard (judge simulation Dec 20): a listing whose
    # text is plainly another category fails outright instead of
    # riding "missing data" into an unconfirmed card. An apartment
    # post (rooms/area/floor, no phone model) is not an iPhone with
    # missing battery data.
    if request.category == "phone" and not chars.model_seen \
            and not chars.model_brand \
            and (chars.rooms or chars.area_sqm or chars.floor
                 or chars.car_model):
        check("category", "fail")
    elif request.category == "car" and chars.model_seen \
            and not chars.car_model:
        check("category", "fail")
    elif request.category == "rent" and (chars.car_model or chars.model_seen) \
            and chars.rooms is None and chars.area_sqm is None:
        check("category", "fail")

    if request.category == "car":
        # Model strictness: a Nexia is never a Cobalt, however well the
        # other characteristics fit (round-3 adversarial finding).
        req_model = (request.model or "").strip()
        if req_model:
            if not chars.car_model:
                check("model", "missing")
            elif chars.car_model.lower() != req_model.lower():
                check("model", "fail")
            else:
                check("model", "ok")
        if chars.year is None:
            check("year", "missing")
        elif (request.year_min and chars.year < request.year_min) or \
                (request.year_max and chars.year > request.year_max):
            check("year", "fail")
        else:
            check("year", "ok")

        if chars.mileage_km is None:
            check("mileage_km", "missing")
        elif request.max_mileage_km and chars.mileage_km > request.max_mileage_km:
            check("mileage_km", "fail")
        else:
            check("mileage_km", "ok")

        if not chars.transmission:
            check("transmission", "missing" if request.transmission else "ok")
        elif request.transmission and chars.transmission != request.transmission:
            check("transmission", "fail")
        else:
            check("transmission", "ok")

        if request.fuel:
            if not chars.fuel:
                check("fuel", "missing")
            elif chars.fuel != request.fuel:
                check("fuel", "fail")
            else:
                check("fuel", "ok")

        if chars.paint_parts is None:
            check("paint", "missing" if request.paint == "no_paint" else "ok")
        elif request.paint == "no_paint" and chars.paint_parts > 0:
            check("paint", "fail")
        else:
            check("paint", "ok")

    elif request.category == "phone":
        # Model strictness: iPhone 13 != 13 mini / 13 Pro / 13 Pro Max.
        model_detail = _phone_model_verdict(chars, request)
        if model_detail:
            check("model", model_detail)
        if chars.storage_gb is None:
            check("storage_gb", "missing" if request.storage_gb else "ok")
        elif request.storage_gb and chars.storage_gb != request.storage_gb:
            check("storage_gb", "fail")
        else:
            check("storage_gb", "ok")

        if chars.ram_gb is None:
            check("ram_gb", "missing" if request.ram_gb else "ok")
        elif request.ram_gb and chars.ram_gb < request.ram_gb:
            check("ram_gb", "fail")
        else:
            check("ram_gb", "ok")

        if chars.battery_pct is None:
            check("battery_pct", "missing" if request.battery_min_pct else "ok")
        elif request.battery_min_pct and chars.battery_pct < request.battery_min_pct:
            check("battery_pct", "fail")
        else:
            check("battery_pct", "ok")

        if chars.opened is None:
            check("opened", "missing" if request.repair == "never_opened" else "ok")
        elif request.repair == "never_opened" and chars.opened:
            check("opened", "fail")
        else:
            check("opened", "ok")

    else:  # rent
        # rooms=0 is a stated (nonsense) requirement, not "any rooms":
        # it must honestly match nothing.
        if chars.rooms is None:
            check("rooms", "missing" if request.rooms is not None else "ok")
        elif request.rooms is not None and chars.rooms != request.rooms:
            check("rooms", "fail")
        else:
            check("rooms", "ok")

        if chars.shared and not request.shared_ok:
            check("shared", "fail")
        else:
            check("shared", "ok")

        # A per-day price is not a monthly rent: "kunlik kvartira
        # 45 000" must never beat a monthly budget as Best.
        if chars.daily_rental and not getattr(request, "daily_ok", False):
            check("daily_rental", "fail")
        else:
            check("daily_rental", "ok")

        if chars.area_sqm is None:
            check("area_sqm", "missing" if request.min_area_sqm else "ok")
        elif request.min_area_sqm and chars.area_sqm < request.min_area_sqm:
            check("area_sqm", "fail")
        else:
            check("area_sqm", "ok")

        req_district = canonical_district(request.district) if request.district else ""
        if req_district:
            if not chars.district:
                check("district", "missing")
            elif chars.district != req_district:
                check("district", "fail")
            else:
                check("district", "ok")
        else:
            check("district", "ok")

        if chars.furnished is None:
            check("furnished", "missing" if request.furnished is not None else "ok")
        elif request.furnished is not None and chars.furnished != request.furnished:
            check("furnished", "fail")
        else:
            check("furnished", "ok")

        if chars.floor is None:
            check("floor", "missing" if request.floor else "ok")
        elif request.floor and chars.floor != request.floor:
            check("floor", "fail")
        else:
            check("floor", "ok")

    failed = [k for k, v in detail.items() if v == "fail"]
    missing = [k for k, v in detail.items() if v == "missing"]
    status = "fails" if failed else ("missing" if missing else "matches")
    return FilterVerdict(status=status, missing_fields=missing,
                         failed_fields=failed, detail=detail)


# -- clarification questions (deck: "Probegi qancha, kraska bormi?") --

_QUESTIONS = {
    "uz": {
        "model": "modeli aniq qaysi?",
        "year": "yili qaysi?", "mileage_km": "probegi qancha?",
        "transmission": "karobkasi avtomatmi yoki mexanikami?",
        "fuel": "qaysi yoqilg'ida yuradi?", "paint": "kraska bormi?",
        "documents": "hujjatlari tayyormi?",
        "storage_gb": "xotirasi qancha (GB)?", "ram_gb": "operativ xotirasi (RAM) qancha?",
        "battery_pct": "batareyasi necha foiz?",
        "opened": "telefon ochilganmi, remont bo'lganmi?",
        "rooms": "necha xonali?", "area_sqm": "maydoni qancha m²?",
        "district": "qaysi tumanda?", "furnished": "mebel bormi?",
        "floor": "nechanchi qavatda?",
    },
    "ru": {
        "model": "какая именно модель?",
        "year": "какой год выпуска?", "mileage_km": "какой пробег?",
        "transmission": "коробка автомат или механика?",
        "fuel": "на каком топливе?", "paint": "краска есть?",
        "documents": "документы готовы?",
        "storage_gb": "сколько памяти (GB)?", "ram_gb": "сколько оперативной памяти (RAM)?",
        "battery_pct": "какой процент батареи?",
        "opened": "телефон вскрывался, ремонт был?",
        "rooms": "сколько комнат?", "area_sqm": "какая площадь в м²?",
        "district": "в каком районе?", "furnished": "мебель есть?",
        "floor": "какой этаж?",
    },
    "en": {
        "model": "which exact model is it?",
        "year": "what year is it?", "mileage_km": "what is the mileage?",
        "transmission": "automatic or manual gearbox?",
        "fuel": "which fuel does it use?", "paint": "any paint work?",
        "documents": "are the documents ready?",
        "storage_gb": "how much storage (GB)?", "ram_gb": "how much RAM?",
        "battery_pct": "what is the battery percentage?",
        "opened": "has the phone been opened or repaired?",
        "rooms": "how many rooms?", "area_sqm": "what is the area in m²?",
        "district": "which district is it in?", "furnished": "is it furnished?",
        "floor": "which floor is it on?",
    },
}

_GREETING = {
    "uz": "Assalomu alaykum! E'loningizni ko'rdim.",
    "ru": "Здравствуйте! Видел ваше объявление.",
    "en": "Hello! I saw your listing.",
}

_POLITE_EXIT = {
    "uz": "Tushundim, rahmat. Bu menga to'g'ri kelmadi, omad tilayman!",
    "ru": "Понял, спасибо. Мне это не подходит, удачи с продажей!",
    "en": "Understood, thanks. This one does not fit my needs. Good luck with the sale!",
}


def clarification_question(missing_fields: list[str], lang: str = "uz",
                           greeting: bool = True) -> str:
    """One seller message asking every missing characteristic."""
    lang = lang if lang in _QUESTIONS else "uz"
    questions = [_QUESTIONS[lang][f] for f in missing_fields if f in _QUESTIONS[lang]]
    if not questions:
        # Never ask about documents when something else is missing.
        questions = [{"uz": "aniq ayta olasizmi?", "ru": "уточните, пожалуйста?",
                      "en": "could you confirm the details?"}[lang]]
    joined = " ".join(q[:1].upper() + q[1:] for q in questions)
    return f"{_GREETING[lang]} {joined}" if greeting else joined


def polite_exit(lang: str = "uz") -> str:
    return _POLITE_EXIT[lang if lang in _POLITE_EXIT else "uz"]


def apply_seller_answer(chars: Characteristics, request: BuyerRequest,
                        answer_text: str) -> FilterVerdict:
    """Merge a seller's clarification answer, re-run the filter."""
    incoming = extract_characteristics(answer_text)
    chars.merge(incoming)
    if incoming.shared:
        chars.shared = True
    return classify(chars, request)
