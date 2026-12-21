"""The call sheet carries the number, the reason and the owner: a man is phoned from one screen, and what he says is
written once even when he is on the list for two reasons."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import demo_data
from zia.app import create_app
from zia.db import connect, q, ex
from zia import services as S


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


def token(c):
    c.get("/admin/today")
    with c.session_transaction() as s:
        return s["csrf"]


def test_the_number_shows_as_a_call_link_and_a_missing_one_is_written_in_place(env):
    app, info = env
    owner = sign_in(app, "owner@test.local")
    sid = info["students"][0]
    db = connect(app.config["DATABASE"])
    ex("UPDATE users SET phone='01011111111' WHERE id=?", (sid,), db=db)
    ex("UPDATE users SET phone='' WHERE id=?", (info["students"][2],), db=db)
    S.open_followup(db, sid, "absence", "غاب", None)
    db.commit()
    db.close()
    page = owner.get("/admin/today").get_data(as_text=True)
    assert "tel:01011111111" in page
    assert "wa.me/201011111111" in page
    # and the man with no number gets the box to write it
    assert "ضيف رقم" in page
    tok = token(owner)
    r = owner.post("/admin/today", data={"action": "phone", "uid": str(info["students"][2]), "phone": "01099990011",
                                         "_csrf": tok})
    assert r.status_code == 302
    db = connect(app.config["DATABASE"])
    assert q("SELECT phone FROM users WHERE id=?", (info["students"][2],), one=True, db=db)["phone"] == "01099990011"
    db.close()


def test_the_reason_filter_keeps_the_man_and_the_owner_filter_follows_him(env):
    app, info = env
    owner = sign_in(app, "owner@test.local")
    a, b = info["students"][0], info["students"][2]
    db = connect(app.config["DATABASE"])
    S.open_followup(db, a, "absence", "غاب", None)
    S.open_followup(db, b, "late", "اتأخر", None)
    ex("UPDATE followups SET assigned_to=? WHERE student_id=?", (info["teacher"], a), db=db)
    db.commit()
    db.close()
    absent = owner.get("/admin/today?kind=absence").get_data(as_text=True)
    assert "Ahmed Ali" in absent and "Omar Khaled" not in absent
    late = owner.get("/admin/today?kind=late").get_data(as_text=True)
    assert "Omar Khaled" in late and "Ahmed Ali" not in late
    mine = owner.get("/admin/today?who=none").get_data(as_text=True)
    assert "Omar Khaled" in mine and "Ahmed Ali" not in mine


def test_one_call_is_written_on_every_open_record_and_closing_needs_a_line(env):
    app, info = env
    owner = sign_in(app, "owner@test.local")
    sid = info["students"][0]
    db = connect(app.config["DATABASE"])
    f1 = S.open_followup(db, sid, "absence", "غاب", None)
    f2 = S.open_followup(db, sid, "late", "اتأخر", None)
    db.commit()
    db.close()
    tok = token(owner)
    # closing with no line is refused
    owner.post("/admin/today", data={"action": "called", "kind": "followup", "uid": str(sid),
                                     "fids": "%s,%s" % (f1, f2), "outcome": "close", "note": "", "_csrf": tok})
    db = connect(app.config["DATABASE"])
    assert q("SELECT COUNT(*) c FROM followups WHERE status='resolved' AND id IN (?,?)", (f1, f2), one=True, db=db)["c"] == 0
    db.close()
    owner.post("/admin/today", data={"action": "called", "kind": "followup", "uid": str(sid),
                                     "fids": "%s,%s" % (f1, f2), "outcome": "close", "note": "اتكلمت معاه ودفع", "_csrf": tok})
    db = connect(app.config["DATABASE"])
    assert q("SELECT COUNT(*) c FROM followups WHERE status='resolved' AND id IN (?,?)", (f1, f2), one=True, db=db)["c"] == 2
    assert q("SELECT COUNT(*) c FROM followup_log WHERE followup_id IN (?,?)", (f1, f2), one=True, db=db)["c"] == 2
    db.close()


def test_the_followups_page_opens_on_every_date(env):
    app, info = env
    owner = sign_in(app, "owner@test.local")
    sid = info["students"][0]
    db = connect(app.config["DATABASE"])
    fid = S.open_followup(db, sid, "absence", "غاب من زمان", None)
    ex("UPDATE followups SET created_at=datetime('now','-20 days') WHERE id=?", (fid,), db=db)
    db.commit()
    db.close()
    page = owner.get("/admin/followups").get_data(as_text=True)
    assert "غاب من زمان" in page
