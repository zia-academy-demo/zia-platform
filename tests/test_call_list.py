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


def test_the_number_shows_as_a_call_link_and_a_missing_one_is_a_dash(env):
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
    # no box to write a number on the row: the man with none shows a dash and nothing else
    assert "ضيف رقم" not in page
    assert "—" in page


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


def test_the_seven_reasons_are_arabic_and_a_trial_lecture_is_one_of_them(env):
    from zia.today import FOLLOWUP_KINDS, kind_label
    from zia.i18n import tr
    assert list(FOLLOWUP_KINDS) == ["absence", "late", "cancelled", "unpaid", "renewal", "placement", "trial"]
    for kind, label in FOLLOWUP_KINDS.items():
        arabic = tr("ar", label)
        assert arabic != label, "%s has no Arabic" % kind
        assert all(not ("a" <= ch.lower() <= "z") for ch in arabic), "%s still carries Latin letters" % kind
    assert tr("ar", kind_label("late")) == "تأخير"
    # a follow-up opened by hand is not one of the reasons, and says so in the record
    assert "manual" not in FOLLOWUP_KINDS
    assert tr("ar", kind_label("manual")) == "متابعة يدوية"


def test_a_trial_request_opens_its_own_reason(env):
    app, info = env
    db = connect(app.config["DATABASE"])
    sid = info["students"][2]
    ex("INSERT INTO trial_requests(student_id,slots) VALUES(?,?)", (sid, "[]"), db=db)
    db.commit()
    from zia import services as S
    made = S.check_trial_requests(db)
    db.commit()
    assert made == 1
    assert q("SELECT COUNT(*) c FROM followups WHERE student_id=? AND kind='trial'", (sid,), one=True, db=db)["c"] == 1
    # running the check again does not double it
    assert S.check_trial_requests(db) == 0
    db.close()


def test_the_unpaid_check_reaches_a_running_enrolment_only_when_it_is_late(env):
    app, info = env
    from zia import services as S
    db = connect(app.config["DATABASE"])
    sid = info["students"][0]
    eid = q("SELECT id FROM enrollments WHERE student_id=? AND status='active'", (sid,), one=True, db=db)["id"]
    # nothing late yet: a man on his plan is not chased
    assert q("SELECT COUNT(*) c FROM followups WHERE kind='unpaid'", one=True, db=db)["c"] == 0
    S.check_unpaid(db)
    db.commit()
    assert q("SELECT COUNT(*) c FROM followups WHERE kind='unpaid'", one=True, db=db)["c"] == 0
    # an instalment whose date has come and gone is
    ex("INSERT INTO installments(enrollment_id,position,amount,due_date) VALUES(?,1,500,date('now','-5 days'))", (eid,), db=db)
    db.commit()
    S.check_unpaid(db)
    db.commit()
    assert q("SELECT COUNT(*) c FROM followups WHERE kind='unpaid'", one=True, db=db)["c"] == 1
    db.close()
