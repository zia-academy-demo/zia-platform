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
