"""Human voice layer for Savdo AI seller messages.

Deterministic, dependency-free casualization of buyer messages so they
read like a person texting on OLX/Telegram instead of a template:

- Uzbek (Latin): casual texting letters per David's spec
  (sh->w, ch->c, o'->o, g'->g; yaxshi->yaxwi, uchun->ucun), short
  direct sentences, one neutral particle at most (da/ku), formal
  filler removed. Polite "siz" forms stay: casual, not rude.
- Russian: short direct sentences, formal filler removed, at most one
  mild colloquial particle. No slang overload.
- English: simple direct wording, contractions, filler removed.

Hard preservation rules (enforced with placeholder protection before
any transform runs, restored afterwards):

- Numbers, prices and currency amounts are never altered.
- URLs, phone-like strings and quoted listing titles («...») pass
  through byte-identical.
- Brand/model words (iPhone, Chevrolet, Nexia, ...) and known place
  names (Toshkent, ...) are never letter-transformed, so "Chevrolet"
  cannot become "Cevrolet" and "Toshkent" cannot become "Towkent".
- Tokens containing digits (model numbers, "256", "100%") are kept.

The humanizer only rewords. Price decisions stay with the haggle
engine; callers re-validate prices after humanizing (see
engine/gemini_writer.py). Same input always gives same output.
"""

from __future__ import annotations

import re

HUMANIZER_VERSION = "1.0.1"

SUPPORTED_LANGUAGES = ("uz", "ru", "en")

_LANG_ALIASES = {
    "uz": "uz", "uzbek": "uz", "uzb": "uz", "o'zbek": "uz", "ozbek": "uz",
    "ru": "ru", "russian": "ru", "rus": "ru",
    "en": "en", "english": "en", "eng": "en",
}

# ---------------------------------------------------------------- language

_UZ_LATIN_MARKERS = (
    "assalomu", "alaykum", "salom", "narxi", "narx", "qancha", "qanca",
    "sotiladimi", "sotilyaptimi", "sotiladi", "kelish", "kelishdik",
    "rahmat", "yaxshi", "yaxwi", "so'm", "som", "ming", "aka", "opa",
    "kerak", "beraman", "bersangiz", "yozing", "hali", "bormi",
    "oxirgi", "tushundim", "tuwundim", "mayli", "qimmat", "arzon",
    "elon", "e'lon", "kordim", "ko'rdim", "boladimi", "bo'ladimi",
    "gaplash", "gaplaw", "ucun", "uchun", "mexanika", "avtomat",
    "kraska", "yurgan", "holatda", "holati", "qora", "benzin",
    "ochilmagan", "batareya", "probegi", "qachon", "qacon",
    "ko'rishamiz", "koriwamiz", "olaman", "tushsa", "tuwsa",
)

_UZ_CYRILLIC_MARKERS = (
    "нархи", "қанча", "сотилади", "сотиляптими", "яхши", "раҳмат",
    "керак", "борми", "учун", "бўладими", "салом", "ассалом",
    "келиш", "охирги", "тушундим", "майли", "қиммат", "арзон",
    "эълон", "кўрдим", "гаплаш", "ҳали", "йўқ", "ҳолатда",
)

_RU_MARKERS = (
    "цена", "цену", "продаётся", "продается", "продам", "торг",
    "состояние", "пробег", "автомат", "механика", "бензин",
    "срочно", "здравствуйте", "привет", "спасибо", "можно",
    "ещё", "еще", "объявление", "договоримся", "договорились",
    "отдадите", "заберу", "последняя", "снизится", "упадёт",
    "встретиться", "встретимся", "дороговато", "хорошо", "понял",
    "свободна", "обсудить", "тыс", "млн", "мокрый", "выкуп",
    "позиция", "год", "краски",
)

_EN_MARKERS = (
    "hello", "hi ", "hey", "price", "how much", "still available",
    "still for sale", "for sale", "thanks", "thank you", "please",
    "would you", "can you", "today", "sell", "listing", "meet",
    "deal", "got it", "last price", "buy today",
)


def _normalize_lang(language: str | None) -> str | None:
    if not language:
        return None
    return _LANG_ALIASES.get(str(language).strip().lower())


def _listing_text_of(value) -> str:
    """Flatten a text/listing-fields argument into one string."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        parts = []
        for key in ("title", "description", "text", "location",
                    "chars_line", "request_label", "item", "name"):
            part = value.get(key)
            if part:
                parts.append(str(part))
        if not parts:
            parts = [str(v) for v in value.values() if v]
        return " ".join(parts)
    return str(value)


def detect_language(text=None, listing_text=None, default: str = "uz") -> str:
    """Detect uz/ru/en from message text and/or listing fields.

    `text` may be a string or a listing dict (title/description/...).
    `listing_text` adds listing context (title, description) so a
    neutral message can still mirror the seller's listing language.
    Cyrillic with Uzbek Cyrillic markers scores Uzbek; other Cyrillic
    scores Russian. Ties prefer Uzbek (the home market default).
    """
    combined = " ".join(
        part for part in (_listing_text_of(text), _listing_text_of(listing_text))
        if part
    ).strip()
    if not combined:
        return _normalize_lang(default) or "uz"

    low = " " + combined.lower() + " "
    cyr = sum(1 for ch in combined if "\u0400" <= ch <= "\u04ff")

    uz_score = sum(1 for m in _UZ_LATIN_MARKERS if m in low)
    uz_score += 2 * sum(1 for m in _UZ_CYRILLIC_MARKERS if m in low)
    # Latin Uzbek letter signals: o'/g' apostrophes, sh/ch clusters.
    if re.search(r"[og]['‘’`]", low):
        uz_score += 2
    ru_score = sum(1 for m in _RU_MARKERS if m in low)
    if cyr >= 2:
        ru_score += 2
    if cyr >= 8:
        ru_score += 2
    en_score = sum(1 for m in _EN_MARKERS if m in low)

    if cyr >= 2 and ru_score > uz_score:
        return "ru"
    if uz_score and uz_score >= en_score and uz_score >= ru_score:
        return "uz"
    if ru_score and ru_score > en_score:
        return "ru"
    if en_score:
        return "en"
    if cyr >= 2:
        return "ru"
    return _normalize_lang(default) or "uz"


# ---------------------------------------------------------------- protection

_URL_RE = re.compile(r"https?://\S+|www\.\S+|t\.me/\S+|[\w.+-]+@[\w-]+\.[\w.]+")
_QUOTED_RE = re.compile(r"«[^»]*»|\"[^\"]*\"|“[^”]*”")
# Phone-like: +998 style or grouped 9+ digit runs with separators.
_PHONE_RE = re.compile(
    r"\+\d[\d\s\-()]{7,}\d|\b\d{2}[\s\-()]\d{3}[\s\-()]\d{2}[\s\-()]\d{2}\b"
)
# Numbers incl. grouped prices ("2 625 000"), decimals, percents.
_NUMBER_RE = re.compile(r"\d[\d\s.,]*\d%?|\d%?")
_WORD_RE = re.compile(r"[A-Za-zА-Яа-яЁёЎўҒғҚқҲҳ'‘’`]+")

# Words whose letters must never be casualized (brands, models, places).
_PROTECTED_WORDS = {
    "iphone", "samsung", "galaxy", "chevrolet", "nexia", "cobalt",
    "gentra", "jentra", "lacetti", "lacceti", "spark", "malibu",
    "redmi", "poco", "pixel", "honor", "realme", "oppo", "vivo",
    "ravon", "tashkent", "toshkent", "uzbekistan", "ozbekiston",
    "o'zbekiston", "chilonzor", "yakkasaroy", "mirzo", "ulugbek",
    "olx", "telegram", "savdo", "pro", "max", "ultra", "mini",
    "plus", "gb", "km", "ltz", "gen", "evro", "promax",
}


def _placeholder(index: int) -> str:
    """Private-use placeholder with no digits/letters, so later
    protection passes and word transforms cannot match inside it."""
    return "\uE000" + "\uE002" * (index + 1) + "\uE001"


def _protect(text: str) -> tuple[str, list[str]]:
    """Replace untouchable spans with placeholders; returns (text, spans)."""
    spans: list[str] = []

    def stash(match: re.Match) -> str:
        spans.append(match.group(0))
        return _placeholder(len(spans) - 1)

    for pattern in (_URL_RE, _QUOTED_RE, _PHONE_RE, _NUMBER_RE):
        text = pattern.sub(stash, text)
    return text, spans


def _restore(text: str, spans: list[str]) -> str:
    for i, span in enumerate(spans):
        text = text.replace(_placeholder(i), span)
    return text


def _is_protected_word(word: str) -> bool:
    if any(ch.isdigit() for ch in word):
        return True
    if word.lower() in _PROTECTED_WORDS:
        return True
    if word.isupper() and len(word) <= 5:  # acronyms: GB, LTZ, GEN
        return True
    return False


def _match_case(original: str, replacement: str) -> str:
    """Apply the original word's capitalization to a replacement."""
    if original.isupper():
        return replacement.upper()
    if original[:1].isupper():
        return replacement[:1].upper() + replacement[1:]
    return replacement


def _map_words(text: str, fn) -> str:
    """Apply fn(word) to every unprotected word token."""
    def repl(match: re.Match) -> str:
        word = match.group(0)
        if _is_protected_word(word):
            return word
        return fn(word)
    return _WORD_RE.sub(repl, text)


def _phrase_replace(text: str, pairs: list[tuple[str, str]]) -> str:
    """Case-insensitive phrase swaps, longest first, case preserved."""
    for old, new in sorted(pairs, key=lambda p: -len(p[0])):
        pattern = re.compile(re.escape(old), re.IGNORECASE)

        def repl(match: re.Match, new=new) -> str:
            return _match_case(match.group(0), new)

        text = pattern.sub(repl, text)
    return text


# ---------------------------------------------------------------- Uzbek

_UZ_PHRASES = [
    ("assalomu alaykum", "salom"),
    ("e'loningizni", "elonizni"),
    ("e’loningizni", "elonizni"),
    ("e‘loningizni", "elonizni"),
    ("sizdan iltimos", ""),
    ("iltimos", ""),
    ("marhamat", ""),
    ("omad tilayman", "omad"),
    ("bu menga to'g'ri kelmadi", "bu manga togri kelmadi"),
    ("menga", "manga"),
]

_APOSTROPHES = "'‘’`ʼ"


def _uz_word(word: str) -> str:
    low = word.lower()
    for old, new in _UZ_PHRASES:
        if low == old:
            return _match_case(word, new)
    out = word
    # o'->o, g'->g (every apostrophe variant), then drop leftover
    # intra-word apostrophes (e'lon->elon, yo'q->yoq via o' rule).
    out = re.sub(r"([oOgG])[" + _APOSTROPHES + r"]", r"\1", out)
    out = re.sub(r"(?<=[A-Za-z])[" + _APOSTROPHES + r"](?=[A-Za-z])", "", out)
    # sh->w, ch->c with case handling (SH->W, Sh->W, sh->w).
    out = out.replace("SH", "W").replace("Sh", "W").replace("sh", "w")
    out = out.replace("CH", "C").replace("Ch", "C").replace("ch", "c")
    return out


def _humanize_uz(text: str) -> str:
    cyr = sum(1 for ch in text if "\u0400" <= ch <= "\u04ff")
    latin = sum(1 for ch in text if ch.isascii() and ch.isalpha())
    if cyr >= 4 and cyr > latin:
        # Uzbek written in Cyrillic: Latin letter rules do not apply;
        # only shorten formal filler. Mixed messages (Uzbek Latin
        # with a Cyrillic location detail) take the Latin path below:
        # Cyrillic words pass through the Latin transforms unchanged.
        text = _phrase_replace(text, [("илтимос", ""), ("марҳамат", "")])
        return text
    # Mixed Uzbek Latin + Cyrillic OLX location detail: write the
    # place in Latin Uzbek so the message reads like one person.
    text = _phrase_replace(text, [
        ("Чиланзарский район", "Chilonzor tumani"),
        ("Яккасарайский район", "Yakkasaroy tumani"),
        ("Мирзо Улугбекский район", "Mirzo Ulugbek tumani"),
        ("Ташкент", "Toshkent"),
        ("район", "tumani"),
        ("область", "viloyati"),
    ])
    text = _phrase_replace(text, [p for p in _UZ_PHRASES if " " in p[0]])
    text = _map_words(text, _uz_word)
    # One neutral particle at most: offer sentences end with "da".
    if " da" not in text and " ku" not in text:
        text = re.sub(r"\bolaman\.", "olaman da.", text, count=1)
        if " da" not in text:
            # Post-transform spelling: kelishaylik -> keliwaylik.
            text = re.sub(r"\bkeliwaylik,", "keliwaylik da,", text, count=1)
    return text


# ---------------------------------------------------------------- Russian

_RU_PHRASES = [
    ("видел ваше объявление", "видел объявление"),
    ("видел ваше объявление:", "видел объявление:"),
    ("можно обсудить цену", "по цене договоримся"),
    ("это моя последняя цена", "это последняя цена"),
    ("когда можно встретиться", "когда встретимся"),
    ("если цена снизится", "если цена упадёт"),
    ("но для меня дороговато", "но дороговато для меня"),
    ("для меня дороговато", "дороговато для меня"),
    ("мне это не подходит", "мне не подходит"),
    ("удачи с продажей", "удачи"),
    ("благодарю", "спасибо"),
    ("прошу вас", ""),
    ("уважаемый", ""),
    ("ещё продаётся", "ещё продаётся"),
]

_RU_WORDS = {
    "здравствуйте": "здравствуйте",
    "пожалуйста": "пожалуйста",
}


def _humanize_ru(text: str) -> str:
    text = _phrase_replace(text, _RU_PHRASES)
    # One mild particle at most, counter-style lines only:
    # "Хорошо, но дороговато для меня." -> "Хорошо, ну дороговато..."
    text = _phrase_replace(
        text, [("хорошо, но дороговато", "хорошо, ну дороговато")])
    return text


# ---------------------------------------------------------------- English

_EN_PHRASES = [
    ("hello! i saw your listing", "hi! saw your listing"),
    ("i saw your listing", "saw your listing"),
    ("is this still for sale", "still for sale"),
    ("how much is it", "how much"),
    ("that's a bit high for me", "bit high for me"),
    ("that is a bit high for me", "bit high for me"),
    ("i can buy today", "can buy today"),
    ("let's meet at", "can do"),
    ("understood, thanks", "got it, thanks"),
    ("let me know if the price drops", "let me know if price drops"),
    ("this one does not fit my needs", "this one doesn't fit"),
    ("good luck with the sale", "good luck"),
    ("i would like to", "i want to"),
    ("please be advised", ""),
    ("kindly", ""),
    ("purchase", "buy"),
    ("approximately", "about"),
    ("regarding", "about"),
]


def _humanize_en(text: str) -> str:
    return _phrase_replace(text, _EN_PHRASES)


# ---------------------------------------------------------------- cleanup

def _cleanup(text: str, capitalize_start: bool = False) -> str:
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\s+([,.!?;:])", r"\1", text)
    text = re.sub(r"([.!?])\s*([.!?])", r"\1", text)
    text = re.sub(r"\(\s+", "(", text)
    text = re.sub(r"\s+\)", ")", text)
    text = re.sub(r"\(\s*\)", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"^[,;:]\s*", "", text)
    text = re.sub(r"\s+([,.!?])", r"\1", text)
    # Sentence starts stay capitalized (filler removal can leave a
    # lowercase word first: "Iltimos, narxi..." -> "Narxi..."). The
    # 3+ letter guard keeps abbreviations ("тыс. км") lowercase.
    text = re.sub(r"([.!?]\s+)([a-zа-яё]{3,})",
                  lambda m: m.group(1) + m.group(2)[:1].upper() + m.group(2)[1:],
                  text)
    if capitalize_start:
        for i, ch in enumerate(text):
            if ch.isalpha():
                text = text[:i] + ch.upper() + text[i + 1:]
                break
    return text.strip()


# ---------------------------------------------------------------- public API

def humanize_message(text: str, language: str | None = None,
                     listing_text=None, tone: str = "casual") -> str:
    """Return a casual human version of a seller message.

    language: "uz"/"ru"/"en" (aliases accepted); when omitted it is
    detected from the text plus optional listing context. tone other
    than "casual" (e.g. "formal") only normalizes whitespace.
    Numbers, prices, URLs, phone-like strings, quoted titles and
    brand/model words are preserved exactly.
    """
    if not text or not str(text).strip():
        return text
    text = str(text)
    lang = _normalize_lang(language) or detect_language(text, listing_text)
    protected, spans = _protect(text)
    first_alpha = next((ch for ch in text if ch.isalpha()), "")
    capitalize_start = first_alpha.isupper()
    if (tone or "casual").strip().lower() != "casual":
        return _restore(_cleanup(protected, capitalize_start), spans)
    if lang == "ru":
        out = _humanize_ru(protected)
    elif lang == "en":
        out = _humanize_en(protected)
    else:
        out = _humanize_uz(protected)
    return _restore(_cleanup(out, capitalize_start), spans)


def humanize_first_message(item: dict) -> dict:
    """Queue-row helper: originals preserved + humanized fields added.

    Detects the seller language from the listing title, humanizes the
    matching first message (and both uz/ru variants), and stamps the
    humanizer version. Phone fields are never touched.
    """
    title = item.get("title") or ""
    lang = detect_language(title)
    out = dict(item)
    for code in ("uz", "ru", "en"):
        key = f"first_message_{code}"
        if item.get(key):
            out[f"first_message_original_{code}"] = item[key]
            out[f"first_message_humanized_{code}"] = humanize_message(
                item[key], language=code, listing_text=title)
    source = item.get(f"first_message_{lang}") or item.get("first_message_uz") \
        or item.get("first_message_ru") or ""
    out["first_message_humanized"] = humanize_message(
        source, language=lang, listing_text=title)
    out["language_detected"] = lang
    out["humanizer_version"] = HUMANIZER_VERSION
    return out
