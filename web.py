"""Savdo AI website: mentor test mode + MCP over HTTP.

Endpoints:
  GET  /                              search page (form + results)
  GET  /search?q=...&budget=500       HTML results (add &format=json for JSON)
  GET  /api/search?q=...&budget=500   JSON results
  GET  /haggle?title=...&price=530&budget=500&lang=uz
                                      simulated haggle demo for one listing
  GET  /health                        {"ok": true}
  POST /mcp                           MCP JSON-RPC (tools for other AIs)

Runs on 0.0.0.0:$PORT (Railway sets PORT). Stdlib only, inline CSS,
no external assets. Search needs no Telegram tokens, so mentors can
test in a browser before the bot is configured.
"""

from __future__ import annotations

import html
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote_plus, urlparse

from search import parse_budget, ranked_to_dicts, search_market
from search.normalize import fmt_usd, fmt_uzs, uzs_per_usd

_CSS = """
*{box-sizing:border-box}
body{font-family:-apple-system,'Segoe UI',Roboto,Arial,sans-serif;margin:0;background:#faf7f2;color:#1c1917}
.wrap{max-width:860px;margin:0 auto;padding:20px 16px 48px}
header.hero{padding:26px 0 8px;text-align:left}
h1{font-size:36px;margin:0 0 6px;letter-spacing:-.5px}
h1 .amber{color:#b45309}
.promise{color:#44403c;margin:0 0 18px;font-size:17px;line-height:1.45;max-width:640px}
form.search{background:#fff;border:1px solid #e7e5e4;border-radius:16px;padding:16px;display:flex;gap:10px;flex-wrap:wrap;align-items:end;box-shadow:0 2px 10px rgba(28,25,23,.05)}
form.search label{font-size:13px;color:#57534e;display:flex;flex-direction:column;gap:4px}
form.search input{font-size:16px;padding:11px 12px;border:1px solid #d6d3d1;border-radius:10px;min-width:0;width:100%}
form.search .grow{flex:1 1 220px}
form.search button{background:#b45309;color:#fff;border:0;border-radius:10px;padding:12px 24px;font-size:16px;font-weight:600;cursor:pointer}
form.search button[disabled]{background:#d6d3d1;color:#57534e;cursor:wait}
.chips{margin:12px 2px 0;display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.chips .lbl{font-size:13px;color:#78716c}
.chip{background:#fff;border:1px solid #d6d3d1;border-radius:999px;padding:6px 13px;font-size:13px;cursor:pointer;color:#44403c}
.chip:hover{border-color:#b45309;color:#b45309}
.meta{color:#57534e;font-size:14px;margin:16px 2px}
.card{background:#fff;border:1px solid #e7e5e4;border-radius:16px;padding:16px;margin:12px 0;box-shadow:0 1px 6px rgba(28,25,23,.04)}
.card h3{margin:0 0 8px;font-size:18px;line-height:1.3}
.price{font-size:24px;font-weight:800}
.uzs{color:#57534e;font-size:14px}
.badge{display:inline-block;padding:3px 10px;border-radius:999px;font-size:12px;font-weight:700;vertical-align:3px;margin-left:6px}
.badge.in{background:#dcfce7;color:#166534}
.badge.over{background:#fef3c7;color:#92400e}
.line{margin:5px 0;font-size:14px;color:#44403c}
.reason{font-weight:600;color:#1c1917}
.notes{margin:9px 0}
.note{display:inline-block;padding:3px 9px;border-radius:999px;font-size:13px;margin:0 4px 4px 0;background:#f5f5f4;color:#44403c}
.note.bad{background:#fee2e2;color:#991b1b;font-weight:600}
.note.warn{background:#fef3c7;color:#92400e;font-weight:600}
.note.good{background:#dcfce7;color:#166534}
.actions{margin-top:12px;display:flex;gap:8px;flex-wrap:wrap}
.actions a{display:inline-block;padding:10px 16px;border-radius:10px;font-size:14px;font-weight:600;text-decoration:none}
.buy{background:#1c1917;color:#fff}
.haggle{background:#fff;color:#b45309;border:1px solid #b45309}
.empty,.error-box{background:#fff;border:1px dashed #d6d3d1;border-radius:16px;padding:20px;margin:12px 0;color:#44403c}
.error-box{border-color:#fca5a5;background:#fef2f2}
.outcome{border-radius:14px;padding:14px 16px;font-size:18px;font-weight:700;margin:12px 0}
.outcome.deal{background:#dcfce7;color:#166534}
.outcome.walk{background:#fef3c7;color:#92400e}
.outcome.needs{background:#fee2e2;color:#991b1b}
.chat{background:#fff;border:1px solid #e7e5e4;border-radius:16px;padding:16px;margin:12px 0;display:flex;flex-direction:column;gap:8px}
.bubble{max-width:82%;padding:9px 13px;border-radius:16px;font-size:15px;line-height:1.4}
.bubble .who{display:block;font-size:11px;font-weight:700;margin-bottom:2px;opacity:.75}
.bubble.buyer{align-self:flex-end;background:#b45309;color:#fff;border-bottom-right-radius:4px}
.bubble.seller{align-self:flex-start;background:#f5f5f4;color:#1c1917;border-bottom-left-radius:4px}
.bubble.system{align-self:center;background:#fef3c7;color:#92400e;font-size:13px;text-align:center;border-radius:10px}
.demo-note{background:#fef3c7;border-radius:10px;padding:10px 12px;font-size:14px;color:#78350f}
.back{display:inline-block;margin:8px 0;font-size:15px;color:#b45309;font-weight:600;text-decoration:none}
footer{color:#78716c;font-size:13px;margin-top:30px;border-top:1px solid #e7e5e4;padding-top:14px;line-height:1.6}
code{background:#f5f5f4;padding:1px 5px;border-radius:6px}
@media (max-width:560px){h1{font-size:30px}.promise{font-size:16px}form.search{flex-direction:column;align-items:stretch}form.search button{width:100%}.bubble{max-width:92%}.price{font-size:21px}}
"""

_JS = """
<script>
document.querySelectorAll('.chip').forEach(function(c){
  c.addEventListener('click',function(){
    var q=document.getElementById('f-q'),b=document.getElementById('f-budget');
    if(q){q.value=c.dataset.q||'';} if(b){b.value=c.dataset.budget||'';}
    var f=document.getElementById('search-form'); if(f){f.requestSubmit();}
  });
});
var sf=document.getElementById('search-form');
if(sf){sf.addEventListener('submit',function(){
  var btn=document.getElementById('search-btn');
  if(btn){btn.disabled=true;btn.textContent='Searching markets\\u2026';}
});}
</script>
"""

_FOOTER = (
    "<footer>Zero to One 48h AI Hackathon · Team: David, Rustam, Shohjahon<br>"
    "JSON for developers: <code>/api/search?q=...&amp;budget=500</code> · "
    "MCP for Claude, ChatGPT, Grok: <code>POST /mcp</code></footer>"
)

_DAMAGE_NOTES = {
    "Display replaced", "Display damage", "Camera damage",
    "iCloud bypass (locked-device risk)", "Face ID not working",
}
_WARN_NOTES = {"Case scratches/damage"}
_GOOD_NOTES = {"Like new / ideal condition", "Warranty", "Box and documents", "Battery replaced"}


def _page(title: str, body: str) -> str:
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<title>{html.escape(title)}</title><style>{_CSS}</style></head>"
        f"<body><div class='wrap'>{body}{_FOOTER}</div>{_JS}</body></html>"
    )


def _search_form(query: str = "iPhone 15 Pro Max", budget: str = "500", location: str = "") -> str:
    chips = (
        "<div class='chips'><span class='lbl'>Try:</span>"
        "<button type='button' class='chip' data-q='iPhone 15 Pro Max' data-budget='500'>iPhone 15 Pro Max · $500</button>"
        "<button type='button' class='chip' data-q='BMW' data-budget='20000'>BMW · $20,000</button>"
        "<button type='button' class='chip' data-q='Cobalt' data-budget='8000'>Cobalt · $8,000</button></div>"
    )
    return (
        "<form class='search' id='search-form' action='/search' method='get'>"
        f"<label class='grow'>What do you want?<input id='f-q' name='q' value='{html.escape(query, quote=True)}'></label>"
        f"<label>Budget (USD)<input id='f-budget' name='budget' value='{html.escape(budget, quote=True)}' inputmode='numeric'></label>"
        f"<label>Your city (optional)<input id='f-location' name='location' value='{html.escape(location, quote=True)}' placeholder='Tashkent'></label>"
        "<button type='submit' id='search-btn'>Find it</button></form>"
        + chips
    )


def _header() -> str:
    return (
        "<header class='hero'><h1>Savdo <span class='amber'>AI</span></h1>"
        "<p class='promise'>Tell us what you want and your budget. We search OLX, "
        "Birbir and Telegram markets, check the condition, and haggle for you.</p></header>"
    )


def search_payload(query: str, budget_raw: str, location: str = "", search_fn=None) -> dict:
    budget = parse_budget(budget_raw) if budget_raw else None
    fn = search_fn or search_market
    try:
        ranked, counts = fn(query, budget, buyer_location=location)
    except TypeError:  # injected test fns may take (query, budget) only
        ranked, counts = fn(query, budget)
    return {
        "query": query,
        "budget_usd": budget,
        "location": location,
        "sources": counts,
        "results": ranked_to_dicts(ranked),
    }


def _note_class(note: str) -> str:
    if note in _DAMAGE_NOTES:
        return "note bad"
    if note in _WARN_NOTES or note.startswith("Battery ") and note[8:-1].isdigit() and int(note[8:-1]) < 85:
        return "note warn"
    if note in _GOOD_NOTES or note.startswith("Battery "):
        return "note good"
    return "note"


def render_results_html(payload: dict) -> str:
    cards = []
    budget = payload["budget_usd"]
    for i, r in enumerate(payload["results"], 1):
        storage = f" · {r['storage_gb']} GB" if r["storage_gb"] else ""
        price = fmt_usd(r["price_usd"])
        uzs = fmt_uzs(r["price_uzs"])
        uzs_html = f" <span class='uzs'>({html.escape(uzs)})</span>" if uzs else ""
        badge = ("<span class='badge in'>In budget</span>" if r["within_budget"]
                 else f"<span class='badge over'>Above budget · haggle target {html.escape(fmt_usd(budget))}</span>")
        notes = "".join(
            f"<span class='{_note_class(n)}'>{html.escape(n)}</span>" for n in r["condition_notes"]
        )
        haggle_url = (
            f"/haggle?title={quote_plus(r['title'])}"
            f"&price={r['price_usd'] or ''}&budget={budget or ''}"
        )
        cards.append(
            "<div class='card'>"
            f"<h3>{i}. {html.escape(r['title'])}{storage}</h3>"
            f"<div><span class='price'>{html.escape(price)}</span>{uzs_html} {badge}</div>"
            f"<p class='line'>{html.escape(r['location'] or 'Location not listed')} · {html.escape(r['source'])}</p>"
            f"<div class='notes'>{notes}</div>"
            f"<p class='line reason'>{html.escape(r['reason'])}</p>"
            "<div class='actions'>"
            f"<a class='buy' href='{html.escape(r['url'], quote=True)}' target='_blank' rel='noopener'>Open listing</a>"
            f"<a class='haggle' href='{html.escape(haggle_url, quote=True)}'>Haggle demo</a>"
            "</div></div>"
        )
    if not cards:
        cards = ["<div class='empty'><p><strong>No listings found.</strong> Try a shorter name "
                 "(for example: iPhone 15 Pro), a higher budget, or one of the examples above.</p></div>"]
    sources = " · ".join(f"{k}: {v}" for k, v in payload["sources"].items())
    body = (
        _header()
        + _search_form(payload["query"], str(int(budget)) if budget else "", payload.get("location", ""))
        + f"<p class='meta'>{len(payload['results'])} option(s) · Budget {html.escape(fmt_usd(budget))} · Sources checked: {html.escape(sources)}</p>"
        + "".join(cards)
    )
    return _page(f"Savdo AI: {payload['query']}", body)


def render_home_html() -> str:
    body = (
        _header()
        + _search_form()
        + "<p class='meta'>Damage flags are shown in red, warnings in amber, clean condition in green. "
          "Every result links to the real listing, and the Haggle demo shows how Savdo negotiates "
          "without ever offering above your budget.</p>"
    )
    return _page("Savdo AI: find it, haggle it", body)


def haggle_demo_payload(title: str, price_raw: str, budget_raw: str, lang: str = "uz") -> dict:
    """Simulated negotiation for one listing (engine, never above budget)."""
    from engine.haggle import run_haggle

    seller_usd = parse_budget(price_raw) or 0
    budget_usd = parse_budget(budget_raw) or seller_usd
    if seller_usd <= 0 or budget_usd <= 0:
        raise ValueError("haggle needs a positive seller price and budget")
    if lang not in ("uz", "ru", "en"):
        lang = "uz"
    rate = uzs_per_usd()
    ask = int(round(seller_usd * rate))
    max_price = int(round(budget_usd * rate))
    floor = int(round(ask * 0.88)) if ask else max_price
    engine, lines = run_haggle(title or "Item", max_price, ask, floor, lang)
    agreed = None
    if engine.state.value == "ACCEPT" and engine.best_seller_price:
        agreed = round(engine.best_seller_price / rate, 2)
    return {
        "title": title,
        "seller_price_usd": seller_usd,
        "budget_usd": budget_usd,
        "language": lang,
        "outcome": engine.state.value,
        "agreed_price_usd": agreed,
        "transcript": lines,
        "demo": True,
    }


def _clean_line(text: str) -> str:
    """Drop trailing engine state tags like [ACCEPT] from display text."""
    text = text.strip()
    if text.endswith("]") and " [" in text:
        text = text[: text.rfind(" [")].strip()
    return text


def render_haggle_html(payload: dict) -> str:
    rows = []
    for line in payload["transcript"]:
        if line.startswith("BOT:"):
            rows.append(
                "<div class='bubble buyer'><span class='who'>Savdo (for you)</span>"
                f"{html.escape(_clean_line(line[4:]))}</div>"
            )
        elif line.startswith("SELLER:"):
            rows.append(
                "<div class='bubble seller'><span class='who'>Seller</span>"
                f"{html.escape(_clean_line(line[7:]))}</div>"
            )
        elif line.startswith("PING:"):
            rows.append(f"<div class='bubble system'>{html.escape(_clean_line(line[5:]))}</div>")
    outcome = payload["outcome"]
    agreed = payload["agreed_price_usd"]
    if agreed:
        banner_cls, banner_text = "deal", f"Deal at {fmt_usd(agreed)}"
    elif outcome == "WALK_AWAY":
        banner_cls, banner_text = "walk", "Walked away: seller stayed above your budget"
    elif outcome == "HANDOFF":
        banner_cls, banner_text = "needs", "Needs you: the seller asked something only you can answer"
    else:
        banner_cls, banner_text = "walk", f"Outcome: {outcome}"
    back_url = f"/search?q={quote_plus(payload['title'])}&budget={payload['budget_usd'] or ''}"
    body = (
        _header()
        + f"<h2>Haggle demo: {html.escape(payload['title'])}</h2>"
        + f"<p class='meta'>Seller asks {html.escape(fmt_usd(payload['seller_price_usd']))} · "
          f"Your budget {html.escape(fmt_usd(payload['budget_usd']))}</p>"
        + f"<div class='outcome {banner_cls}'>{html.escape(banner_text)}</div>"
        + "<p class='demo-note'>Demo simulation with a simulated seller. Savdo never offers above "
          "your budget. Live haggling with the real seller runs in Telegram once your account is connected.</p>"
        + "<div class='chat'>" + "".join(rows) + "</div>"
        + f"<p><a class='back' href='{html.escape(back_url, quote=True)}'>&larr; Back to results</a> · "
          "<a class='back' href='/'>New search</a></p>"
    )
    return _page(f"Savdo AI haggle: {payload['title']}", body)


class Handler(BaseHTTPRequestHandler):
    search_fn = None  # injectable for tests

    def log_message(self, fmt, *args):  # keep logs quiet
        pass

    def _send(self, body: str, content_type: str, status: int = 200):
        data = body.encode("utf-8")
        try:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass  # client went away; never let it kill the handler thread

    def _send_error(self, status: int, message: str, as_json: bool):
        if as_json:
            self._send_json({"error": message}, status)
        else:
            body = (
                _header()
                + f"<div class='error-box'><h2>Something went wrong</h2><p>{html.escape(message)}</p>"
                  "<p><a class='back' href='/'>&larr; Back to search</a></p></div>"
            )
            self._send(_page("Savdo AI error", body), "text/html; charset=utf-8", status)

    def _send_json(self, payload: dict, status: int = 200):
        self._send(json.dumps(payload, ensure_ascii=False), "application/json", status)

    def do_GET(self):
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)
        as_json = parsed.path.startswith("/api/") or (params.get("format") or [""])[0] == "json"
        try:
            self._do_GET(parsed, params)
        except ValueError as exc:
            self._send_error(400, str(exc), as_json)
        except Exception as exc:  # never drop the connection (Railway 502)
            print(f"[web] GET {parsed.path} failed: {type(exc).__name__}: {exc}")
            self._send_error(500, "internal error, please retry", as_json)

    def _do_GET(self, parsed, params):
        if parsed.path == "/health":
            self._send_json({"ok": True, "service": "savdo-ai", "mcp": "/mcp"})
            return
        if parsed.path in ("/search", "/api/search"):
            query = (params.get("q") or [""])[0].strip()
            budget_raw = (params.get("budget") or [""])[0].strip()
            location = (params.get("location") or [""])[0].strip()
            if not query:
                self._send_json({"error": "missing q"}, 400)
                return
            payload = search_payload(query, budget_raw, location, search_fn=self.search_fn)
            if parsed.path == "/api/search" or (params.get("format") or [""])[0] == "json":
                self._send_json(payload)
            else:
                self._send(render_results_html(payload), "text/html; charset=utf-8")
            return
        if parsed.path == "/haggle":
            title = (params.get("title") or ["Item"])[0]
            price_raw = next((params[k][0] for k in ("price", "seller_price", "ask") if params.get(k)), "")
            budget_raw = next((params[k][0] for k in ("budget", "max", "max_price") if params.get(k)), "")
            payload = haggle_demo_payload(
                title,
                price_raw,
                budget_raw,
                (params.get("lang") or ["uz"])[0],
            )
            if (params.get("format") or [""])[0] == "json":
                self._send_json(payload)
            else:
                self._send(render_haggle_html(payload), "text/html; charset=utf-8")
            return
        self._send(render_home_html(), "text/html; charset=utf-8")

    def do_POST(self):
        try:
            self._do_POST()
        except Exception as exc:  # never drop the connection (Railway 502)
            print(f"[web] POST failed: {type(exc).__name__}: {exc}")
            self._send_json({"error": "internal error, please retry"}, 500)

    def _do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/mcp":
            from mcp_server import handle_request

            try:
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length > 0 else b""
                req = json.loads(raw.decode("utf-8") or "{}")
            except (ValueError, UnicodeDecodeError):
                self._send_json({"jsonrpc": "2.0", "id": None,
                                 "error": {"code": -32700, "message": "Parse error"}}, 400)
                return
            resp = handle_request(req)
            if resp is None:  # notification: no response body
                self.send_response(202)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self._send_json(resp)
            return
        self._send_json({"error": "not found"}, 404)


def make_server(port: int, search_fn=None) -> ThreadingHTTPServer:
    handler = type("BoundHandler", (Handler,), {"search_fn": staticmethod(search_fn) if search_fn else None})
    return ThreadingHTTPServer(("0.0.0.0", port), handler)


def start_web_thread(port: int | None = None) -> ThreadingHTTPServer | None:
    """Start the website + MCP server in a daemon thread when PORT is set."""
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
    print(f"[web] Savdo website + MCP on 0.0.0.0:{port_int} (GET /, /search, /api/search, /haggle, /health; POST /mcp)")
    return server


if __name__ == "__main__":
    server = start_web_thread()
    if server is None:
        raise SystemExit("Set PORT to run the web server, e.g. PORT=8080 python3 web.py")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        server.shutdown()
