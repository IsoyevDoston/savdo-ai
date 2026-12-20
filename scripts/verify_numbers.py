#!/usr/bin/env python3
"""Verify Savdo pitch numbers against source data.

Recomputes every headline number from data/pipeline100.json (item by
item, not trusting its own totals block), cross-checks proof.json test
counts using the same method as scripts/gen_proof.py (count of
``^def test_`` lines per tests/test_*.py file), greps the pitch
documents for the key numbers, renders the site pages offline and
checks every site-visible number against its source (pipeline totals,
proof.json, demo snapshots, pricing arithmetic), and verifies the
demo-case arithmetic in data/demo_snapshots.json.

Severity tiers:
- FAIL: source data disagrees with itself, or a number in an owned
  file (site renders, docs/DEMO-SCRIPT-DEC20.md,
  docs/MENTOR-QA-DEC20.md, docs/BACKUP-NUMBERS-CARD.md,
  data/channel_posts.md, static/offline-fallback.html) is missing or
  wrong. Exit code 1.
- WARN: drift in a file this workstream does not own
  (docs/PRESENTER-CHEATSHEET-DEC20.md), proof.json staleness, or
  live-value drift under --live (listings move during the day;
  invariants still FAIL). Reported with exact locations, exit code
  stays 0 unless --strict is passed.

Usage: python3 scripts/verify_numbers.py [--strict] [--live]
--live also checks the production site (proof band, /api/sources,
and the three demo agent runs) via curl.
"""

import collections
import json
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UZS_PER_USD = 12800
LIVE_BASE = "https://savdo-ai-production.up.railway.app"

# Locked demo numbers (Dec 20 morning captures; source:
# data/demo_snapshots.json, re-verified live each round).
LOCKED = {
    "iphone15": {"seller": 6_300_000, "best": 5_670_000,
                 "saves": 630_000, "fee": 63_000},
    "cobalt": {"seller": 124_495_080, "best": 112_045_572,
               "saves": 12_449_508, "fee": 1_245_000},
    "iphone17": {"floor_usd": 899, "gap_usd": 399},
}
VIDEO_SECONDS = 72          # v3, ffprobe 72.18s
VIDEO_TESTS_AT_RECORDING = 463

failures = []
warnings = []


def fail(msg):
    failures.append(msg)
    print(f"FAIL: {msg}")


def warn(msg):
    warnings.append(msg)
    print(f"WARN: {msg}")


def ok(msg):
    print(f"OK:   {msg}")


def load_json(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return json.load(f)


def read_text(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def check(label, recomputed, claimed):
    if recomputed == claimed:
        ok(f"{label}: {recomputed}")
    else:
        fail(f"{label}: recomputed {recomputed} != claimed {claimed}")


def contains_number(text, needle):
    return re.search(r"(?<![\d,])" + re.escape(needle) + r"(?!\d)",
                     text) is not None


def expect_in(label, text, needle, tier="fail"):
    if needle in text:
        ok(f"{label} contains {needle!r}")
    elif tier == "fail":
        fail(f"{label} is missing {needle!r}")
    else:
        warn(f"{label} is missing {needle!r}")


def expect_not_in(label, text, needle, tier="fail"):
    if needle not in text:
        ok(f"{label} does not contain stale {needle!r}")
    elif tier == "fail":
        fail(f"{label} still contains stale {needle!r}")
    else:
        warn(f"{label} still contains stale {needle!r}")


def _commission(savings_uzs):
    return round(savings_uzs * 0.1 / 1000) * 1000


def check_demo_snapshots():
    print("\n== demo snapshots: locked numbers recomputed ==")
    snap = load_json("data/demo_snapshots.json")
    cases = snap.get("cases") or {}
    backup = read_text("docs/BACKUP-NUMBERS-CARD.md")
    for key in ("iphone15", "cobalt"):
        lock = LOCKED[key]
        cards = (cases.get(key, {}).get("result") or {}).get("cards") or []
        best = next((c for c in cards if c.get("status") == "best"), None)
        if best is None:
            fail(f"snapshot {key}: no best card")
            continue
        check(f"{key} seller asked", best.get("seller_price_uzs"),
              lock["seller"])
        check(f"{key} best agreed", best.get("agreed_price_uzs"),
              lock["best"])
        check(f"{key} savings = seller - agreed",
              lock["seller"] - lock["best"], lock["saves"])
        check(f"{key} snapshot savings", best.get("savings_uzs"),
              lock["saves"])
        check(f"{key} fee = 10% of savings (rounded to 1000)",
              _commission(lock["saves"]), lock["fee"])
        check(f"{key} snapshot commission", best.get("commission_uzs"),
              lock["fee"])
        if not best.get("contact_gated"):
            fail(f"{key} best card contact is not gated")
        funnel = (cases.get(key, {}).get("result") or {}).get("funnel") or {}
        ftext = (f"{funnel.get('seen')} seen, {funnel.get('text_match')} match, "
                 f"{funnel.get('confirmed')} confirmed, {funnel.get('agreed')} agreed")
        expect_in("docs/BACKUP-NUMBERS-CARD.md funnel", backup, ftext)
    gap = (cases.get("iphone17", {}).get("result") or {}).get("budget_gap") or {}
    check("iphone17 floor USD", gap.get("floor_usd"),
          LOCKED["iphone17"]["floor_usd"])
    check("iphone17 gap = floor - budget",
          (gap.get("floor_usd") or 0) - (gap.get("budget_usd") or 0),
          LOCKED["iphone17"]["gap_usd"])
    check("iphone17 gap USD", gap.get("gap_usd"),
          LOCKED["iphone17"]["gap_usd"])


def check_site_visible(totals, tests_total):
    print("\n== site-visible numbers (offline renders) ==")
    sys.path.insert(0, ROOT)
    import pages
    import web
    from search.normalize import fmt_uzs

    home = web.render_home_html("en")
    proof_html = pages.render_proof(web._page, web._header, "en")
    demo_html = pages.render_demo_deck(
        web._page, web._header, web.render_card_html, {"results": []})

    expect_in("home tests counter", home, f"{tests_total} tests passing")
    expect_in("home simulated savings", home,
              pages._fmt_usd0(totals.get("total_savings_usd")))
    expect_in("home deals/analyzed", home,
              f"{totals.get('deals')}/{totals.get('analyzed')}")
    expect_in("home savings label", home,
              "simulated savings across these cases")
    # pricing worked example arithmetic: 125 -> 112 mln
    # (search the numeric part; the so'm apostrophe is HTML-escaped)
    # Lead-gen pivot: the buyer fee is 0, so the example shows the
    # full 13 mln savings kept by the buyer; no fee figure renders.
    for value in (125_000_000, 112_000_000, 13_000_000):
        expect_in("home pricing example", home,
                  fmt_uzs(value).replace("'", "&#x27;"))
    check("pricing example savings", 125_000_000 - 112_000_000, 13_000_000)
    expect_in("home pricing free for buyers", home, "Free for buyers")

    expect_in("proof analyzed", proof_html, f"<b>{totals.get('analyzed')}</b>")
    expect_in("proof deals", proof_html, f"<b>{totals.get('deals')}</b>")
    expect_in("proof savings", proof_html,
              pages._fmt_usd0(totals.get("total_savings_usd")))
    expect_in("proof savings label", proof_html, "simulated savings")
    expect_in("proof queue", proof_html, f"<b>{totals.get('queue_ready')}</b>")
    for stat in ("5.4M", "2.2M", "14%", "70%"):
        expect_in("proof market stats", proof_html, stat)

    expect_in("demo caption duration", demo_html, f"{VIDEO_SECONDS} seconds")
    expect_in("demo caption resolution", demo_html, "1280x720")
    expect_in("demo caption tests at recording", demo_html,
              f"{VIDEO_TESTS_AT_RECORDING} tests at recording")
    # deck Cobalt fixture run: 125 -> 112 mln through the real funnel
    # (buyer fee 0 under the lead-gen model; savings unchanged)
    for value in (125_000_000, 112_000_000, 13_000_000):
        expect_in("demo deck cobalt card", demo_html,
                  fmt_uzs(value).replace("'", "&#x27;"))

    for lang in ("uz", "ru"):
        home_l = web.render_home_html(lang)
        expect_in(f"home[{lang}] tests counter", home_l,
                  f"{tests_total} ")

    # video file facts (ffprobe when available)
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "csv=p=0", os.path.join(ROOT, "static", "demo-video.mp4")],
            capture_output=True, text=True, timeout=20)
        dur = float(out.stdout.strip())
        if abs(dur - VIDEO_SECONDS) < 1.5:
            ok(f"demo video duration: {dur:.1f}s (locked {VIDEO_SECONDS}s)")
        else:
            fail(f"demo video duration {dur:.1f}s != locked {VIDEO_SECONDS}s")
    except Exception as exc:
        warn(f"ffprobe unavailable, video duration not checked ({exc})")


def check_docs(totals, tests_total, deals, savings_uzs, commission_uzs,
               items):
    print("\n== docs numbers lock ==")
    mentor = read_text("docs/MENTOR-QA-DEC20.md")
    backup = read_text("docs/BACKUP-NUMBERS-CARD.md")
    channel = read_text("data/channel_posts.md")
    demo_script = read_text("docs/DEMO-SCRIPT-DEC20.md")
    offline = read_text("static/offline-fallback.html")

    for label, text in (("MENTOR-QA", mentor), ("DEMO-SCRIPT", demo_script)):
        expect_in(f"{label} tests total", text, f"{tests_total}")
    # channel_posts.md is the log of posts already sent/queued today;
    # do not rewrite sent history to chase the current suite count.
    expect_in("channel_posts tests total", channel, f"{tests_total}",
              tier="warn")
    expect_not_in("MENTOR-QA", mentor, "265 tests")
    expect_not_in("channel_posts", channel, "454")
    expect_in("BACKUP video seconds", backup, f"{VIDEO_SECONDS} seconds")
    expect_not_in("BACKUP", backup, "66 seconds")
    expect_in("DEMO-SCRIPT video seconds", demo_script,
              f"{VIDEO_SECONDS} seconds")
    expect_not_in("DEMO-SCRIPT", demo_script, "66.0 seconds")

    # unit economics recomputed from items, quoted in MENTOR-QA Q5
    if deals:
        avg_saving = savings_uzs / len(deals)
        avg_commission = commission_uzs / len(deals)
        expect_in("MENTOR-QA avg saving", mentor, f"{avg_saving:,.0f}")
        expect_in("MENTOR-QA avg commission", mentor,
                  f"{avg_commission:,.0f}")
        expect_in("MENTOR-QA avg saving USD", mentor,
                  f"${avg_saving / UZS_PER_USD:,.2f}")
        expect_in("MENTOR-QA avg commission USD", mentor,
                  f"${avg_commission / UZS_PER_USD:,.2f}")
        by_cat = {}
        for i in deals:
            by_cat.setdefault(i.get("request_label") or "", []).append(
                i["simulation"]["commission_uzs"] / UZS_PER_USD)
        for cat, vals in sorted(by_cat.items()):
            avg = sum(vals) / len(vals)
            expect_in(f"MENTOR-QA per-category commission ({cat})",
                      mentor, f"${avg:,.2f}")

    # Q1/Q4 structural claims recomputed
    spark = [i for i in items if "Spark" in (i.get("request_label") or "")]
    spark_outcomes = collections.Counter(
        (i.get("simulation") or {}).get("outcome") for i in spark)
    check("Spark agreed", spark_outcomes.get("agreed", 0), 1)
    check("Spark walk-aways", spark_outcomes.get("walked_away", 0),
          totals.get("walk_aways"))
    missing_reqs = {i.get("request_label") for i in items
                    if i.get("verdict") == "missing"}
    if len(missing_reqs) == 1 and "iPhone 13" in str(missing_reqs):
        ok(f"all missing-data listings are the iPhone 13 request: "
           f"{missing_reqs}")
    else:
        fail(f"missing-data listings span {missing_reqs}, "
             f"MENTOR-QA claims iPhone 13 only")

    for stat in ("5.4M", "2.2M", "14%", "70%"):
        expect_in("MENTOR-QA market stats", mentor, stat)
    expect_in("MENTOR-QA audit summary", mentor,
              "12 BACKED, 9 PARTIAL, 1 CORRECTED")
    expect_in("MENTOR-QA watcher interval", mentor, "every 60s")
    expect_not_in("MENTOR-QA", mentor, "every 30s")

    expect_in("offline fallback savings USD", offline,
              f"${totals.get('total_savings_usd'):,.2f}")
    expect_in("offline fallback savings UZS", offline,
              f"{totals.get('total_savings_uzs'):,}")
    expect_in("offline fallback iphone best", offline, "5,670,000")
    expect_in("offline fallback cobalt best", offline, "112,045,572")
    expect_in("offline fallback floor", offline, "$899")
    expect_in("offline fallback gap", offline, "$399")

    # presenter cheat sheet is owned by another workstream: WARN tier
    cheat = read_text("docs/PRESENTER-CHEATSHEET-DEC20.md")
    m = (re.search(r"(\d+)\s+automated tests", cheat)
         or re.search(r"Tests:[^\n]*?(\d+)", cheat))
    if m and int(m.group(1)) == tests_total:
        ok(f"cheat sheet tests total: {tests_total}")
    else:
        warn(f"cheat sheet claims {m.group(1) if m else '?'} tests, "
             f"recomputed {tests_total} (other-owned, fix there)")
    for needle in ("5,670,000", "112,045,572", "$899", "$399", "$41,431"):
        expect_in("cheat sheet", cheat, needle, tier="warn")


def _curl(url, data=None, timeout=30):
    cmd = ["curl", "-sS", "-m", str(timeout), "-w", "\n%{http_code}"]
    if data is not None:
        cmd += ["-X", "POST", "-H", "Content-Type: application/json",
                "-d", data]
    cmd.append(url)
    out = subprocess.run(cmd, capture_output=True, text=True,
                         timeout=timeout + 10)
    body, _, code = out.stdout.rpartition("\n")
    return int(code or 0), body


def check_live(totals):
    print("\n== live production checks (--live) ==")
    try:
        code, proof_html = _curl(f"{LIVE_BASE}/proof")
    except Exception as exc:
        warn(f"live proof fetch failed: {exc}")
        return
    if code != 200:
        warn(f"live /proof returned {code}")
    else:
        for needle in (f"<b>{totals.get('analyzed')}</b>",
                       f"<b>{totals.get('deals')}</b>", "$41,431"):
            expect_in("live proof", proof_html, needle, tier="warn")
    code, sources = _curl(f"{LIVE_BASE}/api/sources")
    if code == 200:
        try:
            src = json.loads(sources).get("sources") or {}
            ok(f"live sources: { {k: v.get('status') for k, v in src.items()} }")
        except ValueError:
            warn("live /api/sources did not return JSON")
    else:
        warn(f"live /api/sources returned {code}")

    runs = [
        ("iphone15", {"q": "iPhone 15 Pro Max", "budget_usd": "500",
                      "category": "phone", "lang": "en"}),
        ("cobalt", {"q": "Cobalt", "budget_usd": "9400",
                    "category": "car", "lang": "en"}),
        ("iphone17", {"q": "iPhone 17 Pro Max", "budget_usd": "500",
                      "category": "phone", "lang": "en"}),
    ]
    phone_re = re.compile(r"\+?998[\s\-]?\d{2}[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2}")
    for key, payload in runs:
        try:
            code, body = _curl(f"{LIVE_BASE}/api/agent/run",
                               data=json.dumps(payload), timeout=30)
            run_id = json.loads(body).get("id")
            run = {}
            for _ in range(40):
                time.sleep(1.5)
                code, body = _curl(f"{LIVE_BASE}/api/agent/run/{run_id}",
                                   timeout=20)
                run = json.loads(body)
                if run.get("status") in ("done", "error"):
                    break
        except Exception as exc:
            warn(f"live {key} run failed to execute: {exc}")
            continue
        if run.get("status") != "done":
            warn(f"live {key} run status={run.get('status')}")
            continue
        result = run.get("result") or {}
        cards = result.get("cards") or []
        best = next((c for c in cards if c.get("status") == "best"), None)
        # invariants FAIL; exact values WARN (listings move)
        # Lead-gen pivot: buyer fee is 0 and the seller contact is
        # open on cards by design. It may live only in the card's
        # seller_contact field: never in titles, transcripts, raw
        # search results, and phone numbers never appear at all.
        for c in cards:
            agreed = c.get("agreed_price_uzs")
            budget_uzs = (c.get("budget_uzs") or 0)
            if agreed and budget_uzs and agreed > budget_uzs:
                fail(f"live {key}: agreed {agreed} above budget {budget_uzs}")
            if c.get("commission_uzs") not in (0, None):
                fail(f"live {key}: buyer fee {c.get('commission_uzs')} "
                     f"in public run (lead-gen fee must be 0)")
            if c.get("fee_mode") not in (None, "off"):
                fail(f"live {key}: fee_mode {c.get('fee_mode')} in public run")
            contact = c.get("seller_contact") or ""
            if contact and contact in (c.get("title") or ""):
                fail(f"live {key}: seller contact leaked into card title")
            for _who, text in (c.get("transcript") or []):
                if contact and contact in str(text):
                    fail(f"live {key}: seller contact leaked into transcript")
                    break
        for r in (result.get("search") or {}).get("results") or []:
            if r.get("seller_contact"):
                fail(f"live {key}: seller contact in raw search results")
                break
        if phone_re.search(json.dumps(run)):
            fail(f"live {key}: full phone pattern in public run payload")
        if key in ("iphone15", "cobalt"):
            lock = LOCKED[key]
            # Locked best/savings are the offline demo numbers; the
            # live buyer fee is 0 under the lead-gen pivot.
            if best and best.get("agreed_price_uzs") == lock["best"] \
                    and best.get("savings_uzs") == lock["saves"] \
                    and best.get("commission_uzs") == 0:
                ok(f"live {key} best matches locked numbers: "
                   f"{lock['best']} / {lock['saves']} / fee 0")
            else:
                warn(f"live {key} best drifted: "
                     f"{(best or {}).get('agreed_price_uzs')} / "
                     f"{(best or {}).get('savings_uzs')} / "
                     f"{(best or {}).get('commission_uzs')} "
                     f"(locked {lock['best']} / {lock['saves']} / fee 0)")
        else:
            gap = result.get("budget_gap") or {}
            floor = gap.get("floor_usd") or (result.get("price_band") or {}).get("min_usd")
            if floor == LOCKED["iphone17"]["floor_usd"]:
                ok(f"live iphone17 floor matches locked $899")
            else:
                warn(f"live iphone17 floor={floor} (locked $899)")


def main():
    strict = "--strict" in sys.argv[1:]

    pipe = load_json("data/pipeline100.json")
    totals = pipe.get("totals", {})
    items = pipe.get("items", [])

    print("== pipeline100.json: recomputed from items ==")
    analyzed = len(items)
    check("analyzed", analyzed, totals.get("analyzed"))

    verdicts = collections.Counter(i.get("verdict") for i in items)
    check("matches", verdicts.get("matches", 0), totals.get("matches"))
    check("missing data", verdicts.get("missing", 0), totals.get("missing"))
    check("filter fails", verdicts.get("fails", 0), totals.get("filter_fails"))

    outcomes = collections.Counter(
        (i.get("simulation") or {}).get("outcome") for i in items)
    deals = [i for i in items
             if (i.get("simulation") or {}).get("outcome") == "agreed"]
    check("simulated deals", len(deals), totals.get("deals"))
    check("simulated walk-aways", outcomes.get("walked_away", 0),
          totals.get("walk_aways"))
    check("unconfirmed", outcomes.get("unconfirmed", 0),
          totals.get("unconfirmed"))

    savings_uzs = sum(i["simulation"]["savings_uzs"] for i in deals)
    commission_uzs = sum(i["simulation"]["commission_uzs"] for i in deals)
    check("total simulated savings UZS", savings_uzs,
          totals.get("total_savings_uzs"))
    check("total simulated commission UZS", commission_uzs,
          totals.get("total_commission_uzs"))

    savings_usd = savings_uzs / UZS_PER_USD
    claimed_usd = totals.get("total_savings_usd", 0)
    if abs(savings_usd - claimed_usd) < 1.0:
        ok(f"total simulated savings USD: {savings_usd:,.2f} "
           f"(claimed {claimed_usd:,.2f}, rate {UZS_PER_USD})")
    else:
        fail(f"total simulated savings USD: recomputed {savings_usd:,.2f} "
             f"!= claimed {claimed_usd:,.2f}")

    masked = sum(1 for i in items if i.get("phone_masked"))
    check("listings with masked phone", masked,
          totals.get("with_phone_masked"))

    above_budget = [i["id"] for i in deals
                    if i["simulation"]["agreed_price_uzs"] > i["max_offer_uzs"]]
    if above_budget:
        fail(f"simulated deals above buyer budget: {above_budget}")
    else:
        ok("no simulated deal above buyer budget")

    bad_commission = [
        i["id"] for i in deals
        if i["simulation"]["commission_uzs"]
        != round(i["simulation"]["savings_uzs"] * 0.1 / 1000) * 1000]
    if bad_commission:
        fail(f"commission != 10% of savings (rounded to 1000): "
             f"{bad_commission}")
    else:
        ok("commission = 10% of savings on every simulated deal")

    print("\n== unit economics (simulated, labeled) ==")
    if deals:
        avg_saving = savings_uzs / len(deals)
        avg_commission = commission_uzs / len(deals)
        pcts = [i["simulation"]["savings_uzs"] / i["price_uzs"] * 100
                for i in deals]
        print(f"avg simulated saving per deal: {avg_saving:,.0f} UZS "
              f"(${avg_saving / UZS_PER_USD:,.2f})")
        print(f"avg simulated commission per deal: {avg_commission:,.0f} UZS "
              f"(${avg_commission / UZS_PER_USD:,.2f})")
        print(f"simulated saving as % of asking price: "
              f"min {min(pcts):.2f}% max {max(pcts):.2f}% "
              f"(scripted seller floor assumption, not measured behavior)")

    print("\n== outreach queue ==")
    queue = load_json("data/outreach_queue.json")
    queue_items = queue.get("items", [])
    check("queue size (outreach_queue.json items)", len(queue_items),
          totals.get("queue_ready"))
    check("queue cap_today", queue.get("cap_today"), totals.get("queue_ready"))

    print("\n== proof.json test counts (method: ^def test_ per file, "
          "same as scripts/gen_proof.py) ==")
    proof = load_json("proof.json")
    per_file = {}
    tests_dir = os.path.join(ROOT, "tests")
    for name in sorted(os.listdir(tests_dir)):
        if name.startswith("test_") and name.endswith(".py"):
            text = read_text(os.path.join("tests", name))
            per_file[name] = len(re.findall(r"^def test_", text, re.M))
    recomputed_total = sum(per_file.values())
    print(f"recomputed tests_total: {recomputed_total} "
          f"(proof.json claims {proof.get('tests_total')})")
    proof_per_file = proof.get("tests_per_file", {})
    for name, claimed in sorted(proof_per_file.items()):
        if name not in per_file:
            fail(f"proof.json lists {name} ({claimed} tests) "
                 f"but the file is missing from tests/")
        elif per_file[name] != claimed:
            fail(f"test count drift in tests/{name}: recomputed "
                 f"{per_file[name]} != proof.json {claimed}")
    new_files = [n for n in per_file if n not in proof_per_file]
    for name in new_files:
        warn(f"tests/{name} has {per_file[name]} tests but is absent from "
             f"proof.json; proof.json is stale, rerun scripts/gen_proof.py "
             f"(recomputed total {recomputed_total} vs proof "
             f"{proof.get('tests_total')})")
    if not new_files and recomputed_total == proof.get("tests_total"):
        ok(f"tests_total matches proof.json: {recomputed_total}")

    print("\n== pitch documents: key numbers ==")
    key_numbers = {
        "analyzed": f"{analyzed}",
        "simulated deals": f"{len(deals)}",
        "simulated savings USD": f"{int(round(claimed_usd)):,}",
        "queue size": f"{totals.get('queue_ready')}",
    }
    demo = read_text("docs/DEMO-SCRIPT-DEC20.md")
    for label, needle in key_numbers.items():
        if contains_number(demo, needle):
            ok(f"docs/DEMO-SCRIPT-DEC20.md contains {label} = {needle}")
        else:
            fail(f"docs/DEMO-SCRIPT-DEC20.md is missing {label} = {needle}")
    for label, needle in (("matches", f"{verdicts.get('matches', 0)} matches"),
                          ("masked phones", f"{masked} of {analyzed}")):
        if needle in demo:
            ok(f"docs/DEMO-SCRIPT-DEC20.md contains {label} = {needle}")
        else:
            fail(f"docs/DEMO-SCRIPT-DEC20.md is missing {label} = {needle}")

    readme = read_text("README.md")
    for label, needle in key_numbers.items():
        if contains_number(readme, needle):
            ok(f"README.md contains {label} = {needle}")
        else:
            warn(f"README.md does not state {label} = {needle} "
                 f"(README is not owned by this workstream)")
    for m in re.finditer(r"(\d+)\s+tests", readme):
        claimed_tests = int(m.group(1))
        line_no = readme[:m.start()].count("\n") + 1
        if claimed_tests != recomputed_total:
            fail(f"README.md:{line_no} claims {claimed_tests} tests, "
                 f"recomputed count is {recomputed_total}")

    check_demo_snapshots()
    check_site_visible(totals, recomputed_total)
    check_docs(totals, recomputed_total, deals, savings_uzs,
               commission_uzs, items)
    if "--live" in sys.argv[1:]:
        check_live(totals)

    print("\n== result ==")
    print(f"failures: {len(failures)}, warnings: {len(warnings)}")
    if failures or (strict and warnings):
        print("RESULT: FAIL")
        return 1
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
