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

from .normalize import parse_price_text, uzs_per_usd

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
    # A bare small number in a UZS budget field means millions
    # ("120" in the deck form = 120 mln so'm; "3.5" = 3.5 mln).
    if value < 100_000:
        return int(round(value * 1_000_000))
    return int(value)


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
    battery_min_pct: int | None = None
    repair: str = "any"                 # never_opened | any
    # rent
    rooms: int | None = None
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
            return f"{self.rooms} xonali {base}" if self.rooms else base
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
            fields = ["storage_gb", "battery_pct", "opened"]
            return fields
        return ["rooms"]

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
            if self.battery_min_pct:
                parts.append(f"batareya ≥{self.battery_min_pct}%" if lang == "uz"
                             else f"батарея ≥{self.battery_min_pct}%" if lang == "ru"
                             else f"battery ≥{self.battery_min_pct}%")
            if self.repair == "never_opened":
                parts.append({"uz": "ochilmagan", "ru": "не вскрывался", "en": "never opened"}[lang])
        else:
            if self.rooms:
                parts.append(f"{self.rooms} xonali" if lang == "uz" else f"{self.rooms}-комнатная" if lang == "ru" else f"{self.rooms} rooms")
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
            "battery_min_pct": self.battery_min_pct, "repair": self.repair,
            "rooms": self.rooms, "city": self.city,
            "budget_uzs": self.budget_uzs, "budget_usd": self.budget_usd(),
            "lang": self.lang, "summary": self.summary(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "BuyerRequest":
        keys = ("category", "make", "model", "year_min", "year_max",
                "max_mileage_km", "transmission", "fuel", "paint",
                "storage_gb", "battery_min_pct", "repair", "rooms",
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
        budget = parse_budget_uzs(g("budget_uzs") or g("budget"))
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
            battery_min_pct=_int_or_none(g("battery_min_pct") or g("battery_min")),
            repair="never_opened" if g("repair").lower() in ("never_opened", "never", "1") else "any",
            rooms=_int_or_none(g("rooms")),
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
        _usd, uzs = parse_price_text(low)
        if uzs:
            req.budget_uzs = uzs

        # phone?
        phone_m = re.search(r"\b(iphone\s*\d+(?:\s*(?:pro\s*max|pro|plus|mini|fe))?|samsung\s*galaxy\s*\w+|redmi\s*\w+|poco\s*\w+|pixel\s*\d+)\b", low)
        rent_m = re.search(r"(\d)\s*(?:xonali|комнат\w*|rooms?)\b", low)
        car_model = next((v for k, v in _CAR_MODELS.items() if re.search(rf"\b{re.escape(k)}\b", low)), "")
        car_make = next((v for k, v in _CAR_MAKES.items() if re.search(rf"\b{re.escape(k)}\b", low)), "")

        if phone_m:
            req.category = "phone"
            req.model = re.sub(r"\s+", " ", phone_m.group(1)).title().replace("Iphone", "iPhone")
            storage = re.search(r"\b(64|128|256|512|1024)\s*(?:gb|гб)\b", low)
            if storage:
                req.storage_gb = int(storage.group(1))
            battery = re.search(r"(?:batareya|battery|батаре\w*|аккумулятор)\D{0,15}?(\d{2,3})\s*%", low) or \
                re.search(r"(\d{2,3})\s*%", low)
            if battery:
                req.battery_min_pct = int(battery.group(1))
            if re.search(r"ochilmagan|не вскрывал\w*|never opened|remont bo['ʼ’]?lmagan|без ремонта", low):
                req.repair = "never_opened"
            return req

        if rent_m or re.search(r"\b(arenda|ijara|аренд\w*|kvartira|квартир\w*)\b", low):
            req.category = "rent"
            if rent_m:
                req.rooms = int(rent_m.group(1))
            return req

        req.category = "car"
        req.make = car_make
        req.model = car_model
        if not req.model:
            # Fallback: first capitalized-ish word that is not a keyword.
            words = re.findall(r"[A-Za-zА-Яа-яЁё]+", raw)
            req.model = words[0] if words else ""
        years = re.findall(r"\b(19[89]\d|20[0-2]\d)\b", low)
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
        city = re.search(r"\b(toshkent|ташкент|tashkent|samarqand|самарканд|buxoro|бухара|farg['ʼ’]?ona|фергана|andijon|андижан|namangan|наманган|nukus|нукус|qarshi|карши)\b", low)
        if city:
            req.city = city.group(1).title()
        return req
