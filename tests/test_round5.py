"""Round 5: site completeness, error states, numbers lock.

Covers the branded 404 (real status), meta/OG/Twitter/favicon on the
main pages, gzip transport, honest empty/source-down states, the
agent failure path in the console JS, accessibility markers, and the
site-visible numbers against their source data.
"""

import gzip
import http.client
import json
import os
import re
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pages
import ui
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
    return resp.status, dict(resp.getheaders()), body


def test_404_status_and_branding():
    status, headers, body = _get("/nonexistent-page-xyz")
    text = body.decode("utf-8")
    assert status == 404
    assert "Page not found" in text
    assert "href='/proof'" in text and "href='/demo'" in text
    assert "noindex" in text
    assert "notfound" in text


def test_api_unknown_is_json_404():
    status, headers, body = _get("/api/nope")
    assert status == 404
    assert json.loads(body)["error"] == "not found"


def test_trailing_slash_redirects_to_known_page():
    status, headers, _ = _get("/proof/")
    assert status == 302
    assert headers.get("Location") == "/proof"


def test_meta_og_twitter_favicon_on_main_pages():
    renders = {
        "/": web.render_home_html("en"),
        "/proof": pages.render_proof(web._page, web._header, "en"),
        "/demo": pages.render_demo_deck(
            web._page, web._header, web.render_card_html, {"results": []}),
        "/realestate": web.render_realestate_html("en"),
        "/watch": pages.render_watch(web._page, web._header),
    }
    _, _, seller = _get("/seller")
    renders["/seller"] = seller.decode("utf-8")
    for path, html_text in renders.items():
        for needle in ("name='description'", "property='og:title'",
                       "property='og:description'", "property='og:image'",
                       "name='twitter:card'", "rel='icon'",
                       "href='/favicon.svg'", "rel='canonical'"):
            assert needle in html_text, (path, needle)
        assert f"content='https://savdo-ai-production.up.railway.app{path}'" \
            in html_text or f"href='https://savdo-ai-production.up.railway.app{path}'" \
            in html_text, path
        m = re.search(r"name='description' content='([^']+)'", html_text)
        assert m and len(m.group(1)) > 40, path


def test_favicon_og_robots_sitemap_routes():
    status, headers, body = _get("/favicon.svg")
    assert status == 200 and "image/svg+xml" in headers.get("Content-Type", "")
    assert b"<svg" in body
    status, headers, body = _get("/favicon.ico")
    assert status == 200 and b"<svg" in body
    status, headers, body = _get("/og.png")
    assert status == 200 and body[:8] == b"\x89PNG\r\n\x1a\n"
    status, _, body = _get("/icon-180.png")
    assert status == 200 and body[:8] == b"\x89PNG\r\n\x1a\n"
    status, _, body = _get("/robots.txt")
    assert status == 200 and b"Sitemap:" in body
    status, _, body = _get("/sitemap.xml")
    assert status == 200 and b"/proof" in body and b"/realestate" in body


def test_gzip_only_when_accepted():
    status, headers, body = _get("/", {"Accept-Encoding": "gzip"})
    assert status == 200
    assert headers.get("Content-Encoding") == "gzip"
    assert b"Savdo" in gzip.decompress(body)
    status, headers, body = _get("/")
    assert status == 200
    assert "Content-Encoding" not in headers
    assert b"Savdo" in body


def test_missing_q_html_error_for_browsers_json_for_api():
    status, _, body = _get("/search")
    text = body.decode("utf-8")
    assert status == 400
    assert "error-box" in text and "role='alert'" in text
    status, _, body = _get("/api/search")
    assert status == 400
    assert json.loads(body)["error"] == "missing q"
    status, _, body = _get("/request")
    assert status == 400 and b"error-box" in body


def test_empty_results_and_source_down_render_honestly():
    payload = web.search_payload("zzzqqq nonsense", "500",
                                 search_fn=_empty_search)
    assert payload["results"] == []
    assert payload["sources"] == {"OLX": 0, "Birbir": 0, "Telegram": 0}
    out = web.render_results_html(payload, "en")
    assert "No listings found." in out
    assert "OLX: 0" in out  # source-down counts are shown, not hidden
    status, _, body = _get("/search?q=zzzqqq&budget=500")
    assert status == 200 and b"No listings found." in body


def test_agent_failure_path_in_console_js():
    js = ui.JS
    assert "failRun" in js
    assert "js_agent_retry" in js and "js_agent_lost" in js
    assert "pollFails>=20" in js  # bounded polling, no infinite spinner
    assert "role','alert'" in js or 'role","alert"' in js or "setAttribute('role','alert')" in js
    assert "nothing was sent to any seller" in js.lower()
    assert ".tstep.err" in ui.CSS and ".terr" in ui.CSS


def test_a11y_markers_and_tap_targets():
    home = web.render_home_html("en")
    for needle in ("skip-link", "id='main'", "role='log'",
                   "aria-pressed='true'", "role='tab'", "aria-selected='true'",
                   "aria-controls='fields-car fields-phone fields-rent'",
                   "aria-describedby='waitlist-msg'", "aria-live='polite'"):
        assert needle in home, needle
    payload = web.search_payload("iPhone 15 Pro Max", "500",
                                 search_fn=_empty_search)
    out = web.render_results_html(payload, "en")
    assert "aria-modal='true'" in out
    assert "role='region'" in out
    css = ui.CSS
    assert ":focus-visible{outline:3px solid var(--red-dark)" in css
    for sel in (".langs a{", ".cur-toggle button{", ".fin-btns button{",
                ".goal-btns button{"):
        seg = css.split(sel, 1)[1].split("}", 1)[0]
        assert "min-height:44px" in seg, sel
    assert ".rcard .fav{" in css and "width:44px;height:44px" in css


def test_lang_attribute_matches_page_language():
    _, _, body = _get("/seller?lang=uz")
    assert "lang='uz'" in body.decode("utf-8")
    _, _, body = _get("/watch?lang=ru")
    assert "lang='ru'" in body.decode("utf-8")
    status, _, body = _get("/nope?lang=ru")
    assert status == 404
    text = body.decode("utf-8")
    assert "lang='ru'" in text and "Страница не найдена" in text


def _lum(hexc):
    hexc = hexc.lstrip("#")
    r, g, b = [int(hexc[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def _ratio(a, b):
    la, lb = _lum(a), _lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def test_contrast_of_key_text_pairs():
    # normal text pairs must clear WCAG AA 4.5:1
    for fg, bg in (("#57544e", "#ffffff"),   # muted on white
                   ("#7c5200", "#fdf0d8"),   # amber badge text
                   ("#b91c1c", "#fbfaf7"),   # kicker / links
                   ("#ffffff", "#e03124"),   # primary buttons
                   ("#ffffff", "#c92a1e"),   # chat bubbles / step dots
                   ("#b9b2a6", "#171512")):  # console secondary text
        assert _ratio(fg, bg) >= 4.5, (fg, bg, _ratio(fg, bg))
    # large display text pairs must clear 3:1
    for fg, bg in (("#ffffff", "#d9531e"),   # agent-go gradient end
                   ("#e05a1e", "#fbfaf7")):  # h1 accent gradient end
        assert _ratio(fg, bg) >= 3.0, (fg, bg, _ratio(fg, bg))


def test_site_visible_numbers_match_sources():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "data", "pipeline100.json"),
              encoding="utf-8") as f:
        totals = json.load(f)["totals"]
    with open(os.path.join(root, "proof.json"), encoding="utf-8") as f:
        tests_total = json.load(f)["tests_total"]
    home = web.render_home_html("en")
    assert f"{tests_total} tests passing" in home
    assert pages._fmt_usd0(totals["total_savings_usd"]) in home
    assert f"{totals['deals']}/{totals['analyzed']}" in home
    assert "simulated savings across these cases" in home
    proof = pages.render_proof(web._page, web._header, "en")
    assert f"<b>{totals['analyzed']}</b>" in proof
    assert f"<b>{totals['deals']}</b>" in proof
    assert pages._fmt_usd0(totals["total_savings_usd"]) in proof
    assert "simulated savings" in proof
    # pricing worked example: 125 -> 112 mln, save 13, fee 1.3, keep 11.7
    for needle in ("125 000 000", "112 000 000", "13 000 000",
                   "1 300 000", "11 700 000"):
        assert needle in home, needle


def test_demo_page_video_facts():
    out = pages.render_demo_deck(
        web._page, web._header, web.render_card_html, {"results": []})
    assert "72 seconds" in out
    assert "1280x720" in out
    assert "aria-label='Savdo AI demo video, 72 seconds'" in out
    assert "$41,431 simulated savings" in out
