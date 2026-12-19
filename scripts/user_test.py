#!/usr/bin/env python3
"""Mentor user test: walk the website like a first-time visitor.

    python3 scripts/user_test.py [BASE_URL]

BASE_URL defaults to $SAVDO_BASE_URL or http://127.0.0.1:8765.
Prints PASS/FAIL per step, exits non-zero on any failure. Stdlib only.
"""

import html as html_mod
import os
import re
import sys
import urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else os.environ.get("SAVDO_BASE_URL", "http://127.0.0.1:8765")).rstrip("/")

PARTS_RE = re.compile(
    r"запчаст|fara|диск|disk|shina|шина|bumper|бампер|komplekt|комплект",
    re.IGNORECASE,
)

failures = 0


def step(name: str, ok: bool, detail: str = ""):
    global failures
    print(f"{'PASS' if ok else 'FAIL'} {name}" + (f" - {detail}" if detail else ""))
    if not ok:
        failures += 1


def fetch(path: str) -> tuple[int, str]:
    req = urllib.request.Request(BASE + path, headers={"User-Agent": "savdo-user-test"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")


def main() -> int:
    print(f"User test against {BASE}")

    status, home = fetch("/")
    step("home loads", status == 200, f"HTTP {status}")
    step("hero promise", "We find it. We haggle." in home)
    step("example chips", "data-q='iPhone 15 Pro Max'" in home and "data-q='iPhone 17 Pro Max'" in home)
    step("giant wordmark", "wordmark" in home and "SAVDO" in home)
    step("no hackathon branding", "Zero to One" not in home and "Hackathon" not in home)
    step("no mentors/pitch links", "/mentors" not in home and "/pitch" not in home)
    step("coins section", "Savdo Coins" in home and "data-coins-balance" in home)

    status, proof = fetch("/proof")
    step("proof loads", status == 200, f"HTTP {status}")
    step("proof real listings", "proof-card" in proof and "Open the real listing" in proof)
    step("proof honest label", "simulated by the Savdo engine" in proof)

    status, mentors = fetch("/mentors")
    step("mentors redirects home", "We find it. We haggle." in mentors and "Test Savdo in 2 minutes" not in mentors)

    status, demo = fetch("/demo")
    step("demo loads", status == 200, f"HTTP {status}")
    step("demo steps + controls", "dstep" in demo and "demo-next" in demo and "demo-replay" in demo)

    status, gap = fetch("/search?q=iPhone+17+Pro+Max&budget=500")
    step("budget-gap search loads", status == 200, f"HTTP {status}")
    step(
        "budget gap helper",
        "below the market floor" in gap or "No listings found" in gap,
        "gap panel" if "below the market floor" in gap else "no listings fallback",
    )
    if "below the market floor" in gap:
        step("financing + goal", "data-fin-out" in gap and "data-goal-bar" in gap)

    status, results = fetch("/search?q=iPhone+15+Pro+Max&budget=500")
    step("iphone search loads", status == 200, f"HTTP {status}")
    step("result cards with actions", "Open listing" in results and "Haggle for me" in results)
    step("budget badge", "In budget" in results or "Above budget" in results)

    m = re.search(r"href='(/haggle\?[^']+)'", results)
    step("haggle link present", m is not None)
    if m:
        haggle_path = html_mod.unescape(m.group(1))
        status, haggle = fetch(haggle_path)
        step("haggle page loads", status == 200, f"HTTP {status}")
        step(
            "outcome banner",
            any(t in haggle for t in ("Deal at", "Walked away", "Needs you")),
        )
        step("demo label", "Demo simulation" in haggle)
        step("chat bubbles", "bubble buyer" in haggle and "bubble seller" in haggle)
        step("back to results", "Back to results" in haggle)

    status, bmw = fetch("/search?q=BMW&budget=20000")
    step("bmw search loads", status == 200, f"HTTP {status}")
    titles = re.findall(r"<h3>\d+\.\s*([^<]+)</h3>", bmw)[:3]
    step("bmw top3 present", len(titles) == 3, f"found {len(titles)}")
    parts = [t for t in titles if PARTS_RE.search(html_mod.unescape(t))]
    step("bmw top3 has no parts", not parts, f"parts in top3: {parts}" if parts else "")

    status, health = fetch("/health")
    step("health ok", status == 200 and '"ok": true' in health, f"HTTP {status}")

    print(f"\n{'ALL PASS' if failures == 0 else str(failures) + ' STEP(S) FAILED'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
