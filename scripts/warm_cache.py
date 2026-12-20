"""Warm the Savdo demo caches before a demo.

Two modes:

  python3 scripts/warm_cache.py
      In-process: imports web, prefills the search cache for the three
      demo queries and runs one real agent run (iPhone 15 Pro Max,
      $500). Prints timings. Note: this warms only this process; for a
      running server use --url mode (or POST /api/warm).

  python3 scripts/warm_cache.py --url https://savdo-ai-production.up.railway.app
      HTTP mode: hits the live server's /api/search for the demo
      queries, then starts a real agent run and waits for it. This is
      the mode that warms the deployed site.

Demo queries (web.DEMO_WARM_QUERIES): iPhone 15 Pro Max $500,
Cobalt 120 mln ($9,400), iPhone 17 Pro Max $500 (budget gap).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def warm_in_process() -> int:
    import web

    print("Warming in-process (search cache + one agent run)…")
    rows = web.warm_cache()
    failed = 0
    for row in rows:
        status = "OK " if row["ok"] else "FAIL"
        if not row["ok"]:
            failed += 1
        print(f"[{status}] {row['kind']:9s} {row['query']} (budget {row['budget']}): "
              f"{row['seconds']}s, {row['results']} results"
              + (f" — {row.get('error', '')}" if not row["ok"] else ""))
    print(f"Done: {len(rows) - failed}/{len(rows)} warm steps ok.")
    return 1 if failed else 0


def _get_json(url: str, timeout: float = 60) -> dict:
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def warm_via_http(base: str) -> int:
    import web

    base = base.rstrip("/")
    failed = 0
    for query, budget in web.DEMO_WARM_QUERIES:
        started = time.time()
        url = f"{base}/api/search?q={urllib.parse.quote_plus(query)}&budget={budget}"
        try:
            payload = _get_json(url)
            print(f"[OK ] search    {query} (budget {budget}): "
                  f"{time.time() - started:.2f}s, {len(payload.get('results') or [])} results, "
                  f"cached={payload.get('cached')}")
        except Exception as exc:
            failed += 1
            print(f"[FAIL] search    {query}: {type(exc).__name__}: {exc}")

    # One real agent run, waited to completion, so the console path and
    # the live activity strip are warm on the server too.
    started = time.time()
    try:
        req = urllib.request.Request(
            f"{base}/api/agent/run",
            data=json.dumps({"q": "iPhone 15 Pro Max", "budget_usd": "500",
                             "category": "phone"}).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=30) as r:
            run_id = json.loads(r.read().decode("utf-8"))["id"]
        status = "running"
        while time.time() - started < 120:
            run = _get_json(f"{base}/api/agent/run/{run_id}", timeout=30)
            status = run.get("status", "")
            if status in ("done", "error"):
                break
            time.sleep(1)
        ok = status == "done"
        if not ok:
            failed += 1
        print(f"[{'OK ' if ok else 'FAIL'}] agent_run iPhone 15 Pro Max (budget 500): "
              f"{time.time() - started:.2f}s, status={status}, run={run_id}")
    except Exception as exc:
        failed += 1
        print(f"[FAIL] agent_run: {type(exc).__name__}: {exc}")
    print(f"Done: {'all warm' if not failed else str(failed) + ' step(s) failed'}.")
    return 1 if failed else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Warm Savdo demo caches")
    ap.add_argument("--url", default="", help="base URL of a running server (HTTP mode)")
    args = ap.parse_args()
    sys.exit(warm_via_http(args.url) if args.url else warm_in_process())
