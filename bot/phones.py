"""Seller phone extraction: what OLX actually exposes (verified 2026-12-20).

Findings from the live OLX Uzbekistan API:
- Search/detail payloads carry `contact.phone` as a BOOLEAN (True =
  "a phone exists"), never the number itself. `contact.chat` is also
  a boolean: OLX in-app chat is available for the offer.
- The number itself comes from a per-offer endpoint:
      GET https://www.olx.uz/api/v1/offers/{offer_id}/phones/
      -> {"data": {"phones": ["+998 90 1234567"]}}
  Verified live on iPhone and Cobalt offers: most offers return one
  12-digit +998 number; a minority return none or a short local form.
- Listing HTML contains no tel: links and no numbers.
- Description text rarely carries a number (1 of 26 rent offers in
  the sample) and almost never a Telegram @username.

So extraction is layered, best-effort:
  1. phones endpoint (needs the numeric offer id),
  2. contact.phone when an offer payload carries a string value,
  3. phone patterns in the listing text (description/title),
  4. Telegram @username in the listing text (Telegram-channel posts).

Privacy rule for the whole pipeline: full numbers live only in
memory during a run. Logs, proof records and reports carry
`mask_phone()` output only.
"""

from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass, field

from search.normalize import Listing

PHONES_URL = "https://www.olx.uz/api/v1/offers/{offer_id}/phones/"
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept": "application/json",
}

# Uzbek mobile operator prefixes (first two digits of the 9-digit
# subscriber number). Used to tell a phone from a price/mileage.
_UZ_MOBILE_PREFIXES = {
    "20", "33", "50", "55", "77", "88", "90", "91", "93", "94",
    "95", "97", "98", "99",
}

# +998 90 123 45 67 / 998901234567 / 90 123-45-67 / (90) 123 45 67
_PHONE_RE = re.compile(
    r"(?:\+?998|8)?[\s\-()]*"
    r"(?P<code>\d{2})[\s\-()]*"
    r"(?P<a>\d{3})[\s\-()]*"
    r"(?P<b>\d{2})[\s\-()]*"
    r"(?P<c>\d{2})\b"
)
_USERNAME_RE = re.compile(r"(?:t\.me/|@)([A-Za-z][A-Za-z0-9_]{4,31})")


def normalize_phone(raw) -> str | None:
    """Any Uzbek phone spelling -> '+998XXXXXXXXX', or None.

    Accepts '+998 90 123 45 67', '998901234567', '90 123 45 67',
    '8 90 123 45 67'. Rejects prices and short numbers: the result
    must be 12 digits starting 998 with a known mobile prefix.
    """
    if raw is None or isinstance(raw, bool):
        return None
    digits = re.sub(r"\D", "", str(raw))
    if digits.startswith("998") and len(digits) == 12:
        subscriber = digits[3:]
    elif len(digits) == 10 and digits.startswith("8"):
        subscriber = digits[1:]
    elif len(digits) == 9:
        subscriber = digits
    else:
        return None
    if subscriber[:2] not in _UZ_MOBILE_PREFIXES:
        return None
    return "+998" + subscriber


def mask_phone(phone: str | None) -> str:
    """'+998901234567' -> '+998 ** *** ** 67'. Safe for logs/reports."""
    if not phone:
        return ""
    digits = re.sub(r"\D", "", phone)
    tail = digits[-2:] if len(digits) >= 2 else "**"
    return f"+998 ** *** ** {tail}"


def extract_phones_from_text(text: str) -> list[str]:
    """Normalized phones mentioned in free text (deduplicated)."""
    found: list[str] = []
    for m in _PHONE_RE.finditer(text or ""):
        candidate = normalize_phone(
            m.group("code") + m.group("a") + m.group("b") + m.group("c")
        )
        # A bare 9-digit match needs separators or a +998/8 prefix in
        # the raw match, otherwise prices like 901234567 UZS collide.
        raw = m.group(0)
        if candidate and (re.search(r"[\s\-()]", raw) or raw.startswith(("+", "998", "8"))):
            if candidate not in found:
                found.append(candidate)
    return found


def extract_username_from_text(text: str) -> str:
    m = _USERNAME_RE.search(text or "")
    return m.group(1) if m else ""


def phones_from_olx_payload(payload: dict) -> list[str]:
    """Parse the /phones/ endpoint body: {"data": {"phones": [...]}}."""
    phones = []
    data = payload.get("data") if isinstance(payload, dict) else None
    raw_list = data.get("phones") if isinstance(data, dict) else None
    for raw in raw_list or []:
        phone = normalize_phone(raw)
        if phone and phone not in phones:
            phones.append(phone)
    return phones


def fetch_olx_phones(offer_id, fetcher=None) -> list[str]:
    """GET the per-offer phones endpoint. `fetcher(url)->dict` for tests."""
    if not offer_id:
        return []
    url = PHONES_URL.format(offer_id=offer_id)
    try:
        if fetcher is not None:
            payload = fetcher(url)
        else:
            req = urllib.request.Request(url, headers=_HEADERS)
            with urllib.request.urlopen(req, timeout=20) as resp:
                payload = json.loads(resp.read().decode("utf-8", "replace"))
    except Exception as exc:
        print(f"[phones] OLX phones failed for offer {offer_id}: {type(exc).__name__}")
        return []
    return phones_from_olx_payload(payload)


_OFFER_ID_PATTERNS = (
    re.compile(r"/api/v1/offers/(\d{5,})"),
    re.compile(r'"offer_?id"\s*:\s*"?(\d{5,})"?', re.I),
    re.compile(r'"offerId"\s*:\s*"?(\d{5,})"?'),
    re.compile(r'data-offer-id="(\d{5,})"'),
)


def olx_offer_id_from_html(html_text: str) -> str:
    """Best-effort numeric offer id from a listing page's embedded state."""
    for pattern in _OFFER_ID_PATTERNS:
        m = pattern.search(html_text or "")
        if m:
            return m.group(1)
    return ""


def fetch_listing_html(url: str, fetcher=None) -> str:
    if fetcher is not None:
        return fetcher(url)
    req = urllib.request.Request(url, headers={**_HEADERS, "Accept": "text/html"})
    with urllib.request.urlopen(req, timeout=25) as resp:
        return resp.read().decode("utf-8", "replace")


@dataclass
class SellerContact:
    """How Savdo can reach one seller. `phone` is in-memory only."""

    phone: str = ""                    # normalized +998..., never logged raw
    telegram_username: str = ""        # without @
    olx_chat_available: bool = False   # contact.chat from the offer payload
    olx_offer_id: str = ""
    seller_name: str = ""
    sources: list = field(default_factory=list)  # where each piece came from

    @property
    def phone_masked(self) -> str:
        return mask_phone(self.phone)

    @property
    def reachable(self) -> bool:
        return bool(self.phone or self.telegram_username or self.olx_chat_available)

    def public_dict(self) -> dict:
        """Log-safe view: masked phone, no raw number anywhere."""
        return {
            "phone_masked": self.phone_masked,
            "telegram_username": self.telegram_username,
            "olx_chat_available": self.olx_chat_available,
            "olx_offer_id": self.olx_offer_id,
            "seller_name": self.seller_name,
            "sources": list(self.sources),
        }


def contact_from_olx_offer(offer: dict) -> SellerContact:
    """SellerContact from a raw OLX offer payload (search or detail)."""
    contact = SellerContact(olx_offer_id=str(offer.get("id") or ""))
    raw_contact = offer.get("contact") or {}
    if isinstance(raw_contact, dict):
        contact.seller_name = str(raw_contact.get("name") or "")
        contact.olx_chat_available = raw_contact.get("chat") is True
        phone = normalize_phone(raw_contact.get("phone"))
        if phone:
            contact.phone = phone
            contact.sources.append("olx_contact")
    user = offer.get("user") or {}
    if isinstance(user, dict) and not contact.seller_name:
        contact.seller_name = str(user.get("name") or "")
    text = f"{offer.get('title') or ''}\n{offer.get('description') or ''}"
    if not contact.phone:
        phones = extract_phones_from_text(text)
        if phones:
            contact.phone = phones[0]
            contact.sources.append("listing_text")
    username = extract_username_from_text(text)
    if username:
        contact.telegram_username = username
        contact.sources.append("listing_text")
    return contact


def extract_seller_contact(
    listing: Listing,
    offer: dict | None = None,
    phones_fetcher=None,
    html_fetcher=None,
    fetch_phones: bool = True,
) -> SellerContact:
    """Layered extraction for one listing. Network only when needed:
    the phones endpoint runs when we have an offer id and no phone yet;
    the listing page is fetched only to recover a missing offer id.
    """
    if offer is not None:
        contact = contact_from_olx_offer(offer)
    else:
        contact = SellerContact(
            olx_offer_id=getattr(listing, "offer_id", "") or "",
            olx_chat_available=bool(getattr(listing, "olx_chat", False)),
            seller_name=getattr(listing, "seller_name", "") or "",
        )
        username = (listing.seller_contact or "").lstrip("@")
        if username and not username.startswith("http"):
            contact.telegram_username = username
            contact.sources.append("listing_contact")
        phones = extract_phones_from_text(listing.text)
        if phones:
            contact.phone = phones[0]
            contact.sources.append("listing_text")
        if not contact.telegram_username:
            username = extract_username_from_text(listing.text)
            if username:
                contact.telegram_username = username
                contact.sources.append("listing_text")

    if listing.source == "olx" and not contact.olx_offer_id and listing.url:
        try:
            contact.olx_offer_id = olx_offer_id_from_html(
                fetch_listing_html(listing.url, fetcher=html_fetcher)
            )
            if contact.olx_offer_id:
                contact.sources.append("listing_html")
        except Exception as exc:
            print(f"[phones] listing page fetch failed: {type(exc).__name__}")

    if fetch_phones and not contact.phone and contact.olx_offer_id:
        phones = fetch_olx_phones(contact.olx_offer_id, fetcher=phones_fetcher)
        if phones:
            contact.phone = phones[0]
            contact.sources.append("olx_phones_endpoint")
    return contact
