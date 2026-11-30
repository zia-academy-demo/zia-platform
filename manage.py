#!/usr/bin/env python3
"""Zia Academy command line.  python manage.py init | demo | run | createadmin | tests"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from zia.app import create_app  # noqa: E402
from zia.db import connect  # noqa: E402
from zia import seed  # noqa: E402


def main():
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["init", "demo", "run", "createadmin"])
    p.add_argument("--host", default=os.environ.get("ZIA_HOST", "127.0.0.1"))
    p.add_argument("--port", type=int, default=int(os.environ.get("ZIA_PORT", "8000")))
    p.add_argument("--email", default="admin@zia.local")
    a = p.parse_args()
    app = create_app({"SCHEDULER": a.cmd == "run"})
    db = connect(app.config["DATABASE"])
    if a.cmd in ("init", "run", "demo"):
        c = seed.init_base(db)
        if c:
            print("\nFirst admin created.\n  Email:    %s\n  Password: %s\n  (you must change it at first sign-in)\n" % c)
    if a.cmd == "demo":
        print("Demo data added." if seed.demo(db) else "Demo data already there.")
        print("Demo logins (password %s): admin@zia-demo.test, teacher1@zia-demo.test, student1@zia-demo.test, management@zia-demo.test" % seed.DEMO_PASSWORD)
    if a.cmd == "createadmin":
        from werkzeug.security import generate_password_hash
        import secrets
        pw = secrets.token_urlsafe(9)
        db.execute("INSERT INTO users(name,email,role,password_hash,must_change_password) VALUES('Admin',?,?,?,1)", (a.email, "admin", generate_password_hash(pw)))
        db.commit()
        print("Created %s / %s" % (a.email, pw))
    db.close()
    if a.cmd == "run":
        from waitress import serve
        print("Zia Academy is running at http://%s:%d  (Ctrl+C to stop)" % (a.host, a.port))
        serve(app, host=a.host, port=a.port, threads=8)


if __name__ == "__main__":
    main()
