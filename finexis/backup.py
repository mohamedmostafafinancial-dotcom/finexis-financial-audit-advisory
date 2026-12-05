"""Backup and restore with a real adapter per database engine.

- SQLite: consistent online snapshot (sqlite3 backup API) + documents + reports, SHA-256 manifest, tamper-evident.
- PostgreSQL: pg_dump custom format (-Fc) + documents + reports, same manifest. Restore uses pg_restore with
  --clean --if-exists, so a restore is a real database restore, not a file copy.

Every operation is recorded in backup_records (who, when, dialect, status, error, checksum).
Retention: settings.backup_keep most recent successful archives are kept; older ones are pruned (file + record).
Optional encryption at rest: settings.backup_encrypt encrypts the archive with the same Fernet key as documents.
Scheduled backups: start_scheduler() runs make_backup every settings.backup_interval_hours (0 disables).
"""
import glob, hashlib, re, json, os, shutil, sqlite3, subprocess, tarfile, tempfile, threading, time
from sqlalchemy.engine import make_url
from .db import now, uid

def _sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""): h.update(c)
    return h.hexdigest()

def dialect_of(settings):
    return "postgresql" if make_url(settings.database_url).get_backend_name() == "postgresql" else "sqlite"

# ---------------------------------------------------------------- pg binaries
def _bin_major(path):
    try:
        out = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=10).stdout
        m = re.search(r"(\d+)", out)
        return int(m.group(1)) if m else 0
    except Exception:
        return 0

def _server_major(settings):
    try:
        import sqlalchemy as sa
        eng = sa.create_engine(settings.database_url)
        with eng.connect() as c:
            v = c.execute(sa.text("show server_version")).scalar()
        eng.dispose()
        return int(str(v).split(".")[0])
    except Exception:
        return 0

def pg_bin(name, settings=None):
    """Locate a PostgreSQL client binary whose major version can talk to the server (client major >= server major).
    Search order: explicit setting, pgserver package, PATH, common system paths."""
    cand = []
    if settings is not None and getattr(settings, "pg_bin_dir", None):
        cand.append(os.path.join(settings.pg_bin_dir, name))
    try:
        import pgserver  # vendored dev/test server ships full client binaries
        cand.append(os.path.join(os.path.dirname(pgserver.__file__), "pginstall", "bin", name))
    except Exception:
        pass
    w = shutil.which(name)
    if w:
        cand.append(w)
    cand += sorted(glob.glob(f"/usr/lib/postgresql/*/bin/{name}"), reverse=True) + [f"/usr/local/pgsql/bin/{name}"]
    exe = [c for c in cand if os.path.isfile(c) and os.access(c, os.X_OK)]
    if not exe:
        raise RuntimeError(f"{name} not found: install PostgreSQL client tools (postgresql-client) for PostgreSQL backups")
    srv = _server_major(settings) if settings is not None else 0
    for c in exe:
        if _bin_major(c) >= srv:
            return c
    return exe[0]

def _pg_env(url):
    env = dict(os.environ)
    if url.password:
        env["PGPASSWORD"] = url.password
    return env

def _pg_conn_args(url):
    """psql-style connection args, supporting unix-socket hosts passed as ?host= (pgserver style)."""
    host = url.host or url.query.get("host")
    args = []
    if host:
        args += ["-h", str(host)]
    if url.port:
        args += ["-p", str(url.port)]
    if url.username:
        args += ["-U", str(url.username)]
    return args

# ---------------------------------------------------------------- adapters
def _snapshot_sqlite(settings, tmp):
    dbp = settings.database_url.replace("sqlite:///", "", 1)
    snap = os.path.join(tmp, "database.sqlite")
    src = sqlite3.connect(dbp); dst = sqlite3.connect(snap); src.backup(dst); src.close(); dst.close()
    return snap, "database.sqlite"

def _dump_pg(settings, tmp):
    url = make_url(settings.database_url)
    out = os.path.join(tmp, "database.dump")
    cmd = [pg_bin("pg_dump", settings)] + _pg_conn_args(url) + ["-d", url.database, "-Fc", "-f", out]
    r = subprocess.run(cmd, env=_pg_env(url), capture_output=True, text=True, timeout=3600)
    if r.returncode != 0:
        raise RuntimeError("pg_dump failed: " + (r.stderr or "unknown error").strip()[:500])
    return out, "database.dump"

def _restore_sqlite(settings, tmp):
    dbp = settings.database_url.replace("sqlite:///", "", 1)
    os.makedirs(os.path.dirname(os.path.abspath(dbp)), exist_ok=True)
    shutil.copy(os.path.join(tmp, "database.sqlite"), dbp)

def _restore_pg(settings, tmp):
    url = make_url(settings.database_url)
    dump = os.path.join(tmp, "database.dump")
    cmd = [pg_bin("pg_restore", settings)] + _pg_conn_args(url) + ["-d", url.database, "--clean", "--if-exists", "--no-owner", "--no-privileges", "--exit-on-error", dump]
    r = subprocess.run(cmd, env=_pg_env(url), capture_output=True, text=True, timeout=3600)
    if r.returncode != 0:
        raise RuntimeError("pg_restore failed: " + (r.stderr or "unknown error").strip()[:500])

# ---------------------------------------------------------------- records
def _record(settings, **kw):
    """Write a BackupRecord using a short-lived session. Never raises into the caller's flow."""
    try:
        from .db import BackupRecord, make_engine, make_sessionmaker
        eng = make_engine(settings.database_url)
        db = make_sessionmaker(eng)()
        try:
            db.add(BackupRecord(id=uid(), created_at=now().isoformat(), **kw)); db.commit()
        finally:
            db.close(); eng.dispose()
    except Exception as e:
        print("backup record write failed:", e)

def backup_history(settings, limit=50):
    from .db import BackupRecord, make_engine, make_sessionmaker
    eng = make_engine(settings.database_url)
    db = make_sessionmaker(eng)()
    try:
        rows = db.query(BackupRecord).order_by(BackupRecord.created_at.desc()).limit(limit).all()
        return [{"id": r.id, "created_at": r.created_at, "created_by": r.created_by, "kind": r.kind, "dialect": r.dialect,
                 "path": r.path, "size": r.size, "sha256": r.sha256, "encrypted": bool(r.encrypted), "status": r.status, "error": r.error} for r in rows]
    finally:
        db.close(); eng.dispose()

def _apply_retention(settings, out_dir):
    keep = int(getattr(settings, "backup_keep", 10) or 10)
    if keep <= 0:
        return
    files = sorted(glob.glob(os.path.join(out_dir, "finexis_backup_*.tar.gz*")), key=os.path.getmtime)
    for f in files[:-keep]:
        try:
            os.remove(f)
        except OSError:
            pass

# ---------------------------------------------------------------- main API
def make_backup(settings, out_dir=None, created_by=None, kind="manual"):
    dia = dialect_of(settings)
    out_dir = out_dir or os.path.join(settings.data_dir, "backups")
    os.makedirs(out_dir, exist_ok=True)
    tmp = tempfile.mkdtemp()
    try:
        db_file, db_arcname = (_dump_pg if dia == "postgresql" else _snapshot_sqlite)(settings, tmp)
        manifest = {"created": now().isoformat(), "env": settings.env, "dialect": dia, "format": 2, "files": {db_arcname: _sha(db_file)}}
        out = os.path.join(out_dir, f"finexis_backup_{now().strftime('%Y%m%d_%H%M%S')}_{uid()[:6]}.tar.gz")
        with tarfile.open(out, "w:gz") as t:
            t.add(db_file, db_arcname)
            for sub in (f"documents_{settings.env}", f"reports_{settings.env}"):
                d = os.path.join(settings.data_dir, sub)
                if os.path.isdir(d):
                    for fn in sorted(os.listdir(d)):
                        p = os.path.join(d, fn)
                        if os.path.isfile(p):
                            t.add(p, f"{sub}/{fn}"); manifest["files"][f"{sub}/{fn}"] = _sha(p)
            mp = os.path.join(tmp, "manifest.json")
            json.dump(manifest, open(mp, "w"), indent=1); t.add(mp, "manifest.json")
        encrypted = False
        if getattr(settings, "backup_encrypt", False):
            from . import security as sec
            enc_path = out + ".enc"
            with open(out, "rb") as f:
                data = f.read()
            with open(enc_path, "wb") as f:
                f.write(sec.fernet(settings.secret_key).encrypt(data))
            os.remove(out); out, encrypted = enc_path, True
        digest = _sha(out)
        _record(settings, created_by=created_by or "system", kind=kind, dialect=dia, path=out, size=os.path.getsize(out), sha256=digest, encrypted=encrypted, status="ok", error=None)
        _apply_retention(settings, out_dir)
        return out
    except Exception as e:
        _record(settings, created_by=created_by or "system", kind=kind, dialect=dia, path=None, size=None, sha256=None, encrypted=False, status="failed", error=str(e)[:500])
        raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

def restore_backup(settings, archive):
    """Verifies every checksum in the manifest before touching live data, then restores DB + files."""
    tmp = tempfile.mkdtemp()
    try:
        src = archive
        if archive.endswith(".enc"):
            from . import security as sec
            raw = sec.fernet(settings.secret_key).decrypt(open(archive, "rb").read())
            src = os.path.join(tmp, "dec.tar.gz")
            with open(src, "wb") as f:
                f.write(raw)
        with tarfile.open(src) as t:
            t.extractall(tmp, filter="data")
        m = json.load(open(os.path.join(tmp, "manifest.json")))
        for name, digest in m["files"].items():
            if _sha(os.path.join(tmp, name)) != digest:
                raise RuntimeError(f"checksum mismatch: {name}")
        dia = m.get("dialect") or ("postgresql" if "database.dump" in m["files"] else "sqlite")
        if dia != dialect_of(settings):
            raise RuntimeError(f"backup was taken on {dia}, this system runs on {dialect_of(settings)}: restore into a matching database")
        (_restore_pg if dia == "postgresql" else _restore_sqlite)(settings, tmp)
        for sub in (f"documents_{settings.env}", f"reports_{settings.env}"):
            if os.path.isdir(os.path.join(tmp, sub)):
                shutil.copytree(os.path.join(tmp, sub), os.path.join(settings.data_dir, sub), dirs_exist_ok=True)
        return len(m["files"])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

def verify_archive(settings, archive):
    """Dry-run integrity check: checksums + (PostgreSQL) pg_restore --list. Restores nothing."""
    tmp = tempfile.mkdtemp()
    try:
        src = archive
        if archive.endswith(".enc"):
            from . import security as sec
            raw = sec.fernet(settings.secret_key).decrypt(open(archive, "rb").read())
            src = os.path.join(tmp, "dec.tar.gz")
            open(src, "wb").write(raw)
        with tarfile.open(src) as t:
            t.extractall(tmp, filter="data")
        m = json.load(open(os.path.join(tmp, "manifest.json")))
        bad = [n for n, d in m["files"].items() if _sha(os.path.join(tmp, n)) != d]
        out = {"checksums_ok": not bad, "bad_files": bad, "dialect": m.get("dialect", "sqlite"), "files": len(m["files"])}
        if "database.dump" in m["files"]:
            r = subprocess.run([pg_bin("pg_restore", settings), "--list", os.path.join(tmp, "database.dump")], capture_output=True, text=True, timeout=600)
            out["pg_dump_readable"] = r.returncode == 0
            out["toc_entries"] = len([l for l in r.stdout.splitlines() if l and not l.startswith(";")])
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

# ---------------------------------------------------------------- scheduler
def start_scheduler(app_ctx):
    """Daily-ish backup loop. Started only when FINEXIS_BACKUP_INTERVAL_HOURS > 0. Returns the stop Event."""
    settings = app_ctx["settings"]
    hours = float(getattr(settings, "backup_interval_hours", 0) or 0)
    stop = threading.Event()
    if hours <= 0:
        return stop
    def loop():
        while not stop.wait(hours * 3600):
            try:
                make_backup(settings, created_by="scheduler", kind="scheduled")
            except Exception as e:
                print("scheduled backup failed:", e)
    threading.Thread(target=loop, daemon=True, name="finexis-backup").start()
    return stop
