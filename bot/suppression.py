"""Persistent seller suppression list (round 5 deepening).

A seller who opts out (STOP / "kerak emas" / "не пишите" / ...) must
never be contacted again, across conversations, batches, and restarts.
Before this module the opt-out only closed the current conversation;
the next batch could message the same seller again.

Storage: one JSON object per line in suppression.jsonl under
SAVDO_DATA_DIR (the Railway volume in production). Records hold only
SHA-256 hashes of the normalized phone / username, never raw values,
so the file is safe to back up and to scan.

    {"ts": "...", "kind": "phone"|"username", "sha256": "...",
     "reason": "opt_out"}

Path resolution: $SAVDO_SUPPRESSION_PATH, else
$SAVDO_DATA_DIR/suppression.jsonl, else ./data/suppression.jsonl.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone

from bot.phones import normalize_phone


def suppression_path() -> str:
    explicit = os.environ.get("SAVDO_SUPPRESSION_PATH", "").strip()
    if explicit:
        return explicit
    base = os.environ.get("SAVDO_DATA_DIR", "").strip() or os.path.join(
        os.getcwd(), "data")
    return os.path.join(base, "suppression.jsonl")


def _phone_hash(phone: str | None) -> str | None:
    normalized = normalize_phone(phone) if phone else None
    if not normalized:
        return None
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _username_hash(username: str | None) -> str | None:
    if not username:
        return None
    clean = username.strip().lstrip("@").lower()
    if not clean:
        return None
    return hashlib.sha256(clean.encode("utf-8")).hexdigest()


def load_suppressions(path: str | None = None) -> set[tuple[str, str]]:
    """Return {(kind, sha256)}; missing/corrupt lines never raise."""
    path = path or suppression_path()
    found: set[tuple[str, str]] = set()
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                kind = rec.get("kind")
                digest = rec.get("sha256")
                if kind in ("phone", "username") and digest:
                    found.add((kind, digest))
    except FileNotFoundError:
        pass
    return found


def is_suppressed(phone: str | None = None, username: str | None = None,
                  path: str | None = None) -> bool:
    entries = load_suppressions(path)
    phone_digest = _phone_hash(phone)
    if phone_digest and ("phone", phone_digest) in entries:
        return True
    username_digest = _username_hash(username)
    if username_digest and ("username", username_digest) in entries:
        return True
    return False


def add_suppression(phone: str | None = None, username: str | None = None,
                    reason: str = "opt_out",
                    path: str | None = None) -> list[str]:
    """Record suppression for phone and/or username. Returns kinds added.

    Idempotent: an already-suppressed identity is not written twice.
    """
    path = path or suppression_path()
    existing = load_suppressions(path)
    ts = datetime.now(timezone.utc).isoformat()
    added: list[str] = []
    records = []
    for kind, digest in (("phone", _phone_hash(phone)),
                         ("username", _username_hash(username))):
        if digest and (kind, digest) not in existing:
            records.append({"ts": ts, "kind": kind, "sha256": digest,
                            "reason": reason})
            added.append(kind)
    if records:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            for rec in records:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return added
