"""Sellable packaging: pricing, trust, FAQ, onboarding, waitlist.

Run directly: python3 tests/test_sellable.py
"""

import json
import os
import sys
import tempfile
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import agent_run
import stats
import web
from i18n import STRINGS


def _tmp_data():
    tmp = tempfile.mkdtemp(prefix="savdo-waitlist-")
    os.environ["SAVDO_DATA_DIR"] = tmp
    return tmp


def test_pricing_section_math_and_honesty():
    home = web.render_home_html("en")
    # Lead-gen pivot: buyers pay 0; examples keep full savings.
    for needle in ("id='pricing'", "Free for buyers. 0 so",
                   "125 000 000", "112 000 000", "13 000 000",
                   "$540", "$495", "$45",
                   "calc-ask", "calc-agreed", "calc-saved", "calc-fee", "calc-keep", "calc-uzs",
                   "no payment step",
                   "never asks for your card details",
                   "contact and the listing link are open",
                   "For partners: how Savdo earns",
                   "Savdo never pays the seller"):
        assert needle in home, needle
    # no fake real-payment claim
    assert "Pay now with your card" not in home


def test_trust_section_covers_guardrails():
    home = web.render_home_html("en")
    for needle in ("id='trust'", "Your max is a hard limit",
                   "Flagged listings are excluded", "iCloud bypass",
                   "Partner offers are labeled", "never change which option Savdo calls best", "We never sell contacts",
                   "Simulations are labeled", "Live transcripts are labeled live",
                   "Anti-spam limits", "One chat per public listing",
                   "Seller opt-out is honored", "stop",
                   "Your data stays yours", "Money safety",
                   "Are you a seller?"):
        assert needle in home, needle


def test_faq_covers_sellable_questions_all_languages():
    home = web.render_home_html("en")
    for needle in ("How does it work, step by step?",
                   "What if the seller refuses or says no?",
                   "What if my budget is too small?",
                   "How does Savdo earn?",
                   "Which languages and marketplaces?",
                   "I am a seller. Why did Savdo write to me",
                   "Birbir currently blocks automated access"):
        assert needle in home, needle
    for lang in ("en", "uz", "ru"):
        s = STRINGS[lang]
        for i in range(1, 11):
            assert s[f"faq{i}_q"] and len(s[f"faq{i}_a"]) > 40, (lang, i)
        for key in ("price_title", "price_unlock", "trust1_t", "trust8_d",
                    "start1_t", "start3_t", "result_best", "wl_invalid"):
            assert s[key], (lang, key)


def test_onboarding_three_steps_and_presets():
    home = web.render_home_html("en")
    for needle in ("Start in under 60 seconds", "id='ostep-1'", "id='ostep-2'", "id='ostep-3'",
                   "id='obar-fill'", "id='onboard-count'",
                   "id='agent-must'", "name='must_haves'",
                   "256GB, battery 85%+, never opened",
                   "Cobalt · 120 mln", "Rent · 2 rooms · $400/mo",
                   "automatic, under 80 ming km, no paint",
                   "How to read your result", "Best option", "No deal",
                   "updateOnboarding", "must_haves:mustEl"):
        assert needle in home, needle


def test_must_haves_parse_into_request():
    req = agent_run.build_request({
        "q": "iPhone 15 Pro Max", "budget_usd": "500", "category": "phone",
        "must_haves": "256GB, battery 85%+, never opened",
    })
    assert req.storage_gb == 256 and req.battery_min_pct == 85 and req.repair == "never_opened"
    req = agent_run.build_request({
        "q": "Cobalt", "budget_usd": "9400", "category": "car",
        "must_haves": "automatic, under 80 ming km, no paint, 2019-2022",
    })
    assert req.transmission == "automatic" and req.max_mileage_km == 80000
    assert req.paint == "no_paint" and req.year_min == 2019 and req.year_max == 2022
    req = agent_run.build_request({
        "q": "flat", "budget_usd": "400", "category": "rent", "must_haves": "3 rooms",
    })
    assert req.rooms == 3
    # explicit fields win over must-haves
    req = agent_run.build_request({
        "q": "iPhone 13", "budget_usd": "300", "category": "phone",
        "storage_gb": "128", "must_haves": "256GB",
    })
    assert req.storage_gb == 128


def test_waitlist_validation_kinds():
    assert stats.validate_contact("User@Example.COM") == ("email", "user@example.com")
    assert stats.validate_contact("@Savdo_User") == ("telegram", "@savdo_user")
    assert stats.validate_contact("https://t.me/Savdo_User") == ("telegram", "@savdo_user")
    assert stats.validate_contact("+998 90 123-45-67") == ("phone", "+998901234567")
    for bad in ("", "not a contact!", "a@b", "@ab", "123", "hello world"):
        try:
            stats.validate_contact(bad)
        except ValueError:
            continue
        raise AssertionError(f"accepted bad contact: {bad!r}")


def test_waitlist_persists_jsonl_dedupes_and_counts():
    tmp = _tmp_data()
    r1 = stats.add_waitlist_entry("@First_User", "First", "Cobalt", "car")
    assert r1["added"] and r1["stored"] == 1 and r1["kind"] == "telegram"
    r2 = stats.add_waitlist_entry("first_user", "", "", "")
    assert not r2["added"] and r2["duplicate"] and r2["stored"] == 1
    r3 = stats.add_waitlist_entry("buyer@example.com", "", "iPhone 15 Pro", "phone")
    assert r3["added"] and r3["stored"] == 2
    lines = [json.loads(x) for x in open(os.path.join(tmp, "waitlist.jsonl"), encoding="utf-8")]
    assert len(lines) == 2
    assert lines[0]["contact"] == "@first_user" and lines[0]["want"] == "Cobalt"
    assert lines[0]["category"] == "car" and lines[0]["at"]
    status = stats.waitlist_status()
    assert status["stored"] == 2 and status["storage"] == "waitlist.jsonl"
    assert "buyer@example.com" not in json.dumps(status)  # count is public, contacts are not
    assert stats.counters()["waitlist"] == 2
    total, added = stats.add_waitlist("+998901234567")
    assert added and total == 3


def test_waitlist_api_endpoints():
    _tmp_data()
    server = web.make_server(0)
    port = server.server_address[1]
    import threading
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        def call(method, path, body=None, ctype="application/json"):
            data = body.encode() if isinstance(body, str) else body
            req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, method=method)
            if data is not None:
                req.add_header("Content-Type", ctype)
            try:
                with urllib.request.urlopen(req, timeout=10) as resp:
                    return resp.status, resp.read().decode()
            except urllib.error.HTTPError as e:
                return e.code, e.read().decode()

        status, body = call("POST", "/api/waitlist",
                            json.dumps({"contact": "@api_user", "want": "Cobalt", "category": "car"}))
        assert status == 200, body
        payload = json.loads(body)
        assert payload["added"] and payload["stored"] == 1 and payload["waitlist_total"] == 1

        status, body = call("POST", "/api/waitlist", json.dumps({"contact": "@api_user"}))
        assert status == 200 and json.loads(body)["duplicate"]

        status, body = call("POST", "/api/waitlist", json.dumps({"contact": "junk!!"}))
        assert status == 400 and "error" in json.loads(body)

        status, body = call("POST", "/waitlist", "contact=form%40example.com&want=iPhone",
                            "application/x-www-form-urlencoded")
        assert status in (200, 303), body

        status, body = call("GET", "/api/waitlist")
        payload = json.loads(body)
        assert status == 200 and payload["stored"] == 2 and "api_user" not in body
    finally:
        server.shutdown()


def test_home_waitlist_form_and_honest_storage_note():
    _tmp_data()
    home = web.render_home_html("en")
    for needle in ("id='waitlist-form'", "name='want'", "name='category'",
                   "id='waitlist-msg'", "id='waitlist-count'",
                   "We message you only about early access",
                   "waitlist.jsonl"):
        assert needle in home, needle
    invalid = web.render_home_html("en", joined="invalid")
    assert "did not validate" in invalid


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
