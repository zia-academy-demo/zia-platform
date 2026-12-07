"""The owner must not hit a 403 on any staff screen: he runs the academy."""
import os, sys
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import demo_data
from zia.app import create_app
from zia.db import connect, q

STAFF_PREFIXES = ("/admin", "/management", "/hr", "/finance", "/ops", "/audit", "/prices", "/sales")


@pytest.fixture()
def owner_client(tmp_path, monkeypatch):
    monkeypatch.setenv("ZIA_DATA", str(tmp_path))
    app = create_app({"TESTING": True, "SCHEDULER": False})
    db = connect(app.config["DATABASE"])
    info = demo_data.fill(db)
    db.close()
    c = app.test_client()
    with c.session_transaction() as s:
        s["uid"] = 1
        s["csrf"] = "tok"
    return app, c, info


def test_owner_never_gets_403_on_a_staff_screen(owner_client):
    app, c, info = owner_client
    with app.test_request_context():
        from flask import url_for
        urls = set()
        for rule in app.url_map.iter_rules():
            if not str(rule).startswith(STAFF_PREFIXES) or "GET" not in rule.methods:
                continue
            if "<" in str(rule):        # detail pages are covered below with a real id
                continue
            urls.add(str(rule))
        assert len(urls) > 10, urls
        blocked = []
        for u in sorted(urls):
            r = c.get(u)
            if r.status_code == 403:
                blocked.append(u)
        assert not blocked, "owner blocked from: %s" % blocked


def test_owner_can_open_the_management_student_pages(owner_client):
    app, c, info = owner_client
    sid = info["students"][0]
    for u in ("/management", "/management/students", "/management/students/%d" % sid):
        r = c.get(u)
        assert r.status_code == 200, (u, r.status_code)
