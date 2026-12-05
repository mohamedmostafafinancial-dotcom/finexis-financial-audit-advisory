"""Create the separate DEMO environment (own database file). Usage: FINEXIS_ENV=demo python -m scripts.seed_demo"""
import os, sys
os.environ.setdefault("FINEXIS_ENV", "demo")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from finexis.config import Settings
from finexis.app import make_app
from finexis.seed import seed
s = Settings()
if s.env == "production":
    sys.exit("refusing to seed the production environment with demonstration data")
app = make_app(s)
if os.path.exists(s.database_url.replace("sqlite:///", "", 1)):
    from finexis.db import Tenant
    if app.ctx["Session"]().query(Tenant).count():
        sys.exit("demo database already seeded; delete the file to reseed")
r = seed(app.ctx["Session"], s)
print("Demo environment ready. DEMONSTRATION DATA - FICTIONAL.")
print("Users:", ", ".join(r["users"])); print("Demo password (this run only):", r["password"])
