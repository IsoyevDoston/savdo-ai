"""Pipeline100 tests. Run: python3 tests/test_pipeline100.py

Fully offline: fixture listings and injected search/contact fakes.
No real OLX call, no real phone, nothing sent.
"""

import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import pipeline100 as p100
from bot.phones import SellerContact
from search.normalize import Listing

FAKE_PHONE = "+998900000001"  # fixture number, not a real subscriber
FAKE_MASKED = "+998 ** *** ** 01"


def fake_contact(_listing):
    return SellerContact(phone=FAKE_PHONE, olx_chat_available=True,
                         olx_offer_id="12345678", sources=["test"])


def no_contact(_listing):
    return SellerContact(sources=["test"])


def spec_by_id(specs, spec_id):
    return next(s for s in specs if s.id == spec_id)


def cobalt_listing(url="https://www.olx.uz/d/cobalt-test.html", price=125_000_000,
                   title="Cobalt 2021 avtomat",
                   description="Cobalt 2021 avtomat, probeg 45 ming km, kraska yo'q, 125 mln",
                   location="Toshkent"):
    return Listing(source="olx", title=title, url=url, price_uzs=price,
                   description=description, location=location,
                   offer_id="12345678", olx_chat=True).fill_prices()


# ------------------------------------------------------------------ requests

def test_build_requests_core_six_and_supplementary():
    specs = p100.build_requests()
    assert [s.id for s in specs[:6]] == [
        "iphone-15-pro-max", "iphone-13", "cobalt", "spark", "malibu", "rent-1-room",
    ]
    assert all(not s.supplementary for s in specs[:6])
    supp = [s.id for s in specs if s.supplementary]
    assert supp == ["supp-samsung-galaxy", "supp-nexia", "supp-lacetti"]
    ip15 = spec_by_id(specs, "iphone-15-pro-max").request
    assert ip15.budget_uzs == 500 * 12800
    ip13 = spec_by_id(specs, "iphone-13").request
    assert (ip13.storage_gb, ip13.battery_min_pct, ip13.repair, ip13.budget_uzs) == \
        (128, 85, "never_opened", 3_500_000)
    cobalt = spec_by_id(specs, "cobalt").request
    assert (cobalt.year_min, cobalt.year_max, cobalt.max_mileage_km,
            cobalt.transmission, cobalt.budget_uzs) == \
        (2019, 2022, 80_000, "automatic", 120_000_000)
    rent = spec_by_id(specs, "rent-1-room").request
    assert (rent.rooms, rent.budget_uzs) == (1, 5_000_000)


# ------------------------------------------------------------------ dedupe

def test_dedupe_by_url_unique():
    a = cobalt_listing(url="https://www.olx.uz/d/a.html")
    b = cobalt_listing(url="https://www.olx.uz/d/a.html#photos")
    c = cobalt_listing(url="https://www.olx.uz/d/c.html")
    out = p100.dedupe_by_url([a, b, c, a])
    assert [l.url for l in out] == ["https://www.olx.uz/d/a.html",
                                    "https://www.olx.uz/d/c.html"]


def test_collect_listings_dedupes_across_queries():
    specs = p100.build_requests()[:2]
    shared = cobalt_listing(url="https://www.olx.uz/d/shared.html")

    def fake_search(query, limit=50):
        return [shared, cobalt_listing(url=f"https://www.olx.uz/d/{query}.html")]

    selected = p100.collect_listings(specs, target=100, search_fn=fake_search,
                                     sleep_fn=lambda s: None, log=lambda *a: None)
    urls = [l.url for _s, l in selected]
    assert len(urls) == len(set(urls)), "selected listings must be URL-unique"
    assert urls.count("https://www.olx.uz/d/shared.html") == 1


def test_collect_listings_ranks_real_items_above_parts():
    cobalt = spec_by_id(p100.build_requests(), "cobalt")
    parts = cobalt_listing(url="https://www.olx.uz/d/parts-first.html",
                           price=2_000_000, title="Amortizator Cobalt",
                           description="Amortizator Cobalt uchun, 2 mln")
    real = cobalt_listing(url="https://www.olx.uz/d/real-car.html")

    def fake_search(query, limit=50):
        return [parts, real] if query == "Cobalt" else []

    selected = p100.collect_listings([cobalt], target=1, search_fn=fake_search,
                                     sleep_fn=lambda s: None, log=lambda *a: None)
    assert [l.url for _s, l in selected] == ["https://www.olx.uz/d/real-car.html"]


def test_collect_listings_verdict_beats_cheap_wrong_car():
    cobalt = spec_by_id(p100.build_requests(), "cobalt")
    cheap_wrong = cobalt_listing(
        url="https://www.olx.uz/d/cheap-2016.html", price=80_000_000,
        title="Cobalt 2016 avtomat",
        description="Cobalt 2016 avtomat, probeg 40 ming km, 80 mln")
    right = cobalt_listing(url="https://www.olx.uz/d/right-2021.html")

    def fake_search(query, limit=50):
        return [cheap_wrong, right] if query == "Cobalt" else []

    selected = p100.collect_listings([cobalt], target=1, search_fn=fake_search,
                                     sleep_fn=lambda s: None, log=lambda *a: None)
    assert [l.url for _s, l in selected] == ["https://www.olx.uz/d/right-2021.html"]


# ------------------------------------------------------------------ verdicts

def test_verdict_matches_missing_fails():
    cobalt = spec_by_id(p100.build_requests(), "cobalt")

    item = p100.analyze_listing(cobalt, cobalt_listing(), contact_fn=fake_contact)
    assert item["verdict"] == "matches"
    assert item["missing_fields"] == []

    missing_listing = cobalt_listing(
        url="https://www.olx.uz/d/cobalt-missing.html", price=110_000_000,
        title="Cobalt 2021", description="Cobalt 2021, narxi 110 mln, Toshkent")
    item = p100.analyze_listing(cobalt, missing_listing, contact_fn=fake_contact)
    assert item["verdict"] == "missing"
    assert "mileage_km" in item["missing_fields"]
    assert "transmission" in item["missing_fields"]
    assert item["simulation"]["outcome"] == "unconfirmed"
    assert "Probegi qancha?" in item["first_message_uz"]

    calls = {"n": 0}

    def counting_contact(listing):
        calls["n"] += 1
        return fake_contact(listing)

    old_listing = cobalt_listing(
        url="https://www.olx.uz/d/cobalt-2015.html", price=70_000_000,
        title="Cobalt 2015", description="Cobalt 2015 mexanika, probeg 180 ming km, 70 mln")
    item = p100.analyze_listing(cobalt, old_listing, contact_fn=counting_contact)
    assert item["verdict"] == "fails"
    assert item["simulation"]["outcome"] == "filter_fail"
    assert calls["n"] == 0, "phones endpoint must not run for filter fails"

    parts_listing = cobalt_listing(
        url="https://www.olx.uz/d/cobalt-parts.html", price=2_000_000,
        title="Amortizator Cobalt", description="Amortizator Cobalt uchun, 2 mln")
    item = p100.analyze_listing(cobalt, parts_listing, contact_fn=fake_contact)
    assert item["verdict"] == "fails" and "parts" in item["failed_fields"]


# ------------------------------------------------------------------ privacy

def test_masked_phone_never_leaks_full_number():
    cobalt = spec_by_id(p100.build_requests(), "cobalt")
    item = p100.analyze_listing(cobalt, cobalt_listing(), contact_fn=fake_contact)
    assert item["phone_masked"] == FAKE_MASKED
    blob = json.dumps(item, ensure_ascii=False)
    assert FAKE_PHONE not in blob
    assert "900000001" not in blob
    assert item["telegram_resolve"] == "pending_session"


def test_phone_in_title_is_scrubbed():
    cobalt = spec_by_id(p100.build_requests(), "cobalt")
    listing = cobalt_listing(title="Cobalt 2021 avtomat tel +998 90 000 00 01")
    item = p100.analyze_listing(cobalt, listing, contact_fn=fake_contact)
    blob = json.dumps(item, ensure_ascii=False)
    assert "90 000 00 01" not in blob and "900000001" not in blob
    assert FAKE_MASKED in item["title"]


# ------------------------------------------------------------------ simulation

def test_simulation_outcome_math():
    cobalt = spec_by_id(p100.build_requests(), "cobalt")
    item = p100.analyze_listing(cobalt, cobalt_listing(), contact_fn=fake_contact)
    sim = item["simulation"]
    assert sim["label"] == "simulation"
    assert sim["outcome"] == "agreed"
    # ScriptedSeller floor 90% of 125 mln = 112.5 mln, inside the 120 mln budget.
    assert sim["agreed_price_uzs"] == 112_500_000
    assert sim["savings_uzs"] == 12_500_000
    assert sim["commission_uzs"] == 1_250_000  # 10% of savings
    assert item["opening_offer_uzs"] == 110_000_000  # 88% of ask, under budget
    assert item["max_offer_uzs"] == 120_000_000
    assert sim["transcript"] and sim["transcript"][0][0] == "bot"


def test_simulation_walk_away_when_floor_above_budget():
    cobalt = spec_by_id(p100.build_requests(), "cobalt")
    listing = cobalt_listing(url="https://www.olx.uz/d/cobalt-expensive.html",
                             price=200_000_000,
                             description="Cobalt 2021 avtomat, probeg 45 ming km, 200 mln")
    item = p100.analyze_listing(cobalt, listing, contact_fn=fake_contact)
    assert item["simulation"]["outcome"] == "walked_away"
    assert item["simulation"]["savings_uzs"] == 0
    assert item["simulation"]["commission_uzs"] == 0


# ------------------------------------------------------------------ priority

def test_priority_score_components_and_ordering():
    clean_match = p100.priority_score(12_500_000, "matches", FAKE_MASKED, [], 120_000_000)
    missing_no_phone = p100.priority_score(0, "missing", "", [], 120_000_000)
    damaged = p100.priority_score(12_500_000, "matches", FAKE_MASKED, ["display"], 120_000_000)
    fail = p100.priority_score(0, "fails", "", [], 120_000_000)
    assert clean_match > damaged > missing_no_phone > fail
    assert clean_match == round(12_500_000 / 120_000_000 * 50 + 30 + 10 + 10, 2)

    specs = p100.build_requests()
    cobalt = spec_by_id(specs, "cobalt")
    good = p100.analyze_listing(cobalt, cobalt_listing(), contact_fn=fake_contact)
    weak = p100.analyze_listing(
        cobalt,
        cobalt_listing(url="https://www.olx.uz/d/cobalt-weak.html", price=110_000_000,
                       title="Cobalt 2021",
                       description="Cobalt 2021, narxi 110 mln, Toshkent"),
        contact_fn=no_contact)
    outputs = p100.build_outputs([weak, good], specs=specs)
    ranked = outputs["pipeline"]["items"]
    assert ranked[0]["id"] == good["id"] and ranked[0]["priority_rank"] == 1
    assert ranked[1]["priority_rank"] == 2


# ------------------------------------------------------------------ queue

def test_queue_excludes_damage_no_phone_and_filter_fail():
    specs = p100.build_requests()
    cobalt = spec_by_id(specs, "cobalt")
    ip15 = spec_by_id(specs, "iphone-15-pro-max")

    good = p100.analyze_listing(cobalt, cobalt_listing(), contact_fn=fake_contact)
    damaged = p100.analyze_listing(
        ip15,
        Listing(source="olx", title="iPhone 15 Pro Max 256 GB ekrani almashtirilgan",
                url="https://www.olx.uz/d/ip15-damaged.html", price_uzs=5_800_000,
                description="iPhone 15 Pro Max 256 GB, ekrani almashtirilgan, batareya 90%",
                offer_id="fx-dmg").fill_prices(),
        contact_fn=fake_contact)
    assert damaged["damage_flags"] == ["display"]
    no_phone = p100.analyze_listing(
        cobalt,
        cobalt_listing(url="https://www.olx.uz/d/cobalt-nophone.html"),
        contact_fn=no_contact)
    failed = p100.analyze_listing(
        cobalt,
        cobalt_listing(url="https://www.olx.uz/d/cobalt-old.html", price=70_000_000,
                       title="Cobalt 2015",
                       description="Cobalt 2015 mexanika, probeg 180 ming km, 70 mln"),
        contact_fn=fake_contact)

    outputs = p100.build_outputs([good, damaged, no_phone, failed], specs=specs)
    queue = outputs["queue"]
    assert [q["listing_id"] for q in queue["items"]] == [good["id"]]
    assert queue["cap_today"] == 30 and queue["spacing_minutes"] == 10
    assert queue["quiet_hours"] == "23:00-08:00 +05"
    assert queue["items"][0]["status"] == "queued_pending_approval"
    assert queue["items"][0]["phone_masked"] == FAKE_MASKED
    assert "first 3 = earlier approval sheet rows, re-approve" in queue["first3_note"]
    totals = outputs["pipeline"]["totals"]
    assert totals["queue_ready"] == 1
    assert totals["deals"] + totals["walk_aways"] + totals["unconfirmed"] \
        + totals["filter_fails"] == totals["analyzed"] == 4


# ------------------------------------------------------------------ messages

def test_first_messages_are_personalized():
    specs = p100.build_requests()
    cobalt = spec_by_id(specs, "cobalt")
    item = p100.analyze_listing(
        cobalt,
        cobalt_listing(url="https://www.olx.uz/d/cobalt-msg.html", price=110_000_000,
                       title="Cobalt 2021", description="Cobalt 2021, narxi 110 mln",
                       location="Samarqand"),
        contact_fn=fake_contact)
    assert "Cobalt 2021" in item["first_message_uz"]
    assert "Samarqand" in item["first_message_uz"]  # concrete listing detail
    assert "Cobalt 2021" in item["first_message_ru"]

    matched = p100.analyze_listing(cobalt, cobalt_listing(), contact_fn=fake_contact)
    assert "sotilyaptimi" in matched["first_message_uz"]
    assert "45 ming km" in matched["first_message_uz"]  # chars detail


# ------------------------------------------------------------------ outputs

def test_report_contains_totals_and_honest_labels():
    outputs = p100.run_pipeline(target=50, search_fn=p100.fixture_search,
                                contact_fn=p100.fixture_contact,
                                sleep_fn=lambda s: None, log=lambda *a: None)
    report = outputs["report"]
    totals = outputs["pipeline"]["totals"]
    assert totals["analyzed"] >= 10
    assert "## Totals" in report
    assert str(totals["analyzed"]) in report
    assert "simulation" in report.lower()
    assert "No seller has been contacted yet" in report
    assert "## Top 10 by simulated savings" in report
    assert "Cobalt 2021 avtomat" in report  # top savings fixture
    assert "## Wake-up sequence" in report and "QR" in report
    assert "10 minutes" in report and "cap 30" in report
    assert FAKE_PHONE not in report and "900000001" not in report
    blob = json.dumps(outputs["pipeline"], ensure_ascii=False) + \
        json.dumps(outputs["queue"], ensure_ascii=False)
    assert "900000001" not in blob


def test_write_outputs_roundtrip_schema():
    outputs = p100.run_pipeline(target=50, search_fn=p100.fixture_search,
                                contact_fn=p100.fixture_contact,
                                sleep_fn=lambda s: None, log=lambda *a: None)
    with tempfile.TemporaryDirectory() as tmp:
        paths = p100.write_outputs(
            outputs,
            pipeline_path=os.path.join(tmp, "pipeline100.json"),
            queue_path=os.path.join(tmp, "outreach_queue.json"),
            report_path=os.path.join(tmp, "report.md"),
        )
        with open(paths["pipeline"], encoding="utf-8") as fh:
            pipeline = json.load(fh)
        with open(paths["queue"], encoding="utf-8") as fh:
            queue = json.load(fh)
        assert os.path.getsize(paths["report"]) > 0
    assert set(pipeline) >= {"generated_at", "generated_label", "totals",
                             "requests", "items"}
    assert pipeline["generated_at"].endswith("+05:00")
    item = pipeline["items"][0]
    for key in ("id", "request_id", "request_label", "title", "url", "source",
                "location", "posted_at", "price_uzs", "price_usd", "chars_line",
                "characteristics", "condition_notes", "damage_flags", "verdict",
                "missing_fields", "phone_masked", "telegram_resolve",
                "first_message_uz", "first_message_ru", "opening_offer_uzs",
                "max_offer_uzs", "simulation", "priority_score", "priority_rank"):
        assert key in item, key
    assert set(item["simulation"]) >= {"label", "outcome", "agreed_price_uzs",
                                       "savings_uzs", "commission_uzs", "transcript"}
    assert set(queue) >= {"generated_at", "rules", "cap_today", "spacing_minutes",
                          "quiet_hours", "starts", "items"}
    urls = [i["url"] for i in pipeline["items"]]
    assert len(urls) == len(set(urls))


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
        except Exception as exc:
            failed += 1
            print(f"FAIL {name}: {type(exc).__name__}: {exc}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
