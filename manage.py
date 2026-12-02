#!/usr/bin/env python3
"""Zia Academy command line.  python manage.py init | run"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from zia.app import create_app  # noqa: E402


def main():
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["init", "run", "wipe-demo"])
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
    if a.cmd == "run":
        from waitress import serve
        print("Zia Academy is running at http://%s:%d  (open /setup the first time)" % (a.host, a.port))
        serve(app, host=a.host, port=a.port, threads=8)
    else:
        print("Database ready. Open /setup in the browser to create the owner accounts.")


if __name__ == "__main__":
    main()
