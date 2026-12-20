"""A group opens before it has an instructor, and the pay starts the day he takes it over."""
import os, sys
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import demo_data
from zia.app import create_app
from zia.db import connect, q, ex
from zia import hr as H
from zia import services as S


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("ZIA_DATA", str(tmp_path))
    app = create_app({"TESTING": True, "SCHEDULER": False})
    db = connect(app.config["DATABASE"])
    info = demo_data.fill(db)
    db.close()
    return app, info


def owner_of(app):
    c = app.test_client()
    c.set_cookie("lang", "ar")
    c.get("/login")
    with c.session_transaction() as s:
        tok = s["csrf"]
    assert c.post("/login", data={"email": "owner@test.local", "password": demo_data.PW, "_csrf": tok}).status_code == 302
    return c, tok


def test_a_group_opens_before_it_has_an_instructor(env):
    app, info = env
    db = connect(app.config["DATABASE"])
    lv = q("SELECT id FROM levels ORDER BY number LIMIT 1", one=True, db=db)["id"]
    gid = S.create_group(db, "", lv, None, "online", [5, 0], "18:00", "19:30", 10, "2027-01-10")
    db.commit()
    g = q("SELECT * FROM groups WHERE id=?", (gid,), one=True, db=db)
    assert g["teacher_id"] is None and g["teacher_from"] == ""
    assert q("SELECT COUNT(*) c FROM sessions WHERE group_id=?", (gid,), one=True, db=db)["c"] == 10
    db.close()
    c, tok = owner_of(app)
    page = c.get("/admin/groups/%d" % gid).get_data(as_text=True)
    assert ("No instructor yet" in page) or ("بدون مدرس" in page)
    # and it does not start while it has none
    c.post("/admin/groups/%d/action" % gid, data={"action": "start", "_csrf": tok}, follow_redirects=True)
    db = connect(app.config["DATABASE"])
    assert q("SELECT status FROM groups WHERE id=?", (gid,), one=True, db=db)["status"] == "forming"
    db.close()
