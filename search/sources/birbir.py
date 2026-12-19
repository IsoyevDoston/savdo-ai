"""Birbir (birbir.uz) source, defensive.

birbir.uz currently answers automated requests with 403 / dropped
connections (verified 2026-12-19), so this source tries the public
search page, parses listing cards when HTML comes back, and otherwise
returns [] with a logged reason. The agent keeps working on OLX +
Telegram while Birbir stays blocked.
"""

from __future__ import annotations

import html
import re
import urllib.parse
import urllib.request

from ..normalize import Listing, parse_price_text

SEARCH_URL = "https://birbir.uz/search"
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "uz,ru;q=0.9,en;q=0.8",
}

_CARD_LINK_RE = re.compile(
    r'href="(?P<url>(?:https://birbir\.uz)?/(?:ad|ads|product|item|obyavlenie)/[^"]+)"',
    re.I,
)
_TAG_RE = re.compile(r"<[^>]+>")


def _text(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(_TAG_RE.sub(" ", fragment or ""))).strip()


def parse_birbir_html(page: str) -> list[Listing]:
    """Parse listing cards out of a Birbir search page (best effort)."""
    if not page:
        return []
    listings: list[Listing] = []
    seen: set[str] = set()
    for m in _CARD_LINK_RE.finditer(page):
        url = m.group("url")
        if url.startswith("/"):
            url = "https://birbir.uz" + url
        if url in seen:
            continue
        seen.add(url)
        window = page[m.start():m.start() + 2500]
        text = _text(window)
        # Title: first substantial text chunk; price from the same window.
        title_match = re.search(r"(?:title|alt)=\"([^\"]{8,120})\"", window)
        title = html.unescape(title_match.group(1)).strip() if title_match else text[:90]
        if len(title) < 5:
            continue
        usd, uzs = parse_price_text(text)
        listings.append(
            Listing(
                source="birbir",
                title=title,
                url=url,
                price_usd=usd,
                price_uzs=uzs,
                description=text[:400],
            ).fill_prices()
        )
    return listings


def search_birbir(query: str, limit: int = 20, fetcher=None) -> list[Listing]:
    url = f"{SEARCH_URL}?{urllib.parse.urlencode({'q': query})}"
    try:
        if fetcher is not None:
            page = fetcher(url)
        else:
            req = urllib.request.Request(url, headers=_HEADERS)
            with urllib.request.urlopen(req, timeout=20) as resp:
                page = resp.read().decode("utf-8", "replace")
    except Exception as exc:
        print(f"[search] Birbir unavailable: {type(exc).__name__}: {exc}")
        return []
    return parse_birbir_html(page)[:limit]
