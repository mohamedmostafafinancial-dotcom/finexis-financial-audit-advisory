"""Docker-equivalent process smoke test + load test (used because Docker is not available in the build sandbox; this does NOT validate the Dockerfile).
Starts a throw-away PostgreSQL (pgserver), runs `python -m finexis.app` exactly as the container CMD would (production env, bound to 0.0.0.0),
checks /api/health and /api/health/ready, creates the first admin with scripts/create_admin.py, then seeds a demo DB and runs scripts/loadtest.py."""
import os, subprocess, sys, tempfile, time, json, urllib.request
import pgserver
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def wait_http(url, n=60):
    for _ in range(n):
        try: return urllib.request.urlopen(url, timeout=2).read()
        except Exception: time.sleep(0.5)
    raise SystemExit("server did not come up: " + url)
srv = pgserver.get_server(tempfile.mkdtemp(), cleanup_mode="stop"); srv.psql("CREATE DATABASE finexis_prod;"); srv.psql("CREATE DATABASE finexis_demo;")
uri = lambda db: srv.get_uri(db).replace("postgresql://", "postgresql+psycopg2://")
data = tempfile.mkdtemp(); procs = []
try:
    base = {**os.environ, "FINEXIS_DATA_DIR": data, "FINEXIS_HOST": "0.0.0.0", "FINEXIS_SECRET_KEY": "smoke-" + "x" * 40}
    # 1. production-mode boot
    env = {**base, "FINEXIS_ENV": "production", "DATABASE_URL": uri("finexis_prod"), "FINEXIS_PORT": "18080", "FINEXIS_ADMIN_EMAIL": "owner@firm.invalid", "FINEXIS_ADMIN_PASSWORD": "Smoke-Passw0rd-Z7"}
    subprocess.run([sys.executable, "-m", "scripts.create_admin"], cwd=ROOT, env=env, check=True)
    p = subprocess.Popen([sys.executable, "-m", "finexis.app"], cwd=ROOT, env=env); procs.append(p)
    print("health:", wait_http("http://127.0.0.1:18080/api/health").decode()); print("ready:", wait_http("http://127.0.0.1:18080/api/health/ready").decode())
    req = urllib.request.Request("http://127.0.0.1:18080/api/auth/login", data=json.dumps({"email": "owner@firm.invalid", "password": "Smoke-Passw0rd-Z7"}).encode(), headers={"Content-Type": "application/json"})
    print("admin login:", urllib.request.urlopen(req).read().decode()[:200])
    p.terminate(); p.wait(10)
    # 2. no-secret-key refusal
    bad = {k: v for k, v in env.items() if k != "FINEXIS_SECRET_KEY"}; r = subprocess.run([sys.executable, "-m", "finexis.app"], cwd=ROOT, env=bad, capture_output=True, text=True)
    print("missing secret key refused:", r.returncode != 0 and "FINEXIS_SECRET_KEY" in r.stderr)
    # 3. load test on a seeded demo DB
    pw = "Load-Passw0rd-Q4x"; env = {**base, "FINEXIS_ENV": "demo", "DATABASE_URL": uri("finexis_demo"), "FINEXIS_PORT": "18081", "FINEXIS_DEMO_PASSWORD": pw}
    subprocess.run([sys.executable, "-m", "scripts.seed_demo"], cwd=ROOT, env=env, check=True, stdout=subprocess.DEVNULL)
    p = subprocess.Popen([sys.executable, "-m", "finexis.app"], cwd=ROOT, env=env); procs.append(p); wait_http("http://127.0.0.1:18081/api/health")
    secs = sys.argv[1] if len(sys.argv) > 1 else "15"
    subprocess.run([sys.executable, "-m", "scripts.loadtest", secs, "10,25,50"], cwd=ROOT, env={**env, "FINEXIS_BASE": "http://127.0.0.1:18081", "FINEXIS_LOAD_PASSWORD": pw})
finally:
    for p in procs:
        if p.poll() is None: p.terminate()
