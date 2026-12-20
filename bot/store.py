"""Haggle tasks: one buyer request = one task = one seller chat.

Persisted to a local JSON file (gitignored). For the hackathon this is
enough. Roadmap: move to Postgres/Supabase via DATABASE_URL; the hook
below reads the variable so the swap is a one-class change later.
"""

from __future__ import annotations

import json
import os
import time
import uuid
from dataclasses import asdict, dataclass, field
from enum import Enum


class TaskStatus(Enum):
    PENDING = "PENDING"            # created, seller chat not started yet
    NEGOTIATING = "NEGOTIATING"    # haggling in progress
    ACCEPTED = "ACCEPTED"          # deal at or under buyer max
    WALKED_AWAY = "WALKED_AWAY"    # seller stayed above max, bot left politely
    FILTER_FAIL = "FILTER_FAIL"    # characteristics broke the request; exited before haggle
    HANDOFF = "HANDOFF"            # seller asked something only the buyer can answer
    CANCELLED = "CANCELLED"        # buyer cancelled

    @property
    def is_open(self) -> bool:
        return self in (TaskStatus.PENDING, TaskStatus.NEGOTIATING)


@dataclass
class HaggleTask:
    buyer_id: int
    item: str
    max_price: int
    seller: str                      # @username or t.me link
    lang: str = "uz"                 # "uz", "ru", or "auto"
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    status: TaskStatus = TaskStatus.PENDING
    best_seller_price: int | None = None
    agreed_price: int | None = None
    handoff_question: str | None = None
    transcript: list = field(default_factory=list)  # [("bot"|"seller"|"ping", text)]
    created_at: float = field(default_factory=time.time)
    # Deck alignment: structured buyer request + source listing.
    request: dict = field(default_factory=dict)   # BuyerRequest.to_dict()
    listing_text: str = ""                        # listing text the task came from
    listing_price: int | None = None              # seller ask, UZS
    paid: bool = False                            # demo payment done (contact revealed)
    opted_out: bool = False                       # seller said stop; suppression applies

    def to_dict(self) -> dict:
        data = asdict(self)
        data["status"] = self.status.value
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "HaggleTask":
        data = dict(data)
        data["status"] = TaskStatus(data["status"])
        return cls(**data)


class TaskStore:
    def __init__(self, path: str = "tasks.json"):
        self.path = path
        self.tasks: dict[str, HaggleTask] = {}
        self._load()

    @classmethod
    def from_env(cls) -> "TaskStore":
        """JSON store for now; DATABASE_URL (Supabase/Postgres) is a
        documented roadmap hook, not yet wired."""
        if os.environ.get("DATABASE_URL"):
            print("DATABASE_URL is set but the Postgres store is not "
                  "implemented yet; using the JSON task store.")
        return cls(os.environ.get("TASKS_FILE", "tasks.json"))

    def _load(self):
        if os.path.exists(self.path):
            with open(self.path, encoding="utf-8") as fh:
                for raw in json.load(fh):
                    task = HaggleTask.from_dict(raw)
                    self.tasks[task.id] = task

    def save(self):
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump([t.to_dict() for t in self.tasks.values()], fh, ensure_ascii=False, indent=2)

    def create(self, buyer_id: int, item: str, max_price: int, seller: str, lang: str = "uz",
               request: dict | None = None, listing_text: str = "",
               listing_price: int | None = None) -> HaggleTask:
        if max_price <= 0:
            raise ValueError("max_price must be positive")
        task = HaggleTask(buyer_id=buyer_id, item=item.strip(), max_price=max_price,
                          seller=seller.strip(), lang=lang,
                          request=request or {}, listing_text=listing_text,
                          listing_price=listing_price)
        self.tasks[task.id] = task
        self.save()
        return task

    def get(self, task_id: str) -> HaggleTask | None:
        return self.tasks.get(task_id)

    def for_buyer(self, buyer_id: int) -> list[HaggleTask]:
        return sorted(
            (t for t in self.tasks.values() if t.buyer_id == buyer_id),
            key=lambda t: t.created_at,
        )

    def cancel(self, task_id: str, buyer_id: int) -> HaggleTask | None:
        task = self.tasks.get(task_id)
        if task is None or task.buyer_id != buyer_id or not task.status.is_open:
            return None
        task.status = TaskStatus.CANCELLED
        self.save()
        return task
