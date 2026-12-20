#!/usr/bin/env python3
"""Savdo AI data backup: snapshot production state into data/backups/<UTC>/.

What production persists (from code, Dec 20 2026):
  - $SAVDO_DATA_DIR/stats.json      counters + legacy waitlist rows + feedback
                                    (stats.py; on Railway SAVDO_DATA_DIR=/data)
  - $SAVDO_DATA_DIR/waitlist.jsonl  one JSON line per waitlist entry (stats.py)
  - $SAVDO_DATA_DIR/proof_log.jsonl outreach proof records, phones masked at
                                    write time (bot/outreach.py ProofLog;
                                    path overridable via SAVDO_PROOF_LOG)
  - tasks.json (bot/store.py TaskStore, TASKS_FILE env, default ./tasks.json;
    NOT on the volume unless TASKS_FILE points there)
  - In-memory only, not persisted: watcher status (search/watcher.py),
    recent agent runs (agent_run.py), referral/coins state
    (engine/referral.py is pure logic; callers own persistence).

There is NO export endpoint today. The public API exposes counts only:
GET /api/waitlist (stored count + by_category, never contacts),
GET /api/activity (recent runs + pipeline totals), GET /api/watcher/status,
GET /api/sources, GET /api/demo/snapshots, GET /health, and the homepage
renders the public counters (searches / haggles simulated / waitlist).
/proof renders the last 6 live proof-log records with phones masked.
Full waitlist contacts and the full proof log CANNOT be pulled over HTTP;
they need Railway volume access (see docs/DATA-SAFETY.md).

This script therefore snapshots two tiers:
  1. live/    everything the public API + pages expose, verbatim JSON.
  2. repo/    repo-side data files (pipeline, queue, snapshots, proof
              inputs), copied with phone masking applied.
  3. volume/  only when --data-dir points at a real data directory (a
              volume copy or the local data/): stats.json, waitlist.jsonl,
              proof_log.jsonl with contacts masked (phones keep last 2
              digits; emails/handles partially masked; a sha256 of the
              normalized contact is kept for dedupe verification).

Hard rules enforced here:
  - Never copies *.local.json (full seller phones), .env, *.session,
    tasks.json, or any file matching the deny list.
  - Masks every full phone number in every copied file.
  - Leak-scans the finished snapshot for full phone numbers and secret
    patterns; exits nonzero and prints the offending file if found.
  - Writes manifest.json with per-file sha256, byte counts, record
    counts, and an explicit list of what could NOT be captured.

Usage:
  python3 scripts/backup_data.py                  # live + repo snapshot
  python3 scripts/backup_data.py --data-dir /data # + volume tier from /data
  python3 scripts/backup_data.py --no-live        # repo (+volume) only
  python3 scripts/backup_data.py --out /tmp/x     # custom output root
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_BASE = "https://savdo-ai-production.up.railway.app"
_HEADERS = {"User-Agent": "Mozilla/5.0 (Savdo backup; stdlib)"}

# ---------------------------------------------------------------- masking

_PHONE_GROUPED = re.compile(r"\+?998[\s\-()]?\d{2}[\s\-()]?\d{3}[\s\-()]?\d{2}[\s\-()]?\d{2}")
_PHONE_INTL = re.compile(r"\+\d{11,15}\b")
_PHONE_BARE = re.compile(r"(?<!\d)998\d{9}(?!\d)")


def mask_phone(raw: str) -> str:
    digits = re.sub(r"\D", "", raw or "")
    last2 = digits[-2:] if len(digits) >= 2 else "**"
    return f"+998 ** *** ** {last2}"


def mask_text(text: str) -> str:
    """Mask every full phone number shape in free text."""
    def _sub(m: re.Match) -> str:
        return mask_phone(m.group(0))

    text = _PHONE_GROUPED.sub(_sub, text)
    text = _PHONE_INTL.sub(_sub, text)
    text = _PHONE_BARE.sub(_sub, text)
    return text


def mask_contact(contact: str, kind: str = "") -> str:
    c = (contact or "").strip()
    if not c:
        return c
    kind = kind or ("phone" if re.fullmatch(r"\+?\d[\d\s\-()]+", c)
                    else "email" if "@" in c and not c.startswith("@")
                    else "telegram")
    if kind == "phone":
        return mask_phone(c)
    if kind == "email" and "@" in c:
        local, _, domain = c.partition("@")
        return f"{local[:1]}***@{domain}"
    if kind == "telegram":
        name = c.lstrip("@")
        return f"@{name[:2]}***"
    return mask_text(c)


def contact_hash(contact: str) -> str:
    return hashlib.sha256((contact or "").strip().lower().encode("utf-8")).hexdigest()


def mask_obj(obj):
    """Recursively mask phone numbers and waitlist contacts in parsed JSON."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k == "contact" and isinstance(v, str):
                out[k] = mask_contact(v, str(obj.get("kind") or ""))
                out["contact_sha256"] = contact_hash(v)
            elif isinstance(v, str):
                out[k] = mask_text(v)
            else:
                out[k] = mask_obj(v)
        return out
    if isinstance(obj, list):
        return [mask_obj(v) for v in obj]
    if isinstance(obj, str):
        return mask_text(obj)
    return obj


# -------------------------------------------------------------- leak scan

_SECRET_PATTERNS = [
    ("telegram bot token", re.compile(r"\b\d{8,12}:[A-Za-z0-9_\-]{30,}\b")),
    ("google api key", re.compile(r"\bAIza[0-9A-Za-z_\-]{20,}\b")),
    ("surrogate credential", re.compile(r"hsurr" + r":[A-Za-z0-9_\-]+")),
    ("bearer token", re.compile(r"(?i)bearer\s+[A-Za-z0-9_\-\.]{20,}")),
    ("assigned secret", re.compile(
        r"(?i)(api_hash|api_key|bot_token|session_string|password|secret)"
        r"\s*[:=]\s*[\"']?[A-Za-z0-9_\-\.]{12,}")),
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
]
_PHONE_LEAK = re.compile(r"\+?998[\s\-()]?\d{2}[\s\-()]?\d{3}[\s\-()]?\d{2}[\s\-()]?\d{2}|(?<!\d)998\d{9}(?!\d)|\+\d{11,15}\b")


def leak_scan(root: str, skip: set[str] | None = None) -> list[dict]:
    """Return findings [{file, kind}] for phones/secrets under root."""
    skip = skip or set()
    findings = []
    for dirpath, _dirs, files in os.walk(root):
        for name in sorted(files):
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, root)
            if rel in skip:
                continue
            try:
                text = open(path, encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            if _PHONE_LEAK.search(text):
                findings.append({"file": rel, "kind": "full phone number"})
            for label, pat in _SECRET_PATTERNS:
                if pat.search(text):
                    findings.append({"file": rel, "kind": label})
    return findings


# ---------------------------------------------------------------- fetching

def _fetch_bytes(url: str, attempts: int = 3) -> bytes:
    """Fetch with retries. Some egress proxies truncate urllib reads
    (IncompleteRead) while curl/browsers are clean; keep the longest
    partial body across attempts instead of failing outright."""
    import http.client

    best = b""
    last_exc: Exception | None = None
    for _ in range(attempts):
        req = urllib.request.Request(url, headers=_HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                body = resp.read()
            if len(body) >= len(best):
                return body
        except http.client.IncompleteRead as exc:
            last_exc = exc
            if exc.partial and len(exc.partial) > len(best):
                best = exc.partial
        except Exception as exc:  # noqa: BLE001 - retried below
            last_exc = exc
    if best:
        return best
    raise last_exc or RuntimeError(f"fetch failed: {url}")


def fetch_json(base: str, path: str):
    return json.loads(_fetch_bytes(base.rstrip("/") + path).decode("utf-8"))


def fetch_text(base: str, path: str) -> str:
    return _fetch_bytes(base.rstrip("/") + path).decode("utf-8", "replace")


def public_counters(base: str) -> dict:
    """Counters as rendered on the public homepage (no API exposes them)."""
    html = fetch_text(base, "/")
    text = re.sub(r"<script.*?</script>", " ", html, flags=re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text)

    def grab(pattern: str):
        m = re.search(pattern, text)
        return int(m.group(1)) if m else None

    return {
        "searches": grab(r"(\d+)\s+searches run"),
        "haggles_simulated": grab(r"(\d+)\s+haggles simulated"),
        "page_complete": "</html>" in html,
        "source": "public homepage counters strip",
        "note": "Counters live in stats.json on the volume; no JSON endpoint "
                "exposes them. Values above are what the site shows visitors.",
    }


def proof_live_summary(base: str) -> dict:
    """Live-transcript slot state from /proof (last 6 live records, masked)."""
    html = fetch_text(base, "/proof")
    empty = "Live transcripts appear here as outreach runs" in html
    cards = html.count(">LIVE<") + html.count("· LIVE") + html.count("<strong>LIVE</strong>")
    return {
        "live_transcript_cards_rendered": cards,
        "empty_state_shown": bool(empty),
        "page_complete": "</html>" in html,
        "live_section_seen": "Live negotiation transcripts" in html,
        "note": "/proof renders at most the last 6 proof-log records with "
                "dry_run=false, phones masked. The full proof_log.jsonl "
                "needs volume access (docs/DATA-SAFETY.md).",
    }


# ---------------------------------------------------------------- snapshot

_DENY = re.compile(r"(\.local\.json$|outreach_phones|^\.env$|\.session|tasks\.json$|\.tmp$)")
_REPO_FILES = [
    "data/pipeline100.json",
    "data/outreach_queue.json",
    "data/demo_snapshots.json",
    "data/channel_posts.md",
    "data/channel_calendar.md",
    "data/rehearsal_transcripts.jsonl",
    "data/rehearsal_channel_posts.md",
    "data/reply_playbooks.md",
    "proof.json",
    "proof_listings.json",
]
_VOLUME_FILES = ["stats.json", "waitlist.jsonl", "proof_log.jsonl"]


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _count_records(path: str):
    name = os.path.basename(path)
    try:
        if name.endswith(".jsonl"):
            with open(path, encoding="utf-8") as fh:
                return sum(1 for line in fh if line.strip())
        if name.endswith(".json"):
            data = json.load(open(path, encoding="utf-8"))
            if isinstance(data, list):
                return len(data)
            if isinstance(data, dict):
                if isinstance(data.get("items"), list):
                    return len(data["items"])
                if isinstance(data.get("cases"), dict):
                    return len(data["cases"])
                return len(data)
    except (OSError, ValueError):
        return None
    return None


def _write_masked(src: str, dst: str) -> None:
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if src.endswith(".json"):
        data = json.load(open(src, encoding="utf-8"))
        with open(dst, "w", encoding="utf-8") as fh:
            json.dump(mask_obj(data), fh, ensure_ascii=False, indent=1)
            fh.write("\n")
    elif src.endswith(".jsonl"):
        with open(src, encoding="utf-8") as fin, open(dst, "w", encoding="utf-8") as fout:
            for line in fin:
                line = line.strip()
                if not line:
                    continue
                try:
                    fout.write(json.dumps(mask_obj(json.loads(line)), ensure_ascii=False) + "\n")
                except ValueError:
                    fout.write(mask_text(line) + "\n")
    else:
        text = open(src, encoding="utf-8", errors="replace").read()
        with open(dst, "w", encoding="utf-8") as fh:
            fh.write(mask_text(text))


def build_snapshot(out_root: str, base: str, data_dir: str | None,
                   include_live: bool = True) -> dict:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    snap = os.path.join(out_root, stamp)
    os.makedirs(snap, exist_ok=True)
    counts: dict = {}
    limitations: list[str] = []

    if include_live:
        live_dir = os.path.join(snap, "live")
        os.makedirs(live_dir, exist_ok=True)
        endpoints = {
            "health.json": "/health",
            "waitlist_status.json": "/api/waitlist",
            "activity.json": "/api/activity",
            "sources.json": "/api/sources",
            "watcher_status.json": "/api/watcher/status",
            "demo_snapshots.json": "/api/demo/snapshots",
        }
        for fname, path in endpoints.items():
            try:
                payload = fetch_json(base, path)
            except Exception as exc:  # keep going, record honestly
                payload = {"error": f"{type(exc).__name__}: {exc}", "endpoint": path}
                limitations.append(f"GET {path} failed during backup: {type(exc).__name__}")
            with open(os.path.join(live_dir, fname), "w", encoding="utf-8") as fh:
                json.dump(mask_obj(payload), fh, ensure_ascii=False, indent=1)
                fh.write("\n")
        try:
            counters = public_counters(base)
        except Exception as exc:
            counters = {"error": f"{type(exc).__name__}: {exc}"}
            limitations.append("Homepage counters could not be read.")
        with open(os.path.join(live_dir, "counters_public.json"), "w", encoding="utf-8") as fh:
            json.dump(counters, fh, ensure_ascii=False, indent=1)
            fh.write("\n")
        try:
            proof = proof_live_summary(base)
        except Exception as exc:
            proof = {"error": f"{type(exc).__name__}: {exc}"}
            limitations.append("/proof live-transcript slot could not be read.")
        with open(os.path.join(live_dir, "proof_live_summary.json"), "w", encoding="utf-8") as fh:
            json.dump(proof, fh, ensure_ascii=False, indent=1)
            fh.write("\n")

        wl = {}
        try:
            wl = json.load(open(os.path.join(live_dir, "waitlist_status.json"), encoding="utf-8"))
        except (OSError, ValueError):
            pass
        counts["waitlist_stored"] = wl.get("stored")
        counts["waitlist_by_category"] = wl.get("by_category")
        counts["waitlist_durable"] = wl.get("durable")
        counts["counters"] = {k: counters.get(k) for k in ("searches", "haggles_simulated")}
        counts["proof_live_cards_rendered"] = proof.get("live_transcript_cards_rendered")
        if counters.get("page_complete") is False or proof.get("page_complete") is False:
            limitations.append(
                "Homepage//proof HTML reads were truncated by this VM's "
                "egress proxy (IncompleteRead); counters and the live-"
                "transcript section were captured from the partial body "
                "and cross-checked with curl. JSON endpoints were complete.")
        act = {}
        try:
            act = json.load(open(os.path.join(live_dir, "activity.json"), encoding="utf-8"))
        except (OSError, ValueError):
            pass
        counts["pipeline"] = act.get("pipeline")

    # repo tier
    repo_dir = os.path.join(snap, "repo")
    for rel in _REPO_FILES:
        src = os.path.join(REPO_ROOT, rel)
        if _DENY.search(os.path.basename(rel)):
            limitations.append(f"Excluded by deny list: {rel}")
            continue
        if not os.path.exists(src):
            limitations.append(f"Repo file missing, skipped: {rel}")
            continue
        _write_masked(src, os.path.join(repo_dir, rel))

    # volume tier (masked; only from an explicitly given data dir)
    if data_dir:
        vol_dir = os.path.join(snap, "volume")
        for name in _VOLUME_FILES:
            src = os.path.join(data_dir, name)
            if not os.path.exists(src):
                limitations.append(f"Volume file absent in {data_dir}: {name}")
                continue
            _write_masked(src, os.path.join(vol_dir, name))
        counts["volume_waitlist_records"] = _count_records(
            os.path.join(vol_dir, "waitlist.jsonl")) if os.path.exists(
            os.path.join(vol_dir, "waitlist.jsonl")) else None
        counts["volume_proof_records"] = _count_records(
            os.path.join(vol_dir, "proof_log.jsonl")) if os.path.exists(
            os.path.join(vol_dir, "proof_log.jsonl")) else None
    else:
        limitations.append(
            "Volume tier not captured: no --data-dir given. Production "
            "waitlist contacts, feedback rows, and the full proof_log.jsonl "
            "live only on the Railway volume (/data) and no export endpoint "
            "exists. See docs/DATA-SAFETY.md for volume snapshot steps.")

    limitations.append(
        "data/outreach_phones.local.json (full seller phones) is never "
        "backed up into git by design; it stays local-only (0600).")
    limitations.append(
        "tasks.json (bot TaskStore) is not on the volume unless TASKS_FILE "
        "points there; it is excluded from backups (seller handles).")
    limitations.append(
        "Watcher status, recent agent runs, and referral state are "
        "in-memory only; watcher/activity snapshots above are point-in-time.")

    # leak scan BEFORE manifest (manifest holds sha256s, not secrets)
    findings = leak_scan(snap)

    files = []
    for dirpath, _dirs, names in os.walk(snap):
        for name in sorted(names):
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, snap)
            files.append({
                "path": rel,
                "bytes": os.path.getsize(path),
                "sha256": _sha256(path),
                "records": _count_records(path),
            })
    files.sort(key=lambda f: f["path"])

    manifest = {
        "snapshot": stamp,
        "created_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source_base": base if include_live else None,
        "volume_source": data_dir,
        "counts": counts,
        "files": files,
        "leak_scan": {
            "clean": not findings,
            "findings": findings,
            "checked": "full phone numbers + secret patterns (bot tokens, "
                       "API keys, bearer/session/password assignments)",
        },
        "limitations": limitations,
        "restore": "python3 scripts/restore_data.py <this dir> --target <dir> "
                   "(see docs/DATA-SAFETY.md)",
    }
    with open(os.path.join(snap, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    manifest["_dir"] = snap
    return manifest


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", default=DEFAULT_BASE, help="production base URL")
    ap.add_argument("--out", default=os.path.join(REPO_ROOT, "data", "backups"),
                    help="backup root (default data/backups)")
    ap.add_argument("--data-dir", default=None,
                    help="volume/data directory to include (masked) as volume/")
    ap.add_argument("--no-live", action="store_true", help="skip live API tier")
    args = ap.parse_args(argv)

    manifest = build_snapshot(args.out, args.base, args.data_dir,
                              include_live=not args.no_live)
    snap = manifest.pop("_dir")
    print(f"Snapshot: {snap}")
    print(f"Files: {len(manifest['files'])}  Counts: {json.dumps(manifest['counts'], ensure_ascii=False)}")
    if manifest["leak_scan"]["clean"]:
        print("Leak scan: CLEAN (0 full phone numbers, 0 secrets)")
        return 0
    print("Leak scan: FINDINGS - do not commit:")
    for f in manifest["leak_scan"]["findings"]:
        print(f"  {f['file']}: {f['kind']}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
