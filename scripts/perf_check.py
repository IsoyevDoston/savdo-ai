"""Live perf check: page latency + agent end-to-end p50/p95.
Usage: python3 scripts/perf_check.py [base_url]"""
import json, sys, time, urllib.request
BASE = sys.argv[1] if len(sys.argv) > 1 else "https://savdo-ai-production.up.railway.app"
def timed(path, data=None, timeout=30):
    t0 = time.time()
    req = urllib.request.Request(BASE + path, data=json.dumps(data).encode() if data else None, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = r.read()
    return round(time.time() - t0, 2), len(body)
def agent(q, lang):
    req = urllib.request.Request(BASE + "/api/agent/run", data=json.dumps({"q": q, "lang": lang}).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        rid = json.loads(r.read())["id"]
    t0 = time.time()
    while time.time() - t0 < 90:
        with urllib.request.urlopen(BASE + f"/api/agent/run/{rid}", timeout=30) as r:
            j = json.loads(r.read())
        if j.get("status") in ("done", "error"):
            return round(time.time() - t0, 2), j.get("status")
        time.sleep(0.4)
    return round(time.time() - t0, 2), "timeout"
if __name__ == "__main__":
    for p in ["/health", "/", "/proof", "/api/activity"]:
        print(p, timed(p))
    times = []
    for q, lang in [("iPhone 15 Pro Max 256 GB 500$", "en"), ("Cobalt 2024 avtomat 120 mln", "uz"), ("iPhone 17 Pro Max 500$", "en")]:
        for _ in range(2):
            dt, st = agent(q, lang); times.append(dt); print(q, dt, st)
    times.sort(); n = len(times)
    print(f"agent e2e p50={times[n//2]}s p95={times[max(0,int(n*0.95)-1)]}s max={times[-1]}s n={n}")
