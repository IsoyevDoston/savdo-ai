"""Condition extraction from listing text (Uzbek / Russian / English).

Sellers describe damage in three languages and a dozen spellings. This
module turns free text into structured flags + short human notes the
buyer can act on: display damage, camera damage, case scratches,
battery percentage, storage, Face ID problems, warranty, box.
"""

from __future__ import annotations

import re

from .normalize import Listing

# (flag, note, patterns) — patterns matched against lowercased text.
_DAMAGE_RULES = [
    ("display", "Display replaced", [
        r"ekran(i)?\s*(almashtirilgan|almashgan|o['ʼ’]?zgargan)",
        r"ekran\w*[^.\n]{0,15}alish\w*",  # colloquial: "ekran alishka/alishgan"
        r"дисплей\s*(менял|заменен|заменён|поменян)",
        r"экран\s*(менял|заменен|заменён|поменян)",
        r"display\s*(replaced|changed)", r"screen\s*(replaced|changed)",
    ]),
    ("imei", "No IMEI registration (SIM may not work in UZ)", [
        r"bez\s*ime\w*", r"без\s*imei", r"imei\s*(нет|not registered)",
        r"imei\s*(yo['ʼ’]?q|yoq)", r"no\s*imei",
        r"imei\w*\s*ro['ʼ’]?yxat\w*\s*(o['ʼ’]?tmagan|yo['ʼ’]?q)",
        r"imei\w*\s*(ro['ʼ’]?yxatdan\s*)?o['ʼ’]?tmagan",
    ]),
    ("display", "Display damage", [
        r"ekran(i)?\s*(singan|yoriq|chizilgan|shikastlangan)",
        r"oyna\w*[^.\n]{0,25}(singan|sinib|yoriq)", r"oldi\s*oyna\w*[^.\n]{0,25}sin",
        r"(дисплей|экран)\s*(разбит|треснут|поцарапан|поврежд)",
        r"(display|screen)\s*(cracked|damaged|scratched|broken)",
        r"cracked\s*(screen|display)",
    ]),
    ("bypass", "iCloud bypass (locked-device risk)", [
        r"\bbypass\b", r"baypas", r"icloud\s*(bor|blok|bloklangan|заблокирован|есть)",
        r"айклауд\s*(есть|заблокирован)",
    ]),
    ("camera", "Camera damage", [
        r"kamera(si)?\s*(ishlamaydi|singan|shikastlangan|muammo)",
        r"камера\s*(не работает|разбита|поврежд|проблем)",
        r"camera\s*(broken|damaged|not working|issue)",
    ]),
    ("case", "Case scratches/damage", [
        r"korpus(i)?\s*(chizilgan|shikastlangan|ezilgan)",
        r"корпус\s*(поцарапан|поврежд|помят|царапин)",
        r"царапин\w*\s*(на корпусе|по корпусу)",
        r"(case|body)\s*(scratched|damaged|dented)", r"scratches\s*on\s*(the\s*)?(case|body)",
        r"chizilgan\s*joy", r"mayda\s*chiziq",
    ]),
    ("sim", "SIM card not reading", [
        r"sim\s*(karta)?\s*(o['ʼ’]?qimaydi|oqimaydi|ishlamaydi)",
        r"sim\s*(не работает|не читает)", r"sim\s*(not working|not reading)",
        r"сим\w*\s*(не работает|не читает)",
    ]),
    ("faceid", "Face ID not working", [
        r"face\s*id\s*(ishlamaydi|yo['ʼ’]?q|muammo)",
        r"face\s*id\s*(не работает|нет|проблем)",
        r"face\s*id\s*(not working|broken|disabled)",
        r"фейс\s*айди\s*не работает",
    ]),
]

_POSITIVE_RULES = [
    ("Like new / ideal condition", [
        r"\bideal\b", r"идеал\w*", r"yangi\s*kabi", r"как\s*новый",
        r"like\s*new", r"holati\s*(ideal|yaxshi|a['ʼ’]?lo)",
        r"состояние\s*(идеал|отличн|хорош)",
    ]),
    ("No damage mentioned", []),  # fallback note, added when nothing else found
    ("Warranty", [r"kafolat", r"гарант\w*", r"warranty"]),
    ("Box and documents", [
        r"quti(si)?\s*(bor|bilan)", r"коробк\w*\s*(есть|в комплекте)",
        r"box\s*(included|with)", r"hujjat\w*\s*bor", r"документ\w*\s*есть",
    ]),
    ("Battery replaced", [
        r"batareya\w*\s*(almashtirilgan|yangi)", r"батаре\w*\s*(менял|замен|новая)",
        r"battery\s*(replaced|new)",
        r"(batre|batareya)\w*[^.\n]{0,20}alish\w*",  # "Batre ekran alishka"
    ]),
]

_BATTERY_RES = [
    re.compile(r"(?:battery|batareya|батарея|аккумулятор|акб|battery health|ёмкость|емкость)\D{0,12}?(\d{2,3})\s*%", re.I),
    re.compile(r"(\d{2,3})\s*%\s*(?:battery|batareya|батарея|аккумулятор|ёмкость|емкость)", re.I),
    re.compile(r"\b(?:bh|battery)\s*[:\-]?\s*(\d{2,3})\b", re.I),
]

_STORAGE_RE = re.compile(r"\b(64|128|256|512|1024)\s*(?:gb|гб|g)\b", re.I)
_STORAGE_TB_RE = re.compile(r"\b(1|2)\s*(?:tb|тб)\b", re.I)


def extract_battery_pct(text: str) -> int | None:
    for rx in _BATTERY_RES:
        m = rx.search(text or "")
        if m:
            value = int(m.group(1))
            if 40 <= value <= 100:
                return value
    return None


def extract_storage_gb(text: str) -> int | None:
    m = _STORAGE_TB_RE.search(text or "")
    if m:
        return int(m.group(1)) * 1024
    m = _STORAGE_RE.search(text or "")
    if m:
        return int(m.group(1))
    return None


def extract_condition(listing: Listing) -> Listing:
    """Fill battery/storage/damage flags/notes on a listing in place."""
    text = listing.text.lower()
    listing.battery_pct = extract_battery_pct(text)
    listing.storage_gb = extract_storage_gb(text)

    notes: list[str] = []
    flags: set[str] = set()
    for flag, note, patterns in _DAMAGE_RULES:
        if any(re.search(p, text) for p in patterns):
            flags.add(flag)
            if note not in notes:
                notes.append(note)

    positives = []
    for note, patterns in _POSITIVE_RULES:
        if patterns and any(re.search(p, text) for p in patterns):
            positives.append(note)

    if listing.battery_pct is not None:
        notes.append(f"Battery {listing.battery_pct}%")
    if "Battery replaced" in positives:
        notes.append("Battery replaced")
    for note in ("Like new / ideal condition", "Warranty", "Box and documents"):
        if note in positives:
            notes.append(note)
    if not notes:
        notes.append("No damage mentioned")

    listing.damage_flags = flags
    listing.condition_notes = notes
    return listing
