"""Outreach readiness tests. Run: python3 tests/test_outreach_readiness.py

Validates the finalized 30-seller queue, the local-only phone file
rules, channel posts, and the demo pack. Fully offline: the OLX
phones fetcher is faked. No real seller is contacted, and no full
phone number is ever printed by these tests (fixture numbers only).
"""

import contextlib
import copy
import json
import os
import re
import stat
import subprocess
import sys
from datetime import datetime, timedelta, timezone

REPO_ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, REPO_ROOT)
sys.path.insert(0, os.path.join(REPO_ROOT, "scripts"))

import finalize_outreach_queue as fin  # noqa: E402
import pipeline100 as p100  # noqa: E402
import prepare_outreach_local as prep  # noqa: E402
from bot.phones import extract_phones_from_text, mask_phone  # noqa: E402

FAKE_PHONE = "+998900000001"       # fixture number, not a real subscriber
FAKE_PHONE_2 = "+998910000002"     # fixture number, not a real subscriber
TASHKENT = timezone(timedelta(hours=5))
MASKED_RE = re.compile(r"^\+998 \*\* \*\*\* \*\* \d{2}$")
INTL_PHONE_RES = (
    re.compile(r"\+998[\s\-()]*\d{2}[\s\-()]*\d{3}[\s\-()]*\d{2}[\s\-()]*\d{2}\b"),
    re.compile(r"\b998\d{9}\b"),
    re.compile(r"\+998\d{9}\b"),
)


def _read(rel_path: str) -> str:
    with open(os.path.join(REPO_ROOT, rel_path), encoding="utf-8") as fh:
        return fh.read()


def _load(rel_path: str) -> dict:
    return json.loads(_read(rel_path))


def _strings(value, path=""):
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for key, sub in value.items():
            yield from _strings(sub, f"{path}/{key}")
    elif isinstance(value, list):
        for idx, sub in enumerate(value):
            yield from _strings(sub, f"{path}[{idx}]")


def _assert_no_phone_leak_json(rel_path: str) -> None:
    raw = _read(rel_path)
    for pattern in INTL_PHONE_RES:
        assert not pattern.search(raw), f"full phone pattern leaked in {rel_path}"
    data = json.loads(raw)
    for path, text in _strings(data):
        found = extract_phones_from_text(text)
        assert not found, f"phone-shaped string leaked in {rel_path} at {path}"


def _assert_no_phone_leak_text(rel_path: str) -> None:
    raw = _read(rel_path)
    for pattern in INTL_PHONE_RES:
        assert not pattern.search(raw), f"full phone pattern leaked in {rel_path}"
    assert not extract_phones_from_text(raw), \
        f"phone-shaped text leaked in {rel_path}"


# ------------------------------------------------------------------ queue

def test_queue_has_30_complete_items():
    queue = _load("data/outreach_queue.json")
    items = queue["items"]
    assert len(items) == 30
    assert [i["rank"] for i in items] == list(range(1, 31))
    assert len({i["listing_id"] for i in items}) == 30
    assert len({i["url"] for i in items}) == 30
    for item in items:
        assert item["url"].startswith("https://www.olx.uz/"), item["rank"]
        assert item["title"], item["rank"]
        assert isinstance(item["price_uzs"], int) and item["price_uzs"] > 0, item["rank"]
        assert MASKED_RE.match(item["phone_masked"]), item["rank"]
        assert item["opening_offer_uzs"] > 0, item["rank"]
        assert item["hard_max_uzs"] == item["max_offer_uzs"], item["rank"]
        assert item["opening_offer_uzs"] <= item["hard_max_uzs"], item["rank"]
        assert item["opening_offer_uzs"] < item["price_uzs"], item["rank"]
        assert item["language"] in ("uz", "ru", "en"), item["rank"]
        assert item["clarification_questions"], item["rank"]
        assert all(q.endswith("?") for q in item["clarification_questions"]), item["rank"]
        assert item["clarification_questions_by_lang"]["uz"], item["rank"]
        assert item["clarification_questions_by_lang"]["ru"], item["rank"]
        assert isinstance(item["missing_characteristics"], list), item["rank"]
        assert item["status"] == "queued_pending_approval", item["rank"]
        assert item["first_message_uz"] and item["first_message_ru"], item["rank"]


def test_queue_safety_metadata():
    queue = _load("data/outreach_queue.json")
    assert queue["cap_today"] == 30
    assert queue["spacing_seconds"] == 600
    assert queue["spacing_minutes"] == 10
    assert queue["quiet_hours"] == "23:00-08:00 +05"
    for safety in [queue["safety"]] + [i["safety"] for i in queue["items"]]:
        assert safety["spacing_seconds"] == 600
        assert safety["cap_today"] == 30
        assert safety["quiet_hours"] == "23:00-08:00 +05"
        assert safety["one_conversation_per_seller"] is True
        assert safety["stop_on_telegram_limit_warning"] is True
        assert safety["honor_opt_out"] is True
        assert safety["never_offer_above_hard_max"] is True
        assert safety["approval_required"] is True


def test_queue_matches_pipeline_prices():
    queue = _load("data/outreach_queue.json")
    pipeline = _load("data/pipeline100.json")
    by_id = {str(i["id"]): i for i in pipeline["items"]}
    assert pipeline["totals"]["analyzed"] == 100
    assert pipeline["totals"]["deals"] == 79
    assert pipeline["totals"]["total_savings_usd"] == 41431.06
    for item in queue["items"]:
        pipe_item = by_id[str(item["listing_id"])]
        assert item["price_uzs"] == pipe_item["price_uzs"], item["rank"]
        assert item["phone_masked"] == pipe_item["phone_masked"], item["rank"]
        assert item["url"] == pipe_item["url"], item["rank"]
        assert pipe_item["simulation"]["label"] == "simulation", item["rank"]


def test_no_full_phone_leaks_anywhere_public():
    _assert_no_phone_leak_json("data/outreach_queue.json")
    _assert_no_phone_leak_json("data/pipeline100.json")
    _assert_no_phone_leak_text("data/channel_posts.md")
    _assert_no_phone_leak_text("docs/DEMO-SCRIPT-DEC20.md")


# ------------------------------------------------------------------ phones file rules

def test_local_phone_file_gitignored_and_untracked():
    proc = subprocess.run(
        ["git", "-C", REPO_ROOT, "check-ignore", "-q",
         "data/outreach_phones.local.json"], capture_output=True)
    assert proc.returncode == 0, "local phone file must be gitignored"
    tracked = subprocess.run(
        ["git", "-C", REPO_ROOT, "ls-files", "--error-unmatch",
         "data/outreach_phones.local.json"], capture_output=True)
    assert tracked.returncode != 0, "local phone file must not be tracked"
    for session_file in ("savdo.session", "x.session-journal"):
        proc = subprocess.run(
            ["git", "-C", REPO_ROOT, "check-ignore", "-q", session_file],
            capture_output=True)
        assert proc.returncode == 0, f"{session_file} must be gitignored"


def test_local_phone_file_contents_when_present():
    path = os.path.join(REPO_ROOT, "data", "outreach_phones.local.json")
    if not os.path.exists(path):
        return  # fresh clone: gitignore rules above still hold
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    payload = _load("data/outreach_phones.local.json")
    queue = _load("data/outreach_queue.json")
    queue_masked = {i["rank"]: i["phone_masked"] for i in queue["items"]}
    counts = payload["counts"]
    assert counts["total"] == 30
    assert counts["found"] + counts["missing_phone"] == 30
    assert len(payload["items"]) == 30
    for record in payload["items"]:
        assert record["queue_id"] == record["rank"]
        assert record["listing_url"].startswith("https://www.olx.uz/")
        assert record["queue_phone_masked"] == queue_masked[record["rank"]]
        if record["status"] == "found":
            # Generic messages only: a failure must never print a number.
            assert mask_phone(record["phone"]) == record["phone_masked"], \
                "masked form does not match stored phone"
            assert record["masked_match"] == \
                (record["phone_masked"] == record["queue_phone_masked"])
        else:
            assert record["status"] == "missing_phone"
            assert record["phone"] == "" and record["phones"] == []


def test_prepare_builds_records_with_fake_fetcher():
    queue = {"items": [
        {"rank": 1, "listing_id": "11111111", "url": "https://www.olx.uz/a",
         "title": "A", "phone_masked": mask_phone(FAKE_PHONE)},
        {"rank": 2, "listing_id": "22222222", "url": "https://www.olx.uz/b",
         "title": "B", "phone_masked": mask_phone(FAKE_PHONE_2)},
        {"rank": 3, "listing_id": "33333333", "url": "https://www.olx.uz/c",
         "title": "C", "phone_masked": mask_phone(FAKE_PHONE)},
    ]}
    pipeline = {"items": [{"id": "11111111"}, {"id": "22222222"}, {"id": "33333333"}]}

    def fake_fetch(offer_id):
        if offer_id == "11111111":
            return [FAKE_PHONE_2, FAKE_PHONE]  # primary must match the queue mask
        if offer_id == "22222222":
            return []
        raise RuntimeError("boom")

    payload = prep.build_local_phones(
        queue, pipeline, phones_fetcher=fake_fetch,
        sleep_fn=lambda s: None, delay_s=0,
        when=datetime(2026, 12, 20, 6, 0, tzinfo=TASHKENT))
    assert payload["counts"] == {"total": 3, "found": 1, "missing_phone": 2,
                                 "masked_match": 1, "masked_mismatch": 0,
                                 "pipeline_missing": 0}
    first = payload["items"][0]
    assert first["status"] == "found" and first["masked_match"] is True
    assert first["phone"] == FAKE_PHONE
    assert payload["items"][1]["status"] == "missing_phone"
    assert payload["items"][2]["status"] == "missing_phone"
    assert FAKE_PHONE not in json.dumps(payload["counts"])


def test_prepare_refuses_non_local_output():
    try:
        prep.write_local_phones({"items": []}, "/tmp/phones.json")
    except SystemExit:
        pass
    else:
        raise AssertionError("write to a non-local path must be refused")
    out_path = os.path.join(REPO_ROOT, "data", "test_phones.local.json")
    try:
        prep.write_local_phones({"items": [], "counts": {}}, out_path)
        assert stat.S_IMODE(os.stat(out_path).st_mode) == 0o600
    finally:
        if os.path.exists(out_path):
            os.remove(out_path)


# ------------------------------------------------------------------ finalize

def _fake_pipeline_item():
    return {
        "id": "44444444", "request_id": "cobalt",
        "request_label": "Chevrolet Cobalt 2019-2022 automatic",
        "title": "Кобальт 2021 автомат", "url": "https://www.olx.uz/d/x.html",
        "location": "Ташкент", "price_uzs": 110_000_000, "price_usd": 8593.75,
        "verdict": "matches", "missing_fields": [],
        "characteristics": {"year": 2021, "mileage_km": 2021,
                            "transmission": "automatic", "fuel": "petrol",
                            "paint_parts": None, "documents": None,
                            "storage_gb": None, "battery_pct": None,
                            "opened": None, "rooms": None,
                            "model_suffix": "", "model_seen": False},
        "phone_masked": mask_phone(FAKE_PHONE),
        "first_message_uz": "pipeline uz", "first_message_ru": "pipeline ru",
        "opening_offer_uzs": 99_000_000, "max_offer_uzs": 120_000_000,
    }


def test_finalize_preserves_humanized_fields():
    pipe_item = _fake_pipeline_item()
    queue = {"items": [{
        "rank": 1, "listing_id": "44444444", "title": pipe_item["title"],
        "url": pipe_item["url"], "phone_masked": pipe_item["phone_masked"],
        "first_message_uz": "HUMANIZED UZ TEXT",
        "first_message_ru": "pipeline ru",
        "first_message_humanized_uz": "slang version",
        "opening_offer_uzs": 99_000_000, "max_offer_uzs": 120_000_000,
        "status": "queued_pending_approval",
    }]}
    when = datetime(2026, 12, 20, 6, 0, tzinfo=TASHKENT)
    enriched = fin.enrich_queue(queue, {"items": [pipe_item]}, when=when)
    item = enriched["items"][0]
    assert item["first_message_uz"] == "HUMANIZED UZ TEXT"
    assert item["first_message_humanized_uz"] == "slang version"
    assert enriched["humanized_fields_present"] is True
    assert item["language"] == "ru"  # Cyrillic title
    assert item["price_uzs"] == 110_000_000
    assert item["hard_max_uzs"] == 120_000_000
    # mileage 2021 == year 2021 is a parse artifact, so mileage is asked.
    assert item["missing_characteristics"] == ["mileage_km", "paint", "documents"]
    assert item["clarification_questions"][0] == "Какой пробег?"
    again = fin.enrich_queue(enriched, {"items": [pipe_item]}, when=when)
    assert again["items"] == enriched["items"], "finalize must be idempotent"


def test_pipeline_build_outputs_enriches_queue():
    pipeline = _load("data/pipeline100.json")
    template = copy.deepcopy(pipeline["items"][0])
    template["id"] = "99999999"
    template["url"] = "https://www.olx.uz/d/test-enrich.html"
    outputs = p100.build_outputs(
        [template], specs=p100.build_requests(),
        when=datetime(2026, 12, 20, 6, 0, tzinfo=TASHKENT))
    queue = outputs["queue"]
    assert queue["spacing_seconds"] == 600
    assert len(queue["items"]) == 1
    item = queue["items"][0]
    assert item["price_uzs"] == template["price_uzs"]
    assert item["hard_max_uzs"] == item["max_offer_uzs"]
    assert item["clarification_questions"]
    assert item["safety"]["cap_today"] == 30


# ------------------------------------------------------------------ channel + demo pack

def test_channel_posts_ready_and_honest():
    text = _read("data/channel_posts.md")
    assert "—" not in text, "no em-dashes in channel posts"
    for marker in ("100", "79", "$41,431", "09:00", "18:00", "LIVE",
                   "23:00-08:00", "10 daqiqada", "t.me/savdo_ai_test"):
        assert marker in text, marker
    assert "SIMULYATSIYA" in text or "simulation" in text.lower()
    for template in ("Birinchi xabar ketdi", "Kelishdik", "kelishmadi",
                     "davom etishni xohlamadi"):
        assert template in text, template


def test_demo_script_complete():
    text = _read("docs/DEMO-SCRIPT-DEC20.md")
    assert "—" not in text, "no em-dashes in the demo script"
    for marker in ("18:00", "100", "79", "$41,431", "simulated",
                   "Free for buyers", "warm_cache.py", "/proof",
                   "demo-video.mp4", "reset on redeploy", "Telegram Web",
                   "Telethon", "do-not-contact", "t.me/savdo_ai_test",
                   "Probegi qancha, kraska bormi?"):
        assert marker in text, marker
    assert "never offers above" in text


def test_demo_video_file_facts():
    path = os.path.join(REPO_ROOT, "static", "demo-video.mp4")
    assert os.path.exists(path)
    assert os.path.getsize(path) > 1_000_000
    with open(path, "rb") as fh:
        header = fh.read(12)
    assert header[4:8] == b"ftyp", "demo video must be an MP4"


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items())
             if name.startswith("test_")]
    failed = 0
    for name, fn in tests:
        try:
            with contextlib.redirect_stdout(open(os.devnull, "w")):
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
