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
        # v1.2.0 backup controls
        self.backup_keep = int(env("FINEXIS_BACKUP_KEEP", "10"))            # archives kept; older pruned
        self.backup_encrypt = env("FINEXIS_BACKUP_ENCRYPT", "0") == "1"     # encrypt archives at rest
        self.backup_interval_hours = float(env("FINEXIS_BACKUP_INTERVAL_HOURS", "0"))  # 0 = scheduled backups off
        self.pg_bin_dir = env("FINEXIS_PG_BIN_DIR")                           # dir holding pg_dump/pg_restore
        self.ai_max_retries = int(env("FINEXIS_AI_MAX_RETRIES") or env("AI_MAX_RETRIES") or "2")
        self.ai_price_in_per_1k = float(env("FINEXIS_AI_PRICE_INPUT_PER_1K", "0"))
        self.ai_price_out_per_1k = float(env("FINEXIS_AI_PRICE_OUTPUT_PER_1K", "0"))
        # v1.2.1 email (SMTP) - credentials come only from the environment (FINEXIS_SMTP_* preferred, SMTP_* accepted)
        self.smtp_host = env("FINEXIS_SMTP_HOST") or env("SMTP_HOST")
        self.smtp_port = int(env("FINEXIS_SMTP_PORT") or env("SMTP_PORT") or "587")
        self.smtp_username = env("FINEXIS_SMTP_USERNAME") or env("SMTP_USERNAME")
        self.smtp_password = env("FINEXIS_SMTP_PASSWORD") or env("SMTP_PASSWORD")
        self.smtp_from_email = env("FINEXIS_SMTP_FROM_EMAIL") or env("SMTP_FROM_EMAIL")
        self.smtp_from_name = env("FINEXIS_SMTP_FROM_NAME") or env("SMTP_FROM_NAME") or "FINEXIS"
        self.smtp_use_tls = (env("FINEXIS_SMTP_USE_TLS") or env("SMTP_USE_TLS") or "true").lower()
        # v1.2.1 AI provider aliases (AI_PROVIDER/AI_API_KEY/AI_MODEL/AI_BASE_URL/AI_TIMEOUT per deployment guide)
        self.ai_provider = env("FINEXIS_AI_PROVIDER") or env("AI_PROVIDER") or "offline"
        self.ai_api_key = env("FINEXIS_AI_API_KEY") or env("AI_API_KEY")
        self.ai_base_url = env("FINEXIS_AI_BASE_URL") or env("AI_BASE_URL") or "https://api.openai.com/v1"
        self.ai_model = env("FINEXIS_AI_MODEL") or env("AI_MODEL") or "gpt-4o-mini"
        self.ai_timeout = int(env("FINEXIS_AI_TIMEOUT") or env("AI_TIMEOUT") or "30")
        key = env("FINEXIS_SECRET_KEY")
        if not key:
            if self.env == "production":
                raise RuntimeError("FINEXIS_SECRET_KEY must be set in production (use: python -m scripts.genkey)")
            key = secrets.token_urlsafe(32)  # ephemeral key for demo/test only
        self.secret_key = key
