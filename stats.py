"""Honest usage counters, waitlist, and feedback storage.

Counters and feedback live in SAVDO_DATA_DIR/stats.json (default
./data/stats.json). The waitlist appends one JSON line per entry to
SAVDO_DATA_DIR/waitlist.jsonl (default ./data/waitlist.jsonl), so
entries survive process restarts and are easy to export. Counters
only ever increment on real events: a search actually run, a haggle
actually simulated, a waitlist entry actually submitted. Nothing is
seeded with invented numbers.

On Railway the filesystem is ephemeral unless a volume is mounted
at SAVDO_DATA_DIR, so demo storage can reset on redeploy. That is
stated honestly on the site and in the waitlist API response.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from datetime import datetime, timezone

_LOCK = threading.Lock()

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")
_TELEGRAM_RE = re.compile(r"^@?[A-Za-z0-9_]{5,32}$")
_PHONE_RE = re.compile(r"^\+?\d{9,15}$")
_CATEGORIES = ("car", "phone", "rent", "realestate", "other", "")

_DETAIL_KEYS = ("city", "district", "rooms", "area_m2_min", "floor",
                "building", "budget_usd", "must_haves", "notes")


def data_dir() -> str:
    base = os.environ.get("SAVDO_DATA_DIR", "").strip() or os.path.join(os.getcwd(), "data")
    os.makedirs(base, exist_ok=True)
    return base


def _path() -> str:
    return os.path.join(data_dir(), "stats.json")


def waitlist_path() -> str:
    return os.path.join(data_dir(), "waitlist.jsonl")


def _load() -> dict:
    try:
        with open(_path(), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    data.setdefault("counters", {"searches": 0, "haggles": 0, "demo_runs": 0})
    data.setdefault("waitlist", [])
    data.setdefault("feedback", [])
    return data


def _save(data: dict) -> None:
    tmp = _path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _path())


def bump(name: str, amount: int = 1) -> int:
    with _LOCK:
        data = _load()
        data["counters"][name] = int(data["counters"].get(name, 0)) + int(amount)
        _save(data)
        return data["counters"][name]


def counters() -> dict:
    with _LOCK:
        data = _load()
        out = dict(data["counters"])
        out["waitlist"] = len(_waitlist_entries(data))
        out["feedback"] = len(data["feedback"])
        return out


def validate_contact(contact: str) -> tuple[str, str]:
    """Validate a waitlist contact. Returns (kind, normalized).

    Accepts an email, a Telegram username (@name or t.me/name), or a
    phone number (+998...). Raises ValueError with a human hint.
    """
    raw = (contact or "").strip()
    if not raw:
        raise ValueError("contact is required: Telegram username, email, or phone")
    if len(raw) > 120:
        raise ValueError("contact is too long")
    low = raw.lower()
    if low.startswith("https://t.me/") or low.startswith("t.me/"):
        raw = "@" + raw.rstrip("/").rsplit("/", 1)[-1]
        low = raw.lower()
    if "@" in raw and not raw.startswith("@"):
        if _EMAIL_RE.match(raw):
            return "email", low
        raise ValueError("that email looks incomplete: check it has @ and a domain like gmail.com")
    if raw.startswith("@") or _TELEGRAM_RE.match(raw):
        name = raw.lstrip("@")
        if _TELEGRAM_RE.match(name):
            return "telegram", "@" + name.lower()
        raise ValueError("Telegram usernames are 5-32 letters, digits or underscores, like @yourname")
    digits = re.sub(r"[\s\-()]", "", raw)
    if _PHONE_RE.match(digits):
        return "phone", digits
    raise ValueError("enter a Telegram username (@yourname), an email, or a phone like +998 90 *** ** 67")


def _waitlist_entries(data: dict | None = None) -> list[dict]:
    """All waitlist entries: waitlist.jsonl plus any legacy stats.json rows.

    Caller must hold _LOCK (or accept a racy read). Dedupe key is the
    normalized contact, lowercased.
    """
    seen: dict[str, dict] = {}
    try:
        with open(waitlist_path(), encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                contact = str(entry.get("contact") or "").strip().lower()
                if contact and contact not in seen:
                    seen[contact] = entry
    except OSError:
        pass
    if data is None:
        data = _load()
    for entry in data.get("waitlist") or []:
        contact = str(entry.get("contact") or "").strip().lower()
        if contact and contact not in seen:
            seen[contact] = entry
    return list(seen.values())


def export_snapshot() -> dict:
    """Full data export for the token-gated /api/export endpoint only.

    Includes waitlist contacts: callers must authenticate first.
    Public surfaces keep using waitlist_status()/counters().
    """
    with _LOCK:
        data = _load()
        return {
            "counters": dict(data["counters"]),
            "waitlist": _waitlist_entries(data),
            "feedback": list(data["feedback"]),
        }


def waitlist_status() -> dict:
    """Public waitlist state: stored count + honest storage note.

    Never returns contacts: the count is public, the list is not.
    """
    with _LOCK:
        entries = _waitlist_entries()
        stored = len(entries)
        by_category: dict = {}
        for e in entries:
            cat = str(e.get("category") or "other")
            by_category[cat] = by_category.get(cat, 0) + 1
    durable = bool(os.environ.get("SAVDO_DATA_DIR", "").strip())
    return {
        "stored": stored,
        "by_category": by_category,
        "storage": "waitlist.jsonl",
        "durable": durable,
        "note": (
            "Entries are stored in waitlist.jsonl on the mounted data volume."
            if durable else
            "Demo storage: entries append to data/waitlist.jsonl and can reset "
            "if the demo server redeploys without a data volume. "
            "We export the list before any redeploy."
        ),
    }


def add_waitlist_entry(contact: str, name: str = "", want: str = "",
                       category: str = "", details: dict | None = None) -> dict:
    """Validate, dedupe and append one waitlist entry.

    Returns {"ok", "added", "duplicate", "kind", "stored", "note"}.
    Raises ValueError on an invalid contact.
    """
    kind, normalized = validate_contact(contact)
    category = (category or "").strip().lower()
    if category not in _CATEGORIES:
        category = "other"
    entry = {
        "contact": normalized,
        "kind": kind,
        "name": (name or "").strip()[:80],
        "want": (want or "").strip()[:160],
        "category": category,
        "ts": int(time.time()),
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    if category == "realestate" and isinstance(details, dict):
        clean = {}
        for key in _DETAIL_KEYS:
            value = details.get(key)
            if isinstance(value, list):
                clean[key] = [str(v).strip()[:40] for v in value if str(v).strip()][:8]
            elif value is not None and str(value).strip():
                clean[key] = str(value).strip()[:120]
        if clean:
            entry["details"] = clean
    with _LOCK:
        entries = _waitlist_entries()
        known = {str(e.get("contact") or "").strip().lower() for e in entries}
        if normalized in known:
            return {"ok": True, "added": False, "duplicate": True, "kind": kind,
                    "stored": len(entries), "note": waitlist_status_note()}
        with open(waitlist_path(), "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
        return {"ok": True, "added": True, "duplicate": False, "kind": kind,
                "stored": len(entries) + 1, "note": waitlist_status_note()}


def waitlist_status_note() -> str:
    durable = bool(os.environ.get("SAVDO_DATA_DIR", "").strip())
    return ("Stored on the data volume (waitlist.jsonl)." if durable else
            "Demo storage (data/waitlist.jsonl): kept on this server and "
            "exported before redeploys; it can reset if the demo server is replaced.")


def add_waitlist(contact: str, name: str = "") -> tuple[int, bool]:
    """Add a waitlist entry. Returns (total, added). Dedupes by contact."""
    result = add_waitlist_entry(contact, name)
    return result["stored"], result["added"]


def add_feedback(rating: int, worked: str = "", confused: str = "") -> int:
    try:
        rating = int(rating)
    except (TypeError, ValueError):
        raise ValueError("rating must be 1-5")
    if rating < 1 or rating > 5:
        raise ValueError("rating must be 1-5")
    with _LOCK:
        data = _load()
        data["feedback"].append(
            {
                "rating": rating,
                "worked": (worked or "").strip()[:500],
                "confused": (confused or "").strip()[:500],
                "ts": int(time.time()),
            }
        )
        _save(data)
        return len(data["feedback"])


def feedback_summary() -> dict:
    with _LOCK:
        data = _load()
        items = data["feedback"]
        avg = round(sum(i["rating"] for i in items) / len(items), 2) if items else None
        return {"count": len(items), "avg_rating": avg}
