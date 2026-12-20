"""Token-gated /api/export tests (round 5 deepening).

The export endpoint is the backup path for volume data. It must stay
invisible without a server token, reject wrong tokens, and only then
return the snapshot. Contacts appear only behind the token.
"""

import http.client
import json
import os
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import stats
import web


def _empty_search(query, budget, buyer_location="", top_n=12):
    return [], {"OLX": 0, "Birbir": 0, "Telegram": 0}


_SERVER = None
_PORT = None


def _server():
    global _SERVER, _PORT
    if _SERVER is None:
        _SERVER = web.make_server(0, search_fn=_empty_search)
        _PORT = _SERVER.server_address[1]
        threading.Thread(target=_SERVER.serve_forever, daemon=True).start()
    return _PORT


def _get(path, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", _server(), timeout=10)
    conn.request("GET", path, headers=headers or {})
    resp = conn.getresponse()
    body = resp.read()
    conn.close()
    return resp.status, body


def test_export_disabled_without_server_token(monkeypatch):
    monkeypatch.delenv("SAVDO_EXPORT_TOKEN", raising=False)
    status, body = _get("/api/export")
    assert status == 404
    assert json.loads(body)["error"] == "export disabled"
    # Even a guessed token gets nothing while disabled.
    status, _ = _get("/api/export", {"X-Savdo-Export-Token": "guess"})
    assert status == 404


def test_export_rejects_wrong_token(monkeypatch):
    monkeypatch.setenv("SAVDO_EXPORT_TOKEN", "test-token-r5")
    status, body = _get("/api/export")
    assert status == 401
    status, body = _get("/api/export", {"X-Savdo-Export-Token": "wrong"})
    assert status == 401
    assert b"waitlist" not in body or b"unauthorized" in body


def test_export_returns_snapshot_with_token(monkeypatch, tmp_path):
    monkeypatch.setenv("SAVDO_EXPORT_TOKEN", "test-token-r5")
    monkeypatch.setenv("SAVDO_DATA_DIR", str(tmp_path))
    stats.add_waitlist_entry("@export_tester", name="Export Tester",
                             want="iPhone")
    status, body = _get("/api/export",
                        {"X-Savdo-Export-Token": "test-token-r5"})
    assert status == 200
    payload = json.loads(body)
    assert payload["ok"] is True
    contacts = [e["contact"] for e in payload["waitlist"]]
    assert "@export_tester" in contacts
    assert "counters" in payload and "proof_log" in payload
    assert "suppression" in payload
    # Public status endpoint still hides contacts.
    status, body = _get("/api/waitlist")
    assert status == 200
    assert b"export_tester" not in body
