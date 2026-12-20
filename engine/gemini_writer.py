"""Gemini wording layer for Savdo AI.

The haggle engine (engine/haggle.py) decides every price and state.
This module only writes the human wording of a message the engine has
already decided: an opening, a counter at an exact offer, a final
offer, an accept, or a polite walk-away.

Hard guardrails, enforced in code after Gemini answers:

- Offers are clamped by the engine before wording is requested.
- Every price parsed out of the Gemini text must be <= buyer max.
- For offer messages, the exact engine offer must appear in the text.
- Opening and walk-away messages must carry no price at all.
- Text that mentions AI/bots, uses markdown, runs long, or spams
  emojis is rejected.
- Any rejection, API error, timeout, or missing key falls back to the
  engine template. The path taken is logged (never the API key).

Languages: Uzbek (Latin), Russian, English. The seller's language is
detected from their messages and mirrored; the buyer can also pin a
language per task.

Transport is plain REST via urllib (no SDK). Tests inject a fake
`http_post`, so no network is needed offline.
"""

from __future__ import annotations

import json
import logging
import os
import random
import re
import urllib.error
import urllib.request

from .haggle import fmt
from .humanizer import detect_language as _humanizer_detect_language
from .humanizer import humanize_message

logger = logging.getLogger("savdo.gemini")

GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_MODEL = "gemini-2.5-flash"

LANG_NAMES = {"uz": "Uzbek (Latin script)", "ru": "Russian", "en": "English"}

# Intents the engine can ask wording for. Offer intents must carry the
# exact engine offer; the others must carry no price.
OFFER_INTENTS = ("counter", "concede", "accept")
NO_PRICE_INTENTS = ("open", "walk")

_INTENT_BRIEFS = {
    "open": "Ask if the item is still for sale and what the price is. Do not name any price.",
    "counter": "Politely say the price is a bit high for you and offer exactly {offer} som, ready to buy today.",
    "concede": "Move up a little and offer exactly {offer} som. Sound like this is close to your limit, friendly, not pushy.",
    "accept": "Agree to buy at exactly {offer} som and ask when you can meet.",
    "walk": "Thank the seller politely and say you will pass for now; ask them to write if the price drops. Do not name any price.",
}

_STYLE_HINTS = [
    "Start casually, like a normal marketplace chat.",
    "Keep it very short, one sentence if possible.",
    "Be friendly and warm, but not over the top.",
    "Sound like a busy person texting quickly.",
    "Use a natural greeting for the language.",
]

_FORBIDDEN_RE = re.compile(
    r"\b(gemini|chatgpt|gpt|bot|ai assistant|artificial intelligence|"
    r"искусственный интеллект|нейросеть|бот)\b|as an ai",
    re.IGNORECASE,
)

# ---------------------------------------------------------------- language

_UZ_MARKERS = [
    "assalomu", "alaykum", "narxi", "narx", "qancha", "sotiladimi",
    "sotiladi", "kelish", "rahmat", "yaxshi", "bo'ladimi", "boladimi",
    "so'm", "som", "ming", "mln", "aka", "opa", "iltimos", "kerak",
    "beraman", "olasizmi", "yozing", "hali", "bormi", "oxirgi",
    "o'", "g'", "qo'sh", "tushundim", "mayli", "qimmat", "arzon",
]

_EN_MARKERS = [
    "hello", "hi ", "hey", "price", "how much", "still available",
    "is this", "for sale", "dollars", "usd", "thanks", "thank you",
    "please", "would you", "can you", "meet", "today", "sell",
]


def detect_language(text: str, default: str = "uz") -> str:
    """Seller language: Cyrillic -> Russian, Uzbek markers -> Uzbek,
    English markers -> English, otherwise the default.

    Delegates to engine/humanizer.detect_language so seller-language
    mirroring and the human voice layer share one implementation.
    """
    return _humanizer_detect_language(text, default=default)


# ---------------------------------------------------------------- price guardrail

_NUM_RE = re.compile(r"\d[\d\s.,]*\d|\d")
_MULTIPLIERS = [
    (re.compile(r"\s*(?:mln|million|млн|миллион\w*)\b"), 1_000_000),
    (re.compile(r"\s*(?:ming|тыс\w*|тысяч\w*)\b"), 1_000),
]


def _token_value(token: str) -> float | None:
    t = token.strip().replace("\u00a0", " ")
    if not t:
        return None
    if re.fullmatch(r"\d{1,3}([ .]\d{3})+", t):  # 3 500 000 / 3.500.000
        return float(re.sub(r"[ .]", "", t))
    if re.fullmatch(r"\d+[.,]\d{1,2}", t):  # 3,5 / 3.5
        return float(t.replace(",", "."))
    digits = re.sub(r"\D", "", t)
    return float(digits) if digits else None


def extract_prices(text: str) -> list[int]:
    """Every plausible som price in a text (small numbers ignored)."""
    if not text:
        return []
    low = text.lower()
    prices: list[int] = []
    for m in _NUM_RE.finditer(low):
        token = m.group()
        tail = low[m.end():m.end() + 16]
        mult = 1
        for pattern, factor in _MULTIPLIERS:
            if pattern.match(tail):
                mult = factor
                break
        # With a multiplier, "2.625 mln" / "3,5 mln" is a decimal.
        if mult > 1 and re.fullmatch(r"\d+[.,]\d{1,3}", token.strip()):
            value = float(token.strip().replace(",", "."))
        else:
            value = _token_value(token)
        if value is None:
            continue
        value *= mult
        if value < 10_000:  # counts, years, "iPhone 13", quantities
            continue
        prices.append(int(value))
    return prices


def _emoji_count(text: str) -> int:
    return sum(
        1 for ch in text
        if "\U0001f300" <= ch <= "\U0001faff" or "\u2600" <= ch <= "\u27bf"
    )


def validate_wording(text: str, intent: str, offer: int | None, max_price: int) -> tuple[bool, str]:
    """Check Gemini wording against the engine decision.

    Returns (ok, reason). Any price above the buyer max fails; offer
    intents must contain the exact engine offer; open/walk must
    contain no price.
    """
    if not text or not text.strip():
        return False, "empty"
    if len(text) > 280:
        return False, "too_long"
    if "**" in text or "##" in text or text.count("\n") > 2:
        return False, "markdown_or_multiline"
    if _FORBIDDEN_RE.search(text):
        return False, "mentions_ai"
    if _emoji_count(text) > 1:
        return False, "emoji_spam"
    prices = extract_prices(text)
    if any(p > max_price for p in prices):
        return False, "price_above_max"
    if intent in NO_PRICE_INTENTS and prices:
        return False, "unexpected_price"
    if intent in OFFER_INTENTS:
        if offer is None:
            return False, "offer_missing"
        if offer > max_price:
            return False, "offer_above_max"
        if offer not in prices:
            return False, "offer_not_stated"
    return True, "ok"


# ---------------------------------------------------------------- Gemini REST

def _default_http_post(url: str, payload: dict, headers: dict, timeout: float) -> dict:
    """POST JSON via urllib; returns parsed JSON. Raises on failure."""
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _extract_text(response: dict) -> str:
    candidates = response.get("candidates") or []
    if not candidates:
        return ""
    parts = (candidates[0].get("content") or {}).get("parts") or []
    return "".join(p.get("text", "") for p in parts).strip()


class GeminiWriter:
    """Writes human wording for engine decisions, template fallback.

    `http_post(url, payload, headers, timeout) -> dict` is injectable
    for tests. Without an API key the writer always returns templates.
    """

    def __init__(self, api_key: str | None = None, model: str | None = None,
                 http_post=None, timeout: float = 10.0, rng: random.Random | None = None):
        self.api_key = (api_key if api_key is not None else os.environ.get("GEMINI_API_KEY", "")).strip()
        self.model = (model or os.environ.get("GEMINI_MODEL", "") or DEFAULT_MODEL).strip()
        self.http_post = http_post or _default_http_post
        self.timeout = timeout
        self.rng = rng or random.Random()

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    def _prompt(self, intent: str, item: str, offer: int | None, lang: str,
                seller_text: str, history: list | None) -> tuple[str, str]:
        system = (
            "You write short Telegram marketplace messages for a real human buyer "
            "in Uzbekistan. Write only the message text, nothing else. "
            "Sound like a person texting, not a salesperson: short, natural, "
            "no markdown, no bullet points, at most one emoji and usually none. "
            "Never mention AI, bots, or that you are automated. "
            "Never state a price other than the exact offer you are given, "
            "and never reveal any maximum or budget."
        )
        brief = _INTENT_BRIEFS[intent].format(offer=fmt(offer) if offer else "")
        casual_hints = {
            "uz": "Casual Uzbek texting letters: sh->w, ch->c, o'->o, g'->g "
                  "(yaxshi->yaxwi, uchun->ucun). Short direct sentences, "
                  "polite siz forms, at most one particle like da.",
            "ru": "Casual short Russian, direct sentences, at most one "
                  "mild particle (ну/же). No slang overload.",
            "en": "Simple direct English, contractions, short sentences.",
        }
        lines = [
            f"Language: write in {LANG_NAMES.get(lang, LANG_NAMES['uz'])}.",
            f"Item: {item}.",
            f"Task: {brief}",
            f"Style: {self.rng.choice(_STYLE_HINTS)}",
            f"Voice: {casual_hints.get(lang, casual_hints['uz'])}",
        ]
        if offer:
            lines.append(f"Write the offer exactly as: {fmt(offer)}")
        if seller_text:
            lines.append(f"Seller's last message: {seller_text!r}")
        if history:
            recent = history[-4:]
            lines.append("Recent chat: " + " | ".join(f"{who}: {txt}" for who, txt in recent))
        return system, "\n".join(lines)

    def _call_gemini(self, system: str, user: str) -> str:
        payload = {
            "system_instruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"temperature": 0.9, "maxOutputTokens": 160},
        }
        headers = {"Content-Type": "application/json", "x-goog-api-key": self.api_key}
        response = self.http_post(
            GEMINI_API_URL.format(model=self.model), payload, headers, self.timeout
        )
        return _extract_text(response)

    def write(self, intent: str, *, item: str, offer: int | None, max_price: int,
              lang: str, template: str, seller_text: str = "",
              history: list | None = None) -> tuple[str, str]:
        """Return (message_text, source) where source is gemini/template.

        The template (engine wording) is returned whenever Gemini is
        unavailable or its text fails validation. Both paths pass
        through the humanizer (casual voice); prices are re-validated
        after humanizing, so wording can never move an offer.
        """
        # Humanized fallback: engine templates usually arrive already
        # humanized via HaggleEngine.say(); humanizing again is a
        # no-op for them and covers direct template callers.
        fallback = humanize_message(template, language=lang)
        if intent not in _INTENT_BRIEFS:
            return fallback, "template"
        # Engine clamps offers; clamp again here so wording can never
        # be asked to state an above-max price.
        if offer is not None:
            offer = min(offer, max_price)
        if not self.enabled:
            logger.info("writer source=template intent=%s lang=%s reason=no_api_key", intent, lang)
            return fallback, "template"
        try:
            system, user = self._prompt(intent, item, offer, lang, seller_text, history)
            text = self._call_gemini(system, user)
        except Exception as exc:  # HTTP error, timeout, bad JSON: fall back
            logger.info("writer source=template intent=%s lang=%s reason=api_error:%s",
                        intent, lang, type(exc).__name__)
            return fallback, "template"
        text = " ".join(text.split())  # one line, no stray whitespace
        ok, reason = validate_wording(text, intent, offer, max_price)
        if not ok:
            logger.info("writer source=template intent=%s lang=%s reason=rejected:%s",
                        intent, lang, reason)
            return fallback, "template"
        # Casual voice layer, then the same guardrails again: the
        # humanizer preserves numbers, and this re-check proves it.
        text = humanize_message(text, language=lang)
        ok, reason = validate_wording(text, intent, offer, max_price)
        if not ok:
            logger.info("writer source=template intent=%s lang=%s reason=humanized_rejected:%s",
                        intent, lang, reason)
            return fallback, "template"
        logger.info("writer source=gemini intent=%s lang=%s", intent, lang)
        return text, "gemini"
