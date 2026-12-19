"""Search agent tests. Run: pytest tests/  (or python3 tests/test_search.py)

Network is mocked everywhere: OLX/Birbir/Telegram fetchers are
injected fixtures.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from search import (
    Listing,
    extract_condition,
    parse_budget,
    parse_find_command,
    parse_price_text,
    rank_listings,
    search_market,
)
from search.sources.olx import parse_olx_response, search_olx
from search.sources.telegram_channels import parse_channel_html, post_matches
from web import render_results_html, search_payload


# -- price parsing ----------------------------------------------------

def test_parse_price_usd_forms():
    assert parse_price_text("$500")[0] == 500
    assert parse_price_text("500$")[0] == 500
    assert parse_price_text("500 USD")[0] == 500
    assert parse_price_text("цена 450 долларов")[0] == 450


def test_parse_price_uzs_forms():
    usd, uzs = parse_price_text("6 400 000 so'm")
    assert uzs == 6_400_000 and 490 < usd < 510
    usd, uzs = parse_price_text("6.4 mln")
    assert uzs == 6_400_000
    usd, uzs = parse_price_text("6,4 млн")
    assert uzs == 6_400_000
    usd, uzs = parse_price_text("500 ming")
    assert uzs == 500_000
    assert parse_price_text("salom, hali bormi?") == (None, None)


def test_parse_budget():
    assert parse_budget("500") == 500
    assert parse_budget("$500") == 500
    assert parse_budget("6.4 mln") == 500
    assert parse_budget("6400000") == 500


def test_parse_find_command():
    assert parse_find_command("/find iPhone 15 Pro Max 500") == ("iPhone 15 Pro Max", 500)
    assert parse_find_command("iPhone 15 Pro Max $500") == ("iPhone 15 Pro Max", 500)
    assert parse_find_command("BMW 20000$") == ("BMW", 20000)
    assert parse_find_command("/find iPhone 15 Pro Max 6.4 mln")[1] == 500
    # Model number alone is not a budget.
    assert parse_find_command("iPhone 15") is None
    assert parse_find_command("salom") is None


# -- condition extraction ----------------------------------------------

def _listing(text, **kw):
    return extract_condition(Listing(source="test", title=text, url="https://x", **kw))


def test_condition_english():
    l = _listing("iPhone 15 Pro Max 256 GB, battery 87%, screen replaced, box included")
    assert l.battery_pct == 87
    assert l.storage_gb == 256
    assert "display" in l.damage_flags
    assert "Battery 87%" in l.condition_notes
    assert "Box and documents" in l.condition_notes


def test_condition_uzbek():
    l = _listing("iPhone 15 Pro Max, ekrani almashtirilgan, batareya 92%, holati ideal, kafolat bor")
    assert l.battery_pct == 92
    assert "display" in l.damage_flags
    assert "Like new / ideal condition" in l.condition_notes
    assert "Warranty" in l.condition_notes


def test_condition_russian():
    l = _listing("iPhone 15 Pro Max, экран разбит, камера не работает, аккумулятор 81%")
    assert l.battery_pct == 81
    assert "display" in l.damage_flags
    assert "camera" in l.damage_flags


def test_condition_bypass_and_uzbek_glass():
    l = _listing("iPhone 15 Pro Max Black. Bypass, battery 100%")
    assert "bypass" in l.damage_flags
    l = _listing("Tel Iphone 15 pro max, oldi oyna shishasi sinib qogan")
    assert "display" in l.damage_flags


def test_ranking_suspicious_low_price():
    cheap_bait = extract_condition(Listing(
        "telegram:telefon_bozor", "iPhone 15 Pro Max", "https://t.me/x/9",
        price_usd=31, location="Toshkent").fill_prices())
    fair = extract_condition(Listing(
        "olx", "iPhone 15 Pro Max 256GB, battery 95%", "https://olx/9",
        price_usd=480, location="Ташкент").fill_prices())
    ranked = rank_listings([cheap_bait, fair], budget_usd=500, top_n=2)
    assert ranked[0].listing.url == "https://olx/9"
    assert "too low" in ranked[1].reason


def test_condition_clean_fallback():
    l = _listing("iPhone 15 Pro Max 512 GB sotiladi")
    assert l.storage_gb == 512
    assert l.condition_notes == ["No damage mentioned"]
    assert not l.damage_flags


# -- ranking ------------------------------------------------------------

def _fixture_listings():
    raw = [
        Listing("olx", "iPhone 15 Pro Max 256GB ideal, battery 96%", "https://olx/1",
                price_usd=540, location="Ташкент, Юнусабадский район"),
        Listing("olx", "iPhone 15 Pro Max, screen replaced, battery 88%", "https://olx/2",
                price_usd=430, location="Ташкент"),
        Listing("olx", "iPhone 15 Pro Max 256GB, battery 84%", "https://olx/3",
                price_usd=470, location="Ташкент"),
        Listing("telegram:telefonlar", "iPhone 15 Pro Max yangi kabi, battery 100%", "https://t.me/x/1",
                price_usd=495, location="Toshkent"),
        Listing("olx", "iPhone 15 Pro Max camera broken", "https://olx/4",
                price_usd=380, location="Самарканд"),
    ]
    return [extract_condition(l.fill_prices()) for l in raw]


def test_ranking_within_budget_and_condition():
    ranked = rank_listings(_fixture_listings(), budget_usd=500, top_n=5)
    urls = [r.listing.url for r in ranked]
    # Over-budget clean phone goes last despite good condition.
    assert urls[-1] == "https://olx/1"
    assert ranked[-1].within_budget is False
    # Camera-broken cheapest does not win: damage penalty beats price.
    assert urls[0] != "https://olx/4"
    # A clean in-budget option leads.
    assert ranked[0].within_budget is True
    assert ranked[0].reason
    # Reasons explain damage and low battery.
    by_url = {r.listing.url: r for r in ranked}
    assert "Display damage" in by_url["https://olx/2"].reason
    assert "Low battery" in by_url["https://olx/3"].reason


# -- OLX fixture --------------------------------------------------------

OLX_FIXTURE = {
    "data": [
        {
            "title": "Iphone 15 Pro Max 256 GB",
            "url": "https://www.olx.uz/d/obyavlenie/iphone-15-pro-max-ID1.html",
            "description": "Holati ideal, batareya 91%, quti bor",
            "created_time": "2026-12-18T10:00:00+05:00",
            "location": {"city": {"name": "Ташкент"}, "district": {"name": "Алмазарский район"}},
            "params": [
                {"key": "price", "value": {"value": 470, "currency": "UYE",
                                           "converted_value": 6016000, "label": "6 016 000 сум"}},
                {"key": "state", "value": {"key": "used", "label": "Б/у"}},
            ],
        },
        {"title": "", "url": ""},  # junk offer skipped
    ]
}


def test_olx_fixture_parse():
    listings = parse_olx_response(OLX_FIXTURE)
    assert len(listings) == 1
    l = listings[0]
    assert l.price_usd == 470
    assert l.price_uzs == 6_016_000
    assert "Ташкент" in l.location
    extract_condition(l)
    assert l.battery_pct == 91
    assert l.storage_gb == 256


def test_olx_search_with_mock_fetcher():
    listings = search_olx("iPhone 15 Pro Max", fetcher=lambda url: OLX_FIXTURE)
    assert len(listings) == 1
    # Fetcher failure degrades to [].
    def boom(url):
        raise OSError("network down")
    assert search_olx("x", fetcher=boom) == []


# -- Telegram fixture ---------------------------------------------------

TG_HTML = """
<div class="tgme_widget_message" data-post="telefonlar/101">
 <div class="tgme_widget_message_text">iPhone 15 Pro Max 256GB<br>batareya 89%<br>Narxi: 490$<br>aloqa @seller_uz</div>
 <time datetime="2026-12-19T08:00:00+00:00"></time>
</div>
<div class="tgme_widget_message" data-post="telefonlar/102">
 <div class="tgme_widget_message_text">Samsung S24 sotiladi 700$</div>
</div>
"""


def test_telegram_parse_and_match():
    posts = parse_channel_html(TG_HTML, "telefonlar")
    assert len(posts) == 2
    assert posts[0]["url"] == "https://t.me/telefonlar/101"
    assert post_matches(posts[0]["text"], "iPhone 15 Pro Max")
    assert not post_matches(posts[1]["text"], "iPhone 15 Pro Max")


# -- agent + web ---------------------------------------------------------

def test_search_market_with_fixture_sources():
    def fake_olx(q):
        return parse_olx_response(OLX_FIXTURE)
    ranked, counts = search_market(
        "iPhone 15 Pro Max", 500,
        sources={"olx": fake_olx, "birbir": lambda q: [], "telegram": lambda q: []},
    )
    assert counts["olx"] == 1
    assert ranked and ranked[0].listing.price_usd == 470
    assert ranked[0].within_budget


def test_car_query_parts_do_not_outrank_cars():
    raw = [
        Listing("olx", "Malibu 2 fara komplekt, orqasi BMW style, 2018", "https://olx/p1",
                price_usd=23, location="Ташкент"),
        Listing("olx", "BMW 330i 2019 Запчасти", "https://olx/p2",
                price_usd=2000, location="Ташкент"),
        Listing("olx", "Диски Bmw X6 оригинальные", "https://olx/p3",
                price_usd=800, location="Ташкент"),
        Listing("olx", "BMW 320i 2018, probeg 120000 km, avtomat, benzin", "https://olx/car1",
                price_usd=18500, location="Ташкент"),
        Listing("olx", "BMW X5 2016, mexanika, yurgan 200000 km", "https://olx/car2",
                price_usd=24000, location="Самарканд"),
    ]
    listings = [extract_condition(l.fill_prices()) for l in raw]
    ranked = rank_listings(listings, budget_usd=20000, top_n=5, query="BMW")
    urls = [r.listing.url for r in ranked]
    # The real in-budget car leads; parts sink below both cars.
    assert urls[0] == "https://olx/car1", urls
    assert urls.index("https://olx/car2") < urls.index("https://olx/p1")
    by_url = {r.listing.url: r for r in ranked}
    for parts_url in ("https://olx/p1", "https://olx/p2", "https://olx/p3"):
        assert by_url[parts_url].reason == "Parts/accessory, not a car", by_url[parts_url].reason
    # Phone searches are unaffected by the car filter.
    phones = rank_listings(_fixture_listings(), budget_usd=500, top_n=5,
                           query="iPhone 15 Pro Max")
    assert phones[0].within_budget is True
    assert all("Parts" not in r.reason for r in phones)


def test_haggle_alias_params_and_bad_input():
    from web import haggle_demo_payload

    payload = haggle_demo_payload("iPhone 15 Pro Max", "520", "500", "uz")
    assert payload["outcome"] in ("ACCEPT", "WALK_AWAY", "HANDOFF")
    assert payload["transcript"]
    if payload["agreed_price_usd"] is not None:
        assert payload["agreed_price_usd"] <= 500
    try:
        haggle_demo_payload("iPhone", "", "", "uz")
        raise AssertionError("empty prices must raise ValueError")
    except ValueError:
        pass


def test_web_payload_and_html():
    payload = search_payload(
        "iPhone 15 Pro Max", "500",
        search_fn=lambda q, b: search_market(
            q, b, sources={"olx": lambda qq: parse_olx_response(OLX_FIXTURE),
                           "birbir": lambda qq: [], "telegram": lambda qq: []}),
    )
    assert payload["budget_usd"] == 500
    assert payload["results"][0]["price_usd"] == 470
    page = render_results_html(payload)
    assert "Iphone 15 Pro Max" in page
    assert "Battery 91%" in page


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items()) if name.startswith("test_")]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"PASS {name}")
        except AssertionError as exc:
            failed += 1
            print(f"FAIL {name}: {exc}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
