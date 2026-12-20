"""Savdo AI website: product site + MCP over HTTP.

Endpoints:
  GET  /                              home (search console + results entry)
  GET  /search?q=...&budget=500       HTML results (add &format=json for JSON)
  GET  /api/search?q=...&budget=500   JSON results
  GET  /request                       structured request -> funnel + cards
  GET  /haggle?title=...&price=530&budget=500&lang=uz
                                      simulated haggle demo for one listing
  GET  /demo                          guided 3-step demo
  GET  /proof                         real listings, engine negotiations
  GET  /health                        {"ok": true}
  GET  /api/waitlist                  waitlist stored count (no contacts)
  POST /api/waitlist                  join early access (JSON; validated, deduped)
  POST /waitlist                      same, form fallback with redirect
  POST /mcp                           MCP JSON-RPC (tools for other AIs)

Runs on 0.0.0.0:$PORT (Railway sets PORT). Stdlib only, inline CSS/JS
from ui.py, no external assets. Search needs no Telegram tokens, so
anyone can test in a browser before the bot is configured.
"""

from __future__ import annotations

import hmac
import html
import json
import os
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

import agent_run
import pages
import stats
import ui
from i18n import get_strings
from search import parse_budget, ranked_to_dicts, search_market
from search.funnel import demo_pay, get_card, register_cards, run_request_funnel
from search.market_floor import DAMAGE_NOTES, SERVICE_WORDS, is_credible, market_floor
from search.normalize import fmt_usd, fmt_uzs, uzs_per_usd
from engine.money import commission_quote, fee_enabled, make_invoice, pay_invoice_demo, refund_policy, savings_proof_card
from engine import partners as partner_offers
from search.requests import BuyerRequest

_CSS = ui.CSS
_JS = ui.JS

_BASE_URL = "https://savdo-ai-production.up.railway.app"
_OG_LOCALES = {"en": "en_US", "uz": "uz_UZ", "ru": "ru_RU"}

_FAVICON_SVG = (
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 40 40'>"
    "<rect width='40' height='40' rx='10' fill='#e03124'/>"
    "<path d='M12 26c2 2.4 4.6 3.4 7.6 3.4 4.4 0 7.4-2.2 7.4-5.6 0-3-2-4.4-6.2-5.4-2.9-.7-4-1.4-4-2.9 0-1.5 1.4-2.5 3.5-2.5 2 0 3.9.8 5.6 2.3l2.2-2.8C25.8 10.4 23 9.2 20.2 9.2c-4.3 0-7.2 2.2-7.2 5.6 0 3 1.9 4.5 6 5.5 3 .7 4.1 1.5 4.1 3 0 1.6-1.5 2.7-3.8 2.7-2.2 0-4.2-1-6-2.9z' fill='#fff'/></svg>"
)

_KNOWN_PATHS = {
    "/", "/proof", "/demo", "/seller", "/realestate", "/watch",
    "/feedback", "/search", "/request", "/haggle", "/offline",
}

# --- Security hardening (round 6) -------------------------------------
# The public site is shown to judges and mentors; these limits keep a
# hammering client from exhausting threads, memory, or search quota
# while staying far above normal demo use.

MAX_BODY_BYTES = 64 * 1024        # POST bodies larger than this: 413
MAX_QUERY_CHARS = 2000            # free-text query fields longer: 400
MAX_URL_CHARS = 8192              # request targets longer: 414

# Inline <script>/<style> blocks are part of the design (ui.py), so
# script/style keep 'unsafe-inline'; everything else is locked to this
# origin. External listing links are plain <a> navigations and are not
# affected. img-src allows https: so listing photos can load if shown.
_CSP = (
    "default-src 'self'; script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; img-src 'self' data: https:; "
    "media-src 'self'; connect-src 'self'; font-src 'self' data:; "
    "object-src 'none'; base-uri 'self'; form-action 'self'; "
    "frame-ancestors 'none'"
)

# Per-IP sliding-window limits: bucket -> (max requests, window seconds).
# Polling reads (/api/activity, /api/agent/run/<id>) stay unlimited:
# they are cheap in-memory reads the console depends on. Limits are
# sized for a demo room behind one venue NAT (many judges, one IP)
# while still stopping scripted hammering within a minute.
_RATE_LIMITS = {
    "agent_run": (20, 60),
    "waitlist": (20, 60),
    "commission_quote": (60, 60),
    "mcp": (60, 60),
    "warm": (2, 60),
    "export": (10, 60),
    "search": (120, 60),
    "card_pay": (30, 60),
    "feedback": (20, 60),
    "watch_simulate": (20, 60),
}
_rate_lock = threading.Lock()
_rate_hits: dict[tuple[str, str], list[float]] = {}


def _reset_rate_limits() -> None:
    """Clear all rate-limit windows (tests; never called in serving)."""
    with _rate_lock:
        _rate_hits.clear()


def _rate_limit_retry(bucket: str, ip: str) -> int | None:
    """Record a hit; return None if allowed, else Retry-After seconds.

    SAVDO_RATELIMIT=0 disables limiting (local debugging only).
    """
    if os.environ.get("SAVDO_RATELIMIT", "1").strip() == "0":
        return None
    limit, window = _RATE_LIMITS[bucket]
    now = time.monotonic()
    key = (bucket, ip)
    with _rate_lock:
        hits = [t for t in _rate_hits.get(key, []) if now - t < window]
        if len(hits) >= limit:
            _rate_hits[key] = hits
            return max(1, int(window - (now - hits[0])) + 1)
        hits.append(now)
        _rate_hits[key] = hits
        if len(_rate_hits) > 4096:  # bound memory under IP churn
            for stale in [k for k, v in _rate_hits.items()
                          if not v or now - v[-1] >= window]:
                del _rate_hits[stale]
    return None


# Cap simultaneous handler threads so slow clients cannot starve the
# process; excess requests get an honest 503 instead of queueing.
_CONCURRENCY = threading.BoundedSemaphore(32)


def _safe_message(message: str, fallback: str = "invalid request") -> str:
    """User-facing error text without internals (paths, tracebacks)."""
    text = str(message or "").strip()
    if not text or len(text) > 160:
        return fallback
    low = text.lower()
    if any(bad in low for bad in ("traceback", 'file "', ".py", "/home/",
                                  "/app/", "\\")):
        return fallback
    if text.startswith("/") or ".." in text:
        return fallback
    return text

_DAMAGE_NOTES = DAMAGE_NOTES
_WARN_NOTES = {"Case scratches/damage"}
_GOOD_NOTES = {"Like new / ideal condition", "Warranty", "Box and documents", "Battery replaced"}


def _nav(lang: str = "en", active: str = "") -> str:
    s = get_strings(lang)
    links = [
        ("search", "/", s.get("nav_search", "Search")),
        ("how", "/#how", s.get("nav_how", "How it works")),
        ("pricing", "/#pricing", s.get("nav_pricing", "Pricing")),
        ("trust", "/#trust", s.get("nav_trust", "Trust & safety")),
        ("demo", "/demo", s.get("nav_demo", "Demo")),
        ("proof", "/proof", s.get("nav_proof", "Proof")),
        ("early", "/#waitlist", s.get("nav_early", "Early access")),
    ]
    links_html = "".join(
        f"<a href='{href}' class='{'on' if key == active else ''}'>{html.escape(label)}</a>"
        for key, href, label in links
    )
    langs = "".join(
        f"<a href='/?lang={code}' class='{'on' if code == lang else ''}' aria-label='Language {code}'>{code.upper()}</a>"
        for code in ("en", "uz", "ru")
    )
    return (
        "<nav class='top'><div class='nav-in'>"
        f"<a class='logo' href='/'>{ui.logo_svg()}<span>Savdo <span class='ai'>AI</span></span></a>"
        f"<div class='nav-links'>{links_html}</div>"
        "<div class='nav-right'>"
        f"<div class='cur-toggle' role='group' aria-label='{html.escape(s.get('a11y_currency', 'Currency'), quote=True)}'>"
        "<button type='button' data-cur-btn='usd' class='on' aria-pressed='true'>USD</button>"
        "<button type='button' data-cur-btn='uzs' aria-pressed='false'>UZS</button></div>"
        f"<div class='langs'>{langs}</div>"
        f"<a class='cta' href='/#start'>{html.escape(s.get('start_free', 'Start free'))}</a>"
        "</div></div></nav>"
    )


_CHECK = "<svg width='16' height='16' viewBox='0 0 24 24' aria-hidden='true'><path d='M4 12.5l5 5L20 6.5' fill='none' stroke='#0e7c4f' stroke-width='2.6' stroke-linecap='round' stroke-linejoin='round'/></svg>"

def _footer(lang: str = "en") -> str:
    s = get_strings(lang)
    e = html.escape
    return (
        "<footer><div class='frow'>"
        f"<div><strong style='color:var(--text)'>Savdo AI</strong> · {e(s.get('footer_city', 'Tashkent, Uzbekistan'))}</div>"
        f"<div class='flinks'><a href='/'>{e(s.get('nav_search', 'Search'))}</a><a href='/#pricing'>{e(s.get('nav_pricing', 'Pricing'))}</a>"
        f"<a href='/#trust'>{e(s.get('nav_trust', 'Trust & safety'))}</a><a href='/#faq'>FAQ</a><a href='/demo'>{e(s.get('nav_demo', 'Demo'))}</a>"
        f"<a href='/proof'>{e(s.get('nav_proof', 'Proof'))}</a><a href='/seller'>{e(s.get('footer_for_sellers', 'For sellers'))}</a><a href='/#waitlist'>{e(s.get('nav_early', 'Early access'))}</a>"
        f"<a href='https://t.me/savdo_ai_test' target='_blank' rel='noopener'>{e(s.get('footer_live_channel', 'Live channel'))}</a>"
        f"<a href='/feedback'>{e(s.get('feedback', 'Feedback'))}</a></div></div>"
        f"<div class='fsmall'>{e(s.get('footer_tagline', 'We find it. We haggle. You save. Free for buyers; partners pay Savdo.'))}</div>"
        "<div class='wordmark' aria-hidden='true'>SAVDO <span class='ai'>AI</span></div>"
        "</footer>"
    )


_JS_KEYS = (
    "joined", "already", "res_compare", "res_in_budget", "res_above_budget",
    "res_not_listed", "res_location", "res_source", "cmp_selected",
    "cmp_price", "cmp_fit", "cmp_condition", "cmp_why", "note_no_damage",
    "card_open_listing", "proof_open", "res_copy", "wl_invalid", "join_btn",
    "calc_uzs_in", "calc_no_sav",
)


def _js_strings(lang: str = "en") -> str:
    """Localized strings for ui.JS, injected before the script runs."""
    s = get_strings(lang)
    payload = {k: v for k, v in s.items() if k.startswith("js_")}
    for k in _JS_KEYS:
        if k in s:
            payload[k] = s[k]
    return (
        "<script>window.SAVDO_LANG=" + json.dumps(lang)
        + ";window.SAVDO_T=" + json.dumps(payload, ensure_ascii=False)
        + ";</script>"
    )


# Render-time translation for the closed set of English reason/note
# strings produced by search/rank.py and search/condition.py. The
# engine keeps English codes internally; pages show localized text.
_NOTE_KEYS = {
    "Display replaced": "note_display_replaced",
    "No IMEI registration (SIM may not work in UZ)": "note_imei",
    "Display damage": "note_display_damage",
    "iCloud bypass (locked-device risk)": "note_bypass",
    "Camera damage": "note_camera",
    "Case scratches/damage": "note_case",
    "SIM card not reading": "note_sim",
    "Back cover broken": "note_back_cover",
    "Speaker not working": "note_speaker",
    "Face ID not working": "note_faceid",
    "Like new / ideal condition": "note_like_new",
    "No damage mentioned": "note_no_damage",
    "Warranty": "note_warranty",
    "Box and documents": "note_box",
    "Battery replaced": "note_battery_replaced",
}

_REASON_KEYS = {
    "Service, not a phone": "reason_service",
    "Does not match your request": "reason_mismatch",
    "Accessory, not a phone": "reason_accessory",
    "Parts/accessory, not a car": "reason_parts",
    "Motorcycle, not a car": "reason_moto",
    "iCloud bypass, locked-device risk": "reason_bypass",
    "SIM card not reading, check before buying": "reason_sim",
    "No IMEI registration, check the SIM works": "reason_imei",
    "Above budget, haggle target": "reason_above_budget",
    "Price looks too low, verify with seller": "reason_too_low",
    "Far below market, verify the full price": "reason_below_market",
    "Screen replaced, price reflects it": "reason_screen_replaced",
    "Display damage, price reflects it": "reason_display_damage",
    "Camera issue, check before buying": "reason_camera",
    "Cheapest clean option": "reason_cheapest_clean",
    "Clean condition, fair price": "reason_clean_fair",
    "No price listed, ask the seller": "reason_no_price",
    "Good value in budget": "reason_good_value",
    "Worth a look": "reason_worth_look",
}


def _t_note(note: str, s: dict) -> str:
    m = re.fullmatch(r"Battery (\d+)%", note or "")
    if m:
        return s.get("note_battery", "Battery {n}%").format(n=m.group(1))
    return s.get(_NOTE_KEYS.get(note, ""), note)


def _t_reason(reason: str, s: dict) -> str:
    m = re.fullmatch(r"Low battery \((\d+)%\) but great price", reason or "")
    if m:
        return s.get("reason_low_battery", reason).format(n=m.group(1))
    return s.get(_REASON_KEYS.get(reason, ""), reason)


def _risk_level(level: str, s: dict) -> str:
    return s.get("risk_" + str(level or "low"), str(level or "low"))


def _page(title: str, body: str, lang: str = "en", active: str = "",
          description: str | None = None, path: str = "/",
          noindex: bool = False) -> str:
    s = get_strings(lang)
    e = html.escape
    desc = description or s.get(
        "meta_desc",
        "Savdo AI: an agent that buys for you. It finds cars and phones, "
        "checks characteristics, haggles in Uzbek and Russian, and brings "
        "the best option. Free for buyers: partners pay Savdo.")
    url = _BASE_URL + path
    og_image = _BASE_URL + "/og.png"
    robots = "<meta name='robots' content='noindex'>" if noindex else ""
    return (
        "<!doctype html><html lang='" + lang + "'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        "<meta name='theme-color' content='#ffffff'>"
        + robots
        + f"<meta name='description' content='{e(desc, quote=True)}'>"
        + f"<link rel='canonical' href='{e(url, quote=True)}'>"
        + "<link rel='icon' type='image/svg+xml' href='/favicon.svg'>"
        + "<link rel='apple-touch-icon' href='/icon-180.png'>"
        + "<meta property='og:type' content='website'>"
        + "<meta property='og:site_name' content='Savdo AI'>"
        + f"<meta property='og:title' content='{e(title, quote=True)}'>"
        + f"<meta property='og:description' content='{e(desc, quote=True)}'>"
        + f"<meta property='og:url' content='{e(url, quote=True)}'>"
        + f"<meta property='og:image' content='{og_image}'>"
        + "<meta property='og:image:width' content='1200'>"
        + "<meta property='og:image:height' content='630'>"
        + "<meta property='og:image:alt' content='Savdo AI: tell Savdo what to buy. It finds, checks, and haggles.'>"
        + f"<meta property='og:locale' content='{_OG_LOCALES.get(lang, 'en_US')}'>"
        + "<meta name='twitter:card' content='summary_large_image'>"
        + f"<meta name='twitter:title' content='{e(title, quote=True)}'>"
        + f"<meta name='twitter:description' content='{e(desc, quote=True)}'>"
        + f"<meta name='twitter:image' content='{og_image}'>"
        + f"<title>{e(title)}</title><style>{_CSS}</style></head>"
        "<body>"
        + f"<a class='skip-link' href='#main'>{e(s.get('a11y_skip', 'Skip to content'))}</a>"
        + _nav(lang, active)
        + f"<main class='wrap' id='main' tabindex='-1'>{body}{_footer(lang)}</main>"
        + (f"<nav class='bottombar' aria-label='{e(s.get('a11y_quick_actions', 'Quick actions'), quote=True)}'>"
           f"<a href='/demo'>{e(s.get('nav_demo', 'Demo'))}</a>"
           f"<a class='primary' href='/#start'>{e(s.get('nav_search', 'Search'))}</a>"
           f"<a href='/#waitlist'>{e(s.get('nav_waitlist', 'Waitlist'))}</a></nav>")
        + "<div class='toasts' id='toasts' aria-live='polite'></div>"
        + _js_strings(lang)
        + _JS
        + "</body></html>"
    )


def render_not_found(lang: str = "en") -> str:
    """Branded 404: honest dead end with the three live doors."""
    s = get_strings(lang)
    e = html.escape
    body = (
        "<div class='notfound'>"
        "<div class='code' aria-hidden='true'>404</div>"
        f"<h1>{e(s.get('notfound_title', 'Page not found'))}</h1>"
        f"<p>{e(s.get('notfound_text', 'This page does not exist.'))}</p>"
        "<div class='nf-links'>"
        f"<a class='nf-home' href='/'>{e(s.get('nav_search', 'Search'))}</a>"
        f"<a class='nf-alt' href='/proof'>{e(s.get('nav_proof', 'Proof'))}</a>"
        f"<a class='nf-alt' href='/demo'>{e(s.get('nav_demo', 'Demo'))}</a>"
        "</div></div>"
        + _search_form(lang=lang, compact=True)
    )
    return _page("Savdo AI: page not found", body, lang=lang,
                 path="/404", noindex=True)


def _header(lang: str = "en") -> str:
    """Compact page head for sub-pages (nav lives in _page)."""
    s = get_strings(lang)
    return (
        "<header class='pagehead'>"
        f"<span class='eyebrow'><span class='dot'></span>{html.escape(s.get('hero_eyebrow', 'Cars and phones · Uzbekistan'))}</span>"
        "<h1>Savdo <span class='accent'>AI</span></h1>"
        f"<p class='promise'>{html.escape(s['promise'])}</p></header>"
    )


def _search_form(query: str = "iPhone 15 Pro Max", budget: str = "500", location: str = "", lang: str = "en", compact: bool = False) -> str:
    s = get_strings(lang)
    chips = (
        f"<div class='chips' role='group' aria-label='{html.escape(s['try'], quote=True)}'><span class='lbl' aria-hidden='true'>{html.escape(s['try'])}</span>"
        "<button type='button' class='chip' data-q='iPhone 15 Pro Max' data-budget='500'>iPhone 15 Pro Max · $500</button>"
        "<button type='button' class='chip' data-q='iPhone 17 Pro Max' data-budget='500'>iPhone 17 Pro Max · $500</button>"
        "<button type='button' class='chip' data-q='Cobalt' data-budget='8000'>Cobalt · $8,000</button>"
        f"<button type='button' class='chip' data-q='2 xonali kvartira Toshkent' data-budget='500'>{html.escape(s.get('chip_rent', '2-room rent, Tashkent · $500'))}</button>"
        f"<a class='chip' href='/realestate' style='text-decoration:none'>{html.escape(s.get('chip_realestate', 'Buy apartment · soon'))}</a></div>"
        "<div class='chips' id='history-chips'></div>"
    )
    form = (
        "<form id='search-form' action='/search' method='get'>"
        f"<input type='hidden' name='lang' value='{html.escape(lang, quote=True)}'>"
        "<div class='quickrow'>"
        f"<label class='grow'>{html.escape(s['what'])}<input id='f-q' name='q' value='{html.escape(query, quote=True)}' autocomplete='off'></label>"
        f"<label>{html.escape(s['budget'])}<input id='f-budget' name='budget' value='{html.escape(budget, quote=True)}' inputmode='numeric'></label>"
        f"<label>{html.escape(s['city'])}<input id='f-location' name='location' value='{html.escape(location, quote=True)}' placeholder='Tashkent'></label>"
        f"<button type='submit' id='search-btn' data-busy='{html.escape(s['searching'], quote=True)}'>{html.escape(s['find'])}</button>"
        "</div></form>"
    )
    if compact:
        return f"<div class='console' style='margin-top:18px'>{form}{chips}</div>"
    return form + chips


def _request_form(lang: str = "en") -> str:
    """Structured buyer request (deck slide 3, step 1) inside the console."""
    s = get_strings(lang)
    e = html.escape
    car_fields = (
        "<div class='fgrid filt' id='fields-car'>"
        f"<label>{e(s.get('form_make', 'Make'))}<input name='make' value='Chevrolet'></label>"
        f"<label>{e(s.get('form_model', 'Model'))}<input name='model' value='Cobalt'></label>"
        f"<label>{e(s.get('form_year_from', 'Year from'))}<input name='year_min' value='2019' inputmode='numeric'></label>"
        f"<label>{e(s.get('form_year_to', 'Year to'))}<input name='year_max' value='2022' inputmode='numeric'></label>"
        f"<label>{e(s.get('form_max_mileage', 'Max mileage (ming km)'))}<input name='max_mileage_km' value='80' inputmode='numeric'></label>"
        f"<label>{e(s.get('form_gearbox', 'Gearbox'))}<select name='transmission'><option value='automatic'>{e(s.get('form_automatic', 'Automatic'))}</option><option value='manual'>{e(s.get('form_manual', 'Manual'))}</option><option value=''>{e(s.get('form_any', 'Any'))}</option></select></label>"
        f"<label>{e(s.get('form_fuel', 'Fuel'))}<select name='fuel'><option value='petrol'>{e(s.get('form_petrol', 'Petrol'))}</option><option value='diesel'>{e(s.get('form_diesel', 'Diesel'))}</option><option value='gas'>{e(s.get('form_gas', 'Gas'))}</option><option value='electric'>{e(s.get('form_electric', 'Electric'))}</option><option value=''>{e(s.get('form_any', 'Any'))}</option></select></label>"
        f"<label>{e(s.get('form_paint', 'Paint'))}<select name='paint'><option value='no_paint'>{e(s.get('form_no_paint', 'No paint'))}</option><option value='any'>{e(s.get('form_any', 'Any'))}</option></select></label>"
        "</div>"
    )
    phone_fields = (
        "<div class='fgrid filt' id='fields-phone' style='display:none'>"
        f"<label>{e(s.get('form_model', 'Model'))}<input name='model' value='iPhone 13' disabled></label>"
        f"<label>{e(s.get('form_storage', 'Storage'))}<select name='storage_gb' disabled><option value='128'>128 GB</option><option value='64'>64 GB</option><option value='256'>256 GB</option><option value='512'>512 GB</option><option value=''>{e(s.get('form_any', 'Any'))}</option></select></label>"
        f"<label>{e(s.get('form_battery_min', 'Battery at least %'))}<input name='battery_min_pct' value='85' inputmode='numeric' disabled></label>"
        f"<label>{e(s.get('form_repair', 'Repair'))}<select name='repair' disabled><option value='never_opened'>{e(s.get('form_never_opened', 'Never opened'))}</option><option value='any'>{e(s.get('form_any', 'Any'))}</option></select></label>"
        "</div>"
    )
    rent_fields = (
        "<div class='fgrid filt' id='fields-rent' style='display:none'>"
        f"<label>{e(s.get('form_rooms', 'Rooms'))}<input name='rooms' value='2' inputmode='numeric' disabled></label>"
        "</div>"
    )
    return (
        "<form id='request-form' action='/request' method='get'>"
        f"<div class='tabs' role='tablist' aria-label='{e(s.get('wl_cat', 'Category'), quote=True)}'>"
        f"<button type='button' class='tab on' role='tab' aria-selected='true' data-cat='car'>{e(s.get('wl_cat_car', 'Cars'))}</button>"
        f"<button type='button' class='tab' role='tab' aria-selected='false' data-cat='phone'>{e(s.get('wl_cat_phone', 'Phones'))}</button>"
        f"<button type='button' class='tab' role='tab' aria-selected='false' data-cat='rent'>{e(s.get('wl_cat_rent', 'Rent'))}</button></div>"
        "<input type='hidden' id='f-category' name='category' value='car'>"
        f"<button type='button' class='filters-toggle' id='filters-toggle' aria-expanded='false' aria-controls='fields-car fields-phone fields-rent'>{e(s.get('form_filters', 'Filters'))} <span class='fbadge' id='filters-badge' hidden>0</span></button>"
        + car_fields + phone_fields + rent_fields
        + "<div class='fgrid' style='margin-top:12px'>"
          f"<label>{e(s.get('form_city', 'City'))}<input name='city' value='Tashkent'></label>"
          f"<label>{e(s.get('form_budget_mln', 'Budget (mln so' + chr(39) + 'm)'))}<input name='budget' value='120'></label>"
          f"<label>{e(s.get('form_chat_lang', 'Seller chat language'))}<select name='lang'><option value='uz'>{e(s.get('form_lang_uz', 'Uzbek'))}</option><option value='ru'>{e(s.get('form_lang_ru', 'Russian'))}</option><option value='en'>{e(s.get('form_lang_en', 'English'))}</option></select></label>"
          "</div>"
          f"<button type='submit' class='go' id='request-btn' data-busy='{e(s['searching'], quote=True)}'>{e(s.get('form_go', 'Find, check and haggle'))}</button>"
          f"<p class='console-note'>{e(s.get('console_note', 'Characteristics work as a filter. Savdo is free for buyers: partners pay Savdo, you pay nothing.'))}</p>"
          "</form>"
    )


def _band_from_flows(flows, request) -> dict | None:
    """Market price band from funnel flows (same rule as agent runs)."""
    pseudo = []
    for f in flows or []:
        listing = getattr(f, "listing", None)
        if listing is None or not getattr(listing, "price_usd", None):
            continue
        pseudo.append({
            "price_usd": listing.price_usd,
            "title": listing.title or "",
            "damage_flags": getattr(listing, "damage_flags", None) or [],
            "condition_notes": getattr(listing, "condition_notes", None) or [],
            "reason": "",
        })
    return agent_run._price_band(pseudo, request)


def _enrich_cards(cards: list, band: dict | None, category: str,
                  model_text: str) -> list:
    """Attach display-only fields: vs-median %, installment offer.

    Runs after ranking; partner data never feeds card order.
    """
    offer = partner_offers.installment_offer(category or "", model_text or "")
    rate = uzs_per_usd()
    for card in cards:
        price_usd = (card.get("seller_price_uzs") or 0) / rate if rate else None
        card["vs_median_pct"] = _vs_median_pct(price_usd, band)
        if offer:
            card["installment_offer"] = {"offer_id": offer.get("offer_id")}
        card.setdefault("request_id", card.get("id") or "")
    return cards


def request_payload(params: dict, sources=None) -> dict:
    """Structured request -> funnel + cards (deck slides 4-5)."""
    request = BuyerRequest.from_params(params)
    result = run_request_funnel(request, sources=sources)
    register_cards(result.cards)
    payload = result.to_dict()
    band = _band_from_flows(result.flows, request)
    model_text = " ".join(
        [request.summary()] + [c.title for c in result.cards[:1]])
    payload["price_band"] = band
    payload["category"] = request.category
    payload["model_text"] = model_text
    payload["deal_state"] = (
        "deal" if any(c.outcome == "agreed" for c in result.cards) else "gap")
    payload["cards"] = _enrich_cards(
        [c.to_dict() for c in result.cards], band, request.category, model_text)
    return payload


_STATUS_KEYS = {
    "best": "status_best", "backup": "status_backup",
    "no_deal": "status_no_deal", "unconfirmed": "status_unconfirmed",
    "flagged": "status_flagged",
}

_STATUS_LABEL = {
    "best": "Best option", "backup": "Backup option",
    "no_deal": "Seller did not concede", "unconfirmed": "Waiting for seller confirmation",
    "flagged": "Condition flagged: check carefully before paying",
}


def _status_label(status: str, s: dict) -> str:
    return s.get(_STATUS_KEYS.get(status, ""), _STATUS_LABEL.get(status, status))


def _transcript_rows(transcript: list, lang: str = "en") -> str:
    s = get_strings(lang)
    rows = []
    for who, text in transcript or []:
        if who == "bot":
            rows.append(
                "<div class='msgrow buyer'><div class='bubble buyer'>"
                f"<span class='who'>{html.escape(s.get('card_who_savdo', 'Savdo (for you)'))}</span>{html.escape(text)}</div>"
                "<div class='avatar' aria-hidden='true'>S</div></div>"
            )
        elif who == "seller":
            rows.append(
                "<div class='msgrow seller-row'><div class='avatar seller' aria-hidden='true'>?</div>"
                f"<div class='bubble seller'><span class='who'>{html.escape(s.get('card_who_seller', 'Seller'))}</span>{html.escape(text)}</div></div>"
            )
        else:
            rows.append(f"<div class='bubble system'>{html.escape(text)}</div>")
    return "".join(rows)


def _cur_span(usd_value: float, rate: float) -> str:
    """A price that follows the USD/UZS toggle (same classes as cards)."""
    usd_txt = fmt_usd(usd_value)
    uzs_txt = fmt_uzs(int(round(float(usd_value) * rate)))
    return (
        f"<span class='price price-main' data-usd='{html.escape(usd_txt, quote=True)}' "
        f"data-uzs='{html.escape(uzs_txt, quote=True)}'>{html.escape(usd_txt)}</span>"
    )


def _anchor_html(band: dict | None, lang: str, show_empty: bool = True) -> str:
    """Market price anchor: median + p25-p75 range + listing count.

    Orientation from this search's credible listings, never a
    valuation. Fewer than 3 prices (band None) shows the
    not-enough-listings line instead.
    """
    s = get_strings(lang)
    e = html.escape
    if not band or not band.get("count"):
        if not show_empty:
            return ""
        return (
            "<div class='anchor anchor-empty'>"
            f"<b>{e(s.get('anchor_title', 'Market price anchor'))}</b>"
            f"<p class='line'>{e(s.get('anchor_not_enough', 'Not enough listings for a market price anchor.'))}</p></div>"
        )
    rate = uzs_per_usd()
    line = s.get(
        "anchor_line",
        "Market median: {median} · usually {lo} to {hi} · from {n} listings",
    )
    # Build the line with toggle-aware price spans in place of the
    # {median}/{lo}/{hi} placeholders.
    parts = re.split(r"(\{median\}|\{lo\}|\{hi\}|\{n\})", line)
    spans = {
        "{median}": _cur_span(float(band["median_usd"]), rate),
        "{lo}": _cur_span(float(band["p25_usd"]), rate),
        "{hi}": _cur_span(float(band["p75_usd"]), rate),
        "{n}": e(str(int(band["count"]))),
    }
    line_html = "".join(spans.get(p, e(p)) for p in parts)
    return (
        "<div class='anchor'>"
        f"<b>{e(s.get('anchor_title', 'Market price anchor'))}</b>"
        f"<p class='anchor-line'>{line_html}</p>"
        f"<p class='line anchor-cap'>{e(s.get('anchor_caption', "Orientation from this search listings, not a valuation. Bait prices are excluded."))}</p></div>"
    )


def _vs_median_pct(price_usd, band: dict | None) -> float | None:
    if not band or not band.get("median_usd") or not price_usd:
        return None
    median = float(band["median_usd"])
    if median <= 0:
        return None
    return (float(price_usd) - median) / median * 100.0


def _vs_median_html(pct: float | None, s: dict) -> str:
    if pct is None:
        return ""
    e = html.escape
    shown = f"{abs(pct):.0f}"
    if pct > 0.5:
        text = s.get("vs_median_above", "Seller price is {x}% above the market median").format(x=shown)
        cls = "vs-above"
    elif pct < -0.5:
        text = s.get("vs_median_below", "Seller price is {x}% below the market median").format(x=shown)
        cls = "vs-below"
    else:
        text = s.get("vs_median_at", "Seller price is at the market median")
        cls = "vs-at"
    return f"<p class='line {cls}'>{e(text)}</p>"


def _partner_offer_html(offer: dict, lang: str, request_id: str = "") -> str:
    s = get_strings(lang)
    e = html.escape
    title = offer.get(f"title_{lang}") or offer.get("title") or ""
    price = ""
    if offer.get("price_uzs"):
        price = f"<div class='pricerow'><span class='price'>{e(fmt_uzs(int(offer['price_uzs'])))}</span></div>"
    note = ""
    if offer.get("installment_note"):
        note = f"<p class='line'>{e(s.get('partner_installments_note', 'Installments: {x}').format(x=str(offer['installment_note'])))}</p>"
    btn_label = (s.get("partner_installment_btn", "Buy in installments")
                 if offer.get("type") in partner_offers.FINANCE_TYPES
                 else s.get("partner_see_btn", "See partner offer"))
    go = f"/go/{quote_plus(str(offer.get('offer_id', '')))}"
    if request_id:
        go += f"?rid={quote_plus(str(request_id))}&src=web"
    return (
        "<article class='pcard'>"
        f"<span class='adlabel'>{e(s.get('partner_ad', 'Partner · Ad'))}</span>"
        f"<h3>{e(str(title))}</h3>"
        + price + note
        + f"<div class='actions'><a class='buy' href='{e(go, quote=True)}' rel='sponsored noopener'>{e(btn_label)}</a></div>"
        + "</article>"
    )


def _partners_block_html(category: str, model_text: str, deal_state: str,
                         lang: str, request_id: str = "") -> str:
    """Labeled partner offers, separate from buyer cards.

    Computed from the finished result only; never feeds ranking.
    """
    offers = partner_offers.match_offers(category or "", model_text or "", deal_state)
    if not offers:
        return ""
    s = get_strings(lang)
    e = html.escape
    cards = "".join(_partner_offer_html(o, lang, request_id) for o in offers)
    return (
        "<section class='partners' aria-label='" + e(s.get("partners_title", "Partner offers"), quote=True) + "'>"
        f"<h3>{e(s.get('partners_title', 'Partner offers'))}</h3>"
        f"<p class='line'>{e(s.get('partner_note', "Partner offers sit after your results and never change which option Savdo calls best. Prices belong to the partners."))}</p>"
        f"<div class='partners-grid'>{cards}</div></section>"
    )


def render_card_html(card: dict, lang: str = "en") -> str:
    s = get_strings(lang)
    e = html.escape
    agreed = card["agreed_price"] or s.get("card_no_deal", "no deal")
    if not fee_enabled():
        # Lead-gen pivot: no commission line, no pay button; the
        # seller contact and listing link are open immediately.
        contact = card.get("seller_contact") or ""
        if contact.startswith("http"):
            contact = s.get("card_via_listing", "via listing link")
        contact_html = (
            f"<div class='kv'><span>{e(s.get('card_seller', 'Seller'))}</span>"
            f"<b>{e(contact or s.get('card_via_listing', 'via listing link'))}</b></div>"
            f"<p class='paid-note'>{e(s.get('card_free_line', 'Free for buyers. The seller contact and listing link are open.'))}</p>"
        )
        return _render_card_body(card, lang, s, agreed, contact_html, fee_on=False)
    if card["paid"]:
        contact_html = (
            f"<div class='kv'><span>{e(s.get('card_seller', 'Seller'))}</span><b>{e(card['seller_contact'] or s.get('card_via_listing', 'via listing link'))}</b></div>"
            f"<p class='paid-note'>{e(s.get('card_paid_note', 'Demo payment successful (Click/Payme simulation, no real money). Contact revealed.'))}</p>"
        )
    elif card["contact_gated"] and not card.get("commission_uzs") \
            and card.get("outcome") != "agreed":
        contact_html = (
            f"<div class='kv'><span>{e(s.get('card_seller', 'Seller'))}</span><b class='gated'>{e(s.get('card_hidden', 'hidden until payment'))}</b></div>"
            f"<p class='line'>{e(s.get('card_nodeal_note', 'No deal and no savings, so there is nothing to pay. Savdo only earns when you save.'))}</p>"
        )
    elif card["contact_gated"] and not card.get("commission_uzs"):
        # Agreed deal, fee rounds to 0: free unlock through the
        # same commission step (judge R6).
        contact_html = (
            f"<div class='kv'><span>{e(s.get('card_seller', 'Seller'))}</span><b class='gated'>{e(s.get('card_hidden', 'hidden until payment'))}</b></div>"
            f"<p class='line'>{e(s.get('card_free_unlock', 'Savings are small, so the 10% commission rounds to 0. The contact opens free.'))}</p>"
            "<form action='/card/pay' method='post' style='margin-top:12px'>"
            f"<input type='hidden' name='card_id' value='{e(card['id'], quote=True)}'>"
            f"<input type='hidden' name='lang' value='{e(lang, quote=True)}'>"
            f"<button type='submit' class='paybtn'>{e(s.get('card_pay_btn', 'Pay 10% (demo)'))}: {e(card['commission'] or '0')}</button></form>"
        )
    elif card["contact_gated"]:
        contact_html = (
            f"<div class='kv'><span>{e(s.get('card_seller', 'Seller'))}</span><b class='gated'>{e(s.get('card_hidden', 'hidden until payment'))}</b></div>"
            "<form action='/card/pay' method='post' style='margin-top:12px'>"
            f"<input type='hidden' name='card_id' value='{e(card['id'], quote=True)}'>"
            f"<input type='hidden' name='lang' value='{e(lang, quote=True)}'>"
            f"<p class='line'><strong>{e(s.get('pay_methods', 'Payment methods'))}</strong></p>"
            f"<p class='line'><label><input type='radio' name='pay_method' value='demo' checked> {e(s.get('pay_demo_now', 'Demo unlock: works now, no real money moves'))}</label></p>"
            f"<p class='line'><label><input type='radio' name='pay_method' value='click' disabled> {e(s.get('pay_click_soon', 'Click: integration next (demo simulation today)'))}</label></p>"
            f"<p class='line'><label><input type='radio' name='pay_method' value='payme' disabled> {e(s.get('pay_payme_soon', 'Payme: integration next (demo simulation today)'))}</label></p>"
            f"<button type='submit' class='paybtn'>{e(s.get('card_pay_btn', 'Pay 10% (demo)'))}: {e(card['commission'] or '0')}</button>"
            f"<p class='line'>{e(s.get('card_pay_note', 'Demo payment simulates Click/Payme in the bot. No real money moves. Contact opens after payment, so nobody takes the contact and skips the commission.'))}</p></form>"
        )
    else:
        contact_html = f"<div class='kv'><span>{e(s.get('card_seller', 'Seller'))}</span><b>{e(card['seller_contact'] or s.get('card_via_listing', 'via listing link'))}</b></div>"
    return _render_card_body(card, lang, s, agreed, contact_html, fee_on=True)


def _render_card_body(card: dict, lang: str, s: dict, agreed: str,
                      contact_html: str, fee_on: bool) -> str:
    e = html.escape
    sim_note = (
        f"<p class='line'>{e(s.get('card_sim_note', 'Haggle simulated with a scripted seller; live haggling runs in Telegram from your account. Inspection and documents stay with you.'))}</p>"
        if card.get("simulated_haggle") else ""
    )
    clarify_html = ""
    if card.get("status") == "unconfirmed":
        question = next((t for who, t in (card.get("transcript") or []) if who == "bot"), "")
        clarify_html = (
            f"<p class='line'><strong>{e(s.get('card_ask_first', 'Savdo asks the seller first'))}</strong> {e(s.get('card_ask_first_note', '(characteristics missing in the listing):'))}</p>"
            "<div class='chatwrap'><div class='chat'>"
            "<div class='msgrow buyer'><div class='bubble buyer'>"
            f"<span class='who'>{e(s.get('card_who_savdo', 'Savdo (for you)'))}</span>{e(question)}</div>"
            "<div class='avatar' aria-hidden='true'>S</div></div></div></div>"
            f"<p class='line'>{e(s.get('card_ask_note', 'In Telegram the seller answers, Savdo checks the answer against your request, and only then haggles. A mismatch exits politely before any haggle.'))}</p>"
        )
    transcript = card.get("transcript") or []
    chat_html = ""
    if transcript and card.get("status") != "unconfirmed":
        chat_html = (
            f"<details style='margin-top:12px'><summary style='cursor:pointer;font-weight:700;color:#b91c1c'>{e(s.get('card_see_chat', 'See the haggle chat'))}</summary>"
            f"<div class='chatwrap'><div class='chat'>{_transcript_rows(transcript, lang)}</div></div></details>"
        )
    savings = card["savings"] or "0"
    risk = card.get("risk") or {}
    risk_html = ""
    if risk:
        level = e(_risk_level(risk.get("level", "low"), s))
        risk_html = (
            f"<div class='kv'><span>{e(s.get('card_risk', 'Risk check'))}</span><b>{level} ({int(risk.get('score', 0))}/100)</b></div>"
        )
        reasons = risk.get("reasons") or []
        if reasons:
            from search.risk import explain_risk
            explained = explain_risk(reasons, lang)
            shown = explained if explained else [str(r).replace("_", " ") for r in reasons]
            risk_html += (
                f"<p class='line'>{e(s.get('card_flags', 'Flags'))}: "
                + e("; ".join(shown))
                + f". {e(s.get('card_flags_note', 'Savdo checks these before any payment.'))}</p>"
            )
    why_html = ""
    if card.get("why_best"):
        items = "".join(f"<li>{e(str(line))}</li>" for line in card["why_best"])
        why_html = f"<p class='line'><strong>{e(s.get('card_why_best', 'Why this is the best option'))}</strong></p><ul class='line'>{items}</ul>"
    if fee_on:
        comm_note = (s.get("comm_note_success", "10% of savings, pay only on success")
                     if card.get("commission_uzs")
                     else s.get("card_free_unlock", "Savings are small, so the 10% commission rounds to 0. The contact opens free.")
                     if card.get("savings_uzs")
                     else s.get("comm_note_zero", "No savings, commission 0"))
        fee_html = (
            f"<div class='kv'><span>{e(s.get('card_commission', 'Commission (10%)'))}</span><b>{e(card['commission'] or '0')}</b></div>"
            f"<p class='line'>{e(comm_note)}</p>"
        )
    else:
        fee_html = ""
    installment_html = ""
    offer = card.get("installment_offer") or {}
    if offer.get("offer_id") and card.get("outcome") == "agreed":
        go = f"/go/{quote_plus(str(offer['offer_id']))}"
        if card.get("request_id"):
            go += f"?rid={quote_plus(str(card['request_id']))}&src=web"
        installment_html = (
            f"<div class='actions'><a class='haggle' href='{e(go, quote=True)}' rel='sponsored noopener'>"
            f"{e(s.get('partner_installment_btn', 'Buy in installments'))}</a>"
            f"<span class='adlabel'>{e(s.get('partner_ad', 'Partner · Ad'))}</span></div>"
        )
    return (
        "<article class='card'>"
        f"<p class='status {e(card['status'])}'>{e(_status_label(card['status'], s))}</p>"
        f"<h3>{e(card['title'])}</h3>"
        "<div class='specgrid' style='margin:10px 0'>"
        f"<div>{e(s.get('card_chars', 'Characteristics'))}<b>{e(card['characteristics'] or s.get('card_not_stated', 'not stated'))}</b></div>"
        f"<div>{e(s.get('proof_seller_price', 'Seller price'))}<b>{e(card['seller_price'])}</b></div>"
        f"<div>{e(s.get('proof_after', 'After haggle'))}<b>{e(agreed)}</b></div>"
        f"<div>{e(s.get('card_savings', 'Savings'))}<b>{e(savings)}</b></div>"
        "</div>"
        + _vs_median_html(card.get("vs_median_pct"), s)
        + fee_html
        + risk_html
        + why_html
        + contact_html
        + clarify_html
        + chat_html
        + sim_note
        + (f"<div class='actions'><a class='buy' href='{e(card['url'], quote=True)}' target='_blank' rel='noopener'>{e(s.get('card_open_listing', 'Open listing'))}</a></div>"
           if card.get("url") else
           (f"<p class='line'>{e(s.get('card_link_gated', 'Listing link opens after payment'))}</p>" if fee_on else ""))
        + installment_html
        + "</article>"
    )


def render_request_html(payload: dict, lang: str = "en") -> str:
    s = get_strings(lang)
    e = html.escape
    req = payload["request"]
    funnel = payload["funnel"]
    cards = "".join(render_card_html(c, lang) for c in payload["cards"]) or (
        f"<div class='empty'><p><strong>{e(s.get('req_empty_title', 'No cards yet.'))}</strong> "
        f"{e(s.get('req_empty_text', 'Nothing matched the filter this run. Loosen one characteristic (paint, mileage, budget) and run again.'))}</p></div>"
    )
    body = (
        _header(lang)
        + f"<h2>{e(s.get('req_title', 'Your request'))}</h2><div class='card'><p class='line'><strong>{e(req['summary'])}</strong></p>"
          f"<p class='line'>{e(s.get('req_budget', 'Budget'))} {e(fmt_uzs(req['budget_uzs']))}. "
          f"{e(s.get('req_note', 'Savdo checks characteristics, asks the seller about anything missing, exits before haggling on a mismatch, and never offers above your budget.'))}</p></div>"
        + f"<h2>{e(s.get('req_funnel', 'Funnel of this run'))}</h2>" + ui.funnel_viz(funnel, lang)
        + f"<p class='meta'>{e(s.get('funnel_note', funnel['note']))}</p>"
        + _anchor_html(payload.get("price_band"), lang)
        + f"<h2>{e(s.get('req_cards', 'Result cards'))}</h2>" + cards
        + _partners_block_html(payload.get("category", ""), payload.get("model_text", ""),
                               payload.get("deal_state", "deal"), lang)
        + f"<p><a class='back' href='/'>{e(s.get('req_new', 'New request'))}</a> · <a class='back' href='/demo'>{e(s.get('req_guided', 'Guided demo'))}</a> · "
          f"<a class='back' href='/watch'>{e(s.get('req_watch', 'Watch a new post arrive'))}</a></p>"
    )
    return _page("Savdo AI: your request", body, lang=lang, active="search",
                 path="/request")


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
        # Wider pool: the budget-gap floor needs the credible market,
        # not only the budget-biased top 5.
        ranked, counts = fn(query, budget, buyer_location=location, top_n=12)
    except TypeError:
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


# Demo queries warmed at startup so the first mentor click is instant:
# the iPhone 15 Pro Max agent case, the Cobalt 120 mln case, and the
# iPhone 17 Pro Max budget-gap case.
DEMO_WARM_QUERIES = [
    ("iPhone 15 Pro Max", "500"),
    ("Cobalt", "9400"),  # 120 mln so'm
    ("iPhone 17 Pro Max", "500"),
]
_WARM_LOCK = threading.Lock()
_WARMING = False


def warm_cache(search_fn=None, run_agent: bool = True) -> list[dict]:
    """Prefill the search cache for the demo queries; returns timings.

    Also runs one real agent run (iPhone 15 Pro Max, $500) so the
    agent console path and the live activity strip are warm too.
    Never raises: a failed warm step is reported in its timing row.
    """
    rows = []
    for query, budget in DEMO_WARM_QUERIES:
        started = time.time()
        try:
            payload = search_payload(query, budget, search_fn=search_fn)
            rows.append({"query": query, "budget": budget, "kind": "search",
                         "seconds": round(time.time() - started, 2),
                         "results": len(payload.get("results") or []),
                         "ok": True})
        except Exception as exc:
            rows.append({"query": query, "budget": budget, "kind": "search",
                         "seconds": round(time.time() - started, 2),
                         "results": 0, "ok": False,
                         "error": f"{type(exc).__name__}: {exc}"})
    if run_agent:
        started = time.time()
        try:
            run = agent_run.start_run(
                {"q": "iPhone 15 Pro Max", "budget_usd": "500", "category": "phone"},
                sync=True)
            rows.append({"query": "iPhone 15 Pro Max", "budget": "500",
                         "kind": "agent_run",
                         "seconds": round(time.time() - started, 2),
                         "results": len((run.get("result") or {}).get("cards") or []),
                         "ok": run.get("status") == "done",
                         "run_id": run.get("id")})
        except Exception as exc:
            rows.append({"query": "iPhone 15 Pro Max", "budget": "500",
                         "kind": "agent_run",
                         "seconds": round(time.time() - started, 2),
                         "results": 0, "ok": False,
                         "error": f"{type(exc).__name__}: {exc}"})
    return rows


def _warm_quietly() -> None:
    """Background warm; boot must never fail because warming did."""
    global _WARMING
    with _WARM_LOCK:
        if _WARMING:
            return
        _WARMING = True
    try:
        rows = warm_cache()
        for row in rows:
            print(f"[warm] {row['kind']} {row['query']} ${row['budget']}: "
                  f"{row['seconds']}s, {row['results']} results, ok={row['ok']}")
    except Exception as exc:  # warm_cache already guards; belt and braces
        print(f"[warm] warming failed: {type(exc).__name__}: {exc}")
    finally:
        with _WARM_LOCK:
            _WARMING = False


def _note_class(note: str) -> str:
    if note in _DAMAGE_NOTES:
        return "note bad"
    if note in _WARN_NOTES or note.startswith("Battery ") and note[8:-1].isdigit() and int(note[8:-1]) < 85:
        return "note warn"
    if note in _GOOD_NOTES or note.startswith("Battery "):
        return "note good"
    return "note"


_MILEAGE_RE = re.compile(r"(\d[\d\s]{0,9})\s*(ming|тыс|km|км)", re.I)


def _mileage_of(r: dict) -> int:
    text = " ".join([r.get("title") or ""] + list(r.get("condition_notes") or []))
    m = _MILEAGE_RE.search(text)
    if not m:
        return 10**9
    num = int(re.sub(r"\D", "", m.group(1)) or 0)
    if m.group(2).lower() in ("ming", "тыс"):
        num *= 1000
    return num or 10**9


_SERVICE_WORDS = SERVICE_WORDS
_is_credible = is_credible
_market_floor = market_floor


def _budget_gap_panel(payload: dict, lang: str) -> str:
    budget = payload.get("budget_usd")
    if not budget:
        return ""
    floor = _market_floor(payload.get("results") or [])
    if floor is None or floor <= budget:
        return ""
    s = get_strings(lang)
    priced = sorted(
        (r for r in payload["results"]
         if r.get("price_usd")
         and not any(w in (r.get("title") or "").lower() for w in _SERVICE_WORDS)
         and r.get("reason") not in ("Price looks too low, verify with seller", "Parts/accessory, not a car",
                                     "Service, not a phone", "Accessory, not a phone",
                                     "Far below market, verify the full price")),
        key=lambda r: r["price_usd"],
    )
    clean = [r for r in priced if not (r.get("damage_flags") or _DAMAGE_NOTES & set(r.get("condition_notes") or []))]
    alternatives = []
    for r in (clean or priced)[:3]:
        alt = dict(r)
        alt["caution"] = r["price_usd"] < 0.6 * floor
        alternatives.append(alt)
    return ui.budget_gap_html(s, payload["query"], float(budget), float(floor), alternatives, None)


def _result_cards_html(payload: dict, lang: str = "en") -> str:
    s = get_strings(lang)
    e = html.escape
    cards = []
    budget = payload["budget_usd"]
    band = payload.get("price_band")
    if band is None:
        band = agent_run._price_band(payload.get("results") or [], None)
    share_text = quote_plus(f"Savdo AI found this for me: {payload['query']} within ${int(budget) if budget else ''}")
    for i, r in enumerate(payload["results"], 1):
        url = r.get("url") or ""
        storage = f" · {r['storage_gb']} GB" if r["storage_gb"] else ""
        price_usd = fmt_usd(r["price_usd"])
        price_uzs = fmt_uzs(r["price_uzs"])
        badge = (f"<span class='badge in'>{e(s.get('res_in_budget', 'In budget'))}</span>" if r["within_budget"]
                 else f"<span class='badge over'>{e(s.get('res_above_budget', 'Above budget · haggle target'))} {e(fmt_usd(budget))}</span>")
        notes = "".join(
            f"<span class='{_note_class(n)}'>{e(_t_note(n, s))}</span>" for n in r["condition_notes"]
        )
        notes_plain = ", ".join(_t_note(n, s) for n in r["condition_notes"]) or s.get("note_no_damage", "No damage mentioned")
        clean = 0 if (r.get("damage_flags") or _DAMAGE_NOTES & set(r["condition_notes"])) else 1
        haggle_url = (
            f"/haggle?title={quote_plus(r['title'])}"
            f"&price={r['price_usd'] or ''}&budget={budget or ''}&lang={lang}"
        )
        battery = f"{r['battery_pct']}%" if r.get("battery_pct") else s.get("res_not_stated", "not stated")
        storage_v = f"{r['storage_gb']} GB" if r.get("storage_gb") else s.get("res_not_stated", "not stated")
        under = ""
        if budget and r["price_usd"] is not None:
            if r["within_budget"] and not clean:
                under = f"<p class='line reason' style='color:#7c5200'>{e(s.get('res_under_flagged', 'Under budget by {x}, but condition is flagged below').format(x=fmt_usd(budget - r['price_usd'])))}</p>"
            elif r["within_budget"]:
                under = f"<p class='line reason' style='color:#0a5c3b'>{e(s.get('res_under', 'Under your budget by {x}').format(x=fmt_usd(budget - r['price_usd'])))}</p>"
            else:
                under = f"<p class='line reason' style='color:#7c5200'>{e(s.get('res_haggle_toward', 'Savdo will haggle toward {x}').format(x=fmt_usd(budget)))}</p>"
        reason_txt = _t_reason(r["reason"], s)
        cards.append(
            f"<article class='rcard' aria-label='{e(f'{i}. {r['title']}, {price_usd}', quote=True)}' data-price-usd='{r['price_usd'] or ''}' data-score='{r.get('score') or 0}' "
            f"data-mileage='{_mileage_of(r)}' data-clean='{clean}' data-inbudget='{1 if r['within_budget'] else 0}' "
            f"data-url='{e(url, quote=True)}' data-title='{e(r['title'], quote=True)}' "
            f"data-notes='{e(notes_plain, quote=True)}' data-location='{e(r['location'] or '', quote=True)}' "
            f"data-source='{e(r['source'], quote=True)}' data-reason='{e(reason_txt, quote=True)}' "
            f"data-price-label='{e(price_usd, quote=True)}'>"
            + ui.card_art("", r["title"])
            + f"<span class='rank'>#{i} · {e(r['source'])}</span>"
            + f"<button type='button' class='fav' aria-pressed='false' data-url='{e(url, quote=True)}' aria-label='{e(s.get('res_fav', 'Save to favorites'), quote=True)}'>"
              "<svg width='19' height='19' viewBox='0 0 24 24'><path d='M12 20.5C7 16.5 3.5 13.3 3.5 9.6 3.5 7 5.5 5 8 5c1.6 0 3.1.8 4 2.1C12.9 5.8 14.4 5 16 5c2.5 0 4.5 2 4.5 4.6 0 3.7-3.5 6.9-8.5 10.9z'/></svg></button>"
            + "<div class='body'>"
            + f"<h3>{i}. {e(r['title'])}{storage}</h3>"
            + f"<div class='pricerow'><span class='price price-main' data-usd='{e(price_usd, quote=True)}' data-uzs='{e(price_uzs, quote=True)}'>{e(price_usd)}</span>"
              f"<span class='uzs price-alt' data-usd='{e(price_usd, quote=True)}' data-uzs='{e(price_uzs, quote=True)}'>({e(price_uzs)})</span> {badge}</div>"
            + _vs_median_html(_vs_median_pct(r.get("price_usd"), band), s)
            + under
            + f"<div class='notes'>{notes}</div>"
            + f"<p class='line reason'>{e(reason_txt)}</p>"
            + "<div class='specgrid'>"
              f"<div>{e(s.get('res_storage', 'Storage'))}<b>{e(storage_v)}</b></div>"
              f"<div>{e(s.get('res_battery', 'Battery'))}<b>{e(battery)}</b></div>"
              f"<div>{e(s.get('res_location', 'Location'))}<b>{e(r['location'] or s.get('res_not_listed', 'Not listed'))}</b></div>"
              f"<div>{e(s.get('res_source', 'Source'))}<b>{e(r['source'])}</b></div></div>"
            + "<div class='actions'>"
            + f"<a class='haggle' href='{e(haggle_url, quote=True)}'>{e(s.get('res_haggle_me', 'Haggle for me'))}</a>"
            + (f"<a class='buy' href='{e(url, quote=True)}' target='_blank' rel='noopener' data-recent='{e(url, quote=True)}' data-title='{e(r['title'], quote=True)}' data-price='{e(price_usd, quote=True)}'>{e(s.get('card_open_listing', 'Open listing'))}</a>"
               f"<button type='button' class='share copy-link' data-url='{e(url, quote=True)}'>{e(s.get('res_copy', 'Copy link'))}</button>"
               f"<a class='share' href='https://t.me/share/url?url={quote_plus(url)}&amp;text={share_text}' target='_blank' rel='noopener'>{e(s.get('res_share_tg', 'Share to Telegram'))}</a>"
               if url else
               (f"<span class='line'>{e(s.get('card_link_gated', 'Listing link opens after payment'))}</span>" if fee_enabled() else ""))
            + f"<button type='button' class='share share-card' data-title='{e(r['title'], quote=True)}' data-price='{e(price_usd, quote=True)}' data-reason='{e(reason_txt, quote=True)}' data-notes='{e(notes_plain, quote=True)}'>{e(s.get('res_share_card', 'Share card'))}</button>"
            + f"<label class='cmp'><input type='checkbox' aria-label='{e(s.get('res_compare', 'Compare'), quote=True)}'> {e(s.get('res_compare', 'Compare'))}</label>"
            + "</div></div></article>"
        )
    if not cards:
        cards = [f"<div class='empty'><p><strong>{e(s.get('res_empty_title', 'No listings found.'))}</strong> "
                 f"{e(s.get('res_empty_text', 'Try a shorter name (for example: iPhone 15 Pro), a higher budget, or one of the examples above.'))}</p></div>"]
    return "".join(cards)


def _results_grid_html(payload: dict, lang: str = "en") -> str:
    s = get_strings(lang)
    e = html.escape
    toolbar = (
        f"<div class='toolbar'><div class='fchips' role='group' aria-label='{e(s.get('a11y_filter_results', 'Filter results'), quote=True)}'>"
        f"<button type='button' class='fchip on' aria-pressed='true' data-filter='all'>{e(s.get('tb_all', 'All'))}</button>"
        f"<button type='button' class='fchip' aria-pressed='false' data-filter='inbudget'>{e(s.get('res_in_budget', 'In budget'))}</button>"
        f"<button type='button' class='fchip' aria-pressed='false' data-filter='clean'>{e(s.get('tb_clean', 'Clean only'))}</button>"
        f"<button type='button' class='fchip' aria-pressed='false' data-filter='fav'>{e(s.get('tb_fav', 'Favorites'))}</button></div>"
        "<span class='spacer'></span>"
        f"<div class='cur-toggle' role='group' aria-label='{e(s.get('a11y_currency', 'Currency'), quote=True)}'>"
        "<button type='button' data-cur-btn='usd' class='on' aria-pressed='true'>USD</button>"
        "<button type='button' data-cur-btn='uzs' aria-pressed='false'>UZS</button></div>"
        f"<label style='font-size:13px;color:var(--muted);font-weight:650'>{e(s.get('tb_sort', 'Sort'))} "
        f"<select class='sortsel' id='sort-sel' aria-label='{e(s.get('tb_sort', 'Sort'), quote=True)}'>"
        f"<option value='value'>{e(s.get('tb_value', 'Best value'))}</option><option value='cheap'>{e(s.get('tb_cheap', 'Cheapest first'))}</option>"
        f"<option value='mileage'>{e(s.get('tb_mileage', 'Lowest mileage'))}</option></select></label></div>"
    )
    return (
        toolbar
        + f"<div class='results' id='results-grid' role='region' aria-label='{e(s.get('a11y_results', 'Search results'), quote=True)}'>" + _result_cards_html(payload, lang) + "</div>"
        + f"<div class='comparebar' id='comparebar'><span id='compare-count'>0 {e(s.get('cmp_selected', 'selected'))}</span>"
          f"<button type='button' id='compare-open'>{e(s.get('res_compare', 'Compare'))}</button></div>"
        + f"<div class='modal' id='compare-modal' role='dialog' aria-modal='true' aria-label='{e(s.get('res_compare', 'Compare'), quote=True)}'><div class='sheet'>"
          f"<div style='display:flex;justify-content:space-between;align-items:center'><h2 style='margin:0'>{e(s.get('res_compare', 'Compare'))}</h2>"
          f"<button type='button' class='ghostbtn' id='compare-close'>{e(s.get('cmp_close', 'Close'))}</button></div>"
          "<div id='compare-body' style='margin-top:14px'></div></div></div>"
    )


def render_results_html(payload: dict, lang: str = "en") -> str:
    sources = " · ".join(f"{k}: {v}" for k, v in payload["sources"].items())
    s = get_strings(lang)
    if payload.get("cached"):
        mins = max(1, round(payload.get("cached_age_s", 0) / 60))
        freshness = s.get("res_cached", "Cached results, refreshed {n} min ago (the cache keeps repeat searches instant; re-search after 10 min for fresh listings).").format(n=mins)
    else:
        freshness = s.get("res_live", "Live results, fetched just now.")
    budget = payload["budget_usd"]
    band = agent_run._price_band(payload.get("results") or [], None)
    payload = dict(payload, price_band=band)
    category = agent_run._category_of(payload["query"], {})
    floor = _market_floor(payload.get("results") or [])
    deal_state = "gap" if (budget and floor and floor > budget) else "deal"
    model_text = payload["query"] + " " + " ".join(
        (r.get("title") or "") for r in (payload.get("results") or [])[:1])
    body = (
        _header(lang)
        + _search_form(payload["query"], str(int(budget)) if budget else "", payload.get("location", ""), lang, compact=True)
        + f"<p class='meta'>{len(payload['results'])} {html.escape(s.get('res_options', 'option(s)'))} · {html.escape(s.get('res_budget', 'Budget'))} {html.escape(fmt_usd(budget))} · {html.escape(s.get('res_sources', 'Sources checked'))}: {html.escape(sources)} · {html.escape(freshness)}</p>"
        + _anchor_html(band, lang, show_empty=bool(payload.get("results")))
        + _budget_gap_panel(payload, lang)
        + "<div class='skel' id='skeleton' aria-hidden='true'><div class='s'></div><div class='s'></div></div>"
        + _results_grid_html(payload, lang)
        + _partners_block_html(category, model_text, deal_state, lang)
    )
    return _page(f"Savdo AI: {payload['query']}", body, lang=lang, active="search",
                 path="/search")


def _agent_results_fragment(run: dict, lang: str = "en") -> str:
    """HTML fragment injected under the Agent Console after a run."""
    result = run.get("result") or {}
    search = result.get("search") or {"results": [], "budget_usd": None, "sources": {}, "query": ""}
    payload = {
        "query": search.get("query", ""), "budget_usd": search.get("budget_usd"),
        "location": "", "sources": search.get("sources", {}),
        "results": search.get("results", []), "cached": False, "cached_age_s": 0,
    }
    funnel = result.get("funnel") or {}
    s = get_strings(lang)
    e = html.escape
    band = result.get("price_band") or {}
    request = result.get("request") or {}
    category = request.get("category") or agent_run._category_of(search.get("query", ""), {})
    model_text = " ".join(
        [search.get("query", ""), request.get("summary", "")]
        + [c.get("title", "") for c in (result.get("cards") or [])[:1]])
    deal_state = "gap" if result.get("budget_gap") else (
        "deal" if any(c.get("outcome") == "agreed" for c in (result.get("cards") or []))
        else "gap")
    enriched = _enrich_cards(
        [dict(c) for c in (result.get("cards") or [])],
        band or None, category, model_text)
    for c in enriched:
        c["request_id"] = run.get("id") or c.get("id") or ""
    cards_html = "".join(render_card_html(c, lang) for c in enriched)
    partners_html = _partners_block_html(
        category, model_text, deal_state, lang, request_id=run.get("id") or "")
    band_html = _anchor_html(band or None, lang,
                             show_empty=bool(search.get("results")))
    if band.get("count"):
        lo, hi = float(band["min_usd"]), float(band["max_usd"])
        span = max(1.0, hi - lo)

        def _x(v):
            return round(4 + (float(v) - lo) / span * 92, 1)

        budget_x = _x(band["budget_usd"]) if band.get("budget_usd") else None
        budget_mark = (
            f"<line x1='{budget_x}' y1='2' x2='{budget_x}' y2='22' stroke='#b91c1c' stroke-width='2'/>"
            if budget_x is not None else ""
        )
        band_html += (
            f"<h3>{e(s.get('band_title', 'Market price band (this run)'))}</h3>"
            "<svg viewBox='0 0 100 24' width='100%' height='36' role='img' "
            f"aria-label='{e(s.get('band_title', 'Market price band'), quote=True)}'>"
            f"<rect x='{_x(band['p25_usd'])}' y='8' width='{max(2.0, _x(band['p75_usd']) - _x(band['p25_usd']))}' height='8' fill='#f3c1a8' rx='2'/>"
            f"<line x1='{_x(band['median_usd'])}' y1='5' x2='{_x(band['median_usd'])}' y2='19' stroke='#7c2d12' stroke-width='2'/>"
            f"<line x1='{_x(lo)}' y1='12' x2='{_x(hi)}' y2='12' stroke='#a8a29e' stroke-width='1'/>"
            + budget_mark + "</svg>"
            f"<p class='line'>{e(s.get('band_credible', 'Credible listings'))}: {int(band['count'])} · {e(s.get('band_floor', 'floor'))} {fmt_usd(lo)} · "
            f"{e(s.get('band_median', 'median'))} {fmt_usd(band['median_usd'])} · {e(s.get('band_top', 'top'))} {fmt_usd(hi)}"
            + (f" · {e(s.get('band_your_budget', 'your budget'))} {fmt_usd(band['budget_usd'])} ({e(s.get('band_red_line', 'red line'))})" if band.get("budget_usd") else "")
            + f". {e(s.get('band_bait', 'Bait prices excluded.'))}</p>"
        )
    cached_html = (
        f"<p class='line'><b>{e(s.get('cached_demo_title', 'Cached demo data'))}</b> ("
        f"{e(s.get('cached_demo_captured', 'captured'))} "
        f"{e(str(result.get('captured_at') or '')[:10])}). "
        f"{e(s.get('cached_demo_note', 'Real listings, engine-simulated negotiations, labeled. Live sources were not contacted for this run.'))}</p>"
        if result.get("cached_demo") else ""
    )
    return (
        f"<h2 class='big'>{e(s.get('agent_results', 'Agent results'))}</h2>"
        + cached_html
        + f"<p class='lede'>{e(s.get('result_best', ''))} "
        f"{e(s.get('result_nodeal', ''))} "
        f"{e(s.get('result_flagged', ''))}</p>"
        + band_html
        + ui.funnel_viz(funnel, lang)
        + _budget_gap_panel(payload, lang)
        + (f"<h3>{e(s.get('agent_cards', 'Your cards'))}</h3>" + cards_html if cards_html else "")
        + partners_html
        + f"<h3>{e(s.get('agent_market', 'Marketplace options'))}</h3>"
        + _results_grid_html(payload, lang)
    )


def activity_payload(limit: int = 8) -> dict:
    """Live activity strip data: recent real agent runs + pipeline totals."""
    now = time.time()
    rate = uzs_per_usd()
    runs = []
    for run in agent_run.recent_runs(limit):
        finished = run.get("finished_at")
        runs.append({
            "summary": run["summary"],
            "funnel": run["funnel"],
            "best_savings_uzs": run["best_savings_uzs"],
            "best_savings_usd": round(run["best_savings_uzs"] / rate, 2) if rate else 0,
            "finished_at": finished,
            "age_s": int(now - finished) if finished else None,
        })
    pipe = pages.load_pipeline100()
    pipeline = None
    if pipe is not None:
        totals = pipe.get("totals") or {}
        pipeline = {
            "generated_at": pipe.get("generated_at"),
            "generated_label": pages.fmt_generated(pipe.get("generated_at")),
            "analyzed": totals.get("analyzed", 0),
            "deals": totals.get("deals", 0),
            "total_savings_usd": totals.get("total_savings_usd", 0),
            "total_savings_uzs": totals.get("total_savings_uzs", 0),
            "queue_ready": totals.get("queue_ready", 0),
        }
    return {"runs": runs, "pipeline": pipeline}


def _rel_time(age_s) -> str:
    if age_s is None:
        return ""
    if age_s < 60:
        return "just now"
    if age_s < 3600:
        return f"{age_s // 60} min ago"
    if age_s < 86400:
        return f"{age_s // 3600} h ago"
    return f"{age_s // 86400} d ago"


def _activity_items_html(payload: dict) -> str:
    rows = []
    pipe = payload.get("pipeline")
    if pipe:
        rows.append(
            "<div class='act-row act-pipe'><span class='act-dot' aria-hidden='true'></span>"
            f"<div><strong>{pipe['analyzed']} real listings analyzed</strong> · "
            f"{fmt_usd(pipe['total_savings_usd'])} simulated savings · "
            f"outreach queue ready ({pipe['queue_ready']})"
            f"<span class='act-when'>pipeline run {html.escape(str(pipe.get('generated_label') or pipe.get('generated_at') or ''))}</span></div></div>"
        )
    for run in payload.get("runs") or []:
        f = run.get("funnel") or {}
        savings = (f" · best saving {fmt_usd(run['best_savings_usd'])}"
                   if run.get("best_savings_usd") else "")
        label = run.get("summary") or run.get("query") or "Agent run"
        rows.append(
            "<div class='act-row'><span class='act-dot' aria-hidden='true'></span>"
            f"<div><strong>{html.escape(label)}</strong> · "
            f"{f.get('seen', 0)} seen → {f.get('text_match', 0)} matched → "
            f"{f.get('agreed', 0)} deals{savings}"
            f"<span class='act-when'>{html.escape(_rel_time(run.get('age_s')))}</span></div></div>"
        )
    if not rows:
        rows.append(
            "<div class='act-row act-empty'><span class='act-dot' aria-hidden='true'></span>"
            "<div>Run the agent to see live activity here. "
            "Every run above is a real run on real listings.</div></div>"
        )
    return "".join(rows)


def _activity_section() -> str:
    payload = activity_payload()
    return (
        "<section class='block reveal' id='activity'>"
        "<div class='sec-head'><div class='sec-kicker'>Live agent activity</div>"
        "<h2 class='big'>The agent is working right now</h2>"
        "<p class='lede'>Real runs on real listings, newest first. "
        "This strip updates itself every 20 seconds.</p></div>"
        f"<div class='activity-strip' id='activity-strip'>{_activity_items_html(payload)}</div>"
        "</section>"
    )


def _ex_rows(s: dict, ask: str, agreed: str, saved: str, fee: str, keep: str) -> str:
    return (
        "<div class='ex-rows'>"
        f"<div class='r'><span>{html.escape(s.get('price_ask', 'Seller asking price'))}</span><b>{html.escape(ask)}</b></div>"
        f"<div class='r'><span>{html.escape(s.get('price_agreed', 'Agreed price'))}</span><b>{html.escape(agreed)}</b></div>"
        f"<div class='r save'><span>{html.escape(s.get('price_saved', 'You save'))}</span><b>{html.escape(saved)}</b></div>"
        f"<div class='r fee'><span>{html.escape(s.get('price_fee', 'What you pay Savdo'))}</span><b>{html.escape(fee)}</b></div>"
        f"<div class='r'><span>{html.escape(s.get('price_keep', 'You keep'))}</span><b>{html.escape(keep)}</b></div>"
        "</div>"
    )


def _pricing_section(s: dict) -> str:
    rate = uzs_per_usd()
    fee_on = fee_enabled()

    def usd(uzs: float) -> str:
        return fmt_usd(uzs / rate)

    def uzs_txt(uzs: float) -> str:
        # fmt_uzs(0) is "" (no-price sentinel); a 0 fee must read 0.
        return fmt_uzs(int(uzs)) or "0 so'm"

    def both(uzs: float) -> str:
        return f"{uzs_txt(uzs)} ({usd(uzs)})"

    # Lead-gen pivot: the buyer fee is 0; examples keep the full
    # savings with the buyer. FEE_MODE=on restores the old math.
    car_fee = 1_300_000 if fee_on else 0
    car = _ex_rows(s, both(125_000_000), both(112_000_000), both(13_000_000),
                   both(car_fee), both(13_000_000 - car_fee))
    phone_saved_uzs = 45 * rate
    phone_fee_uzs = round(phone_saved_uzs * 0.1 / 1000) * 1000 if fee_on else 0
    phone = _ex_rows(
        s, f"$540 ({fmt_uzs(int(540 * rate))})", f"$495 ({fmt_uzs(int(495 * rate))})",
        f"$45 ({fmt_uzs(int(phone_saved_uzs))})",
        f"{fmt_usd(phone_fee_uzs / rate)} ({uzs_txt(phone_fee_uzs)})",
        f"{fmt_usd(45 - phone_fee_uzs / rate)} ({uzs_txt(phone_saved_uzs - phone_fee_uzs)})")
    none = _ex_rows(s, "$530", "$530 (no deal)", "$0", "$0", "$0")
    big = ("10% <span class='accent'>of savings</span>" if fee_on else
           f"{html.escape(s.get('price_big', "0 som"))} "
           f"<span class='accent'>{html.escape(s.get('price_big_sub', 'for buyers'))}</span>")
    # Calculator initial outputs are server-rendered so the numbers
    # are right before (and without) JS; JS recomputes on input.
    calc_saved0 = 9766 - 8750
    calc_fee_uzs0 = (round(calc_saved0 * rate * 0.1 / 1000) * 1000
                     if fee_on else 0)
    calc_fee0 = calc_fee_uzs0 / rate
    calc_keep0 = calc_saved0 - calc_fee0
    calc_uzs0 = (
        s.get("calc_uzs_in",
              "In so'm: saved {saved} · you pay Savdo {fee} · you keep {keep}")
        .replace("{saved}", uzs_txt(calc_saved0 * rate))
        .replace("{fee}", uzs_txt(calc_fee_uzs0))
        .replace("{keep}", uzs_txt(calc_keep0 * rate)))
    partners_html = ""
    if not fee_on:
        partners_html = (
            f"<h3 style='margin:18px 0 8px'>{html.escape(s.get('price_partners_link', 'For partners: how Savdo earns'))}</h3>"
            f"<p class='line'>{html.escape(s.get('price_partners_note', ''))}</p>"
        )
    return (
        "<section class='block reveal' id='pricing'>"
        f"<div class='sec-head'><div class='sec-kicker'>{html.escape(s.get('price_kicker', 'Pricing'))}</div>"
        f"<h2 class='big'>{html.escape(s.get('price_title', "Free for buyers."))}</h2>"
        f"<p class='lede'>{html.escape(s.get('price_sub', ''))}</p></div>"
        "<div class='pricing-grid'>"
        "<div class='price-card'>"
        f"<div class='price-big'>{big}</div>"
        "<div class='ex-grid'>"
        f"<div class='ex-card'><h3>{html.escape(s.get('price_ex_car', 'Car example (Cobalt)'))}</h3>{car}</div>"
        f"<div class='ex-card'><h3>{html.escape(s.get('price_ex_phone', 'Phone example'))}</h3>{phone}</div>"
        f"<div class='ex-card'><h3>{html.escape(s.get('price_ex_none', 'No-deal example'))}</h3>"
        f"<p class='line'>{html.escape(s.get('price_none_line', ''))}</p>{none}</div>"
        "</div>"
        f"<h3 style='margin:22px 0 8px'>{html.escape(s.get('price_unlock_t', 'How the seller contact works'))}</h3>"
        f"<p class='line'>{html.escape(s.get('price_unlock', ''))}</p>"
        f"<h3 style='margin:18px 0 8px'>{html.escape(s.get('price_covers_t', 'What is free, and what stays yours'))}</h3>"
        f"<p class='line'>{html.escape(s.get('price_covers', ''))}</p>"
        + partners_html
        + "</div>"
        f"<div class='calc' id='pricing-calc' data-fee-mode='{'on' if fee_on else 'off'}'>"
        f"<h3>{html.escape(s.get('price_calc_title', 'Try the math yourself'))}</h3>"
        f"<p class='cnote'>{html.escape(s.get('price_calc_note', ''))}</p>"
        f"<label>{html.escape(s.get('price_ask', 'Seller asking price'))} ($)"
        f"<input id='calc-ask' data-rate='{rate:g}' type='number' min='0' step='1' value='9766' inputmode='decimal'></label>"
        f"<label>{html.escape(s.get('price_agreed', 'Agreed price'))} ($)"
        "<input id='calc-agreed' type='number' min='0' step='1' value='8750' inputmode='decimal'></label>"
        "<div class='calc-out'>"
        f"<div class='cell save'><b id='calc-saved'>{html.escape(fmt_usd(calc_saved0))}</b><span>{html.escape(s.get('price_saved', 'You save'))}</span></div>"
        f"<div class='cell fee'><b id='calc-fee'>{html.escape(fmt_usd(calc_fee0))}</b><span>{html.escape(s.get('price_fee', 'Savdo fee for you'))}</span></div>"
        f"<div class='cell'><b id='calc-keep'>{html.escape(fmt_usd(calc_keep0))}</b><span>{html.escape(s.get('price_keep', 'You keep'))}</span></div>"
        f"</div><p class='calc-uzs' id='calc-uzs'>{html.escape(calc_uzs0)}</p>"
        "</div></div></section>"
    )


_TRUST_ICONS = [
    "<svg width='22' height='22' viewBox='0 0 24 24' aria-hidden='true'><path d='M12 3l7 3v5c0 4.6-3 8.1-7 10-4-1.9-7-5.4-7-10V6z' fill='none' stroke='#b91c1c' stroke-width='2' stroke-linejoin='round'/><path d='M9 12l2 2 4-4' fill='none' stroke='#b91c1c' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'/></svg>",
    "<svg width='22' height='22' viewBox='0 0 24 24' aria-hidden='true'><path d='M5 21V4' stroke='#b91c1c' stroke-width='2' stroke-linecap='round'/><path d='M5 5h12l-2.5 3.5L17 12H5' fill='#fdecea' stroke='#b91c1c' stroke-width='2' stroke-linejoin='round'/></svg>",
    "<svg width='22' height='22' viewBox='0 0 24 24' aria-hidden='true'><rect x='5' y='10' width='14' height='10' rx='2' fill='none' stroke='#b91c1c' stroke-width='2'/><path d='M8 10V7a4 4 0 0 1 8 0v3' fill='none' stroke='#b91c1c' stroke-width='2'/></svg>",
    "<svg width='22' height='22' viewBox='0 0 24 24' aria-hidden='true'><path d='M4 5h16v11H9l-5 4z' fill='none' stroke='#b91c1c' stroke-width='2' stroke-linejoin='round'/><path d='M8 9h8M8 12.5h5' stroke='#b91c1c' stroke-width='2' stroke-linecap='round'/></svg>",
    "<svg width='22' height='22' viewBox='0 0 24 24' aria-hidden='true'><circle cx='12' cy='12' r='8.5' fill='none' stroke='#b91c1c' stroke-width='2'/><path d='M6 6l12 12' stroke='#b91c1c' stroke-width='2' stroke-linecap='round'/></svg>",
    "<svg width='22' height='22' viewBox='0 0 24 24' aria-hidden='true'><path d='M5 12.5l5 5L20 6.5' fill='none' stroke='#0e7c4f' stroke-width='2.4' stroke-linecap='round' stroke-linejoin='round'/></svg>",
    "<svg width='22' height='22' viewBox='0 0 24 24' aria-hidden='true'><circle cx='12' cy='8' r='3.6' fill='none' stroke='#b91c1c' stroke-width='2'/><path d='M4.5 20c1.2-3.6 4-5.4 7.5-5.4s6.3 1.8 7.5 5.4' fill='none' stroke='#b91c1c' stroke-width='2' stroke-linecap='round'/></svg>",
    "<svg width='22' height='22' viewBox='0 0 24 24' aria-hidden='true'><rect x='3' y='6' width='18' height='13' rx='2.5' fill='none' stroke='#b91c1c' stroke-width='2'/><path d='M3 10h18' stroke='#b91c1c' stroke-width='2'/></svg>",
]


def _trust_section(s: dict) -> str:
    cards = "".join(
        "<article class='tcard'>"
        f"<div class='tic'>{_TRUST_ICONS[i - 1]}</div>"
        f"<h3>{html.escape(s.get(f'trust{i}_t', ''))}</h3>"
        f"<p>{html.escape(s.get(f'trust{i}_d', ''))}</p></article>"
        for i in range(1, 9)
    )
    return (
        "<section class='block reveal' id='trust'>"
        f"<div class='sec-head'><div class='sec-kicker'>{html.escape(s.get('trust_kicker', 'Trust & safety'))}</div>"
        f"<h2 class='big'>{html.escape(s.get('trust_title', 'Built so you cannot overpay'))}</h2>"
        f"<p class='lede'>{html.escape(s.get('trust_sub', ''))}</p></div>"
        f"<div class='trust-grid'>{cards}</div>"
        "<div class='seller-strip'>"
        f"<p><strong>{html.escape(s.get('partner_ad', 'Partner · Ad'))}:</strong> "
        f"{html.escape(s.get('trust_partner_rule', 'Partner offers are labeled and never influence the choice of the best option.'))}</p>"
        "</div>"
        "<div class='seller-strip'>"
        "<p><strong>Are you a seller?</strong> Savdo writes once about your public listing, "
        "for a real buyer with a real budget. Reply <strong>no</strong> or <strong>stop</strong> "
        "and the chat ends for good. Buyers see your public listing link; your number is never sold.</p>"
        "<a class='buy' style='display:inline-flex;padding:12px 18px;border-radius:11px;text-decoration:none;font-weight:700' href='#faq'>Seller FAQ</a>"
        "</div></section>"
    )


def _result_explain_section(s: dict) -> str:
    cards = "".join(
        f"<article class='tcard'><h3>{html.escape(title)}</h3><p>{html.escape(body)}</p></article>"
        for title, body in (
            ("Best option", s.get("result_best", "")),
            ("Backup", s.get("result_backup", "")),
            ("No deal · $0", s.get("result_nodeal", "")),
            ("Flagged", s.get("result_flagged", "")),
        )
    )
    return (
        "<section class='block reveal' id='results-explained'>"
        f"<div class='sec-head'><div class='sec-kicker'>{html.escape(s.get('start_kicker', 'Start in under 60 seconds'))}</div>"
        f"<h2 class='big'>{html.escape(s.get('result_title', 'How to read your result'))}</h2></div>"
        f"<div class='result-grid'>{cards}</div></section>"
    )


def _replay_rows(transcript: list, lang: str = "en") -> str:
    s = get_strings(lang)
    rows = []
    for line in transcript or []:
        if line.startswith("BOT:"):
            rows.append(
                "<div class='msgrow buyer'><div class='bubble buyer'>"
                f"<span class='who'>{html.escape(s.get('card_who_savdo', 'Savdo (for you)'))}</span>{html.escape(_clean_line(line[4:]))}</div>"
                "<div class='avatar' aria-hidden='true'>S</div></div>"
            )
        elif line.startswith("SELLER:"):
            rows.append(
                "<div class='msgrow seller-row'><div class='avatar seller' aria-hidden='true'>?</div>"
                f"<div class='bubble seller'><span class='who'>{html.escape(s.get('card_who_seller', 'Seller'))}</span>{html.escape(_clean_line(line[7:]))}</div></div>"
            )
        elif line.startswith("PING:"):
            rows.append(f"<div class='bubble system'>{html.escape(_clean_line(line[5:]))}</div>")
    return "".join(rows)


def render_realestate_html(lang: str = "en", joined=None) -> str:
    """Roadmap category page: apartment purchase, in build.

    The structured request form is live and feeds the waitlist with
    category=realestate; no apartment search runs today and the page
    says so plainly.
    """
    s = get_strings(lang)
    e = html.escape
    wl = stats.waitlist_status()
    re_count = int((wl.get("by_category") or {}).get("realestate", 0))
    joined_html = ""
    if joined is True:
        joined_html = f"<p class='paid-note'>{e(s.get('re_joined', 'You are on the real-estate waitlist.'))}</p>"
    elif joined is False:
        joined_html = f"<p class='demo-note'>{e(s['already'])}</p>"
    elif joined == "invalid":
        joined_html = f"<p class='demo-note'>{e(s.get('wl_invalid', 'That contact did not validate.'))}</p>"
    districts = ["Mirzo Ulugbek", "Yunusobod", "Shaykhantahur", "Chilanzar",
                 "Mirabad", "Yakkasaray", "Olmazor", "Uchtepa", "Sergeli",
                 "Bektemir", "Yashnobod", "Yangihayot"]
    district_opts = "".join(f"<option value='{e(d, quote=True)}'>{e(d)}</option>" for d in districts)
    body = (
        _header(lang)
        + f"<p class='eyebrow'><span class='dot'></span>{e(s.get('re_soon', 'Coming soon: in build'))}</p>"
        + f"<h2>{e(s.get('re_title', 'Buy an apartment with Savdo'))}</h2>"
        + f"<p class='line'>{e(s.get('re_intro', ''))}</p>"
        + f"<p class='demo-note'>{e(s.get('re_honest', ''))}</p>"
        + f"<p class='meta'><strong>{re_count}</strong> {e(s.get('re_count', 'buyers already waiting for real estate'))}.</p>"
        + joined_html
        + "<div class='card' style='margin:0'>"
        + "<form class='wl-form' action='/waitlist' method='post'>"
        + "<input type='hidden' name='category' value='realestate'>"
        + f"<input type='hidden' name='lang' value='{e(lang, quote=True)}'>"
        + f"<label>{e(s['contact'])}<input name='contact' required autocomplete='off' placeholder='{e(s.get('wl_contact_ph', '@username, email, or +998…'), quote=True)}'></label>"
        + f"<label>{e(s['name_opt'])}<input name='name' autocomplete='name'></label>"
        + f"<label>{e(s.get('re_city', 'City'))}<input name='re_city' value='Tashkent'></label>"
        + f"<label>{e(s.get('re_district', 'District'))}<select name='re_district'><option value=''></option>{district_opts}</select></label>"
        + f"<label>{e(s.get('re_rooms', 'Rooms'))}<select name='re_rooms'><option value=''>1-5</option>"
        + "".join(f"<option value='{n}'>{n}</option>" for n in (1, 2, 3, 4, 5)) + "</select></label>"
        + f"<label>{e(s.get('re_area', 'Min area, m²'))}<input name='re_area' inputmode='numeric' placeholder='50'></label>"
        + f"<label>{e(s.get('re_floor', 'Floor preference'))}<input name='re_floor' placeholder='2-5'></label>"
        + f"<label>{e(s.get('re_building', 'Building type'))}<select name='re_building'>"
        + "<option value='any'>Any</option><option value='brick'>Brick</option>"
        + "<option value='panel'>Panel</option><option value='new'>New build</option></select></label>"
        + f"<label>{e(s.get('re_budget', 'Budget, USD'))}<input name='re_budget' inputmode='numeric' placeholder='60000'></label>"
        + f"<fieldset><legend>{e(s.get('re_must', 'Must-haves'))}</legend>"
        + f"<label><input type='checkbox' name='re_must_elevator' value='1'> {e(s.get('re_must_elevator', 'Elevator'))}</label>"
        + f"<label><input type='checkbox' name='re_must_renovation' value='1'> {e(s.get('re_must_renovation', 'Renovated'))}</label>"
        + f"<label><input type='checkbox' name='re_must_docs' value='1'> {e(s.get('re_must_docs', 'Documents ready'))}</label>"
        + f"<label><input type='checkbox' name='re_must_mortgage' value='1'> {e(s.get('re_must_mortgage', 'Mortgage OK'))}</label></fieldset>"
        + f"<label>{e(s.get('re_notes', 'Notes (optional)'))}<input name='re_notes'></label>"
        + f"<button type='submit'>{e(s.get('re_join', 'Join the real-estate waitlist'))}</button>"
        + "</form></div>"
        + f"<p><a class='back' href='/'>{e(s.get('proof_try_search', 'Try your own search'))}</a> · <a class='back' href='/proof'>{e(s.get('nav_proof', 'Proof'))}</a></p>"
    )
    return _page("Savdo AI: real estate purchase (soon)", body, lang=lang, active="search",
                 description=s.get("meta_desc_realestate"), path="/realestate")


def _sources_section(s: dict) -> str:
    e = html.escape
    return (
        "<section class='block reveal'><div class='card' style='margin:0'>"
        f"<h2>{e(s.get('src_title', 'Sources status'))}</h2>"
        f"<p class='line'>{e(s.get('src_olx', 'OLX Uzbekistan: live primary source'))}</p>"
        f"<p class='line'>{e(s.get('src_tg', 'Telegram markets: live'))}</p>"
        f"<p class='line'>{e(s.get('src_birbir', 'Birbir: degraded'))}</p>"
        "</div></section>"
    )


def _roadmap_section(s: dict) -> str:
    e = html.escape
    return (
        "<section class='block reveal'><div class='card' style='margin:0'>"
        f"<p class='eyebrow'><span class='dot'></span>{e(s.get('re_soon', 'Coming soon: in build'))}</p>"
        f"<h2>{e(s.get('re_card_title', 'Real estate purchase'))}</h2>"
        f"<p class='line'>{e(s.get('re_card_text', ''))}</p>"
        f"<p><a class='buy' style='display:inline-flex;padding:12px 18px;border-radius:11px;text-decoration:none;font-weight:700' href='/realestate'>{e(s.get('re_card_btn', 'Join the real-estate waitlist'))}</a></p>"
        "</div></section>"
    )


def render_home_html(lang: str = "en", joined: bool | None = None,
                     offline_demo: bool = False) -> str:
    s = get_strings(lang)
    c = stats.counters()
    proof = pages.load_proof_listings()
    items = proof.get("items") or []
    total_saved = sum(float(i.get("savings_usd") or 0) for i in items)
    deals = sum(1 for i in items if i.get("agreed_price_usd"))
    # The 100-listing pipeline run supersedes the older proof set when
    # it exists: totals and case cards come from it.
    pipe = pages.load_pipeline100()
    pipe_items = []
    if pipe is not None:
        totals = pipe.get("totals") or {}
        total_saved = float(totals.get("total_savings_usd") or 0)
        deals = int(totals.get("deals") or 0)
        pipe_items = sorted(pipe.get("items") or [],
                            key=lambda i: i.get("priority_rank") or 10**9)

    onboard = (
        "<div class='onboard'>"
        f"<div class='o-kicker'>{html.escape(s.get('start_kicker', 'Start in under 60 seconds'))} · <span id='onboard-count'>0 / 3</span> {html.escape(s.get('start_ready', 'ready'))}</div>"
        "<div class='osteps'>"
        f"<div class='ostep' id='ostep-1'><span class='onum'>1</span><span>{html.escape(s.get('start1_t', 'What to buy'))}</span></div>"
        f"<div class='ostep' id='ostep-2'><span class='onum'>2</span><span>{html.escape(s.get('start2_t', 'Your max budget'))}</span></div>"
        f"<div class='ostep' id='ostep-3'><span class='onum'>3</span><span>{html.escape(s.get('start3_t', 'Must-haves (optional)'))}</span></div>"
        "</div><div class='obar' aria-hidden='true'><i id='obar-fill'></i></div>"
        f"<p class='o-hint'>{html.escape(s.get('start_hint', 'Savdo never offers above your max.'))}</p></div>"
    )
    if offline_demo:
        # Venue fallback: the banner carries the proof totals and the
        # three recovery doors (proof, video, live channel) so a
        # presenter on a phone never has to hunt for them mid-demo.
        proof_line = ""
        if pipe is not None:
            proof_line = (
                f"<div class='offline-proof'>{html.escape(s.get('offline_proof', 'Proof: {n} real listings analyzed, {d} simulated deals, {s} simulated savings.').format(n=int(totals.get('analyzed') or 0), d=deals, s=fmt_usd(total_saved)))}</div>"
            )
        offline_banner = (
            "<div class='offline-banner' role='status'>"
            f"{html.escape(s.get('offline_banner', 'Cached demo data mode.'))}"
            + proof_line
            + "<div class='offline-links'>"
            f"<a href='/proof'>{html.escape(s.get('nav_proof', 'Proof'))}</a> · "
            f"<a href='/demo'>{html.escape(s.get('nav_demo', 'Demo'))} ({html.escape(s.get('offline_video', '72s video'))})</a> · "
            f"<a href='https://t.me/savdo_ai_test' target='_blank' rel='noopener'>{html.escape(s.get('footer_live_channel', 'Live channel'))}</a>"
            "</div></div>"
        )
    else:
        offline_banner = ""
    console = (
        "<div class='console3' id='start'>"
        + offline_banner
        + f"<div class='c-head'><span class='c-dot'></span><span class='c-title'>{html.escape(s.get('agent_title', 'Agent console'))}</span>"
        f"<span class='c-sub'>{html.escape(s.get('offline_sub', 'cached demo data') if offline_demo else s.get('agent_live', 'live agent'))}</span></div>"
        + onboard
        + "<form class='agent-form' id='agent-form'>"
        f"<input id='agent-q' name='q' value='iPhone 15 Pro Max' placeholder='{html.escape(s.get('agent_q', 'What should Savdo buy?'), quote=True)}' autocomplete='off' aria-label='{html.escape(s.get('agent_q', 'What should Savdo buy?'), quote=True)}'>"
        f"<input id='agent-budget' name='budget' value='500' inputmode='numeric' placeholder='{html.escape(s.get('agent_budget', 'Budget $'), quote=True)}' aria-label='{html.escape(s.get('budget', 'Budget (USD)'), quote=True)}'>"
        f"<input class='agent-must' id='agent-must' name='must_haves' placeholder='{html.escape(s.get('must_haves_ph', 'Must-haves: 256GB, battery 85%+, never opened'), quote=True)}' autocomplete='off' aria-label='{html.escape(s.get('start3_t', 'Must-haves (optional)'), quote=True)}'>"
        f"<div class='agent-cats' role='group' aria-label='{html.escape(s.get('wl_cat', 'Category'), quote=True)}'>"
        f"<button type='button' data-agent-cat='phone' class='on' aria-pressed='true'>{html.escape(s.get('wl_cat_phone', 'Phones'))}</button>"
        f"<button type='button' data-agent-cat='car' aria-pressed='false'>{html.escape(s.get('wl_cat_car', 'Cars'))}</button>"
        f"<button type='button' data-agent-cat='rent' aria-pressed='false'>{html.escape(s.get('wl_cat_rent', 'Rent'))}</button></div>"
        f"<button type='submit' class='agent-go' id='agent-go'>{html.escape(s.get('agent_go', 'Start the agent'))}</button>"
        "</form>"
        f"<div class='agent-examples'><span style='font-size:12.5px;color:#9d968a'>{html.escape(s.get('agent_try', 'Try a real case:'))}</span>"
        "<button type='button' data-agent-example data-q='iPhone 15 Pro Max' data-budget='500' data-agent-cat='phone' data-must='256GB'>iPhone 15 Pro Max · $500</button>"
        "<button type='button' data-agent-example data-q='Cobalt' data-budget='9400' data-agent-cat='car' data-must='automatic, under 80 ming km, no paint'>Cobalt · 120 mln</button>"
        "<button type='button' data-agent-example data-q='2-room flat rent Tashkent' data-budget='400' data-agent-cat='rent' data-must='2 rooms'>Rent · 2 rooms · $400/mo</button>"
        "<button type='button' data-agent-example data-q='iPhone 17 Pro Max' data-budget='500' data-agent-cat='phone'>iPhone 17 Pro Max · $500</button></div>"
        f"<div class='timeline' id='agent-timeline' role='log' aria-live='polite' aria-label='{html.escape(s.get('a11y_agent_progress', 'Agent progress'), quote=True)}'></div>"
        "</div>"
    )
    hero = (
        "<header class='hero3'>"
        "<div>"
        f"<span class='eyebrow'><span class='dot'></span>{html.escape(s.get('hero_eyebrow', 'Cars and phones · Uzbekistan'))}</span>"
        f"<h1>{html.escape(s.get('hero_h1a', 'Tell Savdo what to buy.'))} <span class='accent'>{html.escape(s.get('hero_h1b', 'It finds, checks, and haggles.'))}</span></h1>"
        f"<p class='promise'>{html.escape(s['promise'])}</p>"
        f"<div class='trust-strip'><span>{_CHECK}{html.escape(s.get('trust1', 'Never above your budget'))}</span>"
        f"<span>{_CHECK}{html.escape(s.get('trust2', 'Pay only if we save you money'))}</span>"
        f"<span>{_CHECK}{pages.load_proof().get('tests_total', 118)} {html.escape(s.get('trust3', 'tests passing'))}</span></div>"
        "<div class='hero-proof'>"
        f"<div><b data-countup='{c.get('searches', 0)}'>{c.get('searches', 0)}</b><span>{html.escape(s['searches_run'])}</span></div>"
        f"<div><b data-countup='{c.get('haggles', 0)}'>{c.get('haggles', 0)}</b><span>{html.escape(s['haggles_run'])}</span></div>"
        f"<div><b>{fmt_usd(total_saved)}</b><span>{html.escape(s.get('cases_total_saved', 'saved across these cases'))}</span></div>"
        "</div></div>"
        + console
        + "</header>"
        + "<div class='agent-results' id='agent-results' aria-live='polite'></div>"
    )

    try:
        from search.deck_demo import _cobalt_seller_factory, cobalt_fixtures, cobalt_request
        from search.funnel import run_request_funnel as _funnel
        _res = _funnel(cobalt_request(paint="any"),
                       sources={"telegram": lambda _q: cobalt_fixtures()},
                       seller_factory=_cobalt_seller_factory, max_cards=3)
        _best = next((f for f in _res.flows if f.agreed), None)
        _lines = []
        for who, text in (_best.transcript if _best else []):
            tag = {"bot": "BOT", "seller": "SELLER", "system": "PING"}.get(who, "PING")
            _lines.append(f"{tag}: {text}")
        replay_rows = _replay_rows(_lines, lang)
    except Exception:
        replay_rows = ""
    watch = (
        "<section class='block reveal' id='watch'>"
        f"<div class='sec-head'><div class='sec-kicker'>{html.escape(s.get('watch_kicker', 'Watch it haggle'))}</div>"
        f"<h2 class='big'>{html.escape(s.get('watch_title', '125 million. Savdo brought it to 112.'))}</h2>"
        f"<p class='lede'>{html.escape(s.get('watch_sub', ''))}</p></div>"
        "<div class='watch-grid'>"
        "<div class='replay-panel'><div class='chathead'>"
        "<div class='avatar seller' aria-hidden='true'>?</div>"
        f"<div><div class='t'>{html.escape(s.get('watch_seller', 'Cobalt 2021 seller'))}</div><div class='s'>{html.escape(s.get('watch_seller_sub', 'Savdo asks, checks, then haggles'))}</div></div>"
        "<span class='badge in' style='margin-left:auto'>125 → 112 mln</span></div>"
        f"<div class='chat' id='replay-chat'>{replay_rows}</div>"
        f"<div class='chatbtns'><button type='button' class='ghostbtn' id='replay-play'>{html.escape(s.get('watch_play', 'Replay the chat'))}</button></div></div>"
        "<div>"
        f"<h3 style='font-size:22px;letter-spacing:-.5px;margin:0 0 10px'>Savdo asks before it haggles</h3>"
        "<p class='lede' style='font-size:16px'>Mileage and paint are missing in the post, so Savdo asks first. "
        "Only a car that fits your request reaches the haggle. The budget limit is in the code, "
        "so an offer above your max cannot be sent.</p>"
        "<p><a class='buy' style='display:inline-flex;padding:12px 18px;border-radius:11px;text-decoration:none;font-weight:700' href='/demo'>Open the live demo</a></p>"
        "</div></div></section>"
    )

    case_cards = []
    for it in pipe_items[:6]:
        sim = it.get("simulation") or {}
        agreed_uzs = sim.get("agreed_price_uzs")
        if agreed_uzs:
            ba = (f"<div class='ba'><span class='was'>{fmt_usd(it.get('price_usd'))}</span>"
                  f"<span class='now'>{html.escape(pages._fmt_uzs_compact(agreed_uzs))}</span>"
                  f"<span class='save'>−{html.escape(pages._fmt_uzs_compact(sim.get('savings_uzs') or 0))}</span></div>")
        else:
            ba = (f"<div class='ba'><span class='now'>{fmt_usd(it.get('price_usd'))}</span>"
                  "<span class='walk'>walked away</span></div>")
        case_cards.append(
            "<article class='case-card'>"
            f"<strong>{html.escape(it.get('title') or '')}</strong>"
            + ba
            + f"<p class='meta'>{html.escape(it.get('location') or '')} · {html.escape(it.get('source') or 'OLX')} · engine simulation, outreach queued</p>"
            + f"<p><a href='{html.escape(it.get('url') or '#', quote=True)}' target='_blank' rel='noopener'>{html.escape(s.get('proof_open', 'Open the real listing'))}</a></p>"
            + "</article>"
        )
    for it in ([] if pipe_items else items[:6]):
        agreed = it.get("agreed_price_usd")
        if agreed:
            ba = (f"<div class='ba'><span class='was'>{fmt_usd(it['seller_price_usd'])}</span>"
                  f"<span class='now'>{fmt_usd(agreed)}</span><span class='save'>−{fmt_usd(it.get('savings_usd') or 0)}</span></div>")
        else:
            ba = (f"<div class='ba'><span class='now'>{fmt_usd(it['seller_price_usd'])}</span>"
                  "<span class='walk'>walked away</span></div>")
        case_cards.append(
            "<article class='case-card'>"
            f"<strong>{html.escape(it['title'])}</strong>"
            + ba
            + f"<p class='meta'>{html.escape(it.get('location') or '')} · {html.escape(it.get('source') or 'OLX')}</p>"
            + f"<p><a href='{html.escape(it['url'], quote=True)}' target='_blank' rel='noopener'>{html.escape(s.get('proof_open', 'Open the real listing'))}</a></p>"
            + "</article>"
        )
    cases = (
        "<section class='block reveal' id='cases'>"
        f"<div class='sec-head'><div class='sec-kicker'>{html.escape(s.get('cases_kicker', 'Real cases'))}</div>"
        f"<h2 class='big'>{html.escape(s.get('cases_title', 'Real listings. Real prices. Honest savings math.'))}</h2>"
        f"<p class='lede'>{html.escape(s.get('cases_sub', ''))}</p></div>"
        "<div class='total-band'>"
        f"<div><b>{fmt_usd(total_saved)}</b><br><span>{html.escape(s.get('cases_total_saved', 'saved across these cases'))}</span></div>"
        + (f"<div><b>{deals}/{(pipe.get('totals') or {}).get('analyzed', 0)}</b><br><span>deals simulated of listings analyzed</span></div>"
           f"<div><b>{(pipe.get('totals') or {}).get('queue_ready', 0)}</b><br><span>outreach queue ready</span></div>"
           if pipe is not None else
           f"<div><b>{deals}/{len(items)}</b><br><span>{html.escape(s.get('cases_deals', 'deals closed'))}</span></div>")
        + f"<div><a href='/proof' style='color:#ffb59d;font-weight:750'>{html.escape(s.get('cases_all', 'See all cases'))} →</a></div>"
        "</div>"
        + "<div class='cases-grid'>" + "".join(case_cards) + "</div>"
        + "</section>"
    )

    gap_home = (
        "<section class='block reveal' id='gap'>"
        f"<div class='sec-head'><div class='sec-kicker'>{html.escape(s.get('gap_kicker', 'Budget too small?'))}</div>"
        f"<h2 class='big'>{html.escape(s.get('gap_home_title', 'Want a phone your budget cannot reach yet?'))}</h2>"
        f"<p class='lede'>{html.escape(s.get('gap_home_sub', ''))}</p></div>"
        "<p><button type='button' class='agent-go' style='max-width:420px' data-agent-example "
        "data-q='iPhone 17 Pro Max' data-budget='500' data-agent-cat='phone'>"
        "iPhone 17 Pro Max for $500: show my options</button></p>"
        "</section>"
    )

    precise = (
        "<section class='block reveal' id='precise'>"
        "<div class='sec-head'><div class='sec-kicker'>Precise request</div>"
        "<h2 class='big'>Know exactly what you want?</h2>"
        "<p class='lede'>Set year, mileage, paint, battery and more. Characteristics work as a filter: "
        "Savdo haggles only on listings that fit.</p></div>"
        "<div class='console'>"
        + _request_form(lang)
        + "<div style='border-top:1px solid var(--border-soft);margin:18px 0 4px;padding-top:6px'>"
        + f"<p class='meta' style='margin:8px 2px 0'><strong style='color:var(--text)'>{html.escape(s.get('quick_title', 'Quick search'))}</strong></p>"
        + _search_form(lang=lang)
        + "</div></div>"
        + "<div class='skel' id='skeleton' aria-hidden='true'><div class='s'></div><div class='s'></div></div>"
        + "</section>"
    )

    faq_items = "".join(
        f"<details><summary>{html.escape(s.get(f'faq{i}_q', ''))}</summary><p>{html.escape(s.get(f'faq{i}_a', ''))}</p></details>"
        for i in range(1, 11) if s.get(f"faq{i}_q")
    )
    faq = (
        "<section class='block reveal' id='faq'>"
        f"<div class='sec-head'><div class='sec-kicker'>{html.escape(s.get('faq_kicker', 'Honest answers'))}</div>"
        f"<h2 class='big'>{html.escape(s.get('faq_title', 'Questions people ask'))}</h2></div>"
        f"<div class='faq'>{faq_items}</div></section>"
    )

    qr = pages.qr_svg(pages.bot_url())
    qr_html = (f"<div class='qr' role='img' aria-label='{html.escape(s['tg_btn'] + ': @' + pages.bot_username(), quote=True)}'>{qr}</div>"
               if qr else "")
    tg_html = (
        f"<div class='card' style='margin:0'><h2>{html.escape(s['tg_title'])}</h2><div class='tg'>{qr_html}"
        f"<div><p class='line'>{html.escape(s['tg_text'])}</p>"
        f"<p><a class='buy' style='display:inline-flex;padding:12px 18px;border-radius:11px;text-decoration:none;font-weight:700' "
        f"href='{html.escape(pages.bot_url(), quote=True)}' target='_blank' rel='noopener'>{html.escape(s['tg_btn'])}: @{html.escape(pages.bot_username())}</a></p>"
        "<p class='line'>Live proof channel: <a href='https://t.me/savdo_ai_test' target='_blank' rel='noopener'>t.me/savdo_ai_test</a> "
        "(buyer requests, negotiation results, demo updates).</p></div></div></div>"
    )
    joined_html = ""
    if joined is True:
        joined_html = f"<p class='paid-note'>{html.escape(s['joined'])}</p>"
    elif joined is False:
        joined_html = f"<p class='demo-note'>{html.escape(s['already'])}</p>"
    elif joined == "invalid":
        joined_html = f"<p class='demo-note'>{html.escape(s.get('wl_invalid', 'That contact did not validate.'))}</p>"
    wl_status = stats.waitlist_status()
    waitlist_html = (
        "<div class='card' style='margin:0' id='waitlist'>"
        f"<h2>{html.escape(s['join_title'])}</h2>"
        f"<p class='meta'>{html.escape(s['join_text'])} "
        f"<strong id='waitlist-count'>{wl_status['stored']}</strong> {html.escape(s.get('wl_stored', s['waitlist_count']))}.</p>{joined_html}"
        "<form class='wl-form' id='waitlist-form' action='/waitlist' method='post'>"
        f"<label>{html.escape(s['contact'])}<input name='contact' required autocomplete='off' aria-describedby='waitlist-msg' placeholder='{html.escape(s.get('wl_contact_ph', '@username, email, or +998…'), quote=True)}'></label>"
        f"<label>{html.escape(s['name_opt'])}<input name='name' autocomplete='name' aria-describedby='waitlist-msg'></label>"
        f"<label>{html.escape(s.get('wl_want', 'What do you want to buy? (optional)'))}<input name='want' aria-describedby='waitlist-msg' placeholder='{html.escape(s.get('wl_want_ph', ''), quote=True)}'></label>"
        f"<label>{html.escape(s.get('wl_cat', 'Category'))}<select name='category' aria-describedby='waitlist-msg'>"
        f"<option value='phone'>{html.escape(s.get('wl_cat_phone', 'Phones'))}</option>"
        f"<option value='car'>{html.escape(s.get('wl_cat_car', 'Cars'))}</option>"
        f"<option value='rent'>{html.escape(s.get('wl_cat_rent', 'Rent'))}</option>"
        f"<option value='realestate'>{html.escape(s.get('wl_cat_realestate', 'Real estate (soon)'))}</option>"
        f"<option value='other'>{html.escape(s.get('wl_cat_other', 'Other'))}</option></select></label>"
        f"<button type='submit' id='waitlist-btn' data-busy='{html.escape(s.get('wl_sending', 'Joining…'), quote=True)}'>{html.escape(s['join_btn'])}</button>"
        "<p class='form-msg' id='waitlist-msg' role='status' aria-live='polite'></p></form>"
        f"<p class='wl-note'>{html.escape(s.get('wl_privacy', 'We message you only about early access.'))}</p>"
        f"<p class='wl-note'>{html.escape(wl_status['note'])}</p></div>"
    )
    body = (
        hero
        + _activity_section()
        + watch
        + cases
        + _roadmap_section(s)
        + _sources_section(s)
        + _pricing_section(s)
        + _trust_section(s)
        + _result_explain_section(s)
        + gap_home
        + "<section class='block reveal' id='how'>" + ui.how_it_works(s) + "</section>"
        + precise
        + ui.coins_section(s, int(c.get("coins_issued", 0)))
        + faq
        + "<section class='block' id='recent-box'></section>"
        + f"<section class='block reveal'><div class='split'>{tg_html}{waitlist_html}</div></section>"
    )
    return _page("Savdo AI: tell Savdo what to buy", body, lang=lang, active="search",
                 path="/")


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
    lang = payload.get("language") if payload.get("language") in ("en", "uz", "ru") else "en"
    s = get_strings(lang)
    e = html.escape
    rows = []
    for line in payload["transcript"]:
        if line.startswith("BOT:"):
            rows.append(
                "<div class='msgrow buyer'><div class='bubble buyer'>"
                f"<span class='who'>{e(s.get('card_who_savdo', 'Savdo (for you)'))}</span>{e(_clean_line(line[4:]))}</div>"
                "<div class='avatar' aria-hidden='true'>S</div></div>"
            )
        elif line.startswith("SELLER:"):
            rows.append(
                "<div class='msgrow seller-row'><div class='avatar seller' aria-hidden='true'>?</div>"
                f"<div class='bubble seller'><span class='who'>{e(s.get('card_who_seller', 'Seller'))}</span>{e(_clean_line(line[7:]))}</div></div>"
            )
        elif line.startswith("PING:"):
            rows.append(f"<div class='bubble system'>{e(_clean_line(line[5:]))}</div>")
    outcome = payload["outcome"]
    agreed = payload["agreed_price_usd"]
    seller_usd = payload["seller_price_usd"]
    budget_usd = payload["budget_usd"]
    if agreed:
        banner_cls, banner_text = "deal", s.get("hag_deal_at", "Deal at {x}").format(x=fmt_usd(agreed))
        savings = max(0.0, seller_usd - agreed)
        third = f"<div class='cell'><b>{e(fmt_usd(savings))}</b><span>{e(s.get('hag_you_save', 'You save vs asking price'))}</span></div>"
    elif outcome == "WALK_AWAY":
        banner_cls, banner_text = "walk", s.get("hag_walk", "Walked away: seller stayed above your budget")
        third = f"<div class='cell'><b>$0</b><span>{e(s.get('hag_pay_nothing', 'You pay nothing. Savdo is free for buyers'))}</span></div>"
    elif outcome == "HANDOFF":
        banner_cls, banner_text = "needs", s.get("hag_needs", "Needs you: the seller asked something only you can answer")
        third = f"<div class='cell'><b>{e(s.get('hag_you', 'You'))}</b><span>{e(s.get('hag_one_question', 'One question only you can answer'))}</span></div>"
    else:
        banner_cls, banner_text = "walk", f"{s.get('hag_outcome', 'Outcome')}: {outcome}"
        third = f"<div class='cell'><b>—</b><span>{e(s.get('hag_outcome', 'Outcome'))}</span></div>"
    back_url = f"/search?q={quote_plus(payload['title'])}&budget={payload['budget_usd'] or ''}&lang={lang}"
    body = (
        _header(lang)
        + f"<h2>{e(s.get('hag_title', 'Haggle demo:'))} {e(payload['title'])}</h2>"
        + f"<p class='meta'>{e(s.get('hag_seller_asks', 'Seller asks'))} {e(fmt_usd(seller_usd))} · "
          f"{e(s.get('hag_your_budget', 'Your budget'))} {e(fmt_usd(budget_usd))} · {e(s.get('hag_language', 'Language'))}: {e(payload['language'])}</p>"
        + f"<div class='outcome {banner_cls}'>{e(banner_text)}</div>"
        + "<div class='savecard'>"
          f"<div class='cell'><b>{e(fmt_usd(seller_usd))}</b><span>{e(s.get('hag_asking_price', 'Seller asking price'))}</span></div>"
          f"<div class='cell'><b>{e(fmt_usd(budget_usd))}</b><span>{e(s.get('hag_max_code', 'Your max, enforced in code'))}</span></div>"
          + third + "</div>"
        + f"<p class='demo-note'>{e(s.get('hag_demo_note', 'Demo simulation with a simulated seller. Savdo never offers above your budget. Live haggling with the real seller runs in Telegram once your account is connected.'))}</p>"
        + "<div class='chatwrap'><div class='chathead'>"
          "<div class='avatar seller' aria-hidden='true'>?</div>"
          f"<div><div class='t'>{e(s.get('card_who_seller', 'Seller'))}</div><div class='s'>{e(s.get('hag_sim_seller', 'simulated seller · Savdo negotiates for you'))}</div></div>"
          f"<span class='badge in' style='margin-left:auto'>{e(s.get('hag_active', 'Savdo active'))}</span></div>"
        + "<div class='chat' id='haggle-chat'>" + "".join(rows)
        + "<div class='typing' id='typing' aria-hidden='true'><i></i><i></i><i></i></div></div>"
        + f"<div class='chatbtns'><button type='button' class='ghostbtn' id='chat-replay'>{e(s.get('hag_replay', 'Replay chat'))}</button>"
          f"<button type='button' class='ghostbtn' id='chat-showall'>{e(s.get('hag_show_all', 'Show all'))}</button></div></div>"
        + f"<div class='card'><h3>{e(s.get('hag_next', 'Next steps'))}</h3>"
          f"<p class='line'>{e(s.get('hag_next1', '1. Savdo pings you only at your price. You inspect the item and check documents yourself.'))}</p>"
          f"<p class='line'>{e(s.get('hag_next2', '2. Savdo is free for buyers: partners pay Savdo, you pay nothing.'))}</p>"
          f"<p class='line'>{e(s.get('hag_next3', '3. The seller contact and listing link are open right away.'))}</p></div>"
        + f"<p><a class='back' href='{e(back_url, quote=True)}'>&larr; {e(s.get('hag_back', 'Back to results'))}</a> · "
          f"<a class='back' href='/'>{e(s.get('hag_new_search', 'New search'))}</a></p>"
    )
    return _page(f"Savdo AI haggle: {payload['title']}", body, lang=lang,
                 path="/haggle")


class Handler(BaseHTTPRequestHandler):
    search_fn = None  # injectable for tests
    # HTTP/1.1 + unbuffered writes: the default HTTP/1.0 close raced the
    # Railway edge proxy and truncated bodies intermittently (live MCP
    # IncompleteRead, Dec 20). Explicit length + flush + graceful close.
    protocol_version = "HTTP/1.1"
    wbufsize = 0
    timeout = 30  # idle keep-alive connections close after 30s
    server_version = "SavdoAI"  # never advertise the Python version
    sys_version = ""

    def version_string(self):
        return "SavdoAI"

    def log_message(self, fmt, *args):  # keep logs quiet
        pass

    def _security_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Content-Security-Policy", _CSP)
        self.send_header("Permissions-Policy",
                         "camera=(), microphone=(), geolocation=()")
        # Served over HTTPS on Railway; ignored by browsers over plain
        # HTTP, so local dev is unaffected.
        self.send_header("Strict-Transport-Security",
                         "max-age=31536000; includeSubDomains")

    def _client_ip(self) -> str:
        # Railway's edge sets X-Forwarded-For; first hop is the client.
        xff = self.headers.get("X-Forwarded-For") or ""
        if xff.strip():
            return xff.split(",")[0].strip()[:64] or "unknown"
        return self.client_address[0] if self.client_address else "unknown"

    def _rate_limited(self, bucket: str, as_json: bool = True,
                      lang: str = "en") -> bool:
        """Send a 429 and return True when this IP is over the limit."""
        retry = _rate_limit_retry(bucket, self._client_ip())
        if retry is None:
            return False
        extra = {"Retry-After": str(retry)}
        if bucket == "mcp":
            self._send_json(
                {"jsonrpc": "2.0", "id": None,
                 "error": {"code": -32000,
                           "message": "rate limit exceeded, please retry shortly"}},
                429, extra_headers=extra)
        elif as_json:
            self._send_json(
                {"ok": False,
                 "error": "rate limit exceeded, please retry shortly",
                 "retry_after_seconds": retry},
                429, extra_headers=extra)
        else:
            self._send_error(429, "too many requests, please retry shortly",
                             False, lang, extra_headers=extra)
        return True

    def _redirect(self, status: int, location: str):
        try:
            self.send_response(status)
            self.send_header("Location", location)
            self.send_header("Content-Length", "0")
            self._security_headers()
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _path_blocked(self, parsed, as_json: bool, lang: str) -> bool:
        """Reject oversized URLs and traversal/dotfile paths with 4xx.

        Routing is explicit-match only, so these already 404; the guard
        makes the refusal deliberate (and keeps %2e%2e-style encodings
        out of every route, present and future).
        """
        if len(self.path) > MAX_URL_CHARS:
            self._send_error(414, "request target too long", as_json, lang)
            return True
        decoded = unquote(parsed.path or "")
        segments = decoded.split("/")
        if ("\\" in decoded or "\x00" in decoded or ".." in segments
                or any(seg.startswith(".") for seg in segments if seg)):
            self._send_error(404, "not found", as_json, lang)
            return True
        return False

    def send_error(self, code, message=None, explain=None):
        # Clean protocol errors (bad request lines, unknown methods):
        # no version banner, no stack or path details, ever.
        try:
            path = urlparse(getattr(self, "path", "") or "").path
        except Exception:
            path = ""
        if path.startswith("/api/") or path == "/mcp":
            body = b'{"error": "request error"}'
            content_type = "application/json"
        else:
            body = (b"<!doctype html><title>Savdo AI</title>"
                    b"<p>Request error. <a href='/'>Back to search</a></p>")
            content_type = "text/html; charset=utf-8"
        try:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self._security_headers()
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if getattr(self, "command", "") != "HEAD":
                self.wfile.write(body)
        except Exception:
            pass

    def _method_not_allowed(self):
        self._send_json({"error": "method not allowed"}, 405,
                        extra_headers={"Allow": "GET, POST, HEAD"})

    do_PUT = _method_not_allowed
    do_DELETE = _method_not_allowed
    do_PATCH = _method_not_allowed
    do_OPTIONS = _method_not_allowed

    def do_HEAD(self):
        self._head_only = True
        self.do_GET()


    def _graceful_close(self):
        """Lingering close: half-close write side, drain any unread bytes.

        Closing a socket with unread request data (or too fast through a
        proxy chain) sends RST and discards response bytes already sent,
        which clients see as IncompleteRead (live, Dec 20). Draining
        first makes the close a clean FIN after the full body.
        """
        self.close_connection = True
        try:
            self.connection.shutdown(1)  # SHUT_WR
        except OSError:
            return
        try:
            self.connection.settimeout(0.6)
            drained = 0
            deadline = time.monotonic() + 2.0
            while drained < 1024 * 1024 and time.monotonic() < deadline:
                chunk = self.connection.recv(4096)
                if not chunk:
                    break
                drained += len(chunk)
        except OSError:
            pass

    def _send(self, body: str, content_type: str, status: int = 200,
              cache_control: str | None = None,
              extra_headers: dict | None = None):
        data = body.encode("utf-8")
        gzipped = False
        if (len(data) > 1024
                and "gzip" in (self.headers.get("Accept-Encoding") or "")
                and content_type.startswith(("text/html", "text/plain",
                                             "application/json"))):
            import gzip as _gzip

            data = _gzip.compress(data, 6)
            gzipped = True
        try:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self._security_headers()
            if extra_headers:
                for name, value in extra_headers.items():
                    self.send_header(name, value)
            if gzipped:
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Vary", "Accept-Encoding")
            if cache_control:
                self.send_header("Cache-Control", cache_control)
            elif content_type.startswith("text/html"):
                self.send_header("Cache-Control", "no-cache")
            else:
                self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if not getattr(self, "_head_only", False):
                self.wfile.write(data)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass  # client went away; never let it kill the handler thread

    def _send_static_png(self, filename: str):
        import os as _os

        path = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)),
                             "static", filename)
        if not _os.path.exists(path):
            self._send_json({"error": "not found"}, 404)
            return
        with open(path, "rb") as fh:
            data = fh.read()
        try:
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(data)))
            self._security_headers()
            self.send_header("Cache-Control", "public, max-age=86400")
            self.end_headers()
            if not getattr(self, "_head_only", False):
                self.wfile.write(data)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _send_error(self, status: int, message: str, as_json: bool,
                    lang: str = "en", extra_headers: dict | None = None):
        if as_json:
            self._send_json({"error": message}, status,
                            extra_headers=extra_headers)
        else:
            s = get_strings(lang)
            e = html.escape
            body = (
                _header(lang)
                + "<div class='error-box' role='alert'>"
                + f"<h2>{e(s.get('error_title', 'Something went wrong'))}</h2>"
                + f"<p>{e(message)}</p>"
                + f"<p>{e(s.get('error_retry', 'Please retry in a moment.'))}</p>"
                + f"<p><a class='back' href='/'>&larr; {e(s.get('error_back', 'Back to search'))}</a>"
                + f" · <a class='back' href='/proof'>{e(s.get('nav_proof', 'Proof'))}</a>"
                + f" · <a class='back' href='/demo'>{e(s.get('nav_demo', 'Demo'))}</a></p></div>"
            )
            self._send(_page("Savdo AI error", body, lang=lang, path="/error",
                             noindex=True),
                       "text/html; charset=utf-8", status,
                       extra_headers=extra_headers)

    def _send_json(self, payload: dict, status: int = 200,
                   extra_headers: dict | None = None):
        self._send(json.dumps(payload, ensure_ascii=False), "application/json",
                   status, extra_headers=extra_headers)

    def do_GET(self):
        if not _CONCURRENCY.acquire(blocking=False):
            self._send_json({"error": "server busy, please retry shortly"}, 503)
            return
        try:
            parsed = urlparse(self.path)
            params = parse_qs(parsed.query)
            as_json = parsed.path.startswith("/api/") or (params.get("format") or [""])[0] == "json"
            lang = (params.get("lang") or ["en"])[0]
            if lang not in ("en", "uz", "ru"):
                lang = "en"
            if self._path_blocked(parsed, as_json, lang):
                return
            try:
                self._do_GET(parsed, params)
            except ValueError as exc:
                print(f"[web] GET {parsed.path} bad request: {type(exc).__name__}: {exc}")
                self._send_error(400, _safe_message(str(exc)), as_json, lang)
            except Exception as exc:  # never drop the connection (Railway 502)
                print(f"[web] GET {parsed.path} failed: {type(exc).__name__}: {exc}")
                self._send_error(500, "internal error, please retry", as_json, lang)
        finally:
            _CONCURRENCY.release()

    def _do_GET(self, parsed, params):
        lang = (params.get("lang") or ["en"])[0]
        if lang not in ("en", "uz", "ru"):
            lang = "en"
        if parsed.path in ("/favicon.svg", "/favicon.ico"):
            self._send(_FAVICON_SVG, "image/svg+xml",
                       cache_control="public, max-age=86400")
            return
        if parsed.path == "/og.png":
            self._send_static_png("og.png")
            return
        if parsed.path == "/icon-180.png":
            self._send_static_png("icon-180.png")
            return
        if parsed.path == "/robots.txt":
            self._send("User-agent: *\nAllow: /\n"
                       f"Sitemap: {_BASE_URL}/sitemap.xml\n",
                       "text/plain; charset=utf-8",
                       cache_control="public, max-age=86400")
            return
        if parsed.path == "/sitemap.xml":
            urls = "".join(
                f"<url><loc>{_BASE_URL}{p}</loc></url>"
                for p in ("/", "/proof", "/demo", "/seller", "/realestate",
                          "/watch", "/feedback"))
            self._send("<?xml version='1.0' encoding='UTF-8'?>"
                       "<urlset xmlns='http://www.sitemaps.org/schemas/sitemap/0.9'>"
                       + urls + "</urlset>",
                       "application/xml; charset=utf-8",
                       cache_control="public, max-age=86400")
            return
        if (parsed.path != "/" and parsed.path.endswith("/")
                and parsed.path.rstrip("/") in _KNOWN_PATHS):
            self._redirect(302, parsed.path.rstrip("/"))
            return
        if parsed.path.startswith("/go/"):
            # Partner click tracking: log the event (no personal
            # data) and redirect to the partner URL.
            offer_id = unquote(parsed.path[len("/go/"):]).strip("/")
            offer = partner_offers.get_offer(offer_id) if offer_id else None
            if not offer or not offer.get("url"):
                self._send(render_not_found(lang), "text/html; charset=utf-8", 404)
                return
            partner_offers.log_click(
                offer_id,
                request_id=(params.get("rid") or [""])[0],
                source=(params.get("src") or ["web"])[0],
            )
            self._redirect(302, str(offer["url"]))
            return
        if parsed.path == "/demo-video.mp4":
            import os as _os
            vpath = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "static", "demo-video.mp4")
            if not _os.path.exists(vpath):
                self._send_json({"error": "demo video not uploaded yet"}, 404)
                return
            size = _os.path.getsize(vpath)
            range_header = self.headers.get("Range") or ""
            start, end = 0, size - 1
            partial = False
            if range_header.startswith("bytes="):
                try:
                    lo, _, hi = range_header[6:].partition("-")
                    start = int(lo) if lo else 0
                    end = int(hi) if hi else size - 1
                    end = min(end, size - 1)
                    partial = 0 <= start <= end
                except ValueError:
                    partial = False
            with open(vpath, "rb") as fh:
                fh.seek(start)
                data = fh.read(end - start + 1)
            self.send_response(206 if partial else 200)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Accept-Ranges", "bytes")
            if partial:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Content-Length", str(len(data)))
            self._security_headers()
            self.send_header("Cache-Control", "public, max-age=3600")
            self.end_headers()
            if not getattr(self, "_head_only", False):
                try:
                    self.wfile.write(data)
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass
            return
        if parsed.path == "/health":
            self._send_json({"ok": True, "service": "savdo-ai", "mcp": "/mcp"})
            return
        if parsed.path == "/offline":
            # Self-contained static fallback: works from the file alone
            # (open static/offline-fallback.html locally if the app is down).
            import os as _os
            fpath = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)),
                                  "static", "offline-fallback.html")
            if not _os.path.exists(fpath):
                self._send_json({"error": "offline fallback not built"}, 404)
                return
            with open(fpath, encoding="utf-8") as fh:
                self._send(fh.read(), "text/html; charset=utf-8")
            return
        if parsed.path == "/api/demo/snapshots":
            snaps = agent_run.load_snapshots()
            self._send_json({
                "ok": True, "cached_demo": True,
                "captured_at": snaps.get("captured_at"),
                "cases": {k: {"label": v.get("label"),
                              "funnel": (v.get("result") or {}).get("funnel")}
                          for k, v in (snaps.get("cases") or {}).items()},
                "note": "Cached demo data. Use ?demo=offline on the home page.",
            })
            return
        if parsed.path in ("/mentors", "/pitch"):
            # Retired hackathon pages: the site is a product site now.
            self._redirect(302, "/")
            return
        if parsed.path.startswith("/api/agent/run/"):
            run_id = parsed.path.rsplit("/", 1)[-1]
            run = agent_run.get_run(run_id) if len(run_id) <= 64 else None
            if run is None:
                self._send_json({"error": "run not found"}, 404)
                return
            self._send_json(agent_run.public_run(run))
            return
        if parsed.path == "/agent/results":
            run = agent_run.get_run((params.get("run") or [""])[0])
            if run is None or run.get("status") != "done":
                self._send("<p class='meta' role='status'>Agent run not ready yet.</p>",
                           "text/html; charset=utf-8")
                return
            self._send(_agent_results_fragment(run, lang), "text/html; charset=utf-8")
            return
        if parsed.path == "/api/activity":
            self._send_json(activity_payload())
            return
        if parsed.path == "/api/waitlist":
            self._send_json({"ok": True, **stats.waitlist_status()})
            return
        if parsed.path == "/api/export":
            # Token-gated full export for backups (round 5). Disabled
            # (404) unless SAVDO_EXPORT_TOKEN is set on the server;
            # the token is compared in constant time and never logged.
            # Rate-limited first so token guessing stays slow.
            if self._rate_limited("export"):
                return
            import hmac as _hmac
            import os as _os
            from datetime import datetime as _dt, timezone as _tz

            expected = _os.environ.get("SAVDO_EXPORT_TOKEN", "").strip()
            given = (self.headers.get("X-Savdo-Export-Token") or "").strip()
            if not expected:
                self._send_json({"ok": False, "error": "export disabled"},
                                status=404)
                return
            if not given or not _hmac.compare_digest(given, expected):
                self._send_json({"ok": False, "error": "unauthorized"},
                                status=401)
                return
            proof_path = (_os.environ.get("SAVDO_PROOF_LOG", "").strip()
                          or _os.path.join(
                              _os.environ.get("SAVDO_DATA_DIR", "").strip()
                              or "data", "proof_log.jsonl"))
            proof_records = []
            try:
                from bot.outreach import ProofLog

                proof_records = ProofLog(proof_path).read_all()
            except Exception:
                proof_records = []
            suppression = []
            try:
                from bot.suppression import load_suppressions

                suppression = sorted(
                    {"kind": kind, "sha256": digest}
                    for kind, digest in load_suppressions())
            except Exception:
                suppression = []
            self._send_json({
                "ok": True,
                "exported_at": _dt.now(_tz.utc).isoformat(),
                **stats.export_snapshot(),
                "proof_log": proof_records,
                "suppression": suppression,
            })
            return
        if parsed.path == "/proof":
            self._send(pages.render_proof(_page, _header, lang), "text/html; charset=utf-8")
            return
        if parsed.path == "/realestate":
            joined_raw = (params.get("joined") or [""])[0]
            joined = (True if joined_raw == "1" else
                      False if joined_raw == "0" else
                      "invalid" if joined_raw == "invalid" else None)
            self._send(render_realestate_html(lang, joined=joined),
                       "text/html; charset=utf-8")
            return
        if parsed.path == "/api/sources":
            self._send_json({
                "ok": True,
                "sources": {
                    "olx": {"status": "live", "note": "primary source"},
                    "telegram": {"status": "live", "note": "channel previews + supervised outreach"},
                    "birbir": {"status": "degraded",
                               "note": "site returns 403; runs continue on OLX + Telegram"},
                },
            })
            return
        if parsed.path == "/api/watcher/status":
            from search.watcher import watcher_status

            self._send_json({"ok": True, **watcher_status()})
            return
        if parsed.path == "/seller":
            from seller_content import get_seller_view

            view = get_seller_view(lang)
            landing = view["landing"]
            parts = [_header(lang), f"<h2>{html.escape(landing['title'])}</h2>",
                     f"<p class='line'>{html.escape(landing['subtitle'])}</p>"]
            for key in ("what_is_savdo", "why_agent_writes"):
                items = "".join(f"<li>{html.escape(str(x))}</li>" for x in landing.get(key, []))
                parts.append(f"<ul class='line'>{items}</ul>")
            for entry in landing.get("what_you_can_do", []):
                parts.append(
                    f"<div class='kv'><span>{html.escape(str(entry.get('action', '')))}</span>"
                    f"<b>{html.escape(str(entry.get('example', '')))}</b></div>"
                    f"<p class='line'>{html.escape(str(entry.get('how', '')))}</p>")
            for key in ("safety", "opt_out"):
                block = landing.get(key)
                if isinstance(block, dict):
                    for value in block.values():
                        if isinstance(value, str):
                            parts.append(f"<p class='line'>{html.escape(value)}</p>")
                        elif isinstance(value, list):
                            items = "".join(f"<li>{html.escape(str(x))}</li>" for x in value)
                            parts.append(f"<ul class='line'>{items}</ul>")
                elif isinstance(block, list):
                    items = "".join(f"<li>{html.escape(str(x))}</li>" for x in block)
                    parts.append(f"<ul class='line'>{items}</ul>")
                elif isinstance(block, str):
                    parts.append(f"<p class='line'>{html.escape(block)}</p>")
            parts.append("<h3>FAQ</h3>")
            for item in view.get("faq", []):
                q = item.get("q") or item.get("question") or ""
                a = item.get("a") or item.get("answer") or ""
                parts.append(f"<p class='line'><strong>{html.escape(str(q))}</strong><br>{html.escape(str(a))}</p>")
            parts.append("<p><a class='back' href='/'>Savdo AI home</a> · "
                         "<a class='back' href='https://t.me/savdo_ai_test'>Telegram channel</a></p>")
            self._send(_page("Savdo AI for sellers", "".join(parts), lang=lang,
                             description=get_strings(lang).get("meta_desc_seller"),
                             path="/seller"),
                       "text/html; charset=utf-8")
            return
        if parsed.path == "/feedback":
            self._send(pages.render_feedback(_page, _header, lang=lang),
                       "text/html; charset=utf-8")
            return
        if parsed.path in ("/request", "/api/request"):
            want_json = (parsed.path == "/api/request"
                         or (params.get("format") or [""])[0] == "json")
            if self._rate_limited("search", want_json, lang):
                return
            flat = {k: v[0] for k, v in params.items()}
            if any(len(v) > MAX_QUERY_CHARS for v in flat.values()):
                self._send_error(400, "request field too long (max 2000 characters)",
                                 want_json, lang)
                return
            if not (flat.get("model") or flat.get("q") or flat.get("category")):
                self._send_error(400, "missing request fields", want_json, lang)
                return
            stats.bump("searches")
            payload = request_payload(flat)
            if parsed.path == "/api/request" or (params.get("format") or [""])[0] == "json":
                self._send_json(payload)
            else:
                self._send(render_request_html(payload, lang), "text/html; charset=utf-8")
            return
        if parsed.path == "/watch":
            self._send(pages.render_watch(_page, _header, lang=lang),
                       "text/html; charset=utf-8")
            return
        if parsed.path in ("/demo", "/demo/transcript.txt"):
            if self._rate_limited("search", False, lang):
                return
            stats.bump("demo_runs")
            payload = search_payload("iPhone 15 Pro Max", "500", search_fn=self.search_fn)
            pick = pages._pick_clean(payload.get("results") or []) or pages.FIXTURE
            haggle = haggle_demo_payload(pick["title"], str(pick["price_usd"]), "500", "uz")
            if parsed.path.endswith("transcript.txt"):
                self._send(pages.demo_transcript(haggle), "text/plain; charset=utf-8")
            else:
                self._send(
                    pages.render_demo_deck(_page, _header, render_card_html,
                                           payload, lang=lang),
                    "text/html; charset=utf-8",
                )
            return
        if parsed.path in ("/search", "/api/search"):
            want_json = (parsed.path == "/api/search"
                         or (params.get("format") or [""])[0] == "json")
            if self._rate_limited("search", want_json, lang):
                return
            query = (params.get("q") or [""])[0].strip()
            budget_raw = (params.get("budget") or [""])[0].strip()
            location = (params.get("location") or [""])[0].strip()
            if len(query) > MAX_QUERY_CHARS or len(location) > MAX_QUERY_CHARS:
                self._send_error(400, "q too long (max 2000 characters)",
                                 want_json, lang)
                return
            if not query:
                self._send_error(400, "missing q", want_json, lang)
                return
            stats.bump("searches")
            payload = search_payload(query, budget_raw, location, search_fn=self.search_fn)
            if parsed.path == "/api/search" or (params.get("format") or [""])[0] == "json":
                self._send_json(payload)
            else:
                self._send(render_results_html(payload, lang), "text/html; charset=utf-8")
            return
        if parsed.path == "/haggle":
            haggle_json = (params.get("format") or [""])[0] == "json"
            if self._rate_limited("search", haggle_json, lang):
                return
            title = (params.get("title") or ["Item"])[0]
            if len(title) > MAX_QUERY_CHARS:
                self._send_error(400, "title too long (max 2000 characters)",
                                 haggle_json, lang)
                return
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
        if parsed.path == "/":
            joined_param = (params.get("joined") or [""])[0]
            joined = True if joined_param == "1" else (
                False if joined_param == "0" else ("invalid" if joined_param == "invalid" else None))
            offline_demo = agent_run.offline_enabled(
                {"demo": (params.get("demo") or [""])[0]})
            self._send(render_home_html(lang, joined, offline_demo=offline_demo),
                       "text/html; charset=utf-8")
            return
        if (parsed.path.startswith("/api/")
                or (params.get("format") or [""])[0] == "json"):
            self._send_json({"error": "not found"}, 404)
            return
        self._send(render_not_found(lang), "text/html; charset=utf-8", 404)

    def do_POST(self):
        if not _CONCURRENCY.acquire(blocking=False):
            self._send_json({"error": "server busy, please retry shortly"}, 503)
            return
        try:
            parsed = urlparse(self.path)
            if self._path_blocked(parsed, True, "en"):
                return
            self._do_POST()
        except Exception as exc:  # never drop the connection (Railway 502)
            print(f"[web] POST failed: {type(exc).__name__}: {exc}")
            parsed = urlparse(self.path)
            form_post = parsed.path in ("/waitlist", "/card/pay", "/feedback",
                                        "/watch/simulate")
            wants_json = (parsed.path.startswith("/api/")
                          or parsed.path == "/mcp"
                          or (parse_qs(parsed.query).get("format") or [""])[0] == "json")
            if form_post and not wants_json:
                self._send_error(500, "internal error, please retry", False)
            else:
                self._send_json({"error": "internal error, please retry"}, 500)
        finally:
            _CONCURRENCY.release()

    def _json_body(self):
        """Parse the request body as JSON.

        Returns (data, state): state "json" with a dict, "form" when the
        body is not JSON and the client did not claim JSON (form posts
        stay supported), or "bad" when JSON was claimed but invalid.
        """
        raw = getattr(self, "_raw_body", b"")
        claimed_json = "json" in (self.headers.get("Content-Type") or "").lower()
        text = raw.decode("utf-8", "replace").strip()
        if not text:
            return {}, "json"
        try:
            data = json.loads(text)
        except ValueError:
            return None, "bad" if claimed_json else "form"
        if not isinstance(data, dict):
            return None, "bad" if claimed_json else "form"
        return data, "json"

    def _read_form(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        raw = getattr(self, "_raw_body", b"")
        parsed = parse_qs(raw.decode("utf-8", "replace"))
        return {k: v[0] for k, v in parsed.items()}

    def _do_POST(self):
        # Drain the request body once up front: keep-alive requires the
        # body consumed before the next request on this connection, and
        # closing with unread bytes truncates responses through proxies.
        # Bodies are capped: every real payload here is a few hundred
        # bytes, so anything past 64 KB is abuse, not a demo click.
        raw_len = self.headers.get("Content-Length")
        try:
            _len = int(raw_len) if raw_len is not None else 0
        except ValueError:
            self._send_json({"error": "invalid Content-Length"}, 400)
            self._graceful_close()
            return
        if _len < 0:
            self._send_json({"error": "invalid Content-Length"}, 400)
            self._graceful_close()
            return
        if _len > MAX_BODY_BYTES:
            self._send_json({"ok": False, "error": "request body too large",
                             "max_bytes": MAX_BODY_BYTES}, 413)
            self._graceful_close()
            return
        self._raw_body = self.rfile.read(_len) if _len > 0 else b""
        parsed = urlparse(self.path)
        if parsed.path == "/api/warm":
            # Strictly rate-limited (2/min/IP) and optionally token
            # gated: set SAVDO_WARM_TOKEN on the server and send it as
            # X-Savdo-Warm-Token to require it. Unset = open but slow.
            if self._rate_limited("warm"):
                return
            expected_warm = os.environ.get("SAVDO_WARM_TOKEN", "").strip()
            if expected_warm:
                given_warm = (self.headers.get("X-Savdo-Warm-Token") or "").strip()
                if not hmac.compare_digest(given_warm, expected_warm):
                    self._send_json({"ok": False, "error": "unauthorized"}, 401)
                    return
            with _WARM_LOCK:
                already = _WARMING
            if not already:
                threading.Thread(target=_warm_quietly, daemon=True,
                                 name="savdo-warm").start()
            self._send_json({"ok": True, "warming": True, "already_running": already,
                             "queries": [q for q, _b in DEMO_WARM_QUERIES]})
            return
        if parsed.path == "/api/agent/run":
            if self._rate_limited("agent_run"):
                return
            body_params, state = self._json_body()
            if state == "bad":
                self._send_json({"error": "invalid JSON"}, 400)
                return
            if state == "form":
                raw = getattr(self, "_raw_body", b"")
                body_params = {k: v[0] for k, v in parse_qs(raw.decode("utf-8", "ignore")).items()}
            for value in body_params.values():
                if isinstance(value, str) and len(value) > MAX_QUERY_CHARS:
                    self._send_json({"error": "field too long (max 2000 characters)"}, 400)
                    return
            q_text = str(body_params.get("q") or body_params.get("query") or "").strip()
            if not q_text:
                self._send_json({"error": "missing q"}, 400)
                return
            body_params["q"] = q_text
            stats.bump("searches")
            run = agent_run.start_run(body_params)
            self._send_json({"id": run["id"], "status": run["status"]})
            return
        if parsed.path == "/api/commission-quote":
            if self._rate_limited("commission_quote"):
                return
            body_params, state = self._json_body()
            if state != "json":
                self._send_json({"error": "invalid JSON"}, 400)
                return
            try:
                listing = int(body_params.get("listing_price_uzs") or body_params.get("listing_price") or 0)
                agreed = int(body_params.get("agreed_price_uzs") or body_params.get("agreed_price") or 0)
            except (TypeError, ValueError):
                listing = agreed = 0
            if listing <= 0 or agreed <= 0:
                self._send_json({"error": "listing_price_uzs and agreed_price_uzs must be positive integers"}, 400)
                return
            quote = commission_quote(listing, agreed)
            note = ("Demo quote. Fee is 10% of savings, 0 if no savings. No real money moves in demo."
                    if fee_enabled() else
                    "Savdo is free for buyers: the fee is 0. Partners pay Savdo.")
            self._send_json({"ok": True, "demo": True, "quote": quote.to_dict(),
                             "fee_mode": quote.to_dict()["fee_mode"],
                             "note": note})
            return
        if parsed.path == "/card/pay":
            pay_json = (parse_qs(parsed.query).get("format") or [""])[0] == "json"
            if self._rate_limited("card_pay", pay_json):
                return
            form = self._read_form()
            card_id = form.get("card_id", "")
            card = demo_pay(card_id) if len(card_id) <= 200 else None
            if card is None:
                self._send_json({"error": "unknown card"}, 404)
                return
            card_dict = card.to_dict()
            if not fee_enabled():
                # Lead-gen pivot: no payment step exists. The contact
                # is already open on the card; answer with the card
                # and the savings proof, no invoice or receipt.
                proof = savings_proof_card(card_dict)
                if (parse_qs(parsed.query).get("format") or [""])[0] == "json":
                    self._send_json({"ok": True, "fee_mode": "off",
                                     "demo_payment": False, "card": card_dict,
                                     "proof_card": {"text": proof["text"], "html": proof["html"]}})
                    return
                pay_lang = form.get("lang") or "en"
                if pay_lang not in ("en", "uz", "ru"):
                    pay_lang = "en"
                s = get_strings(pay_lang)
                e = html.escape
                body = (
                    _header(pay_lang)
                    + f"<h2>{e(s.get('card_free_line', 'Free for buyers.'))}</h2>"
                    + render_card_html(card_dict, pay_lang)
                    + f"<h3>{e(s.get('pay_proof_card', 'Your savings proof card'))}</h3>"
                    + proof["html"]
                    + f"<p class='line'>{e(proof['text'].get(pay_lang) or proof['text']['en'])}</p>"
                    + f"<p><a class='back' href='/'>{e(s.get('req_new', 'New request'))}</a> · <a class='back' href='/demo'>{e(s.get('req_guided', 'Guided demo'))}</a></p>"
                )
                self._send(_page("Savdo AI: contact open", body, lang=pay_lang,
                                 path="/card/pay", noindex=True),
                           "text/html; charset=utf-8")
                return
            stats.bump("demo_payments")
            invoice = make_invoice(card_dict)
            receipt = pay_invoice_demo(invoice)
            proof = savings_proof_card(card_dict)
            policy = refund_policy()
            if (parse_qs(parsed.query).get("format") or [""])[0] == "json":
                self._send_json({"ok": True, "demo_payment": True, "card": card_dict,
                                 "invoice": receipt["invoice"], "receipt": receipt,
                                 "proof_card": {"text": proof["text"], "html": proof["html"]}})
                return
            pay_lang = form.get("lang") or "en"
            if pay_lang not in ("en", "uz", "ru"):
                pay_lang = "en"
            s = get_strings(pay_lang)
            e = html.escape
            body = (
                _header(pay_lang)
                + f"<h2>{e(s.get('pay_title', 'Demo payment successful'))}</h2>"
                + f"<p class='paid-note'>{e(s.get('pay_note', 'Click/Payme simulation: no real money moved. In the bot this payment happens inside Telegram, and the contact opens right after.'))}</p>"
                + render_card_html(card_dict, pay_lang)
                + f"<h3>{e(s.get('pay_invoice', 'Demo invoice'))}</h3>"
                + f"<div class='kv'><span>{e(s.get('pay_invoice_id', 'Invoice'))}</span><b>{e(receipt['invoice']['id'])}</b></div>"
                + f"<div class='kv'><span>{e(s.get('pay_receipt', 'Receipt'))}</span><b>{e(receipt['id'])}</b></div>"
                + f"<div class='kv'><span>{e(s.get('pay_fee', 'Commission paid (demo)'))}</span><b>{e(fmt_uzs(receipt['invoice']['total_due_uzs']))}</b></div>"
                + f"<p class='line'>{e(receipt['note'].get(pay_lang) or receipt['note']['en'])}</p>"
                + f"<h3>{e(s.get('pay_proof_card', 'Your savings proof card'))}</h3>"
                + proof["html"]
                + f"<p class='line'>{e(proof['text'].get(pay_lang) or proof['text']['en'])}</p>"
                + f"<h3>{e(s.get('pay_refund', 'Refund policy'))}</h3>"
                + f"<p class='line'>{e(policy.get(pay_lang) or policy['en'])}</p>"
                + f"<p><a class='back' href='/'>{e(s.get('req_new', 'New request'))}</a> · <a class='back' href='/demo'>{e(s.get('req_guided', 'Guided demo'))}</a></p>"
            )
            self._send(_page("Savdo AI: contact revealed", body, lang=pay_lang,
                             path="/card/pay", noindex=True),
                       "text/html; charset=utf-8")
            return
        if parsed.path == "/watch/simulate":
            sim_json = (parse_qs(parsed.query).get("format") or [""])[0] == "json"
            if self._rate_limited("watch_simulate", sim_json):
                return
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
        if parsed.path in ("/waitlist", "/api/waitlist"):
            want_json = parsed.path == "/api/waitlist" or (
                parse_qs(parsed.query).get("format") or [""])[0] == "json"
            if self._rate_limited("waitlist", want_json):
                return
            raw = getattr(self, "_raw_body", b"")
            parsed_body, state = self._json_body()
            if state == "bad":
                self._send_json({"ok": False, "error": "invalid JSON"}, 400)
                return
            if state == "json":
                form = {k: str(v) for k, v in parsed_body.items() if v is not None}
            else:
                form = {k: v[0] for k, v in parse_qs(raw.decode("utf-8", "replace")).items()}
            category = (form.get("category") or "").strip().lower()
            details = None
            want = form.get("want", "")
            if category == "realestate":
                must = [k for k in ("elevator", "renovation", "docs", "mortgage")
                        if str(form.get(f"re_must_{k}", "")).strip() in ("1", "on", "true")]
                details = {
                    "city": form.get("re_city", ""),
                    "district": form.get("re_district", ""),
                    "rooms": form.get("re_rooms", ""),
                    "area_m2_min": form.get("re_area", ""),
                    "floor": form.get("re_floor", ""),
                    "building": form.get("re_building", ""),
                    "budget_usd": form.get("re_budget", ""),
                    "must_haves": must,
                    "notes": form.get("re_notes", ""),
                }
                if not want:
                    bits = [details["rooms"] and f"{details['rooms']} rooms",
                            details["city"], details["district"],
                            details["budget_usd"] and f"${details['budget_usd']}"]
                    want = "Apartment purchase: " + ", ".join(
                        str(b) for b in bits if b)
            try:
                result = stats.add_waitlist_entry(
                    form.get("contact", ""), form.get("name", ""),
                    want, category, details=details)
            except ValueError as exc:
                if want_json:
                    self._send_json({"ok": False, "error": _safe_message(str(exc))}, 400)
                    return
                loc = ("/realestate?joined=invalid" if category == "realestate"
                       else "/?joined=invalid#waitlist")
                self._redirect(303, loc)
                return
            if result["added"]:
                stats.bump("coins_issued", 50)
            if want_json:
                from engine.referral import make_invite_code

                confirmation = {
                    "uz": "Ro'yxatdasiz! Savdo ishga tushganda birinchi bo'lib xabar beramiz. Do'stingizni taklif qiling: u birinchi qidiruvni qilsa +50 Savdo Coin olasiz.",
                    "ru": "Вы в списке! Сообщим первыми при запуске. Пригласите друга: +50 Savdo Coin за его первый поиск.",
                    "en": "You are on the list! We will message you first at launch. Invite a friend: +50 Savdo Coins when they run their first search.",
                }
                self._send_json({**result, "waitlist_total": result["stored"],
                                 "confirmation": confirmation,
                                 "invite_code": make_invite_code(form.get("contact", "")) if result["added"] else None,
                                 "coins_awarded": 50 if result["added"] else 0})
                return
            loc = (f"/realestate?joined={'1' if result['added'] else '0'}"
                   if category == "realestate"
                   else f"/?joined={'1' if result['added'] else '0'}#waitlist")
            self._redirect(303, loc)
            return
        if parsed.path == "/feedback":
            fb_json = (parse_qs(parsed.query).get("format") or [""])[0] == "json"
            if self._rate_limited("feedback", fb_json):
                return
            form = self._read_form()
            try:
                total = stats.add_feedback(form.get("rating", ""), form.get("worked", ""), form.get("confused", ""))
            except ValueError as exc:
                self._send_json({"error": _safe_message(str(exc))}, 400)
                return
            stats.bump("coins_issued", 20)
            if (parse_qs(parsed.query).get("format") or [""])[0] == "json":
                self._send_json({"ok": True, "feedback_total": total})
                return
            fb_lang = form.get("lang", "en")
            if fb_lang not in ("en", "uz", "ru"):
                fb_lang = "en"
            self._send(pages.render_feedback(_page, _header, done=True,
                                             lang=fb_lang),
                       "text/html; charset=utf-8")
            return
        if parsed.path == "/mcp":
            from mcp_server import handle_request

            if self._rate_limited("mcp"):
                return
            try:
                raw = getattr(self, "_raw_body", b"")
                req = json.loads(raw.decode("utf-8") or "{}")
            except (ValueError, UnicodeDecodeError):
                self._send_json({"jsonrpc": "2.0", "id": None,
                                 "error": {"code": -32700, "message": "Parse error"}}, 400)
                return
            if not isinstance(req, dict):
                self._send_json({"jsonrpc": "2.0", "id": None,
                                 "error": {"code": -32600, "message": "Invalid Request"}}, 400)
                return
            resp = handle_request(req)
            if resp is None:  # notification: no response body
                self.send_response(202)
                self.send_header("Content-Length", "0")
                self._security_headers()
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                return
            self._send_json(resp)
            return
        self._send_json({"error": "not found"}, 404)


def make_server(port: int, search_fn=None) -> ThreadingHTTPServer:
    handler = type("BoundHandler", (Handler,), {"search_fn": staticmethod(search_fn) if search_fn else None})
    server = ThreadingHTTPServer(("0.0.0.0", port), handler)
    server.daemon_threads = True  # stuck clients never block shutdown
    return server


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
    # Warm the demo queries in the background (SAVDO_WARM=0 disables).
    # Wrapped so a warming failure can never stop the site from booting.
    if os.environ.get("SAVDO_WARM", "1").strip() != "0":
        try:
            threading.Thread(target=_warm_quietly, daemon=True,
                             name="savdo-warm").start()
        except Exception as exc:
            print(f"[warm] could not start warming thread: {type(exc).__name__}: {exc}")
    # Read-only channel monitoring daemon (SAVDO_WATCHER=0 disables).
    # It never messages sellers; status shows on /watch.
    if os.environ.get("SAVDO_WATCHER", "1").strip() != "0":
        try:
            from search.watcher import start_watcher_daemon

            start_watcher_daemon(60)
        except Exception as exc:
            print(f"[watcher] could not start daemon: {type(exc).__name__}: {exc}")
    return server


if __name__ == "__main__":
    server = start_web_thread()
    if server is None:
        raise SystemExit("Set PORT to run the web server, e.g. PORT=8080 python3 web.py")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        server.shutdown()
