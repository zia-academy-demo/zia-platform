#!/usr/bin/env python3
"""Zia Academy command line.  python manage.py init | run"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from zia.app import create_app  # noqa: E402


def main():
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["init", "run", "demo", "wipe-demo", "backup", "restore-check", "preflight"])
    p.add_argument("--archive", default="")
    p.add_argument("--into", default="")
    p.add_argument("--host", default=os.environ.get("ZIA_HOST", "127.0.0.1"))
    p.add_argument("--port", type=int, default=int(os.environ.get("ZIA_PORT", "8000")))
    a = p.parse_args()
    app = create_app({"SCHEDULER": a.cmd == "run"})
    if a.cmd == "backup":
        from zia import backup
        data_dir = os.path.dirname(app.config["DATABASE"])
        path, man = backup.make_backup(app.config["DATABASE"], app.config["UPLOAD_DIR"],
                                       os.path.join(data_dir, "backups"))
        print("Backup:", path)
        print("Rows:", man["counts"], "uploaded files:", man["uploaded_files"])
        # the copy that leaves the account rides along, when the host has been told where to send it
        if backup.offsite_configured():
            rec = backup.push_offsite(path, data_dir)
            print("Off-site:", "ok" if rec["ok"] else "FAILED", rec.get("error") or rec.get("name"))
        return
    if a.cmd == "preflight":
        from zia import preflight, seo
        target = a.host if a.host.startswith("http") else seo.site()
        rows = preflight.run(target)
        width = max((len(r["name"]) for r in rows), default=10)
        for r in rows:
            print("%-4s %-*s %s" % ("PASS" if r["ok"] else "FAIL", width, r["name"], r["detail"]))
        print("\n%d of %d passed" % (sum(1 for r in rows if r["ok"]), len(rows)))
        return
    if a.cmd == "restore-check":
        # prove a backup comes back: unpack it somewhere throwaway and check it against its own manifest
        from zia import backup
        from zia.db import connect
        import sqlite3
        if not a.archive or not a.into:
            raise SystemExit("give --archive and --into")
        man = backup.restore(a.archive, a.into)
        db = sqlite3.connect(os.path.join(a.into, "zia.db"))
        ok = db.execute("PRAGMA integrity_check").fetchone()[0]
        got = backup.counts_of(db)
        db.close()
        same = all(got.get(k) == v for k, v in (man.get("counts") or {}).items())
        files = 0
        for _r, _d, names in os.walk(os.path.join(a.into, "uploads")):
            files += len(names)
        print("integrity:", ok, "| rows match the manifest:", same, "| uploaded files:", files,
              "of", man.get("uploaded_files"))
        print("counts now:", got)
        return
    if a.cmd == "wipe-demo":
        from zia.db import connect
        from zia.demo import wipe
        db = connect(app.config["DATABASE"])
        print("Removed:", wipe(db))
        db.close()
        return
    if a.cmd == "demo":
        # sample data for a first look: a small academy with one group, students, lectures and a quiz
        import secrets
        from zia.db import connect
        db = connect(app.config["DATABASE"])
        if db.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
            print("The database already has users, so sample data was not loaded.")
            db.close()
            return
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from tests import demo_data
        demo_data.PW = secrets.token_urlsafe(9)
        demo_data.fill(db)
        db.close()
        print("Sample data loaded. Sign in with any of these accounts, password: %s" % demo_data.PW)
        print("  owner@test.local (owner)   sara@test.local (teacher)   ahmed@test.local (student)   mona@test.local (student)")
        print("All of it is made up. python manage.py wipe-demo removes it.")
        return
    if a.cmd == "run":
        from waitress import serve
        print("Zia Academy is running at http://%s:%d  (open /setup the first time)" % (a.host, a.port))
        serve(app, host=a.host, port=a.port, threads=8)
    else:
        print("Database ready. Open /setup in the browser to create the owner accounts.")


if __name__ == "__main__":
    main()
