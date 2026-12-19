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
                   ".bottombar", ".trust-strip", "min-height:44px", ":focus-visible"):
        assert "#232323" not in css and "#161616" not in css
        assert needle in css, needle


def test_home_hero_nav_console():
    home = web.render_home_html("en")
    for needle in ("We find it. We haggle.", "You save.", "Start free",
                   "Never above your budget", "Pay only if we save you money", "tests passing",
                   "class='top'", "How it works", "id='start'",
                   "data-cat='car'", "data-cat='phone'", "data-cat='rent'",
                   "id='request-form'", "id='search-form'",
                   "data-countup", "sdot live", "sdot warn",
                   "Step", "Monitoring", "Built to be trusted",
                   "Budget cap in code", "id='recent-box'",
                   "data-cur-btn='uzs'", "bottombar", "id='waitlist'", "filters-badge"):
        assert needle in home, needle


def test_home_languages():
    uz = web.render_home_html("uz")
    assert "Topamiz. Savdolashamiz." in uz and "Bepul boshlash" in uz
    ru = web.render_home_html("ru")
    assert "Вы экономите." in ru and "Начать бесплатно" in ru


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
                   "savecard", "Next steps", "msgrow buyer", "seller-row",
                   "Your max, enforced in code"):
        assert needle in out, needle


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
    for needle in ("demo-progress", "demo-replay", "dstep", "dnum", "Step 1", "Step 2", "Step 3"):
        assert needle in out, needle


def test_mentors_light_architecture():
    probe = web.search_payload("iPhone 15 Pro Max", "500", search_fn=_fake_search)
    out = pages.render_mentors(web._page, web._header, stats.counters(), probe["sources"])
    assert "#ffffff" in out and "#e03124" in out and "#2b2b2b" not in out  # light architecture svg
    assert "Test Savdo in 2 minutes" in out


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
