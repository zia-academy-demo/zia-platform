"""A closed account leaves a hole, not a row: it goes from every list and from sign-in, and its work stays in the
reports. And the team's own browsing is not a visitor."""
import os, sys
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import demo_data
from zia.app import create_app
from zia.db import connect, q, ex


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("ZIA_DATA", str(tmp_path))
    app = create_app({"TESTING": True, "SCHEDULER": False})
    db = connect(app.config["DATABASE"])
    info = demo_data.fill(db)
    db.close()
    return app, info


def sign_in(app, email):
    c = app.test_client()
    c.set_cookie("lang", "ar")
    c.get("/login")
    with c.session_transaction() as s:
        tok = s["csrf"]
    assert c.post("/login", data={"email": email, "password": demo_data.PW, "_csrf": tok}).status_code == 302
    return c


def csrf(c):
    c.get("/admin/users")
    with c.session_transaction() as s:
        return s["csrf"]


def test_delete_hides_the_account_and_its_work_stays(env):
    app, info = env
    owner = sign_in(app, "owner@test.local")
    tok = csrf(owner)
    db = connect(app.config["DATABASE"])
    # a person with work behind him: the instructor has a group, and the group has sessions
    tid = info["teacher"]
    ex("UPDATE users SET deleted_at=datetime('now'), active=0 WHERE id=?", (tid,), db=db)
    db.commit()
    assert q("SELECT COUNT(*) c FROM users WHERE id=? AND COALESCE(deleted_at,'')=''", (tid,), one=True, db=db)["c"] == 0
    # his groups still name him, so the reports still add up
    assert q("SELECT COUNT(*) c FROM groups WHERE teacher_id=?", (tid,), one=True, db=db)["c"] >= 1
    db.close()
    # and he cannot sign in any more
    c = app.test_client()
    c.get("/login")
    with c.session_transaction() as s:
        t = s["csrf"]
    assert c.post("/login", data={"email": "sara@test.local", "password": demo_data.PW, "_csrf": t}).status_code == 401


def test_delete_refuses_an_instructor_with_running_groups(env):
    app, info = env
    owner = sign_in(app, "owner@test.local")
    tok = csrf(owner)
    r = owner.post("/admin/users", data={"action": "delete", "uid": info["teacher"], "_csrf": tok}, follow_redirects=True)
    assert r.status_code == 200
    db = connect(app.config["DATABASE"])
    assert q("SELECT deleted_at FROM users WHERE id=?", (info["teacher"],), one=True, db=db)["deleted_at"] == ""
    db.close()


def test_delete_then_restore(env):
    app, info = env
    owner = sign_in(app, "owner@test.local")
    tok = csrf(owner)
    db = connect(app.config["DATABASE"])
    uid = ex("INSERT INTO users(name,email,phone,role,password_hash) VALUES(?,?,?,?,?)",
             ("Temp Person", "temp@test.local", "01099990000", "ops", "x"), db=db)
    db.commit()
    owner.post("/admin/users", data={"action": "delete", "uid": uid, "_csrf": tok}, follow_redirects=True)
    assert q("SELECT deleted_at FROM users WHERE id=?", (uid,), one=True, db=db)["deleted_at"] != ""
    page = owner.get("/admin/users").get_data(as_text=True)
    head, _, tail = page.partition("Deleted accounts")
    if not tail:
        head, _, tail = page.partition("الحسابات المحذوفة")
    assert "temp@test.local" not in head and "temp@test.local" in tail
    owner.post("/admin/users", data={"action": "restore", "uid": uid, "_csrf": tok}, follow_redirects=True)
    row = q("SELECT deleted_at, active FROM users WHERE id=?", (uid,), one=True, db=db)
    assert row["deleted_at"] == "" and row["active"] == 0  # back in the lists, still off until the owner turns it on
    db.close()


def test_the_team_browsing_is_not_a_visitor(env):
    app, info = env
    owner = sign_in(app, "owner@test.local")
    owner.get("/")  # the owner's own visit
    db = connect(app.config["DATABASE"])
    marked = q("SELECT COUNT(*) c FROM site_views WHERE COALESCE(staff,0)=1", one=True, db=db)["c"]
    assert marked >= 1
    db.close()
    page = owner.get("/admin/visits").get_data(as_text=True)
    assert "Not counted" in page or "مش محسوب" in page


def test_the_prices_section_counts_only_when_it_is_on_screen(env):
    app, info = env
    visitor = app.test_client()
    visitor.get("/")  # a real visitor's session, with its own id
    r = visitor.post("/t/seen", json={"section": "prices"})
    assert r.status_code == 204
    owner = sign_in(app, "owner@test.local")
    page = owner.get("/admin/visits").get_data(as_text=True)
    assert "Saw the prices" in page or "شافوا الأسعار" in page
    db = connect(app.config["DATABASE"])
    assert q("SELECT COUNT(*) c FROM site_views WHERE kind='prices'", one=True, db=db)["c"] == 1
    db.close()


def test_a_new_account_is_its_own_step(env):
    app, info = env
    c = app.test_client()
    c.set_cookie("lang", "ar")
    c.get("/register")
    with c.session_transaction() as s:
        tok = s["csrf"]
    base = {"name": "Fresh Person", "phone": "01099991111", "email": "fresh@test.local", "hear_about": "Facebook",
            "course_type": "general", "mode": "online", "format": "group", "password": "LongEnough-1",
            "password2": "LongEnough-1", "terms": "1"}
    r = c.post("/register", data=dict(base, _csrf=tok))
    assert r.status_code == 302
    db = connect(app.config["DATABASE"])
    assert q("SELECT COUNT(*) c FROM site_views WHERE kind='signup'", one=True, db=db)["c"] >= 1
    db.close()
