"""Localization parity checks (uz/ru/en) for all user-facing strings.

Asserts: identical key sets across languages, non-empty values, identical
numbers per key, no seller-chat slang (sh->w, ch->c, o'->o) in Uzbek UI
strings, no untranslated English leakage in uz/ru UI strings, terminology
standard (commission, never fee; 0 if no savings), and rendered-page
checks proving the uz/ru surfaces actually use the localized strings.

Run directly: python3 tests/test_i18n_parity.py
"""

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import i18n
import pages
import web

LANGS = ("en", "uz", "ru")

# Strings that are legitimately identical across languages (brand terms,
# loanwords, codes). Anything else identical to English is a leak.
_IDENTICAL_OK = {
    "Demo", "Savdo Coins", "STOP", "FAQ", "OLX", "Telegram", "Click",
    "Payme", "Uzum", "so'm", "Savdo", "Cobalt", "iPhone", "Chevrolet",
    "bonus", "Model", "Face", "0 so'm",  # standard loanwords / brand names in uz/ru UI
}

# Tokens allowed to contain w/c in Uzbek UI strings (brand/loanwords and
# standard words where c is followed by h, e.g. "ochil...", "chunki").
_UZ_TOKEN_OK = {
    "coins", "cobalt", "click", "icloud", "chevrolet", "watch",
    "ochilmagan", "ochilguncha", "ochiladi", "chunki", "chiroyli",
    "choy", "uchun", "uchrashuv", "ochiq", "ochish", "ochadi",
    "chumoli", "chegirma", "chek", "chet", "chala", "chidamli",
}

# English function words that must never appear in uz/ru UI strings.
_EN_LEAK_WORDS = {
    "the", "and", "with", "your", "you", "savings", "commission",
    "enforced", "fee", "only", "success", "budget", "seller", "buyer",
    "listing", "listings", "search", "found", "ready", "check",
}


def _numbers(text):
    """Normalized number multiset: separators stripped, % == foiz."""
    t = text.lower().replace("foiz", "%")
    t = re.sub(r"(\d)[\s,](\d{3}\b)", r"\1\2", t)
    t = re.sub(r"(\d),(\d)", r"\1.\2", t)
    return sorted(re.findall(r"\d+(?:\.\d+)?", t))


def test_key_parity_and_nonempty():
    sets = {lang: set(i18n.STRINGS[lang]) for lang in LANGS}
    assert sets["en"] == sets["uz"] == sets["ru"], (
        f"key mismatch: en-only={sorted(sets['en'] - sets['uz'] - sets['ru'])[:5]} "
        f"uz-only={sorted(sets['uz'] - sets['en'])[:5]} "
        f"ru-only={sorted(sets['ru'] - sets['en'])[:5]}")
    for lang in LANGS:
        for key, val in i18n.STRINGS[lang].items():
            assert isinstance(val, str) and val.strip(), f"{lang}.{key} empty"


def test_numbers_identical_across_languages():
    bad = []
    for key in i18n.STRINGS["en"]:
        nums = {lang: _numbers(i18n.STRINGS[lang][key]) for lang in LANGS}
        if not (nums["en"] == nums["uz"] == nums["ru"]):
            bad.append((key, nums))
    assert not bad, f"number mismatches: {bad[:5]}"


def test_uz_no_seller_slang():
    """Slang forms (sh->w, ch->c, o'->o) belong to seller messages only."""
    bad = []
    for key, val in i18n.STRINGS["uz"].items():
        for tok in re.findall(r"[A-Za-z']+", re.sub(r"\{\w+\}", "", val)):
            low = tok.lower()
            if low in _UZ_TOKEN_OK or tok in _IDENTICAL_OK:
                continue
            if "w" in low:
                bad.append((key, tok))
            # standalone c not followed by h is slang spelling
            if re.search(r"c(?!h)", low) and low not in _UZ_TOKEN_OK:
                bad.append((key, tok))
    assert not bad, f"slang in uz UI strings: {bad[:8]}"


def test_no_english_leakage():
    bad = []
    for lang in ("uz", "ru"):
        for key, val in i18n.STRINGS[lang].items():
            en = i18n.STRINGS["en"][key]
            if val == en and val.strip() not in _IDENTICAL_OK \
                    and len(val.strip()) > 3 \
                    and not re.fullmatch(r"[\d\s.,%+\-/()]+", val.strip()):
                bad.append((lang, key, val[:40]))
                continue
            words = {w.lower() for w in re.findall(r"[A-Za-z']+", re.sub(r"\{\w+\}", "", val))}
            leak = words & _EN_LEAK_WORDS
            if leak:
                bad.append((lang, key, sorted(leak)))
    assert not bad, f"english leakage: {bad[:8]}"


def test_terminology_standard():
    """English: commission, never fee (except 'no listing fee' meaning)."""
    for key, val in i18n.STRINGS["en"].items():
        low = re.sub(r"\{\w+\}", "", val.lower())
        if re.search(r"\bfee\b", low):
            assert "listing fee" in low, f"en.{key} uses 'fee': {val[:60]}"
    joined = " ".join(i18n.STRINGS["en"].values()).lower()
    assert "10%" in joined and "commission" in joined
    uz = " ".join(i18n.STRINGS["uz"].values()).lower()
    assert "komissiya" in uz
    ru = " ".join(i18n.STRINGS["ru"].values()).lower()
    assert "комиссия" in ru


def test_seller_content_parity():
    import seller_content

    def leaves(obj, path=""):
        out = {}
        if isinstance(obj, dict):
            for k, v in obj.items():
                out.update(leaves(v, f"{path}.{k}"))
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                out.update(leaves(v, f"{path}[{i}]"))
        elif isinstance(obj, str):
            out[path] = obj
        return out

    per_lang = {}
    for lang in LANGS:
        merged = {}
        merged.update(leaves(seller_content.SELLER_LANDING[lang], "landing"))
        merged.update(leaves(seller_content.SELLER_FAQ[lang], "faq"))
        per_lang[lang] = merged
    sets = {lang: set(v) for lang, v in per_lang.items()}
    assert sets["en"] == sets["uz"] == sets["ru"], "seller content key mismatch"
    for lang in LANGS:
        for path, val in per_lang[lang].items():
            assert val.strip(), f"seller {lang}{path} empty"
            assert "—" not in val, f"em-dash in seller {lang}{path}"


def test_engine_string_parity():
    from engine import haggle, seller_fsm
    from search import risk

    for name, table in (("haggle.LINES", haggle.LINES),
                        ("seller_fsm.LINES", seller_fsm.LINES)):
        assert set(table) >= set(LANGS), f"{name} missing a language table"
        keysets = {lang: set(table[lang]) for lang in LANGS}
        assert keysets["en"] == keysets["uz"] == keysets["ru"], \
            f"{name} key mismatch across languages"
        for lang in LANGS:
            for key, entry in table[lang].items():
                assert str(entry).strip(), f"{name}.{lang}.{key} empty"
    for key, entry in risk._REASON_TEXT.items():
        assert set(entry) >= set(LANGS), f"risk.{key} missing lang"


def test_rendered_home_localized():
    uz = web.render_home_html("uz")
    assert "Kutish" in uz and "yxati" in uz  # apostrophe HTML-escaped
    assert "We find it. We haggle." not in uz
    ru = web.render_home_html("ru")
    assert "Лист ожидания" in ru
    assert "We find it. We haggle." not in ru
    en = web.render_home_html("en")
    assert "We find it. We haggle." in en


def test_rendered_card_localized():
    card = {
        "title": "Cobalt 2020", "seller_price": "125 mln so'm",
        "agreed_price": "112 mln so'm", "savings": "13 mln so'm",
        "savings_uzs": 13_000_000, "commission_uzs": 1_300_000,
        "commission": "1.3 mln so'm", "url": "https://example.invalid/x",
        "contact": "hidden", "risk": {"level": "low", "score": 5, "reasons": []},
        "condition_notes": [], "rank_reason": "", "source": "olx",
        "location": "Toshkent", "haggle_id": "t1", "language": "uz",
        "paid": False, "contact_gated": True, "seller_contact": "",
        "id": "t1", "simulated_haggle": True, "status": "agreed",
        "transcript": [], "kind": "best", "characteristics": "",
        "commission_note": "", "rank_label": "Best", "price_label": "",
    }
    # Lead-gen pivot: fee off by default, so the card shows the
    # free-for-buyers line and the open listing link, localized.
    uz = web.render_card_html(card, "uz")
    assert "bepul" in uz
    assert "hidden until payment" not in uz
    assert "yashirin" not in uz
    ru = web.render_card_html(card, "ru")
    assert "Бесплатно для покупателей" in ru
    assert "скрыт до оплаты" not in ru


def test_rendered_proof_localized():
    ru = pages.render_proof(web._page, web._header, "ru")
    # JS strings injected for this page must be Russian, not English
    # (the English literals left in the script are unused fallbacks).
    assert '"js_act_listings": "реальных объявлений проанализировано"' in ru
    assert '"js_act_listings": "real listings analyzed"' not in ru
    assert ("смоделированный торг" in ru or "реальных объявлений" in ru
            or "Симуляция движка" in ru)


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for fn in fns:
        fn()
        print(f"PASS {fn.__name__}")
    print(f"{len(fns)} tests passed")
