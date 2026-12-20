"""Common listing shape + price parsing for every marketplace source.

Prices in Uzbekistan listings appear as USD ("$500", "500$"), UZS
("6 400 000 so'm", "6.4 mln", "500 ming") and mixed forms. Everything
is normalized to both currencies using a configurable rate so ranking
can compare across sources.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

DEFAULT_UZS_PER_USD = 12800


def uzs_per_usd() -> float:
    """Config rate (env UZS_PER_USD). A config value, not a live FX feed."""
    try:
        value = float(os.environ.get("UZS_PER_USD", "") or DEFAULT_UZS_PER_USD)
        return value if value > 0 else float(DEFAULT_UZS_PER_USD)
    except ValueError:
        return float(DEFAULT_UZS_PER_USD)


@dataclass
class Listing:
    source: str                      # "olx" | "birbir" | "telegram:<channel>"
    title: str
    url: str
    price_usd: float | None = None
    price_uzs: int | None = None
    location: str = ""
    description: str = ""
    posted_at: str = ""              # ISO-ish string when the source gives one
    seller_contact: str = ""         # @username when known (Telegram posts)
    offer_id: str = ""               # marketplace numeric id (OLX), for outreach
    olx_chat: bool = False           # OLX in-app chat available for this offer
    seller_name: str = ""            # display name from the offer payload
    # Filled by condition.extract_condition
    battery_pct: int | None = None
    storage_gb: int | None = None
    condition_notes: list = field(default_factory=list)
    damage_flags: set = field(default_factory=set)  # display|camera|case|faceid

    def fill_prices(self) -> "Listing":
        rate = uzs_per_usd()
        if self.price_usd is None and self.price_uzs:
            self.price_usd = round(self.price_uzs / rate, 2)
        if self.price_uzs is None and self.price_usd:
            self.price_uzs = int(round(self.price_usd * rate))
        return self

    @property
    def text(self) -> str:
        return f"{self.title}\n{self.description}".strip()


_NUM = r"\d[\d\s.,]*\d|\d"
_MLN_RE = re.compile(rf"({_NUM})\s*(?:mln|million|млн|миллион\w*)", re.I)
_MING_RE = re.compile(rf"({_NUM})\s*(?:ming|тыс\w*|тысяч\w*)", re.I)
_USD_RE = re.compile(rf"(?:\$|usd|доллар\w*|y\.?e\.?)\s*({_NUM})|({_NUM})\s*(?:\$|usd|доллар\w*|y\.?e\.?)", re.I)
_UZS_RE = re.compile(rf"({_NUM})\s*(?:so['ʼ’]?m|сум\w*|uzs|сўм)", re.I)
_BARE_RE = re.compile(rf"({_NUM})")


def _num_value(token: str, decimal_ok: bool = False) -> float | None:
    t = token.strip().replace("\u00a0", " ")
    if not t:
        return None
    if decimal_ok and re.fullmatch(r"\d+[.,]\d{1,3}", t):
        return float(t.replace(",", "."))
    if re.fullmatch(r"\d{1,3}([ .]\d{3})+", t):
        return float(re.sub(r"[ .]", "", t))
    if re.fullmatch(r"\d+[.,]\d{1,2}", t):
        return float(t.replace(",", "."))
    digits = re.sub(r"\D", "", t)
    return float(digits) if digits else None


def _drop_leading_year(token: str) -> str:
    """'2020 200' before 'mln' is year + amount, not 2,020,200 mln.

    The greedy number token spans the space between a model year and
    the budget ("Malibu 2020 200 mln"), which once produced a budget
    of 2 trillion so'm and an over-budget "agreed" card. Drop a
    leading 4-digit year when another number follows it.
    """
    parts = token.strip().split()
    if len(parts) > 1 and re.fullmatch(r"(19|20)\d{2}", parts[0]):
        return " ".join(parts[1:])
    return token


def parse_price_text(text: str) -> tuple[float | None, int | None]:
    """Extract (price_usd, price_uzs) from free text. Either may be None.

    Handles: "$500", "500$", "500 USD", "6 400 000 so'm", "6.4 mln",
    "6,4 млн", "500 ming", and a bare large number as UZS.
    """
    if not text:
        return None, None
    low = text.lower()
    rate = uzs_per_usd()

    m = _MLN_RE.search(low)
    if m:
        v = _num_value(_drop_leading_year(m.group(1)), decimal_ok=True)
        if v:
            uzs = int(round(v * 1_000_000))
            return round(uzs / rate, 2), uzs
    m = _MING_RE.search(low)
    if m:
        v = _num_value(_drop_leading_year(m.group(1)), decimal_ok=True)
        if v:
            uzs = int(round(v * 1_000))
            return round(uzs / rate, 2), uzs
    m = _USD_RE.search(low)
    if m:
        token = m.group(1) or m.group(2)
        # "iPhone 15 500$": the greedy token spans model + price and
        # would read 15,500 USD. "Samsung S23 12/256 400$": the token
        # spans storage + price and would read 256,400 USD. When a
        # phone model word precedes a multi-part token whose head is
        # a model number or a storage size, the price is the last part.
        parts = token.strip().split()
        _storage_heads = {"32", "64", "128", "256", "512", "1024"}
        if (len(parts) > 1 and parts[0].isdigit()
                and (int(parts[0]) < 100 or parts[0] in _storage_heads)
                and any(w in low for w in ("iphone", "galaxy", "samsung",
                                           "redmi", "pixel", "pro max", "айфон"))):
            token = parts[-1]
        v = _num_value(token)
        if v and v >= 10:
            return float(v), int(round(v * rate))
    m = _UZS_RE.search(low)
    if m:
        v = _num_value(m.group(1))
        if v and v >= 10_000:
            return round(v / rate, 2), int(v)
    # Bare large number: treat as UZS (phone/car prices in som).
    for m in _BARE_RE.finditer(low):
        v = _num_value(m.group(1))
        if v and v >= 100_000:
            return round(v / rate, 2), int(v)
    return None, None


def parse_budget(text: str) -> float | None:
    """Buyer budget -> USD. "$500"/"500" -> 500; "6.4 mln"/"6400000" -> UZS converted."""
    if not text:
        return None
    low = text.lower().strip()
    usd, uzs = parse_price_text(low)
    if usd:
        return usd
    m = _BARE_RE.search(low)
    if m:
        v = _num_value(m.group(1))
        if v:
            if v >= 100_000:
                return round(v / uzs_per_usd(), 2)
            return float(v)
    return None


def fmt_usd(value: float | None) -> str:
    if value is None:
        return "price not listed"
    return f"${value:,.0f}" if value == int(value) else f"${value:,.2f}"


def fmt_uzs(value: int | None) -> str:
    if not value:
        return ""
    return f"{value:,}".replace(",", " ") + " so'm"
