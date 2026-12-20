"""Buyer-trust layer: risk scoring, plain-language explanations, scam warnings.

Everything here is honest about what it knows. A reason is only emitted
when the listing actually carries the field behind it: a listing with no
photo data gets no photo reason, a listing with no seller-age data gets
no new-seller reason. Scores are a triage signal for the buyer, not a
verdict on the seller.

Reason codes:
  too_cheap_vs_floor        price under 85% of the credible market floor
  price_far_below_pool_median  price under half the pool median (bait guard,
                            same rule as rank.below_market_listings)
  prepayment_language       text asks for money before the goods change hands
  no_photos_or_stock_photos photo field present but empty, or stock-photo text
  vague_description         description present but too thin to judge condition
  new_seller_signals        seller-age/ads fields present and very fresh
  flagged_condition         condition.py damage flags on the listing
"""

from __future__ import annotations

import re

from .market_floor import market_floor
from .normalize import Listing

_MISSING = object()

REASON_CODES = (
    "too_cheap_vs_floor",
    "price_far_below_pool_median",
    "prepayment_language",
    "no_photos_or_stock_photos",
    "vague_description",
    "new_seller_signals",
    "flagged_condition",
)

# ------------------------------------------------------------------ patterns

# Matched against lowercased title + description.
PREPAYMENT_PATTERNS = (
    # Uzbek
    r"oldindan\s*to['ʼ’]?lov", r"oldindan\s*tolov", r"avval\s*to['ʼ’]?lang",
    r"oldindan\s*(yubor|tashla|o['ʼ’]?tkaz|ber|pul)", r"oldindan\s+\d",
    r"karta\s*orqali\s*(yuboring|o['ʼ’]?tkazing|tashlang)", r"kartaga\s*(o['ʼ’]?tkazing|tashlang|yuboring)",
    r"zakalat", r"avans\s*(kerak|yuboring|tashlang)", r"pulni\s*oldin\s*yubor",
    # Russian
    r"предоплат\w*", r"аванс\w*\s*(нужен|нужна|скинь|переведи)", r"задаток",
    r"скинь\s*на\s*карту", r"переведи\s*на\s*карту", r"сначала\s*деньги",
    r"оплата\s*впер[её]д",
    # English
    r"prepayment", r"pay\s*(in\s*)?advance", r"send\s*(the\s*)?money\s*first",
    r"deposit\s*first", r"pay\s*first", r"wire\s*(the\s*)?money",
)

OFF_PLATFORM_PATTERNS = (
    # Uzbek
    r"telegramda\s*yozing", r"tgda\s*yozing", r"whatsapp\w*\s*yozing",
    r"saytdan\s*tashqari", r"faqat\s*bugun", r"shoshiling", r"hozir\s*yozing",
    r"vatsap", r"watsap",
    # Russian
    r"перейд[её]м\s*в\s*телеграм", r"напиши\s*в\s*телеграм", r"только\s*телеграм",
    r"только\s*сегодня", r"срочно\s*пиши", r"пиши\s*в\s*whatsapp", r"ватсап",
    # English
    r"message\s*me\s*on\s*(whatsapp|telegram)", r"only\s*today", r"act\s*fast",
    r"off\s*(the\s*)?platform",
)

STOCK_PHOTO_PATTERNS = (
    r"internetdan\s*olingan\s*rasm", r"rasm\s*internetdan", r"картинка\s*из\s*интернета",
    r"фото\s*из\s*интернета", r"stock\s*photo", r"photo\s*from\s*(the\s*)?internet",
)

# Damage flags that mean "the device may not work as a phone at all".
_SEVERE_FLAGS = {"bypass", "imei", "sim"}
_MEDIUM_FLAGS = {"display", "camera", "faceid", "speaker"}


def _get(listing, name, default=_MISSING):
    """Field from a Listing object or a dict; _MISSING when truly absent."""
    if isinstance(listing, dict):
        return listing.get(name, default)
    return getattr(listing, name, default)


def _text_of(listing) -> str:
    title = _get(listing, "title", "") or ""
    desc = _get(listing, "description", "") or ""
    return f"{title}\n{desc}".strip()


def _price_usd(listing):
    price = _get(listing, "price_usd", None)
    if price is None:
        price = _get(listing, "price", None)
    try:
        return float(price) if price is not None else None
    except (TypeError, ValueError):
        return None


def _matches(patterns, text: str) -> bool:
    low = (text or "").lower()
    return any(re.search(p, low) for p in patterns)


# ------------------------------------------------------------------ pool stats

def pool_stats_from_results(results: list) -> dict:
    """Pool stats for risk scoring from ranked result dicts.

    floor_usd comes from the shared market_floor rule; median_usd is the
    median of priced results. Either may be None when the pool is thin.
    """
    prices = sorted(
        float(r["price_usd"]) for r in (results or [])
        if isinstance(r, dict) and r.get("price_usd")
    )
    median = prices[len(prices) // 2] if prices else None
    return {
        "floor_usd": market_floor(results or []),
        "median_usd": median,
        "pool_size": len(prices),
    }


def pool_stats_from_listings(listings: list) -> dict:
    prices = sorted(
        p for p in (_price_usd(l) for l in (listings or [])) if p
    )
    median = prices[len(prices) // 2] if prices else None
    return {"floor_usd": None, "median_usd": median, "pool_size": len(prices)}


# ------------------------------------------------------------------ scoring

def risk_score(listing, pool_stats: dict | None = None) -> dict:
    """Score one listing 0-100 (higher = riskier).

    Returns {"score": int, "level": "low"|"medium"|"high",
    "reasons": [codes...]}. Reasons are emitted only from fields the
    listing actually carries.
    """
    pool = pool_stats or {}
    floor = pool.get("floor_usd")
    median = pool.get("median_usd")
    pool_size = pool.get("pool_size") or 0
    price = _price_usd(listing)
    text = _text_of(listing)

    score = 0
    reasons: list[str] = []

    def add(code: str, points: int) -> None:
        nonlocal score
        if code not in reasons:
            reasons.append(code)
            score += points

    # Price vs the credible market floor (market_floor's 15% near band).
    if price and floor and floor > 0 and price < 0.85 * floor:
        add("too_cheap_vs_floor", 35 if price < 0.7 * floor else 25)

    # Price far below the pool median: rank.py's bait guard (pool of 5+,
    # median at least $200, price under half the median).
    if (price and median and median >= 200 and pool_size >= 5
            and price < 0.5 * median):
        add("price_far_below_pool_median", 25)

    if _matches(PREPAYMENT_PATTERNS, text):
        add("prepayment_language", 35)

    # Photos: only when a photo field exists at all.
    photos = _get(listing, "photos")
    photo_count = _get(listing, "photo_count")
    if photos is _MISSING:
        photos = _get(listing, "images")
    if photos is not _MISSING and photos is not None and len(photos or []) == 0:
        add("no_photos_or_stock_photos", 10)
    elif photo_count is not _MISSING and photo_count is not None and int(photo_count or 0) == 0:
        add("no_photos_or_stock_photos", 10)
    elif _matches(STOCK_PHOTO_PATTERNS, text):
        add("no_photos_or_stock_photos", 10)

    # Vague description: description field present, but too thin to judge
    # condition and no structured condition detail backs it up.
    description = _get(listing, "description")
    if description is not _MISSING:
        desc = (description or "").strip()
        notes = _get(listing, "condition_notes", []) or []
        has_detail = bool(
            _get(listing, "battery_pct", None)
            or _get(listing, "storage_gb", None)
            or [n for n in notes if n != "No damage mentioned"]
        )
        if len(desc) < 40 and not has_detail:
            add("vague_description", 10)

    # New seller: only when seller-tenure fields exist.
    seller_age_days = _get(listing, "seller_age_days")
    if seller_age_days is _MISSING:
        seller_age_days = _get(listing, "seller_registered_days_ago")
    seller_ads = _get(listing, "seller_ads_count")
    if seller_ads is _MISSING:
        seller_ads = _get(listing, "seller_listings_count")
    new_seller = False
    if seller_age_days is not _MISSING and seller_age_days is not None:
        try:
            new_seller = float(seller_age_days) < 30
        except (TypeError, ValueError):
            pass
    if not new_seller and seller_ads is not _MISSING and seller_ads is not None:
        try:
            new_seller = int(seller_ads) <= 1
        except (TypeError, ValueError):
            pass
    if new_seller:
        add("new_seller_signals", 10)

    # Condition flags from condition.py.
    flags = set(_get(listing, "damage_flags", []) or [])
    if flags:
        if flags & _SEVERE_FLAGS:
            add("flagged_condition", 25)
        elif flags & _MEDIUM_FLAGS:
            add("flagged_condition", 15)
        else:
            add("flagged_condition", 8)

    score = min(100, score)
    level = "high" if score >= 55 else ("medium" if score >= 25 else "low")
    return {"score": score, "level": level, "reasons": reasons}


def best_eligible(risk: dict | None) -> bool:
    """May this card be presented as the Best option?

    High-risk cards never become Best, and neither do cards whose
    seller asks for prepayment: a deposit demand is a scam signal,
    not a recommendation. Such cards may still appear as backups
    with their warnings visible.
    """
    risk = risk or {}
    if risk.get("level") == "high":
        return False
    if "prepayment_language" in (risk.get("reasons") or []):
        return False
    return True


# ------------------------------------------------------------------ explanations

_REASON_TEXT = {
    "too_cheap_vs_floor": {
        "uz": "Narx bozorning eng past ishonchli narxidan ham ancha past. Bu ko'pincha bo'lib to'lash e'loni yoki aldov bo'ladi, to'liq narxni sotuvchidan aniqlang.",
        "ru": "Цена заметно ниже самой низкой надёжной цены на рынке. Часто это объявление о рассрочке или приманка: уточните полную цену у продавца.",
        "en": "The price is well below the cheapest credible market price. This is often an installment post or bait: confirm the full price with the seller.",
    },
    "price_far_below_pool_median": {
        "uz": "Narx o'xshash e'lonlarning o'rtacha narxidan ikki baravardan ham past. Juda arzon takliflarni tekshirib oling.",
        "ru": "Цена более чем вдвое ниже средней цены похожих объявлений. Слишком дешёвые предложения стоит проверять особенно внимательно.",
        "en": "The price is less than half the median of similar listings. Treat offers this cheap with extra care.",
    },
    "prepayment_language": {
        "uz": "Sotuvchi oldindan to'lov so'rayapti. Tovarni ko'rmasdan va tekshirmasdan pul yubormang.",
        "ru": "Продавец просит предоплату. Не отправляйте деньги, пока не увидите и не проверите товар.",
        "en": "The seller asks for prepayment. Do not send money before you see and check the item.",
    },
    "no_photos_or_stock_photos": {
        "uz": "E'londa haqiqiy rasmlar yo'q yoki rasmlar internetdan olingan. Sotuvchidan jonli rasm so'rang.",
        "ru": "В объявлении нет настоящих фото или фото взяты из интернета. Попросите у продавца живые фотографии.",
        "en": "The listing has no real photos, or the photos look like stock images. Ask the seller for live photos.",
    },
    "vague_description": {
        "uz": "Tavsif juda qisqa, holatni baholab bo'lmaydi. Sotuvchidan batafsil ma'lumot so'rang.",
        "ru": "Описание слишком короткое, состояние оценить нельзя. Попросите у продавца подробности.",
        "en": "The description is too thin to judge the condition. Ask the seller for details.",
    },
    "new_seller_signals": {
        "uz": "Sotuvchi yangi ko'rinadi, tarixi kam. Uchrashuvda tovarni yaxshilab tekshiring.",
        "ru": "Продавец выглядит новым, истории мало. Тщательно проверяйте товар при встрече.",
        "en": "The seller looks new, with little history. Check the item carefully when you meet.",
    },
    "flagged_condition": {
        "uz": "Tavsifda nuqson belgilari bor (ekran, kamera yoki shunga o'xshash). Sotib olishdan oldin tekshiring.",
        "ru": "В описании есть признаки дефектов (экран, камера или подобное). Проверьте перед покупкой.",
        "en": "The text shows condition defects (display, camera, or similar). Check them before buying.",
    },
}


def _lang(lang: str) -> str:
    return lang if lang in ("uz", "ru", "en") else "en"


def explain_risk(reasons, lang: str = "uz") -> list[str]:
    """One plain sentence per reason code, in uz/ru/en. Unknown codes skipped."""
    lang = _lang(lang)
    return [
        _REASON_TEXT[code][lang]
        for code in (reasons or [])
        if code in _REASON_TEXT
    ]


def scam_warnings(listing, lang: str = "uz", pool_stats: dict | None = None) -> list[str]:
    """Direct buyer warnings: prepayment, too-cheap bait, off-platform pressure."""
    lang = _lang(lang)
    text = _text_of(listing)
    warnings: list[str] = []

    if _matches(PREPAYMENT_PATTERNS, text):
        warnings.append({
            "uz": "Diqqat: sotuvchi oldindan to'lov so'rayapti. Tovarni qo'lingizga olmaguncha pul yubormang.",
            "ru": "Внимание: продавец просит предоплату. Не отправляйте деньги, пока товар не окажется у вас в руках.",
            "en": "Warning: the seller asks for prepayment. Do not send money until the item is in your hands.",
        }[lang])

    pool = pool_stats or {}
    price = _price_usd(listing)
    floor, median = pool.get("floor_usd"), pool.get("median_usd")
    too_cheap = bool(
        price and (
            (floor and price < 0.85 * floor)
            or (median and median >= 200 and price < 0.5 * median)
        )
    )
    if too_cheap:
        warnings.append({
            "uz": "Diqqat: narx bozordan ancha past. Bu bo'lib to'lash yoki aldov bo'lishi mumkin, to'liq narxni aniqlang.",
            "ru": "Внимание: цена намного ниже рынка. Это может быть рассрочка или приманка: уточните полную цену.",
            "en": "Warning: the price is far below market. It may be an installment post or bait: confirm the full price.",
        }[lang])

    if _matches(OFF_PLATFORM_PATTERNS, text):
        warnings.append({
            "uz": "Diqqat: sotuvchi suhbatni boshqa joyga olib chiqmoqda yoki shoshiryapti. Shoshilmang, tovarni tekshirib oling.",
            "ru": "Внимание: продавец уводит общение в другой канал или торопит. Не спешите и проверяйте товар.",
            "en": "Warning: the seller pushes the chat off-platform or rushes you. Take your time and check the item.",
        }[lang])

    return warnings


# ------------------------------------------------------------------ why best

_WHY = {
    "cheapest_confirmed": {
        "uz": "Bu tasdiqlangan variantlar ichida eng arzoni.",
        "ru": "Это самый дешёвый вариант среди подтверждённых.",
        "en": "This is the cheapest of the confirmed matches.",
    },
    "matched": {
        "uz": "Talablaringizning {x} tasi tasdiqlangan (jami {y} ta).",
        "ru": "Подтверждено {x} из {y} ваших требований.",
        "en": "{x} of {y} of your requirements are confirmed.",
    },
    "savings": {
        "uz": "E'lon narxiga nisbatan {amount} tejaysiz.",
        "ru": "Вы экономите {amount} от цены объявления.",
        "en": "You save {amount} versus the listing price.",
    },
    "risk": {
        "uz": "Xavf darajasi: {level}.",
        "ru": "Уровень риска: {level}.",
        "en": "Risk level: {level}.",
    },
    "risk_levels": {
        "uz": {"low": "past", "medium": "o'rta", "high": "yuqori"},
        "ru": {"low": "низкий", "medium": "средний", "high": "высокий"},
        "en": {"low": "low", "medium": "medium", "high": "high"},
    },
    "unconfirmed": {
        "uz": "Hali tasdiqlanmagan: {fields}.",
        "ru": "Пока не подтверждено: {fields}.",
        "en": "Still unconfirmed: {fields}.",
    },
    "all_confirmed": {
        "uz": "Barcha talablar tasdiqlangan, tasdiqlanmagan narsa qolmadi.",
        "ru": "Все требования подтверждены, неподтверждённого не осталось.",
        "en": "Everything is confirmed; nothing is left unconfirmed.",
    },
    "simulated": {
        "uz": "Narx kelishuvi simulyatsiya: jonli savdo sotuvchi bilan Telegramda bo'ladi.",
        "ru": "Торг смоделирован: живой торг с продавцом будет в Telegram.",
        "en": "The haggle is simulated: live negotiation with the seller happens in Telegram.",
    },
}


def _fmt_uzs(value) -> str:
    try:
        return f"{int(value):,}".replace(",", " ") + " so'm"
    except (TypeError, ValueError):
        return str(value)


def _card_price(card) -> float | None:
    for key in ("agreed_price_uzs", "seller_price_uzs", "price_uzs", "price_usd", "price"):
        value = _get(card, key, None)
        if value:
            try:
                return float(value)
            except (TypeError, ValueError):
                pass
    return None


def why_best(card, alternatives=None, lang: str = "uz") -> list[str]:
    """Short honest explanation of why this card is the pick.

    `card` is a ResultCard dict (funnel.ResultCard.to_dict shape) or an
    object with the same fields; `alternatives` are the other cards.
    Optional card fields used when present: matched_count /
    characteristics_total (or matched_characteristics list), risk (a
    risk_score dict) or risk_level, missing_fields, savings_uzs.
    """
    lang = _lang(lang)
    out: list[str] = []

    # Cheapest confirmed match: only claimed when the numbers support it.
    my_price = _card_price(card)
    alt_prices = [p for p in (_card_price(a) for a in (alternatives or [])) if p]
    status = _get(card, "status", "") or ""
    outcome = _get(card, "outcome", "") or ""
    confirmed = status in ("best", "backup") or outcome == "agreed"
    if my_price and confirmed and all(my_price <= p for p in alt_prices):
        out.append(_WHY["cheapest_confirmed"][lang])

    # Characteristics matched X/Y.
    missing = list(_get(card, "missing_fields", []) or [])
    matched_list = _get(card, "matched_characteristics", None)
    matched = _get(card, "matched_count", None)
    if matched is None and isinstance(matched_list, (list, tuple)):
        matched = len(matched_list)
    total = _get(card, "characteristics_total", None)
    if total is None and matched is not None:
        total = matched + len(missing)
    if matched is not None and total:
        out.append(_WHY["matched"][lang].format(x=matched, y=total))

    # Savings versus the listing price.
    savings = _get(card, "savings_uzs", None)
    if not savings:
        seller = _get(card, "seller_price_uzs", None)
        agreed = _get(card, "agreed_price_uzs", None)
        if seller and agreed and seller > agreed:
            savings = seller - agreed
    if savings:
        out.append(_WHY["savings"][lang].format(amount=_fmt_uzs(savings)))

    # Risk level: from the card when present, else scored from its fields.
    risk = _get(card, "risk", None)
    level = None
    if isinstance(risk, dict):
        level = risk.get("level")
    if not level:
        level = _get(card, "risk_level", None)
    if not level and _get(card, "title", ""):
        probe = Listing(
            source=str(_get(card, "source", "") or "card"),
            title=str(_get(card, "title", "") or ""),
            url=str(_get(card, "url", "") or ""),
            description=str(_get(card, "description", "") or ""),
            price_usd=_get(card, "price_usd", None),
            damage_flags=set(_get(card, "damage_flags", []) or []),
            condition_notes=list(_get(card, "condition_notes", []) or []),
        )
        level = risk_score(probe)["level"]
    if level in ("low", "medium", "high"):
        out.append(_WHY["risk"][lang].format(level=_WHY["risk_levels"][lang][level]))

    # What is still unconfirmed.
    if missing:
        out.append(_WHY["unconfirmed"][lang].format(fields=", ".join(str(m) for m in missing)))
    elif matched is not None and total and matched >= total:
        out.append(_WHY["all_confirmed"][lang])

    if _get(card, "simulated_haggle", False):
        out.append(_WHY["simulated"][lang])

    return out
