#!/usr/bin/env python3
"""Round-3 soak v3: curl-based client (VM egress proxy truncates urllib bodies)."""
import json, subprocess, time, threading

BASE = "https://savdo-ai-production.up.railway.app"
DURATION = 30 * 60
OUT = "/home/hatch/workspace/savdo-ai/data/soak_r3.jsonl"
QUERIES = ["iPhone 15 Pro Max 256, budget 500$", "Cobalt 2024 avtomat 120 mln",
           "iPhone 17 Pro Max 500$", "Samsung S23 256 400$",
           "Toshkent Chilonzor 2 xonali 5 mln", "Nexia 3 2019 avtomat 90 mln"]
PAGES = ["/", "/proof", "/seller", "/demo", "/health", "/api/activity", "/api/waitlist", "/offline"]
results = []
lock = threading.Lock()
stop_at = time.time() + DURATION

def curl(method, path, body=None, timeout=60):
    t0 = time.time()
    cmd = ["curl", "-s", "-o", "/tmp/soak_body.out", "-w", "%{http_code} %{size_download}",
           "-m", str(timeout), "-X", method, BASE + path]
    if body is not None:
        cmd += ["-H", "Content-Type: application/json", "-d", json.dumps(body)]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 10)
        code, size = out.stdout.split()
        return {"ok": code.startswith("2"), "status": int(code), "s": round(time.time() - t0, 3), "bytes": int(size)}
    except Exception as e:
        return {"ok": False, "status": 0, "s": round(time.time() - t0, 3), "err": type(e).__name__}

def curl_json(method, path, body=None, timeout=60):
    t0 = time.time()
    cmd = ["curl", "-s", "-m", str(timeout), "-X", method, BASE + path]
    if body is not None:
        cmd += ["-H", "Content-Type: application/json", "-d", json.dumps(body)]
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 10)
    try:
        return json.loads(out.stdout), round(time.time() - t0, 3)
    except Exception:
        return None, round(time.time() - t0, 3)

def agent(q):
    t0 = time.time()
    j, _ = curl_json("POST", "/api/agent/run", {"q": q})
    if not j or "id" not in j:
        return {"kind": "agent", "ok": False, "s": round(time.time() - t0, 3), "stage": "start"}
    rid = j["id"]
    deadline = time.time() + 100
    while time.time() < deadline:
        j2, _ = curl_json("GET", f"/api/agent/run/{rid}", timeout=20)
        if j2:
            st = j2.get("status")
            if st == "done":
                return {"kind": "agent", "ok": True, "s": round(time.time() - t0, 3)}
            if st in ("error", "failed"):
                return {"kind": "agent", "ok": False, "s": round(time.time() - t0, 3), "status": st}
        time.sleep(1.5)
    return {"kind": "agent", "ok": False, "s": round(time.time() - t0, 3), "stage": "timeout"}

def mcp(i):
    calls = [("search_listings", {"query": "iPhone 15 Pro Max", "budget_usd": 500}),
             ("price_floor", {"query": "iPhone 17 Pro Max"}),
             ("commission_quote", {"listing_price_uzs": 6300000, "agreed_price_uzs": 5670000}),
             ("risk_check", {"title": "iPhone 15 Pro Max", "price_uzs": 6300000, "description": "oldindan tolov kerak"})]
    name, args = calls[i % len(calls)]
    r = curl("POST", "/mcp", {"jsonrpc": "2.0", "id": i, "method": "tools/call",
                              "params": {"name": name, "arguments": args}}, timeout=45)
    r["kind"] = "mcp"; r["tool"] = name
    return r

def log(rec):
    rec["ts"] = time.strftime("%H:%M:%S")
    with lock:
        results.append(rec)
        with open(OUT, "a") as f:
            f.write(json.dumps(rec) + "\n")

def worker(wid):
    i = wid
    while time.time() < stop_at:
        mode = i % 4
        if mode == 0:
            log(agent(QUERIES[i % len(QUERIES)]))
        elif mode == 1:
            r = curl("GET", PAGES[i % len(PAGES)], timeout=30); r["kind"] = "page"; r["path"] = PAGES[i % len(PAGES)]; log(r)
        elif mode == 2:
            log(mcp(i))
        else:
            r = curl("POST", "/api/commission-quote",
                     {"listing_price_uzs": 6300000, "agreed_price_uzs": 5670000}, timeout=20)
            r["kind"] = "api"; log(r)
        i += 1
        time.sleep(5)

threads = [threading.Thread(target=worker, args=(w,), daemon=True) for w in range(3)]
for t in threads: t.start()
for t in threads: t.join()

def pct(vals, p):
    if not vals: return None
    vals = sorted(vals); return vals[int(round((p / 100) * (len(vals) - 1)))]

summary = {}
for kind in ("agent", "page", "mcp", "api"):
    rs = [r for r in results if r.get("kind") == kind]
    lat = [r["s"] for r in rs]
    summary[kind] = {"n": len(rs), "errors": sum(1 for r in rs if not r["ok"]),
                     "p50": pct(lat, 50), "p95": pct(lat, 95), "max": max(lat) if lat else None}
summary["total"] = len(results)
summary["error_rate"] = round(sum(1 for r in results if not r["ok"]) / max(1, len(results)), 4)
print(json.dumps(summary, indent=2))
with open("/home/hatch/workspace/savdo-ai/data/soak_r3_summary.json", "w") as f:
    json.dump(summary, f, indent=2)
