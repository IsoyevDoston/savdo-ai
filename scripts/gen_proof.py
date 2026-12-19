#!/usr/bin/env python3
"""Generate proof.json: real test count from the repo test files."""
import datetime
import json
import os
import re

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
total = 0
per_file = {}
for name in sorted(os.listdir(os.path.join(root, "tests"))):
    if name.startswith("test_") and name.endswith(".py"):
        with open(os.path.join(root, "tests", name), encoding="utf-8") as f:
            count = len(re.findall(r"^def test_", f.read(), re.M))
        per_file[name] = count
        total += count

proof = {
    "tests_total": total,
    "tests_per_file": per_file,
    "generated": datetime.date.today().isoformat(),
}
with open(os.path.join(root, "proof.json"), "w", encoding="utf-8") as f:
    json.dump(proof, f, indent=1)
print(json.dumps(proof))
