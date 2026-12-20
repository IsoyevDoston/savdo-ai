"""Structured buyer requests (deck slide 3, step 1: "Запрос").

The buyer describes the item once, with characteristics. Cars: make,
model, year range, max mileage, transmission, fuel, paint, city,
budget in UZS. Phones: model, storage, battery minimum, repair
status, city, budget. Rent: rooms, city, budget per month.

A BuyerRequest is the single object the filter, the clarification
flow, the haggle engine and the result cards all read from.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .normalize import MAX_PLAUSIBLE_UZS, parse_price_text, uzs_per_usd

CATEGORIES = ("car", "phone", "rent")

# Car makes seen in Uzbek listings (Latin + Cyrillic spellings).
_CAR_MAKES = {
    "chevrolet": "Chevrolet", "chevy": "Chevrolet", "шевроле": "Chevrolet",
    "daewoo": "Daewoo", "дэу": "Daewoo", "ravon": "Ravon", "равон": "Ravon",
    "bmw": "BMW", "бмв": "BMW", "mercedes": "Mercedes-Benz", "мерседес": "Mercedes-Benz",
    "toyota": "Toyota", "тойота": "Toyota", "kia": "Kia", "киа": "Kia",
    "hyundai": "Hyundai", "хёндай": "Hyundai", "хундай": "Hyundai",
    "lada": "Lada", "лада": "Lada", "vaz": "VAZ", "ваз": "VAZ",
    "nissan": "Nissan", "ниссан": "Nissan", "honda": "Honda", "хонда": "Honda",
    "audi": "Audi", "ауди": "Audi", "lexus": "Lexus", "лексус": "Lexus",
    "byd": "BYD", "chery": "Chery", "чери": "Chery", "haval": "Haval",
    "volkswagen": "Volkswagen", "vw": "Volkswagen", "ford": "Ford",
    "skoda": "Skoda", "шкода": "Skoda", "renault": "Renault", "рено": "Renault",
    "mazda": "Mazda", "мазда": "Mazda", "opel": "Opel", "опель": "Opel",
}
_CAR_MODELS = {
    "cobalt": "Cobalt", "кобальт": "Cobalt", "nexia": "Nexia", "нексия": "Nexia",
    "spark": "Spark", "спарк": "Spark", "matiz": "Matiz", "матиз": "Matiz",
    "lacetti": "Lacetti", "лачетти": "Lacetti", "gentra": "Gentra", "джентра": "Gentra",
    "malibu": "Malibu", "малибу": "Malibu", "captiva": "Captiva", "каптива": "Captiva",
    "tracker": "Tracker", "трекер": "Tracker", "onix": "Onix", "оникс": "Onix",
    "damas": "Damas", "дамас": "Damas", "tico": "Tico", "тико": "Tico",
    "epica": "Epica", "эпика": "Epica", "cruze": "Cruze", "круз": "Cruze",
    "camry": "Camry", "камри": "Camry", "corolla": "Corolla", "королла": "Corolla",
    "rio": "Rio", "рио": "Rio", "solaris": "Solaris", "солярис": "Solaris",
    "accent": "Accent", "акцент": "Accent", "elantra": "Elantra", "элантра": "Elantra",
    "niva": "Niva", "нива": "Niva", "vesta": "Vesta", "веста": "Vesta",
    "granta": "Granta", "гранта": "Granta", "priora": "Priora", "приора": "Priora",
    # Seller misspellings seen on OLX titles (round-3 rehearsal).
    "lacceti": "Lacetti", "laketti": "Lacetti", "kobalt": "Cobalt",
    "neksiya": "Nexia", "jentra": "Gentra", "malibo": "Malibu",
    "kaptiiva": "Captiva", "treker": "Tracker", "oniks": "Onix",
    "damas": "Damas", "epika": "Epica", "kruz": "Cruze",
}


def _int_or_none(value) -> int | None:
    try:
        if value is None or str(value).strip() == "":
            return None
        return int(float(str(value).replace(" ", "").replace(",", ".")))
    except (ValueError, TypeError):
        return None


def parse_budget_uzs(text) -> int | None:
    """'120 mln', '120 000 000', '3,5 млн', '500$' -> UZS int."""
    if text is None:
        return None
    raw = str(text).strip()
    if not raw:
        return None
    _usd, uzs = parse_price_text(raw)
    if uzs:
        return uzs
    try:
        value = float(raw.replace(" ", "").replace(",", "."))
    except ValueError:
        return None
    # Zero, negative and absurd budgets are no budget at all: the
    # pipeline then reports an honest no-budget state instead of
    # haggling against a nonsense max.
    if value <= 0:
        return None
    # A bare small number in a UZS budget field means millions
    # ("120" in the deck form = 120 mln so'm; "3.5" = 3.5 mln).
    if value < 100_000:
        value = int(round(value * 1_000_000))
    else:
        value = int(value)
    return value if value <= MAX_PLAUSIBLE_UZS else None


@dataclass
class BuyerRequest:
    category: str = "car"               # car | phone | rent
    # car
    make: str = ""
    model: str = ""
    year_min: int | None = None
    year_max: int | None = None
    max_mileage_km: int | None = None
    transmission: str = ""              # automatic | manual | ""
    fuel: str = ""                      # petrol | diesel | gas | electric | ""
    paint: str = "any"                  # no_paint | any
    # phone
    storage_gb: int | None = None
    ram_gb: int | None = None           # minimum RAM in GB
    battery_min_pct: int | None = None
    repair: str = "any"                 # never_opened | any
    # rent
    rooms: int | None = None
    min_area_sqm: int | None = None     # minimum living area, m²
    district: str = ""                  # Tashkent district name
    furnished: bool | None = None       # True requires furniture
    floor: int | None = None            # exact floor wanted
    shared_ok: bool = False             # allow shared/roommate listings
    daily_ok: bool = False              # allow per-day rentals (kunlik/sutka)
    # common
    city: str = ""
    budget_uzs: int | None = None
    lang: str = "uz"                    # seller chat language: uz | ru | en
    raw_text: str = ""

    def __post_init__(self):
        if self.category not in CATEGORIES:
            self.category = "car"
        if self.transmission not in ("automatic", "manual", ""):
            self.transmission = ""
        if self.fuel not in ("petrol", "diesel", "gas", "electric", ""):
            self.fuel = ""
        if self.paint not in ("no_paint", "any"):
            self.paint = "any"
        if self.repair not in ("never_opened", "any"):
            self.repair = "any"
        if self.lang not in ("uz", "ru", "en"):
            self.lang = "uz"
        if self.budget_uzs is not None and not (0 < self.budget_uzs <= MAX_PLAUSIBLE_UZS):
            self.budget_uzs = None

    # -- derived ------------------------------------------------------

    @property
    def item_name(self) -> str:
        if self.category == "car":
            return " ".join(p for p in (self.make, self.model) if p) or "Car"
        if self.category == "rent":
            return f"{self.rooms}-room flat" if self.rooms else "Flat for rent"
        return self.model or "Phone"

    def query_text(self) -> str:
        """Marketplace search query for this request."""
        if self.category == "car":
            return " ".join(p for p in (self.make, self.model) if p) or "mashina"
        if self.category == "rent":
            base = "kvartira arenda" if self.lang == "uz" else "квартира аренда"
            query = f"{self.rooms} xonali {base}" if self.rooms else base
            if self.district:
                query += f" {self.district}"
            return query
        return self.model or "telefon"

    def budget_usd(self) -> float | None:
        if not self.budget_uzs:
            return None
        return round(self.budget_uzs / uzs_per_usd(), 2)

    def required_fields(self) -> list[str]:
        """Characteristics the filter checks (deck slide 4)."""
        if self.category == "car":
            fields = ["year", "mileage_km", "transmission", "paint"]
            if self.fuel:
                fields.append("fuel")
            return fields
        if self.category == "phone":
            fields = ["storage_gb", "ram_gb", "battery_pct", "opened"]
            return fields
        fields = ["rooms"]
        if self.min_area_sqm:
            fields.append("area_sqm")
        if self.district:
            fields.append("district")
        if self.furnished is not None:
            fields.append("furnished")
        if self.floor:
            fields.append("floor")
        return fields

    def summary(self, lang: str | None = None) -> str:
        lang = lang or self.lang
        parts = [self.item_name]
        if self.category == "car":
            if self.year_min or self.year_max:
                parts.append(f"{self.year_min or ''}–{self.year_max or ''}".strip("–"))
            if self.max_mileage_km:
                parts.append(f"≤{self.max_mileage_km // 1000} ming km" if lang == "uz"
                             else f"≤{self.max_mileage_km // 1000} тыс. км" if lang == "ru"
                             else f"≤{self.max_mileage_km} km")
            if self.transmission:
                parts.append({"uz": {"automatic": "avtomat", "manual": "mexanika"},
                              "ru": {"automatic": "автомат", "manual": "механика"},
                              "en": {"automatic": "automatic", "manual": "manual"}}[lang][self.transmission])
            if self.paint == "no_paint":
                parts.append({"uz": "kraska yo'q", "ru": "без краски", "en": "no paint"}[lang])
        elif self.category == "phone":
            if self.storage_gb:
                parts.append(f"{self.storage_gb} GB")
            if self.ram_gb:
                parts.append(f"RAM ≥{self.ram_gb} GB")
            if self.battery_min_pct:
                parts.append(f"batareya ≥{self.battery_min_pct}%" if lang == "uz"
                             else f"батарея ≥{self.battery_min_pct}%" if lang == "ru"
                             else f"battery ≥{self.battery_min_pct}%")
            if self.repair == "never_opened":
                parts.append({"uz": "ochilmagan", "ru": "не вскрывался", "en": "never opened"}[lang])
        else:
            if self.rooms:
                parts.append(f"{self.rooms} xonali" if lang == "uz" else f"{self.rooms}-комнатная" if lang == "ru" else f"{self.rooms} rooms")
            if self.min_area_sqm:
                parts.append(f"≥{self.min_area_sqm} m²")
            if self.district:
                parts.append(self.district)
            if self.floor:
                parts.append(f"{self.floor}-qavat" if lang == "uz" else f"{self.floor} этаж" if lang == "ru" else f"floor {self.floor}")
            if self.furnished is True:
                parts.append({"uz": "mebel bilan", "ru": "с мебелью", "en": "furnished"}[lang])
        if self.city:
            parts.append(self.city)
        if self.budget_uzs:
            mln = self.budget_uzs / 1_000_000
            parts.append(f"≤{mln:g} mln" if lang != "ru" else f"≤{mln:g} млн")
        return ", ".join(parts)

    def to_dict(self) -> dict:
        return {
            "category": self.category, "make": self.make, "model": self.model,
            "year_min": self.year_min, "year_max": self.year_max,
            "max_mileage_km": self.max_mileage_km,
            "transmission": self.transmission, "fuel": self.fuel,
            "paint": self.paint, "storage_gb": self.storage_gb,
            "ram_gb": self.ram_gb,
            "battery_min_pct": self.battery_min_pct, "repair": self.repair,
            "rooms": self.rooms, "min_area_sqm": self.min_area_sqm,
            "district": self.district, "furnished": self.furnished,
            "floor": self.floor, "shared_ok": self.shared_ok,
            "daily_ok": self.daily_ok,
            "city": self.city,
            "budget_uzs": self.budget_uzs, "budget_usd": self.budget_usd(),
            "lang": self.lang, "summary": self.summary(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "BuyerRequest":
        keys = ("category", "make", "model", "year_min", "year_max",
                "max_mileage_km", "transmission", "fuel", "paint",
                "storage_gb", "ram_gb", "battery_min_pct", "repair", "rooms",
                "min_area_sqm", "district", "furnished", "floor", "shared_ok",
                "daily_ok",
                "city", "budget_uzs", "lang", "raw_text")
        return cls(**{k: data[k] for k in keys if k in data})

    @classmethod
    def from_params(cls, params: dict) -> "BuyerRequest":
        """Web form / API params (flat dict of strings)."""
        def g(name, default=""):
            value = params.get(name, default)
            if isinstance(value, list):
                value = value[0] if value else default
            return str(value).strip()

        category = g("category", "car").lower()
        if g("budget_uzs"):
            # budget_uzs is literal so'm everywhere (API + MCP
            # schema). Only the form's "budget" field means mln:
            # budget_uzs=500 must never become 500 mln (judge R6).
            raw_uzs = _int_or_none(g("budget_uzs"))
            budget = raw_uzs if raw_uzs and 0 < raw_uzs <= MAX_PLAUSIBLE_UZS else None
        else:
            budget = parse_budget_uzs(g("budget"))
        mileage = _int_or_none(g("max_mileage_km") or g("mileage"))
        if mileage is not None and mileage < 1000:  # typed in thousands
            mileage *= 1000
        return cls(
            category=category,
            make=g("make"), model=g("model") or g("q"),
            year_min=_int_or_none(g("year_min")), year_max=_int_or_none(g("year_max")),
            max_mileage_km=mileage,
            transmission=g("transmission").lower(),
            fuel=g("fuel").lower(),
            paint="no_paint" if g("paint").lower() in ("no_paint", "no", "none", "1") else "any",
            storage_gb=_int_or_none(g("storage_gb") or g("storage")),
            ram_gb=_int_or_none(g("ram_gb") or g("ram")),
            battery_min_pct=_int_or_none(g("battery_min_pct") or g("battery_min")),
            repair="never_opened" if g("repair").lower() in ("never_opened", "never", "1") else "any",
            rooms=_int_or_none(g("rooms")),
            min_area_sqm=_int_or_none(g("min_area_sqm") or g("area_sqm") or g("min_area")),
            district=g("district"),
            furnished=(True if g("furnished").lower() in ("1", "true", "yes", "furnished")
                       else False if g("furnished").lower() in ("0", "false", "no", "unfurnished")
                       else None),
            floor=_int_or_none(g("floor")),
            shared_ok=g("shared_ok").lower() in ("1", "true", "yes") or g("shared").lower() in ("1", "true", "yes"),
            daily_ok=g("daily_ok").lower() in ("1", "true", "yes") or g("daily").lower() in ("1", "true", "yes"),
            city=g("city") or g("location"),
            budget_uzs=budget,
            lang=g("lang", "uz").lower() or "uz",
        )

    @classmethod
    def parse_free_text(cls, text: str) -> "BuyerRequest":
        """Parse a deck-style request line in Uzbek, Russian or English.

        "Cobalt, 2019–2022, автомат, до 80 тыс. км, до 120 млн"
        "iPhone 13, 128 GB, batareya 85% dan yuqori, ochilmagan, 3,5 mln"
        """
        raw = (text or "").strip()
        low = raw.lower()
        req = cls(raw_text=raw)
        req.lang = "ru" if sum(1 for ch in raw if "\u0400" <= ch <= "\u04ff") >= 2 else "uz"

        # budget: "до 120 млн", "120 mln gacha", "3,5 mln"
        # Car generation digits must not merge into the budget number:
        # "Malibu 2 210 mln" is Malibu gen 2 with a 210 mln budget,
        # not a 2210 mln budget (real-case test, Dec 20). Strip
        # "<model> <single digit>" before the price parse.
        budget_text = low
        for _model in _CAR_MODELS:
            budget_text = re.sub(rf"\b{re.escape(_model)}\s+\d\b", _model, budget_text)
        _usd, uzs = parse_price_text(budget_text)
        if uzs:
            req.budget_uzs = uzs

        # City (all categories): Toshkent/Tashkent/Ташкент -> Tashkent.
        _city_map = {
            "toshkent": "Tashkent", "tashkent": "Tashkent", "ташкент": "Tashkent",
            "samarqand": "Samarkand", "samarkand": "Samarkand", "самарканд": "Samarkand",
            "buxoro": "Bukhara", "бухара": "Bukhara", "farg'ona": "Fergana", "фергана": "Fergana",
            "andijon": "Andijan", "андижан": "Andijan", "namangan": "Namangan",
            "наманган": "Namangan", "nukus": "Nukus", "нукус": "Nukus",
            "qarshi": "Karshi", "карши": "Karshi",
        }
        for variant, canonical in _city_map.items():
            if re.search(rf"\b{re.escape(variant)}\b", low):
                req.city = canonical
                break

        # phone? Russian/Cyrillic brand words normalize to the Latin
        # model names sellers also use ("Айфон 15 Про Макс" -> iPhone).
        low_phone = low
        for cyr, lat in (("айфон", "iphone"), ("ayfon", "iphone"),
                         ("самсунг", "samsung"), ("samsun", "samsung"),
                         ("галакси", "galaxy"), ("galaksi", "galaxy"),
                         ("редми", "redmi"),
                         ("поко", "poco"), ("пиксель", "pixel"),
                         ("про макс", "pro max"), ("про", "pro"),
                         ("макс", "max"), ("ультра", "ultra"),
                         ("мини", "mini"), ("плюс", "plus")):
            low_phone = re.sub(rf"\b{re.escape(cyr)}\b", lat, low_phone)
        phone_m = re.search(
            r"\b(iphone\s*\d+(?:\s*(?:pro\s*max|pro|plus|mini|fe))?"
            r"|samsung\s*(?:galaxy\s*)?(?:[sazm]\s?\d{1,2}|fold\s*\d|flip\s*\d)(?:\s*(?:ultra|plus|fe))?"
            r"|galaxy\s*(?:[sazm]\s?\d{1,2})(?:\s*(?:ultra|plus|fe))?"
            r"|redmi\s*(?:note\s*)?\d+(?:\s*(?:pro|plus))?"
            r"|poco\s*[a-z]?\d+(?:\s*(?:pro|ultra))?"
            r"|pixel\s*\d+(?:\s*(?:pro|a))?)\b", low_phone)
        rent_m = re.search(r"\b(\d{1,2})\s*(?:xonali|комнат\w*|rooms?)\b", low)
        car_model = next((v for k, v in _CAR_MODELS.items() if re.search(rf"\b{re.escape(k)}\b", low)), "")
        car_make = next((v for k, v in _CAR_MAKES.items() if re.search(rf"\b{re.escape(k)}\b", low)), "")

        if phone_m:
            req.category = "phone"
            req.model = re.sub(r"\s+", " ", phone_m.group(1)).title().replace("Iphone", "iPhone")
            # Storage: "256 GB", "12/256", or a bare "256" after the model
            # ("iPhone 15 Pro Max 256", "Samsung Galaxy S23 256").
            from .condition import extract_ram_gb, extract_storage_gb
            req.storage_gb = extract_storage_gb(low)
            req.ram_gb = extract_ram_gb(low)
            battery = re.search(r"(?:batareya|battery|батаре\w*|аккумулятор)\D{0,15}?(\d{2,3})\s*%", low) or \
                re.search(r"(?:batareya|battery|батаре\w*|аккумулятор)\s*(?:≥|>=|dan yuqori|dan ko'p|от)?\s*(\d{2,3})\b", low) or \
                re.search(r"(\d{2,3})\s*%", low)
            if battery:
                _bv = int(battery.group(1))
                if 50 <= _bv <= 100:
                    req.battery_min_pct = _bv
            if re.search(r"ochilmagan|не вскрывал\w*|never opened|remont bo['ʼ’]?lmagan|без ремонта", low):
                req.repair = "never_opened"
            return req

        if rent_m or re.search(r"\b(arenda|ijara|аренд\w*|kvartira|квартир\w*|xona|sherik\w*|yotoqxona|комнат\w*|roommate|shared)\b", low):
            req.category = "rent"
            if rent_m:
                req.rooms = int(rent_m.group(1))
            from .characteristics import (
                canonical_district, extract_area_sqm, extract_floor,
                extract_furnished, is_shared_listing_text,
            )
            req.min_area_sqm = extract_area_sqm(low)
            req.district = canonical_district(low)
            req.furnished = extract_furnished(low)
            req.floor = extract_floor(low)
            req.shared_ok = is_shared_listing_text(low)
            req.daily_ok = bool(re.search(r"kunlik|sutka|посуточн|сутк|per day|daily", low))
            return req

        req.category = "car"
        req.make = car_make
        req.model = car_model
        if not req.make and req.model in (
                "Cobalt", "Nexia", "Spark", "Lacetti", "Gentra", "Malibu",
                "Captiva", "Tracker", "Onix", "Damas", "Epica", "Cruze"):
            req.make = "Chevrolet"
        if not req.model:
            # Fallback: first capitalized-ish word that is not a keyword.
            words = re.findall(r"[A-Za-zА-Яа-яЁё]+", raw)
            req.model = words[0] if words else ""
        # Any 19xx/20xx year is a year requirement, including future
        # ones ("Cobalt 2030" must honestly match nothing, not drop
        # the year and deal a 2024 car).
        years = re.findall(r"\b(19\d\d|20\d\d)\b", low)
        if len(years) >= 2:
            req.year_min, req.year_max = int(years[0]), int(years[1])
        elif len(years) == 1:
            req.year_min = req.year_max = int(years[0])
        mileage = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:ming|тыс\w*\.?|тысяч\w*|k)\s*\.?\s*(?:km|км)", low) or \
            re.search(r"(\d[\d\s]{2,})\s*(?:km|км)", low)
        if mileage:
            value = float(mileage.group(1).replace(" ", "").replace(",", "."))
            req.max_mileage_km = int(value * 1000) if value < 1000 else int(value)
        if re.search(r"avtomat|автомат|automatic|akpp|акпп", low):
            req.transmission = "automatic"
        elif re.search(r"mexanika|механика|manual|mkpp|мкпп", low):
            req.transmission = "manual"
        if re.search(r"benzin|бензин|petrol", low):
            req.fuel = "petrol"
        elif re.search(r"dizel|дизель|diesel", low):
            req.fuel = "diesel"
        elif re.search(r"metan|метан|propan|пропан|gaz|газ", low):
            req.fuel = "gas"
        elif re.search(r"elektro|электро|electric", low):
            req.fuel = "electric"
        if re.search(r"kraska yo['ʼ’]?q|без краски|no paint|kraskasiz|не крашен\w*", low):
            req.paint = "no_paint"
        return req
