"""Savdo Coins referral rules (demo loyalty layer).

Coins are demo points. They are not money, have no cash value, and
cannot be withdrawn or exchanged. This module is pure logic: no I/O,
no network, no secrets. Callers own persistence of the state dict.

Rewards:
- Invitee welcome: +30 coins when an invite is accepted.
- Inviter: +50 coins when the invitee completes their first search.
- Inviter: +100 coins when the invitee gets their first deal. A deal
  may be simulated or live; the label is recorded on the event and
  both count, but reports must keep the label attached.

Anti-abuse:
- No self-referral (inviter == invitee earns nothing).
- One reward chain per invitee identity: the first inviter to claim
  an invitee_key (a hash of the invitee's device or contact, computed
  by the caller; never store a raw phone or device id here) owns the
  chain. A second inviter for the same key earns nothing, and the
  invitee welcome is granted once per key.
- Inviter cap: at most 20 rewarded invitees per calendar month. Past
  the cap the inviter earns 0 for that invitee; the invitee still
  gets their one-time welcome.
- Duplicate events are idempotent: a second first_search or
  first_deal for the same invitee earns 0.

State shape (plain dict, JSON-serializable):
{
  "users": {user_id: {"coins": int, "invited_by": user_id | None,
                      "invitee_key": str | None,
                      "first_search_done": bool,
                      "first_deal_done": bool,
                      "first_deal_label": "simulated" | "live" | None,
                      "rewarded_invitees": {month: [invitee_id, ...]}}},
  "claimed_invitee_keys": {invitee_key: invitee_id},
  "welcomed_invitee_keys": [invitee_key, ...],
}
"""

import copy
import hashlib

WELCOME_COINS = 30
FIRST_SEARCH_COINS = 50
FIRST_DEAL_COINS = 100
MONTHLY_REWARDED_INVITE_CAP = 20

_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def make_invite_code(user_id: str) -> str:
    """Deterministic short invite code for a user.

    The code is attribution only, not a secret: it is derived from a
    hash of the user id so the same user always gets the same code.
    """
    digest = hashlib.sha256(f"savdo-invite:{user_id}".encode("utf-8")).digest()
    chars = "".join(_CODE_ALPHABET[b % len(_CODE_ALPHABET)] for b in digest[:6])
    return f"SAVDO-{chars}"


def empty_state() -> dict:
    return {"users": {}, "claimed_invitee_keys": {}, "welcomed_invitee_keys": []}


def _user(state: dict, user_id: str) -> dict:
    return state["users"].setdefault(user_id, {
        "coins": 0,
        "invited_by": None,
        "invitee_key": None,
        "first_search_done": False,
        "first_deal_done": False,
        "first_deal_label": None,
        "rewarded_invitees": {},
    })


def _month_of(event: dict) -> str:
    month = event.get("month") or str(event.get("date", ""))[:7]
    return month or "current"


def _grant(state: dict, delta: dict, user_id: str, coins: int) -> None:
    if coins:
        _user(state, user_id)["coins"] += coins
        delta[user_id] = delta.get(user_id, 0) + coins


def _inviter_reward_allowed(state: dict, inviter_id: str, invitee_id: str,
                            month: str) -> bool:
    """True if this inviter may still earn for this invitee this month.

    An invitee already counted in the inviter's month list keeps
    earning (search then deal); a new invitee beyond the cap does not.
    """
    rewarded = _user(state, inviter_id)["rewarded_invitees"].setdefault(month, [])
    if invitee_id in rewarded:
        return True
    if len(rewarded) >= MONTHLY_REWARDED_INVITE_CAP:
        return False
    rewarded.append(invitee_id)
    return True


def record_event(state: dict, event: dict) -> tuple[dict, dict]:
    """Apply one referral event. Returns (new_state, coins_delta).

    coins_delta maps user_id -> coins granted by this event (empty
    when nothing was earned). The input state is not mutated.

    Event types:
    - {"type": "invite_accepted", "inviter_id", "invitee_id",
       "invitee_key", "month" | "date"}
    - {"type": "first_search", "user_id", "month" | "date"}
    - {"type": "first_deal", "user_id", "label": "simulated"|"live",
       "month" | "date"}
    Unknown event types grant nothing.
    """
    new_state = copy.deepcopy(state) if state else empty_state()
    new_state.setdefault("users", {})
    new_state.setdefault("claimed_invitee_keys", {})
    new_state.setdefault("welcomed_invitee_keys", [])
    delta: dict = {}
    month = _month_of(event)
    kind = event.get("type")

    if kind == "invite_accepted":
        inviter_id = event.get("inviter_id")
        invitee_id = event.get("invitee_id")
        invitee_key = event.get("invitee_key")
        if not inviter_id or not invitee_id or not invitee_key:
            return new_state, delta
        if inviter_id == invitee_id:
            return new_state, delta  # no self-referral
        claimed_by = new_state["claimed_invitee_keys"].get(invitee_key)
        if claimed_by is not None and claimed_by != invitee_id:
            return new_state, delta  # key already owned by another invitee
        invitee = _user(new_state, invitee_id)
        if invitee["invited_by"] is not None:
            return new_state, delta  # chain already claimed by an inviter
        new_state["claimed_invitee_keys"][invitee_key] = invitee_id
        invitee["invited_by"] = inviter_id
        invitee["invitee_key"] = invitee_key
        if invitee_key not in new_state["welcomed_invitee_keys"]:
            new_state["welcomed_invitee_keys"].append(invitee_key)
            _grant(new_state, delta, invitee_id, WELCOME_COINS)
        return new_state, delta

    if kind in ("first_search", "first_deal"):
        user_id = event.get("user_id")
        if not user_id:
            return new_state, delta
        user = _user(new_state, user_id)
        if kind == "first_search":
            if user["first_search_done"]:
                return new_state, delta
            user["first_search_done"] = True
            coins = FIRST_SEARCH_COINS
        else:
            if user["first_deal_done"]:
                return new_state, delta
            user["first_deal_done"] = True
            label = event.get("label")
            user["first_deal_label"] = label if label in ("simulated", "live") else "simulated"
            coins = FIRST_DEAL_COINS
        inviter_id = user["invited_by"]
        if inviter_id and inviter_id != user_id:
            if _inviter_reward_allowed(new_state, inviter_id, user_id, month):
                _grant(new_state, delta, inviter_id, coins)
        return new_state, delta

    return new_state, delta


_RULES = {
    "en": (
        "Savdo Coins referral rules. Invite a friend with your code: "
        "your friend gets +30 coins as a welcome. You get +50 coins "
        "when your friend completes their first search, and +100 coins "
        "when your friend gets their first deal (simulated deals are "
        "labeled simulation, live deals are labeled LIVE). One reward "
        "chain per person: inviting yourself earns nothing, and a "
        "person can be rewarded through only one inviter. At most 20 "
        "rewarded invites per month. Savdo Coins are demo points, "
        "not money: they have no cash value and cannot be withdrawn "
        "or exchanged."
    ),
    "uz": (
        "Savdo Coins taklif qoidalari. Do'stingizni kodingiz bilan "
        "taklif qiling: do'stingiz xush kelibsiz bonusi sifatida +30 coin "
        "oladi. Do'stingiz birinchi qidiruvni tugatganda siz +50 coin, "
        "birinchi kelishuvga erishganda +100 coin olasiz (simulyatsiya "
        "kelishuvlari SIMULYATSIYA, jonli kelishuvlar LIVE deb "
        "belgilanadi). Har bir odam uchun bitta mukofot zanjiri: "
        "o'zingizni taklif qilish hech narsa bermaydi, bitta odam "
        "faqat bitta taklif qiluvchi orqali mukofotlanadi. Oyiga eng "
        "ko'p 20 ta mukofotlangan taklif. Savdo Coins demo ballar, "
        "pul emas: ularning naqd qiymati yo'q, ularni yechib olish "
        "yoki almashtirish mumkin emas."
    ),
    "ru": (
        "Правила приглашений Savdo Coins. Пригласите друга по своему "
        "коду: друг получит +30 монет как приветственный бонус. Вы "
        "получите +50 монет, когда друг завершит первый поиск, и "
        "+100 монет, когда друг получит первую сделку (симуляции "
        "помечаются SIMULYATSIYA, живые сделки помечаются LIVE). Одна "
        "цепочка наград на человека: приглашение самого себя ничего "
        "не даёт, а человек может быть награждён только через одного "
        "пригласившего. Не более 20 награждённых приглашений в "
        "месяц. Savdo Coins это демо-баллы, не деньги: у них нет "
        "денежной ценности, их нельзя вывести или обменять."
    ),
}


def rules_text(lang: str = "en") -> str:
    """Referral rules in uz, ru, or en (falls back to en)."""
    return _RULES.get((lang or "en").lower(), _RULES["en"])
