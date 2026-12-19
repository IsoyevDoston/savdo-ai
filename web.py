"""Mentor test mode: tiny stdlib HTTP server over the search agent.

Endpoints:
  GET /                          HTML page with a search form
  GET /search?q=...&budget=500   HTML results (add &format=json for JSON)
  GET /health                    {"ok": true}

Runs on 0.0.0.0:$PORT (Railway sets PORT). No Telegram tokens needed,
so mentors can test search in a browser before the bot is configured.
"""

from __future__ import annotations

import html
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from search import parse_budget, ranked_to_dicts, search_market
from search.normalize import fmt_usd, fmt_uzs


def search_payload(query: str, budget_raw: str, search_fn=None) -> dict:
    budget = parse_budget(budget_raw) if budget_raw else None
    fn = search_fn or search_market
    ranked, counts = fn(query, budget)
    return {
        "query": query,
        "budget_usd": budget,
        "sources": counts,
        "results": ranked_to_dicts(ranked),
    }


def render_results_html(payload: dict) -> str:
    rows = []
    for i, r in enumerate(payload["results"], 1):
        notes = ", ".join(r["condition_notes"])
        storage = f", {r['storage_gb']} GB" if r["storage_gb"] else ""
        price = fmt_usd(r["price_usd"])
        uzs = fmt_uzs(r["price_uzs"])
        price_text = f"{price} ({uzs})" if uzs else price
        badge = "in budget" if r["within_budget"] else "above budget"
        rows.append(
            "<li>"
            f"<b>{i}. {html.escape(r['title'])}{storage}</b><br>"
            f"{html.escape(price_text)} | {html.escape(r['location'] or 'location n/a')} "
            f"| {html.escape(r['source'])} | {badge}<br>"
            f"{html.escape(notes)}. {html.escape(r['reason'])}.<br>"
            f"<a href=\"{html.escape(r['url'], quote=True)}\">{html.escape(r['url'])}</a>"
            "</li>"
        )
    if not rows:
        rows = ["<li>No listings found. Try a shorter name or a higher budget.</li>"]
    sources = ", ".join(f"{k}: {v}" for k, v in payload["sources"].items())
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>Savdo AI search: {html.escape(payload['query'])}</title></head><body>"
        f"<h1>Savdo AI: {html.escape(payload['query'])}</h1>"
        f"<p>Budget: {html.escape(fmt_usd(payload['budget_usd']))} | Sources: {html.escape(sources)}</p>"
        "<ol>" + "\n".join(rows) + "</ol>"
        "<p><a href='/'>New search</a></p></body></html>"
    )


def render_home_html() -> str:
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<title>Savdo AI mentor test</title></head><body>"
        "<h1>Savdo AI search test</h1>"
        "<p>Tell Savdo what you want and your budget. It searches OLX, "
        "Birbir and Telegram market channels and ranks the options by "
        "price and condition.</p>"
        "<form action='/search' method='get'>"
        "<label>Item <input name='q' value='iPhone 15 Pro Max' size='30'></label> "
        "<label>Budget USD <input name='budget' value='500' size='8'></label> "
        "<button type='submit'>Search</button></form>"
        "<p>JSON: <code>/search?q=iPhone+15+Pro+Max&amp;budget=500&amp;format=json</code></p>"
        "</body></html>"
    )


class Handler(BaseHTTPRequestHandler):
    search_fn = None  # injectable for tests

    def log_message(self, fmt, *args):  # keep logs quiet
        pass

    def _send(self, body: str, content_type: str, status: int = 200):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)
        if parsed.path == "/health":
            self._send(json.dumps({"ok": True}), "application/json")
            return
        if parsed.path == "/search":
            query = (params.get("q") or [""])[0].strip()
            budget_raw = (params.get("budget") or [""])[0].strip()
            if not query:
                self._send(json.dumps({"error": "missing q"}), "application/json", 400)
                return
            payload = search_payload(query, budget_raw, search_fn=self.search_fn)
            if (params.get("format") or [""])[0] == "json":
                self._send(json.dumps(payload, ensure_ascii=False), "application/json")
            else:
                self._send(render_results_html(payload), "text/html; charset=utf-8")
            return
        self._send(render_home_html(), "text/html; charset=utf-8")


def make_server(port: int, search_fn=None) -> ThreadingHTTPServer:
    handler = type("BoundHandler", (Handler,), {"search_fn": staticmethod(search_fn) if search_fn else None})
    return ThreadingHTTPServer(("0.0.0.0", port), handler)


def start_web_thread(port: int | None = None) -> ThreadingHTTPServer | None:
    """Start the mentor test server in a daemon thread when PORT is set."""
    raw = os.environ.get("PORT", "").strip() if port is None else str(port)
    if not raw:
        return None
    try:
        port_int = int(raw)
    except ValueError:
        print(f"[web] PORT is not a number: {raw!r}; web mode off")
        return None
    server = make_server(port_int)
    thread = threading.Thread(target=server.serve_forever, daemon=True, name="savdo-web")
    thread.start()
    print(f"[web] Mentor test mode on 0.0.0.0:{port_int} (GET /, /search, /health)")
    return server


if __name__ == "__main__":
    server = start_web_thread()
    if server is None:
        raise SystemExit("Set PORT to run the web test server, e.g. PORT=8080 python3 web.py")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        server.shutdown()
