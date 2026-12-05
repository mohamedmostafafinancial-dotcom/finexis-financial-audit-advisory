import os, secrets

def env(name, default=None):
    return os.environ.get(name, default)

class Settings:
    def __init__(self):
        self.env = env("FINEXIS_ENV", "production")           # production | demo | test
        self.database_url = env("DATABASE_URL", f"sqlite:///{env('FINEXIS_DATA_DIR', './data')}/finexis_{self.env}.db")
        self.data_dir = env("FINEXIS_DATA_DIR", "./data")
        self.doc_dir = os.path.join(self.data_dir, f"documents_{self.env}")
        self.port = int(env("FINEXIS_PORT", "8080"))
        self.host = env("FINEXIS_HOST", "127.0.0.1")
        self.session_hours = int(env("FINEXIS_SESSION_HOURS", "8"))
        self.require_mfa_roles = set(filter(None, env("FINEXIS_REQUIRE_MFA_ROLES", "system_admin,managing_partner").split(",")))
        self.max_upload_mb = int(env("FINEXIS_MAX_UPLOAD_MB", "20"))
        self.secure_cookies = env("FINEXIS_SECURE_COOKIES", "0") == "1"
        key = env("FINEXIS_SECRET_KEY")
        if not key:
            if self.env == "production":
                raise RuntimeError("FINEXIS_SECRET_KEY must be set in production (use: python -m scripts.genkey)")
            key = secrets.token_urlsafe(32)  # ephemeral key for demo/test only
        self.secret_key = key
