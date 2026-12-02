#!/usr/bin/env python3
"""Zia Academy command line.  python manage.py init | run"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from zia.app import create_app  # noqa: E402


def main():
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["init", "run", "demo", "wipe-demo"])
    p.add_argument("--host", default=os.environ.get("ZIA_HOST", "127.0.0.1"))
    p.add_argument("--port", type=int, default=int(os.environ.get("ZIA_PORT", "8000")))
    a = p.parse_args()
    app = create_app({"SCHEDULER": a.cmd == "run"})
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
