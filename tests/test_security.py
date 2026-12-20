"""Security hardening tests (round 6).

The public site is demoed to judges: rate limits, body/query caps,
security headers, clean errors, no traversal, inert export. All checks
run against a local server with an empty search backend.
"""

import http.client
import json
import os
import socket
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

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


def _request(method, path, body=None, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", _server(), timeout=10)
    conn.request(method, path, body=body, headers=headers or {})
    resp = conn.getresponse()
    data = resp.read()
    hdrs = {k.lower(): v for k, v in resp.getheaders()}
    conn.close()
    return resp.status, hdrs, data


def _post_json(path, payload, headers=None):
    hdrs = {"Content-Type": "application/json"}
    hdrs.update(headers or {})
    body = payload if isinstance(payload, (bytes, str)) else json.dumps(payload)
    return _request("POST", path, body=body, headers=hdrs)


QUOTE = {"listing_price_uzs": 6_400_000, "agreed_price_uzs": 6_000_000}


# --- headers ---------------------------------------------------------

def test_security_headers_on_pages_and_api():
    for path in ("/", "/api/waitlist", "/proof"):
        status, hdrs, _ = _request("GET", path)
        assert status == 200, path
        assert hdrs["x-content-type-options"] == "nosniff"
        assert hdrs["x-frame-options"] == "DENY"
        assert hdrs["referrer-policy"] == "same-origin"
        csp = hdrs["content-security-policy"]
        assert "default-src 'self'" in csp
        assert "frame-ancestors 'none'" in csp
        assert "object-src 'none'" in csp
        assert "camera=()" in hdrs["permissions-policy"]
        assert hdrs["strict-transport-security"].startswith("max-age=")


def test_security_headers_on_redirects_and_errors():
    status, hdrs, _ = _request("GET", "/proof/")
    assert status == 302
    assert hdrs["x-frame-options"] == "DENY"
    status, hdrs, _ = _request("GET", "/api/does-not-exist")
    assert status == 404
    assert hdrs["x-content-type-options"] == "nosniff"
    assert "content-security-policy" in hdrs


def test_server_header_hides_python():
    _, hdrs, _ = _request("GET", "/health")
    server = hdrs.get("server", "")
    assert "Python" not in server and "BaseHTTP" not in server


def test_no_cookies_set():
    _, hdrs, _ = _request("GET", "/")
    assert "set-cookie" not in hdrs


# --- rate limiting ---------------------------------------------------

def test_warm_rate_limit_two_per_minute(monkeypatch):
    monkeypatch.setattr(web, "_warm_quietly", lambda: None)
    assert _post_json("/api/warm", {})[0] == 200
    assert _post_json("/api/warm", {})[0] == 200
    status, hdrs, body = _post_json("/api/warm", {})
    assert status == 429
    payload = json.loads(body)
    assert payload["ok"] is False
    assert payload["retry_after_seconds"] >= 1
    assert int(hdrs["retry-after"]) >= 1


def test_rate_limit_is_per_ip(monkeypatch):
    monkeypatch.setattr(web, "_warm_quietly", lambda: None)
    a = {"X-Forwarded-For": "203.0.113.10"}
    b = {"X-Forwarded-For": "203.0.113.11"}
    assert _post_json("/api/warm", {}, a)[0] == 200
    assert _post_json("/api/warm", {}, a)[0] == 200
    assert _post_json("/api/warm", {}, a)[0] == 429
    assert _post_json("/api/warm", {}, b)[0] == 200


def test_commission_quote_rate_limit():
    limit, _window = web._RATE_LIMITS["commission_quote"]
    for _ in range(limit):
        assert _post_json("/api/commission-quote", QUOTE)[0] == 200
    status, _, body = _post_json("/api/commission-quote", QUOTE)
    assert status == 429
    assert json.loads(body)["ok"] is False


def test_rate_limit_can_be_disabled(monkeypatch):
    monkeypatch.setattr(web, "_warm_quietly", lambda: None)
    monkeypatch.setenv("SAVDO_RATELIMIT", "0")
    for _ in range(4):
        assert _post_json("/api/warm", {})[0] == 200


def test_warm_token_optional_gate(monkeypatch):
    monkeypatch.setattr(web, "_warm_quietly", lambda: None)
    monkeypatch.setenv("SAVDO_WARM_TOKEN", "test-warm-token")
    assert _post_json("/api/warm", {})[0] == 401
    web._reset_rate_limits()
    status, _, _ = _post_json("/api/warm", {},
                              {"X-Savdo-Warm-Token": "test-warm-token"})
    assert status == 200


# --- input size limits ------------------------------------------------

def test_oversized_body_rejected_413():
    big = json.dumps({**QUOTE, "pad": "x" * 100_000})
    status, _, body = _post_json("/api/commission-quote", big)
    assert status == 413
    assert json.loads(body)["max_bytes"] == web.MAX_BODY_BYTES


def test_invalid_content_length_rejected_400():
    sock = socket.create_connection(("127.0.0.1", _server()), timeout=10)
    try:
        sock.sendall(b"POST /api/commission-quote HTTP/1.1\r\n"
                     b"Host: localhost\r\nContent-Length: abc\r\n"
                     b"Connection: close\r\n\r\n{}")
        raw = sock.recv(4096).decode("utf-8", "replace")
    finally:
        sock.close()
    assert " 400 " in raw.splitlines()[0]


def test_negative_content_length_rejected_400():
    sock = socket.create_connection(("127.0.0.1", _server()), timeout=10)
    try:
        sock.sendall(b"POST /api/commission-quote HTTP/1.1\r\n"
                     b"Host: localhost\r\nContent-Length: -5\r\n"
                     b"Connection: close\r\n\r\n")
        raw = sock.recv(4096).decode("utf-8", "replace")
    finally:
        sock.close()
    assert " 400 " in raw.splitlines()[0]


def test_invalid_json_is_400_not_500():
    status, _, body = _post_json("/api/commission-quote", "not-json{")
    assert status == 400
    assert json.loads(body)["error"] == "invalid JSON"
    status, _, body = _post_json("/api/agent/run", "not-json{")
    assert status == 400
    assert json.loads(body)["error"] == "invalid JSON"
    status, _, body = _post_json("/api/waitlist", "[1,2]")
    assert status == 400


def test_mcp_parse_and_shape_errors():
    status, _, body = _post_json("/mcp", "not-json{")
    assert status == 400
    assert json.loads(body)["error"]["code"] == -32700
    status, _, body = _post_json("/mcp", "[1,2,3]")
    assert status == 400
    assert json.loads(body)["error"]["code"] == -32600


def test_agent_run_query_length_cap():
    status, _, body = _post_json("/api/agent/run", {"q": "x" * 2001})
    assert status == 400
    assert "2000" in json.loads(body)["error"]


def test_search_query_length_cap():
    status, _, _ = _request("GET", "/api/search?q=" + "x" * 2001)
    assert status == 400
    status, _, _ = _request("GET", "/api/search?q=iphone")
    assert status == 200


def test_oversized_url_rejected_414():
    status, _, _ = _request("GET", "/api/search?q=" + "x" * 9000)
    assert status == 414


# --- traversal / listing ----------------------------------------------

def test_no_directory_or_file_leaks():
    for path in ("/static/", "/static/og.png", "/data/",
                 "/data/outreach_phones.local.json", "/data/waitlist.jsonl",
                 "/.git/", "/.git/config", "/.env", "/web.py",
                 "/static/../web.py", "/%2e%2e/web.py", "/api/../",
                 "/proof.json", "/data/pipeline100.json", "/backup",
                 "/card/abc", "/static/demo-video.mp4"):
        status, _, _ = _request("GET", path)
        assert status == 404, (path, status)


def test_dotfile_and_traversal_blocked_on_post():
    status, _, _ = _post_json("/../api/warm", {})
    assert status == 404
    status, _, _ = _post_json("/.env", {})
    assert status == 404


# --- export ------------------------------------------------------------

def test_export_inert_without_token(monkeypatch):
    monkeypatch.delenv("SAVDO_EXPORT_TOKEN", raising=False)
    assert _request("GET", "/api/export")[0] == 404
    status, _, _ = _request("GET", "/api/export",
                            headers={"X-Savdo-Export-Token": "guess"})
    assert status == 404


def test_export_wrong_token_401(monkeypatch):
    monkeypatch.setenv("SAVDO_EXPORT_TOKEN", "test-export-token")
    assert _request("GET", "/api/export")[0] == 401
    status, _, body = _request("GET", "/api/export",
                               headers={"X-Savdo-Export-Token": "wrong"})
    assert status == 401
    assert b"waitlist" not in body


# --- methods and error hygiene -----------------------------------------

def test_head_works_without_body():
    status, hdrs, body = _request("HEAD", "/")
    assert status == 200
    assert body == b""
    assert int(hdrs["content-length"]) > 0
    assert hdrs["x-frame-options"] == "DENY"


def test_unsupported_methods_405():
    for method in ("PUT", "DELETE", "PATCH", "OPTIONS"):
        status, hdrs, _ = _request(method, "/")
        assert status == 405, method
        assert "GET" in hdrs["allow"]


def test_500_response_leaks_nothing(monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("secret failure at /home/example/app/web.py line 1")

    monkeypatch.setattr(web, "search_payload", boom)
    status, _, body = _request("GET", "/api/search?q=iphone")
    assert status == 500
    text = body.decode("utf-8", "replace")
    assert "secret" not in text
    assert "/home/" not in text
    assert "Traceback" not in text
    assert json.loads(body)["error"] == "internal error, please retry"


def test_400_response_leaks_nothing():
    status, _, body = _request(
        "GET", "/haggle?title=x&price=abc&budget=500&format=json")
    assert status == 400
    text = body.decode("utf-8", "replace")
    assert "Traceback" not in text and ".py" not in text


def test_safe_message_sanitizes_paths():
    assert web._safe_message("rating must be 1-5") == "rating must be 1-5"
    assert web._safe_message("boom /home/x/web.py") == "invalid request"
    assert web._safe_message("x" * 500) == "invalid request"
    assert web._safe_message("") == "invalid request"
