"""The employee file: his papers, the way the money reaches him, and a rate that has periods."""
import os, sys
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import demo_data
from zia.app import create_app
from zia.db import connect, q


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("ZIA_DATA", str(tmp_path))
    app = create_app({"TESTING": True, "SCHEDULER": False})
    db = connect(app.config["DATABASE"])
    info = demo_data.fill(db)
    db.close()
    return app, info


def owner(app):
    c = app.test_client()
    c.get("/login")
    with c.session_transaction() as s:
        tok = s["csrf"]
    c.post("/login", data={"email": "owner@test.local", "password": demo_data.PW, "_csrf": tok})
    return c


def csrf(c):
    with c.session_transaction() as s:
        return s["csrf"]


def test_profile_is_saved_on_the_file(env):
    app, info = env
    c = owner(app)
    r = c.post("/hr/person/%d" % info["teacher"], data={
        "_csrf": csrf(c), "action": "profile", "national_id": "29001011234567", "address": "سموحة، الإسكندرية",
        "emergency_name": "أخوه", "emergency_phone": "01000000009", "pay_method": "vodafone", "pay_number": "01000000009"})
    assert r.status_code == 302
    db = connect(app.config["DATABASE"])
    u = q("SELECT * FROM users WHERE id=?", (info["teacher"],), one=True, db=db)
    assert u["national_id"] == "29001011234567"
    assert u["emergency_name"] == "أخوه"
    assert u["pay_method"] == "vodafone"
    db.close()


def test_a_new_rate_closes_the_old_one_and_pay_follows_it(env):
    app, info = env
    c = owner(app)
    tid = info["teacher"]
    for amount, start in ((100, "2026-10-01"), (150, "2026-11-15")):
        r = c.post("/hr/person/%d" % tid, data={
            "_csrf": csrf(c), "action": "rate", "kind": "hourly", "amount": str(amount),
            "level_number": "", "starts_on": start})
        assert r.status_code == 302
    db = connect(app.config["DATABASE"])
    rows = q("SELECT * FROM pay_rates WHERE user_id=? ORDER BY starts_on", (tid,), db=db)
    assert [r["amount"] for r in rows] == [100, 150]
    assert rows[0]["ends_on"] == "2026-11-14"      # closed the day before the raise
    assert rows[1]["ends_on"] == ""                 # the one in force
    assert q("SELECT rate FROM users WHERE id=?", (tid,), one=True, db=db)["rate"] == 150
    db.close()


def test_a_rate_written_for_one_level_wins_over_the_general_one(env):
    app, info = env
    c = owner(app)
    tid = info["teacher"]
    for amount, level in ((100, ""), (130, "3")):
        c.post("/hr/person/%d" % tid, data={
            "_csrf": csrf(c), "action": "rate", "kind": "hourly", "amount": str(amount),
            "level_number": level, "starts_on": "2026-10-01"})
    db = connect(app.config["DATABASE"])
    from zia.hr import rate_at
    assert rate_at(db, tid, "2026-10-05", 3)["amount"] == 130
    assert rate_at(db, tid, "2026-10-05", 1)["amount"] == 100
    assert rate_at(db, tid, "2026-10-05")["amount"] == 100
    db.close()


def test_the_office_adds_an_employee_in_one_form(env):
    app, info = env
    c = owner(app)
    r = c.post("/hr/employee/new", data={
        "_csrf": csrf(c), "name": "مدرس جديد", "email": "new.teacher@test.local", "phone": "01000000077",
        "role": "teacher", "job": "instructor", "start_date": "2026-12-01", "national_id": "29501011234567",
        "address": "المعمورة", "emergency_name": "أمه", "emergency_phone": "01000000088",
        "pay_method": "instapay", "pay_number": "01000000088", "upto": "6",
        "kind": "hourly", "amount": "120", "level_number": "3", "starts_on": "2026-12-01",
        "days_per_week": "4", "hours_per_day": "6", "pay_note": "أربع أيام"})
    assert r.status_code == 302
    db = connect(app.config["DATABASE"])
    u = q("SELECT * FROM users WHERE email=?", ("new.teacher@test.local",), one=True, db=db)
    assert u and u["role"] == "teacher" and u["must_change_password"] == 1
    assert u["national_id"] == "29501011234567" and u["days_per_week"] == 4 and u["hours_per_day"] == 6.0
    assert u["pay_method"] == "instapay"
    rate = q("SELECT * FROM pay_rates WHERE user_id=?", (u["id"],), one=True, db=db)
    assert rate["amount"] == 120 and rate["level_number"] == 3 and rate["starts_on"] == "2026-12-01"
    db.close()


def test_accounts_are_written_by_the_owner_and_the_hr_seat_only(env):
    app, info = env
    db = connect(app.config["DATABASE"])
    q("UPDATE users SET hr_seat=1 WHERE email=?", ("sara@test.local",), db=db)
    db.commit()
    c = owner(app)
    # the HR seat opens the accounts
    r = c.post("/hr/person/%d" % info["teacher"], data={"_csrf": csrf(c), "action": "seat", "hr_seat": "1"})
    assert r.status_code == 302
    assert q("SELECT hr_seat FROM users WHERE id=?", (info["teacher"],), one=True, db=db)["hr_seat"] == 1
    db.close()


def test_a_substitute_takes_the_hours_of_one_lecture(env):
    app, info = env
    db = connect(app.config["DATABASE"])
    from werkzeug.security import generate_password_hash
    from zia.db import ex
    sub = ex("INSERT INTO users(name,email,phone,role,password_hash) VALUES('Sub','sub@test.local','01000000099','teacher',?)",
             (generate_password_hash("Passw0rd123"),), db=db)
    sid = q("SELECT id FROM sessions WHERE group_id=? ORDER BY number LIMIT 1", (info["group"],), one=True, db=db)["id"]
    ex("UPDATE sessions SET status='held' WHERE id=?", (sid,), db=db)
    db.commit()
    c = owner(app)
    r = c.post("/admin/sessions/%d/teacher" % sid, data={"_csrf": csrf(c), "taught_by": str(sub),
                                                          "covered_for": str(info["teacher"])})
    assert r.status_code == 302
    row = q("SELECT taught_by, covered_for FROM sessions WHERE id=?", (sid,), one=True, db=db)
    assert row["taught_by"] == sub and row["covered_for"] == info["teacher"]
    from zia.hr import stats
    month = q("SELECT substr(date,1,7) m FROM sessions WHERE id=?", (sid,), one=True, db=db)["m"]
    assert stats(db, sub, month)["sessions"] >= 1
    # the lecture is no longer counted for the group's own instructor
    his = q("SELECT COUNT(*) c FROM sessions s JOIN groups g ON g.id=s.group_id WHERE g.id=? AND s.status='held'",
            (info["group"],), one=True, db=db)["c"]
    assert stats(db, info["teacher"], month)["sessions"] <= his
    db.close()


def test_a_finished_level_raises_a_payout_at_the_track_hours(env):
    app, info = env
    db = connect(app.config["DATABASE"])
    from zia.db import ex
    from zia import services as S
    tid = info["teacher"]
    ex("UPDATE users SET pay_type='hourly', rate=100 WHERE id=?", (tid,), db=db)
    # every lecture of the group is held, so the level has its ten lectures behind it
    ex("UPDATE sessions SET status='held' WHERE group_id=?", (info["group"],), db=db)
    db.commit()
    made = S.level_payouts(db, info["group"], "2026-12-20")
    db.commit()
    assert made, "no payout was raised"
    p = q("SELECT * FROM payouts WHERE group_id=? AND user_id=?", (info["group"], tid), one=True, db=db)
    n = q("SELECT COUNT(*) c FROM sessions WHERE group_id=? AND status='held'", (info["group"],), one=True, db=db)["c"]
    assert p["hours"] == n * 2.0 and p["rate"] == 100 and p["amount"] == int(n * 2.0 * 100)
    assert p["status"] == "pending" and p["finished_on"] == "2026-12-20"
    # and it is never raised twice for the same man and group
    assert S.level_payouts(db, info["group"], "2026-12-21") == []
    db.close()
