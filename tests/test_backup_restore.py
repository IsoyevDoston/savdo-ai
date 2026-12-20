"""Backup/restore safety tests (round 5, workstream C).

Covers: phone/contact masking, leak scan catches planted phone + secret,
manifest sha256 verification, volume-tier round trip with app loaders,
live-tier reconstruction with labeled placeholders. No network: the live
tier is exercised through fabricated snapshot files.
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import backup_data as bk

# Synthetic test numbers, assembled so no full-phone literal sits in git.
PHONE = "+998" + "901234567"
PHONE_BARE = "998" + "935551122"
PHONE_GROUPED = "+998 " + "90 123 45 67"
import restore_data as rs


def test_mask_phone_keeps_last_two():
    assert bk.mask_phone(PHONE) == "+998 ** *** ** 67"
    assert bk.mask_phone(PHONE_GROUPED) == "+998 ** *** ** 67"
    assert bk.mask_phone(PHONE[1:]) == "+998 ** *** ** 67"


def test_mask_text_covers_grouped_and_bare():
    out = bk.mask_text(f"call {PHONE_GROUPED} or {PHONE_BARE} end")
    assert "123 45 67" not in out
    assert PHONE_BARE not in out
    assert out.count("+998 ** *** **") == 2
    # prices and years are not phones
    assert bk.mask_text("Cobalt 2024, 120 mln") == "Cobalt 2024, 120 mln"


def test_mask_contact_kinds():
    assert bk.mask_contact(PHONE, "phone") == "+998 ** *** ** 67"
    assert bk.mask_contact("david@example.com", "email") == "d***@example.com"
    assert bk.mask_contact("@savdo_user", "telegram") == "@sa***"


def test_mask_obj_waitlist_entry_keeps_hash_not_contact():
    entry = {"contact": PHONE, "kind": "phone", "name": "T"}
    masked = bk.mask_obj(entry)
    assert masked["contact"] == "+998 ** *** ** 67"
    assert masked["contact_sha256"] == bk.contact_hash(PHONE)
    assert "9012345" not in json.dumps(masked)


def test_leak_scan_clean_and_dirty(tmp_path):
    clean = tmp_path / "clean"
    clean.mkdir()
    (clean / "a.json").write_text('{"phone": "+998 ** *** ** 67"}', encoding="utf-8")
    assert bk.leak_scan(str(clean)) == []

    dirty = tmp_path / "dirty"
    dirty.mkdir()
    (dirty / "b.txt").write_text(f"seller {PHONE}", encoding="utf-8")
    findings = bk.leak_scan(str(dirty))
    assert findings and findings[0]["kind"] == "full phone number"

    secret = tmp_path / "secret"
    secret.mkdir()
    (secret / "c.txt").write_text("BOT_TOKEN=" + "123456789:" + "AAE" + "x" * 32,
                                  encoding="utf-8")
    kinds = {f["kind"] for f in bk.leak_scan(str(secret))}
    assert kinds  # at least one secret pattern fires


def _make_volume_snapshot(tmp_path):
    """Fabricate a volume-tier snapshot via the real backup code path."""
    data_dir = tmp_path / "volsrc"
    data_dir.mkdir()
    (data_dir / "stats.json").write_text(json.dumps({
        "counters": {"searches": 42, "haggles": 3, "demo_runs": 7},
        "waitlist": [],
        "feedback": [{"rating": 5, "worked": "flags", "confused": "", "ts": 1}],
    }), encoding="utf-8")
    rows = [
        {"contact": PHONE, "kind": "phone", "name": "A",
         "want": "iPhone", "category": "phone", "ts": 1},
        {"contact": "@buyer_one", "kind": "telegram", "name": "B",
         "want": "Cobalt", "category": "car", "ts": 2},
    ]
    (data_dir / "waitlist.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    (data_dir / "proof_log.jsonl").write_text(json.dumps({
        "ts": "2026-12-20T00:00:00Z", "outcome": "accepted", "dry_run": False,
        "contact": {"phone_masked": "+998 ** *** ** 67"},
        "transcript": [{"role": "seller", "text": "ok"}],
    }) + "\n", encoding="utf-8")
    # deny-listed file must never be copied
    (data_dir / "outreach_phones.local.json").write_text(
        '{"x": PHONE}', encoding="utf-8")

    out = tmp_path / "backups"
    manifest = bk.build_snapshot(str(out), "http://unused.invalid",
                                 str(data_dir), include_live=False)
    return manifest


def test_volume_round_trip(tmp_path):
    manifest = _make_volume_snapshot(tmp_path)
    snap = manifest.pop("_dir")
    assert manifest["leak_scan"]["clean"] is True
    paths = {f["path"] for f in manifest["files"]}
    assert "volume/waitlist.jsonl" in paths
    assert not any("local.json" in p for p in paths)
    snap_text = open(os.path.join(snap, "volume", "waitlist.jsonl"),
                     encoding="utf-8").read()
    assert PHONE[1:] not in snap_text
    assert "+998 ** *** ** 67" in snap_text

    target = tmp_path / "restored"
    assert rs.restore(snap, str(target)) == 0
    restored_rows = [json.loads(l) for l in
                     open(target / "waitlist.jsonl", encoding="utf-8") if l.strip()]
    assert len(restored_rows) == 2
    ok, detail = rs.verify_with_app(str(target), manifest)
    assert ok, detail
    assert detail["app"]["waitlist"]["stored"] == 2
    assert detail["app"]["proof_records"] == 1


def test_manifest_tamper_detected(tmp_path):
    manifest = _make_volume_snapshot(tmp_path)
    snap = manifest.pop("_dir")
    victim = os.path.join(snap, "volume", "stats.json")
    with open(victim, "a", encoding="utf-8") as fh:
        fh.write(" ")
    _m, problems = rs.verify_manifest(snap)
    assert any("sha256 mismatch" in p for p in problems)


def test_live_reconstruction_placeholders(tmp_path):
    snap = tmp_path / "snap"
    (snap / "live").mkdir(parents=True)
    (snap / "live" / "counters_public.json").write_text(
        json.dumps({"searches": 10, "haggles_simulated": 2}), encoding="utf-8")
    (snap / "live" / "waitlist_status.json").write_text(
        json.dumps({"stored": 3, "by_category": {"phone": 2, "car": 1}}),
        encoding="utf-8")
    (snap / "live" / "proof_live_summary.json").write_text(
        json.dumps({"empty_state_shown": True, "live_transcript_cards_rendered": 0}),
        encoding="utf-8")
    manifest = {"created_at_utc": "2026-12-20T00:00:00Z",
                "counts": {"waitlist_stored": 3,
                           "counters": {"searches": 10, "haggles_simulated": 2},
                           "proof_live_cards_rendered": 0}}
    target = tmp_path / "target"
    target.mkdir()
    notes = rs.reconstruct_from_live(str(snap), str(target), manifest)
    rows = [json.loads(l) for l in open(target / "waitlist.jsonl", encoding="utf-8")]
    assert len(rows) == 3
    assert all(r["restored_placeholder"] for r in rows)
    assert any("PLACEHOLDER" in n for n in notes)
    ok, detail = rs.verify_with_app(str(target), manifest)
    assert ok, detail
