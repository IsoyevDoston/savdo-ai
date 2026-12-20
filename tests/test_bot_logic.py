"""Bot logic tests: store, seller conversation, buyer formatting.

No Telegram connection needed: the transport (Telethon) is wired in
bot/main.py, everything here is pure logic.
Run: pytest tests/  (or python3 tests/test_bot_logic.py)
"""

import contextlib
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from bot.buyer_bot import format_task, parse_max_price_input
from bot.seller import SellerConversation, buyer_ping_text, normalize_seller_target
from bot.store import TaskStatus, TaskStore
from engine import State


@contextlib.contextmanager
def _fee_env(mode):
    """Run with FEE_MODE set to `mode` (None = unset, the default)."""
    old = os.environ.get("FEE_MODE")
    if mode is None:
        os.environ.pop("FEE_MODE", None)
    else:
        os.environ["FEE_MODE"] = mode
    try:
        yield
    finally:
        if old is None:
            os.environ.pop("FEE_MODE", None)
        else:
            os.environ["FEE_MODE"] = old


def make_store():
    fd, path = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    os.unlink(path)
    return TaskStore(path), path


def test_normalize_seller_target():
    assert normalize_seller_target("@seller") == "seller"
    assert normalize_seller_target("t.me/seller") == "seller"
    assert normalize_seller_target("https://t.me/seller?start=1") == "seller"


def test_parse_max_price_input():
    assert parse_max_price_input("3500000") == 3_500_000
    assert parse_max_price_input("3 500 000") == 3_500_000
    assert parse_max_price_input("3.5 mln") == 3_500_000
    assert parse_max_price_input("bilmayman") is None


def test_store_create_cancel_persist():
    store, path = make_store()
    task = store.create(buyer_id=42, item="iPhone 13", max_price=3_500_000, seller="@seller")
    assert task.status is TaskStatus.PENDING
    assert store.cancel(task.id, buyer_id=999) is None  # not the owner
    assert store.cancel(task.id, buyer_id=42).status is TaskStatus.CANCELLED
    reloaded = TaskStore(path)
    assert reloaded.get(task.id).status is TaskStatus.CANCELLED


def test_seller_conversation_closes_deal():
    store, _ = make_store()
    task = store.create(buyer_id=42, item="iPhone 13", max_price=3_500_000, seller="@seller", lang="uz")
    conv = SellerConversation(task)
    # Human voice layer: casual greeting, same opening question.
    assert "Salom" in conv.opening_message()
    assert task.status is TaskStatus.NEGOTIATING

    action = conv.on_seller_message("Narxi 4 600 000")
    assert action.reply_to_seller and "2 625 000" in action.reply_to_seller

    # A sub-budget counter is haggled, not accepted on the spot
    # (judge simulation Dec 20): the engine counters halfway, the
    # seller takes that offer, and the deal closes below 3.4 mln.
    action = conv.on_seller_message("Mayli, 3 400 000 ga beraman")
    assert action.state is State.CONCEDE
    assert action.reply_to_seller and "3 062 500" in action.reply_to_seller

    action = conv.on_seller_message("Kelishdik, 3 062 500")
    assert action.state is State.ACCEPT
    assert task.status is TaskStatus.ACCEPTED
    assert task.agreed_price == 3_062_500
    assert conv.done
    # Fee-off (default): deal card shows the contact directly, with
    # savings and no commission segment or PAY instruction.
    with _fee_env("off"):
        ping = buyer_ping_text(task, action)
        assert "Deal:" in ping and "@seller" in ping
        assert "Savings" in ping and "free for buyers" in ping
        assert "commission" not in ping.lower() and "10%" not in ping
        assert "PAY" not in ping and "hidden" not in ping.lower()


def test_buyer_ping_fee_on_hidden_until_paid():
    store, _ = make_store()
    task = store.create(buyer_id=42, item="iPhone 13", max_price=3_500_000, seller="@seller", lang="en")
    task.listing_price = 4_600_000
    task.agreed_price = 3_400_000
    task.status = TaskStatus.ACCEPTED
    with _fee_env("on"):
        ping = buyer_ping_text(task, None)
        assert "hidden until payment" in ping and "Reply PAY" in ping
        assert "commission (10%) 120 000" in ping
        assert "@seller" not in ping
        task.paid = True
        ping = buyer_ping_text(task, None)
        assert "@seller" in ping and "Contact revealed" in ping
        task.status = TaskStatus.FILTER_FAIL
        assert "No commission." in buyer_ping_text(task, None)
    with _fee_env("off"):
        task.paid = False
        task.status = TaskStatus.ACCEPTED
        ping = buyer_ping_text(task, None)
        assert "@seller" in ping and "Savings 1 200 000." in ping
        assert "commission" not in ping.lower() and "PAY" not in ping
        task.status = TaskStatus.FILTER_FAIL
        ping = buyer_ping_text(task, None)
        assert "free for buyers" in ping
        assert "commission" not in ping.lower()


def test_seller_conversation_handoff_on_delivery():
    store, _ = make_store()
    task = store.create(buyer_id=42, item="iPhone 13", max_price=3_500_000, seller="@seller", lang="uz")
    conv = SellerConversation(task)
    conv.opening_message()
    action = conv.on_seller_message("Yetkazib berish bormi?")
    assert action.state is State.HANDOFF
    assert action.reply_to_seller is None
    assert task.status is TaskStatus.HANDOFF
    assert task.handoff_question == "Yetkazib berish bormi?"


def test_seller_conversation_auto_language_russian():
    store, _ = make_store()
    task = store.create(buyer_id=42, item="Cobalt", max_price=105_000_000, seller="@seller", lang="auto")
    conv = SellerConversation(task)
    conv.opening_message()
    action = conv.on_seller_message("Цена 125 000 000")
    assert action.reply_to_seller and "Отдадите" in action.reply_to_seller


def test_format_task_shows_state():
    store, _ = make_store()
    task = store.create(buyer_id=42, item="1-room rent", max_price=5_000_000, seller="t.me/landlord")
    text = format_task(task)
    assert task.id in text and "1-room rent" in text and "@landlord" in text


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items()) if name.startswith("test_")]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"PASS {name}")
        except AssertionError as exc:
            failed += 1
            print(f"FAIL {name}: {exc}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
