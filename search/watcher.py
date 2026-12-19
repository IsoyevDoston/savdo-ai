"""Channel watcher: new posts -> first contact (deck slides 2, 3, 7).

The watcher polls public Telegram channel previews (t.me/s/) for
configured channels, detects NEW posts, matches them against active
buyer requests, and triggers the clarify -> filter -> haggle flow.
Read-only: posting and seller chats run through the Telethon user
account when a session is connected; the watcher itself never posts.

For the Sunday demo, `FixtureFeed` plays the teammate posting in a
test channel: `scripts/demo_live.py` and the /watch endpoint inject
a fixture post and show the bot reacting in seconds.
"""

from __future__ import annotations

import os
import time
import urllib.request
from dataclasses import dataclass, field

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


@dataclass
class WatchEvent:
    channel: str
    post_url: str
    listing: Listing
    request: BuyerRequest
    verdict_status: str
    detected_in_s: float = 0.0


@dataclass
class ChannelWatcher:
    channels: list = field(default_factory=list)
    requests: list = field(default_factory=list)   # active BuyerRequests
    fetcher: object = None                          # injectable for tests
    seen_urls: set = field(default_factory=set)
    _primed: bool = False

    def __post_init__(self):
        if not self.channels:
            self.channels = configured_channels()

    def _fetch(self, channel: str) -> str:
        url = f"https://t.me/s/{channel}"
        if self.fetcher is not None:
            return self.fetcher(url)
        req = urllib.request.Request(url, headers=_HEADERS)
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.read().decode("utf-8", "replace")

    def poll_once(self) -> list[WatchEvent]:
        """One poll cycle. First cycle primes the seen set (existing
        posts are history, not news); later cycles return only NEW
        posts that match an active request."""
        started = time.time()
        events: list[WatchEvent] = []
        for channel in self.channels:
            try:
                page = self._fetch(channel)
            except Exception as exc:
                print(f"[watcher] @{channel} failed: {type(exc).__name__}: {exc}")
                continue
            for post in parse_channel_html(page, channel):
                if post["url"] in self.seen_urls:
                    continue
                self.seen_urls.add(post["url"])
                if not self._primed:
                    continue  # history on first poll
                listing = extract_condition(post_to_listing(post))
                for request in self.requests:
                    if not post_matches(listing.text, request.query_text()):
                        continue
                    verdict = classify(characteristics_of(listing), request)
                    if verdict.status == "fails":
                        continue
                    events.append(WatchEvent(
                        channel=channel, post_url=post["url"],
                        listing=listing, request=request,
                        verdict_status=verdict.status,
                        detected_in_s=round(time.time() - started, 2),
                    ))
                    break
        self._primed = True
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
