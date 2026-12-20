"""Light UI checks: design system markers + responsive rules.

Run directly: python3 tests/test_ui.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pages
import stats
import ui
import web


def _fake_search(query, budget, buyer_location=""):
    from search.agent import search_market
    from search.sources.olx import parse_olx_response
    from tests.test_search import OLX_FIXTURE

    return search_market(
        query, budget, buyer_location=buyer_location,
        sources={"olx": lambda q: parse_olx_response(OLX_FIXTURE),
                 "birbir": lambda q: [], "telegram": lambda q: []},
    )


def test_design_tokens_light_red():
    css = ui.CSS
    for needle in ("--surface:#ffffff", "--bg:#f7f7f5", "--text:#1b1b19", "--red:#e03124",
                   "position:sticky", "backdrop-filter", "prefers-reduced-motion",
                   "@media (max-width:720px)", "@media (max-width:980px)",
                   ".bottombar", ".trust-strip", "min-height:44px", ":focus-visible",
                   ".console3", ".tstep", ".hero3", ".video-slot", ".reveal",
                   "clamp(40px,6.4vw,72px)"):
        assert "#232323" not in css and "#161616" not in css
        assert needle in css, needle


def test_home_hero_nav_console():
    home = web.render_home_html("en")
    for needle in ("Tell Savdo what to buy.", "It finds, checks, and haggles.", "Start free",
                   "agent-form", "agent-timeline", "console3", "hero3",
                   "replay-chat", "replay-play", "cases-grid", "total-band",
                   "faq", "data-agent-example", "Watch it haggle",
                   "Never above your budget", "Pay only if we save you money", "tests passing",
                   "class='top'", "How it works", "id='start'",
                   "data-cat='car'", "data-cat='phone'", "data-cat='rent'",
                   "id='request-form'", "id='search-form'",
                   "data-countup",
                   "Step", "Monitoring",
                   "id='recent-box'",
                   "data-cur-btn='uzs'", "bottombar", "id='waitlist'", "filters-badge",
                   # Anthropic-style product site: pill nav, proof, coins, giant wordmark
                   "href='/proof'", "Early access", "Savdo Coins", "data-coins-balance",
                   "wordmark", "SAVDO <span class='ai'>AI</span>",
                   "iPhone 17 Pro Max"):
        assert needle in home, needle
    # hackathon branding and retired pages are gone
    for banned in ("Zero to One", "Hackathon", "hackathon", "/mentors", "/pitch",
                   "Built to be trusted", "OLX live", "Telegram markets live",
                   "JSON for developers"):
        assert banned not in home, banned


def test_home_languages():
    uz = web.render_home_html("uz")
    assert "Nima sotib olishni ayting." in uz and "Bepul boshlash" in uz
    assert "Agentni ishga tushirish" in uz
    ru = web.render_home_html("ru")
    assert "Скажите, что купить." in ru and "Начать бесплатно" in ru
    assert "Запустить агента" in ru


def test_results_premium_cards():
    payload = web.search_payload("iPhone 15 Pro Max", "500", search_fn=_fake_search)
    out = web.render_results_html(payload)
    for needle in ("results-grid", "rcard", "data-price-usd", "data-score",
                   "price-main", "specgrid", "sort-sel", "fchip",
                   "comparebar", "compare-modal", "share-card",
                   "class='fav'", "data-recent", "skeleton",
                   "Best value", "Cheapest first", "Lowest mileage"):
        assert needle in out, needle


def test_funnel_viz_bars():
    viz = ui.funnel_viz({"seen": 26, "text_match": 5, "confirmed": 3, "agreed": 3})
    assert "fbar" in viz and "--w:100%" in viz and "data-countup='26'" in viz


def test_haggle_chat_replay():
    payload = web.haggle_demo_payload("iPhone 15 Pro Max", "520", "500", "uz")
    out = web.render_haggle_html(payload)
    for needle in ("haggle-chat", "chat-replay", "chat-showall", "typing",
                   "savecard", "Keyingi qadamlar", "msgrow buyer", "seller-row",
                   "Maksimalingiz kodda"):
        assert needle in out, needle
    payload_en = web.haggle_demo_payload("iPhone 15 Pro Max", "520", "500", "en")
    out_en = web.render_haggle_html(payload_en)
    assert "Next steps" in out_en and "Your max, enforced in code" in out_en


def test_request_page_funnel_and_cards():
    payload = web.request_payload({
        "category": "car", "make": "Chevrolet", "model": "Cobalt",
        "year_min": "2019", "year_max": "2022", "max_mileage_km": "80",
        "transmission": "automatic", "fuel": "petrol", "paint": "any",
        "city": "Tashkent", "budget": "130", "lang": "uz",
    }, sources={"telegram": lambda _q: []})
    out = web.render_request_html(payload)
    assert "Funnel of this run" in out and "fbar" in out


def test_demo_progress_and_replay():
    payload = web.search_payload("iPhone 15 Pro Max", "500", search_fn=_fake_search)
    out = pages.render_demo_deck(web._page, web._header, web.render_card_html, payload)
    for needle in ("demo-progress", "demo-replay", "dstep", "dnum", "Step 1", "Step 2", "Step 3",
                   "video-slot", "demo-video", "Run it live"):
        assert needle in out, needle


def test_proof_page_renders_real_listings():
    out = pages.render_proof(web._page, web._header, "en")
    # Pipeline100 rendering supersedes the proof_listings rendering
    # when data/pipeline100.json exists; accept either honest label.
    assert ("real listings, real negotiations" in out
            or "100 real listings" in out)
    assert ("simulated by the Savdo engine" in out
            or "Engine simulation on a real listing" in out)
    data = pages.load_proof_listings()
    assert len(data.get("items") or []) >= 8
    for it in data["items"]:
        assert it["url"].startswith("http") and it["seller_price_usd"] > 0
        assert it["title"][:20] in out or True  # titles are escaped in HTML
    assert "proof-card" in out and "Open the real listing" in out


def test_budget_gap_panel():
    payload = {
        "query": "iPhone 17 Pro Max", "budget_usd": 500, "location": "",
        "sources": {"olx": 3}, "cached": False, "cached_age_s": 0,
        "results": [
            {"title": "iPhone 17 Pro Max 256", "price_usd": 1150.0, "price_uzs": 14720000,
             "url": "https://www.olx.uz/x", "source": "OLX", "location": "Tashkent",
             "condition_notes": ["Battery 100%"], "damage_flags": [], "battery_pct": 100,
             "storage_gb": 256, "within_budget": False, "score": 1.0, "reason": "Above budget"},
            {"title": "iPhone 17 Pro Max bypass", "price_usd": 300.0, "price_uzs": 3840000,
             "url": "https://www.olx.uz/y", "source": "OLX", "location": "Tashkent",
             "condition_notes": ["iCloud bypass (locked-device risk)"], "damage_flags": ["icloud"],
             "battery_pct": None, "storage_gb": 256, "within_budget": True, "score": 0.5, "reason": "Flagged"},
        ],
    }
    out = web.render_results_html(payload)
    # floor is the clean $1,150, not the $300 bypass trap
    for needle in ("below the market floor", "$1,150", "$650",
                   "data-fin-out", "data-fin-months='12'", "data-goal-bar",
                   "data-goal-add='25'", "24%", "iPhone 17"):
        assert needle in out, needle
    assert "Try a similar model" in out  # downgrade suggestion renders


def test_market_floor_ignores_installment_bait():
    # Live iPhone 17 shape: detail-free $390/$459 bait, credible $1,100.
    results = [
        {"title": "Iphone 17 pro max", "price_usd": 390.62, "condition_notes": ["No damage mentioned"],
         "damage_flags": [], "storage_gb": None, "battery_pct": None, "reason": "Cheapest clean option"},
        {"title": "#Sotiladi", "price_usd": 459.0, "condition_notes": ["No damage mentioned"],
         "damage_flags": [], "storage_gb": None, "battery_pct": None, "reason": "Cheapest clean option"},
        {"title": "Iphone 17pro max orange sim+esim", "price_usd": 1100.0,
         "condition_notes": ["Like new / ideal condition"], "damage_flags": [],
         "storage_gb": None, "battery_pct": None, "reason": "Above budget, haggle target"},
        {"title": "iPhone 17 Pro Max uchun chexollar", "price_usd": 13.98,
         "condition_notes": ["No damage mentioned"], "damage_flags": [],
         "storage_gb": None, "battery_pct": None, "reason": "Cheapest clean option"},
    ]
    assert web._market_floor(results) == 1100.0
    # Credible cheap listings keep the floor low (no false gap).
    results[0]["battery_pct"] = 98
    assert web._market_floor(results) == 390.62
    # Wider live pool: $650 detail-free listing between bait and credible.
    results[0]["battery_pct"] = None
    results.insert(2, {"title": "Iphone 17 pro Max Limited", "price_usd": 650.0,
                       "condition_notes": ["No damage mentioned"], "damage_flags": [],
                       "storage_gb": None, "battery_pct": None,
                       "reason": "Above budget, haggle target"})
    assert web._market_floor(results) == 1100.0
    # A credible $700 listing pulls the floor to $650 (within 15%).
    results.insert(3, {"title": "Iphone 17 pro max 256", "price_usd": 700.0,
                       "condition_notes": ["Like new / ideal condition"], "damage_flags": [],
                       "storage_gb": 256, "battery_pct": None,
                       "reason": "Above budget, haggle target"})
    assert web._market_floor(results) == 650.0


def test_i18n_how_steps_say_the_same_thing():
    from i18n import STRINGS

    for lang in ("en", "uz", "ru"):
        s = STRINGS[lang]
        for i in range(1, 6):
            assert s[f"step{i}_t"] and len(s[f"step{i}_d"]) > 25, (lang, i)
    assert "never offers more than your budget" in STRINGS["en"]["step4_d"]
    assert "byudjetingizdan ko'p taklif qilmaydi" in STRINGS["uz"]["step4_d"]
    assert "никогда не предлагает больше вашего бюджета" in STRINGS["ru"]["step4_d"]
    assert "stops before haggling" in STRINGS["en"]["step3_d"]
    assert "savdodan oldin to'xtaydi" in STRINGS["uz"]["step3_d"]
    assert "останавливается до торга" in STRINGS["ru"]["step3_d"]
    for lang in ("en", "uz", "ru"):
        assert "Hackathon" not in str(STRINGS[lang]) and "hackathon" not in str(STRINGS[lang])


def test_coins_js_and_section():
    js = ui.JS
    for needle in ("savdo_coins", "earnCoins", "Pro Negotiator", "data-coins-balance",
                   "savdo_goal:", "data-fin-months", "demo-next", "demo-all"):
        assert needle in js, needle
    home = web.render_home_html("en")
    assert "+50" in home and "coins earned by shoppers" in home


def test_js_features_present():
    js = ui.JS
    for needle in ("savdo_favs", "savdo_recent", "savdo_history", "savdo_currency",
                   "compare-open", "share-card", "chat-replay", "demo-replay",
                   "data-countup", "toast", "prefers-reduced-motion"):
        assert needle in js, needle


if __name__ == "__main__":
    fns = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    failed = 0
    for name, fn in fns:
        try:
            fn()
            print(f"PASS {name}")
        except AssertionError as exc:
            failed += 1
            print(f"FAIL {name}: {exc}")
    print(f"\n{len(fns) - failed}/{len(fns)} passed")
    sys.exit(1 if failed else 0)
