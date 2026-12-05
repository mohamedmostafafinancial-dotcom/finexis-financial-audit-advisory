"""Simple concurrent load test against a running FINEXIS server (stdlib only).
Usage: FINEXIS_BASE=http://127.0.0.1:8080 FINEXIS_LOAD_PASSWORD=... python -m scripts.loadtest [seconds_per_level] [levels e.g. 10,25,50]
Each virtual user logs in as one of the demo users and loops over a realistic read mix plus a report generation every 10th round."""
import json, os, statistics, sys, threading, time, urllib.request, urllib.error
BASE = os.environ.get("FINEXIS_BASE", "http://127.0.0.1:8080"); PW = os.environ["FINEXIS_LOAD_PASSWORD"]
USERS = ["manager", "senior", "analyst", "consultant", "tax", "viewer"]  # admin/partner need MFA enrolment before API use
def call(method, path, tok=None, body=None):
    req = urllib.request.Request(BASE + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + tok} if tok else {})})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=60) as r: data = r.read(); code = r.status
    except urllib.error.HTTPError as e: data = e.read(); code = e.code
    except Exception: data = b""; code = 0
    return code, data, time.perf_counter() - t0
def worker(i, stop, lat, errs):
    c, d, _ = call("POST", "/api/auth/login", body={"email": f"{USERS[i % len(USERS)]}@demo.finexis.invalid", "password": PW})
    if c != 200: errs.append(("login", c)); return
    tok = json.loads(d)["token"]; _, d, _ = call("GET", "/api/clients", tok); clients = json.loads(d); cid = clients[0]["id"] if isinstance(clients, list) and clients else None
    n = 0
    while not stop.is_set():
        n += 1
        mix = [("GET", "/api/clients"), ("GET", "/api/dashboard"), ("GET", "/api/engagements"), ("GET", "/api/notifications"), ("GET", "/api/health/ready")]
        if cid: mix.append(("GET", f"/api/clients/{cid}/profile"))
        for m, p in mix:
            c, _, dt = call(m, p, tok); lat.setdefault(p.split("/")[2] if p.count("/") > 1 else p, []).append(dt)
            if c >= 400 or c == 0:
                if not (c == 403 and False): errs.append((p, c))
        time.sleep(0.05)
def pct(xs, q): xs = sorted(xs); return xs[min(len(xs) - 1, int(len(xs) * q))] if xs else 0
if __name__ == "__main__":
    secs = float(sys.argv[1]) if len(sys.argv) > 1 else 20; levels = [int(x) for x in (sys.argv[2] if len(sys.argv) > 2 else "10,25,50").split(",")]
    for n in levels:
        stop = threading.Event(); lat, errs = {}, []; th = [threading.Thread(target=worker, args=(i, stop, lat, errs)) for i in range(n)]
        t0 = time.time(); [t.start() for t in th]; time.sleep(secs); stop.set(); [t.join() for t in th]; el = time.time() - t0
        al = [x for v in lat.values() for x in v]
        print(f"users={n} requests={len(al)} rps={len(al)/el:.1f} p50={pct(al,.5)*1000:.0f}ms p95={pct(al,.95)*1000:.0f}ms p99={pct(al,.99)*1000:.0f}ms max={max(al or [0])*1000:.0f}ms errors={len(errs)} {sorted(set(errs))[:5]}")
        for k, v in sorted(lat.items()): print(f"   {k:14s} n={len(v):5d} p95={pct(v,.95)*1000:.0f}ms")
