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
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote_plus, urlparse

import pages
import stats
from i18n import get_strings
from search import parse_budget, ranked_to_dicts, search_market
from search.funnel import demo_pay, get_card, register_cards, run_request_funnel
from search.normalize import fmt_usd, fmt_uzs, uzs_per_usd
from search.requests import BuyerRequest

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
nav.top{display:flex;gap:14px;flex-wrap:wrap;align-items:center;padding:14px 0 0;font-size:14px}
nav.top a{color:#b45309;font-weight:600;text-decoration:none}
nav.top .langs{margin-left:auto;display:flex;gap:8px}
nav.top .langs a{color:#57534e}
nav.top .langs a.on{color:#b45309;text-decoration:underline}
.counters{display:flex;gap:10px;flex-wrap:wrap;margin:16px 0 4px}
.counter{background:#fff;border:1px solid #e7e5e4;border-radius:14px;padding:12px 16px;min-width:130px}
.counter b{display:block;font-size:24px}
.counter span{color:#57534e;font-size:13px}
.tg{display:flex;gap:18px;align-items:center;flex-wrap:wrap}
.tg .qr{width:150px;height:150px;flex:0 0 auto}
.tg .qr svg{width:100%;height:100%}
.share{background:#fff;color:#44403c;border:1px solid #d6d3d1;cursor:pointer}
h2{margin:26px 0 6px;font-size:24px}
.tabs{display:flex;gap:8px;margin:0 0 12px;flex-wrap:wrap}
.tab{background:#fff;border:1px solid #d6d3d1;border-radius:999px;padding:8px 18px;font-size:15px;font-weight:600;cursor:pointer;color:#44403c}
.tab.on{background:#b45309;border-color:#b45309;color:#fff}
form.request{background:#fff;border:1px solid #e7e5e4;border-radius:16px;padding:16px;box-shadow:0 2px 10px rgba(28,25,23,.05)}
form.request .grid{display:flex;gap:10px;flex-wrap:wrap}
form.request label{font-size:13px;color:#57534e;display:flex;flex-direction:column;gap:4px;flex:1 1 150px}
form.request input,form.request select{font-size:16px;padding:11px 12px;border:1px solid #d6d3d1;border-radius:10px;width:100%;background:#fff}
form.request button.go{background:#b45309;color:#fff;border:0;border-radius:10px;padding:13px 26px;font-size:16px;font-weight:700;cursor:pointer;margin-top:12px;width:100%}
.funnel{display:flex;gap:10px;flex-wrap:wrap;margin:14px 0}
.fstep{background:#fff;border:1px solid #e7e5e4;border-radius:14px;padding:12px 16px;flex:1 1 150px;text-align:center}
.fstep b{display:block;font-size:28px;color:#b45309}
.fstep span{color:#57534e;font-size:13px}
.farrow{align-self:center;color:#b45309;font-weight:800}
.rcard .status{font-size:12px;font-weight:800;letter-spacing:.4px;text-transform:uppercase}
.status.best{color:#166534}.status.backup{color:#92400e}.status.no_deal{color:#991b1b}.status.unconfirmed{color:#57534e}
.kv{display:flex;justify-content:space-between;gap:12px;padding:5px 0;border-bottom:1px dashed #e7e5e4;font-size:15px}
.kv span:first-child{color:#57534e}
.kv b{text-align:right}
.paybtn{background:#166534;color:#fff;border:0;border-radius:10px;padding:11px 18px;font-size:15px;font-weight:700;cursor:pointer}
.paid-note{background:#dcfce7;border-radius:10px;padding:10px 12px;font-size:14px;color:#166534}
.gated{color:#991b1b;font-weight:600}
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
  if(btn){btn.disabled=true;btn.textContent=btn.dataset.busy||'Searching markets\\u2026';}
});}
document.querySelectorAll('.copy-link').forEach(function(b){
  b.addEventListener('click',function(){
    var url=b.dataset.url||location.href;
    function done(){b.textContent='Copied!';setTimeout(function(){b.textContent='Copy link';},1600);}
    if(navigator.clipboard&&navigator.clipboard.writeText){navigator.clipboard.writeText(url).then(done,function(){window.prompt('Copy this link:',url);});}
    else{window.prompt('Copy this link:',url);}
  });
});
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
        f"<body><div class='wrap'>{body}{_FOOTER}</div>{_JS}{_TAB_JS}</body></html>"
    )


def _search_form(query: str = "iPhone 15 Pro Max", budget: str = "500", location: str = "", lang: str = "en") -> str:
    s = get_strings(lang)
    chips = (
        f"<div class='chips'><span class='lbl'>{html.escape(s['try'])}</span>"
        "<button type='button' class='chip' data-q='iPhone 15 Pro Max' data-budget='500'>iPhone 15 Pro Max · $500</button>"
        "<button type='button' class='chip' data-q='BMW' data-budget='20000'>BMW · $20,000</button>"
        "<button type='button' class='chip' data-q='Cobalt' data-budget='8000'>Cobalt · $8,000</button></div>"
    )
    return (
        "<form class='search' id='search-form' action='/search' method='get'>"
        f"<input type='hidden' name='lang' value='{html.escape(lang, quote=True)}'>"
        f"<label class='grow'>{html.escape(s['what'])}<input id='f-q' name='q' value='{html.escape(query, quote=True)}'></label>"
        f"<label>{html.escape(s['budget'])}<input id='f-budget' name='budget' value='{html.escape(budget, quote=True)}' inputmode='numeric'></label>"
        f"<label>{html.escape(s['city'])}<input id='f-location' name='location' value='{html.escape(location, quote=True)}' placeholder='Tashkent'></label>"
        f"<button type='submit' id='search-btn' data-busy='{html.escape(s['searching'], quote=True)}'>{html.escape(s['find'])}</button></form>"
        + chips
    )


_TAB_JS = """
<script>
document.querySelectorAll('.tab').forEach(function(t){
  t.addEventListener('click',function(){
    document.querySelectorAll('.tab').forEach(function(x){x.classList.remove('on');});
    t.classList.add('on');
    var cat=t.dataset.cat;
    document.getElementById('f-category').value=cat;
    ['car','phone','rent'].forEach(function(c){
      var el=document.getElementById('fields-'+c);
      if(el){el.style.display=(c===cat)?'flex':'none';}
    });
  });
});
</script>
"""


def _request_form(lang: str = "en") -> str:
    """Structured buyer request (deck slide 3, step 1)."""
    car_fields = (
        "<div class='grid' id='fields-car'>"
        "<label>Make<input name='make' value='Chevrolet'></label>"
        "<label>Model<input name='model' value='Cobalt'></label>"
        "<label>Year from<input name='year_min' value='2019' inputmode='numeric'></label>"
        "<label>Year to<input name='year_max' value='2022' inputmode='numeric'></label>"
        "<label>Max mileage (ming km)<input name='max_mileage_km' value='80' inputmode='numeric'></label>"
        "<label>Gearbox<select name='transmission'><option value='automatic'>Automatic</option><option value='manual'>Manual</option><option value=''>Any</option></select></label>"
        "<label>Fuel<select name='fuel'><option value='petrol'>Petrol</option><option value='diesel'>Diesel</option><option value='gas'>Gas</option><option value='electric'>Electric</option><option value=''>Any</option></select></label>"
        "<label>Paint<select name='paint'><option value='no_paint'>No paint</option><option value='any'>Any</option></select></label>"
        "</div>"
    )
    phone_fields = (
        "<div class='grid' id='fields-phone' style='display:none'>"
        "<label>Model<input name='model' value='iPhone 13'></label>"
        "<label>Storage<select name='storage_gb'><option value='128'>128 GB</option><option value='64'>64 GB</option><option value='256'>256 GB</option><option value='512'>512 GB</option><option value=''>Any</option></select></label>"
        "<label>Battery at least %<input name='battery_min_pct' value='85' inputmode='numeric'></label>"
        "<label>Repair<select name='repair'><option value='never_opened'>Never opened</option><option value='any'>Any</option></select></label>"
        "</div>"
    )
    rent_fields = (
        "<div class='grid' id='fields-rent' style='display:none'>"
        "<label>Rooms<input name='rooms' value='2' inputmode='numeric'></label>"
        "</div>"
    )
    return (
        "<h2>Structured request: describe it once, Savdo does the rest</h2>"
        "<p class='meta'>Characteristics work as a filter: Savdo asks the seller about anything "
        "missing and exits before haggling if the answer does not fit. You pay 10% of savings, "
        "only on success. No savings, commission 0.</p>"
        "<form class='request' action='/request' method='get'>"
        "<div class='tabs'>"
        "<button type='button' class='tab on' data-cat='car'>Cars</button>"
        "<button type='button' class='tab' data-cat='phone'>Phones</button>"
        "<button type='button' class='tab' data-cat='rent'>Rent</button></div>"
        "<input type='hidden' id='f-category' name='category' value='car'>"
        + car_fields + phone_fields + rent_fields
        + "<div class='grid' style='margin-top:10px'>"
          "<label>City<input name='city' value='Tashkent'></label>"
          "<label>Budget (mln so'm)<input name='budget' value='120'></label>"
          "<label>Seller chat language<select name='lang'><option value='uz'>Uzbek</option><option value='ru'>Russian</option><option value='en'>English</option></select></label>"
          "</div>"
          "<button type='submit' class='go'>Find, check and haggle</button></form>"
    )


def request_payload(params: dict, sources=None) -> dict:
    """Structured request -> funnel + cards (deck slides 4-5)."""
    request = BuyerRequest.from_params(params)
    result = run_request_funnel(request, sources=sources)
    register_cards(result.cards)
    payload = result.to_dict()
    payload["cards"] = [c.to_dict() for c in result.cards]
    return payload


_STATUS_LABEL = {
    "best": "Best option", "backup": "Backup option",
    "no_deal": "Seller did not concede", "unconfirmed": "Waiting for seller confirmation",
}


def render_card_html(card: dict) -> str:
    agreed = card["agreed_price"] or "no deal"
    if card["paid"]:
        contact_html = (
            f"<div class='kv'><span>Seller</span><b>{html.escape(card['seller_contact'] or 'via listing link')}</b></div>"
            "<p class='paid-note'>Demo payment successful (Click/Payme simulation, no real money). "
            "Contact revealed.</p>"
        )
    elif card["contact_gated"]:
        contact_html = (
            "<div class='kv'><span>Seller</span><b class='gated'>hidden until payment</b></div>"
            "<form action='/card/pay' method='post' style='margin-top:10px'>"
            f"<input type='hidden' name='card_id' value='{html.escape(card['id'], quote=True)}'>"
            f"<button type='submit' class='paybtn'>Pay 10% (demo): {html.escape(card['commission'] or '0')}</button>"
            "<p class='line'>Demo payment simulates Click/Payme in the bot. No real money moves. "
            "Contact opens after payment, so nobody takes the contact and skips the fee.</p></form>"
        )
    else:
        contact_html = f"<div class='kv'><span>Seller</span><b>{html.escape(card['seller_contact'] or 'via listing link')}</b></div>"
    sim_note = (
        "<p class='line'>Haggle simulated with a scripted seller; live haggling runs in Telegram "
        "from your account. Inspection and documents stay with you.</p>"
        if card.get("simulated_haggle") else ""
    )
    clarify_html = ""
    if card.get("status") == "unconfirmed":
        question = next((t for who, t in (card.get("transcript") or []) if who == "bot"), "")
        clarify_html = (
            "<p class='line'><strong>Savdo asks the seller first</strong> (characteristics missing in the listing):</p>"
            f"<div class='chat'><div class='bubble buyer'><span class='who'>Savdo (for you)</span>{html.escape(question)}</div></div>"
            "<p class='line'>In Telegram the seller answers, Savdo checks the answer against your "
            "request, and only then haggles. A mismatch exits politely before any haggle.</p>"
        )
    return (
        "<div class='card rcard'>"
        f"<p class='status {html.escape(card['status'])}'>{html.escape(_STATUS_LABEL.get(card['status'], card['status']))}</p>"
        f"<h3>{html.escape(card['title'])}</h3>"
        f"<div class='kv'><span>Characteristics</span><b>{html.escape(card['characteristics'] or 'not stated')}</b></div>"
        f"<div class='kv'><span>Seller price</span><b>{html.escape(card['seller_price'])}</b></div>"
        f"<div class='kv'><span>After haggle</span><b>{html.escape(agreed)}</b></div>"
        f"<div class='kv'><span>Savings</span><b>{html.escape(card['savings'] or '0')}</b></div>"
        f"<div class='kv'><span>Commission (10%)</span><b>{html.escape(card['commission'] or '0')}</b></div>"
        f"<p class='line'>{html.escape(card['commission_note'])}</p>"
        + contact_html
        + clarify_html
        + sim_note
        + f"<div class='actions'><a class='buy' href='{html.escape(card['url'], quote=True)}' target='_blank' rel='noopener'>Open listing</a></div>"
        + "</div>"
    )


def render_request_html(payload: dict, lang: str = "en") -> str:
    req = payload["request"]
    funnel = payload["funnel"]
    steps = [
        ("seen", "New listings seen"),
        ("text_match", "Match by text"),
        ("confirmed", "Confirmed with seller"),
        ("agreed", "Agreed within budget"),
    ]
    funnel_html = "<div class='funnel'>"
    for i, (key, label) in enumerate(steps):
        if i:
            funnel_html += "<span class='farrow'>→</span>"
        funnel_html += f"<div class='fstep'><b>{funnel.get(key, 0)}</b><span>{label}</span></div>"
    funnel_html += "</div>"
    cards = "".join(render_card_html(c) for c in payload["cards"]) or (
        "<div class='empty'><p><strong>No cards yet.</strong> Nothing matched the filter this run. "
        "Loosen one characteristic (paint, mileage, budget) and run again.</p></div>"
    )
    body = (
        _header(lang)
        + f"<h2>Your request</h2><div class='card'><p class='line'><strong>{html.escape(req['summary'])}</strong></p>"
          f"<p class='line'>Budget {html.escape(fmt_uzs(req['budget_uzs']))}. "
          "Savdo checks characteristics, asks the seller about anything missing, "
          "exits before haggling on a mismatch, and never offers above your budget.</p></div>"
        + "<h2>Funnel of this run</h2>" + funnel_html
        + f"<p class='meta'>{html.escape(funnel['note'])}</p>"
        + "<h2>Result cards</h2>" + cards
        + "<p><a class='back' href='/'>New request</a> · <a class='back' href='/demo'>Guided demo</a> · "
          "<a class='back' href='/watch'>Watch a new post arrive</a></p>"
    )
    return _page("Savdo AI: your request", body)


def _header(lang: str = "en") -> str:
    s = get_strings(lang)
    langs = "".join(
        f"<a href='/?lang={code}' class='{'on' if code == lang else ''}'>{code.upper()}</a>"
        for code in ("en", "uz", "ru")
    )
    return (
        f"<nav class='top'><a href='/mentors'>{html.escape(s['mentors'])}</a>"
        f"<a href='/demo'>{html.escape(s['demo'])}</a>"
        f"<a href='/pitch'>{html.escape(s['pitch'])}</a>"
        f"<a href='/feedback'>{html.escape(s['feedback'])}</a>"
        f"<span class='langs'>{langs}</span></nav>"
        "<header class='hero'><h1>Savdo <span class='amber'>AI</span></h1>"
        f"<p class='promise'>{html.escape(s['promise'])}</p></header>"
    )


_CACHE: dict = {}
_CACHE_TTL = 600  # 10 minutes; mentor clicks stay instant


def search_payload(query: str, budget_raw: str, location: str = "", search_fn=None) -> dict:
    budget = parse_budget(budget_raw) if budget_raw else None
    key = (query.strip().lower(), budget, location.strip().lower())
    now = time.time()
    if search_fn is None:
        hit = _CACHE.get(key)
        if hit and now - hit[0] < _CACHE_TTL:
            payload = dict(hit[1])
            payload["cached"] = True
            payload["cached_age_s"] = int(now - hit[0])
            return payload
    fn = search_fn or search_market
    try:
        ranked, counts = fn(query, budget, buyer_location=location)
    except TypeError:  # injected test fns may take (query, budget) only
        ranked, counts = fn(query, budget)
    payload = {
        "query": query,
        "budget_usd": budget,
        "location": location,
        "sources": counts,
        "results": ranked_to_dicts(ranked),
        "cached": False,
        "cached_age_s": 0,
    }
    if search_fn is None:
        _CACHE[key] = (now, payload)
    return payload


def _note_class(note: str) -> str:
    if note in _DAMAGE_NOTES:
        return "note bad"
    if note in _WARN_NOTES or note.startswith("Battery ") and note[8:-1].isdigit() and int(note[8:-1]) < 85:
        return "note warn"
    if note in _GOOD_NOTES or note.startswith("Battery "):
        return "note good"
    return "note"


def render_results_html(payload: dict, lang: str = "en") -> str:
    cards = []
    budget = payload["budget_usd"]
    share_text = quote_plus(f"Savdo AI found this for me: {payload['query']} within ${int(budget) if budget else ''}")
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
            f"<button type='button' class='share copy-link' data-url='{html.escape(r['url'], quote=True)}'>Copy link</button>"
            f"<a class='share' href='https://t.me/share/url?url={quote_plus(r['url'])}&amp;text={share_text}' target='_blank' rel='noopener'>Share to Telegram</a>"
            "</div></div>"
        )
    if not cards:
        cards = ["<div class='empty'><p><strong>No listings found.</strong> Try a shorter name "
                 "(for example: iPhone 15 Pro), a higher budget, or one of the examples above.</p></div>"]
    sources = " · ".join(f"{k}: {v}" for k, v in payload["sources"].items())
    if payload.get("cached"):
        mins = max(1, round(payload.get("cached_age_s", 0) / 60))
        freshness = f"Cached results, refreshed {mins} min ago (cache keeps mentor clicks instant; re-search after 10 min for fresh listings)."
    else:
        freshness = "Live results, fetched just now."
    body = (
        _header(lang)
        + _search_form(payload["query"], str(int(budget)) if budget else "", payload.get("location", ""), lang)
        + f"<p class='meta'>{len(payload['results'])} option(s) · Budget {html.escape(fmt_usd(budget))} · Sources checked: {html.escape(sources)} · {html.escape(freshness)}</p>"
        + "".join(cards)
    )
    return _page(f"Savdo AI: {payload['query']}", body)


def render_home_html(lang: str = "en", joined: bool | None = None) -> str:
    s = get_strings(lang)
    c = stats.counters()
    counters_html = (
        "<div class='counters'>"
        f"<div class='counter'><b>{c.get('searches', 0)}</b><span>{html.escape(s['searches_run'])}</span></div>"
        f"<div class='counter'><b>{c.get('haggles', 0)}</b><span>{html.escape(s['haggles_run'])}</span></div>"
        f"<div class='counter'><b>{c.get('waitlist', 0)}</b><span>{html.escape(s['waitlist_count'])}</span></div>"
        "</div>"
    )
    qr = pages.qr_svg(pages.bot_url())
    qr_html = f"<div class='qr'>{qr}</div>" if qr else ""
    tg_html = (
        f"<h2>{html.escape(s['tg_title'])}</h2><div class='card tg'>{qr_html}"
        f"<div><p class='line'>{html.escape(s['tg_text'])}</p>"
        f"<p><a class='buy' style='display:inline-block;padding:10px 16px;border-radius:10px;text-decoration:none;font-weight:600' "
        f"href='{html.escape(pages.bot_url(), quote=True)}' target='_blank' rel='noopener'>{html.escape(s['tg_btn'])}: @{html.escape(pages.bot_username())}</a></p></div></div>"
    )
    joined_html = ""
    if joined is True:
        joined_html = f"<p class='demo-note'>{html.escape(s['joined'])}</p>"
    elif joined is False:
        joined_html = f"<p class='demo-note'>{html.escape(s['already'])}</p>"
    waitlist_html = (
        f"<h2>{html.escape(s['join_title'])}</h2>"
        f"<p class='meta'>{html.escape(s['join_text'])}</p>{joined_html}"
        "<form class='search' action='/waitlist' method='post'>"
        f"<label>{html.escape(s['name_opt'])}<input name='name'></label>"
        f"<label class='grow'>{html.escape(s['contact'])}<input name='contact' required placeholder='@username or you@email.com'></label>"
        f"<button type='submit'>{html.escape(s['join_btn'])}</button></form>"
    )
    body = (
        _header(lang)
        + _request_form(lang)
        + "<h2>Quick search</h2>"
        + _search_form(lang=lang)
        + counters_html
        + f"<p class='meta'>{html.escape(s['flags_note'])}</p>"
        + tg_html
        + waitlist_html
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
        lang = (params.get("lang") or ["en"])[0]
        if lang not in ("en", "uz", "ru"):
            lang = "en"
        if parsed.path == "/health":
            self._send_json({"ok": True, "service": "savdo-ai", "mcp": "/mcp"})
            return
        if parsed.path == "/mentors":
            probe = search_payload("iPhone 15 Pro Max", "500", search_fn=self.search_fn)
            self._send(
                pages.render_mentors(_page, _header, stats.counters(), probe.get("sources") or {}),
                "text/html; charset=utf-8",
            )
            return
        if parsed.path == "/pitch":
            self._send(pages.render_pitch(_page, _header), "text/html; charset=utf-8")
            return
        if parsed.path == "/feedback":
            self._send(pages.render_feedback(_page, _header), "text/html; charset=utf-8")
            return
        if parsed.path in ("/request", "/api/request"):
            flat = {k: v[0] for k, v in params.items()}
            if not (flat.get("model") or flat.get("q") or flat.get("category")):
                self._send_json({"error": "missing request fields"}, 400)
                return
            stats.bump("searches")
            payload = request_payload(flat)
            if parsed.path == "/api/request" or (params.get("format") or [""])[0] == "json":
                self._send_json(payload)
            else:
                self._send(render_request_html(payload, lang), "text/html; charset=utf-8")
            return
        if parsed.path == "/watch":
            self._send(pages.render_watch(_page, _header), "text/html; charset=utf-8")
            return
        if parsed.path in ("/demo", "/demo/transcript.txt"):
            stats.bump("demo_runs")
            payload = search_payload("iPhone 15 Pro Max", "500", search_fn=self.search_fn)
            pick = pages._pick_clean(payload.get("results") or []) or pages.FIXTURE
            haggle = haggle_demo_payload(pick["title"], str(pick["price_usd"]), "500", "uz")
            if parsed.path.endswith("transcript.txt"):
                self._send(pages.demo_transcript(haggle), "text/plain; charset=utf-8")
            else:
                self._send(
                    pages.render_demo_deck(_page, _header, render_card_html, payload),
                    "text/html; charset=utf-8",
                )
            return
        if parsed.path in ("/search", "/api/search"):
            query = (params.get("q") or [""])[0].strip()
            budget_raw = (params.get("budget") or [""])[0].strip()
            location = (params.get("location") or [""])[0].strip()
            if not query:
                self._send_json({"error": "missing q"}, 400)
                return
            stats.bump("searches")
            payload = search_payload(query, budget_raw, location, search_fn=self.search_fn)
            if parsed.path == "/api/search" or (params.get("format") or [""])[0] == "json":
                self._send_json(payload)
            else:
                self._send(render_results_html(payload, lang), "text/html; charset=utf-8")
            return
        if parsed.path == "/haggle":
            title = (params.get("title") or ["Item"])[0]
            price_raw = next((params[k][0] for k in ("price", "seller_price", "ask") if params.get(k)), "")
            budget_raw = next((params[k][0] for k in ("budget", "max", "max_price") if params.get(k)), "")
            stats.bump("haggles")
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
        joined_param = (params.get("joined") or [""])[0]
        joined = True if joined_param == "1" else (False if joined_param == "0" else None)
        self._send(render_home_html(lang, joined), "text/html; charset=utf-8")

    def do_POST(self):
        try:
            self._do_POST()
        except Exception as exc:  # never drop the connection (Railway 502)
            print(f"[web] POST failed: {type(exc).__name__}: {exc}")
            self._send_json({"error": "internal error, please retry"}, 500)

    def _read_form(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length > 0 else b""
        parsed = parse_qs(raw.decode("utf-8", "replace"))
        return {k: v[0] for k, v in parsed.items()}

    def _do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/card/pay":
            form = self._read_form()
            card = demo_pay(form.get("card_id", ""))
            if card is None:
                self._send_json({"error": "unknown card"}, 404)
                return
            stats.bump("demo_payments")
            if (parse_qs(parsed.query).get("format") or [""])[0] == "json":
                self._send_json({"ok": True, "demo_payment": True, "card": card.to_dict()})
                return
            body = (
                _header()
                + "<h2>Demo payment successful</h2>"
                + "<p class='paid-note'>Click/Payme simulation: no real money moved. "
                  "In the bot this payment happens inside Telegram, and the contact opens right after.</p>"
                + render_card_html(card.to_dict())
                + "<p><a class='back' href='/'>New request</a> · <a class='back' href='/demo'>Guided demo</a></p>"
            )
            self._send(_page("Savdo AI: contact revealed", body), "text/html; charset=utf-8")
            return
        if parsed.path == "/watch/simulate":
            result = pages.run_watch_simulation()
            register_cards(result["cards_objects"])
            if (parse_qs(parsed.query).get("format") or [""])[0] == "json":
                self._send_json(result["json"])
                return
            self._send(
                pages.render_watch_result(_page, _header, render_card_html, result),
                "text/html; charset=utf-8",
            )
            return
        if parsed.path == "/waitlist":
            form = self._read_form()
            try:
                total, added = stats.add_waitlist(form.get("contact", ""), form.get("name", ""))
            except ValueError as exc:
                self._send_json({"error": str(exc)}, 400)
                return
            if (parse_qs(parsed.query).get("format") or [""])[0] == "json":
                self._send_json({"ok": True, "added": added, "waitlist_total": total})
                return
            self.send_response(303)
            self.send_header("Location", f"/?joined={'1' if added else '0'}")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if parsed.path == "/feedback":
            form = self._read_form()
            try:
                total = stats.add_feedback(form.get("rating", ""), form.get("worked", ""), form.get("confused", ""))
            except ValueError as exc:
                self._send_json({"error": str(exc)}, 400)
                return
            if (parse_qs(parsed.query).get("format") or [""])[0] == "json":
                self._send_json({"ok": True, "feedback_total": total})
                return
            self._send(pages.render_feedback(_page, _header, done=True), "text/html; charset=utf-8")
            return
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
