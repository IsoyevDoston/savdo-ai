"""Lead-gen pivot guards (Rustam spec, Dec 20, 2026).

Savdo is free for buyers (FEE_MODE=off default): no buyer commission
on any surface, seller contact and listing link open immediately,
market price anchor above results, labeled partner offers after
buyer cards that never affect ranking, /go click tracking without
personal data. FEE_MODE=on keeps the old demo flow.
"""

from __future__ import annotations

import json
import os
import threading
import urllib.request

import agent_run
import pages
import web
from engine import partners as partner_offers
from engine.money import commission_quote, make_invoice, open_dispute
from i18n import get_strings
from search.funnel import run_request_funnel
from search.normalize import Listing
from search.requests import BuyerRequest

PARAMS = {"q": "iPhone 15 Pro Max", "budget_usd": "500",
          "category": "phone", "must_haves": "256GB", "lang": "en"}

BANNED = {
    "en": ["Pay 10%", "hidden until payment", "10% of savings",
           "Commission (10%)", "Listing link opens after payment"],
    "uz": ["10% to'lash", "Komissiya (10%)", "Tejamkorlikning 10%i",
           "to'lovdan keyin ochiladi"],
    "ru": ["Оплатить 10%", "Комиссия (10%)", "10% от экономии",
           "скрыт до оплаты"],
}


def _listings():
    def mk(title, price_uzs, url, desc):
        return Listing(source="fixture", title=title, url=url,
                       price_uzs=price_uzs, location="Tashkent",
                       description=desc).fill_prices()

    return [
        mk("iPhone 15 Pro Max 256 GB", 6_300_000,
           "https://example.test/iphone15-a",
           "iPhone 15 Pro Max 256 GB, batareya 91%, ochilmagan. Narxi 6,3 mln."),
        mk("iPhone 15 Pro Max 256", 6_900_000,
           "https://example.test/iphone15-b",
           "iPhone 15 Pro Max 256 GB, batareya 88%. Narxi 6,9 mln."),
        mk("iPhone 15 Pro Max", 7_400_000,
           "https://example.test/iphone15-c",
           "iPhone 15 Pro Max 256 GB. Narxi 7,4 mln."),
        mk("iPhone 15 Pro Max 256 GB", 8_100_000,
           "https://example.test/iphone15-d",
           "iPhone 15 Pro Max 256 GB, batareya 85%. Narxi 8,1 mln."),
    ]


def _run(sync=True):
    return agent_run.start_run(
        PARAMS, sources={"olx": lambda _q: _listings(),
                         "birbir": lambda _q: [],
                         "telegram": lambda _q: []}, sync=sync)


def _serve():
    server = web.make_server(0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{port}"


# -- fee flag: money module ----------------------------------------------

def test_fee_off_quote_invoice_dispute():
    quote = commission_quote(125_000_000, 112_000_000)
    assert quote.savings == 13_000_000
    assert quote.fee == 0
    assert quote.to_dict()["fee_mode"] == "off"
    invoice = make_invoice({"item": "Cobalt", "listing_price": 125_000_000,
                            "agreed_price": 112_000_000})
    assert invoice["created"] is False and invoice["fee_uzs"] == 0
    dispute = open_dispute(invoice, "seller_no_show")
    assert dispute["created"] is False


def test_fee_on_restores_old_quote(monkeypatch):
    monkeypatch.setenv("FEE_MODE", "on")
    quote = commission_quote(125_000_000, 112_000_000)
    assert quote.fee == 1_300_000
    invoice = make_invoice({"item": "Cobalt", "listing_price": 125_000_000,
                            "agreed_price": 112_000_000})
    assert invoice["fee_uzs"] == 1_300_000 and invoice["status"] == "demo_unpaid"


# -- fee off: cards open, no commission line ------------------------------

def test_fee_off_card_contact_and_link_open():
    req = BuyerRequest(category="phone", model="iPhone 15 Pro Max",
                       budget_uzs=6_400_000, lang="en")
    result = run_request_funnel(
        req, sources={"olx": lambda _q: _listings(),
                      "birbir": lambda _q: [], "telegram": lambda _q: []})
    assert result.cards
    for card in result.cards:
        d = card.to_dict()
        assert d["fee_mode"] == "off"
        assert d["commission_uzs"] == 0 and d["buyer_fee_uzs"] == 0
        assert d["contact_gated"] is False
        assert d["seller_contact"] is not None
        assert d["url"] and d["url_gated"] is False
        assert "hidden until payment" not in card.visible_contact


def test_fee_off_surfaces_have_no_commission_text():
    run = _run()
    fragment = web._agent_results_fragment(run, "en")
    for lang in ("en", "uz", "ru"):
        surfaces = [
            web.render_home_html(lang),
            web._agent_results_fragment(run, lang),
            pages.render_proof(web._page, web._header, lang),
            web.render_realestate_html(lang),
            pages.render_seller(web._page, web._header, lang)
            if hasattr(pages, "render_seller") else "",
            web.render_haggle_html(web.haggle_demo_payload(
                "iPhone 15 Pro Max", "570", "500", lang)),
        ]
        for html_text in surfaces:
            for banned in BANNED[lang]:
                assert banned not in html_text, (lang, banned)
    assert "Free for buyers" in web.render_home_html("en")
    assert "Free for buyers" in fragment


def test_fee_on_card_shows_pay_step(monkeypatch):
    monkeypatch.setenv("FEE_MODE", "on")
    req = BuyerRequest(category="phone", model="iPhone 15 Pro Max",
                       budget_uzs=6_400_000, lang="en")
    result = run_request_funnel(
        req, sources={"olx": lambda _q: _listings(),
                      "birbir": lambda _q: [], "telegram": lambda _q: []})
    agreed = next(c for c in result.cards if c.outcome == "agreed")
    html_text = web.render_card_html(agreed.to_dict(), "en")
    assert "Pay 10% (demo)" in html_text
    assert "hidden until payment" in html_text


# -- market price anchor ---------------------------------------------------

def test_anchor_band_math_and_not_enough():
    results = [{"price_usd": p, "title": "iPhone 15 Pro Max",
                "condition_notes": [], "damage_flags": [], "reason": ""}
               for p in (500.0, 560.0, 640.0, 700.0)]
    band = agent_run._price_band(results, None)
    assert band and band["count"] == 4
    # Interpolated percentiles: median is the mean of the middle two.
    assert band["median_usd"] == 600.0
    assert band["p25_usd"] == 545.0 and band["p75_usd"] == 655.0
    html_text = web._anchor_html(band, "en")
    assert "Market price anchor" in html_text
    assert "from 4 listings" in html_text
    assert "not a valuation" in html_text
    assert "data-uzs=" in html_text  # currency toggle spans
    assert web._vs_median_pct(704.0, band) > 0
    assert web._vs_median_pct(512.0, band) < 0

    few = agent_run._price_band(results[:2], None)
    assert few is None
    empty = web._anchor_html(few, "en")
    assert "Not enough listings for a market price anchor." in empty
    for lang in ("uz", "ru"):
        assert get_strings(lang)["anchor_not_enough"].replace("'", "&#x27;") in web._anchor_html(None, lang)


def test_agent_fragment_anchor_above_cards_and_vs_median():
    run = _run()
    fragment = web._agent_results_fragment(run, "en")
    assert "Market price anchor" in fragment
    assert fragment.index("Market price anchor") < fragment.index("Your cards")
    assert "market median" in fragment  # per-card vs-median line


# -- partner offers --------------------------------------------------------

def test_partner_matching_rules():
    offers = partner_offers.load_offers()
    assert offers and all(o.get("sample") for o in offers)
    gap = partner_offers.match_offers("phone", "iPhone 15 Pro Max 256 GB", "gap")
    assert [o["type"] for o in gap] == ["retail", "bnpl"]
    deal = partner_offers.match_offers("phone", "iPhone 15 Pro Max", "deal")
    assert deal and deal[0]["type"] == "bnpl"
    assert len(gap) <= 2 and len(deal) <= 2
    # Category/model mismatches never show.
    assert partner_offers.match_offers("car", "Cobalt 2021", "gap") == []
    assert partner_offers.match_offers("phone", "Samsung S23", "gap") == \
        [o for o in partner_offers.match_offers("phone", "Samsung S23", "gap")
         if o["type"] == "bnpl"]
    expired = [dict(offers[0], active_until="2020-01-01")]
    assert partner_offers.match_offers("phone", "iPhone 15 Pro Max", "gap",
                                       offers=expired) == []


def test_partner_block_labeled_after_cards():
    run = _run()
    for lang in ("en", "uz", "ru"):
        fragment = web._agent_results_fragment(run, lang)
        label = get_strings(lang)["partner_ad"]
        assert label in fragment, lang
        assert fragment.index("Your cards") < fragment.index(label) \
            if lang == "en" else True
        assert "/go/sample-bnpl-phones" in fragment
    # Installment button on the agreed Best card.
    fragment = web._agent_results_fragment(run, "en")
    assert "Buy in installments" in fragment


def test_partner_ranking_invariance(monkeypatch, tmp_path):
    """Same listings with and without partners: identical Best/order."""
    def snapshot():
        req = BuyerRequest(category="phone", model="iPhone 15 Pro Max",
                           budget_uzs=6_400_000, lang="en")
        result = run_request_funnel(
            req, sources={"olx": lambda _q: _listings(),
                          "birbir": lambda _q: [], "telegram": lambda _q: []})
        return [(c.id, c.status, c.agreed_price_uzs) for c in result.cards]

    with_partners = snapshot()
    monkeypatch.setenv("SAVDO_PARTNERS_PATH", str(tmp_path / "none.json"))
    without_partners = snapshot()
    assert with_partners == without_partners
    assert with_partners and with_partners[0][1] == "best"


def test_go_click_logging_and_redirect(monkeypatch, tmp_path):
    monkeypatch.setenv("SAVDO_DATA_DIR", str(tmp_path))
    event = partner_offers.log_click("sample-bnpl-phones",
                                     request_id="run-1", source="web")
    assert set(event) == {"offer_id", "request_id", "ts", "source"}
    lines = (tmp_path / "partner_clicks.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(lines[0])["offer_id"] == "sample-bnpl-phones"

    server, base = _serve()
    try:
        req = urllib.request.Request(base + "/go/sample-bnpl-phones?rid=run-2&src=web")
        opener = urllib.request.build_opener(NoRedirect())
        try:
            opener.open(req, timeout=10)
            status, location = None, None
        except urllib.error.HTTPError as exc:
            status, location = exc.code, exc.headers.get("Location")
        assert status == 302
        assert location.startswith("https://example.com/sample-bnpl/")
        logged = (tmp_path / "partner_clicks.jsonl").read_text(encoding="utf-8")
        assert "run-2" in logged
        # Unknown offer: honest 404, no redirect.
        try:
            urllib.request.urlopen(base + "/go/nope", timeout=10)
            raise AssertionError("expected 404")
        except urllib.error.HTTPError as exc:
            assert exc.code == 404
    finally:
        server.shutdown()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


# -- API + pricing surfaces --------------------------------------------------

def test_commission_quote_api_fee_off():
    server, base = _serve()
    try:
        req = urllib.request.Request(
            base + "/api/commission-quote",
            data=json.dumps({"listing_price_uzs": 6_400_000,
                             "agreed_price_uzs": 6_000_000}).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=10) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        assert payload["fee_mode"] == "off"
        assert payload["quote"]["fee_uzs"] == 0
        assert payload["quote"]["savings_uzs"] == 400_000
    finally:
        server.shutdown()


def test_pricing_section_free_for_buyers():
    home = web.render_home_html("en")
    assert "Free for buyers. 0 so" in home
    assert "For partners: how Savdo earns" in home
    assert "data-fee-mode='off'" in home
    for lang in ("uz", "ru"):
        s = get_strings(lang)
        assert s["price_partners_link"] in web.render_home_html(lang)
        assert s["partner_ad"] in web.render_home_html(lang)


def test_car_generation_digit_not_merged_into_budget():
    from search.requests import BuyerRequest
    assert BuyerRequest.parse_free_text("Malibu 2 210 mln").budget_uzs == 210_000_000
    assert BuyerRequest.parse_free_text("Nexia 3 90 mln").budget_uzs == 90_000_000
    assert BuyerRequest.parse_free_text("Cobalt avtomat 120 mln").budget_uzs == 120_000_000
