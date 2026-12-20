"""Round 5 watcher hardening: per-channel priming, alert dedupe,
demo-request detection, phone masking, status honesty, read-only."""

from __future__ import annotations

import os
import re

from search.watcher import (
    ChannelWatcher,
    FixtureFeed,
    demo_watch_requests,
    mask_phones,
    watcher_status,
)

PHONE_RE = re.compile(r"\+?998[\s\-]?\(?\d{2}\)?[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2}")


def _watcher(feed):
    labeled = demo_watch_requests()
    return ChannelWatcher(
        channels=[feed.channel],
        requests=[r for _label, r in labeled],
        labels=[label for label, _r in labeled],
        fetcher=feed.fetch,
    )


def test_demo_watch_requests_cover_the_four_demo_queries():
    labeled = demo_watch_requests()
    assert [label for label, _r in labeled] == [
        "iphone15", "cobalt", "iphone17", "rent"]
    by_label = dict(labeled)
    assert by_label["iphone15"].category == "phone"
    assert by_label["iphone15"].storage_gb == 256
    assert by_label["cobalt"].category == "car"
    assert by_label["cobalt"].model == "Cobalt"
    assert by_label["iphone17"].model == "iPhone 17 Pro Max"
    assert by_label["rent"].category == "rent"
    assert by_label["rent"].rooms == 2
    for _label, request in labeled:
        assert request.budget_uzs and request.budget_uzs > 0


def test_first_poll_primes_and_new_posts_alert_per_request():
    feed = FixtureFeed()
    watcher = _watcher(feed)
    assert watcher.poll_once() == []  # prime: history is not news

    feed.post("iPhone 15 Pro Max 256 GB sotiladi, batareya 92%, "
              "ochilmagan. Narxi 6,2 mln. Toshkent. @seller_a")
    feed.post("Cobalt 2021 avtomat benzin, probeg 45 ming km, "
              "kraska yo'q. Narxi 118 mln. Toshkent. @seller_b")
    feed.post("iPhone 17 Pro Max 256 GB, yangi. Narxi 11,5 mln. @seller_c")
    feed.post("2 xonali kvartira arenda Toshkent, Mirzo Ulugbek, "
              "mebel bor. 5 mln/oy. @seller_d")
    events = watcher.poll_once()
    by_label = {ev.request_label for ev in events}
    assert by_label == {"iphone15", "cobalt", "iphone17", "rent"}
    for ev in events:
        assert ev.detected_at  # ISO timestamp recorded
        assert ev.posted_at
        assert ev.detected_in_s >= 0
    assert watcher.alert_count == 4
    assert len(watcher.alerts) == 4


def test_same_listing_never_alerts_twice_across_polls():
    feed = FixtureFeed()
    watcher = _watcher(feed)
    watcher.poll_once()
    feed.post("iPhone 15 Pro Max 256 GB, batareya 90%. "
              "Narxi 6,3 mln. @seller_a")
    first = watcher.poll_once()
    assert len(first) == 1
    for _ in range(3):
        assert watcher.poll_once() == []
    assert watcher.alert_count == 1
    keys = [(a["post_url"], a["request_label"]) for a in watcher.alerts]
    assert len(keys) == len(set(keys)) == 1


def test_failed_first_fetch_primes_on_recovery_not_alerts_history():
    feed = FixtureFeed()
    feed.post("iPhone 15 Pro Max 256 GB, batareya 91%. "
              "Narxi 6,1 mln. @seller_old")
    state = {"fail": True}

    def flaky(_url):
        if state["fail"]:
            raise ConnectionError("simulated fetch failure")
        return feed.fetch(_url)

    labeled = demo_watch_requests()
    watcher = ChannelWatcher(
        channels=[feed.channel],
        requests=[r for _label, r in labeled],
        labels=[label for label, _r in labeled],
        fetcher=flaky,
    )
    assert watcher.poll_once() == []
    health = watcher.channel_health[feed.channel]
    assert health["polls_failed"] == 1
    assert health["primed"] is False
    assert "ConnectionError" in health["last_error"]

    state["fail"] = False
    # Recovery poll primes: the pre-existing post is history.
    assert watcher.poll_once() == []
    health = watcher.channel_health[feed.channel]
    assert health["primed"] is True
    assert health["last_error"] is None
    assert health["last_ok_at"]

    feed.post("iPhone 15 Pro Max 256 GB, batareya 95%. "
              "Narxi 6,4 mln. @seller_new")
    events = watcher.poll_once()
    assert len(events) == 1
    assert events[0].request_label == "iphone15"


def test_non_matching_and_filter_failing_posts_do_not_alert():
    feed = FixtureFeed()
    watcher = _watcher(feed)
    watcher.poll_once()
    feed.post("Samsung Galaxy S24 sotiladi. Narxi 5 mln. @seller_s")
    feed.post("Nexia 2020 avtomat, probeg 90 ming km. Narxi 80 mln. @seller_n")
    assert watcher.poll_once() == []
    assert watcher.alert_count == 0


def test_alert_titles_mask_full_phone_numbers():
    feed = FixtureFeed()
    watcher = _watcher(feed)
    watcher.poll_once()
    feed.post("iPhone 15 Pro Max 256 GB, batareya 93%. "
              "Narxi 6,2 mln. Tel +998 90 123 45 67 @seller_p")
    events = watcher.poll_once()
    assert len(events) == 1
    title = watcher.alerts[0]["title"]
    assert not PHONE_RE.search(title)
    assert mask_phones("call +998 90 123 45 67 now") == \
        "call +998 ** *** ** 67 now"
    # Prices stay readable.
    assert mask_phones("Narxi 6 300 000 so'm") == "Narxi 6 300 000 so'm"


def test_watcher_status_shape_and_stale_flag():
    import search.watcher as watcher_mod

    saved = dict(watcher_mod._STATUS)
    try:
        watcher_mod._STATUS.update({
            "running": True, "interval_s": 60, "polls": 3,
            "last_poll_at": "2026-12-20T00:00:00+00:00",
            "alerts": [], "alert_count": 0, "channel_health": {},
            "channels": ["telefonlar"], "requests": ["iphone15"],
        })
        st = watcher_status()
        assert st["mode"].startswith("read-only")
        assert st["stale"] is True  # last poll is far in the past
        assert st["last_poll_age_s"] > 180
        from datetime import datetime, timezone

        watcher_mod._STATUS["last_poll_at"] = datetime.now(
            timezone.utc).isoformat(timespec="seconds")
        st = watcher_status()
        assert st["stale"] is False
        assert st["last_poll_age_s"] < 60
    finally:
        watcher_mod._STATUS.clear()
        watcher_mod._STATUS.update(saved)


def test_watcher_source_is_read_only():
    path = os.path.join(os.path.dirname(__file__), "..", "search", "watcher.py")
    src = open(path, encoding="utf-8").read()
    for forbidden in ("send_message", "sendMessage", "api.telegram.org",
                      "telethon", "method=\"POST\"", "method='POST'"):
        assert forbidden not in src, forbidden
    # The only network call is a GET of the public preview page.
    assert "https://t.me/s/" in src
    assert "urlopen" in src


def test_watch_page_renders_alerts_section():
    import pages
    import web

    html_out = pages.render_watch(web._page, web._header)
    assert "Monitoring status" in html_out
    assert "New matching posts" in html_out
    assert not PHONE_RE.search(html_out) or "1234567" in html_out
