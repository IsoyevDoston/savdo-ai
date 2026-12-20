#!/usr/bin/env python3
"""Round 5 demo rehearsal runner (Dec 20, demo 18:00 +05).

Production modes (curl-based; this VM's egress proxy truncates some
urllib responses, curl is clean):

  python3 scripts/rehearsal_r5.py --mode fresh
  python3 scripts/rehearsal_r5.py --mode warm
  python3 scripts/rehearsal_r5.py --mode offline

Each mode runs the full 2-minute demo flow against production:
home load, the 3 agent presets exactly as the console chips send
them (iPhone 15 Pro Max $500 / Cobalt 120 mln / iPhone 17 $500),
the rent preset, /agent/results fragment, /proof, /demo +
video Range, /watch + /api/watcher/status, /api/search cache flags.
Per step it records wall time, the run's own step timestamps, and
the exact Best numbers (seller ask, agreed, savings, fee) or the
budget-gap floor/gap. Contact values are never printed; a regex
leak check only reports whether an unmasked phone pattern appears.

Cache honesty: agent runs always fetch live sources (agent_run does
not read the 10-minute /api/search cache), so "fresh" vs "warm"
differs in connection/source warmth and in the /api/search cache
flags, both recorded. The server cache cannot be flushed remotely;
a location-variant /api/search probe forces a guaranteed cache miss
to measure cold search (ranking caveat noted in the output).

Local modes (no production traffic):

  python3 scripts/rehearsal_r5.py --local-slow
      Mocked slow source (20s sleep vs the 12s source deadline),
      all-sources-slow, and the 45s run-deadline partial path
      (deadline shrunk locally). Verifies the run still finishes
      with honest partial results and a correct Best.

  python3 scripts/rehearsal_r5.py --watcher-local
      FixtureFeed verification of the watcher: the 4 demo requests
      (iPhone 15, Cobalt, iPhone 17, rent) detect new posts, the
      same post never alerts twice across polls, a channel whose
      first fetch fails does not alert its history as news, and
      /watch alert rendering carries the alert fields.

Output: JSON to /tmp/rehearsal_r5_<mode>.json plus a summary table.
Never messages any seller; production modes only read public pages
and start agent runs (simulated haggle, labeled in-product).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

BASE = "https://savdo-ai-production.up.railway.app"

# Exact console-chip params (web.py agent-examples + ui.js submit).
PRESETS = [
    ("iphone15", {"q": "iPhone 15 Pro Max", "budget_usd": "500",
                  "category": "phone", "must_haves": "256GB", "lang": "en"}),
    ("cobalt", {"q": "Cobalt", "budget_usd": "9400",
                "category": "car",
                "must_haves": "automatic, under 80 ming km, no paint",
                "lang": "en"}),
    ("iphone17", {"q": "iPhone 17 Pro Max", "budget_usd": "500",
                  "category": "phone", "must_haves": "", "lang": "en"}),
    ("rent", {"q": "2-room flat rent Tashkent", "budget_usd": "400",
              "category": "rent", "must_haves": "2 rooms", "lang": "en"}),
]

_PHONE_RE = re.compile(r"\+?998[\s\-]?\(?\d{2}\)?[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2}")


def phone_leak(text: str) -> bool:
    """True if an unmasked phone pattern appears, excluding the
    sequential placeholder example in the waitlist validation copy
    (i18n wl_invalid, digits end 1234567 in all three languages)."""
    for m in _PHONE_RE.finditer(text or ""):
        digits = re.sub(r"\D", "", m.group(0))
        if digits.endswith("1234567"):
            continue
        return True
    return False


def curl(method: str, url: str, data: dict | None = None,
         headers: dict | None = None, max_time: int = 60):
    cmd = ["curl", "-s", "-w", "\n%{http_code}", "--max-time", str(max_time),
           "-X", method]
    for k, v in (headers or {}).items():
        cmd += ["-H", f"{k}: {v}"]
    if data is not None:
        cmd += ["-H", "Content-Type: application/json",
                "--data", json.dumps(data)]
    cmd.append(url)
    started = time.time()
    proc = subprocess.run(cmd, capture_output=True, timeout=max_time + 15)
    elapsed = round(time.time() - started, 3)
    text = proc.stdout.decode("utf-8", "replace")
    body, _, code = text.rpartition("\n")
    return (int(code) if code.strip().isdigit() else None), elapsed, body


def agent_preset(name: str, params: dict, offline: bool = False) -> dict:
    body = dict(params)
    if offline:
        body["demo"] = "offline"
    started = time.time()
    code, post_s, raw = curl("POST", f"{BASE}/api/agent/run", data=body)
    rec = {"preset": name, "post_http": code, "post_s": post_s}
    if code != 200:
        rec["error"] = raw[:200]
        return rec
    run_id = json.loads(raw)["id"]
    rec["run_id"] = run_id
    run = {}
    while time.time() - started < 150:
        code, _s, raw = curl("GET", f"{BASE}/api/agent/run/{run_id}")
        run = json.loads(raw)
        if run.get("status") in ("done", "error"):
            break
        time.sleep(0.45)  # same poll cadence as the console UI
    rec["wall_s"] = round(time.time() - started, 2)
    rec["status"] = run.get("status")
    rec["error"] = run.get("error")
    rec["steps"] = [{"kind": s.get("kind"), "at": s.get("at"),
                     "title": s.get("title")} for s in run.get("steps") or []]
    result = run.get("result") or {}
    rec["funnel"] = result.get("funnel")
    rec["sources"] = result.get("sources")
    rec["cached_demo"] = bool(result.get("cached_demo"))
    rec["budget_gap"] = result.get("budget_gap")
    cards = result.get("cards") or []
    best = next((c for c in cards if c.get("status") == "best"), None)
    rec["cards"] = [{
        "status": c.get("status"), "title": c.get("title"),
        "seller_price_uzs": c.get("seller_price_uzs"),
        "agreed_price_uzs": c.get("agreed_price_uzs"),
        "savings_uzs": c.get("savings_uzs"),
        "commission_uzs": c.get("commission_uzs"),
        "url": c.get("url"), "contact_gated": c.get("contact_gated"),
        "contact_exposed": c.get("seller_contact") is not None,
    } for c in cards]
    rec["best"] = rec["cards"][cards.index(best)] if best else None
    haggle_step = next((s for s in run.get("steps") or []
                        if s.get("kind") == "haggling"), {})
    rec["over_budget_offers"] = (haggle_step.get("data") or {}).get("over_budget_offers")
    rec["phone_leak"] = phone_leak(raw)
    # Results fragment under the console (what the presenter sees).
    code, frag_s, frag = curl("GET", f"{BASE}/agent/results?run={run_id}")
    rec["results_fragment"] = {"http": code, "s": frag_s, "bytes": len(frag),
                               "phone_leak": phone_leak(frag)}
    return rec


def page_checks(offline: bool = False) -> dict:
    out = {}
    home_url = f"{BASE}/?demo=offline" if offline else f"{BASE}/"
    code, s, body = curl("GET", home_url)
    out["home"] = {"http": code, "s": s, "bytes": len(body),
                   "offline_banner": "Cached demo data" in body}
    code, s, body = curl("GET", f"{BASE}/proof")
    out["proof"] = {"http": code, "s": s,
                    "has_100": "100" in body, "has_79": "79" in body,
                    "has_41431": "41,431" in body or "41431" in body,
                    "phone_leak": phone_leak(body)}
    code, s, body = curl("GET", f"{BASE}/demo")
    out["demo"] = {"http": code, "s": s, "has_video": "demo-video" in body}
    code, s, body = curl("GET", f"{BASE}/demo-video.mp4",
                         headers={"Range": "bytes=0-1023"})
    out["demo_video_range"] = {"http": code, "s": s, "bytes": len(body)}
    code, s, body = curl("GET", f"{BASE}/watch")
    out["watch"] = {"http": code, "s": s, "bytes": len(body),
                    "has_monitoring": "Monitoring status" in body,
                    "has_alerts_section": "New matching posts" in body,
                    "phone_leak": phone_leak(body)}
    code, s, body = curl("GET", f"{BASE}/api/watcher/status")
    try:
        st = json.loads(body)
    except ValueError:
        st = {"raw": body[:200]}
    out["watcher_status"] = {"http": code, "s": s, **{
        k: st.get(k) for k in ("running", "polls", "new_posts_seen",
                               "last_poll_at", "last_error", "alert_count",
                               "stale") if k in st}}
    return out


def search_cache_checks() -> dict:
    out = {}
    for q, budget in (("iPhone 15 Pro Max", "500"), ("Cobalt", "9400"),
                      ("iPhone 17 Pro Max", "500")):
        url = f"{BASE}/api/search?q={q.replace(' ', '+')}&budget={budget}"
        code, s, body = curl("GET", url)
        try:
            payload = json.loads(body)
            out[q] = {"http": code, "s": s, "cached": payload.get("cached"),
                      "cached_age_s": payload.get("cached_age_s"),
                      "results": len(payload.get("results") or [])}
        except ValueError:
            out[q] = {"http": code, "s": s, "error": body[:200]}
    # Cache-bust probe: a location variant is a different cache key,
    # so this measures a cold search. Ranking caveat: buyer_location
    # adds a location bonus in rank scoring; agent Best numbers do
    # not use this cache at all.
    code, s, body = curl(
        "GET", f"{BASE}/api/search?q=iPhone+15+Pro+Max&budget=500&location=Tashkent")
    try:
        payload = json.loads(body)
        out["cache_bust_probe"] = {"http": code, "s": s,
                                   "cached": payload.get("cached"),
                                   "results": len(payload.get("results") or [])}
    except ValueError:
        out["cache_bust_probe"] = {"http": code, "s": s, "error": body[:200]}
    return out


def run_production(mode: str) -> dict:
    offline = mode == "offline"
    report = {"mode": mode, "base": BASE,
              "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    report["pages_before"] = page_checks(offline)
    report["presets"] = [agent_preset(name, params, offline)
                         for name, params in PRESETS]
    report["search_cache"] = search_cache_checks()
    report["pages_after"] = page_checks(offline)
    return report


# --- local slow-source simulation ---------------------------------------

def _fixture_listings():
    from search.normalize import Listing

    def mk(title, price_uzs, url, desc=""):
        return Listing(source="fixture", title=title, url=url,
                       price_uzs=price_uzs, location="Tashkent",
                       description=desc or title).fill_prices()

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
    ]


def run_local_slow() -> dict:
    import agent_run

    params = {"q": "iPhone 15 Pro Max", "budget_usd": "500",
              "category": "phone", "must_haves": "256GB", "lang": "en"}
    out = {"mode": "local-slow",
           "constants": {"SOURCE_TIMEOUT_S": agent_run.SOURCE_TIMEOUT_S,
                         "RUN_DEADLINE_S": agent_run.RUN_DEADLINE_S,
                         "STALE_AFTER_S": agent_run.STALE_AFTER_S}}

    def slow(_q):
        time.sleep(20)
        return _fixture_listings()

    def fast(_q):
        return _fixture_listings()

    def empty(_q):
        return []

    # (1) One source slower than the 12s deadline: run must finish
    # with the fast sources and an honest "source slow" step.
    started = time.time()
    run = agent_run.start_run(
        params, sources={"olx": slow, "birbir": empty, "telegram": fast},
        sync=True)
    result = run.get("result") or {}
    best = next((c for c in result.get("cards") or []
                 if c.get("status") == "best"), None)
    out["one_slow_source"] = {
        "wall_s": round(time.time() - started, 2),
        "status": run.get("status"),
        "timed_out_steps": [s["title"] for s in run["steps"]
                            if (s.get("data") or {}).get("timed_out")],
        "sources": result.get("sources"),
        "best": None if not best else {
            "title": best["title"], "agreed_price_uzs": best["agreed_price_uzs"],
            "savings_uzs": best["savings_uzs"],
            "commission_uzs": best["commission_uzs"], "url": best["url"]},
    }

    # (2) Every source slow: honest empty finish, no hang, no fake deal.
    started = time.time()
    run = agent_run.start_run(
        params, sources={"olx": slow, "birbir": slow, "telegram": slow},
        sync=True)
    result = run.get("result") or {}
    out["all_sources_slow"] = {
        "wall_s": round(time.time() - started, 2),
        "status": run.get("status"),
        "timed_out_steps": len([s for s in run["steps"]
                                if (s.get("data") or {}).get("timed_out")]),
        "cards": len(result.get("cards") or []),
        "funnel": result.get("funnel"),
    }

    # (3) Run-deadline partial path: shrink the deadline locally so
    # the haggle loop stops and reports partial results honestly.
    original = agent_run.RUN_DEADLINE_S
    agent_run.RUN_DEADLINE_S = 0.0
    try:
        started = time.time()
        run = agent_run.start_run(
            params, sources={"olx": fast, "birbir": empty, "telegram": empty},
            sync=True)
    finally:
        agent_run.RUN_DEADLINE_S = original
    result = run.get("result") or {}
    out["deadline_partial"] = {
        "wall_s": round(time.time() - started, 2),
        "status": run.get("status"),
        "partial_steps": [s["title"] for s in run["steps"]
                          if (s.get("data") or {}).get("partial")],
        "cards": len(result.get("cards") or []),
        "card_statuses": [c.get("status") for c in result.get("cards") or []],
        "funnel": result.get("funnel"),
    }
    return out


# --- local watcher verification ------------------------------------------

def run_watcher_local() -> dict:
    from search.watcher import ChannelWatcher, FixtureFeed, demo_watch_requests

    out = {"mode": "watcher-local", "checks": {}}
    requests = demo_watch_requests()
    labels = [r[0] for r in requests]
    out["request_labels"] = labels

    feed = FixtureFeed()
    watcher = ChannelWatcher(channels=[feed.channel],
                             requests=[r for _l, r in requests],
                             labels=labels,
                             fetcher=feed.fetch)
    out["checks"]["prime_returns_no_events"] = watcher.poll_once() == []

    feed.post("iPhone 15 Pro Max 256 GB sotiladi, batareya 92%, "
              "ochilmagan. Narxi 6,2 mln. Toshkent. @seller_a")
    feed.post("Cobalt 2021 avtomat benzin, probeg 45 ming km, "
              "kraska yo'q. Narxi 118 mln. Toshkent. @seller_b")
    feed.post("iPhone 17 Pro Max 256 GB, yangi. Narxi 11,5 mln. @seller_c")
    feed.post("2 xonali kvartira arenda Toshkent, Mirzo Ulugbek, "
              "mebel bor. 5 mln/oy. @seller_d")
    events = watcher.poll_once()
    by_label = {}
    for ev in events:
        by_label.setdefault(ev.request_label, []).append(ev.post_url)
    out["checks"]["events_by_request"] = by_label
    out["checks"]["all_four_detected"] = set(by_label) == set(labels)

    # Dedupe: polling the same page again must alert nothing twice.
    again = watcher.poll_once()
    out["checks"]["second_poll_no_duplicates"] = again == []
    out["checks"]["alerts_recorded"] = len(watcher.alerts)
    out["checks"]["alert_urls_unique"] = (
        len({(a["post_url"], a["request_label"]) for a in watcher.alerts})
        == len(watcher.alerts))

    # A channel whose first fetch fails must prime on its first
    # SUCCESSFUL fetch: history is not news.
    state = {"fail": True}

    def flaky(_url):
        if state["fail"]:
            raise ConnectionError("simulated fetch failure")
        return feed.fetch(_url)

    watcher2 = ChannelWatcher(channels=[feed.channel],
                              requests=[r for _l, r in requests],
                              labels=labels,
                              fetcher=flaky)
    out["checks"]["failed_first_poll_no_events"] = watcher2.poll_once() == []
    state["fail"] = False
    out["checks"]["history_not_alerted_after_failure"] = watcher2.poll_once() == []
    feed.post("iPhone 15 Pro Max 256 GB, batareya 95%. Narxi 6,4 mln. @seller_e")
    ev2 = watcher2.poll_once()
    out["checks"]["new_post_after_recovery_alerts"] = (
        len(ev2) == 1 and ev2[0].request_label == "iphone15")

    # Alert rendering on /watch carries the alert fields.
    import pages
    import web

    html_out = pages.render_watch(web._page, web._header)
    out["checks"]["watch_page_renders"] = "Monitoring status" in html_out
    out["checks"]["watch_page_has_alerts_section"] = (
        "New matching posts" in html_out)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Round 5 demo rehearsal")
    ap.add_argument("--mode", choices=["fresh", "warm", "offline"],
                    default="warm")
    ap.add_argument("--local-slow", action="store_true")
    ap.add_argument("--watcher-local", action="store_true")
    args = ap.parse_args()

    if args.local_slow:
        report = run_local_slow()
        tag = "local-slow"
    elif args.watcher_local:
        report = run_watcher_local()
        tag = "watcher-local"
    else:
        report = run_production(args.mode)
        tag = args.mode

    path = f"/tmp/rehearsal_r5_{tag}.json"
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1, ensure_ascii=False)
    print(json.dumps(report, indent=1, ensure_ascii=False))
    print(f"# written to {path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
