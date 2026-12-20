"""Channel watcher: new posts -> first contact (deck slides 2, 3, 7).

The watcher polls public Telegram channel previews (t.me/s/) for
configured channels, detects NEW posts, matches them against active
buyer requests, and triggers the clarify -> filter -> haggle flow.
Read-only: posting and seller chats run through the Telethon user
account when a session is connected; the watcher itself never posts
and never messages sellers. Its only network action is an HTTP GET
of a public preview page.

For the Sunday demo, `FixtureFeed` plays the teammate posting in a
test channel: `scripts/demo_live.py` and the /watch endpoint inject
a fixture post and show the bot reacting in seconds.

Round 5 hardening (Dec 20):
- Priming is per channel: a channel's existing posts are history
  until its first SUCCESSFUL fetch. A channel whose first fetch
  fails no longer alerts its whole history as news on recovery.
- Alerts are deduped by (post_url, request_label) in a dedicated
  set, independent of the seen-posts set, so the same listing can
  never alert twice for the same request.
- The production daemon watches the 4 demo requests (iPhone 15
  Pro Max $500, Cobalt 120 mln, iPhone 17 $500, 2-room rent) and
  exposes alerts, per-channel health, and a stale flag on
  /api/watcher/status and /watch. Alert titles are phone-masked:
  a seller post that carries a full number in its first line must
  never render that number on a public page.
"""

from __future__ import annotations

import os
import re
import time
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .characteristics import characteristics_of, classify
from .condition import extract_condition
from .normalize import Listing
from .requests import BuyerRequest
from .sources.telegram_channels import (
    _HEADERS,
    configured_channels,
    parse_channel_html,
    post_matches,
    post_to_listing,
)

MAX_ALERTS_KEPT = 50

_PHONE_RE = re.compile(
    r"\+?998[\s\-]?\(?\d{2}\)?[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2}"
    r"|\+?\d[\d\s\-]{8,}\d"
)


def mask_phones(text: str) -> str:
    """Mask phone-like digit runs in public-facing text.

    Keeps prices readable (short digit groups under 9 digits stay);
    long runs that look like phone numbers become +998 ** *** ** NN
    style masks with only the last two digits visible.
    """
    def _mask(match: re.Match) -> str:
        digits = re.sub(r"\D", "", match.group(0))
        if len(digits) < 9:
            return match.group(0)
        return f"+998 ** *** ** {digits[-2:]}"

    return _PHONE_RE.sub(_mask, text or "")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class WatchEvent:
    channel: str
    post_url: str
    listing: Listing
    request: BuyerRequest
    verdict_status: str
    detected_in_s: float = 0.0
    request_label: str = ""
    detected_at: str = ""
    posted_at: str = ""


@dataclass
class ChannelWatcher:
    channels: list = field(default_factory=list)
    requests: list = field(default_factory=list)   # active BuyerRequests
    labels: list = field(default_factory=list)     # parallel request labels
    fetcher: object = None                          # injectable for tests
    seen_urls: set = field(default_factory=set)
    alerts: list = field(default_factory=list)      # alert dicts, newest last
    alert_count: int = 0                            # alerts ever (not capped)
    channel_health: dict = field(default_factory=dict)
    _primed_channels: set = field(default_factory=set)
    _alerted: set = field(default_factory=set)      # (post_url, label) dedupe

    def __post_init__(self):
        if not self.channels:
            self.channels = configured_channels()
        if len(self.labels) < len(self.requests):
            self.labels = list(self.labels) + [
                self._default_label(r)
                for r in self.requests[len(self.labels):]
            ]

    @staticmethod
    def _default_label(request: BuyerRequest) -> str:
        name = (request.item_name or request.category or "request").strip()
        return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "request"

    def _fetch(self, channel: str) -> str:
        url = f"https://t.me/s/{channel}"
        if self.fetcher is not None:
            return self.fetcher(url)
        req = urllib.request.Request(url, headers=_HEADERS)
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.read().decode("utf-8", "replace")

    def _health(self, channel: str) -> dict:
        return self.channel_health.setdefault(channel, {
            "primed": False, "last_ok_at": None, "last_error": None,
            "polls_ok": 0, "polls_failed": 0,
        })

    def poll_once(self) -> list[WatchEvent]:
        """One poll cycle. Each channel primes on its first successful
        fetch (existing posts are history, not news); later cycles
        return only NEW posts that match an active request. A failed
        fetch leaves the channel unprimed and records the error."""
        events: list[WatchEvent] = []
        for channel in self.channels:
            health = self._health(channel)
            started = time.time()
            try:
                page = self._fetch(channel)
            except Exception as exc:
                health["polls_failed"] += 1
                health["last_error"] = f"{type(exc).__name__}: {exc}"
                print(f"[watcher] @{channel} failed: {type(exc).__name__}: {exc}")
                continue
            health["polls_ok"] += 1
            health["last_ok_at"] = _now_iso()
            health["last_error"] = None
            primed = channel in self._primed_channels
            for post in parse_channel_html(page, channel):
                if post["url"] in self.seen_urls:
                    continue
                self.seen_urls.add(post["url"])
                if not primed:
                    continue  # history on this channel's first good poll
                listing = extract_condition(post_to_listing(post))
                for idx, request in enumerate(self.requests):
                    if not post_matches(listing.text, request.query_text()):
                        continue
                    verdict = classify(characteristics_of(listing), request)
                    if verdict.status == "fails":
                        continue
                    label = self.labels[idx]
                    key = (post["url"], label)
                    if key in self._alerted:
                        continue  # same listing never alerts twice
                    self._alerted.add(key)
                    detected_in_s = round(time.time() - started, 2)
                    detected_at = _now_iso()
                    events.append(WatchEvent(
                        channel=channel, post_url=post["url"],
                        listing=listing, request=request,
                        verdict_status=verdict.status,
                        detected_in_s=detected_in_s,
                        request_label=label,
                        detected_at=detected_at,
                        posted_at=post.get("posted_at", ""),
                    ))
                    self.alert_count += 1
                    self.alerts.append({
                        "channel": channel,
                        "post_url": post["url"],
                        "title": mask_phones(listing.title),
                        "price_uzs": listing.price_uzs,
                        "price_usd": listing.price_usd,
                        "request_label": label,
                        "verdict": verdict.status,
                        "detected_at": detected_at,
                        "posted_at": post.get("posted_at", ""),
                        "detected_in_s": detected_in_s,
                    })
                    if len(self.alerts) > MAX_ALERTS_KEPT:
                        self.alerts = self.alerts[-MAX_ALERTS_KEPT:]
                    break
            self._primed_channels.add(channel)
            health["primed"] = True
        return events

    def run_forever(self, interval_s: int = 30, on_event=None, max_cycles: int | None = None):
        """Poll loop for the live bot process (read-only)."""
        cycles = 0
        while max_cycles is None or cycles < max_cycles:
            for event in self.poll_once():
                if on_event is not None:
                    on_event(event)
            cycles += 1
            if max_cycles is None or cycles < max_cycles:
                time.sleep(interval_s)


def demo_watch_requests() -> list[tuple[str, BuyerRequest]]:
    """The 4 demo requests the production watcher monitors.

    Same shapes as the console presets: iPhone 15 Pro Max $500
    (256GB), Cobalt 120 mln (deck request: automatic, <=80k km, no
    paint), iPhone 17 Pro Max $500 (alerts on new posts; the budget
    gap is a haggle-stage answer, not a watch-stage filter), and
    2-room rent in Tashkent at $400/mo.
    """
    from .deck_demo import cobalt_request
    from .normalize import uzs_per_usd

    rate = uzs_per_usd()
    return [
        ("iphone15", BuyerRequest(
            category="phone", model="iPhone 15 Pro Max", storage_gb=256,
            city="Tashkent", budget_uzs=int(500 * rate), lang="uz")),
        ("cobalt", cobalt_request(paint="no_paint")),
        ("iphone17", BuyerRequest(
            category="phone", model="iPhone 17 Pro Max",
            city="Tashkent", budget_uzs=int(500 * rate), lang="uz")),
        ("rent", BuyerRequest(
            category="rent", rooms=2, city="Tashkent",
            budget_uzs=int(400 * rate), lang="uz")),
    ]


# --- Production monitoring status (read-only daemon) -------------------
# The daemon polls public channel previews, matches new posts
# against the demo requests, and records deduped alerts. It never
# messages sellers: first contact stays supervised (Telegram Web
# outreach under the safety limits). Status is exposed honestly
# on /watch and /api/watcher/status, including a stale flag when
# the last successful poll cycle is too old.

import threading as _threading

_STATUS = {
    "running": False,
    "interval_s": 60,
    "channels": [],
    "requests": [],
    "polls": 0,
    "polls_ok": 0,
    "polls_partial": 0,
    "polls_failed": 0,
    "new_posts_seen": 0,
    "seen_posts": 0,
    "alerts": [],
    "alert_count": 0,
    "channel_health": {},
    "started_at": None,
    "last_poll_at": None,
    "last_error": None,
    "mode": "read-only monitoring; first contact supervised",
}
_STATUS_LOCK = _threading.Lock()
_DAEMON_STARTED = False


def watcher_status() -> dict:
    with _STATUS_LOCK:
        status = dict(_STATUS)
        status["alerts"] = list(_STATUS["alerts"])
        status["channel_health"] = {
            ch: dict(h) for ch, h in _STATUS["channel_health"].items()
        }
        status["channels"] = list(_STATUS["channels"])
        status["requests"] = list(_STATUS["requests"])
    # Stale = running but no completed poll cycle within 3 intervals
    # (min 3 minutes). A dead daemon must never look healthy.
    age_s = None
    if status.get("last_poll_at"):
        try:
            last = datetime.fromisoformat(status["last_poll_at"])
            age_s = round((datetime.now(timezone.utc) - last).total_seconds(), 1)
        except ValueError:
            age_s = None
    status["last_poll_age_s"] = age_s
    stale_after = max(180, 3 * int(status.get("interval_s") or 60))
    status["stale"] = bool(
        status.get("running") and (age_s is None or age_s > stale_after))
    return status


def start_watcher_daemon(interval_s: int = 60) -> bool:
    """Start the read-only monitoring thread once. Returns True if
    this call started it. Safe to call on every boot."""
    global _DAEMON_STARTED
    with _STATUS_LOCK:
        if _DAEMON_STARTED:
            return False
        _DAEMON_STARTED = True
        _STATUS["running"] = True
        _STATUS["interval_s"] = interval_s
        _STATUS["started_at"] = _now_iso()

    def _loop():
        labeled = demo_watch_requests()
        watcher = ChannelWatcher(
            requests=[r for _label, r in labeled],
            labels=[label for label, _r in labeled],
        )
        with _STATUS_LOCK:
            _STATUS["channels"] = list(watcher.channels)
            _STATUS["requests"] = list(watcher.labels)
        primed_seen = None
        while True:
            try:
                watcher.poll_once()
                health = watcher.channel_health
                failed = [ch for ch, h in health.items() if h["last_error"]]
                with _STATUS_LOCK:
                    _STATUS["polls"] += 1
                    if not failed:
                        _STATUS["polls_ok"] += 1
                    elif len(failed) == len(health):
                        _STATUS["polls_failed"] += 1
                    else:
                        _STATUS["polls_partial"] += 1
                    _STATUS["last_poll_at"] = _now_iso()
                    _STATUS["last_error"] = (
                        "; ".join(f"@{ch}: {health[ch]['last_error']}"
                                  for ch in failed) or None)
                    _STATUS["channel_health"] = {
                        ch: dict(h) for ch, h in health.items()
                    }
                    _STATUS["alerts"] = list(watcher.alerts)
                    _STATUS["alert_count"] = watcher.alert_count
                    _STATUS["seen_posts"] = len(watcher.seen_urls)
                    if primed_seen is None:
                        primed_seen = len(watcher.seen_urls)
                    else:
                        _STATUS["new_posts_seen"] = max(
                            0, len(watcher.seen_urls) - primed_seen)
            except Exception as exc:  # daemon must never crash the app
                with _STATUS_LOCK:
                    _STATUS["polls_failed"] += 1
                    _STATUS["last_error"] = f"{type(exc).__name__}: {exc}"
            time.sleep(interval_s)

    _threading.Thread(target=_loop, daemon=True, name="savdo-watcher").start()
    return True


def test_channel_from_env() -> str:
    """David's test channel username from env TEST_CHANNEL (no @)."""
    return os.environ.get("TEST_CHANNEL", "").strip().lstrip("@")


def test_channel_watcher(requests: list, fetcher=None) -> ChannelWatcher:
    """Watcher bound to the TEST_CHANNEL env channel only.

    Used by bot/outreach.py: a teammate posts a listing in the test
    channel, the watcher sees it on the next poll, and the outreach
    pipeline runs (dry-run by default). Setup: docs/TELEGRAM-SETUP.md.
    """
    channel = test_channel_from_env()
    if not channel:
        raise ValueError(
            "TEST_CHANNEL is not set; create a public Telegram channel "
            "and set TEST_CHANNEL=<username> (docs/TELEGRAM-SETUP.md)"
        )
    return ChannelWatcher(channels=[channel], requests=list(requests), fetcher=fetcher)


class FixtureFeed:
    """Demo feed: serves channel HTML, then 'posts' a new listing.

    Used by scripts/demo_live.py and the /watch endpoint so the demo
    shows a post appearing and the watcher reacting, with no real
    channel writes. Labeled as a fixture everywhere it is shown.
    """

    def __init__(self, channel: str = "savdo_test_channel"):
        self.channel = channel
        self._posts: list[dict] = []
        self._counter = 0

    def _render(self) -> str:
        blocks = []
        for post in self._posts:
            blocks.append(
                f'<div class="tgme_widget_message" data-post="{self.channel}/{post["id"]}">'
                f'<div class="tgme_widget_message_text js-message_text">{post["text"]}</div>'
                f'<time datetime="{post["ts"]}"></time></div>'
            )
        return "<main>" + "".join(blocks) + "</main>"

    def fetch(self, _url: str) -> str:
        return self._render()

    def post(self, text: str) -> dict:
        self._counter += 1
        post = {
            "id": self._counter,
            "text": text,
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
        }
        self._posts.append(post)
        return post
