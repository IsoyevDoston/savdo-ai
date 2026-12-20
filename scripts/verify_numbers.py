#!/usr/bin/env python3
"""Verify Savdo pitch numbers against source data.

Recomputes every headline number from data/pipeline100.json (item by
item, not trusting its own totals block), cross-checks proof.json test
counts using the same method as scripts/gen_proof.py (count of
``^def test_`` lines per tests/test_*.py file), and greps the pitch
documents for the key numbers.

Severity tiers:
- FAIL: source data disagrees with itself, or a number in an owned
  pitch file (docs/DEMO-SCRIPT-DEC20.md) is missing or wrong.
  Exit code 1.
- WARN: drift in a file this workstream does not own (README.md), or
  proof.json staleness caused by test files added after it was
  generated. Reported with exact locations, exit code stays 0 unless
  --strict is passed.

Usage: python3 scripts/verify_numbers.py [--strict]
"""

import collections
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UZS_PER_USD = 12800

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
    def contains_number(text, needle):
        return re.search(r"(?<![\d,])" + re.escape(needle) + r"(?!\d)",
                         text) is not None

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
            warn(f"README.md:{line_no} claims {claimed_tests} tests, "
                 f"recomputed count is {recomputed_total} "
                 f"(README is not owned by this workstream)")

    print("\n== result ==")
    print(f"failures: {len(failures)}, warnings: {len(warnings)}")
    if failures or (strict and warnings):
        print("RESULT: FAIL")
        return 1
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
