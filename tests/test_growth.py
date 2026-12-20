"""Growth readiness tests: referral rules, channel calendar, mentor QA,
and the numbers verifier. Run: python3 tests/test_growth.py

Fully offline. No network, no real phone numbers, nothing sent.
"""

import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from engine import referral

ROOT = os.path.join(os.path.dirname(__file__), "..")


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def accept(state, inviter, invitee, key, month="2026-12"):
    return referral.record_event(state, {
        "type": "invite_accepted", "inviter_id": inviter,
        "invitee_id": invitee, "invitee_key": key, "month": month})


# ------------------------------------------------------------------ referral

def test_invite_code_deterministic_and_shaped():
    code = referral.make_invite_code("user-1")
    assert code == referral.make_invite_code("user-1")
    assert code != referral.make_invite_code("user-2")
    assert re.fullmatch(r"SAVDO-[A-Z0-9]{6}", code), code


def test_welcome_search_deal_math():
    state = referral.empty_state()
    state, delta = accept(state, "inviter", "friend", "key-1")
    assert delta == {"friend": 30}, delta
    state, delta = referral.record_event(state, {
        "type": "first_search", "user_id": "friend", "month": "2026-12"})
    assert delta == {"inviter": 50}, delta
    state, delta = referral.record_event(state, {
        "type": "first_deal", "user_id": "friend", "label": "live",
        "month": "2026-12"})
    assert delta == {"inviter": 100}, delta
    assert state["users"]["inviter"]["coins"] == 150
    assert state["users"]["friend"]["coins"] == 30
    assert state["users"]["friend"]["first_deal_label"] == "live"


def test_simulated_deal_counts_and_keeps_label():
    state = referral.empty_state()
    state, _ = accept(state, "inviter", "friend", "key-1")
    state, delta = referral.record_event(state, {
        "type": "first_deal", "user_id": "friend", "label": "simulated"})
    assert delta == {"inviter": 100}, delta
    assert state["users"]["friend"]["first_deal_label"] == "simulated"


def test_duplicate_events_are_idempotent():
    state = referral.empty_state()
    state, _ = accept(state, "inviter", "friend", "key-1")
    state, _ = accept(state, "inviter", "friend", "key-1")
    state, delta = referral.record_event(state, {
        "type": "first_search", "user_id": "friend"})
    assert delta == {"inviter": 50}
    state, delta = referral.record_event(state, {
        "type": "first_search", "user_id": "friend"})
    assert delta == {}, delta
    state, delta = referral.record_event(state, {
        "type": "first_deal", "user_id": "friend", "label": "live"})
    assert delta == {"inviter": 100}
    state, delta = referral.record_event(state, {
        "type": "first_deal", "user_id": "friend", "label": "live"})
    assert delta == {}, delta
    assert state["users"]["friend"]["coins"] == 30


def test_self_referral_earns_nothing():
    state = referral.empty_state()
    state, delta = accept(state, "same", "same", "key-1")
    assert delta == {}, delta
    state, delta = referral.record_event(state, {
        "type": "first_search", "user_id": "same"})
    assert delta == {}, delta


def test_one_reward_chain_per_invitee_key():
    state = referral.empty_state()
    state, _ = accept(state, "inviter-a", "friend", "key-1")
    # Same invitee identity under a new account id: no second chain.
    state, delta = accept(state, "inviter-b", "friend-alt", "key-1")
    assert delta == {}, delta
    # Same invitee, different inviter: chain already claimed.
    state, delta = accept(state, "inviter-b", "friend", "key-2")
    assert delta == {}, delta
    state, delta = referral.record_event(state, {
        "type": "first_search", "user_id": "friend"})
    assert delta == {"inviter-a": 50}, delta
    assert state["users"].get("inviter-b", {}).get("coins", 0) == 0


def test_monthly_cap_twenty_rewarded_invites():
    state = referral.empty_state()
    for n in range(21):
        invitee = f"friend-{n}"
        state, delta = accept(state, "inviter", invitee, f"key-{n}")
        assert delta == {invitee: 30}, (n, delta)  # welcome always paid once
        state, delta = referral.record_event(state, {
            "type": "first_search", "user_id": invitee, "month": "2026-12"})
        if n < 20:
            assert delta == {"inviter": 50}, (n, delta)
        else:
            assert delta == {}, (n, delta)  # 21st invitee: cap reached
    assert state["users"]["inviter"]["coins"] == 20 * 50
    # A new month resets the cap.
    state, delta = accept(state, "inviter", "friend-jan", "key-jan",
                          month="2027-01")
    state, delta = referral.record_event(state, {
        "type": "first_search", "user_id": "friend-jan", "month": "2027-01"})
    assert delta == {"inviter": 50}, delta


def test_record_event_does_not_mutate_input():
    state = referral.empty_state()
    new_state, _ = accept(state, "inviter", "friend", "key-1")
    assert state["users"] == {}
    assert new_state["users"]["friend"]["coins"] == 30


def test_rules_text_all_languages_say_not_money():
    assert "not money" in referral.rules_text("en")
    assert "pul emas" in referral.rules_text("uz")
    assert "не деньги" in referral.rules_text("ru")
    assert referral.rules_text("xx") == referral.rules_text("en")
    for lang in ("en", "uz", "ru"):
        text = referral.rules_text(lang)
        assert "+30" in text and "+50" in text and "+100" in text
        assert "20" in text


# ------------------------------------------------------------------ documents

def test_channel_calendar_has_seven_days_and_labels():
    text = read("data/channel_calendar.md")
    days = re.findall(r"^## Day (\d+)", text, re.M)
    assert days == ["1", "2", "3", "4", "5", "6", "7"], days
    for theme in ("live results recap", "how it works", "seller story",
                  "buyer savings card", "FAQ", "waitlist push", "roadmap"):
        assert theme in text, theme
    assert "[X]" in text  # live numbers are placeholders, not invented
    assert "SIMULYATSIYA" in text and "LIVE" in text
    assert "RU:" in text  # short Russian versions present
    assert not re.search(r"\+998\d{9}", text)  # no full phone numbers


def test_mentor_qa_has_ten_questions_with_evidence():
    text = read("docs/MENTOR-QA-DEC20.md")
    questions = re.findall(r"^## Q(\d+)\.", text, re.M)
    # Q1-Q10 core set plus Q11-Q15 from the round 6 judge simulation.
    assert questions == [str(n) for n in range(1, 16)], questions
    assert text.count("**20-second answer:**") == 15
    assert text.count("**Evidence:**") == 15
    for needle in ("6,712,881", "671,329", "41,431", "79", "10.00%",
                   "scripts/verify_numbers.py"):
        assert needle in text, needle
    assert not re.search(r"\+998\d{9}", text)


def test_verify_numbers_runs_clean():
    proc = subprocess.run(
        [sys.executable, os.path.join(ROOT, "scripts", "verify_numbers.py")],
        capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "RESULT: PASS" in proc.stdout
    assert "avg simulated saving per deal: 6,712,881 UZS" in proc.stdout
    assert "failures: 0" in proc.stdout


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
        except Exception as exc:
            failed += 1
            print(f"FAIL {name}: {type(exc).__name__}: {exc}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
