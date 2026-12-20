#!/usr/bin/env python3
"""Restore a Savdo backup snapshot (scripts/backup_data.py) into a data dir.

Two restore tiers, matching the backup tiers:

1. volume/ tier present (snapshot taken with --data-dir): stats.json,
   waitlist.jsonl, proof_log.jsonl are copied as-is. Contacts in this
   tier are masked (phones keep last 2 digits, contact_sha256 kept), so
   this restores counts, counters, feedback, and proof records exactly,
   but NOT usable waitlist contacts. Full-fidelity contact restore needs
   the Railway volume snapshot (docs/DATA-SAFETY.md) - by design, real
   contacts never enter git.

2. live/ tier only (no volume access when the snapshot was taken):
   reconstructs a minimal, honest data dir from the public snapshot:
   stats.json counters from counters_public.json, an empty
   waitlist.jsonl when the live stored count is 0, or clearly labeled
   RESTORE_PLACEHOLDER rows when stored > 0 but contacts were never
   exportable, and an empty proof_log.jsonl when /proof showed the
   honest empty state. Placeholders keep counts true without inventing
   people.

After copying, the restore is verified with the app's own loaders
(stats.waitlist_status / stats.counters / bot.outreach.ProofLog) run in
a subprocess with SAVDO_DATA_DIR=<target>, and compared against the
snapshot manifest. Exit code 0 only when every check passes.

Usage:
  python3 scripts/restore_data.py data/backups/<stamp> --target /tmp/savdo-restore-test
  python3 scripts/restore_data.py data/backups/<stamp> --target /data --force
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_VOLUME_FILES = ["stats.json", "waitlist.jsonl", "proof_log.jsonl"]


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_manifest(snap: str) -> tuple[dict, list[str]]:
    manifest = json.load(open(os.path.join(snap, "manifest.json"), encoding="utf-8"))
    problems = []
    for entry in manifest.get("files", []):
        path = os.path.join(snap, entry["path"])
        if not os.path.exists(path):
            problems.append(f"missing: {entry['path']}")
        elif _sha256(path) != entry["sha256"]:
            problems.append(f"sha256 mismatch: {entry['path']}")
    return manifest, problems


def _load_json(path: str, default=None):
    try:
        return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return default


def reconstruct_from_live(snap: str, target: str, manifest: dict) -> list[str]:
    """Build volume files from the live tier. Returns notes."""
    notes = []
    counts = manifest.get("counts") or {}
    counters_pub = _load_json(os.path.join(snap, "live", "counters_public.json"), {}) or {}
    wl_status = _load_json(os.path.join(snap, "live", "waitlist_status.json"), {}) or {}

    counters = {}
    if isinstance(counters_pub.get("searches"), int):
        counters["searches"] = counters_pub["searches"]
    if isinstance(counters_pub.get("haggles_simulated"), int):
        counters["haggles"] = counters_pub["haggles_simulated"]
    counters.setdefault("demo_runs", 0)
    stats = {"counters": counters, "waitlist": [], "feedback": []}
    with open(os.path.join(target, "stats.json"), "w", encoding="utf-8") as fh:
        json.dump(stats, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    notes.append(f"stats.json counters reconstructed from public homepage: {counters}")

    stored = wl_status.get("stored")
    if stored is None:
        stored = counts.get("waitlist_stored")
    by_cat = wl_status.get("by_category") or counts.get("waitlist_by_category") or {}
    rows = []
    if isinstance(stored, int) and stored > 0:
        # Contacts were never exportable; keep the count honest with
        # labeled placeholders instead of inventing people.
        cats: list[str] = []
        for cat, n in sorted(by_cat.items()):
            cats.extend([cat] * int(n))
        while len(cats) < stored:
            cats.append("other")
        for i, cat in enumerate(cats[:stored]):
            rows.append({
                "contact": f"@restore_placeholder_{i + 1}",
                "kind": "telegram",
                "name": "RESTORE_PLACEHOLDER",
                "want": "contact not exportable at backup time; see docs/DATA-SAFETY.md",
                "category": cat,
                "ts": 0,
                "at": manifest.get("created_at_utc", ""),
                "restored_placeholder": True,
            })
        notes.append(f"waitlist.jsonl: {stored} RESTORE_PLACEHOLDER rows "
                     "(live count preserved; real contacts need the volume snapshot)")
    else:
        notes.append("waitlist.jsonl: empty (live stored count was 0)")
    with open(os.path.join(target, "waitlist.jsonl"), "w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    proof = _load_json(os.path.join(snap, "live", "proof_live_summary.json"), {}) or {}
    with open(os.path.join(target, "proof_log.jsonl"), "w", encoding="utf-8") as fh:
        pass
    if proof.get("empty_state_shown"):
        notes.append("proof_log.jsonl: empty (production /proof showed the "
                     "honest empty state; no live records existed)")
    else:
        notes.append("proof_log.jsonl: empty file; live cards existed on "
                     "/proof but full records need the volume snapshot")
    return notes


def verify_with_app(target: str, manifest: dict) -> tuple[bool, dict]:
    """Run the app's own loaders against target and compare to manifest."""
    code = (
        "import json, os, sys\n"
        "sys.path.insert(0, os.environ['SAVDO_REPO'])\n"
        "import stats\n"
        "from bot.outreach import ProofLog\n"
        "out = {'waitlist': stats.waitlist_status(), 'counters': stats.counters(),\n"
        "       'proof_records': len(ProofLog(os.path.join(os.environ['SAVDO_DATA_DIR'], 'proof_log.jsonl')).read_all()),\n"
        "       'feedback': stats.feedback_summary()}\n"
        "print(json.dumps(out))\n"
    )
    env = dict(os.environ)
    env["SAVDO_DATA_DIR"] = os.path.abspath(target)
    env["SAVDO_REPO"] = REPO_ROOT
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True,
                          text=True, env=env, cwd=REPO_ROOT, timeout=120)
    if proc.returncode != 0:
        return False, {"error": proc.stderr.strip()[-2000:]}
    got = json.loads(proc.stdout.strip().splitlines()[-1])

    counts = manifest.get("counts") or {}
    checks = []
    expected_stored = counts.get("volume_waitlist_records")
    if expected_stored is None:
        expected_stored = counts.get("waitlist_stored")
    if expected_stored is not None:
        checks.append(("waitlist stored", got["waitlist"]["stored"], expected_stored))
    pub = counts.get("counters") or {}
    if isinstance(pub.get("searches"), int):
        checks.append(("counters.searches", got["counters"].get("searches"), pub["searches"]))
    if isinstance(pub.get("haggles_simulated"), int):
        checks.append(("counters.haggles", got["counters"].get("haggles"), pub["haggles_simulated"]))
    expected_proof = counts.get("volume_proof_records")
    if expected_proof is not None:
        checks.append(("proof records", got["proof_records"], expected_proof))
    elif counts.get("proof_live_cards_rendered") == 0:
        checks.append(("proof records", got["proof_records"], 0))

    failed = [c for c in checks if c[1] != c[2]]
    return (not failed), {"checks": [{"name": n, "got": g, "expected": e, "ok": g == e}
                                      for n, g, e in checks],
                           "app": got}


def restore(snap: str, target: str, force: bool = False) -> int:
    manifest, problems = verify_manifest(snap)
    if problems:
        print("Manifest verification FAILED:")
        for p in problems:
            print(f"  {p}")
        return 1
    print(f"Manifest OK: {len(manifest.get('files', []))} files, sha256 all match")

    if os.path.isdir(target) and os.listdir(target) and not force:
        print(f"Target {target} is not empty; pass --force to overwrite volume files.")
        return 1
    os.makedirs(target, exist_ok=True)

    vol = os.path.join(snap, "volume")
    if os.path.isdir(vol) and any(os.path.exists(os.path.join(vol, f)) for f in _VOLUME_FILES):
        for name in _VOLUME_FILES:
            src = os.path.join(vol, name)
            if os.path.exists(src):
                shutil.copyfile(src, os.path.join(target, name))
                print(f"restored volume/{name} -> {target}/{name}")
        print("Note: volume tier contacts are masked; full contacts need "
              "the Railway volume snapshot (docs/DATA-SAFETY.md).")
    else:
        for note in reconstruct_from_live(snap, target, manifest):
            print(note)

    ok, detail = verify_with_app(target, manifest)
    for c in detail.get("checks", []):
        print(f"  check {c['name']}: got {c['got']} expected {c['expected']} "
              f"{'OK' if c['ok'] else 'MISMATCH'}")
    if not ok:
        print("Restore verification FAILED")
        if "error" in detail:
            print(detail["error"])
        return 1
    print("Restore verification PASS (app loaders agree with manifest)")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("snapshot", help="snapshot directory (data/backups/<stamp>)")
    ap.add_argument("--target", required=True, help="data directory to restore into")
    ap.add_argument("--force", action="store_true", help="overwrite a non-empty target")
    args = ap.parse_args(argv)
    return restore(args.snapshot, args.target, force=args.force)


if __name__ == "__main__":
    sys.exit(main())
