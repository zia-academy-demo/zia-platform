"""A backup that can actually restore the platform.

The database is copied through the SQLite backup API, not with a file copy: the live database runs in WAL mode, so
a plain copy of zia.db on its own can miss the most recent rows. The uploaded files go in the same archive, because
a database without them is not a working platform. Every archive carries a manifest with the integrity result and
the row counts, so a restore can be compared against it.
"""
import datetime
import json
import os
import sqlite3
import zipfile

KEEP = 14          # how many daily archives stay on disk
TABLES = ("users", "payments", "enrollments", "groups", "sessions", "attendance", "messages")


def _stamp():
    return datetime.datetime.now().strftime("%Y-%m-%d-%H%M")


def counts_of(db):
    out = {}
    for t in TABLES:
        try:
            out[t] = db.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0]
        except sqlite3.Error:
            out[t] = None
    return out


def make_backup(db_path, upload_dir, dest_dir, keep=KEEP):
    """Returns (archive path, manifest). Raises if the copy does not pass an integrity check."""
    os.makedirs(dest_dir, exist_ok=True)
    stamp = _stamp()
    tmp = os.path.join(dest_dir, ".zia-%s.db" % stamp)
    src = sqlite3.connect(db_path)
    try:
        dst = sqlite3.connect(tmp)
        try:
            src.backup(dst)                                  # WAL-safe: takes the newest committed rows with it
            dst.execute("PRAGMA journal_mode=DELETE")         # restores without needing a -wal file next to it
            ok = dst.execute("PRAGMA integrity_check").fetchone()[0]
            counts = counts_of(dst)
        finally:
            dst.close()
    finally:
        src.close()
    if ok != "ok":
        os.remove(tmp)
        raise RuntimeError("the backup copy failed its integrity check: %s" % ok)
    archive = os.path.join(dest_dir, "zia-%s.zip" % stamp)
    files = 0
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(tmp, "zia.db")
        if os.path.isdir(upload_dir):
            for root, _dirs, names in os.walk(upload_dir):
                for n in names:
                    p = os.path.join(root, n)
                    z.write(p, os.path.join("uploads", os.path.relpath(p, upload_dir)))
                    files += 1
        manifest = {"taken_at": stamp, "integrity": ok, "counts": counts, "uploaded_files": files,
                    "db_bytes": os.path.getsize(tmp)}
        z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=1))
    os.remove(tmp)
    _prune(dest_dir, keep)
    return archive, manifest


def _prune(dest_dir, keep):
    arch = sorted(f for f in os.listdir(dest_dir) if f.startswith("zia-") and f.endswith(".zip"))
    for f in (arch[:-keep] if keep else []):
        try:
            os.remove(os.path.join(dest_dir, f))
        except OSError:
            pass


def last_backup(dest_dir):
    if not os.path.isdir(dest_dir):
        return None
    arch = sorted(f for f in os.listdir(dest_dir) if f.startswith("zia-") and f.endswith(".zip"))
    if not arch:
        return None
    p = os.path.join(dest_dir, arch[-1])
    return {"path": p, "bytes": os.path.getsize(p), "name": arch[-1]}


def restore(archive, target_dir):
    """Unpack an archive into a throwaway directory. Returns the manifest. Nothing outside target_dir is touched."""
    os.makedirs(target_dir, exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        z.extractall(target_dir)
        manifest = json.loads(z.read("manifest.json").decode("utf-8")) if "manifest.json" in z.namelist() else {}
    return manifest
