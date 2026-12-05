"""Create the first system administrator in a (production) database. Credentials come from the environment, never from code.
FINEXIS_ADMIN_EMAIL, FINEXIS_ADMIN_PASSWORD, FINEXIS_TENANT_NAME"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from finexis.config import Settings
from finexis.app import make_app
from finexis.db import Tenant, User
from finexis import security as sec
email, pw = os.environ.get("FINEXIS_ADMIN_EMAIL"), os.environ.get("FINEXIS_ADMIN_PASSWORD")
if not email or not pw:
    sys.exit("set FINEXIS_ADMIN_EMAIL and FINEXIS_ADMIN_PASSWORD")
sec.check_password_policy(pw)
db = make_app(Settings()).ctx["Session"]()
t = db.query(Tenant).first() or Tenant(name=os.environ.get("FINEXIS_TENANT_NAME", "My Firm"))
db.add(t); db.flush()
db.add(User(tenant_id=t.id, email=email.lower(), name="System Administrator", role="system_admin", password_hash=sec.hash_password(pw))); db.commit()
print("admin created; MFA enrolment will be required at first login")
