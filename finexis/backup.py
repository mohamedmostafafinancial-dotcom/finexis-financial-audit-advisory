"""Backup and restore: consistent SQLite snapshot + documents + reports, with a SHA-256 manifest. (PostgreSQL: use pg_dump, see DEPLOYMENT_GUIDE.md)"""
import hashlib, json, os, shutil, sqlite3, tarfile, tempfile
from .db import now

def _sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""): h.update(c)
    return h.hexdigest()

def make_backup(settings, out_dir=None):
    if not settings.database_url.startswith("sqlite"):
        raise RuntimeError("built-in backup supports SQLite; use pg_dump for PostgreSQL")
    out_dir = out_dir or os.path.join(settings.data_dir, "backups"); os.makedirs(out_dir, exist_ok=True)
    tmp = tempfile.mkdtemp(); dbp = settings.database_url.replace("sqlite:///", "", 1)
    snap = os.path.join(tmp, "database.sqlite"); src = sqlite3.connect(dbp); dst = sqlite3.connect(snap); src.backup(dst); src.close(); dst.close()
    manifest = {"created": now().isoformat(), "env": settings.env, "files": {"database.sqlite": _sha(snap)}}
    out = os.path.join(out_dir, f"finexis_backup_{now().strftime('%Y%m%d_%H%M%S')}.tar.gz")
    with tarfile.open(out, "w:gz") as t:
        t.add(snap, "database.sqlite")
        for sub in (f"documents_{settings.env}", f"reports_{settings.env}"):
            d = os.path.join(settings.data_dir, sub)
            if os.path.isdir(d):
                for fn in os.listdir(d):
                    p = os.path.join(d, fn); t.add(p, f"{sub}/{fn}"); manifest["files"][f"{sub}/{fn}"] = _sha(p)
        mp = os.path.join(tmp, "manifest.json"); json.dump(manifest, open(mp, "w"), indent=1); t.add(mp, "manifest.json")
    shutil.rmtree(tmp); return out

def restore_backup(settings, archive):
    """Verifies every checksum before touching live data."""
    tmp = tempfile.mkdtemp()
    with tarfile.open(archive) as t:
        t.extractall(tmp, filter="data")
    m = json.load(open(os.path.join(tmp, "manifest.json")))
    for name, digest in m["files"].items():
        if _sha(os.path.join(tmp, name)) != digest:
            raise RuntimeError(f"checksum mismatch: {name}")
    dbp = settings.database_url.replace("sqlite:///", "", 1); os.makedirs(os.path.dirname(os.path.abspath(dbp)), exist_ok=True)
    shutil.copy(os.path.join(tmp, "database.sqlite"), dbp)
    for sub in (f"documents_{settings.env}", f"reports_{settings.env}"):
        if os.path.isdir(os.path.join(tmp, sub)):
            shutil.copytree(os.path.join(tmp, sub), os.path.join(settings.data_dir, sub), dirs_exist_ok=True)
    shutil.rmtree(tmp); return len(m["files"])
