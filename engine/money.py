"""Savdo AI money flow: DEMO mode only. No real money ever moves here.

Lead-gen pivot (Dec 20, 2026): Savdo is free for buyers. The buyer
fee module stays in the code behind the FEE_MODE flag (env var,
default "off"). With FEE_MODE=off, commission_quote returns a 0 fee,
no invoices or disputes are created, and partner offers (see
engine/partners.py) carry the revenue story. With FEE_MODE=on the
old demo flow below works exactly as before.

This module is the complete, honest money story for the demo:

- commission_quote(): the fee math. 10% of savings, rounded to the
  nearest 1,000 so'm exactly like search/funnel.commission_uzs
  (``int(round(savings * 0.10 / 1000.0)) * 1000``). No savings -> fee 0.
  With FEE_MODE=off the fee is always 0; savings stay real.
- make_invoice(): a DEMO invoice for the Savdo fee only. Savdo never
  collects the item price; the buyer pays the seller directly.
- pay_invoice_demo(): a simulated Click/Payme success. It returns a
  DEMO receipt; no card is asked for and no money moves.
- savings_proof_card(): a shareable text card (uz/ru/en) plus a
  self-contained HTML snippet, honestly labeled simulated vs live.
- refund_policy(): the refund rules in uz/ru/en.
- Disputes: open_dispute() -> review_dispute() -> resolve_dispute(),
  states open -> under_review -> refunded | rejected.

Every artifact produced here carries a clear DEMO label in all three
languages. Seller contacts are never copied into money artifacts: only
a fully masked placeholder is used.

Deal dicts are accepted flexibly so the web layer can pass either a
plain deal dict or a funnel ResultCard dict (ResultCard.to_dict()).
Recognized keys: item/title/item_name, listing_price/seller_price_uzs,
agreed_price/agreed_price_uzs, mode/haggle_mode/simulated_haggle,
id/card_id, url. Prices may be ints or formatted strings.
"""

from __future__ import annotations

import hashlib
import html
import os
import re
from datetime import datetime, timedelta, timezone

COMMISSION_RATE = 0.10


def fee_mode() -> str:
    """'on' only when FEE_MODE=on; every other value means 'off'.

    Default is off: Savdo is free for buyers and partners pay.
    Read on every call so tests and deploys can flip the flag
    without a restart of imported modules.
    """
    return "on" if os.environ.get("FEE_MODE", "").strip().lower() == "on" else "off"


def fee_enabled() -> bool:
    return fee_mode() == "on"
ROUND_TO_UZS = 1000
DISPUTE_WINDOW_DAYS = 7
CURRENCY = "UZS"

MASKED_SELLER_CONTACT = "+998 ** *** ** **"

REASON_SELLER_NO_SHOW = "seller_no_show"
REASON_WRONG_ITEM = "wrong_item"
REASON_BUYER_CHANGED_MIND = "buyer_changed_mind"
REASON_PRICE_NOT_HONORED = "price_not_honored"
DISPUTE_REASONS = (
    REASON_SELLER_NO_SHOW,
    REASON_WRONG_ITEM,
    REASON_BUYER_CHANGED_MIND,
    REASON_PRICE_NOT_HONORED,
)

DISPUTE_OPEN = "open"
DISPUTE_UNDER_REVIEW = "under_review"
DISPUTE_REFUNDED = "refunded"
DISPUTE_REJECTED = "rejected"
DISPUTE_STATES = (DISPUTE_OPEN, DISPUTE_UNDER_REVIEW, DISPUTE_REFUNDED, DISPUTE_REJECTED)
DISPUTE_TERMINAL_STATES = (DISPUTE_REFUNDED, DISPUTE_REJECTED)

# Reasons where the negotiation result itself failed, so the fee comes
# back in full. buyer_changed_mind is the opposite: the fee bought the
# negotiation result and the contact unlock, so it is not refundable.
_REFUNDABLE_REASONS = frozenset(
    {REASON_SELLER_NO_SHOW, REASON_WRONG_ITEM, REASON_PRICE_NOT_HONORED}
)

DEMO_NOTICE = {
    "uz": "DEMO: bu demo hisob-faktura. Haqiqiy pul o'tkazilmaydi, karta so'ralmaydi.",
    "ru": "DEMO: это демо-счёт. Реальные деньги не переводятся, карта не запрашивается.",
    "en": "DEMO: this is a demo invoice. No real money moves and no card is requested.",
}

DEMO_PAYMENT_NOTE = {
    "uz": "Demo to'lov. Haqiqiy pul o'tkazilmadi.",
    "ru": "Демо-оплата. Реальные деньги не переводились.",
    "en": "Demo payment. No real money moved.",
}

_MODE_LABELS = {
    "simulated": {
        "uz": "Simulyatsiya: haqiqiy e'lon ustida dvigatel simulyatsiyasi (skriptli sotuvchi), jonli savdo emas.",
        "ru": "Симуляция: симуляция движка на реальном объявлении (скриптовый продавец), не живой торг.",
        "en": "Simulated negotiation: engine simulation on a real listing (scripted seller), not a live haggle.",
    },
    "live": {
        "uz": "Jonli savdo: haqiqiy sotuvchi bilan kelishilgan.",
        "ru": "Живой торг: согласовано с реальным продавцом.",
        "en": "Live negotiation: agreed with a real seller.",
    },
}


def fmt(n: int) -> str:
    """3500000 -> '3 500 000' (same grouping as engine/haggle.fmt)."""
    return f"{int(n):,}".replace(",", " ")


def fmt_uzs(n: int) -> str:
    return f"{fmt(n)} so'm"


# -- input normalization ------------------------------------------------


def _price(value) -> int:
    """Coerce an int / float / formatted string price to int so'm."""
    if value is None:
        return 0
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return int(value)
    digits = re.sub(r"[^\d]", "", str(value))
    return int(digits) if digits else 0


def _get(source: dict, *keys, default=None):
    for key in keys:
        if key in source and source[key] not in (None, ""):
            return source[key]
    return default


def _as_dict(deal) -> dict:
    if deal is None:
        return {}
    if isinstance(deal, dict):
        return dict(deal)
    if hasattr(deal, "to_dict"):
        return dict(deal.to_dict())
    return dict(vars(deal))


def _deal_fields(deal) -> dict:
    d = _as_dict(deal)
    item = str(_get(d, "item", "title", "item_name", "buyer_item", "name", default="item"))
    listing = _price(_get(d, "listing_price", "listing_price_uzs",
                            "seller_price_uzs", "seller_price", "ask", "ask_price"))
    agreed = _price(_get(d, "agreed_price", "agreed_price_uzs", "agreed", "final_price"))
    return {"raw": d, "item": item, "listing_price": listing, "agreed_price": agreed}


def deal_mode(deal) -> str:
    """'live' only on positive evidence; otherwise 'simulated'.

    Honesty rule: a negotiation is never labeled live unless the deal
    explicitly says so (mode/haggle_mode == 'live' or
    simulated_haggle is False).
    """
    d = _as_dict(deal)
    mode = str(_get(d, "mode", "haggle_mode", default="") or "").strip().lower()
    if mode in ("live", "real"):
        return "live"
    if mode in ("simulated", "simulation", "sim", "demo", "scripted"):
        return "simulated"
    if d.get("simulated_haggle") is False:
        return "live"
    return "simulated"


def _now(now=None) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    if isinstance(now, datetime):
        return now if now.tzinfo else now.replace(tzinfo=timezone.utc)
    if isinstance(now, (int, float)):
        return datetime.fromtimestamp(now, tz=timezone.utc)
    text = str(now).strip()
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _short_hash(*parts) -> str:
    raw = "|".join(str(p) for p in parts)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:4].upper()


# -- commission ---------------------------------------------------------


class CommissionQuote(tuple):
    """(savings, fee) tuple that also answers .savings/.fee and ["fee"].

    Unpacks like funnel.commission_uzs (``savings, fee = quote``) while
    letting the web layer read named fields.
    """

    __slots__ = ()

    def __new__(cls, savings: int, fee: int):
        return super().__new__(cls, (savings, fee))

    @property
    def savings(self) -> int:
        return self[0]

    @property
    def fee(self) -> int:
        return self[1]

    @property
    def savings_uzs(self) -> int:
        return self[0]

    @property
    def fee_uzs(self) -> int:
        return self[1]

    @property
    def commission_uzs(self) -> int:
        return self[1]

    def __getitem__(self, key):
        if isinstance(key, str):
            return self.to_dict()[key]
        return super().__getitem__(key)

    def get(self, key, default=None):
        return self.to_dict().get(key, default)

    def to_dict(self) -> dict:
        return {
            "savings": self[0],
            "fee": self[1],
            "savings_uzs": self[0],
            "fee_uzs": self[1],
            "commission_uzs": self[1],
            "rate": COMMISSION_RATE if fee_enabled() else 0,
            "fee_mode": fee_mode(),
            "currency": CURRENCY,
            "demo": True,
        }


def commission_quote(listing_price, agreed_price) -> CommissionQuote:
    """Return (savings, fee): 10% of savings, rounded to nearest 1,000 so'm.

    Matches search/funnel.commission_uzs exactly, including Python's
    round-half-to-even at the 1,000 so'm step. No savings (agreed >=
    listing, or a missing price) -> savings 0, fee 0.

    Lead-gen pivot: with FEE_MODE=off (default) buyers pay nothing,
    so the fee is always 0 while savings stay the real difference.
    """
    listing = _price(listing_price)
    agreed = _price(agreed_price)
    if not listing or not agreed:
        return CommissionQuote(0, 0)
    savings = listing - agreed
    if savings <= 0:
        return CommissionQuote(0, 0)
    if not fee_enabled():
        return CommissionQuote(savings, 0)
    fee = int(round(savings * COMMISSION_RATE / ROUND_TO_UZS)) * ROUND_TO_UZS
    return CommissionQuote(savings, fee)


# -- invoice + demo payment ----------------------------------------------


def make_invoice(deal, now=None) -> dict:
    """Build a DEMO invoice for the Savdo fee on one deal.

    Status starts as 'demo_unpaid'. The invoice covers only the Savdo
    fee (10% of savings); the agreed item price is paid by the buyer
    directly to the seller and is never collected by Savdo.

    With FEE_MODE=off no invoice is created: the returned record says
    so (created=False, fee 0) and carries the savings math only.
    """
    fields = _deal_fields(deal)
    if not fee_enabled():
        quote = commission_quote(fields["listing_price"], fields["agreed_price"])
        created = _now(now if now is not None else _get(fields["raw"], "created_ts", "created_at"))
        return {
            "id": None,
            "invoice_id": None,
            "created": False,
            "fee_mode": "off",
            "demo": True,
            "status": "fee_off_no_charge",
            "item": fields["item"],
            "buyer_item": fields["item"],
            "listing_price": fields["listing_price"],
            "listing_price_uzs": fields["listing_price"],
            "agreed_price": fields["agreed_price"],
            "agreed_price_uzs": fields["agreed_price"],
            "savings": quote.savings,
            "savings_uzs": quote.savings,
            "fee": 0,
            "fee_uzs": 0,
            "commission_uzs": 0,
            "total_due_uzs": 0,
            "fee_due": False,
            "currency": CURRENCY,
            "rate": 0,
            "mode": deal_mode(fields["raw"]),
            "created_ts": _iso(created),
            "created_at": _iso(created),
            "lines": [],
            "demo_notice": dict(DEMO_NOTICE),
            "notice": dict(DEMO_NOTICE),
            "note": {
                "uz": "Savdo xaridor uchun bepul: hisob-faktura yaratilmaydi.",
                "ru": "Savdo бесплатен для покупателя: счёт не создаётся.",
                "en": "Savdo is free for buyers: no invoice is created.",
            },
        }
    raw = fields["raw"]
    created = _now(now if now is not None else _get(raw, "created_ts", "created_at"))
    quote = commission_quote(fields["listing_price"], fields["agreed_price"])
    invoice_id = "SAV-{date}-{suffix}".format(
        date=created.strftime("%Y%m%d"),
        suffix=_short_hash(
            fields["item"], fields["listing_price"], fields["agreed_price"],
            _get(raw, "id", "card_id", "url", default=""),
        ),
    )
    mode = deal_mode(raw)
    lines = [
        {
            "code": "listing_price",
            "label": {"uz": "E'lon narxi", "ru": "Цена объявления", "en": "Listing price"},
            "amount_uzs": fields["listing_price"],
        },
        {
            "code": "agreed_price",
            "label": {"uz": "Kelishilgan narx (sotuvchiga to'g'ridan-to'g'ri)",
                      "ru": "Согласованная цена (напрямую продавцу)",
                      "en": "Agreed price (paid directly to the seller)"},
            "amount_uzs": fields["agreed_price"],
        },
        {
            "code": "savings",
            "label": {"uz": "Tejamkorlik", "ru": "Экономия", "en": "Savings"},
            "amount_uzs": quote.savings,
        },
        {
            "code": "savdo_fee",
            "label": {"uz": "Savdo komissiyasi (tejamkorlikning 10%i, 1 000 so'mgacha yaxlitlangan)",
                      "ru": "Комиссия Savdo (10% от экономии, округлено до 1 000 сум)",
                      "en": "Savdo commission (10% of savings, rounded to the nearest 1,000 so'm)"},
            "amount_uzs": quote.fee,
        },
    ]
    return {
        "id": invoice_id,
        "invoice_id": invoice_id,
        "demo": True,
        "status": "demo_unpaid",
        "item": fields["item"],
        "buyer_item": fields["item"],
        "listing_price": fields["listing_price"],
        "listing_price_uzs": fields["listing_price"],
        "agreed_price": fields["agreed_price"],
        "agreed_price_uzs": fields["agreed_price"],
        "savings": quote.savings,
        "savings_uzs": quote.savings,
        "fee": quote.fee,
        "fee_uzs": quote.fee,
        "commission_uzs": quote.fee,
        "total_due_uzs": quote.fee,
        "fee_due": quote.fee > 0,
        "currency": CURRENCY,
        "rate": COMMISSION_RATE,
        "mode": mode,
        "seller_contact_masked": MASKED_SELLER_CONTACT,
        "seller_contact_placeholder": {
            "uz": f"Sotuvchi kontakti: {MASKED_SELLER_CONTACT} (demo to'lovdan keyin ochiladi)",
            "ru": f"Контакт продавца: {MASKED_SELLER_CONTACT} (откроется после демо-оплаты)",
            "en": f"Seller contact: {MASKED_SELLER_CONTACT} (revealed after demo payment)",
        },
        "created_ts": _iso(created),
        "created_at": _iso(created),
        "lines": lines,
        "demo_notice": dict(DEMO_NOTICE),
        "notice": dict(DEMO_NOTICE),
    }


def pay_invoice_demo(invoice, now=None) -> dict:
    """Simulate a Click/Payme success for a DEMO invoice.

    Returns a receipt dict with status 'paid_demo'. The updated invoice
    copy is included under 'invoice'; the input invoice is not mutated.
    Paying an already-paid invoice is idempotent (same receipt id).
    No real money moves and no card details are involved.
    """
    inv = _as_dict(invoice)
    if inv.get("created") is False or not fee_enabled():
        # FEE_MODE=off: nothing to pay, no receipt is issued.
        return {
            "id": None,
            "receipt_id": None,
            "invoice_id": None,
            "created": False,
            "fee_mode": "off",
            "demo": True,
            "status": "fee_off_no_charge",
            "amount_uzs": 0,
            "fee_uzs": 0,
            "currency": CURRENCY,
            "method": "none_free_for_buyers",
            "timestamp": _iso(_now(now)),
            "item": inv.get("item") or inv.get("buyer_item") or "item",
            "note": {
                "uz": "Savdo xaridor uchun bepul: to'lov kerak emas.",
                "ru": "Savdo бесплатен для покупателя: оплата не нужна.",
                "en": "Savdo is free for buyers: no payment is needed.",
            },
            "demo_notice": dict(DEMO_NOTICE),
            "invoice": inv,
        }
    invoice_id = str(_get(inv, "id", "invoice_id", default="SAV-UNKNOWN"))
    fee = _price(_get(inv, "fee_uzs", "fee", "commission_uzs", "total_due_uzs"))
    already_paid = inv.get("status") == "paid_demo"
    paid_at = _now(inv.get("paid_ts")) if already_paid and inv.get("paid_ts") else _now(now)
    receipt_id = "SAV-R-{date}-{suffix}".format(
        date=paid_at.strftime("%Y%m%d"),
        suffix=_short_hash(invoice_id, fee),
    )
    updated = dict(inv)
    updated.update({
        "status": "paid_demo",
        "paid_ts": _iso(paid_at),
        "paid_at": _iso(paid_at),
        "receipt_id": receipt_id,
        "demo": True,
    })
    return {
        "id": receipt_id,
        "receipt_id": receipt_id,
        "invoice_id": invoice_id,
        "demo": True,
        "status": "paid_demo",
        "amount_uzs": fee,
        "fee_uzs": fee,
        "currency": CURRENCY,
        "method": "demo_click_payme_simulation",
        "timestamp": _iso(paid_at),
        "paid_ts": _iso(paid_at),
        "paid_at": _iso(paid_at),
        "item": inv.get("item") or inv.get("buyer_item") or "item",
        "note": dict(DEMO_PAYMENT_NOTE),
        "demo_notice": dict(DEMO_NOTICE),
        "invoice": updated,
    }


# -- savings proof card ---------------------------------------------------


def savings_proof_card(deal, now=None) -> dict:
    """Shareable proof of savings: text in uz/ru/en plus an HTML snippet.

    The HTML is self-contained (inline styles, no external assets) and
    safe to embed as-is: the item name is escaped. Both text and HTML
    carry the DEMO label and the honest simulated-vs-live label.
    """
    fields = _deal_fields(deal)
    quote = commission_quote(fields["listing_price"], fields["agreed_price"])
    mode = deal_mode(fields["raw"])
    item = fields["item"]
    before = fmt_uzs(fields["listing_price"])
    after = fmt_uzs(fields["agreed_price"])
    saved = fmt_uzs(quote.savings)
    fee = fmt_uzs(quote.fee)
    keep = fmt_uzs(quote.savings - quote.fee)
    labels = _MODE_LABELS[mode]

    if fee_enabled():
        text = {
            "uz": (
                f"DEMO | Savdo AI orqali kelishildi: {item}\n"
                f"E'lon narxi: {before} -> kelishilgan: {after}\n"
                f"Tejadingiz: {saved} (Savdo komissiyasi {fee}, sizda qoladi {keep})\n"
                f"{labels['uz']}\n"
                f"Demo to'lov: haqiqiy pul o'tkazilmadi."
            ),
            "ru": (
                f"DEMO | Согласовано через Savdo AI: {item}\n"
                f"Цена объявления: {before} -> согласовано: {after}\n"
                f"Вы сэкономили: {saved} (комиссия Savdo {fee}, у вас остаётся {keep})\n"
                f"{labels['ru']}\n"
                f"Демо-оплата: реальные деньги не переводились."
            ),
            "en": (
                f"DEMO | Negotiated by Savdo AI: {item}\n"
                f"Listing price: {before} -> agreed: {after}\n"
                f"You saved: {saved} (Savdo commission {fee}, you keep {keep})\n"
                f"{labels['en']}\n"
                f"Demo payment: no real money moved."
            ),
        }
        saved_line_html = (
            f"<p style=\"margin:4px 0;font-size:15px\">You saved: <b>{saved}</b>"
            f" (Savdo commission {fee}, you keep {keep})</p>"
        )
        pay_line_html = "Demo payment: no real money moved. Savdo never collects the item price."
    else:
        text = {
            "uz": (
                f"DEMO | Savdo AI orqali kelishildi: {item}\n"
                f"E'lon narxi: {before} -> kelishilgan: {after}\n"
                f"Tejadingiz: {saved}. Savdo xaridor uchun bepul.\n"
                f"{labels['uz']}"
            ),
            "ru": (
                f"DEMO | Согласовано через Savdo AI: {item}\n"
                f"Цена объявления: {before} -> согласовано: {after}\n"
                f"Вы сэкономили: {saved}. Savdo бесплатен для покупателя.\n"
                f"{labels['ru']}"
            ),
            "en": (
                f"DEMO | Negotiated by Savdo AI: {item}\n"
                f"Listing price: {before} -> agreed: {after}\n"
                f"You saved: {saved}. Savdo is free for buyers.\n"
                f"{labels['en']}"
            ),
        }
        saved_line_html = (
            f"<p style=\"margin:4px 0;font-size:15px\">You saved: <b>{saved}</b>. "
            "Savdo is free for buyers.</p>"
        )
        pay_line_html = "Savdo is free for buyers and never collects the item price."

    item_html = html.escape(item)
    mode_en = html.escape(labels["en"])
    card_html = (
        "<div style=\"font-family:Arial,Helvetica,sans-serif;max-width:420px;"
        "border:2px solid #b45309;border-radius:14px;padding:16px 18px;"
        "background:#fffaf3;color:#1c1917\">"
        "<div style=\"display:inline-block;background:#b45309;color:#fff;"
        "font-weight:700;font-size:12px;letter-spacing:1px;padding:3px 9px;"
        "border-radius:999px\">DEMO</div>"
        f"<h3 style=\"margin:10px 0 4px;font-size:18px\">Negotiated by Savdo AI: {item_html}</h3>"
        f"<p style=\"margin:4px 0;font-size:14px\">Listing price: <s>{before}</s>"
        f" &rarr; Agreed: <b>{after}</b></p>"
        + saved_line_html
        + f"<p style=\"margin:8px 0 2px;font-size:12px;color:#57534e\">{mode_en}</p>"
        "<p style=\"margin:2px 0;font-size:12px;color:#57534e\">"
        + pay_line_html + "</p>"
        "</div>"
    )

    return {
        "demo": True,
        "fee_mode": fee_mode(),
        "item": item,
        "mode": mode,
        "mode_label": dict(labels),
        "listing_price_uzs": fields["listing_price"],
        "agreed_price_uzs": fields["agreed_price"],
        "savings_uzs": quote.savings,
        "fee_uzs": quote.fee,
        "keep_uzs": quote.savings - quote.fee,
        "currency": CURRENCY,
        "text": text,
        "text_uz": text["uz"],
        "text_ru": text["ru"],
        "text_en": text["en"],
        "html": card_html,
        "demo_notice": dict(DEMO_NOTICE),
        "created_ts": _iso(_now(now)),
    }


# -- refund policy + disputes ---------------------------------------------


def refund_policy() -> dict:
    """Refund rules in uz/ru/en, plus the structured rule summary.

    With FEE_MODE=off there is no buyer fee to refund; the policy
    says so plainly and keeps the same structure.
    """
    if not fee_enabled():
        return {
            "demo": True,
            "fee_mode": "off",
            "dispute_window_days": DISPUTE_WINDOW_DAYS,
            "rules": {
                "no_buyer_fee": True,
                "no_savings_no_fee": True,
                "seller_no_show_full_fee_refund": True,
                "wrong_item_full_fee_refund": True,
                "price_not_honored_full_fee_refund": True,
                "buyer_changed_mind_after_unlock_no_refund": True,
            },
            "uz": (
                "Savdo xaridor uchun bepul: to'lov ham, qaytarish ham yo'q. "
                "Sotuvchi bilan kelishilgan narx bo'yicha muammo chiqsa, "
                "Savdo suhbat tarixini ko'rsatib yordam beradi, pul esa "
                "xaridor va sotuvchi orasida qoladi."
            ),
            "ru": (
                "Savdo бесплатен для покупателя: нет ни оплаты, ни возвратов. "
                "Если с согласованной ценой возникнет проблема, Savdo поможет "
                "историей переписки, а деньги остаются между покупателем и продавцом."
            ),
            "en": (
                "Savdo is free for buyers: there is no fee and nothing to "
                "refund. If an agreed price is not honored, Savdo helps "
                "with the conversation history; money stays between the "
                "buyer and the seller."
            ),
        }
    return {
        "demo": True,
        "dispute_window_days": DISPUTE_WINDOW_DAYS,
        "rules": {
            "no_savings_no_fee": True,
            "seller_no_show_full_fee_refund": True,
            "wrong_item_full_fee_refund": True,
            "price_not_honored_full_fee_refund": True,
            "buyer_changed_mind_after_unlock_no_refund": True,
        },
        "uz": (
            "Qaytarish qoidalari (DEMO rejim: haqiqiy pul o'tkazilmaydi, "
            "qaytarishlar ham demo):\n"
            "- Tejamkorlik bo'lmasa, komissiya 0: to'lov yo'q.\n"
            "- Komissiya to'langandan keyin sotuvchi kelmasa (seller_no_show), "
            "komissiya to'liq qaytariladi.\n"
            "- Kelishilgan narx hurmat qilinmasa (price_not_honored) yoki mahsulot "
            "kelishilgandan boshqacha bo'lsa (wrong_item), komissiya to'liq qaytariladi.\n"
            "- Kontakt ochilgandan keyin xaridor fikrini o'zgartirsa "
            "(buyer_changed_mind), qaytarish yo'q: komissiya savdo natijasi uchun olingan.\n"
            f"- Nizo (dispute) {DISPUTE_WINDOW_DAYS} kun ichida ochilishi kerak."
        ),
        "ru": (
            "Правила возврата (режим DEMO: реальные деньги не переводятся, "
            "возвраты тоже демо):\n"
            "- Нет экономии — комиссия 0: платить нечего.\n"
            "- Если после оплаты комиссии продавец не вышел на связь (seller_no_show), "
            "комиссия возвращается полностью.\n"
            "- Если согласованная цена не соблюдена (price_not_honored) или товар "
            "не соответствует договорённости (wrong_item), комиссия возвращается полностью.\n"
            "- Если покупатель передумал после открытия контакта "
            "(buyer_changed_mind), возврата нет: комиссия оплатила результат торга.\n"
            f"- Спор (dispute) нужно открыть в течение {DISPUTE_WINDOW_DAYS} дней."
        ),
        "en": (
            "Refund policy (DEMO mode: no real money moves, refunds are demo too):\n"
            "- No savings means no commission: there is nothing to pay.\n"
            "- If the seller does not show up after the commission is paid (seller_no_show), "
            "the commission is refunded in full.\n"
            "- If the agreed price is not honored (price_not_honored) or the item is "
            "not the negotiated one (wrong_item), the commission is refunded in full.\n"
            "- If the buyer changes their mind after the contact unlock "
            "(buyer_changed_mind), there is no refund: the commission paid for the "
            "negotiation result.\n"
            f"- A dispute must be opened within {DISPUTE_WINDOW_DAYS} days."
        ),
    }


def refund_eligibility(invoice, reason: str, now=None) -> dict:
    """Decide refund eligibility for one reason code.

    Eligible only when the reason is refundable, a fee was actually
    (demo-)paid, and the dispute is inside the 7-day window measured
    from payment (or invoice creation if unpaid).
    """
    if reason not in DISPUTE_REASONS:
        raise ValueError(
            f"unknown dispute reason {reason!r}; expected one of {', '.join(DISPUTE_REASONS)}"
        )
    inv = _as_dict(invoice)
    fee = _price(_get(inv, "fee_uzs", "fee", "commission_uzs", "total_due_uzs"))
    paid = inv.get("status") == "paid_demo" or bool(inv.get("paid_ts"))
    base = _now(_get(inv, "paid_ts", "paid_at", "created_ts", "created_at"))
    deadline = base + timedelta(days=DISPUTE_WINDOW_DAYS)
    opened = _now(now)
    within_window = opened <= deadline

    if reason not in _REFUNDABLE_REASONS:
        eligible, why = False, "buyer_changed_mind_no_refund"
    elif not fee:
        eligible, why = False, "no_fee_paid"
    elif not paid:
        eligible, why = False, "fee_not_paid_yet"
    elif not within_window:
        eligible, why = False, "dispute_window_expired"
    else:
        eligible, why = True, "refundable_reason"
    return {
        "reason": reason,
        "reason_code": reason,
        "eligible": eligible,
        "refund_eligible": eligible,
        "eligibility_reason": why,
        "refund_amount_uzs": fee if eligible else 0,
        "fee_uzs": fee,
        "within_window": within_window,
        "dispute_window_days": DISPUTE_WINDOW_DAYS,
        "window_deadline_ts": _iso(deadline),
        "demo": True,
    }


def open_dispute(invoice, reason: str, now=None) -> dict:
    """Open a DEMO dispute on an invoice. Initial state: 'open'.

    With FEE_MODE=off no dispute is created (there is no buyer fee
    to dispute); the returned record says created=False.
    """
    inv = _as_dict(invoice)
    if not fee_enabled():
        return {
            "id": None,
            "dispute_id": None,
            "invoice_id": _get(inv, "id", "invoice_id"),
            "created": False,
            "fee_mode": "off",
            "demo": True,
            "status": "disabled_fee_off",
            "state": "disabled_fee_off",
            "reason": reason,
            "reason_code": reason,
            "refund_eligible": False,
            "eligibility_reason": "no_buyer_fee",
            "refund_amount_uzs": 0,
            "fee_uzs": 0,
            "demo_notice": dict(DEMO_NOTICE),
        }
    invoice_id = str(_get(inv, "id", "invoice_id", default="SAV-UNKNOWN"))
    opened = _now(now)
    eligibility = refund_eligibility(inv, reason, now=opened)
    dispute_id = "SAV-D-{date}-{suffix}".format(
        date=opened.strftime("%Y%m%d"),
        suffix=_short_hash(invoice_id, reason),
    )
    return {
        "id": dispute_id,
        "dispute_id": dispute_id,
        "invoice_id": invoice_id,
        "demo": True,
        "status": DISPUTE_OPEN,
        "state": DISPUTE_OPEN,
        "reason": reason,
        "reason_code": reason,
        "refund_eligible": eligibility["eligible"],
        "eligibility_reason": eligibility["eligibility_reason"],
        "refund_amount_uzs": eligibility["refund_amount_uzs"],
        "fee_uzs": eligibility["fee_uzs"],
        "within_window": eligibility["within_window"],
        "dispute_window_days": DISPUTE_WINDOW_DAYS,
        "window_deadline_ts": eligibility["window_deadline_ts"],
        "opened_ts": _iso(opened),
        "opened_at": _iso(opened),
        "resolved_ts": None,
        "history": [{"state": DISPUTE_OPEN, "ts": _iso(opened),
                     "note": "DEMO dispute opened"}],
        "demo_notice": dict(DEMO_NOTICE),
    }


def _transition(dispute, new_state: str, now=None, note: str = "") -> dict:
    d = _as_dict(dispute)
    current = d.get("status") or d.get("state") or DISPUTE_OPEN
    if current in DISPUTE_TERMINAL_STATES:
        raise ValueError(f"dispute is already {current}; no further transitions")
    ts = _iso(_now(now))
    updated = dict(d)
    updated["status"] = new_state
    updated["state"] = new_state
    history = list(d.get("history") or [])
    history.append({"state": new_state, "ts": ts, "note": note or f"DEMO dispute -> {new_state}"})
    updated["history"] = history
    if new_state in DISPUTE_TERMINAL_STATES:
        updated["resolved_ts"] = ts
        updated["resolved_at"] = ts
        if new_state == DISPUTE_REJECTED:
            updated["refund_amount_uzs"] = 0
    updated["demo"] = True
    return updated


def review_dispute(dispute, now=None) -> dict:
    """Move an open dispute to 'under_review'."""
    d = _as_dict(dispute)
    current = d.get("status") or d.get("state") or DISPUTE_OPEN
    if current != DISPUTE_OPEN:
        raise ValueError(f"only an open dispute can move to under_review (now: {current})")
    return _transition(d, DISPUTE_UNDER_REVIEW, now=now, note="DEMO dispute under review")


def resolve_dispute(dispute, now=None) -> dict:
    """Resolve a dispute: 'refunded' if eligible, else 'rejected'.

    Works from 'open' or 'under_review'. Terminal disputes raise.
    The refund is a demo refund: no real money moves.
    """
    d = _as_dict(dispute)
    current = d.get("status") or d.get("state") or DISPUTE_OPEN
    if current in DISPUTE_TERMINAL_STATES:
        raise ValueError(f"dispute is already {current}; it cannot be resolved again")
    if d.get("refund_eligible"):
        resolved = _transition(d, DISPUTE_REFUNDED, now=now,
                               note="DEMO refund approved: fee refunded in full (demo)")
        resolved["refund_amount_uzs"] = _price(d.get("refund_amount_uzs")) or _price(d.get("fee_uzs"))
        return resolved
    return _transition(d, DISPUTE_REJECTED, now=now,
                       note="DEMO dispute rejected: not refund-eligible under the policy")


__all__ = [
    "fee_mode",
    "fee_enabled",
    "COMMISSION_RATE",
    "ROUND_TO_UZS",
    "DISPUTE_WINDOW_DAYS",
    "MASKED_SELLER_CONTACT",
    "DISPUTE_REASONS",
    "DISPUTE_STATES",
    "DEMO_NOTICE",
    "DEMO_PAYMENT_NOTE",
    "CommissionQuote",
    "commission_quote",
    "make_invoice",
    "pay_invoice_demo",
    "savings_proof_card",
    "refund_policy",
    "refund_eligibility",
    "open_dispute",
    "review_dispute",
    "resolve_dispute",
    "deal_mode",
    "fmt",
    "fmt_uzs",
]
