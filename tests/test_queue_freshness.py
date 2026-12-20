"""Queue freshness refresh tests. Run: python3 tests/test_queue_freshness.py

Fully offline: the OLX detail and phones fetchers are faked.
No real seller is contacted and no full phone is printed.
"""

import json
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import refresh_queue_freshness as fresh

TASHKENT = timezone(timedelta(hours=5))
WHEN = datetime(2026, 12, 20, 9, 45, tzinfo=TASHKENT)
FAKE_PHONE = "+998900000001"  # fixture number, not a real subscriber


def _offer(oid, title, price_value, currency, status="active",
           mileage_label=None, description=""):
    params = [{"key": "price", "value": {
        "value": price_value, "currency": currency,
        "label": str(price_value), "previous_value": None}}]
    if mileage_label:
        params.append({"key": "motor_mileage",
                       "value": {"label": mileage_label}})
    return {
        "id": int(oid), "title": title,
        "url": f"https://www.olx.uz/d/test-{oid}.html",
        "status": status, "description": description,
        "location": {"city": {"name": "Ташкент"},
                     "district": {"name": "Чиланзарский район"}},
        "params": params, "contact": {"phone": True, "chat": True},
        "created_time": "2026-12-19T10:00:00+05:00",
    }


def _pipe_item(oid, title, price_uzs, price_usd, rank, score=50.0,
               mileage=None, verdict="matches"):
    return {
        "id": oid, "request_id": "cobalt",
        "request_label": "Chevrolet Cobalt 2019-2022 automatic",
        "supplementary": False, "title": title,
        "url": f"https://www.olx.uz/d/test-{oid}.html", "source": "olx",
        "location": "Ташкент, Чиланзарский район",
        "posted_at": "2026-12-19T10:00:00+05:00",
        "price_uzs": price_uzs, "price_usd": price_usd,
        "chars_line": "", "chars_line_en": "",
        "characteristics": {"year": 2021, "mileage_km": mileage,
                            "transmission": "automatic", "fuel": "petrol",
                            "paint_parts": None, "documents": None,
                            "storage_gb": None, "battery_pct": None,
                            "opened": None, "rooms": None,
                            "model_suffix": "", "model_seen": False},
        "condition_notes": [], "damage_flags": [], "verdict": verdict,
        "missing_fields": [], "failed_fields": [],
        "phone_masked": "+998 ** *** ** 01",
        "telegram_resolve": "pending_session",
        "first_message_uz": "old uz", "first_message_ru": "old ru",
        "opening_offer_uzs": 97_000_000, "max_offer_uzs": 120_000_000,
        "simulation": {"label": "simulation", "outcome": "agreed",
                       "agreed_price_uzs": 99_000_000,
                       "savings_uzs": 11_000_000,
                       "commission_uzs": 1_100_000, "transcript": []},
        "priority_score": score, "priority_rank": rank,
    }


def _queue_item(rank, pipe_item):
    return {
        "rank": rank, "listing_id": pipe_item["id"],
        "request_label": pipe_item["request_label"],
        "title": pipe_item["title"], "url": pipe_item["url"],
        "phone_masked": pipe_item["phone_masked"],
        "first_message_uz": "old uz", "first_message_ru": "old ru",
        "opening_offer_uzs": pipe_item["opening_offer_uzs"],
        "max_offer_uzs": pipe_item["max_offer_uzs"],
        "status": "queued_pending_approval",
    }


def _fixture():
    live = _pipe_item("10000001", "Cobalt 2021 avtomat", 110_000_000,
                      9012.3, rank=1, mileage=45000)
    dead = _pipe_item("10000002", "Cobalt 2022 avtomat", 110_000_000,
                      9012.3, rank=2, mileage=40000)
    over_mileage = _pipe_item("10000003", "Cobalt 2022 yil, 108 000 yurgan",
                              110_000_000, 9012.3, rank=3, mileage=2022)
    replacement = _pipe_item("10000004", "Cobalt 2021 avtomat probeg 50 ming",
                             100_000_000, 8192.9, rank=4, mileage=50000)
    pipeline = {
        "generated_at": "2026-12-20T05:23:42+05:00",
        "generated_label": "test", "totals": {}, "requests": [],
        "items": [live, dead, over_mileage, replacement],
    }
    queue = {
        "generated_at": "2026-12-20T05:23:42+05:00", "rules": {},
        "cap_today": 3, "spacing_minutes": 10, "quiet_hours": "23:00-08:00 +05",
        "starts": "", "first3_note": "", "eligible_total": 4,
        "items": [_queue_item(1, live), _queue_item(2, dead),
                  _queue_item(3, over_mileage)],
    }
    offers = {
        "10000001": (200, _offer(
            "10000001", "Cobalt 2021 avtomat", 110_000_000, "UZS",
            mileage_label="45 000 км",
            description="Cobalt 2021 avtomat, probeg 45 ming km, benzin"), ""),
        "10000002": (410, _offer(
            "10000002", "Cobalt 2022 avtomat", 110_000_000, "UZS",
            status="removed_by_user"), "HTTP 410"),
        "10000003": (200, _offer(
            "10000003", "Cobalt 2022 yil, 108 000 yurgan", 110_000_000, "UZS",
            mileage_label="108 000 км",
            description="Cobalt 2022 avtomat, 108 000 yurgan, benzin"), ""),
        "10000004": (200, _offer(
            "10000004", "Cobalt 2021 avtomat probeg 50 ming", 100_000_000, "UZS",
            mileage_label="50 000 км",
            description="Cobalt 2021 avtomat, probeg 50 ming km, benzin"), ""),
    }

    def offer_fetcher(url):
        oid = url.rstrip("/").split("/")[-1]
        return offers[oid]

    def phones_fetcher(oid):
        return [FAKE_PHONE] if oid != "10000004" else ["+998910000002"]

    return pipeline, queue, offer_fetcher, phones_fetcher


def test_price_changed_uses_seller_currency():
    old = {"price_usd": 530.0, "price_uzs": 6_468_862}
    assert fresh.price_changed(old, 530, "UYE") is False
    assert fresh.price_changed(old, 540, "UYE") is True
    assert fresh.price_changed(old, 6_468_862, "UZS") is False
    assert fresh.price_changed(old, 6_500_000, "UZS") is True
    assert fresh.price_changed(old, None, "UYE") is None


def test_structured_mileage_parsing():
    assert fresh.structured_mileage_km(
        _offer("1", "x", 1, "UZS", mileage_label="132 000 км")) == 132000
    assert fresh.structured_mileage_km(
        _offer("1", "x", 1, "UZS", mileage_label="109 тыс. км")) == 109000
    # Seller shorthand: param "109 км" with text parse 109000 means 109k.
    assert fresh.structured_mileage_km(
        _offer("1", "x", 1, "UZS", mileage_label="109 км"),
        parsed_km=109000) == 109000
    # A genuinely near-new car: text parse agrees with the literal param.
    assert fresh.structured_mileage_km(
        _offer("1", "x", 1, "UZS", mileage_label="500 км"),
        parsed_km=500) == 500
    assert fresh.structured_mileage_km(_offer("1", "x", 1, "UZS")) is None


def test_deal_possible_floor_rule():
    assert fresh.deal_possible(110_000_000, 120_000_000) is True
    assert fresh.deal_possible(140_000_000, 120_000_000) is False
    assert fresh.deal_possible(None, 120_000_000) is False


def test_refresh_drops_dead_and_over_mileage_promotes_replacement():
    pipeline, queue, offer_fetcher, phones_fetcher = _fixture()
    pipeline, queue, report = fresh.run_refresh(
        pipeline, queue, when=WHEN, offer_fetcher=offer_fetcher,
        phones_fetcher=phones_fetcher, search_fn=lambda q, limit=20: [],
        sleep_fn=lambda s: None, delay_s=0, log=lambda *a: None)
    counts = report["counts"]
    assert counts["checked"] == 3 and counts["dead"] == 1
    assert counts["dropped"] == 2 and counts["replaced"] == 1
    ids = [i["listing_id"] for i in queue["items"]]
    assert ids == ["10000001", "10000004"], ids
    assert [i["rank"] for i in queue["items"]] == [1, 2]
    promoted = queue["items"][1]
    assert promoted["freshness"]["action"] == "promoted_replacement"
    assert promoted["status"] == "queued_pending_approval"
    assert promoted["opening_offer_uzs"] == 88_000_000
    assert promoted["hard_max_uzs"] == 120_000_000
    assert promoted["first_message_humanized"]
    blob = json.dumps(queue, ensure_ascii=False)
    assert FAKE_PHONE not in blob and "900000001" not in blob
    by_id = {i["id"]: i for i in pipeline["items"]}
    assert by_id["10000002"]["freshness"]["action"] == "dropped_dead"
    assert by_id["10000003"]["freshness"]["action"] == "dropped_ineligible"
    assert any("mileage" in n for n in by_id["10000003"]["freshness"]["notes"])


def test_refresh_keeps_unverified_listing():
    pipeline, queue, _offers, phones_fetcher = _fixture()
    queue["cap_today"] = 3
    queue["items"] = queue["items"][:1]

    def failing_fetcher(url):
        return None, None, "TimeoutError: slow"

    pipeline, queue, report = fresh.run_refresh(
        pipeline, queue, when=WHEN, offer_fetcher=failing_fetcher,
        phones_fetcher=phones_fetcher, search_fn=lambda q, limit=50: [],
        sleep_fn=lambda s: None, delay_s=0, log=lambda *a: None)
    assert report["counts"]["unverified"] >= 1
    assert report["counts"]["dropped"] == 0
    assert [i["listing_id"] for i in queue["items"]] == ["10000001"]


def test_log_is_masked_and_complete():
    pipeline, queue, offer_fetcher, phones_fetcher = _fixture()
    pipeline, queue, report = fresh.run_refresh(
        pipeline, queue, when=WHEN, offer_fetcher=offer_fetcher,
        phones_fetcher=phones_fetcher, search_fn=lambda q, limit=20: [],
        sleep_fn=lambda s: None, delay_s=0, log=lambda *a: None)
    text = fresh.build_log(pipeline, queue, report)
    assert "removed_by_user" in text
    assert "dropped_ineligible" in text
    assert FAKE_PHONE not in text and "900000001" not in text
    assert "—" not in text


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items())
             if name.startswith("test_")]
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
