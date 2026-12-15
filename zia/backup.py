"""A backup that can actually restore the platform.

The database is copied through the SQLite backup API, not with a file copy: the live database runs in WAL mode, so
a plain copy of zia.db on its own can miss the most recent rows. The uploaded files go in the same archive, because
a database without them is not a working platform. Every archive carries a manifest with the integrity result and
the row counts, so a restore can be compared against it.
"""
import base64
import datetime
import json
import os
import urllib.request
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
    partial = archive + ".part"      # written aside and moved into place, so an interrupted run never leaves a
    files = 0                        # half archive that looks like a backup
    with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as z:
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
    os.replace(partial, archive)
    os.remove(tmp)
    _prune(dest_dir, keep)
    for f in os.listdir(dest_dir):   # a run that was killed mid-way leaves a .part behind: clear it now
        if f.endswith(".part"):
            try:
                os.remove(os.path.join(dest_dir, f))
            except OSError:
                pass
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

SECRETS_PATH = os.environ.get("ZIA_SECRETS", "/home/ziaacademy/.zia-secrets.json")


def secrets():
    """The host's own secrets, kept in one file outside the repository: never in the code, never in git."""
    try:
        with open(SECRETS_PATH, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def offsite_configured(cfg=None):
    """True only when the host knows where to send the copy. Until then the off-site copy is not a promise anybody
    made, so the pages stay quiet about it instead of crying wolf every night."""
    cfg = cfg if cfg is not None else secrets()
    return bool((cfg.get("drive_upload_url") or "").strip() and (cfg.get("drive_upload_token") or "").strip())


def push_offsite(archive, data_dir, cfg=None, keep=KEEP):
    """Send the archive to the academy's Google Drive through the small script that lives there, and record what
    happened next to the archives. The record is written whether the copy worked or not, because the page and the
    overview read it: a copy that stops happening has to be visible, not quiet."""
    cfg = cfg if cfg is not None else secrets()
    url = (cfg.get("drive_upload_url") or "").strip()
    token = (cfg.get("drive_upload_token") or "").strip()
    if not url or not token:
        # nothing is set up, so there is nothing to report: no record is written and no page turns red for it
        return {"at": "", "ok": False, "configured": False, "name": os.path.basename(archive),
                "bytes": os.path.getsize(archive), "folder": "", "kept": None, "file_id": "",
                "error": "not set up"}
    rec = {"at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "ok": False,
           "name": os.path.basename(archive), "bytes": os.path.getsize(archive),
           "folder": cfg.get("drive_folder") or "", "kept": None, "file_id": "", "error": ""}
    if not url or not token:
        rec["error"] = "the Drive endpoint is not set on the host yet"
    else:
        try:
            with open(archive, "rb") as fh:
                payload = {"token": token, "name": rec["name"], "keep": int(keep),
                           "data": base64.b64encode(fh.read()).decode("ascii")}
            req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                         headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=180) as resp:
                out = json.loads(resp.read().decode("utf-8", "replace") or "{}")
            if out.get("ok"):
                rec["ok"] = True
                rec["folder"] = out.get("folder") or rec["folder"]
                rec["kept"] = out.get("kept")
                rec["file_id"] = out.get("id") or ""
            else:
                rec["error"] = (out.get("error") or "the script did not confirm the copy")[:300]
        except Exception as exc:                     # a failed copy must never break a page, but it must be visible
            rec["error"] = str(exc)[:300]
    try:
        os.makedirs(data_dir, exist_ok=True)
        with open(os.path.join(data_dir, OFFSITE_FILE), "w", encoding="utf-8") as fh:
            json.dump(rec, fh, ensure_ascii=False, indent=1)
    except OSError:
        pass
    return rec


OFFSITE_FILE = "offsite.json"
OFFSITE_STALE_H = 30        # a daily copy that has not landed in a day and a bit is a problem worth showing


def offsite_status(data_dir):
    """The last copy that left the hosting account, as the runner outside recorded it. A missing, broken or stale
    record is reported as a problem rather than hidden: a copy that lives somewhere else is only worth having if its
    silence is loud."""
    configured = offsite_configured()
    path = os.path.join(data_dir, OFFSITE_FILE)
    if not os.path.exists(path):
        return {"known": False, "healthy": None if not configured else False, "configured": configured}
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return {"known": False, "healthy": None if not configured else False, "configured": configured, "broken": True}
    at = None
    try:
        at = datetime.datetime.fromisoformat(str(d.get("at") or ""))
    except ValueError:
        at = None
    age_h = None
    if at is not None:
        now = datetime.datetime.now(at.tzinfo) if at.tzinfo else datetime.datetime.now()
        age_h = round((now - at).total_seconds() / 3600.0, 1)
    d["known"] = True
    d["age_h"] = age_h
    d["at_display"] = at.strftime("%d/%m/%Y %H:%M") if at is not None else ""
    d["stale"] = bool(age_h is None or age_h > OFFSITE_STALE_H)
    d["configured"] = configured
    # a copy nobody asked for yet cannot be late: the warning only exists once an endpoint is set
    d["healthy"] = (bool(d.get("ok")) and not d["stale"]) if configured else None
    return d
