"""Round 4: real-estate roadmap, watcher status, sources, live slot."""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import stats
import web
from agent_run import _category_of, start_run
from i18n import get_strings
from search.watcher import watcher_status


def test_realestate_category_routing():
    assert _category_of("kvartira sotib olish Toshkent", {}) == "realestate"
    assert _category_of("купить квартиру в Ташкенте", {}) == "realestate"
    assert _category_of("", {"category": "realestate"}) == "realestate"
    # Rent intent still routes to rent.
    assert _category_of("2 xonali kvartira arenda", {}) == "rent"


def test_realestate_run_is_honest_roadmap():
    run = start_run({"q": "kvartira sotib olish", "category": "realestate",
                     "budget_usd": "60000", "lang": "en"}, sync=True)
    assert run["status"] == "done"
    result = run["result"]
    assert result["roadmap"] is True
    assert result["cards"] == []
    assert result["waitlist_url"] == "/realestate"
    assert result["funnel"]["seen"] == 0  # no fake search


def test_realestate_page_renders_all_langs():
    for lang in ("en", "uz", "ru"):
        s = get_strings(lang)
        page = web.render_realestate_html(lang)
        assert s["re_soon"] in page
        assert "name='re_district'" in page
        assert "name='re_must_elevator'" in page
        assert "value='realestate'" in page


def test_realestate_waitlist_details(tmp_path, monkeypatch):
    monkeypatch.setenv("SAVDO_DATA_DIR", str(tmp_path))
    result = stats.add_waitlist_entry(
        "@buyer_uz", "Buyer", "", "realestate",
        details={"city": "Tashkent", "district": "Mirzo Ulugbek",
                 "rooms": "3", "budget_usd": "70000",
                 "must_haves": ["elevator", "docs"], "junk": "drop me"})
    assert result["added"] is True
    entries = stats._waitlist_entries()
    assert entries[0]["category"] == "realestate"
    assert entries[0]["details"]["district"] == "Mirzo Ulugbek"
    assert "junk" not in entries[0]["details"]
    status = stats.waitlist_status()
    assert status["by_category"]["realestate"] == 1
    assert "@buyer_uz" not in json.dumps(status)  # contacts never public


def test_watcher_status_shape():
    st = watcher_status()
    assert st["mode"].startswith("read-only")
    assert "polls" in st and "new_posts_seen" in st


def test_live_transcripts_empty_state_is_honest(tmp_path, monkeypatch):
    monkeypatch.setenv("SAVDO_PROOF_LOG", str(tmp_path / "proof_log.jsonl"))
    import pages

    html_out = pages._live_transcripts_section(get_strings("en"))
    assert "Live negotiation transcripts" in html_out
    assert "empty on purpose" in html_out


def test_live_transcripts_render_live_only(tmp_path, monkeypatch):
    log = tmp_path / "proof_log.jsonl"
    live = {"dry_run": False, "outcome": "accepted",
            "listing": {"title": "iPhone 15 Pro Max"},
            "transcript": [{"role": "agent", "text": "Salom! 5 500 000 ga berasizmi? +998901234567"}]}
    dry = {"dry_run": True, "outcome": "accepted",
           "listing": {"title": "DRY SHOULD NOT SHOW"}, "transcript": []}
    log.write_text(json.dumps(live) + "\n" + json.dumps(dry) + "\n",
                   encoding="utf-8")
    monkeypatch.setenv("SAVDO_PROOF_LOG", str(log))
    import pages

    html_out = pages._live_transcripts_section(get_strings("en"))
    assert "LIVE" in html_out and "iPhone 15 Pro Max" in html_out
    assert "DRY SHOULD NOT SHOW" not in html_out
    assert "901234567" not in html_out  # phone masked


def test_russian_final_offer_not_duplicated():
    from engine.humanizer import humanize_message

    out = humanize_message("Давайте на 90 000 000 сойдёмся, это моя последняя цена. Больше не потяну.", "ru")
    assert out.count("не потяну") == 1
    assert "90 000 000" in out


def test_homepage_has_roadmap_and_sources():
    page = web.render_home_html("en")
    assert "/realestate" in page
    assert "Sources status" in page
    assert "value='realestate'" in page


def test_live_transcripts_render_event_records(tmp_path, monkeypatch):
    log = tmp_path / "proof_log.jsonl"
    rows = [
        {"event": "first_contact_sent", "rank": 1, "phone_masked": "+998 ** *** ** 00",
         "listing": "Iphone 15 pro max", "sent_at": "12:33:13",
         "message": "Salom! Hali sotilyaptimi?"},
        {"event": "seller_reply", "rank": 1, "phone_masked": "+998 ** *** ** 00",
         "at": "12:35", "text": "Da"},
        {"event": "channel_post", "channel": "savdo_ai_test", "posts": ["A"]},
    ]
    log.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    monkeypatch.setenv("SAVDO_PROOF_LOG", str(log))
    import pages

    html_out = pages._live_transcripts_section(get_strings("en"))
    assert "LIVE outreach: 1 sellers contacted" in html_out
    assert "1 replies" in html_out and "0 deals agreed" in html_out
    assert "Iphone 15 pro max" in html_out and "Da" in html_out
    assert "savdo_ai_test" not in html_out  # bookkeeping rows never render
