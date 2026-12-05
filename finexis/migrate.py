"""Versioned SQL migrations. Files: migrations/NNNN_name.<dialect>.sql (dialect = sqlite | postgresql).
Statements are separated by a blank line. Applied versions are recorded in schema_migrations."""
import glob, os, re
from sqlalchemy import text, inspect
from .db import now

MIG_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "migrations")

def pending(engine):
    dialect = "postgresql" if engine.dialect.name == "postgresql" else "sqlite"
    files = sorted(glob.glob(os.path.join(MIG_DIR, f"*.{dialect}.sql")))
    with engine.begin() as c:
        c.execute(text("CREATE TABLE IF NOT EXISTS schema_migrations (version VARCHAR(40) PRIMARY KEY, applied_at VARCHAR(32))"))
        done = {r[0] for r in c.execute(text("SELECT version FROM schema_migrations"))}
    return [(re.match(r"(\d+_[a-z0-9_]+)\.", os.path.basename(f)).group(1), f) for f in files
            if re.match(r"(\d+_[a-z0-9_]+)\.", os.path.basename(f)).group(1) not in done]

def migrate(engine):
    applied = []
    for version, path in pending(engine):
        sql = open(path, encoding="utf-8").read()
        with engine.begin() as c:
            for stmt in [s.strip() for s in sql.split("\n\n") if s.strip()]:
                c.execute(text(stmt))
            c.execute(text("INSERT INTO schema_migrations (version, applied_at) VALUES (:v, :t)"), {"v": version, "t": now().isoformat()})
        applied.append(version)
    return applied
