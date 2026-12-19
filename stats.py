"""Honest usage counters, waitlist, and feedback storage.

Everything lives in one JSON file (SAVDO_DATA_DIR/stats.json, default
./data/stats.json). Counters only ever increment on real events:
a search actually run, a haggle actually simulated, a waitlist entry
actually submitted. Nothing is seeded with invented numbers.

On Railway the filesystem is ephemeral, so counters reset on
redeploy. That is acceptable and stated on the site.
"""

from __future__ import annotations

import json
import os
import threading
import time

_LOCK = threading.Lock()


def _path() -> str:
    base = os.environ.get("SAVDO_DATA_DIR", "").strip() or os.path.join(os.getcwd(), "data")
    os.makedirs(base, exist_ok=True)
    return os.path.join(base, "stats.json")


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
        out["waitlist"] = len(data["waitlist"])
        out["feedback"] = len(data["feedback"])
        return out


def add_waitlist(contact: str, name: str = "") -> tuple[int, bool]:
    """Add a waitlist entry. Returns (total, added). Dedupes by contact."""
    contact = (contact or "").strip()
    if not contact:
        raise ValueError("contact is required (Telegram username or email)")
    with _LOCK:
        data = _load()
        known = {e["contact"].lower() for e in data["waitlist"]}
        if contact.lower() in known:
            return len(data["waitlist"]), False
        data["waitlist"].append(
            {"contact": contact, "name": (name or "").strip(), "ts": int(time.time())}
        )
        _save(data)
        return len(data["waitlist"]), True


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
