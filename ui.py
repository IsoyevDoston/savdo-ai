"""Savdo AI design system: dark premium theme matching the pitch deck.

Charcoal surfaces (#232323 / #2b2b2b), red accent, white type.
Everything is inline (no external assets) so pages stay fast and
work offline. web.py imports CSS/JS and the component helpers here.
"""

from __future__ import annotations

import html

CSS = """
:root{
  --bg:#161616; --bg2:#1c1c1c; --surface:#232323; --surface2:#2b2b2b;
  --surface3:#333333; --border:#3a3a3a; --border-soft:#2f2f2f;
  --text:#f5f5f4; --muted:#a8a29e; --faint:#78716c;
  --red:#e03124; --red-dark:#b91c1c; --red-soft:rgba(224,49,36,.14);
  --green:#2fbf71; --green-soft:rgba(47,191,113,.13);
  --amber:#f5a623; --amber-soft:rgba(245,166,35,.13);
  --radius:18px; --radius-s:12px;
  --shadow:0 10px 30px rgba(0,0,0,.35);
  --shadow-s:0 4px 14px rgba(0,0,0,.28);
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Inter,Roboto,'Helvetica Neue',Arial,sans-serif;margin:0;background:radial-gradient(1100px 520px at 85% -80px,rgba(224,49,36,.13),transparent 60%),radial-gradient(800px 420px at -10% 240px,rgba(245,166,35,.05),transparent 55%),linear-gradient(180deg,var(--bg2),var(--bg) 420px);color:var(--text);-webkit-font-smoothing:antialiased;line-height:1.5}
a{color:#ff6b5e}
:focus-visible{outline:2px solid var(--red);outline-offset:2px;border-radius:6px}
.wrap{max-width:1180px;margin:0 auto;padding:0 20px 70px}
.wrap-narrow{max-width:920px}
/* ---------- nav ---------- */
nav.top{position:sticky;top:0;z-index:60;backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px);background:rgba(22,22,22,.82);border-bottom:1px solid var(--border-soft)}
.nav-in{max-width:1180px;margin:0 auto;padding:12px 20px;display:flex;align-items:center;gap:22px}
.logo{display:flex;align-items:center;gap:10px;white-space:nowrap;flex:0 0 auto;text-decoration:none;color:var(--text);font-weight:800;font-size:19px;letter-spacing:-.3px}
.logo svg{display:block}
.logo .ai{color:var(--red)}
.nav-links{display:flex;gap:4px;margin-left:8px}
.nav-links a{color:var(--muted);text-decoration:none;font-weight:600;font-size:14.5px;padding:8px 11px;border-radius:9px;transition:color .15s,background .15s}
.nav-links a:hover{color:var(--text);background:var(--surface2)}
.nav-links a.on{color:var(--text)}
.nav-right{margin-left:auto;display:flex;align-items:center;gap:10px}
.langs{display:flex;gap:2px;background:var(--surface2);border:1px solid var(--border);border-radius:999px;padding:3px}
.langs a{color:var(--muted);text-decoration:none;font-size:12.5px;font-weight:700;padding:5px 10px;border-radius:999px}
.langs a.on{background:var(--red);color:#fff}
.cur-toggle{display:flex;gap:2px;background:var(--surface2);border:1px solid var(--border);border-radius:999px;padding:3px}
.cur-toggle button{background:none;border:0;color:var(--muted);font-size:12.5px;font-weight:700;padding:5px 10px;border-radius:999px;cursor:pointer;font-family:inherit}
.cur-toggle button.on{background:var(--text);color:#171717}
.cta{background:var(--red);color:#fff!important;text-decoration:none;font-weight:700;font-size:14.5px;padding:10px 18px;border-radius:11px;box-shadow:0 6px 18px rgba(224,49,36,.35);transition:transform .12s,background .15s;white-space:nowrap}
.cta:hover{background:#c92a1e;transform:translateY(-1px)}
/* ---------- hero ---------- */
.hero{padding:52px 0 8px;text-align:center}
.eyebrow{display:inline-flex;align-items:center;gap:8px;background:var(--surface2);border:1px solid var(--border);border-radius:999px;padding:6px 14px;font-size:12.5px;font-weight:700;color:var(--muted);letter-spacing:.4px;text-transform:uppercase}
.eyebrow .dot{width:7px;height:7px;border-radius:50%;background:var(--green);box-shadow:0 0 0 3px var(--green-soft)}
h1{font-size:clamp(38px,6vw,62px);line-height:1.05;margin:20px auto 14px;letter-spacing:-1.5px;font-weight:850;max-width:820px}
h1 .accent{color:var(--red)}
.promise{color:var(--muted);font-size:clamp(16px,2.2vw,19px);line-height:1.55;max-width:680px;margin:0 auto 8px}
.hero-sub{color:var(--faint);font-size:14px;margin:0 auto}
.pagehead{padding:34px 0 4px}
.pagehead h1{font-size:clamp(30px,4.4vw,42px);margin:10px 0 8px;text-align:left}
.pagehead .promise{text-align:left;margin:0}
/* ---------- console / forms ---------- */
.console{background:linear-gradient(180deg,var(--surface2),var(--surface));border:1px solid var(--border);border-radius:22px;padding:20px;margin:28px auto 0;max-width:920px;box-shadow:var(--shadow);text-align:left}
.tabs{display:flex;gap:8px;flex-wrap:wrap;margin:0 0 16px}
.tab{background:var(--surface3);border:1px solid var(--border);border-radius:999px;padding:10px 20px;font-size:15px;font-weight:700;cursor:pointer;color:var(--muted);font-family:inherit;min-height:44px;transition:all .15s}
.tab:hover{color:var(--text)}
.tab.on{background:var(--red);border-color:var(--red);color:#fff;box-shadow:0 6px 16px rgba(224,49,36,.3)}
.fgrid{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}
.fgrid label{font-size:12.5px;font-weight:600;color:var(--muted);display:flex;flex-direction:column;gap:6px;letter-spacing:.2px}
.fgrid input,.fgrid select{font-size:15.5px;padding:12px 13px;border:1px solid var(--border);border-radius:11px;width:100%;background:#1a1a1a;color:var(--text);font-family:inherit;min-height:46px}
.fgrid input:focus,.fgrid select:focus{border-color:var(--red);outline:none;box-shadow:0 0 0 3px var(--red-soft)}
.go{background:var(--red);color:#fff;border:0;border-radius:12px;padding:15px 26px;font-size:16.5px;font-weight:800;cursor:pointer;width:100%;margin-top:16px;font-family:inherit;box-shadow:0 8px 22px rgba(224,49,36,.32);transition:transform .12s,background .15s;min-height:52px}
.go:hover{background:#c92a1e;transform:translateY(-1px)}
.go[disabled]{background:var(--surface3);color:var(--muted);cursor:wait;box-shadow:none}
.filters-toggle{display:none;width:100%;background:var(--surface3);border:1px solid var(--border);color:var(--text);border-radius:11px;padding:12px;font-weight:700;font-size:14.5px;cursor:pointer;font-family:inherit;margin-bottom:12px;min-height:44px}
.quickrow{display:flex;gap:10px;margin-top:16px;flex-wrap:wrap}
.quickrow .grow{flex:1 1 240px}
.quickrow label{font-size:12.5px;font-weight:600;color:var(--muted);display:flex;flex-direction:column;gap:6px}
.quickrow input{font-size:15.5px;padding:12px 13px;border:1px solid var(--border);border-radius:11px;background:#1a1a1a;color:var(--text);font-family:inherit;min-height:46px;width:100%}
.quickrow input:focus{border-color:var(--red);outline:none;box-shadow:0 0 0 3px var(--red-soft)}
.quickrow button{align-self:flex-end;background:var(--text);color:#171717;border:0;border-radius:11px;padding:13px 24px;font-size:15.5px;font-weight:800;cursor:pointer;font-family:inherit;min-height:46px}
.quickrow button[disabled]{opacity:.6;cursor:wait}
.console-note{color:var(--faint);font-size:13px;margin:12px 2px 0;text-align:center}
.chips{margin:16px auto 0;display:flex;gap:8px;flex-wrap:wrap;align-items:center;justify-content:center;max-width:920px}
.chips .lbl{font-size:13px;color:var(--faint);font-weight:600}
.chip{background:var(--surface2);border:1px solid var(--border);border-radius:999px;padding:9px 16px;font-size:13.5px;cursor:pointer;color:var(--muted);font-family:inherit;font-weight:600;min-height:40px;transition:all .15s}
.chip:hover{border-color:var(--red);color:var(--text)}
.chip.hist{border-style:dashed}
/* ---------- stats strip ---------- */
.stats{display:flex;gap:12px;flex-wrap:wrap;justify-content:center;margin:26px auto 0;max-width:920px}
.stat{background:var(--surface);border:1px solid var(--border-soft);border-radius:16px;padding:14px 20px;min-width:150px;flex:1 1 150px;text-align:center}
.stat b{display:block;font-size:28px;font-weight:850;letter-spacing:-.5px}
.stat span{color:var(--muted);font-size:13px}
.sources{display:flex;gap:16px;flex-wrap:wrap;justify-content:center;margin:14px auto 0;font-size:13.5px;color:var(--muted)}
.sources .src{display:inline-flex;align-items:center;gap:7px}
.sdot{width:9px;height:9px;border-radius:50%;display:inline-block}
.sdot.live{background:var(--green);box-shadow:0 0 0 3px var(--green-soft)}
.sdot.warn{background:var(--amber);box-shadow:0 0 0 3px var(--amber-soft)}
/* ---------- sections ---------- */
section.block{margin-top:64px}
h2{font-size:clamp(24px,3.4vw,32px);letter-spacing:-.6px;margin:0 0 8px;font-weight:800}
.sec-sub{color:var(--muted);margin:0 0 22px;font-size:15.5px;max-width:720px}
.steps{display:grid;grid-template-columns:repeat(5,1fr);gap:14px;position:relative}
.step{background:var(--surface);border:1px solid var(--border-soft);border-radius:var(--radius);padding:20px 16px;position:relative}
.step .ic{width:46px;height:46px;border-radius:13px;background:var(--red-soft);display:flex;align-items:center;justify-content:center;margin-bottom:12px}
.step .num{position:absolute;top:14px;right:16px;font-size:13px;font-weight:800;color:var(--faint)}
.step h3{margin:0 0 6px;font-size:16.5px}
.step p{margin:0;color:var(--muted);font-size:13.5px;line-height:1.5}
.step .ex{display:block;margin-top:10px;background:#1a1a1a;border:1px solid var(--border-soft);border-radius:10px;padding:8px 10px;font-size:12.5px;color:#d6d3d1}
.guards{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}
.guard{background:var(--surface);border:1px solid var(--border-soft);border-radius:var(--radius);padding:20px}
.guard h3{margin:0 0 6px;font-size:16px}
.guard p{margin:0;color:var(--muted);font-size:13.5px}
.guard .ic{width:42px;height:42px;border-radius:12px;background:var(--green-soft);display:flex;align-items:center;justify-content:center;margin-bottom:12px}
/* ---------- cards ---------- */
.card{background:var(--surface);border:1px solid var(--border-soft);border-radius:var(--radius);padding:22px;margin:14px 0;box-shadow:var(--shadow-s)}
.card h3{margin:0 0 8px;font-size:19px;line-height:1.3}
.line{margin:6px 0;font-size:15px;color:#d6d3d1}
.meta{color:var(--muted);font-size:14px;margin:14px 2px}
.reason{font-weight:650;color:var(--text)}
code{background:#1a1a1a;border:1px solid var(--border-soft);padding:1px 6px;border-radius:6px;font-size:.92em}
.back{display:inline-block;margin:8px 0;font-size:15px;color:#ff6b5e;font-weight:650;text-decoration:none}
.back:hover{text-decoration:underline}
/* ---------- results ---------- */
.toolbar{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin:18px 0 6px}
.toolbar .spacer{flex:1}
.sortsel{background:var(--surface2);color:var(--text);border:1px solid var(--border);border-radius:10px;padding:10px 12px;font-size:14px;font-weight:600;font-family:inherit;min-height:44px}
.fchips{display:flex;gap:8px;flex-wrap:wrap}
.fchip{background:var(--surface2);border:1px solid var(--border);border-radius:999px;padding:9px 15px;font-size:13.5px;font-weight:650;color:var(--muted);cursor:pointer;font-family:inherit;min-height:40px}
.fchip.on{background:var(--text);color:#171717;border-color:var(--text)}
.results{display:grid;grid-template-columns:repeat(2,1fr);gap:16px;margin-top:14px}
.rcard{position:relative;background:linear-gradient(180deg,var(--surface2),var(--surface));border:1px solid var(--border-soft);border-radius:20px;overflow:hidden;box-shadow:var(--shadow-s);display:flex;flex-direction:column;transition:transform .15s,border-color .15s}
.rcard:hover{transform:translateY(-2px);border-color:var(--border)}
.rcard .art{height:150px;position:relative;background:radial-gradient(420px 160px at 70% 0%,rgba(224,49,36,.16),transparent 65%),linear-gradient(135deg,#2e2e2e,#222)}
.rcard .art svg{position:absolute;inset:0;margin:auto}
.rcard .rank{position:absolute;top:12px;left:12px;background:rgba(0,0,0,.55);backdrop-filter:blur(6px);color:#fff;font-size:12px;font-weight:800;border-radius:999px;padding:5px 11px}
.rcard .fav{position:absolute;top:10px;right:10px;width:40px;height:40px;border-radius:50%;background:rgba(0,0,0,.5);backdrop-filter:blur(6px);border:1px solid rgba(255,255,255,.18);cursor:pointer;display:flex;align-items:center;justify-content:center}
.rcard .fav svg path{fill:none;stroke:#fff;stroke-width:1.8}
.rcard .fav.on svg path{fill:var(--red);stroke:var(--red)}
.rcard .body{padding:18px;display:flex;flex-direction:column;gap:8px;flex:1}
.rcard h3{margin:0;font-size:18px;line-height:1.3}
.pricerow{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap}
.price{font-size:29px;font-weight:850;letter-spacing:-.6px}
.uzs{color:var(--muted);font-size:14px}
.badge{display:inline-block;padding:4px 11px;border-radius:999px;font-size:12px;font-weight:800;letter-spacing:.2px}
.badge.in{background:var(--green-soft);color:#5eeaa0}
.badge.over{background:var(--amber-soft);color:#ffc95e}
.notes{display:flex;gap:6px;flex-wrap:wrap}
.note{display:inline-block;padding:4px 10px;border-radius:999px;font-size:12.5px;background:var(--surface3);color:#d6d3d1;font-weight:600}
.note.bad{background:var(--red-soft);color:#ff8a7d}
.note.warn{background:var(--amber-soft);color:#ffc95e}
.note.good{background:var(--green-soft);color:#5eeaa0}
.specgrid{display:grid;grid-template-columns:1fr 1fr;gap:7px 14px;background:#1a1a1a;border:1px solid var(--border-soft);border-radius:13px;padding:12px 14px}
.specgrid div{font-size:13px;color:var(--muted)}
.specgrid b{display:block;color:var(--text);font-size:14px;font-weight:700}
.actions{margin-top:auto;padding-top:10px;display:flex;gap:8px;flex-wrap:wrap}
.actions a,.actions button{display:inline-flex;align-items:center;gap:6px;padding:11px 16px;border-radius:11px;font-size:14px;font-weight:700;text-decoration:none;min-height:44px;font-family:inherit;cursor:pointer}
.buy{background:var(--red);color:#fff!important;border:0}
.buy:hover{background:#c92a1e}
.haggle{background:var(--surface3);color:var(--text)!important;border:1px solid var(--border)}
.haggle:hover{border-color:var(--red)}
.share{background:transparent;color:var(--muted)!important;border:1px solid var(--border)}
.share:hover{color:var(--text)!important;border-color:var(--muted)}
.cmp{display:inline-flex;align-items:center;gap:7px;font-size:13.5px;color:var(--muted);font-weight:650;cursor:pointer;padding:8px 4px;min-height:40px}
.cmp input{width:18px;height:18px;accent-color:var(--red)}
.empty,.error-box{background:var(--surface);border:1px dashed var(--border);border-radius:var(--radius);padding:26px;margin:14px 0;color:var(--muted);text-align:center}
.error-box{border-color:var(--red-dark)}
.skel{display:none;grid-template-columns:repeat(2,1fr);gap:16px;margin-top:14px}
.skel.on{display:grid}
.skel .s{height:330px;border-radius:20px;background:linear-gradient(100deg,var(--surface) 40%,var(--surface3) 50%,var(--surface) 60%);background-size:200% 100%;animation:shimmer 1.2s infinite}
@keyframes shimmer{to{background-position:-200% 0}}
/* compare */
.comparebar{position:fixed;left:50%;transform:translate(-50%,160%);opacity:0;visibility:hidden;pointer-events:none;bottom:18px;z-index:70;background:var(--surface3);border:1px solid var(--border);border-radius:999px;padding:10px 12px 10px 20px;display:flex;gap:12px;align-items:center;box-shadow:var(--shadow);transition:transform .25s,opacity .25s,visibility .25s;font-size:14px;font-weight:650}
.comparebar.on{transform:translate(-50%,0);opacity:1;visibility:visible;pointer-events:auto}
.comparebar button{background:var(--red);color:#fff;border:0;border-radius:999px;padding:10px 18px;font-weight:800;cursor:pointer;font-family:inherit;min-height:42px}
.modal{position:fixed;inset:0;z-index:80;background:rgba(0,0,0,.72);display:none;align-items:center;justify-content:center;padding:18px}
.modal.on{display:flex}
.modal .sheet{background:var(--surface);border:1px solid var(--border);border-radius:20px;max-width:860px;width:100%;max-height:88vh;overflow:auto;padding:24px}
.modal table{width:100%;border-collapse:collapse;font-size:14px}
.modal th,.modal td{border-bottom:1px solid var(--border-soft);padding:10px 8px;text-align:left;vertical-align:top}
.modal th{color:var(--muted);font-weight:650}
/* ---------- funnel ---------- */
.funnel{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:16px 0}
.fstep{background:var(--surface);border:1px solid var(--border-soft);border-radius:16px;padding:16px;text-align:left}
.fstep b{display:block;font-size:32px;font-weight:850;letter-spacing:-.6px}
.fstep span{color:var(--muted);font-size:13px}
.fbar{height:8px;border-radius:99px;background:var(--surface3);margin-top:12px;overflow:hidden}
.fbar i{display:block;height:100%;width:0;border-radius:99px;background:linear-gradient(90deg,var(--red-dark),var(--red));animation:grow 1s ease forwards}
@keyframes grow{to{width:var(--w)}}
.farrow{display:none}
/* ---------- result card (deck) ---------- */
.status{font-size:12px;font-weight:800;letter-spacing:.6px;text-transform:uppercase;margin:0}
.status.best{color:#5eeaa0}.status.backup{color:#ffc95e}.status.no_deal{color:#ff8a7d}.status.unconfirmed{color:var(--muted)}
.kv{display:flex;justify-content:space-between;gap:14px;padding:8px 0;border-bottom:1px dashed var(--border-soft);font-size:15px}
.kv span:first-child{color:var(--muted)}
.kv b{text-align:right}
.kv .save{color:#5eeaa0}
.paybtn{background:var(--green);color:#0c2417;border:0;border-radius:11px;padding:13px 20px;font-size:15px;font-weight:800;cursor:pointer;font-family:inherit;min-height:48px}
.paybtn:hover{filter:brightness(1.08)}
.paid-note{background:var(--green-soft);border-radius:12px;padding:12px 14px;font-size:14px;color:#a7f3c9}
.gated{color:#ff8a7d;font-weight:700}
.demo-note{background:var(--amber-soft);border:1px solid rgba(245,166,35,.3);border-radius:12px;padding:12px 15px;font-size:14px;color:#ffd98a}
/* ---------- chat ---------- */
.chatwrap{background:#1a1a1a;border:1px solid var(--border-soft);border-radius:20px;padding:18px;margin:14px 0}
.chathead{display:flex;align-items:center;gap:12px;padding-bottom:14px;border-bottom:1px solid var(--border-soft);margin-bottom:14px}
.avatar{width:42px;height:42px;border-radius:50%;background:var(--red);display:flex;align-items:center;justify-content:center;font-weight:800;color:#fff;font-size:16px;flex:0 0 auto}
.avatar.seller{background:var(--surface3)}
.chathead .t{font-weight:750;font-size:15.5px}
.chathead .s{color:var(--muted);font-size:13px}
.chat{display:flex;flex-direction:column;gap:9px}
.msgrow{display:flex;gap:9px;align-items:flex-end}
.msgrow.buyer{flex-direction:row-reverse}
.msgrow .avatar{width:30px;height:30px;font-size:12px}
.bubble{max-width:78%;padding:10px 14px;border-radius:17px;font-size:15px;line-height:1.45;opacity:1}
.bubble .who{display:block;font-size:11px;font-weight:800;margin-bottom:3px;opacity:.75;letter-spacing:.3px}
.bubble.buyer{background:var(--red);color:#fff;border-bottom-right-radius:5px}
.bubble.seller{background:var(--surface3);color:var(--text);border-bottom-left-radius:5px}
.bubble.system{align-self:center;background:var(--amber-soft);color:#ffd98a;font-size:13px;text-align:center;border-radius:11px;max-width:92%}
.bubble.hidden-msg{display:none}
.typing{display:none;align-items:center;gap:5px;background:var(--surface3);border-radius:17px;border-bottom-left-radius:5px;padding:13px 16px;width:max-content}
.typing.on{display:flex}
.typing i{width:7px;height:7px;border-radius:50%;background:var(--muted);animation:blink 1s infinite}
.typing i:nth-child(2){animation-delay:.18s}.typing i:nth-child(3){animation-delay:.36s}
@keyframes blink{0%,80%,100%{opacity:.25}40%{opacity:1}}
.outcome{border-radius:15px;padding:16px 18px;font-size:19px;font-weight:800;margin:14px 0;display:flex;gap:12px;align-items:center}
.outcome.deal{background:var(--green-soft);color:#5eeaa0;border:1px solid rgba(47,191,113,.35)}
.outcome.walk{background:var(--amber-soft);color:#ffc95e;border:1px solid rgba(245,166,35,.35)}
.outcome.needs{background:var(--red-soft);color:#ff8a7d;border:1px solid rgba(224,49,36,.4)}
.savecard{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:14px 0}
.savecard .cell{background:var(--surface);border:1px solid var(--border-soft);border-radius:16px;padding:16px;text-align:center}
.savecard b{display:block;font-size:23px;font-weight:850}
.savecard span{color:var(--muted);font-size:13px}
.chatbtns{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px}
.ghostbtn{background:var(--surface3);color:var(--text);border:1px solid var(--border);border-radius:11px;padding:11px 18px;font-weight:700;font-size:14px;cursor:pointer;font-family:inherit;min-height:44px}
/* ---------- demo ---------- */
.progress{height:8px;background:var(--surface3);border-radius:99px;overflow:hidden;margin:16px 0 22px}
.progress i{display:block;height:100%;width:0;background:linear-gradient(90deg,var(--red-dark),var(--red));transition:width .6s ease;border-radius:99px}
.anim .dstep{opacity:.35;transform:translateY(8px);transition:opacity .5s,transform .5s}
.anim .dstep.on{opacity:1;transform:none}
.dstep .dnum{display:inline-flex;width:34px;height:34px;border-radius:50%;background:var(--red);color:#fff;font-weight:800;align-items:center;justify-content:center;margin-right:10px;font-size:15px;vertical-align:-9px}
/* ---------- forms misc ---------- */
form.search{display:flex;gap:10px;flex-wrap:wrap;align-items:end}
form.search label{font-size:12.5px;font-weight:600;color:var(--muted);display:flex;flex-direction:column;gap:6px;flex:1 1 180px}
form.search input{font-size:15.5px;padding:12px 13px;border:1px solid var(--border);border-radius:11px;background:#1a1a1a;color:var(--text);font-family:inherit;min-height:46px;width:100%}
form.search button{background:var(--red);color:#fff;border:0;border-radius:11px;padding:13px 24px;font-size:15.5px;font-weight:800;cursor:pointer;font-family:inherit;min-height:48px}
.counters{display:flex;gap:12px;flex-wrap:wrap;margin:16px 0 4px}
.counter{background:var(--surface);border:1px solid var(--border-soft);border-radius:16px;padding:14px 20px;min-width:140px;flex:1}
.counter b{display:block;font-size:26px;font-weight:850}
.counter span{color:var(--muted);font-size:13px}
.tg{display:flex;gap:22px;align-items:center;flex-wrap:wrap}
.tg .qr{width:160px;height:160px;flex:0 0 auto;background:#fff;border-radius:16px;padding:10px}
.tg .qr svg{width:100%;height:100%}
.split{display:grid;grid-template-columns:1.2fr .8fr;gap:16px;align-items:stretch}
.recent{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
.recent a{background:var(--surface);border:1px solid var(--border-soft);border-radius:16px;padding:16px;text-decoration:none;color:var(--text);display:block}
.recent b{display:block;font-size:15px;margin-bottom:4px}
.recent span{color:var(--muted);font-size:13px}
/* ---------- footer / misc ---------- */
footer{color:var(--faint);font-size:13.5px;margin-top:70px;border-top:1px solid var(--border-soft);padding:26px 0 10px;line-height:1.7}
footer .frow{display:flex;gap:18px;flex-wrap:wrap;justify-content:space-between}
footer a{color:var(--muted)}
.mobilecta{display:none}
.toasts{position:fixed;bottom:20px;right:20px;z-index:90;display:flex;flex-direction:column;gap:8px}
.toast{background:var(--surface3);border:1px solid var(--border);color:var(--text);border-radius:13px;padding:13px 17px;font-size:14px;font-weight:650;box-shadow:var(--shadow);animation:tin .25s ease;max-width:320px}
@keyframes tin{from{opacity:0;transform:translateY(8px)}}
@media print{nav.top,.mobilecta,.toasts,.comparebar{display:none!important}body{background:#fff;color:#111}.card,.step,.guard{border-color:#ddd;background:#fff;color:#111}.line,.meta{color:#333}}
/* ---------- responsive ---------- */
@media (max-width:980px){
  .steps{grid-template-columns:repeat(2,1fr)}
  .guards{grid-template-columns:repeat(2,1fr)}
  .fgrid{grid-template-columns:repeat(2,1fr)}
  .split{grid-template-columns:1fr}
  .nav-links{display:none}
}
@media (max-width:720px){
  .wrap{padding:0 14px 96px}
  .nav-in{padding:10px 14px;gap:10px}
  .cta{display:none}
  nav.top .cur-toggle{display:none}
  .logo{font-size:17px}
  .hero{padding:34px 0 4px}
  .console{padding:16px;border-radius:18px}
  .filters-toggle{display:block}
  .fgrid{grid-template-columns:1fr 1fr}
  .fgrid.collapsed{display:none}
  .results,.skel{grid-template-columns:1fr}
  .steps{grid-template-columns:1fr}
  .guards{grid-template-columns:1fr}
  .funnel{grid-template-columns:1fr 1fr}
  .savecard{grid-template-columns:1fr}
  .recent{grid-template-columns:1fr}
  .bubble{max-width:86%}
  .quickrow{flex-direction:column}
  .quickrow .grow{flex:none}
  .quickrow button{width:100%}
  .mobilecta{display:flex;position:fixed;left:12px;right:12px;bottom:12px;z-index:65;background:var(--red);color:#fff;text-decoration:none;font-weight:800;font-size:16px;border-radius:15px;padding:16px;justify-content:center;box-shadow:0 12px 30px rgba(224,49,36,.4);min-height:54px;align-items:center}
  .comparebar{bottom:82px}
  .toasts{bottom:84px;right:12px}
  .price{font-size:25px}
}
@media (prefers-reduced-motion:reduce){
  *,*::before,*::after{animation-duration:.01ms!important;transition-duration:.01ms!important}
  html{scroll-behavior:auto}
}
"""

JS = """
<script>
(function(){
"use strict";
document.documentElement.classList.add('anim');
var RM = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
function toast(msg){
  var box=document.getElementById('toasts'); if(!box) return;
  var t=document.createElement('div'); t.className='toast'; t.textContent=msg;
  box.appendChild(t); setTimeout(function(){ t.remove(); }, 3200);
}
function store(k,v){ try{ if(v===undefined) return JSON.parse(localStorage.getItem(k)||'null'); localStorage.setItem(k, JSON.stringify(v)); }catch(e){ return null; } }
/* category tabs */
document.querySelectorAll('.tab').forEach(function(t){
  t.addEventListener('click',function(){
    document.querySelectorAll('.tab').forEach(function(x){x.classList.remove('on');});
    t.classList.add('on');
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
/* mobile filter collapse */
var ft=document.getElementById('filters-toggle');
if(ft){ ft.addEventListener('click',function(){
  document.querySelectorAll('.fgrid.filt').forEach(function(g){ g.classList.toggle('collapsed'); });
}); }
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
    histBox.innerHTML='<span class="lbl">Recent:</span>'+hist.slice(0,4).map(function(h){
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
  document.querySelectorAll('[data-cur-btn]').forEach(function(b){ b.classList.toggle('on', b.dataset.curBtn===cur); });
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
    function done(){ b.textContent='Copied!'; toast('Link copied'); setTimeout(function(){ b.textContent='Copy link'; },1600); }
    if(navigator.clipboard&&navigator.clipboard.writeText){ navigator.clipboard.writeText(url).then(done,function(){ window.prompt('Copy this link:',url); }); }
    else window.prompt('Copy this link:',url);
  });
});
/* favorites + recently viewed */
var favs=store('savdo_favs')||[];
function paintFavs(){
  document.querySelectorAll('.fav').forEach(function(b){ b.classList.toggle('on', favs.indexOf(b.dataset.url)>-1); });
}
document.querySelectorAll('.fav').forEach(function(b){
  b.addEventListener('click',function(){
    var u=b.dataset.url, i=favs.indexOf(u);
    if(i>-1){ favs.splice(i,1); toast('Removed from favorites'); }
    else { favs.push(u); toast('Saved to favorites'); }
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
    recBox.innerHTML='<h2>Recently viewed</h2><div class="recent">'+rec.slice(0,3).map(function(r){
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
    document.querySelectorAll('.fchip').forEach(function(x){ x.classList.remove('on'); });
    ch.classList.add('on'); applyFilters();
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
    toast('Sorted: '+sortSel.options[sortSel.selectedIndex].text);
  });
}
/* compare */
var cmpBar=document.getElementById('comparebar'), cmpModal=document.getElementById('compare-modal');
function cmpSelected(){ return Array.prototype.slice.call(document.querySelectorAll('.cmp input:checked')); }
document.querySelectorAll('.cmp input').forEach(function(cb){
  cb.addEventListener('change',function(){
    var sel=cmpSelected();
    if(sel.length>3){ cb.checked=false; toast('Compare up to 3 listings'); return; }
    if(cmpBar){
      cmpBar.classList.toggle('on', sel.length>=2);
      var lbl=document.getElementById('compare-count');
      if(lbl) lbl.textContent=sel.length+' selected';
    }
  });
});
var cmpOpen=document.getElementById('compare-open');
if(cmpOpen&&cmpModal){
  cmpOpen.addEventListener('click',function(){
    var sel=cmpSelected().map(function(cb){ return cb.closest('.rcard'); });
    var rows=[['Price',function(c){return c.dataset.priceLabel;}],
              ['Budget fit',function(c){return c.dataset.inbudget==='1'?'In budget':'Above budget';}],
              ['Condition',function(c){return c.dataset.notes||'No damage mentioned';}],
              ['Location',function(c){return c.dataset.location||'Not listed';}],
              ['Source',function(c){return c.dataset.source||'';}],
              ['Why Savdo picked it',function(c){return c.dataset.reason||'';}]];
    var t='<table><tr><th></th>'+sel.map(function(c){ return '<th>'+c.dataset.title.replace(/</g,'&lt;')+'</th>'; }).join('')+'</tr>';
    rows.forEach(function(r){ t+='<tr><th>'+r[0]+'</th>'+sel.map(function(c){ return '<td>'+String(r[1](c)).replace(/</g,'&lt;')+'</td>'; }).join('')+'</tr>'; });
    t+='</table>';
    document.getElementById('compare-body').innerHTML=t;
    cmpModal.classList.add('on');
  });
  cmpModal.addEventListener('click',function(e){ if(e.target===cmpModal) cmpModal.classList.remove('on'); });
  var cc=document.getElementById('compare-close');
  if(cc) cc.addEventListener('click',function(){ cmpModal.classList.remove('on'); });
}
/* share card (SVG download) */
document.querySelectorAll('.share-card').forEach(function(b){
  b.addEventListener('click',function(){
    function esc(s){ return String(s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;'); }
    var title=esc(b.dataset.title), price=esc(b.dataset.price), reason=esc(b.dataset.reason), notes=esc(b.dataset.notes);
    var svg='<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630">'
      +'<rect width="1200" height="630" fill="#232323"/>'
      +'<rect width="1200" height="14" fill="#e03124"/>'
      +'<text x="70" y="120" font-family="Arial" font-size="34" font-weight="bold" fill="#e03124">SAVDO AI</text>'
      +'<text x="70" y="215" font-family="Arial" font-size="52" font-weight="bold" fill="#ffffff">'+title.slice(0,42)+'</text>'
      +'<text x="70" y="320" font-family="Arial" font-size="84" font-weight="bold" fill="#ffffff">'+price+'</text>'
      +'<text x="70" y="395" font-family="Arial" font-size="30" fill="#a8a29e">'+reason.slice(0,60)+'</text>'
      +'<text x="70" y="450" font-family="Arial" font-size="27" fill="#5eeaa0">'+notes.slice(0,60)+'</text>'
      +'<text x="70" y="560" font-family="Arial" font-size="27" fill="#a8a29e">Found and haggled by Savdo AI · savdo-ai-production.up.railway.app</text></svg>';
    var blob=new Blob([svg],{type:'image/svg+xml'});
    var a=document.createElement('a'); a.href=URL.createObjectURL(blob); a.download='savdo-card.svg';
    document.body.appendChild(a); a.click(); a.remove();
    toast('Share card downloaded');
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
/* demo autoplay */
var demoSteps=document.querySelectorAll('.dstep');
if(demoSteps.length){
  var bar=document.getElementById('demo-progress');
  function runDemo(){
    demoSteps.forEach(function(s){ s.classList.remove('on'); });
    var i=0;
    function next(){
      if(i>=demoSteps.length){ if(bar) bar.style.width='100%'; return; }
      demoSteps[i].classList.add('on');
      if(bar) bar.style.width=Math.round(((i+1)/demoSteps.length)*100)+'%';
      i++; setTimeout(next, RM?60:900);
    }
    setTimeout(next, 350);
  }
  runDemo();
  var dr=document.getElementById('demo-replay'); if(dr) dr.addEventListener('click',runDemo);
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


def logo_svg(size: int = 34) -> str:
    return (
        f"<svg width='{size}' height='{size}' viewBox='0 0 40 40' role='img' aria-label='Savdo AI logo'>"
        "<rect width='40' height='40' rx='10' fill='#e03124'/>"
        "<path d='M12 26c2 2.4 4.6 3.4 7.6 3.4 4.4 0 7.4-2.2 7.4-5.6 0-3-2-4.4-6.2-5.4-2.9-.7-4-1.4-4-2.9 0-1.5 1.4-2.5 3.5-2.5 2 0 3.9.8 5.6 2.3l2.2-2.8C25.8 10.4 23 9.2 20.2 9.2c-4.3 0-7.2 2.2-7.2 5.6 0 3 1.9 4.5 6 5.5 3 .7 4.1 1.5 4.1 3 0 1.6-1.5 2.7-3.8 2.7-2.2 0-4.2-1-6-2.9z' fill='#fff'/></svg>"
    )


_ICONS = {
    "request": "<path d='M6 3h12v18l-3-2-3 2-3-2-3 2z' fill='none' stroke='#ff6b5e' stroke-width='1.8' stroke-linejoin='round'/><path d='M9 8h6M9 12h6' stroke='#ff6b5e' stroke-width='1.8' stroke-linecap='round'/>",
    "monitor": "<circle cx='11' cy='11' r='6.5' fill='none' stroke='#ff6b5e' stroke-width='1.8'/><path d='M16 16l4.5 4.5' stroke='#ff6b5e' stroke-width='1.8' stroke-linecap='round'/><path d='M8.5 11h5M11 8.5v5' stroke='#ff6b5e' stroke-width='1.8' stroke-linecap='round'/>",
    "filter": "<path d='M4 5h16l-6.2 7.2V19l-3.6-1.8v-5z' fill='none' stroke='#ff6b5e' stroke-width='1.8' stroke-linejoin='round'/>",
    "haggle": "<path d='M4 6a2 2 0 012-2h12a2 2 0 012 2v7a2 2 0 01-2 2H9l-5 4z' fill='none' stroke='#ff6b5e' stroke-width='1.8' stroke-linejoin='round'/><path d='M8 9.5h8M8 12.5h5' stroke='#ff6b5e' stroke-width='1.8' stroke-linecap='round'/>",
    "card": "<rect x='3.5' y='6' width='17' height='13' rx='2.5' fill='none' stroke='#ff6b5e' stroke-width='1.8'/><path d='M3.5 10h17M7 15.5h5' stroke='#ff6b5e' stroke-width='1.8' stroke-linecap='round'/>",
    "shield": "<path d='M12 3l7 3v5c0 4.6-3 8.2-7 10-4-1.8-7-5.4-7-10V6z' fill='none' stroke='#5eeaa0' stroke-width='1.8' stroke-linejoin='round'/><path d='M9 12l2.2 2.2L15.5 10' stroke='#5eeaa0' stroke-width='1.8' fill='none' stroke-linecap='round'/>",
    "flag": "<path d='M6 21V4m0 1h11l-2.5 3.5L17 12H6' fill='none' stroke='#5eeaa0' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'/>",
    "coin": "<circle cx='12' cy='12' r='8.5' fill='none' stroke='#5eeaa0' stroke-width='1.8'/><path d='M12 7v10M15 9.2c-.7-1-1.7-1.4-3-1.4-1.7 0-2.9.9-2.9 2.1 0 2.8 5.9 1.6 5.9 4 0 1.2-1.3 2.1-3 2.1-1.4 0-2.5-.6-3.2-1.7' fill='none' stroke='#5eeaa0' stroke-width='1.8' stroke-linecap='round'/>",
    "hand": "<path d='M8 12V6.5a1.6 1.6 0 013.2 0V5a1.6 1.6 0 013.2 0v1a1.6 1.6 0 013.2 0v6c0 4.4-2.8 8-7 8S5 17.4 4 14.4L2.6 10c-.3-1 .3-1.9 1.2-2 .7-.1 1.3.3 1.7 1L6.5 11' fill='none' stroke='#5eeaa0' stroke-width='1.7' stroke-linecap='round' stroke-linejoin='round' transform='translate(1.5,1)'/>",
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
            f"<div class='step'><span class='num'>0{i}</span><div class='ic'>{icon(ic)}</div>"
            f"<h3>{html.escape(title)}</h3><p>{html.escape(desc)}</p>"
            f"<span class='ex'>{html.escape(ex)}</span></div>"
        )
    out += "</div></section>"
    return out


def guardrails(s: dict) -> str:
    items = [
        ("shield", s.get("g1_t", "Budget cap in code"), s.get("g1_d", "Every offer is clamped to your max before a word is written. Tested, not promised.")),
        ("flag", s.get("g2_t", "Damage flags first"), s.get("g2_d", "iCloud bypass, cracked glass, replaced screens: flagged in red, never sold as deals.")),
        ("coin", s.get("g3_t", "Pay only for results"), s.get("g3_d", "10% of savings, only on success. No savings, commission 0. Contact opens after payment.")),
        ("hand", s.get("g4_t", "Human handoff"), s.get("g4_d", "Payment, delivery and meeting questions stop the bot and hand the chat to you.")),
    ]
    out = f"<section class='block'><h2>{html.escape(s.get('why_title', 'Built to be trusted'))}</h2><div class='guards'>"
    for ic, title, desc in items:
        out += f"<div class='guard'><div class='ic'>{icon(ic)}</div><h3>{html.escape(title)}</h3><p>{html.escape(desc)}</p></div>"
    out += "</div></section>"
    return out


def funnel_viz(funnel: dict) -> str:
    steps = [
        ("seen", "New listings seen"),
        ("text_match", "Match by text"),
        ("confirmed", "Confirmed with seller"),
        ("agreed", "Agreed within budget"),
    ]
    seen = max(1, int(funnel.get("seen", 0) or 0))
    out = "<div class='funnel' role='img' aria-label='Request funnel'>"
    for key, label in steps:
        val = int(funnel.get(key, 0) or 0)
        pct = max(3, round(val / seen * 100)) if val else 3
        out += (
            f"<div class='fstep'><b data-countup='{val}'>{val}</b><span>{label}</span>"
            f"<div class='fbar'><i style='--w:{pct}%'></i></div></div>"
        )
    return out + "</div>"


def card_art(category: str, title: str) -> str:
    """Category SVG art for the card header (no external images)."""
    t = (title or "").lower()
    if category == "car" or any(k in t for k in ("cobalt", "bmw", "nexia", "lacetti", "spark", "malibu", "gentra", "matiz", "damas")):
        art = ("<svg width='190' height='92' viewBox='0 0 190 92' aria-hidden='true'>"
               "<path d='M22 62c8-20 22-30 42-32l18-12c4-3 9-4 15-4h22c8 0 14 3 19 9l10 12c12 2 20 8 22 17l1 10H20z' fill='#3d3d3d' stroke='#5a5a5a' stroke-width='2'/>"
               "<circle cx='55' cy='66' r='11' fill='#1c1c1c' stroke='#8a8a8a' stroke-width='3'/><circle cx='140' cy='66' r='11' fill='#1c1c1c' stroke='#8a8a8a' stroke-width='3'/>"
               "<path d='M70 32l14-10h20l10 10z' fill='#262626'/><rect x='150' y='46' width='14' height='6' rx='3' fill='#e03124'/></svg>")
    elif category == "rent" or any(k in t for k in ("kvartira", "ijara", "квартир", "аренд", "xona")):
        art = ("<svg width='150' height='100' viewBox='0 0 150 100' aria-hidden='true'>"
               "<path d='M25 48L75 14l50 34' fill='none' stroke='#8a8a8a' stroke-width='4' stroke-linecap='round'/>"
               "<rect x='38' y='48' width='74' height='42' rx='4' fill='#3d3d3d' stroke='#5a5a5a' stroke-width='2'/>"
               "<rect x='66' y='64' width='18' height='26' rx='3' fill='#e03124'/><rect x='46' y='58' width='12' height='12' fill='#262626'/><rect x='94' y='58' width='12' height='12' fill='#262626'/></svg>")
    else:
        art = ("<svg width='76' height='120' viewBox='0 0 76 120' aria-hidden='true'>"
               "<rect x='8' y='6' width='60' height='108' rx='12' fill='#3d3d3d' stroke='#5a5a5a' stroke-width='2'/>"
               "<rect x='15' y='20' width='46' height='78' rx='5' fill='#262626'/>"
               "<circle cx='30' cy='34' r='6' fill='#e03124'/><circle cx='46' cy='34' r='6' fill='#4a4a4a'/>"
               "<rect x='20' y='52' width='36' height='6' rx='3' fill='#4a4a4a'/><rect x='20' y='64' width='26' height='6' rx='3' fill='#4a4a4a'/>"
               "<rect x='30' y='104' width='16' height='4' rx='2' fill='#8a8a8a'/></svg>")
    return f"<div class='art'>{art}</div>"
