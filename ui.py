"""Savdo AI design system: bright, friendly light theme.

White and light-gray surfaces, dark text, Savdo red accent.
Everything is inline (no external assets) so pages stay fast and
work offline. web.py imports CSS/JS and the component helpers here.
"""

from __future__ import annotations

import html
import re as _re


def _min_css(css: str) -> str:
    """Conservative CSS minify: drop comments, collapse whitespace.

    Only whitespace runs collapse to one space and spaces next to
    braces/semicolons/commas drop, so calc() spacing and descendant
    selectors survive. Saves raw bytes on every page; gzip does the
    rest in transport.
    """
    css = _re.sub(r"/\*.*?\*/", "", css, flags=_re.S)
    css = _re.sub(r"\s+", " ", css)
    css = _re.sub(r"\s*([{};,])\s*", r"\1", css)
    css = _re.sub(r":\s+", ":", css)
    return css.strip()


CSS = """
:root{
  --bg:#f7f7f5; --bg2:#ffffff; --surface:#ffffff; --surface2:#f4f4f1;
  --surface3:#eceae5; --border:#e2dfd8; --border-soft:#ebe8e2;
  --text:#1b1b19; --muted:#57544e; --faint:#8a867e;
  --red:#e03124; --red-dark:#b91c1c; --red-soft:#fdecea; --red-tint:#ffe9e6;
  --green:#0e7c4f; --green-dark:#0a5c3b; --green-soft:#e2f4ea;
  --amber:#7c5200; --amber-soft:#fdf0d8;
  --radius:18px; --radius-s:12px;
  --shadow:0 14px 36px rgba(27,27,25,.10);
  --shadow-s:0 3px 12px rgba(27,27,25,.07);
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Inter,Roboto,'Helvetica Neue',Arial,sans-serif;margin:0;background:linear-gradient(180deg,#fff 0,var(--bg) 340px);color:var(--text);-webkit-font-smoothing:antialiased;line-height:1.55;font-size:16px}
a{color:var(--red-dark)}
:focus-visible{outline:3px solid var(--red-dark);outline-offset:2px;border-radius:8px}
.skip-link{position:absolute;left:-9999px;top:0;z-index:200;background:var(--text);color:#fff;padding:12px 18px;border-radius:0 0 12px 0;font-weight:750;text-decoration:none;min-height:44px}
.skip-link:focus{left:0}
.wrap{max-width:1120px;margin:0 auto;padding:0 20px 80px}
.wrap-narrow{max-width:920px}
/* ---------- nav ---------- */
nav.top{position:sticky;top:0;z-index:60;background:rgba(255,255,255,.92);backdrop-filter:blur(12px);-webkit-backdrop-filter:blur(12px);border-bottom:1px solid var(--border-soft)}
.nav-in{max-width:1120px;margin:0 auto;padding:11px 20px;display:flex;align-items:center;gap:20px}
.logo{display:flex;align-items:center;gap:10px;white-space:nowrap;flex:0 0 auto;text-decoration:none;color:var(--text);font-weight:800;font-size:20px;letter-spacing:-.3px;min-height:44px}
.logo svg{display:block}
.logo .ai{color:var(--red)}
.nav-links{display:flex;gap:2px;margin-left:10px;min-width:0;flex-shrink:1;background:var(--surface2);border:1px solid var(--border);border-radius:999px;padding:4px}
.nav-links a{color:var(--muted);text-decoration:none;font-weight:650;font-size:14.5px;padding:8px 15px;border-radius:999px;white-space:nowrap;display:inline-flex;align-items:center;min-height:44px}
.nav-links a:hover{color:var(--text);background:#fff}
.nav-links a.on{background:var(--text);color:#fff}
.nav-right{margin-left:auto;display:flex;align-items:center;gap:10px;flex-shrink:0}
.langs{display:flex;gap:2px;background:var(--surface2);border:1px solid var(--border);border-radius:999px;padding:3px}
.langs a{color:var(--muted);text-decoration:none;font-size:12.5px;font-weight:700;padding:8px 12px;border-radius:999px;display:inline-flex;align-items:center;min-height:44px}
.langs a.on{background:var(--red);color:#fff}
.cur-toggle{display:flex;gap:2px;background:var(--surface2);border:1px solid var(--border);border-radius:999px;padding:3px}
.cur-toggle button{background:none;border:0;color:var(--muted);font-size:12.5px;font-weight:700;padding:8px 12px;border-radius:999px;cursor:pointer;font-family:inherit;min-height:44px}
.cur-toggle button.on{background:var(--text);color:#fff}
.cta{background:var(--red);color:#fff!important;text-decoration:none;font-weight:700;font-size:15px;padding:11px 20px;border-radius:999px;box-shadow:0 6px 16px rgba(224,49,36,.28);white-space:nowrap;display:inline-flex;align-items:center;min-height:44px}
.cta:hover{background:#c92a1e}
/* ---------- hero ---------- */
.hero{padding:44px 0 4px;text-align:center}
.hero-art{display:flex;justify-content:center;margin:6px auto 2px}
.hero-art svg{max-width:520px;width:100%;height:auto}
.eyebrow{display:inline-flex;align-items:center;gap:8px;background:#fff;border:1px solid var(--border);border-radius:999px;padding:6px 14px;font-size:12.5px;font-weight:700;color:var(--muted);letter-spacing:.4px;text-transform:uppercase}
.eyebrow .dot{width:7px;height:7px;border-radius:50%;background:var(--green);box-shadow:0 0 0 3px var(--green-soft)}
h1{font-size:clamp(34px,5.6vw,54px);line-height:1.08;margin:16px auto 12px;letter-spacing:-1.2px;font-weight:850;max-width:800px}
h1 .accent{color:var(--red)}
.promise{color:var(--muted);font-size:clamp(16px,2.2vw,19px);line-height:1.55;max-width:680px;margin:0 auto 8px}
.hero-sub{color:var(--muted);font-size:15px;margin:0 auto}
.trust-strip{display:flex;gap:8px 18px;flex-wrap:wrap;justify-content:center;margin:16px auto 0;font-size:14px;font-weight:650;color:var(--text)}
.trust-strip span{display:inline-flex;align-items:center;gap:7px}
.trust-strip svg{flex:0 0 auto}
.pagehead{padding:30px 0 4px}
.pagehead h1{font-size:clamp(28px,4.4vw,40px);margin:10px 0 8px;text-align:left}
.pagehead .promise{text-align:left;margin:0}
/* ---------- console / forms ---------- */
.console{background:#fff;border:1px solid var(--border);border-radius:22px;padding:22px;margin:22px auto 0;max-width:920px;box-shadow:var(--shadow);text-align:left}
.tabs{display:flex;gap:8px;flex-wrap:wrap;margin:0 0 16px}
.tab{background:var(--surface2);border:1.5px solid var(--border);border-radius:999px;padding:11px 22px;font-size:15.5px;font-weight:700;cursor:pointer;color:var(--muted);font-family:inherit;min-height:46px}
.tab:hover{color:var(--text);border-color:#cfcbc2}
.tab.on{background:var(--red);border-color:var(--red);color:#fff;box-shadow:0 6px 16px rgba(224,49,36,.25)}
.fgrid{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}
.fgrid label{font-size:13px;font-weight:650;color:var(--muted);display:flex;flex-direction:column;gap:6px}
.fgrid input,.fgrid select{font-size:16px;padding:12px 13px;border:1.5px solid var(--border);border-radius:12px;width:100%;background:#fff;color:var(--text);font-family:inherit;min-height:48px}
.fgrid input:focus,.fgrid select:focus{border-color:var(--red);outline:2px solid var(--red-dark);outline-offset:1px;box-shadow:0 0 0 3px var(--red-soft)}
.go{background:var(--red);color:#fff;border:0;border-radius:13px;padding:16px 26px;font-size:17px;font-weight:800;cursor:pointer;width:100%;margin-top:16px;font-family:inherit;box-shadow:0 8px 20px rgba(224,49,36,.28);min-height:54px}
.go:hover{background:#c92a1e}
.go[disabled]{background:var(--surface3);color:var(--muted);cursor:wait;box-shadow:none}
.filters-toggle{display:none;width:100%;background:#fff;border:1.5px solid var(--border);color:var(--text);border-radius:12px;padding:13px;font-weight:750;font-size:15px;cursor:pointer;font-family:inherit;margin-bottom:12px;min-height:48px;align-items:center;justify-content:center;gap:9px}
.fbadge{background:var(--red);color:#fff;border-radius:999px;min-width:24px;height:24px;display:inline-flex;align-items:center;justify-content:center;font-size:13px;font-weight:800;padding:0 7px}
.fbadge[hidden]{display:none}
.quickrow{display:flex;gap:10px;margin-top:16px;flex-wrap:wrap}
.quickrow .grow{flex:1 1 240px}
.quickrow label{font-size:13px;font-weight:650;color:var(--muted);display:flex;flex-direction:column;gap:6px}
.quickrow input{font-size:16px;padding:12px 13px;border:1.5px solid var(--border);border-radius:12px;background:#fff;color:var(--text);font-family:inherit;min-height:48px;width:100%}
.quickrow input:focus{border-color:var(--red);outline:2px solid var(--red-dark);outline-offset:1px;box-shadow:0 0 0 3px var(--red-soft)}
.quickrow button{align-self:flex-end;background:var(--red);color:#fff;border:0;border-radius:12px;padding:13px 26px;font-size:16px;font-weight:800;cursor:pointer;font-family:inherit;min-height:48px;box-shadow:0 6px 16px rgba(224,49,36,.25)}
.quickrow button[disabled]{opacity:.6;cursor:wait}
.console-note{color:var(--muted);font-size:13.5px;margin:12px 2px 0;text-align:center}
.chips{margin:16px auto 0;display:flex;gap:8px;flex-wrap:wrap;align-items:center;justify-content:center;max-width:920px}
.chips .lbl{font-size:13.5px;color:var(--muted);font-weight:600}
.chip{background:#fff;border:1.5px solid var(--border);border-radius:999px;padding:10px 17px;font-size:14px;cursor:pointer;color:var(--text);font-family:inherit;font-weight:650;min-height:44px;display:inline-flex;align-items:center;justify-content:center}
.chip:hover{border-color:var(--red);color:var(--red-dark)}
.chip.hist{border-style:dashed;color:var(--muted)}
/* ---------- stats strip ---------- */
.stats{display:flex;gap:12px;flex-wrap:wrap;justify-content:center;margin:24px auto 0;max-width:920px}
.stat{background:#fff;border:1px solid var(--border-soft);border-radius:16px;padding:15px 20px;min-width:150px;flex:1 1 150px;text-align:center;box-shadow:var(--shadow-s)}
.stat b{display:block;font-size:29px;font-weight:850;letter-spacing:-.5px}
.stat span{color:var(--muted);font-size:13.5px}
/* ---------- sections ---------- */
section.block{margin-top:58px}
h2{font-size:clamp(24px,3.4vw,32px);letter-spacing:-.6px;margin:0 0 8px;font-weight:800}
.sec-sub{color:var(--muted);margin:0 0 22px;font-size:15.5px;max-width:720px}
/* ---------- steps (playful pastel) ---------- */
.steps{display:grid;grid-template-columns:repeat(5,1fr);gap:14px;position:relative}
.step{border:1px solid var(--border-soft);border-radius:22px;padding:22px 18px;position:relative;box-shadow:var(--shadow-s)}
.step.p1{background:#fff3ec}.step.p2{background:#eef6ff}.step.p3{background:#eefaf1}.step.p4{background:#fdf6e3}.step.p5{background:#f6efff}
.step .ic{width:50px;height:50px;border-radius:16px;background:#fff;display:flex;align-items:center;justify-content:center;margin-bottom:12px;box-shadow:var(--shadow-s)}
.step .num{position:absolute;top:14px;right:14px;width:28px;height:28px;border-radius:50%;background:var(--text);color:#fff;font-size:13.5px;font-weight:800;display:flex;align-items:center;justify-content:center}
.step h3{margin:0 0 6px;font-size:17px}
.step p{margin:0;color:#3d3a34;font-size:14px;line-height:1.55}
.step .ex{display:block;margin-top:12px;background:rgba(255,255,255,.75);border:1px solid var(--border-soft);border-radius:12px;padding:9px 11px;font-size:12.5px;color:var(--text)}
/* ---------- coins ---------- */
.coins-card{background:linear-gradient(135deg,#fff8e6,#fff3ec);border:1px solid #f0dfba;border-radius:22px;padding:24px;box-shadow:var(--shadow-s)}
.coins-top{display:flex;gap:16px;align-items:center;flex-wrap:wrap}
.coin-badge{width:58px;height:58px;border-radius:50%;background:radial-gradient(circle at 35% 30%,#ffe9a8,#f5b301);display:flex;align-items:center;justify-content:center;font-weight:900;color:#7a5200;font-size:20px;box-shadow:0 6px 16px rgba(245,179,1,.35);flex:0 0 auto}
.coins-balance{font-size:32px;font-weight:850;letter-spacing:-.5px;line-height:1}
.coins-level{display:inline-block;background:var(--text);color:#fff;border-radius:999px;padding:5px 13px;font-size:13px;font-weight:750;margin-top:6px}
.coins-progress{height:10px;background:#f3e5c3;border-radius:99px;overflow:hidden;margin:14px 0 6px}
.coins-progress i{display:block;height:100%;background:linear-gradient(90deg,#f5b301,#e03124);border-radius:99px;transition:width .5s ease}
.coins-earn{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-top:16px}
.coins-earn .ce{background:#fff;border:1px solid var(--border-soft);border-radius:14px;padding:12px;text-align:center}
.coins-earn b{display:block;color:#7c5200;font-size:16px}
.coins-earn span{font-size:12.5px;color:var(--muted)}
/* ---------- budget gap ---------- */
.gap{background:linear-gradient(135deg,#fff7ed,#fdf2f8);border:1.5px solid #f3d9c8;border-radius:22px;padding:24px;margin:18px 0;box-shadow:var(--shadow-s)}
.gap h2{font-size:23px}
.gap-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:14px 0}
.gap-grid .cell{background:#fff;border:1px solid var(--border-soft);border-radius:16px;padding:16px;text-align:center}
.gap-grid b{display:block;font-size:25px;font-weight:850}
.gap-grid .miss b{color:var(--red-dark)}
.gap-grid span{color:var(--muted);font-size:13px}
.gap-cols{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin-top:14px}
.gap-col{background:#fff;border:1px solid var(--border-soft);border-radius:18px;padding:18px}
.gap-col h3{margin:0 0 8px;font-size:16.5px}
.gap-col p{margin:6px 0;font-size:14px;color:var(--muted)}
.gap-alt{display:flex;justify-content:space-between;gap:10px;padding:9px 0;border-bottom:1px dashed var(--border-soft);font-size:14px}
.gap-alt:last-child{border-bottom:0}
.gap-alt b{white-space:nowrap}
.fin-btns{display:flex;gap:6px;margin:10px 0}
.fin-btns button{flex:1;background:var(--surface2);border:1.5px solid var(--border);border-radius:999px;padding:9px;font-weight:750;font-size:13.5px;cursor:pointer;font-family:inherit;min-height:44px}
.fin-btns button.on{background:var(--text);color:#fff;border-color:var(--text)}
.fin-out{font-size:24px;font-weight:850}
.goalbar{height:12px;background:var(--surface3);border-radius:99px;overflow:hidden;margin:10px 0}
.goalbar i{display:block;height:100%;background:linear-gradient(90deg,#34c759,#0e7c4f);border-radius:99px;transition:width .4s ease}
.goal-btns{display:flex;gap:6px;flex-wrap:wrap}
.goal-btns button{background:#fff;border:1.5px solid var(--border);border-radius:999px;padding:9px 14px;font-weight:750;font-size:13.5px;cursor:pointer;font-family:inherit;min-height:44px}
.goal-btns button:hover{border-color:var(--green)}
/* ---------- proof ---------- */
.proof-grid{display:grid;grid-template-columns:repeat(2,1fr);gap:16px;margin-top:16px}
.proof-card{background:#fff;border:1px solid var(--border-soft);border-radius:20px;padding:20px;box-shadow:var(--shadow-s)}
.proof-card h3{margin:0 0 6px;font-size:17px;line-height:1.3}
.proof-kind{display:inline-block;background:var(--red-soft);color:var(--red-dark);border-radius:999px;padding:4px 12px;font-size:12px;font-weight:800;letter-spacing:.4px;text-transform:uppercase;margin-bottom:10px}
.proof-nums{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:12px 0;align-items:stretch}
.proof-nums .cell{background:var(--surface2);border-radius:13px;padding:11px;text-align:center;display:flex;flex-direction:column;justify-content:center}
.proof-nums b{display:block;font-size:17px;font-weight:850}
.proof-nums .saved b{color:var(--green-dark)}
.proof-nums span{font-size:11.5px;color:var(--muted)}
.proof-card details{margin-top:10px}
.proof-card summary{cursor:pointer;font-weight:700;color:var(--red-dark);min-height:44px;line-height:44px}
/* ---------- cards ---------- */
.card{background:#fff;border:1px solid var(--border-soft);border-radius:var(--radius);padding:22px;margin:14px 0;box-shadow:var(--shadow-s)}
.card h3{margin:0 0 8px;font-size:19px;line-height:1.3}
.line{margin:6px 0;font-size:15.5px;color:var(--text)}
.meta{color:var(--muted);font-size:14.5px;margin:14px 2px}
.reason{font-weight:650;color:var(--text)}
.save-line{color:var(--green-dark);font-weight:750}
code{background:var(--surface2);border:1px solid var(--border-soft);padding:1px 6px;border-radius:6px;font-size:.92em;color:var(--text)}
.back{display:inline-block;margin:8px 0;font-size:15px;color:var(--red-dark);font-weight:650;text-decoration:none;min-height:44px;line-height:44px}
.back:hover{text-decoration:underline}
/* ---------- results ---------- */
.toolbar{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin:18px 0 6px}
.toolbar .spacer{flex:1}
.sortsel{background:#fff;color:var(--text);border:1.5px solid var(--border);border-radius:11px;padding:10px 12px;font-size:14.5px;font-weight:600;font-family:inherit;min-height:44px}
.fchips{display:flex;gap:8px;flex-wrap:wrap}
.fchip{background:#fff;border:1.5px solid var(--border);border-radius:999px;padding:10px 16px;font-size:14px;font-weight:650;color:var(--muted);cursor:pointer;font-family:inherit;min-height:44px}
.fchip.on{background:var(--text);color:#fff;border-color:var(--text)}
.results{display:grid;grid-template-columns:repeat(2,1fr);gap:16px;margin-top:14px}
.rcard{position:relative;background:#fff;border:1px solid var(--border-soft);border-radius:20px;overflow:hidden;box-shadow:var(--shadow-s);display:flex;flex-direction:column}
.rcard:hover{box-shadow:var(--shadow)}
.rcard .art{height:150px;position:relative;background:linear-gradient(135deg,#fdf3f2,#f3efe9)}
.rcard .art svg{position:absolute;inset:0;margin:auto}
.rcard .rank{position:absolute;top:12px;left:12px;background:#fff;color:var(--text);font-size:12.5px;font-weight:800;border-radius:999px;padding:6px 12px;box-shadow:var(--shadow-s)}
.rcard .fav{position:absolute;top:10px;right:10px;width:44px;height:44px;border-radius:50%;background:#fff;border:1px solid var(--border);cursor:pointer;display:flex;align-items:center;justify-content:center;box-shadow:var(--shadow-s)}
.rcard .fav svg path{fill:none;stroke:#57544e;stroke-width:1.8}
.rcard .fav.on svg path{fill:var(--red);stroke:var(--red)}
.rcard .body{padding:18px;display:flex;flex-direction:column;gap:8px;flex:1}
.rcard h3{margin:0;font-size:18px;line-height:1.3;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.pricerow{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap}
.price{font-size:30px;font-weight:850;letter-spacing:-.6px}
.uzs{color:var(--muted);font-size:14px}
.badge{display:inline-block;padding:5px 12px;border-radius:999px;font-size:12.5px;font-weight:800}
.badge.in{background:var(--green-soft);color:var(--green-dark)}
.badge.over{background:var(--amber-soft);color:var(--amber)}
.notes{display:flex;gap:6px;flex-wrap:wrap}
.note{display:inline-block;padding:5px 11px;border-radius:999px;font-size:13px;background:var(--surface2);color:var(--text);font-weight:600}
.note.bad{background:var(--red-soft);color:var(--red-dark)}
.note.warn{background:var(--amber-soft);color:var(--amber)}
.note.good{background:var(--green-soft);color:var(--green-dark)}
.specgrid{display:grid;grid-template-columns:1fr 1fr;gap:8px 14px;background:var(--surface2);border:1px solid var(--border-soft);border-radius:13px;padding:12px 14px}
.specgrid div{font-size:13px;color:var(--muted)}
.specgrid b{display:block;color:var(--text);font-size:14.5px;font-weight:700}
.actions{margin-top:auto;padding-top:10px;display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.actions a,.actions button{display:inline-flex;align-items:center;justify-content:center;gap:6px;padding:12px 17px;border-radius:12px;font-size:14.5px;font-weight:750;text-decoration:none;min-height:46px;font-family:inherit;cursor:pointer}
.haggle{background:var(--red);color:#fff!important;border:0;flex:1 1 150px;box-shadow:0 6px 16px rgba(224,49,36,.25)}
.haggle:hover{background:#c92a1e}
.buy{background:#fff;color:var(--text)!important;border:1.5px solid var(--border);flex:1 1 150px;display:inline-flex;align-items:center;justify-content:center;min-height:44px}
.buy:hover{border-color:var(--text)}
.share{background:#fff;color:var(--muted)!important;border:1.5px solid var(--border);padding:10px 14px!important;font-size:13.5px!important;min-height:44px!important}
.share:hover{color:var(--text)!important;border-color:#cfcbc2}
.cmp{display:inline-flex;align-items:center;gap:7px;font-size:14px;color:var(--muted);font-weight:650;cursor:pointer;padding:8px 4px;min-height:44px}
.cmp input{width:19px;height:19px;accent-color:var(--red)}
.empty,.error-box{background:#fff;border:1.5px dashed var(--border);border-radius:var(--radius);padding:28px;margin:14px 0;color:var(--muted);text-align:center;font-size:15.5px}
.error-box{border-color:var(--red)}
.notfound{text-align:center;padding:48px 20px 8px}
.notfound .code{font-size:clamp(72px,14vw,130px);font-weight:900;letter-spacing:-4px;line-height:1;background:linear-gradient(92deg,#c92a1e,#e05a1e);-webkit-background-clip:text;background-clip:text;color:transparent}
.notfound h1{font-size:clamp(26px,4vw,38px);margin:10px auto 8px}
.notfound p{color:var(--muted);max-width:520px;margin:0 auto 20px}
.notfound .nf-links{display:flex;gap:10px;flex-wrap:wrap;justify-content:center}
.notfound .nf-links a{display:inline-flex;align-items:center;min-height:48px;padding:12px 22px;border-radius:999px;font-weight:750;text-decoration:none}
.notfound .nf-home{background:var(--red);color:#fff}
.notfound .nf-alt{background:#fff;color:var(--text);border:1.5px solid var(--border)}
.skel{display:none;grid-template-columns:repeat(2,1fr);gap:16px;margin-top:14px}
.skel.on{display:grid}
.skel .s{height:330px;border-radius:20px;background:linear-gradient(100deg,#fff 40%,var(--surface3) 50%,#fff 60%);background-size:200% 100%;animation:shimmer 1.2s infinite;border:1px solid var(--border-soft)}
@keyframes shimmer{to{background-position:-200% 0}}
/* compare */
.comparebar{position:fixed;left:50%;transform:translate(-50%,160%);opacity:0;visibility:hidden;pointer-events:none;bottom:18px;z-index:70;background:var(--text);color:#fff;border-radius:999px;padding:10px 12px 10px 20px;display:flex;gap:12px;align-items:center;box-shadow:var(--shadow);transition:transform .25s,opacity .25s,visibility .25s;font-size:14.5px;font-weight:650}
.comparebar.on{transform:translate(-50%,0);opacity:1;visibility:visible;pointer-events:auto}
.comparebar button{background:var(--red);color:#fff;border:0;border-radius:999px;padding:11px 18px;font-weight:800;cursor:pointer;font-family:inherit;min-height:44px}
.modal{position:fixed;inset:0;z-index:80;background:rgba(27,27,25,.5);display:none;align-items:center;justify-content:center;padding:18px}
.modal.on{display:flex}
.modal .sheet{background:#fff;border-radius:20px;max-width:860px;width:100%;max-height:88vh;overflow:auto;padding:24px}
.modal table{width:100%;border-collapse:collapse;font-size:14.5px}
.modal th,.modal td{border-bottom:1px solid var(--border-soft);padding:10px 8px;text-align:left;vertical-align:top}
.modal th{color:var(--muted);font-weight:650}
/* ---------- funnel ---------- */
.funnel{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:16px 0}
.fstep{background:#fff;border:1px solid var(--border-soft);border-radius:16px;padding:16px;text-align:left;box-shadow:var(--shadow-s)}
.fstep b{display:block;font-size:32px;font-weight:850;letter-spacing:-.6px}
.fstep span{color:var(--muted);font-size:13.5px}
.fbar{height:8px;border-radius:99px;background:var(--surface3);margin-top:12px;overflow:hidden}
.fbar i{display:block;height:100%;width:0;border-radius:99px;background:linear-gradient(90deg,#f0655a,var(--red));animation:grow 1s ease forwards}
@keyframes grow{to{width:var(--w)}}
.farrow{display:none}
/* ---------- result card (deck) ---------- */
.status{font-size:12.5px;font-weight:800;letter-spacing:.6px;text-transform:uppercase;margin:0}
.status.best{color:var(--green-dark)}.status.backup{color:var(--amber)}.status.no_deal{color:var(--red-dark)}.status.unconfirmed{color:var(--muted)}
.kv{display:flex;justify-content:space-between;gap:14px;padding:9px 0;border-bottom:1px dashed var(--border-soft);font-size:15.5px}
.kv span:first-child{color:var(--muted)}
.kv b{text-align:right}
.kv .save{color:var(--green-dark)}
.paybtn{background:var(--green);color:#fff;border:0;border-radius:12px;padding:14px 20px;font-size:15.5px;font-weight:800;cursor:pointer;font-family:inherit;min-height:50px;width:100%}
.paybtn:hover{background:var(--green-dark)}
.paid-note{background:var(--green-soft);border-radius:12px;padding:12px 14px;font-size:14.5px;color:var(--green-dark)}
.gated{color:var(--red-dark);font-weight:700}
.demo-note{background:var(--amber-soft);border:1px solid #eed9ae;border-radius:12px;padding:12px 15px;font-size:14.5px;color:#6b4e00}
/* ---------- chat ---------- */
.chatwrap{background:var(--surface2);border:1px solid var(--border-soft);border-radius:20px;padding:18px;margin:14px 0}
.chathead{display:flex;align-items:center;gap:12px;padding-bottom:14px;border-bottom:1px solid var(--border-soft);margin-bottom:14px}
.avatar{width:42px;height:42px;border-radius:50%;background:var(--red);display:flex;align-items:center;justify-content:center;font-weight:800;color:#fff;font-size:16px;flex:0 0 auto}
.avatar.seller{background:#cfcbc2;color:var(--text)}
.chathead .t{font-weight:750;font-size:15.5px}
.chathead .s{color:var(--muted);font-size:13.5px}
.chathead .badge{white-space:nowrap;margin-left:auto}
.chat{display:flex;flex-direction:column;gap:9px}
.msgrow{display:flex;gap:9px;align-items:flex-end}
.msgrow.buyer{flex-direction:row-reverse}
.msgrow .avatar{width:30px;height:30px;font-size:12px}
.bubble{max-width:78%;padding:11px 15px;border-radius:17px;font-size:15.5px;line-height:1.45;opacity:1}
.bubble .who{display:block;font-size:11.5px;font-weight:800;margin-bottom:3px;letter-spacing:.3px}
.bubble.buyer{background:var(--red-tint);color:#7a1a12;border:1px solid #f6c9c2;border-bottom-right-radius:5px}
.bubble.seller{background:#fff;color:var(--text);border:1px solid var(--border-soft);box-shadow:var(--shadow-s);border-bottom-left-radius:5px}
.bubble.system{align-self:center;background:var(--amber-soft);color:#6b4e00;font-size:13.5px;text-align:center;border-radius:11px;max-width:92%}
.bubble.hidden-msg{display:none}
.typing{display:none;align-items:center;gap:5px;background:#fff;border:1px solid var(--border-soft);border-radius:17px;border-bottom-left-radius:5px;padding:13px 16px;width:max-content}
.typing.on{display:flex}
.typing i{width:7px;height:7px;border-radius:50%;background:var(--faint);animation:blink 1s infinite}
.typing i:nth-child(2){animation-delay:.18s}.typing i:nth-child(3){animation-delay:.36s}
@keyframes blink{0%,80%,100%{opacity:.25}40%{opacity:1}}
.outcome{border-radius:15px;padding:16px 18px;font-size:19px;font-weight:800;margin:14px 0;display:flex;gap:12px;align-items:center}
.outcome.deal{background:var(--green-soft);color:var(--green-dark);border:1.5px solid #a9dcc2}
.outcome.walk{background:var(--amber-soft);color:#6b4e00;border:1.5px solid #eed9ae}
.outcome.needs{background:var(--red-soft);color:var(--red-dark);border:1.5px solid #f6c9c2}
.savecard{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:14px 0}
.savecard .cell{background:#fff;border:1px solid var(--border-soft);border-radius:16px;padding:16px;text-align:center;box-shadow:var(--shadow-s)}
.savecard b{display:block;font-size:23px;font-weight:850}
.savecard span{color:var(--muted);font-size:13.5px}
.chatbtns{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px}
.ghostbtn{background:#fff;color:var(--text);border:1.5px solid var(--border);border-radius:12px;padding:12px 18px;font-weight:700;font-size:14.5px;cursor:pointer;font-family:inherit;min-height:46px}
/* ---------- demo ---------- */
.progress{height:8px;background:var(--surface3);border-radius:99px;overflow:hidden;margin:16px 0 22px}
.progress i{display:block;height:100%;width:0;background:linear-gradient(90deg,#f0655a,var(--red));transition:width .6s ease;border-radius:99px}
.dstep{transition:opacity .5s,transform .5s}
.demo-anim .dstep{opacity:.35;transform:translateY(8px)}
.demo-anim .dstep.on{opacity:1;transform:none}
.dstep .dnum{display:inline-flex;width:34px;height:34px;border-radius:50%;background:var(--red);color:#fff;font-weight:800;align-items:center;justify-content:center;margin-right:10px;font-size:15px;vertical-align:-9px}
/* ---------- forms misc ---------- */
form.search{display:flex;gap:10px;flex-wrap:wrap;align-items:end}
form.search label{font-size:13px;font-weight:650;color:var(--muted);display:flex;flex-direction:column;gap:6px;flex:1 1 180px}
form.search input{font-size:16px;padding:12px 13px;border:1.5px solid var(--border);border-radius:12px;background:#fff;color:var(--text);font-family:inherit;min-height:48px;width:100%}
form.search input:focus{border-color:var(--red);outline:2px solid var(--red-dark);outline-offset:1px;box-shadow:0 0 0 3px var(--red-soft)}
form.search button{background:var(--red);color:#fff;border:0;border-radius:12px;padding:13px 24px;font-size:15.5px;font-weight:800;cursor:pointer;font-family:inherit;min-height:48px}
.counters{display:flex;gap:12px;flex-wrap:wrap;margin:16px 0 4px}
.counter{background:#fff;border:1px solid var(--border-soft);border-radius:16px;padding:14px 20px;min-width:140px;flex:1;box-shadow:var(--shadow-s)}
.counter b{display:block;font-size:26px;font-weight:850}
.counter span{color:var(--muted);font-size:13.5px}
.tg{display:flex;gap:22px;align-items:center;flex-wrap:wrap}
.tg .qr{width:160px;height:160px;flex:0 0 auto;background:#fff;border:1px solid var(--border-soft);border-radius:16px;padding:10px}
.tg .qr svg{width:100%;height:100%}
.split{display:grid;grid-template-columns:1.2fr .8fr;gap:16px;align-items:stretch}
.recent{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
.recent a{background:#fff;border:1px solid var(--border-soft);border-radius:16px;padding:16px;text-decoration:none;color:var(--text);display:block;box-shadow:var(--shadow-s)}
.recent b{display:block;font-size:15px;margin-bottom:4px}
.recent span{color:var(--muted);font-size:13.5px}
/* ---------- footer / misc ---------- */
footer{margin-top:80px;border-top:1px solid var(--border-soft);padding:30px 0 0;color:var(--muted);font-size:14px}
footer .frow{display:flex;gap:18px;flex-wrap:wrap;justify-content:space-between;align-items:center}
footer .flinks{display:flex;gap:6px;flex-wrap:wrap}
footer .flinks a{color:var(--text);text-decoration:none;font-weight:650;background:#fff;border:1px solid var(--border);border-radius:999px;padding:10px 16px;min-height:44px;display:inline-flex;align-items:center}
footer .flinks a:hover{border-color:var(--red);color:var(--red-dark)}
footer .fsmall{margin-top:14px;font-size:13px}
.wordmark{font-size:clamp(64px,14.5vw,210px);font-weight:900;letter-spacing:-.04em;line-height:.92;text-align:center;color:var(--text);margin:26px -20px 0;user-select:none;white-space:nowrap}
.wordmark .ai{color:var(--red)}
.mobilecta{display:none}
.bottombar{display:none}
.toasts{position:fixed;bottom:20px;right:20px;z-index:90;display:flex;flex-direction:column;gap:8px}
.toast{background:var(--text);color:#fff;border-radius:13px;padding:13px 17px;font-size:14.5px;font-weight:650;box-shadow:var(--shadow);animation:tin .25s ease;max-width:320px}
@keyframes tin{from{opacity:0;transform:translateY(8px)}}
@media print{nav.top,.mobilecta,.bottombar,.toasts,.comparebar{display:none!important}body{background:#fff;color:#111}.card,.step{border-color:#ddd;background:#fff;color:#111;box-shadow:none}.line,.meta{color:#333}}
/* ---------- responsive ---------- */
@media (max-width:980px){
  .steps{grid-template-columns:repeat(2,1fr)}
  .gap-cols{grid-template-columns:1fr}
  .coins-earn{grid-template-columns:repeat(2,1fr)}
  .proof-grid{grid-template-columns:1fr}
  .fgrid{grid-template-columns:repeat(2,1fr)}
  .split{grid-template-columns:1fr}
  .nav-links{display:none}
}
@media (max-width:720px){
  .wrap{padding:0 14px 110px}
  .nav-in{padding:10px 14px;gap:10px}
  .cta{display:none}
  nav.top .cur-toggle{display:none}
  .logo{font-size:17px}
  .hero{padding:20px 0 2px;text-align:left}
  .hero h1{margin:12px 0 8px;font-size:33px}
  .hero .promise{font-size:16px}
  .trust-strip{justify-content:flex-start;font-size:13.5px;margin-top:12px}
  .console{padding:16px;border-radius:18px;margin-top:16px}
  .tabs{flex-wrap:nowrap}
  .tab{flex:1;padding:12px 8px;font-size:15px}
  .filters-toggle{display:flex}
  .fgrid{grid-template-columns:1fr 1fr}
  .fgrid.filt{display:none}
  .fgrid.filt.open{display:grid}
  .results,.skel{grid-template-columns:1fr}
  .steps{grid-template-columns:1fr}
  .gap-grid{grid-template-columns:1fr 1fr 1fr;gap:8px}
  .gap-grid b{font-size:18px}
  .gap{padding:18px}
  .coins-earn{grid-template-columns:repeat(2,1fr)}
  .wordmark{margin-left:-14px;margin-right:-14px}
  .funnel{grid-template-columns:1fr 1fr}
  .savecard{grid-template-columns:repeat(3,1fr);gap:8px}
  .savecard .cell{padding:12px 8px}
  .savecard b{font-size:17px}
  .savecard span{font-size:11.5px}
  .recent{grid-template-columns:1fr}
  .bubble{max-width:86%}
  .quickrow{flex-direction:column}
  .quickrow .grow{flex:none}
  .quickrow button{width:100%}
  .actions .haggle,.actions .buy{flex:1 1 100%}
  .bottombar{display:flex;position:fixed;left:0;right:0;bottom:0;z-index:65;background:#fff;border-top:1px solid var(--border);box-shadow:0 -6px 20px rgba(27,27,25,.08);padding:8px 10px calc(8px + env(safe-area-inset-bottom))}
  .bottombar a{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;min-height:52px;text-decoration:none;color:var(--muted);font-size:12.5px;font-weight:700;border-radius:12px}
  .bottombar a.primary{background:var(--red);color:#fff;margin:0 6px}
  .bottombar a.on{color:var(--red-dark)}
  .comparebar{bottom:92px}
  .toasts{bottom:94px;right:12px}
  .price{font-size:27px}
  section.block{margin-top:42px}
}
@media (prefers-reduced-motion:reduce){
  *,*::before,*::after{animation-duration:.01ms!important;transition-duration:.01ms!important}
  html{scroll-behavior:auto}
}
/* ================= V3: Agent Console design system ================= */
:root{
  --ink:#171512; --ink2:#23201b; --paper:#fbfaf7; --grad:linear-gradient(92deg,#e03124,#f2762e 55%,#f5a623);
  --grad-soft:linear-gradient(120deg,#fff3ec,#ffe9e6 45%,#fff7e0);
  --glass:rgba(255,255,255,.72); --r3:26px;
  --shadow-lg:0 30px 70px rgba(23,21,18,.14); --shadow-md:0 16px 40px rgba(23,21,18,.10);
}
body{background:var(--paper)}
.wrap{max-width:1180px}
h1{font-size:clamp(40px,6.4vw,72px);letter-spacing:-2.4px;line-height:1.02}
h2.big{font-size:clamp(30px,4.4vw,48px);letter-spacing:-1.6px;line-height:1.08;font-weight:850;margin:0 0 12px}
h2.big .accent{background:linear-gradient(92deg,#c92a1e,#e05a1e);-webkit-background-clip:text;background-clip:text;color:transparent}
.lede{font-size:clamp(16px,2vw,20px);color:var(--muted);max-width:640px;line-height:1.55}
section.block{margin-top:96px}
.sec-head{max-width:760px;margin-bottom:30px}
.sec-kicker{font-size:12.5px;font-weight:800;letter-spacing:1.6px;text-transform:uppercase;color:var(--red-dark);margin-bottom:12px}
/* scroll reveal */
.reveal{opacity:0;transform:translateY(26px);transition:opacity .7s ease,transform .7s cubic-bezier(.2,.7,.2,1)}
.reveal.in{opacity:1;transform:none}
html:not(.anim) .reveal{opacity:1;transform:none}
/* hero v3 */
.hero3{padding:54px 0 10px;display:grid;grid-template-columns:1.02fr .98fr;gap:44px;align-items:center}
.hero3 .eyebrow{margin-bottom:18px}
.hero3 h1{margin:0 0 16px;text-align:left}
.hero3 h1 .accent{background:linear-gradient(92deg,#c92a1e,#e05a1e);-webkit-background-clip:text;background-clip:text;color:transparent}
.hero3 .promise{text-align:left;margin:0 0 22px;max-width:520px}
.hero3 .trust-strip{justify-content:flex-start;margin:20px 0 0}
.hero-proof{display:flex;gap:26px;margin-top:26px;flex-wrap:wrap}
.hero-proof div b{display:block;font-size:26px;letter-spacing:-.8px}
.hero-proof div span{font-size:13px;color:var(--muted);font-weight:650}
/* agent console */
.console3{background:linear-gradient(160deg,#211d17,#171512 55%,#1d1712);border-radius:30px;padding:22px;color:#f5f1ea;box-shadow:var(--shadow-lg);border:1px solid rgba(255,255,255,.08);position:relative;overflow:hidden}
.offline-banner{background:#f7e8c9;color:#4a3a12;border:1px solid #e3c97e;border-radius:14px;padding:10px 14px;font-size:13.5px;line-height:1.45;margin-bottom:14px}
.offline-proof{margin-top:6px;font-weight:700}
.offline-links{margin-top:6px}
.offline-links a{color:#92400e;font-weight:700;text-decoration:underline;text-underline-offset:2px}
.terr-hint{margin-top:8px}
.terr-hint a{color:#ffd9a8;font-weight:700;text-decoration:underline;text-underline-offset:2px}
.console3::before{content:"";position:absolute;inset:-40% -20% auto auto;width:420px;height:420px;background:radial-gradient(circle,rgba(242,118,46,.35),transparent 65%);pointer-events:none}
.console3 .c-head{display:flex;align-items:center;gap:10px;margin-bottom:16px;position:relative}
.console3 .c-dot{width:9px;height:9px;border-radius:50%;background:#37d67a;box-shadow:0 0 0 4px rgba(55,214,122,.18)}
.console3 .c-title{font-weight:800;letter-spacing:.4px;font-size:14px;text-transform:uppercase}
.console3 .c-sub{margin-left:auto;font-size:12.5px;color:#b9b2a6}
.agent-form{display:grid;grid-template-columns:1fr 130px;gap:10px;position:relative}
.agent-form input{background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.16);color:#fff;border-radius:16px;padding:15px 16px;font-size:16px;font-family:inherit;min-height:54px;width:100%}
.agent-form input::placeholder{color:#9d968a}
.agent-form input:focus{outline:2px solid #f5a623;outline-offset:1px;border-color:transparent}
.agent-cats{display:flex;gap:8px;margin:12px 0 0;position:relative}
.agent-cats button{background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.14);color:#e8e2d6;border-radius:999px;padding:10px 16px;font-weight:700;font-size:13.5px;cursor:pointer;font-family:inherit;min-height:44px}
.agent-cats button.on{background:#fff;color:var(--ink)}
.agent-go{grid-column:1/-1;background:linear-gradient(92deg,#c92a1e,#d9531e);color:#fff;border:0;border-radius:16px;padding:16px;font-size:16.5px;font-weight:800;cursor:pointer;font-family:inherit;min-height:56px;box-shadow:0 12px 28px rgba(224,49,36,.35)}
a.agent-go{display:inline-flex;align-items:center;justify-content:center;text-decoration:none}
.agent-go:disabled{opacity:.6;cursor:wait}
.agent-examples{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px;position:relative}
.agent-examples button{background:none;border:1px dashed rgba(255,255,255,.25);color:#cfc8ba;border-radius:999px;padding:9px 13px;font-size:12.5px;cursor:pointer;font-family:inherit;min-height:44px}
.timeline{margin-top:20px;position:relative}
.timeline:empty{display:none}
.tstep{display:flex;gap:14px;padding:11px 0;opacity:0;transform:translateY(8px);transition:opacity .45s ease,transform .45s ease}
.tstep.in{opacity:1;transform:none}
.tstep .tdot{flex:0 0 auto;width:26px;height:26px;border-radius:50%;border:2px solid rgba(255,255,255,.25);display:flex;align-items:center;justify-content:center;font-size:12px;font-weight:800;color:#fff;background:rgba(255,255,255,.06);position:relative;z-index:1}
.tstep.active .tdot{border-color:#f2762e;animation:pulse 1.1s infinite}
.tstep.done .tdot{background:#c92a1e;border-color:transparent}
.tstep.err .tdot{background:#b91c1c;border-color:#ffb59d;color:#fff;animation:none}
.tstep.err .tt{color:#ffb59d}
.terr{margin-top:8px;background:rgba(185,28,28,.22);border:1px solid rgba(255,181,157,.45);border-radius:14px;padding:12px 14px;color:#f5f1ea;font-size:14px;line-height:1.5}
@keyframes pulse{0%{box-shadow:0 0 0 0 rgba(242,118,46,.45)}70%{box-shadow:0 0 0 9px rgba(242,118,46,0)}100%{box-shadow:0 0 0 0 rgba(242,118,46,0)}}
.tstep .tbody{flex:1;min-width:0}
.tstep .tt{font-weight:750;font-size:15px}
.tstep .td{color:#b9b2a6;font-size:13.5px;margin-top:2px}
.tstep .tdata{margin-top:8px}
.tcount{display:inline-block;background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.12);border-radius:999px;padding:3px 11px;font-size:12.5px;font-weight:700;margin:0 6px 6px 0}
.tcount b{color:#ffb59d}
.fbars{display:grid;gap:7px;margin-top:6px}
.fbar-row{display:grid;grid-template-columns:118px 1fr 34px;gap:10px;align-items:center;font-size:12.5px;color:#cfc8ba}
.fbar-track{height:9px;border-radius:99px;background:rgba(255,255,255,.09);overflow:hidden}
.fbar-fill{height:100%;width:0;border-radius:99px;background:var(--grad);transition:width .9s cubic-bezier(.2,.7,.2,1)}
.tchat{display:grid;gap:7px;margin-top:8px}
.tbub{max-width:88%;padding:9px 13px;border-radius:16px;font-size:13.5px;line-height:1.45;opacity:0;transform:translateY(6px);transition:opacity .4s ease,transform .4s ease}
.tbub.in{opacity:1;transform:none}
.tbub.bot{background:linear-gradient(120deg,#b91c1c,#c92a1e);color:#fff;justify-self:end;border-bottom-right-radius:5px}
.tbub.seller{background:rgba(255,255,255,.1);color:#f0eadf;justify-self:start;border-bottom-left-radius:5px}
.tbub .who{display:block;font-size:10.5px;font-weight:800;letter-spacing:.6px;text-transform:uppercase;margin-bottom:2px}
.bestcard{margin-top:10px;background:rgba(255,255,255,.96);color:var(--ink);border-radius:20px;padding:16px;opacity:0;transform:translateY(10px);transition:opacity .5s ease,transform .5s ease}
.bestcard.in{opacity:1;transform:none}
.bestcard .bp{font-size:28px;font-weight:850;letter-spacing:-.8px}
.bestcard .bsave{color:var(--green);font-weight:800}
.bestcard a{color:var(--red-dark);font-weight:750}
.agent-results{margin-top:26px}
.agent-results:empty{display:none}
/* marketplace cards v3 */
.results{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:22px}
.rcard{border-radius:var(--r3);overflow:hidden;border:1px solid var(--border-soft);background:#fff;box-shadow:var(--shadow-md);display:flex;flex-direction:column;transition:transform .25s ease,box-shadow .25s ease}
.rcard:hover{transform:translateY(-4px);box-shadow:var(--shadow-lg)}
.art{position:relative;height:168px;display:flex;align-items:flex-end;padding:16px;overflow:hidden}
.art.car{background:linear-gradient(135deg,#ffe9e6,#ffd9c9 55%,#ffeecf)}
.art.phone{background:linear-gradient(135deg,#e6f0ff,#ffe9e6 60%,#fff3d9)}
.art.rent{background:linear-gradient(135deg,#e2f4ea,#e6f0ff 60%,#ffeecf)}
.art .art-model{position:relative;z-index:1;font-size:26px;font-weight:850;letter-spacing:-1px;color:rgba(23,21,18,.82);line-height:1.05;max-width:85%}
.art svg{position:absolute;right:10px;bottom:8px;opacity:.9}
.rcard .rank{top:12px;left:12px}
.rcard .body{padding:18px 20px 20px}
.rcard h3{font-size:17px;letter-spacing:-.3px;margin:0 0 8px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.price{font-size:30px;font-weight:850;letter-spacing:-1px}
.badge.in{background:var(--green-soft);color:var(--green-dark)}
.badge.over{background:var(--amber-soft);color:var(--amber)}
/* story sections */
.watch-grid{display:grid;grid-template-columns:1fr 1fr;gap:26px;align-items:center}
.replay-panel{background:#fff;border:1px solid var(--border-soft);border-radius:var(--r3);box-shadow:var(--shadow-md);padding:20px}
.replay-panel .chat{max-height:380px;overflow:auto}
.cases-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:20px}
.case-card{background:#fff;border:1px solid var(--border-soft);border-radius:var(--r3);padding:20px;box-shadow:var(--shadow-s)}
.case-card .ba{display:flex;align-items:baseline;gap:6px 10px;margin:10px 0 4px;flex-wrap:wrap}
.case-card .was{color:var(--muted);text-decoration:line-through;font-weight:700}
.case-card .now{font-size:24px;font-weight:850;letter-spacing:-.6px;white-space:nowrap}
.case-card .save,.case-card .walk{white-space:nowrap}
.case-card .save{color:var(--green);font-weight:800}
.case-card .walk{color:var(--amber);font-weight:800}
.total-band{background:var(--ink);color:#fff;border-radius:var(--r3);padding:28px;display:flex;gap:30px;flex-wrap:wrap;align-items:center;margin-bottom:24px}
.total-band b{font-size:clamp(28px,4vw,44px);letter-spacing:-1.2px;background:var(--grad);-webkit-background-clip:text;background-clip:text;color:transparent}
.total-band span{color:#c9c2b4;font-size:14px}
.faq{display:grid;gap:12px;max-width:820px}
.faq details{background:#fff;border:1px solid var(--border-soft);border-radius:18px;padding:18px 20px}
.faq summary{font-weight:780;cursor:pointer;font-size:16.5px;list-style:none;min-height:44px;display:flex;align-items:center}
.faq summary::-webkit-details-marker{display:none}
.faq p{color:var(--muted);margin:10px 0 2px}
.video-slot{position:relative;border-radius:var(--r3);overflow:hidden;background:var(--ink);aspect-ratio:16/9;box-shadow:var(--shadow-lg)}
.video-slot video{width:100%;height:100%;object-fit:cover;display:block}
.video-fallback{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px;color:#fff;text-align:center;padding:20px;background:radial-gradient(circle at 70% 20%,rgba(242,118,46,.35),transparent 55%),linear-gradient(150deg,#262019,#171512)}
.video-fallback .play{width:74px;height:74px;border-radius:50%;background:linear-gradient(92deg,#c92a1e,#d9531e);display:flex;align-items:center;justify-content:center;box-shadow:0 16px 36px rgba(224,49,36,.4)}
/* live activity strip */
.activity-strip{display:grid;gap:10px}
.act-row{display:flex;gap:12px;align-items:flex-start;background:#fff;border:1px solid var(--border-soft);border-radius:16px;padding:14px 16px;box-shadow:var(--shadow-s);font-size:15px;line-height:1.5;overflow-wrap:anywhere}
.act-dot{flex:0 0 auto;width:10px;height:10px;border-radius:50%;background:var(--green);margin-top:7px;box-shadow:0 0 0 3px var(--green-soft)}
.act-pipe{background:var(--ink);color:#fff;border-color:transparent}
.act-pipe .act-when{color:#c9c2b4}
.act-when{display:block;color:var(--muted);font-size:12.5px;margin-top:3px}
.act-empty{color:var(--muted)}
/* sellable: onboarding, pricing, trust, waitlist */
.onboard{position:relative;margin:0 0 14px}
.onboard .o-kicker{font-size:12px;font-weight:800;letter-spacing:1.2px;text-transform:uppercase;color:#ffb59d;margin-bottom:10px}
.osteps{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}
.ostep{display:flex;gap:9px;align-items:flex-start;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.12);border-radius:14px;padding:10px 12px;font-size:13px;font-weight:700;color:#cfc8ba;line-height:1.35}
.ostep .onum{flex:0 0 auto;width:24px;height:24px;border-radius:50%;border:2px solid rgba(255,255,255,.3);display:flex;align-items:center;justify-content:center;font-size:12px;font-weight:800;color:#fff}
.ostep.done{color:#fff;border-color:rgba(242,118,46,.6)}
.ostep.done .onum{background:#c92a1e;border-color:transparent}
.obar{height:8px;border-radius:99px;background:rgba(255,255,255,.1);overflow:hidden;margin-top:10px}
.obar i{display:block;height:100%;width:0;border-radius:99px;background:var(--grad);transition:width .5s ease}
.onboard .o-hint{color:#b9b2a6;font-size:12.5px;margin:8px 2px 0}
.agent-must{grid-column:1/-1}
.pricing-grid{display:grid;grid-template-columns:1.05fr .95fr;gap:20px;align-items:start}
.price-card{background:#fff;border:1px solid var(--border-soft);border-radius:var(--r3);padding:24px;box-shadow:var(--shadow-md)}
.price-big{font-size:clamp(30px,4.4vw,44px);font-weight:850;letter-spacing:-1.4px;line-height:1.05}
.price-big .accent{background:linear-gradient(92deg,#c92a1e,#e05a1e);-webkit-background-clip:text;background-clip:text;color:transparent}
.ex-grid{display:grid;gap:12px;margin-top:16px}
.ex-card{background:var(--surface2);border:1px solid var(--border-soft);border-radius:16px;padding:16px}
.ex-card h3{margin:0 0 10px;font-size:15.5px}
.ex-rows{display:grid;gap:6px;font-size:14.5px}
.ex-rows .r{display:flex;justify-content:space-between;gap:12px}
.ex-rows .r span{color:var(--muted)}
.ex-rows .r b{text-align:right;overflow-wrap:anywhere}
.ex-rows .r.save b{color:var(--green-dark)}
.ex-rows .r.fee b{color:var(--red-dark)}
.calc{background:linear-gradient(160deg,#211d17,#171512 60%,#1d1712);color:#f5f1ea;border-radius:var(--r3);padding:24px;box-shadow:var(--shadow-lg)}
.calc h3{margin:0 0 6px;font-size:20px}
.calc .cnote{color:#b9b2a6;font-size:13.5px;margin:0 0 16px}
.calc label{display:block;font-size:13px;font-weight:700;color:#cfc8ba;margin:0 0 12px}
.calc input{width:100%;margin-top:6px;background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.16);color:#fff;border-radius:14px;padding:14px 15px;font-size:17px;font-family:inherit;min-height:52px}
.calc input:focus{outline:2px solid #f5a623;outline-offset:1px;border-color:transparent}
.calc-out{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-top:16px}
.calc-out .cell{background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.12);border-radius:14px;padding:13px;text-align:center}
.calc-out b{display:block;font-size:19px;overflow-wrap:anywhere}
.calc-out .save b{color:#7ee2ae}
.calc-out .fee b{color:#ffb59d}
.calc-out span{font-size:11.5px;color:#b9b2a6}
.calc-uzs{color:#b9b2a6;font-size:13px;margin:12px 2px 0;overflow-wrap:anywhere}
.trust-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}
.tcard{background:#fff;border:1px solid var(--border-soft);border-radius:20px;padding:20px;box-shadow:var(--shadow-s)}
.tcard .tic{width:44px;height:44px;border-radius:14px;background:var(--grad-soft);display:flex;align-items:center;justify-content:center;margin-bottom:12px}
.tcard h3{margin:0 0 7px;font-size:16.5px;line-height:1.3}
.tcard p{margin:0;color:var(--muted);font-size:14px;line-height:1.55}
.result-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}
.wl-form{display:grid;gap:10px}
.wl-form label{font-size:13px;font-weight:650;color:var(--muted);display:flex;flex-direction:column;gap:6px}
.wl-form input,.wl-form select{font-size:16px;padding:12px 13px;border:1.5px solid var(--border);border-radius:12px;background:#fff;color:var(--text);font-family:inherit;min-height:48px;width:100%}
.wl-form input:focus,.wl-form select:focus{border-color:var(--red);outline:2px solid var(--red-dark);outline-offset:1px;box-shadow:0 0 0 3px var(--red-soft)}
.wl-form fieldset{border:1.5px solid var(--border);border-radius:12px;padding:10px 14px;margin:0}
.wl-form fieldset label{flex-direction:row;align-items:center;gap:9px;min-height:44px;font-size:15px;color:var(--text)}
.wl-form fieldset input[type=checkbox]{width:20px;height:20px;min-height:20px;accent-color:var(--red);flex:0 0 auto}
.wl-form button{background:var(--red);color:#fff;border:0;border-radius:12px;padding:14px 22px;font-size:15.5px;font-weight:800;cursor:pointer;font-family:inherit;min-height:50px}
.wl-form button[disabled]{opacity:.6;cursor:wait}
.wl-note{font-size:12.5px;color:var(--muted);margin:10px 2px 0;line-height:1.5}
.form-msg{border-radius:12px;padding:12px 14px;font-size:14.5px;margin:12px 0 0;display:none}
.form-msg.on{display:block}
.form-msg.ok{background:var(--green-soft);color:var(--green-dark)}
.form-msg.err{background:var(--red-soft);color:var(--red-dark)}
.seller-strip{margin-top:18px;background:var(--grad-soft);border:1px solid #f3d9c8;border-radius:20px;padding:20px;display:flex;gap:16px;flex-wrap:wrap;align-items:center;justify-content:space-between}
.seller-strip p{margin:0;max-width:640px;font-size:15px}
.anchor{background:#fff;border:1px solid #f3d9c8;border-radius:16px;padding:16px 18px;margin:16px 0;box-shadow:var(--shadow-s)}
.anchor>b{font-size:13px;letter-spacing:.6px;text-transform:uppercase;color:#b91c1c}
.anchor-line{font-size:clamp(17px,2.6vw,22px);font-weight:800;letter-spacing:-.4px;margin:6px 0 4px;line-height:1.35}
.anchor-line .price-main{color:#b91c1c}
.anchor-cap{color:var(--muted);font-size:13px;margin:2px 0 0}
.anchor-empty .anchor-line{font-weight:650}
.vs-above{color:#7c5200;font-weight:650}
.vs-below{color:#0a5c3b;font-weight:650}
.vs-at{color:var(--muted);font-weight:650}
.partners{margin:22px 0}
.partners-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:14px;margin-top:12px}
.pcard{position:relative;background:#fffaf3;border:1.5px dashed #e8b08a;border-radius:16px;padding:18px;box-shadow:var(--shadow-s)}
.pcard h3{margin:8px 0 6px;font-size:17px}
.adlabel{display:inline-block;background:#7c2d12;color:#fff;font-size:11.5px;font-weight:800;letter-spacing:.5px;text-transform:uppercase;padding:3px 9px;border-radius:999px}
.pcard .actions{margin-top:12px}
.card .actions .adlabel{margin-left:10px;vertical-align:middle}
.nav-in{max-width:1180px}
@media (max-width:1360px){
  .nav-links a{padding:8px 9px;font-size:13px}
  .nav-in{gap:10px}
  .cta{padding:11px 12px;font-size:13.5px}
  .nav-links{overflow-x:auto;scrollbar-width:none}
  .nav-links::-webkit-scrollbar{display:none}
}
@media (max-width:1240px){
  nav.top .cur-toggle{display:none}
}
@media (max-width:1150px){
  nav.top .cur-toggle{display:none}
}
@media (max-width:980px){
  .trust-grid,.result-grid{grid-template-columns:repeat(2,1fr)}
  .pricing-grid{grid-template-columns:1fr}
}
@media (max-width:720px){
  .osteps{grid-template-columns:1fr}
  .trust-grid,.result-grid{grid-template-columns:1fr}
  .calc-out{grid-template-columns:repeat(3,1fr);gap:7px}
  .calc-out b{font-size:15px}
  .price-card,.calc{padding:18px}
  .ex-rows .r{font-size:14px}
}
/* overflow guards: long prices/titles must never widen the page */
.wrap{overflow-x:clip}
.kv b,.specgrid b,.case-card .now,.bestcard .bp,.proof-nums b,.tstep .td,.rcard h3{overflow-wrap:anywhere}
.agent-form input{min-width:0}
img,svg,video{max-width:100%}
@media (max-width:980px){
  .hero3{grid-template-columns:1fr;gap:30px;padding-top:34px}
  .watch-grid{grid-template-columns:1fr}
}
@media (max-width:720px){
  section.block{margin-top:64px}
  .hero3 h1{font-size:40px}
  .agent-form{grid-template-columns:1fr}
  .console3{padding:18px;border-radius:24px}
  .results{grid-template-columns:1fr}
  .fbar-row{grid-template-columns:96px 1fr 30px}
  .hero-proof{gap:18px}
  .hero-proof div b{font-size:22px}
  .total-band{padding:20px;gap:18px}
  .proof-nums{gap:6px}
  .proof-nums .cell{padding:9px 6px}
  .proof-nums b{font-size:14px}
  .proof-nums span{font-size:10.5px}
  .proof-card{padding:16px}
  .case-card{padding:16px}
  .case-card .ba{flex-wrap:wrap}
  .wordmark{font-size:50px}
  .act-row{padding:12px 14px;font-size:14.5px}
  .bestcard .bp{font-size:23px}
  .tbub{max-width:94%}
  .chatwrap{padding:14px}
  .kv{gap:10px}
}
"""

JS = """
<script>
(function(){
"use strict";
document.documentElement.classList.add('anim');
var RM = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
var SAVDO_T = window.SAVDO_T || {};
function T(k, d){ return SAVDO_T[k] || d; }
function toast(msg){
  var box=document.getElementById('toasts'); if(!box) return;
  var t=document.createElement('div'); t.className='toast'; t.textContent=msg;
  box.appendChild(t); setTimeout(function(){ t.remove(); }, 3200);
}
function store(k,v){ try{ if(v===undefined) return JSON.parse(localStorage.getItem(k)||'null'); localStorage.setItem(k, JSON.stringify(v)); }catch(e){ return null; } }
/* category tabs */
document.querySelectorAll('.tab').forEach(function(t){
  t.addEventListener('click',function(){
    document.querySelectorAll('.tab').forEach(function(x){x.classList.remove('on');x.setAttribute('aria-selected','false');});
    t.classList.add('on'); t.setAttribute('aria-selected','true');
    var cat=t.dataset.cat, h=document.getElementById('f-category');
    if(h) h.value=cat;
    ['car','phone','rent'].forEach(function(c){
      var el=document.getElementById('fields-'+c);
      if(!el) return;
      var on=(c===cat);
      el.style.display=on?'grid':'none';
      el.querySelectorAll('input,select').forEach(function(inp){ inp.disabled=!on; });
    });
  });
});
/* mobile filter collapse + active-filter badge */
function updateFilterBadge(){
  var badge=document.getElementById('filters-badge'); if(!badge) return;
  var n=0;
  document.querySelectorAll('.fgrid.filt input:not([disabled]), .fgrid.filt select:not([disabled])').forEach(function(inp){
    if(inp.value && String(inp.value).trim()!=='' && inp.value!=='any') n++;
  });
  badge.textContent=n; badge.hidden=(n===0);
}
var ft=document.getElementById('filters-toggle');
if(ft){ ft.addEventListener('click',function(){
  var open=false;
  document.querySelectorAll('.fgrid.filt').forEach(function(g){ g.classList.toggle('open'); open=g.classList.contains('open'); });
  ft.setAttribute('aria-expanded', open?'true':'false');
}); }
document.querySelectorAll('.fgrid.filt input, .fgrid.filt select').forEach(function(inp){
  inp.addEventListener('input',updateFilterBadge); inp.addEventListener('change',updateFilterBadge);
});
document.querySelectorAll('.tab').forEach(function(t){ t.addEventListener('click',function(){ setTimeout(updateFilterBadge,30); }); });
updateFilterBadge();
/* example + history chips */
function bindChips(){
  document.querySelectorAll('.chip[data-q]').forEach(function(c){
    c.addEventListener('click',function(){
      var q=document.getElementById('f-q'), b=document.getElementById('f-budget');
      if(q) q.value=c.dataset.q||'';
      if(b) b.value=c.dataset.budget||'';
      var f=document.getElementById('search-form');
      if(f) f.requestSubmit();
    });
  });
}
bindChips();
var histBox=document.getElementById('history-chips');
if(histBox){
  var hist=store('savdo_history')||[];
  if(hist.length){
    histBox.innerHTML='<span class="lbl">'+T('js_recent','Recent:')+'</span>'+hist.slice(0,4).map(function(h){
      return '<button type="button" class="chip hist" data-q="'+h.q.replace(/"/g,'&quot;')+'" data-budget="'+(h.b||'')+'">'+h.q.replace(/</g,'&lt;')+'</button>';
    }).join('');
    bindChips();
  }
}
/* submit states + skeleton + history */
function onSubmit(formId, btnId, skelId){
  var f=document.getElementById(formId); if(!f) return;
  f.addEventListener('submit',function(){
    var btn=document.getElementById(btnId);
    if(btn){ btn.disabled=true; btn.textContent=btn.dataset.busy||'Searching markets\\u2026'; }
    var sk=document.getElementById(skelId||'skeleton'); if(sk) sk.classList.add('on');
    var q=document.getElementById('f-q'), b=document.getElementById('f-budget');
    if(q && q.value){
      var hist=store('savdo_history')||[];
      hist=hist.filter(function(h){ return h.q!==q.value; });
      hist.unshift({q:q.value, b:b?b.value:''});
      store('savdo_history', hist.slice(0,6));
    }
  });
}
onSubmit('search-form','search-btn');
onSubmit('request-form','request-btn');
/* currency toggle */
function setCurrency(cur){
  store('savdo_currency', cur);
  document.querySelectorAll('[data-cur-btn]').forEach(function(b){ var on=b.dataset.curBtn===cur; b.classList.toggle('on', on); b.setAttribute('aria-pressed', on?'true':'false'); });
  document.querySelectorAll('.price-main').forEach(function(el){
    el.textContent = (cur==='uzs' && el.dataset.uzs) ? el.dataset.uzs : el.dataset.usd;
  });
  document.querySelectorAll('.price-alt').forEach(function(el){
    el.textContent = (cur==='uzs') ? (el.dataset.usd?('('+el.dataset.usd+')'):'') : (el.dataset.uzs?('('+el.dataset.uzs+')'):'');
  });
}
document.querySelectorAll('[data-cur-btn]').forEach(function(b){
  b.addEventListener('click',function(){ setCurrency(b.dataset.curBtn); });
});
setCurrency(store('savdo_currency')||'usd');
/* copy link */
document.querySelectorAll('.copy-link').forEach(function(b){
  b.addEventListener('click',function(){
    var url=b.dataset.url||location.href;
    function done(){ b.textContent=T('js_copied','Copied!'); toast(T('js_link_copied','Link copied')); setTimeout(function(){ b.textContent=T('res_copy','Copy link'); },1600); }
    if(navigator.clipboard&&navigator.clipboard.writeText){ navigator.clipboard.writeText(url).then(done,function(){ window.prompt('Copy this link:',url); }); }
    else window.prompt('Copy this link:',url);
  });
});
/* favorites + recently viewed */
var favs=store('savdo_favs')||[];
function paintFavs(){
  document.querySelectorAll('.fav').forEach(function(b){ var on=favs.indexOf(b.dataset.url)>-1; b.classList.toggle('on', on); b.setAttribute('aria-pressed', on?'true':'false'); });
}
document.querySelectorAll('.fav').forEach(function(b){
  b.addEventListener('click',function(){
    var u=b.dataset.url, i=favs.indexOf(u);
    if(i>-1){ favs.splice(i,1); toast(T('js_fav_removed','Removed from favorites')); }
    else { favs.push(u); toast(T('js_fav_saved','Saved to favorites')); }
    store('savdo_favs', favs); paintFavs(); applyFilters();
  });
});
paintFavs();
document.querySelectorAll('a[data-recent]').forEach(function(a){
  a.addEventListener('click',function(){
    var rec=store('savdo_recent')||[];
    rec=rec.filter(function(r){ return r.url!==a.dataset.recent; });
    rec.unshift({url:a.dataset.recent, title:a.dataset.title||'', price:a.dataset.price||''});
    store('savdo_recent', rec.slice(0,6));
  });
});
var recBox=document.getElementById('recent-box');
if(recBox){
  var rec=store('savdo_recent')||[];
  if(rec.length){
    recBox.innerHTML='<h2>'+T('js_recently_viewed','Recently viewed')+'</h2><div class="recent">'+rec.slice(0,3).map(function(r){
      return '<a href="'+r.url.replace(/"/g,'&quot;')+'" target="_blank" rel="noopener"><b>'+r.title.replace(/</g,'&lt;')+'</b><span>'+r.price.replace(/</g,'&lt;')+' · open listing</span></a>';
    }).join('')+'</div>';
  }
}
/* sort + filter */
var grid=document.getElementById('results-grid');
function applyFilters(){
  if(!grid) return;
  var mode=(document.querySelector('.fchip.on')||{}).dataset;
  mode=mode?mode.filter:'all';
  grid.querySelectorAll('.rcard').forEach(function(c){
    var show=true;
    if(mode==='inbudget') show=c.dataset.inbudget==='1';
    if(mode==='clean') show=c.dataset.clean==='1';
    if(mode==='fav') show=favs.indexOf(c.dataset.url)>-1;
    c.style.display=show?'':'none';
  });
}
document.querySelectorAll('.fchip').forEach(function(ch){
  ch.addEventListener('click',function(){
    document.querySelectorAll('.fchip').forEach(function(x){ x.classList.remove('on'); x.setAttribute('aria-pressed','false'); });
    ch.classList.add('on'); ch.setAttribute('aria-pressed','true'); applyFilters();
  });
});
var sortSel=document.getElementById('sort-sel');
if(sortSel&&grid){
  sortSel.addEventListener('change',function(){
    var cards=Array.prototype.slice.call(grid.querySelectorAll('.rcard'));
    var v=sortSel.value;
    cards.sort(function(a,b){
      if(v==='cheap') return (parseFloat(a.dataset.priceUsd)||1e12)-(parseFloat(b.dataset.priceUsd)||1e12);
      if(v==='mileage') return (parseFloat(a.dataset.mileage)||1e12)-(parseFloat(b.dataset.mileage)||1e12);
      return (parseFloat(b.dataset.score)||0)-(parseFloat(a.dataset.score)||0);
    });
    cards.forEach(function(c){ grid.appendChild(c); });
    toast(T('js_sorted','Sorted:')+' '+sortSel.options[sortSel.selectedIndex].text);
  });
}
/* compare */
var cmpBar=document.getElementById('comparebar'), cmpModal=document.getElementById('compare-modal');
function cmpSelected(){ return Array.prototype.slice.call(document.querySelectorAll('.cmp input:checked')); }
document.querySelectorAll('.cmp input').forEach(function(cb){
  cb.addEventListener('change',function(){
    var sel=cmpSelected();
    if(sel.length>3){ cb.checked=false; toast(T('js_compare_max','Compare up to 3 listings')); return; }
    if(cmpBar){
      cmpBar.classList.toggle('on', sel.length>=2);
      var lbl=document.getElementById('compare-count');
      if(lbl) lbl.textContent=sel.length+' '+T('cmp_selected','selected');
    }
  });
});
var cmpOpen=document.getElementById('compare-open');
if(cmpOpen&&cmpModal){
  cmpOpen.addEventListener('click',function(){
    var sel=cmpSelected().map(function(cb){ return cb.closest('.rcard'); });
    var rows=[[T('cmp_price','Price'),function(c){return c.dataset.priceLabel;}],
              [T('cmp_fit','Budget fit'),function(c){return c.dataset.inbudget==='1'?T('res_in_budget','In budget'):T('res_above_budget','Above budget');}],
              [T('cmp_condition','Condition'),function(c){return c.dataset.notes||T('note_no_damage','No damage mentioned');}],
              [T('res_location','Location'),function(c){return c.dataset.location||T('res_not_listed','Not listed');}],
              [T('res_source','Source'),function(c){return c.dataset.source||'';}],
              [T('cmp_why','Why Savdo picked it'),function(c){return c.dataset.reason||'';}]];
    var t='<table><tr><th></th>'+sel.map(function(c){ return '<th>'+c.dataset.title.replace(/</g,'&lt;')+'</th>'; }).join('')+'</tr>';
    rows.forEach(function(r){ t+='<tr><th>'+r[0]+'</th>'+sel.map(function(c){ return '<td>'+String(r[1](c)).replace(/</g,'&lt;')+'</td>'; }).join('')+'</tr>'; });
    t+='</table>';
    document.getElementById('compare-body').innerHTML=t;
    cmpModal.classList.add('on');
    var cc0=document.getElementById('compare-close'); if(cc0) cc0.focus();
  });
  function closeCmp(){ cmpModal.classList.remove('on'); if(cmpOpen) cmpOpen.focus(); }
  cmpModal.addEventListener('click',function(e){ if(e.target===cmpModal) closeCmp(); });
  document.addEventListener('keydown',function(e){ if(e.key==='Escape'&&cmpModal.classList.contains('on')) closeCmp(); });
  var cc=document.getElementById('compare-close');
  if(cc) cc.addEventListener('click',closeCmp);
}
/* share card (SVG download) */
document.querySelectorAll('.share-card').forEach(function(b){
  b.addEventListener('click',function(){
    function esc(s){ return String(s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;'); }
    var title=esc(b.dataset.title), price=esc(b.dataset.price), reason=esc(b.dataset.reason), notes=esc(b.dataset.notes);
    var svg='<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630">'
      +'<rect width="1200" height="630" fill="#ffffff"/>'
      +'<rect width="1200" height="14" fill="#e03124"/>'
      +'<text x="70" y="120" font-family="Arial" font-size="34" font-weight="bold" fill="#e03124">SAVDO AI</text>'
      +'<text x="70" y="215" font-family="Arial" font-size="52" font-weight="bold" fill="#1b1b19">'+title.slice(0,42)+'</text>'
      +'<text x="70" y="320" font-family="Arial" font-size="84" font-weight="bold" fill="#1b1b19">'+price+'</text>'
      +'<text x="70" y="395" font-family="Arial" font-size="30" fill="#57544e">'+reason.slice(0,60)+'</text>'
      +'<text x="70" y="450" font-family="Arial" font-size="27" fill="#0e7c4f">'+notes.slice(0,60)+'</text>'
      +'<text x="70" y="560" font-family="Arial" font-size="27" fill="#57544e">Found and haggled by Savdo AI · savdo-ai-production.up.railway.app</text></svg>';
    var blob=new Blob([svg],{type:'image/svg+xml'});
    var a=document.createElement('a'); a.href=URL.createObjectURL(blob); a.download='savdo-card.svg';
    document.body.appendChild(a); a.click(); a.remove();
    toast(T('js_share_downloaded','Share card downloaded'));
  });
});
/* haggle chat replay */
var chat=document.getElementById('haggle-chat');
if(chat){
  var rows=Array.prototype.slice.call(chat.querySelectorAll('.msgrow,.bubble.system'));
  var typing=document.getElementById('typing');
  function showAll(){ rows.forEach(function(r){ r.classList.remove('hidden-msg'); }); if(typing) typing.classList.remove('on'); }
  function play(){
    if(RM){ showAll(); return; }
    rows.forEach(function(r){ r.classList.add('hidden-msg'); });
    var i=0;
    function next(){
      if(i>=rows.length){ if(typing) typing.classList.remove('on'); return; }
      var row=rows[i];
      var isSeller=row.classList.contains('seller-row');
      if(isSeller&&typing){ typing.classList.add('on'); }
      setTimeout(function(){
        if(typing) typing.classList.remove('on');
        row.classList.remove('hidden-msg');
        row.scrollIntoView({behavior:'smooth',block:'nearest'});
        i++; setTimeout(next, 650);
      }, isSeller?900:450);
    }
    next();
  }
  play();
  var rp=document.getElementById('chat-replay'); if(rp) rp.addEventListener('click',play);
  var sa=document.getElementById('chat-showall'); if(sa) sa.addEventListener('click',showAll);
}
/* demo autoplay: steps visible by default, JS animates them in.
   A manual Next button and a failsafe guarantee the demo never
   sits stuck if timers are throttled. */
var demoSteps=document.querySelectorAll('.dstep');
if(demoSteps.length){
  document.documentElement.classList.add('demo-anim');
  var bar=document.getElementById('demo-progress');
  var shown=0, demoTimer=null;
  function paintDemo(){
    demoSteps.forEach(function(s,i){ s.classList.toggle('on', i<shown); });
    if(bar) bar.style.width=Math.round((shown/demoSteps.length)*100)+'%';
  }
  function stepDemo(){
    if(shown<demoSteps.length){ shown++; paintDemo(); }
  }
  function runDemo(){
    shown=0; paintDemo();
    if(demoTimer) clearInterval(demoTimer);
    demoTimer=setInterval(function(){
      stepDemo();
      if(shown>=demoSteps.length){ clearInterval(demoTimer); demoTimer=null; }
    }, RM?80:1100);
    /* failsafe: everything visible after 8s no matter what */
    setTimeout(function(){ shown=demoSteps.length; paintDemo(); }, 8000);
  }
  runDemo();
  var dr=document.getElementById('demo-replay'); if(dr) dr.addEventListener('click',runDemo);
  var dn=document.getElementById('demo-next'); if(dn) dn.addEventListener('click',function(){
    if(demoTimer){ clearInterval(demoTimer); demoTimer=null; }
    stepDemo();
  });
  var da=document.getElementById('demo-all'); if(da) da.addEventListener('click',function(){
    if(demoTimer){ clearInterval(demoTimer); demoTimer=null; }
    shown=demoSteps.length; paintDemo();
  });
}
/* ---------- Savdo Coins ---------- */
var COIN_LEVELS=[[0,'Starter'],[50,'Hunter'],[150,'Pro Negotiator'],[400,'Savdo Legend']];
function coinBalance(){ return parseInt(store('savdo_coins')||0,10)||0; }
function coinLevel(b){
  var cur=COIN_LEVELS[0], next=null;
  for(var i=0;i<COIN_LEVELS.length;i++){ if(b>=COIN_LEVELS[i][0]){ cur=COIN_LEVELS[i]; next=COIN_LEVELS[i+1]||null; } }
  return {name:cur[1], next:next};
}
function paintCoins(){
  var b=coinBalance(), lv=coinLevel(b);
  document.querySelectorAll('[data-coins-balance]').forEach(function(el){ el.textContent=b; });
  document.querySelectorAll('[data-coins-level]').forEach(function(el){ el.textContent=lv.name; });
  document.querySelectorAll('[data-coins-bar]').forEach(function(el){
    var pct=100;
    if(lv.next){ var span=lv.next[0]- (COIN_LEVELS.filter(function(l){return l[1]===lv.name;})[0]||[0])[0]; pct=Math.round((b-(lv.next[0]-span))/span*100); }
    el.style.width=Math.max(4,Math.min(100,pct))+'%';
  });
  document.querySelectorAll('[data-coins-next]').forEach(function(el){
    el.textContent=lv.next?((lv.next[0]-b)+' '+T('js_coins_to','coins to')+' '+lv.next[1]):T('js_top_level','Top level reached');
  });
}
function earnCoins(n, why, onceKey){
  if(onceKey){
    var done=store('savdo_coins_done')||[];
    if(done.indexOf(onceKey)>-1) return;
    done.push(onceKey); store('savdo_coins_done', done);
  }
  var b=coinBalance()+n; store('savdo_coins', b); paintCoins();
  var whyTxt={'search':T('js_why_search','search'),'haggle':T('js_why_haggle','haggle'),'early access':T('js_why_early','early access'),'bonus':T('js_why_bonus','bonus'),'feedback':T('js_why_feedback','feedback')}[why]||why;
  toast('+'+n+' Savdo Coins · '+whyTxt);
}
paintCoins();
/* earn: search submit (+5), haggle view (+10 once per listing) */
['search-form','request-form'].forEach(function(id){
  var f=document.getElementById(id);
  if(f) f.addEventListener('submit',function(){ earnCoins(5,'search'); });
});
if(document.getElementById('haggle-chat')){
  earnCoins(10,'haggle', 'haggle:'+location.pathname+location.search);
}
/* earn: waitlist (+50 once), feedback (+20 once) via server markers */
if(/[?&]joined=1/.test(location.search)) earnCoins(50,'early access','waitlist');
document.querySelectorAll('[data-award-coins]').forEach(function(el){
  earnCoins(parseInt(el.dataset.awardCoins,10)||0, el.dataset.awardWhy||'bonus', el.dataset.awardKey||null);
});
/* ---------- budget gap: financing + savings goal ---------- */
document.querySelectorAll('.gap').forEach(function(gap){
  var floor=parseFloat(gap.dataset.floor)||0;
  var budget=parseFloat(gap.dataset.budget)||0;
  var rate=parseFloat(gap.dataset.rate)||0.24;
  function monthly(months){
    var r=rate/12;
    return floor*r/(1-Math.pow(1+r,-months));
  }
  var out=gap.querySelector('[data-fin-out]');
  var total=gap.querySelector('[data-fin-total]');
  function paintFin(months){
    if(out) out.textContent='$'+monthly(months).toFixed(2);
    if(total) total.textContent='$'+(monthly(months)*months).toFixed(2)+' total over '+months+' months';
    gap.querySelectorAll('[data-fin-months]').forEach(function(b){ var on=parseInt(b.dataset.finMonths,10)===months; b.classList.toggle('on', on); b.setAttribute('aria-pressed', on?'true':'false'); });
  }
  gap.querySelectorAll('[data-fin-months]').forEach(function(b){
    b.addEventListener('click',function(){ paintFin(parseInt(b.dataset.finMonths,10)); });
  });
  paintFin(6);
  /* savings goal */
  var gkey='savdo_goal:'+(gap.dataset.query||'').toLowerCase();
  var goal=store(gkey)||{saved:budget, weekly:25};
  var savedEl=gap.querySelector('[data-goal-saved]');
  var barEl=gap.querySelector('[data-goal-bar]');
  var weeksEl=gap.querySelector('[data-goal-weeks]');
  function paintGoal(){
    var pct=floor>0?Math.min(100,Math.round(goal.saved/floor*100)):0;
    if(savedEl) savedEl.textContent='$'+Math.round(goal.saved).toLocaleString('en-US');
    if(barEl) barEl.style.width=pct+'%';
    if(weeksEl){
      var left=Math.max(0,floor-goal.saved);
      weeksEl.textContent=left<=0?'Goal reached. Time to haggle.':(Math.ceil(left/goal.weekly)+'');
    }
  }
  gap.querySelectorAll('[data-goal-add]').forEach(function(b){
    b.addEventListener('click',function(){
      goal.saved=Math.min(floor, goal.saved+(parseFloat(b.dataset.goalAdd)||0));
      store(gkey, goal); paintGoal();
      if(goal.saved>=floor) toast(T('js_goal_reached','Savings goal reached'));
    });
  });
  var weeklySel=gap.querySelector('[data-goal-weekly]');
  if(weeklySel) weeklySel.addEventListener('change',function(){
    goal.weekly=parseFloat(weeklySel.value)||25; store(gkey, goal); paintGoal();
  });
  paintGoal();
});
/* ---- V3: scroll reveal ---- */
var revealEls=document.querySelectorAll('.reveal');
if(revealEls.length){
  if(RM||!('IntersectionObserver' in window)){ revealEls.forEach(function(e){e.classList.add('in');}); }
  else{
    var io=new IntersectionObserver(function(entries){
      entries.forEach(function(en){ if(en.isIntersecting){ en.target.classList.add('in'); io.unobserve(en.target); } });
    },{threshold:.12});
    revealEls.forEach(function(e){ io.observe(e); });
  }
}
/* ---- V3: Agent Console ---- */
var agentForm=document.getElementById('agent-form');
if(agentForm){
  var tl=document.getElementById('agent-timeline');
  var resBox=document.getElementById('agent-results');
  var goBtn=document.getElementById('agent-go');
  var catBtns=agentForm.querySelectorAll('[data-agent-cat]');
  var agentCat='phone';
  catBtns.forEach(function(b){ b.addEventListener('click',function(){
    catBtns.forEach(function(x){x.classList.remove('on');x.setAttribute('aria-pressed','false');}); b.classList.add('on'); b.setAttribute('aria-pressed','true'); agentCat=b.dataset.agentCat;
  }); });
  document.querySelectorAll('[data-agent-example]').forEach(function(b){
    b.addEventListener('click',function(){
      document.getElementById('agent-q').value=b.dataset.q||'';
      document.getElementById('agent-budget').value=b.dataset.budget||'';
      var mh=document.getElementById('agent-must');
      if(mh) mh.value=b.dataset.must||'';
      agentCat=b.dataset.agentCat||'phone';
      catBtns.forEach(function(x){ var on=x.dataset.agentCat===agentCat; x.classList.toggle('on', on); x.setAttribute('aria-pressed', on?'true':'false'); });
      updateOnboarding();
      agentForm.requestSubmit();
    });
  });
  /* onboarding progress: 3 steps, done as fields fill */
  function updateOnboarding(){
    var q=document.getElementById('agent-q'), bd=document.getElementById('agent-budget'), mh=document.getElementById('agent-must');
    var steps=[!!(q&&q.value.trim()), !!(bd&&bd.value.trim()&&parseFloat(bd.value)>0), !!(mh&&mh.value.trim())];
    var done=steps.filter(Boolean).length;
    steps.forEach(function(ok,i){
      var el=document.getElementById('ostep-'+(i+1));
      if(el){ el.classList.toggle('done', ok); var n=el.querySelector('.onum'); if(n) n.textContent=ok?'✓':String(i+1); }
    });
    var bar=document.getElementById('obar-fill');
    if(bar) bar.style.width=Math.round(done/3*100)+'%';
    var lbl=document.getElementById('onboard-count');
    if(lbl) lbl.textContent=done+' / 3';
  }
  ['agent-q','agent-budget','agent-must'].forEach(function(id){
    var el=document.getElementById(id);
    if(el){ el.addEventListener('input',updateOnboarding); el.addEventListener('change',updateOnboarding); }
  });
  updateOnboarding();
  function esc(t){ var d=document.createElement('div'); d.textContent=(t==null?'':String(t)); return d.innerHTML; }
  function money(n){ return '$'+Math.round(n).toLocaleString('en-US'); }
  function stepShell(step){
    var el=document.createElement('div'); el.className='tstep active'; el.id='tstep-'+step.n;
    el.setAttribute('aria-current','step');
    el.innerHTML='<div class="tdot" aria-hidden="true">'+step.n+'</div><div class="tbody"><div class="tt">'+esc(step.title)+'</div><div class="td">'+esc(step.detail)+'</div><div class="tdata"></div></div>';
    tl.appendChild(el);
    requestAnimationFrame(function(){ el.classList.add('in'); });
    return el;
  }
  function failRun(msgKey, fallback){
    var last=tl.querySelector('.tstep.active');
    if(last){ last.classList.remove('active'); last.classList.add('err'); last.removeAttribute('aria-current');
      var dot=last.querySelector('.tdot'); if(dot) dot.textContent='!'; }
    var box=document.createElement('div'); box.className='terr'; box.setAttribute('role','alert');
    box.textContent=T(msgKey, fallback);
    var hint=document.createElement('div'); hint.className='terr-hint';
    hint.appendChild(document.createTextNode(T('js_agent_offline_hint','Connection trouble? The cached demo data still works:')+' '));
    var off=document.createElement('a'); off.href='/?demo=offline'; off.textContent=T('js_agent_offline_link','Open cached demo data');
    hint.appendChild(off); box.appendChild(hint);
    tl.appendChild(box);
    goBtn.disabled=false; goBtn.textContent=goBtn.dataset.label||'Start the agent';
    toast(T('js_agent_problem','Agent run hit a problem. Try again.'));
  }
  function renderStepData(step, el){
    var box=el.querySelector('.tdata'); var d=step.data||{};
    if(step.kind==='searching'&&d.sources){
      box.innerHTML=Object.keys(d.sources).map(function(k){ return '<span class="tcount">'+esc(k)+' <b>'+d.sources[k]+'</b></span>'; }).join('');
    }
    if(step.kind==='filtering'){
      var seen=Math.max(1,d.seen||0);
      var rows=[[T('js_seen','Seen'),d.seen||0],[T('js_match','Match'),d.text_match||0]];
      box.innerHTML='<div class="fbars">'+rows.map(function(r){
        return '<div class="fbar-row"><span>'+r[0]+'</span><div class="fbar-track"><div class="fbar-fill" style="width:'+Math.round(r[1]/seen*100)+'%"></div></div><b>'+r[1]+'</b></div>';
      }).join('')+'</div>';
    }
    if(step.kind==='asking'&&(d.questions||[]).length){
      box.innerHTML='<div class="tchat">'+d.questions.slice(0,2).map(function(q){
        return '<div class="tbub bot"><span class="who">'+T('js_savdo_asks','Savdo asks')+'</span>'+esc(q)+'</div>';
      }).join('')+'</div>';
      setTimeout(function(){ box.querySelectorAll('.tbub').forEach(function(b){b.classList.add('in');}); },60);
    }
    if(step.kind==='haggling'){
      var h=(d.haggles||[]).filter(function(x){return x.agreed_price_uzs;})[0]||(d.haggles||[])[0];
      if(h&&h.transcript){
        var lines=h.transcript.filter(function(l){return l[0]==='bot'||l[0]==='seller';}).slice(-6);
        box.innerHTML='<div class="tchat">'+lines.map(function(l){
          return '<div class="tbub '+(l[0]==='bot'?'bot':'seller')+'"><span class="who">'+(l[0]==='bot'?'Savdo':T('js_seller','Seller'))+'</span>'+esc(l[1])+'</div>';
        }).join('')+'</div>';
        box.querySelectorAll('.tbub').forEach(function(b,i){ setTimeout(function(){b.classList.add('in');}, 180*i+60); });
      }
    }
    if(step.kind==='card'&&d.best){
      var c=d.best;
      box.innerHTML='<div class="bestcard"><div style="font-weight:800">'+esc(c.title)+'</div>'
        +'<div class="bp">'+esc(c.agreed_price||'')+' <span class="bsave">'+T('js_saves','saves')+' '+esc(c.savings||'')+'</span></div>'
        +'<div style="color:#57544e;font-size:13.5px">'+T('js_seller_asked','Seller asked')+' '+esc(c.seller_price||'')+' · '+(c.fee_mode==='on'?T('js_commission','What you pay Savdo')+' '+esc(c.commission||''):T('js_only_success','0 so\\'m, partners pay'))+'</div>'
        +(c.risk?'<div style="color:#57544e;font-size:13.5px">'+T('js_risk','Risk check:')+' '+esc(c.risk.level||'low')+' ('+esc(c.risk.score||0)+'/100)</div>':'')
        +((c.why_best||[]).length?'<ul style="margin:6px 0 0 16px;color:#57544e;font-size:13.5px">'+c.why_best.map(function(l){return '<li>'+esc(l)+'</li>';}).join('')+'</ul>':'')
        +(c.url?' <a href="'+esc(c.url)+'" target="_blank" rel="noopener">'+T('proof_open','Open the real listing')+'</a>':'')+'</div>';
      setTimeout(function(){ var b=box.querySelector('.bestcard'); if(b) b.classList.add('in'); },60);
    }
  }
  var shownSteps=0, pollTimer=null, pollFails=0;
  function poll(runId){
    fetch('/api/agent/run/'+runId).then(function(r){return r.json();}).then(function(run){
      pollFails=0;
      var steps=run.steps||[];
      while(shownSteps<steps.length){
        var prev=tl.querySelector('.tstep.active'); if(prev){ prev.classList.remove('active'); prev.classList.add('done'); prev.removeAttribute('aria-current'); }
        var el=stepShell(steps[shownSteps]); renderStepData(steps[shownSteps], el); shownSteps++;
      }
      if(run.status==='error'){ failRun('js_agent_retry','The run stopped here. Nothing was sent to any seller. Press Start the agent to try again.'); return; }
      if(run.status==='done'){
        var last=tl.querySelector('.tstep.active'); if(last){ last.classList.remove('active'); last.classList.add('done'); last.removeAttribute('aria-current'); }
        goBtn.disabled=false; goBtn.textContent=goBtn.dataset.label||'Start the agent';
        earnCoins(5,'search');
        fetch('/agent/results?run='+runId).then(function(r){return r.text();}).then(function(htmlText){
          resBox.innerHTML=htmlText;
          resBox.scrollIntoView({behavior:RM?'auto':'smooth',block:'start'});
          bindDynamicCards(resBox);
        }).catch(function(){ failRun('js_agent_lost','Lost contact with the agent run. Nothing was sent to any seller. Press Start the agent to try again.'); });
        return;
      }
      pollTimer=setTimeout(function(){ poll(runId); }, 450);
    }).catch(function(){
      pollFails++;
      if(pollFails>=20){ failRun('js_agent_lost','Lost contact with the agent run. Nothing was sent to any seller. Press Start the agent to try again.'); return; }
      pollTimer=setTimeout(function(){ poll(runId); }, 900);
    });
  }
  function bindDynamicCards(root){
    root.querySelectorAll('[data-countup]').forEach(function(el){ el.textContent=el.dataset.countup; });
    var gap=root.querySelector('.gap');
    if(gap){
      var out=gap.querySelector('[data-fin-out]');
      var floor0=parseFloat(gap.dataset.floor||'0'); var r0=0.24/12;
      if(out&&floor0) out.textContent='$'+(floor0*r0/(1-Math.pow(1+r0,-6))).toFixed(2)+' / month for 6 months';
      gap.querySelectorAll('[data-fin-months]').forEach(function(b){
        b.addEventListener('click',function(){
          var floor=parseFloat(gap.dataset.floor||'0'); var months=parseInt(b.dataset.finMonths,10)||12;
          var r=0.24/12; var pay=floor*r/(1-Math.pow(1+r,-months));
          if(out) out.textContent='$'+pay.toFixed(2)+' / month for '+months+' months';
          gap.querySelectorAll('[data-fin-months]').forEach(function(x){ var on=parseInt(x.dataset.finMonths,10)===months; x.classList.toggle('on', on); x.setAttribute('aria-pressed', on?'true':'false'); });
        });
      });
    }
  }
  agentForm.addEventListener('submit',function(ev){
    ev.preventDefault();
    var q=document.getElementById('agent-q').value.trim();
    var budget=document.getElementById('agent-budget').value.trim();
    if(!q){ toast(T('js_agent_tell','Tell Savdo what to buy first')); return; }
    tl.innerHTML=''; resBox.innerHTML=''; shownSteps=0; pollFails=0;
    goBtn.disabled=true; goBtn.dataset.label=goBtn.textContent; goBtn.textContent=T('js_agent_working','Agent working…');
    var mustEl=document.getElementById('agent-must');
    var offlineDemo=new URLSearchParams(location.search).get('demo')==='offline';
    fetch('/api/agent/run',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({q:q,budget_usd:budget,category:agentCat,must_haves:mustEl?mustEl.value.trim():'',lang:window.SAVDO_LANG||'en',demo:offlineDemo?'offline':''})})
      .then(function(r){return r.json();})
      .then(function(run){ poll(run.id); })
      .catch(function(){ failRun('js_agent_start_fail','Could not start the agent. Try again.'); });
  });
}
/* ---- pricing calculator: buyer fee 0 in lead-gen mode (FEE_MODE=off) ---- */
(function(){
  var ask=document.getElementById('calc-ask'), agr=document.getElementById('calc-agreed');
  if(!ask||!agr) return;
  var rate=parseFloat(ask.dataset.rate||'12800')||12800;
  var calcBox=document.getElementById('pricing-calc');
  var feeOn=calcBox&&calcBox.dataset.feeMode==='on';
  function fmtUsd(n){ return '$'+n.toLocaleString('en-US',{maximumFractionDigits:2}); }
  function fmtUzs(n){ return Math.round(n).toLocaleString('en-US')+" so'm"; }
  function upd(){
    var a=parseFloat(ask.value)||0, g=parseFloat(agr.value)||0;
    var saved=Math.max(0,a-g);
    var feeUzs=(feeOn&&saved>0)?Math.round(saved*rate*0.1/1000)*1000:0;
    var fee=feeUzs/rate, keep=saved-fee;
    var s=document.getElementById('calc-saved'), f=document.getElementById('calc-fee'), k=document.getElementById('calc-keep'), u=document.getElementById('calc-uzs');
    if(s) s.textContent=fmtUsd(saved);
    if(f) f.textContent=fmtUsd(fee);
    if(k) k.textContent=fmtUsd(keep);
    if(u) u.textContent=T('calc_uzs_in',"In so'm: saved {saved} · you pay Savdo {fee} · you keep {keep}").replace('{saved}',fmtUzs(saved*rate)).replace('{fee}',fmtUzs(feeUzs)).replace('{keep}',fmtUzs(keep*rate))+(saved<=0?' · '+T('calc_no_sav','no savings yet'):'');
  }
  ask.addEventListener('input',upd); agr.addEventListener('input',upd); upd();
})();
/* ---- waitlist: fetch submit with inline result, form fallback stays ---- */
(function(){
  var form=document.getElementById('waitlist-form');
  if(!form) return;
  var msg=document.getElementById('waitlist-msg'), btn=document.getElementById('waitlist-btn'), cnt=document.getElementById('waitlist-count');
  form.addEventListener('submit',function(ev){
    ev.preventDefault();
    var data={};
    form.querySelectorAll('input,select').forEach(function(el){ if(el.name) data[el.name]=el.value; });
    if(btn){ btn.disabled=true; btn.dataset.label=btn.textContent; btn.textContent=btn.dataset.busy||'Joining\u2026'; }
    fetch('/api/waitlist',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})
      .then(function(r){ return r.json().then(function(j){ return {ok:r.ok,j:j}; }); })
      .then(function(res){
        if(btn){ btn.disabled=false; btn.textContent=btn.dataset.label||T('join_btn','Join the list'); }
        if(!msg) return;
        msg.className='form-msg on '+(res.ok?'ok':'err');
        if(res.ok){
          msg.textContent=res.j.added?(T('joined','You are on the list. Thank you! +50 Savdo Coins added.')+' '+(res.j.invite_code?(T('js_invite_code','Your invite code:')+' '+res.j.invite_code+'. '):'')+(res.j.stored||'')+' '+T('js_stored','stored.')):(T('already','That contact is already on the list.')+' '+(res.j.stored||'')+' '+T('js_stored','stored.'));
          if(cnt&&res.j.stored!=null) cnt.textContent=res.j.stored;
          if(res.j.added) earnCoins(50,'early access','waitlist');
          form.reset();
        }else{
          msg.textContent=(res.j&&res.j.error)||T('wl_invalid','That contact did not validate. Use a Telegram @username, an email, or a phone like +998 90 *** ** 67.');
        }
      })
      .catch(function(){
        if(btn){ btn.disabled=false; btn.textContent=btn.dataset.label||T('join_btn','Join the list'); }
        if(msg){ msg.className='form-msg on err'; msg.textContent=T('js_server_fail','Could not reach the server. Please try again.'); }
      });
  });
})();
/* ---- live activity strip: poll /api/activity every 20s ---- */
var actStrip=document.getElementById('activity-strip');
if(actStrip){
  function actEsc(t){ var d=document.createElement('div'); d.textContent=(t==null?'':String(t)); return d.innerHTML; }
  function actRel(age){
    if(age==null) return '';
    if(age<60) return T('js_act_just_now','just now');
    if(age<3600) return T('js_act_min_ago','{n} min ago').replace('{n}',Math.floor(age/60));
    if(age<86400) return T('js_act_h_ago','{n} h ago').replace('{n}',Math.floor(age/3600));
    return T('js_act_d_ago','{n} d ago').replace('{n}',Math.floor(age/86400));
  }
  function actMoney(n){ return '$'+Math.round(n||0).toLocaleString('en-US'); }
  function renderActivity(data){
    var rows=[];
    var pipe=data&&data.pipeline;
    if(pipe){
      rows.push('<div class="act-row act-pipe"><span class="act-dot" aria-hidden="true"></span><div>'
        +'<strong>'+actEsc(pipe.analyzed)+' '+T('js_act_listings','real listings analyzed')+'</strong> · '
        +actMoney(pipe.total_savings_usd)+' '+T('js_act_sim_savings','simulated savings')+' · '+T('js_act_queue','outreach queue ready')+' ('
        +actEsc(pipe.queue_ready)+')'
        +'<span class="act-when">'+T('js_act_pipeline','pipeline run')+' '+actEsc(pipe.generated_label||pipe.generated_at||'')+'</span></div></div>');
    }
    ((data&&data.runs)||[]).forEach(function(run){
      var f=run.funnel||{};
      var savings=run.best_savings_usd?(' · '+T('js_act_best_saving','best saving')+' '+actMoney(run.best_savings_usd)):'';
      var age=(run.finished_at)?Math.max(0,Math.round(Date.now()/1000-run.finished_at)):run.age_s;
      rows.push('<div class="act-row"><span class="act-dot" aria-hidden="true"></span><div>'
        +'<strong>'+actEsc(run.summary||run.query||T('js_act_agent_run','Agent run'))+'</strong> · '
        +actEsc(f.seen||0)+' '+T('js_act_seen','seen')+' → '+actEsc(f.text_match||0)+' '+T('js_act_matched','matched')+' → '
        +actEsc(f.agreed||0)+' '+T('js_act_deals','deals')+savings
        +'<span class="act-when">'+actEsc(actRel(age))+'</span></div></div>');
    });
    if(!rows.length){
      rows.push('<div class="act-row act-empty"><span class="act-dot" aria-hidden="true"></span>'
        +'<div>'+T('js_act_empty','Run the agent to see live activity here. Every run above is a real run on real listings.')+'</div></div>');
    }
    actStrip.innerHTML=rows.join('');
  }
  function pollActivity(){
    fetch('/api/activity').then(function(r){return r.json();}).then(renderActivity).catch(function(){});
  }
  pollActivity();
  setInterval(pollActivity, 20000);
}
/* home haggle replay (Cobalt) */
var replayBtn=document.getElementById('replay-play');
if(replayBtn){
  var rchat=document.getElementById('replay-chat');
  var rrows=rchat?Array.prototype.slice.call(rchat.querySelectorAll('.msgrow,.bubble.system')):[];
  function playReplay(){
    rrows.forEach(function(r){ r.classList.add('hidden-msg'); });
    var i=0;
    function next(){
      if(i>=rrows.length) return;
      rrows[i].classList.remove('hidden-msg'); i++; setTimeout(next, RM?60:620);
    }
    next();
  }
  replayBtn.addEventListener('click',playReplay);
  playReplay();
}
/* counters count-up */
document.querySelectorAll('[data-countup]').forEach(function(el){
  var target=parseInt(el.dataset.countup,10)||0;
  if(RM||target===0){ el.textContent=target; return; }
  var start=null;
  function tick(ts){
    if(!start) start=ts;
    var p=Math.min(1,(ts-start)/900);
    el.textContent=Math.round(target*p);
    if(p<1) requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);
});
})();
</script>
"""


CSS = _min_css(CSS)


def logo_svg(size: int = 34) -> str:
    return (
        f"<svg width='{size}' height='{size}' viewBox='0 0 40 40' aria-hidden='true' focusable='false'>"
        "<rect width='40' height='40' rx='10' fill='#e03124'/>"
        "<path d='M12 26c2 2.4 4.6 3.4 7.6 3.4 4.4 0 7.4-2.2 7.4-5.6 0-3-2-4.4-6.2-5.4-2.9-.7-4-1.4-4-2.9 0-1.5 1.4-2.5 3.5-2.5 2 0 3.9.8 5.6 2.3l2.2-2.8C25.8 10.4 23 9.2 20.2 9.2c-4.3 0-7.2 2.2-7.2 5.6 0 3 1.9 4.5 6 5.5 3 .7 4.1 1.5 4.1 3 0 1.6-1.5 2.7-3.8 2.7-2.2 0-4.2-1-6-2.9z' fill='#fff'/></svg>"
    )


_ICONS = {
    "request": "<path d='M6 3h12v18l-3-2-3 2-3-2-3 2z' fill='none' stroke='#e03124' stroke-width='1.8' stroke-linejoin='round'/><path d='M9 8h6M9 12h6' stroke='#e03124' stroke-width='1.8' stroke-linecap='round'/>",
    "monitor": "<circle cx='11' cy='11' r='6.5' fill='none' stroke='#e03124' stroke-width='1.8'/><path d='M16 16l4.5 4.5' stroke='#e03124' stroke-width='1.8' stroke-linecap='round'/><path d='M8.5 11h5M11 8.5v5' stroke='#e03124' stroke-width='1.8' stroke-linecap='round'/>",
    "filter": "<path d='M4 5h16l-6.2 7.2V19l-3.6-1.8v-5z' fill='none' stroke='#e03124' stroke-width='1.8' stroke-linejoin='round'/>",
    "haggle": "<path d='M4 6a2 2 0 012-2h12a2 2 0 012 2v7a2 2 0 01-2 2H9l-5 4z' fill='none' stroke='#e03124' stroke-width='1.8' stroke-linejoin='round'/><path d='M8 9.5h8M8 12.5h5' stroke='#e03124' stroke-width='1.8' stroke-linecap='round'/>",
    "card": "<rect x='3.5' y='6' width='17' height='13' rx='2.5' fill='none' stroke='#e03124' stroke-width='1.8'/><path d='M3.5 10h17M7 15.5h5' stroke='#e03124' stroke-width='1.8' stroke-linecap='round'/>",
    "shield": "<path d='M12 3l7 3v5c0 4.6-3 8.2-7 10-4-1.8-7-5.4-7-10V6z' fill='none' stroke='#0e7c4f' stroke-width='1.8' stroke-linejoin='round'/><path d='M9 12l2.2 2.2L15.5 10' stroke='#0e7c4f' stroke-width='1.8' fill='none' stroke-linecap='round'/>",
    "flag": "<path d='M6 21V4m0 1h11l-2.5 3.5L17 12H6' fill='none' stroke='#0e7c4f' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'/>",
    "coin": "<circle cx='12' cy='12' r='8.5' fill='none' stroke='#0e7c4f' stroke-width='1.8'/><path d='M12 7v10M15 9.2c-.7-1-1.7-1.4-3-1.4-1.7 0-2.9.9-2.9 2.1 0 2.8 5.9 1.6 5.9 4 0 1.2-1.3 2.1-3 2.1-1.4 0-2.5-.6-3.2-1.7' fill='none' stroke='#0e7c4f' stroke-width='1.8' stroke-linecap='round'/>",
    "hand": "<path d='M8 12V6.5a1.6 1.6 0 013.2 0V5a1.6 1.6 0 013.2 0v1a1.6 1.6 0 013.2 0v6c0 4.4-2.8 8-7 8S5 17.4 4 14.4L2.6 10c-.3-1 .3-1.9 1.2-2 .7-.1 1.3.3 1.7 1L6.5 11' fill='none' stroke='#0e7c4f' stroke-width='1.7' stroke-linecap='round' stroke-linejoin='round' transform='translate(1.5,1)'/>",
}


def icon(name: str, size: int = 24) -> str:
    body = _ICONS.get(name, "")
    return f"<svg width='{size}' height='{size}' viewBox='0 0 24 24' aria-hidden='true'>{body}</svg>"


def how_it_works(s: dict) -> str:
    steps = [
        ("request", s.get("step1_t", "Request"), s.get("step1_d", "Describe the car or phone once: model, year, mileage, paint, budget."),
         "«Cobalt, 2019–2022, avtomat, ≤80 ming km, ≤120 mln»"),
        ("monitor", s.get("step2_t", "Monitoring"), s.get("step2_d", "Savdo watches Telegram channels and OLX around the clock and sees new posts in seconds."),
         s.get("step2_ex", "New post in a channel: Savdo sees it instantly")),
        ("filter", s.get("step3_t", "Filter"), s.get("step3_d", "Characteristics are checked against your request. Anything missing is asked from the seller; a mismatch exits before haggling."),
         "«Probegi qancha? Kraska bormi?»"),
        ("haggle", s.get("step4_t", "Haggle"), s.get("step4_d", "Savdo writes first and negotiates in Uzbek or Russian, never above your budget. The cap is code, not a prompt."),
         "«125 mln? 110 bersangiz, bugun kelaman»"),
        ("card", s.get("step5_t", "Card"), s.get("step5_d", "You get a short list of cards: characteristics, price before and after, savings, seller contact."),
         "Cobalt 2021 · 45 ming km · 125 → 112 mln"),
    ]
    out = f"<section class='block' id='how'><h2>{html.escape(s.get('how_title', 'How it works'))}</h2>"
    out += f"<p class='sec-sub'>{html.escape(s.get('how_sub', 'Five steps. You describe it once; search, checks and haggling run without you.'))}</p><div class='steps'>"
    for i, (ic, title, desc, ex) in enumerate(steps, 1):
        out += (
            f"<div class='step p{i}'><span class='num'>0{i}</span><div class='ic'>{icon(ic)}</div>"
            f"<h3>{html.escape(title)}</h3><p>{html.escape(desc)}</p>"
            f"<span class='ex'>{html.escape(ex)}</span></div>"
        )
    out += "</div></section>"
    return out


def hero_art() -> str:
    """Playful inline illustration: shopper, phone, car, price tag."""
    return (
        "<div class='hero-art' aria-hidden='true'><svg viewBox='0 0 520 150'>"
        "<circle cx='90' cy='70' r='46' fill='#ffe9e6'/>"
        "<circle cx='430' cy='60' r='38' fill='#eef6ff'/>"
        "<circle cx='265' cy='38' r='20' fill='#fdf6e3'/>"
        "<rect x='52' y='42' width='52' height='88' rx='12' fill='#fff' stroke='#e2dfd8' stroke-width='2'/>"
        "<rect x='60' y='56' width='36' height='52' rx='6' fill='#cfe0ee'/>"
        "<circle cx='72' cy='68' r='5' fill='#e03124'/><circle cx='86' cy='68' r='5' fill='#d8d3ca'/>"
        "<rect x='64' y='82' width='28' height='5' rx='2.5' fill='#d8d3ca'/><rect x='64' y='92' width='20' height='5' rx='2.5' fill='#d8d3ca'/>"
        "<path d='M160 108c7-17 19-25 35-27l15-10c3.5-2.5 8-3.5 13-3.5h19c7 0 12 2.5 16 7.5l8 10c10 2 17 7 18.5 14.5l1 8.5H158z' fill='#fff' stroke='#c4bfb4' stroke-width='2'/>"
        "<circle cx='188' cy='111' r='9' fill='#fff' stroke='#9c978c' stroke-width='3'/><circle cx='258' cy='111' r='9' fill='#fff' stroke='#9c978c' stroke-width='3'/>"
        "<path d='M202 82l12-8.5h17l8.5 8.5z' fill='#cfe0ee'/><rect x='268' y='94' width='12' height='5' rx='2.5' fill='#e03124'/>"
        "<path d='M318 52h66l-8 14 8 14h-66z' fill='#e03124'/>"
        "<text x='330' y='72' font-size='14' font-weight='800' fill='#fff'>-13 mln</text>"
        "<circle cx='448' cy='58' r='24' fill='#f5b301'/><circle cx='448' cy='58' r='18' fill='#ffd34d'/>"
        "<text x='448' y='66' text-anchor='middle' font-size='19' font-weight='900' fill='#7a5200'>S</text>"
        "<path d='M120 30c6-8 18-8 24 0M376 108c6-8 18-8 24 0' stroke='#e03124' stroke-width='3' fill='none' stroke-linecap='round'/>"
        "</svg></div>"
    )


def coins_section(s: dict, community_coins: int = 0) -> str:
    earn = [
        ("+5", s.get("coins_earn_search", "Run a search")),
        ("+10", s.get("coins_earn_haggle", "Open a haggle")),
        ("+50", s.get("coins_earn_waitlist", "Join early access")),
        ("+20", s.get("coins_earn_feedback", "Give feedback")),
    ]
    earn_html = "".join(f"<div class='ce'><b>{v}</b><span>{html.escape(t)}</span></div>" for v, t in earn)
    return (
        f"<section class='block' id='coins'><h2>{html.escape(s.get('coins_title', 'Savdo Coins'))}</h2>"
        f"<p class='sec-sub'>{html.escape(s.get('coins_sub', 'Earn coins while you shop.'))}</p>"
        "<div class='coins-card'><div class='coins-top'>"
        "<div class='coin-badge' aria-hidden='true'>S</div>"
        f"<div><div class='coins-balance'><span data-coins-balance>0</span></div>"
        f"<span style='color:var(--muted);font-size:13.5px'>{html.escape(s.get('coins_balance', 'Your coins'))}</span></div>"
        f"<div style='margin-left:auto;text-align:right'><span class='coins-level' data-coins-level>Starter</span>"
        f"<div style='color:var(--muted);font-size:13px;margin-top:6px' data-coins-next>50 coins to Hunter</div></div></div>"
        "<div class='coins-progress'><i data-coins-bar style='width:4%'></i></div>"
        f"<div class='coins-earn'>{earn_html}</div>"
        f"<p class='meta' style='margin:14px 0 0'><strong style='color:var(--text)'>{community_coins}</strong> "
        f"{html.escape(s.get('coins_community', 'coins earned by shoppers'))} · {html.escape(s.get('coins_note', 'Coins are points in this version.'))}</p>"
        "</div></section>"
    )


def _fin_monthly(principal: float, months: int, annual_rate: float = 0.24) -> float:
    r = annual_rate / 12
    if r <= 0:
        return principal / months
    return principal * r / (1 - (1 + r) ** -months)


def budget_gap_html(s: dict, query: str, budget_usd: float, floor_usd: float,
                    alternatives: list, haggle_url_for) -> str:
    """Friendly panel when the budget is below the market floor."""
    gap = max(0.0, floor_usd - budget_usd)
    alt_rows = ""
    for r in alternatives[:3]:
        caution = (
            f" <span class='note warn' style='font-size:11px'>{html.escape(s.get('gap_verify', 'verify full price'))}</span>"
            if r.get("caution") else ""
        )
        alt_rows += (
            "<div class='gap-alt'>"
            f"<a href='{html.escape(r.get('url') or '#', quote=True)}' target='_blank' rel='noopener'>{html.escape(r['title'][:44])}</a>"
            f"<b>${r['price_usd']:,.0f}</b>{caution}</div>"
        )
    if not alt_rows:
        alt_rows = f"<p>{html.escape(s.get('gap_no_close', 'No close options right now. Try the similar model below.'))}</p>"
    downgrade = _downgrade_query(query)
    downgrade_html = ""
    if downgrade and downgrade.lower() != query.lower():
        from urllib.parse import quote_plus as _qp
        downgrade_html = (
            f"<p><a class='buy' style='display:inline-flex;padding:11px 16px;border-radius:999px;text-decoration:none;font-weight:750' "
            f"href='/search?q={_qp(downgrade)}&budget={int(budget_usd)}'>{html.escape(s.get('gap_try_model', 'Try a similar model'))}: {html.escape(downgrade)}</a></p>"
        )
    return (
        f"<section class='gap' data-floor='{floor_usd:.2f}' data-budget='{budget_usd:.2f}' "
        f"data-rate='0.24' data-query='{html.escape(query, quote=True)}' aria-label='{html.escape(s.get('gap_title', 'Budget helper'), quote=True)}'>"
        f"<h2>{html.escape(s.get('gap_title', 'Your budget is below the market floor'))}</h2>"
        f"<p class='meta' style='margin:0'>{html.escape(s.get('gap_haggle_note', 'Savdo can still haggle on the closest options.'))}</p>"
        "<div class='gap-grid'>"
        f"<div class='cell'><b>${floor_usd:,.0f}</b><span>{html.escape(s.get('gap_floor', 'Cheapest realistic price right now'))}</span></div>"
        f"<div class='cell'><b>${budget_usd:,.0f}</b><span>{html.escape(s.get('gap_yours', 'Your budget'))}</span></div>"
        f"<div class='cell miss'><b>${gap:,.0f}</b><span>{html.escape(s.get('gap_missing', 'You are short by'))}</span></div>"
        "</div>"
        f"<h3 style='margin:6px 0 0'>{html.escape(s.get('gap_options', 'Three ways forward'))}</h3>"
        "<div class='gap-cols'>"
        f"<div class='gap-col'><h3>1 · {html.escape(s.get('gap_alt', 'Closest real options'))}</h3>{alt_rows}{downgrade_html}</div>"
        f"<div class='gap-col'><h3>2 · {html.escape(s.get('gap_fin_title', 'Pay in parts (example)'))}</h3>"
        f"<div class='fin-btns' role='group' aria-label='{html.escape(s.get('gap_fin_months', 'Months'), quote=True)}'>"
        "<button type='button' data-fin-months='3' aria-pressed='false'>3</button>"
        "<button type='button' data-fin-months='6' class='on' aria-pressed='true'>6</button>"
        "<button type='button' data-fin-months='12' aria-pressed='false'>12</button></div>"
        f"<div class='fin-out' data-fin-out>${_fin_monthly(floor_usd, 6):,.2f} / month</div><p data-fin-total></p>"
        f"<p>{html.escape(s.get('gap_fin_note', 'Example only.'))}</p></div>"
        f"<div class='gap-col'><h3>3 · {html.escape(s.get('gap_goal_title', 'Save up for it'))}</h3>"
        f"<p>{html.escape(s.get('gap_goal_have', 'You have'))}: <strong data-goal-saved>${budget_usd:,.0f}</strong> · "
        f"{html.escape(s.get('gap_goal_need', 'Goal'))}: <strong>${floor_usd:,.0f}</strong></p>"
        "<div class='goalbar'><i data-goal-bar style='width:0%'></i></div>"
        f"<p><span data-goal-weeks></span> {html.escape(s.get('gap_goal_weeks2', 'weeks'))} "
        f"<select data-goal-weekly aria-label='{html.escape(s.get('gap_goal_weekly', 'Save per week'), quote=True)}' style='font-size:15px;padding:10px;border-radius:9px;border:1.5px solid var(--border);min-height:44px;background:#fff;color:var(--text);font-family:inherit'>"
        "<option value='10'>$10/week</option><option value='25' selected>$25/week</option>"
        "<option value='50'>$50/week</option><option value='100'>$100/week</option></select></p>"
        "<div class='goal-btns'>"
        f"<button type='button' data-goal-add='10'>{html.escape(s.get('gap_goal_add', 'Add'))} $10</button>"
        f"<button type='button' data-goal-add='25'>{html.escape(s.get('gap_goal_add', 'Add'))} $25</button>"
        f"<button type='button' data-goal-add='50'>{html.escape(s.get('gap_goal_add', 'Add'))} $50</button>"
        "</div></div></div></section>"
    )


def _downgrade_query(query: str) -> str:
    """Suggest a cheaper sibling model: drop Pro Max / Pro, or step down a number."""
    import re as _re

    q = query.strip()
    for suffix in ("Pro Max", "Pro", "Max", "Ultra", "Plus"):
        if q.lower().endswith(suffix.lower()):
            return q[: -len(suffix)].strip()
    m = _re.search(r"(\d{2})\b", q)
    if m:
        n = int(m.group(1))
        if n > 10:
            return q[: m.start()] + str(n - 1) + q[m.end():]
    return ""


def funnel_viz(funnel: dict, lang: str = "en") -> str:
    from i18n import get_strings

    s = get_strings(lang)
    steps = [
        ("seen", s.get("fun_seen", "New listings seen")),
        ("text_match", s.get("fun_match", "Match by text")),
        ("confirmed", s.get("fun_confirmed", "Confirmed with seller")),
        ("agreed", s.get("fun_agreed", "Agreed within budget")),
    ]
    seen = max(1, int(funnel.get("seen", 0) or 0))
    out = f"<div class='funnel' role='group' aria-label='{html.escape(s.get('a11y_funnel', 'Request funnel'), quote=True)}'>"
    for key, label in steps:
        val = int(funnel.get(key, 0) or 0)
        pct = max(3, round(val / seen * 100)) if val else 3
        out += (
            f"<div class='fstep'><b data-countup='{val}'>{val}</b><span>{label}</span>"
            f"<div class='fbar'><i style='--w:{pct}%'></i></div></div>"
        )
    return out + "</div>"


def _art_model(title: str) -> str:
    words = [w for w in (title or "").replace("/", " ").split() if w.strip(".,")]
    return " ".join(words[:3]) or "Savdo pick"


def card_art(category: str, title: str) -> str:
    """Designed card header: gradient + big model type + category art."""
    t = (title or "").lower()
    if category == "car" or any(k in t for k in ("cobalt", "bmw", "nexia", "lacetti", "spark", "malibu", "gentra", "matiz", "damas")):
        kind = "car"
    elif category == "rent" or any(k in t for k in ("kvartira", "ijara", "квартир", "аренд", "xona")):
        kind = "rent"
    else:
        kind = "phone"
    model = html.escape(_art_model(title))
    return _card_art_inner(kind, title, model)


def _card_art_inner(kind: str, title: str, model: str) -> str:
    t = (title or "").lower()
    if kind == "car" or any(k in t for k in ("cobalt", "bmw", "nexia", "lacetti", "spark", "malibu", "gentra", "matiz", "damas")):
        art = ("<svg width='190' height='92' viewBox='0 0 190 92' aria-hidden='true'>"
               "<path d='M22 62c8-20 22-30 42-32l18-12c4-3 9-4 15-4h22c8 0 14 3 19 9l10 12c12 2 20 8 22 17l1 10H20z' fill='#e9e5de' stroke='#c4bfb4' stroke-width='2'/>"
               "<circle cx='55' cy='66' r='11' fill='#ffffff' stroke='#9c978c' stroke-width='3'/><circle cx='140' cy='66' r='11' fill='#ffffff' stroke='#9c978c' stroke-width='3'/>"
               "<path d='M70 32l14-10h20l10 10z' fill='#cfe0ee'/><rect x='150' y='46' width='14' height='6' rx='3' fill='#e03124'/></svg>")
    elif kind == "rent" or any(k in t for k in ("kvartira", "ijara", "квартир", "аренд", "xona")):
        art = ("<svg width='150' height='100' viewBox='0 0 150 100' aria-hidden='true'>"
               "<path d='M25 48L75 14l50 34' fill='none' stroke='#9c978c' stroke-width='4' stroke-linecap='round'/>"
               "<rect x='38' y='48' width='74' height='42' rx='4' fill='#e9e5de' stroke='#c4bfb4' stroke-width='2'/>"
               "<rect x='66' y='64' width='18' height='26' rx='3' fill='#e03124'/><rect x='46' y='58' width='12' height='12' fill='#cfe0ee'/><rect x='94' y='58' width='12' height='12' fill='#cfe0ee'/></svg>")
    else:
        art = ("<svg width='76' height='120' viewBox='0 0 76 120' aria-hidden='true'>"
               "<rect x='8' y='6' width='60' height='108' rx='12' fill='#e9e5de' stroke='#c4bfb4' stroke-width='2'/>"
               "<rect x='15' y='20' width='46' height='78' rx='5' fill='#cfe0ee'/>"
               "<circle cx='30' cy='34' r='6' fill='#e03124'/><circle cx='46' cy='34' r='6' fill='#d8d3ca'/>"
               "<rect x='20' y='52' width='36' height='6' rx='3' fill='#d8d3ca'/><rect x='20' y='64' width='26' height='6' rx='3' fill='#d8d3ca'/>"
               "<rect x='30' y='104' width='16' height='4' rx='2' fill='#9c978c'/></svg>")
    return f"<div class='art {kind}'><span class='art-model'>{model}</span>{art}</div>"
