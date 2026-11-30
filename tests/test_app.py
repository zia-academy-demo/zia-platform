import glob
import io
import json
import os
import re
import sys
from datetime import datetime, timedelta

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zia import seed, services as S  # noqa: E402
from zia.ar import AR  # noqa: E402
from zia.app import create_app  # noqa: E402
from zia.db import connect, q  # noqa: E402

PW = seed.DEMO_PASSWORD


@pytest.fixture()
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("ZIA_DATA", str(tmp_path))
    a = create_app({"TESTING": True, "SCHEDULER": False})
    db = connect(a.config["DATABASE"])
    seed.init_base(db)
    seed.demo(db)
    db.close()
    return a


def login(app, email, pw=PW, lang="ar"):
    c = app.test_client()
    c.set_cookie("lang", lang)
    c.get("/login")
    with c.session_transaction() as s:
        tok = s["csrf"]
    r = c.post("/login", data={"email": email, "password": pw, "_csrf": tok})
    assert r.status_code == 302, r.data[:300]
    return c


def tok(c):
    with c.session_transaction() as s:
        if "csrf" not in s:
            c.get("/")
        return s.get("csrf") or c.get("/password") and s["csrf"]


def post(c, url, data=None, **kw):
    c.get("/password")  # makes sure a csrf token exists in the session
    with c.session_transaction() as s:
        t = s["csrf"]
    d = dict(data or {})
    d["_csrf"] = t
    return c.post(url, data=d, **kw)


def dbq(app, sql, args=()):
    db = connect(app.config["DATABASE"])
    try:
        return db.execute(sql, args).fetchall()
    finally:
        db.close()


ADMIN, TEACHER, STUDENT, MGMT = "admin@zia-demo.test", "teacher1@zia-demo.test", "student1@zia-demo.test", "management@zia-demo.test"
ADMIN_PAGES = ["/admin/groups", "/admin/groups/1", "/admin/students", "/admin/students/6", "/admin/payments", "/admin/private", "/admin/followups",
               "/admin/automation", "/admin/placement", "/admin/levels", "/admin/users", "/management", "/management/payments",
               "/admin/export/payments.csv", "/admin/export/students.csv"]
TEACHER_PAGES = ["/teacher/groups", "/teacher/groups/1", "/teacher/schedule", "/teacher/materials"]
STUDENT_PAGES = ["/student", "/student/schedule", "/student/materials", "/student/payments"]


@pytest.mark.parametrize("lang", ["ar", "en"])
def test_every_page_renders_for_every_role(app, lang):
    for email, pages in [(ADMIN, ADMIN_PAGES), (TEACHER, TEACHER_PAGES), (STUDENT, STUDENT_PAGES), (MGMT, ["/management", "/management/payments"])]:
        c = login(app, email, lang=lang)
        for p in pages:
            r = c.get(p)
            assert r.status_code == 200, (email, p, r.status_code)
            if p.endswith(".csv"):
                continue
            html = r.get_data(as_text=True)
            assert 'dir="%s"' % ("rtl" if lang == "ar" else "ltr") in html
            assert "Traceback" not in html


def test_public_pages(app):
    c = app.test_client()
    assert c.get("/login").status_code == 200
    assert c.get("/placement").status_code == 200
    assert c.get("/admin/groups").status_code == 302
    assert c.get("/nope").status_code == 404


def test_roles_are_isolated(app):
    s = login(app, STUDENT)
    for p in ["/admin/groups", "/admin/students", "/admin/payments", "/management", "/teacher/groups", "/admin/export/payments.csv"]:
        assert s.get(p).status_code == 403, p
    t = login(app, TEACHER)
    for p in ["/admin/groups", "/admin/students/6", "/admin/payments", "/management", "/student", "/admin/users"]:
        assert t.get(p).status_code == 403, p
    m = login(app, MGMT)
    for p in ["/admin/groups", "/admin/students", "/admin/payments", "/teacher/groups"]:
        assert m.get(p).status_code == 403, p
    # management cannot write
    assert post(m, "/admin/payments/1/approve").status_code == 403
    # teacher cannot open another teacher's group
    gid = dbq(app, "SELECT id FROM groups WHERE teacher_id!=(SELECT id FROM users WHERE email=?) LIMIT 1", (TEACHER,))[0]["id"]
    assert t.get("/teacher/groups/%d" % gid).status_code == 403
    # teacher cannot mark attendance for someone else's session
    sid = dbq(app, "SELECT id FROM sessions WHERE group_id=?", (gid,))[0]["id"]
    assert post(t, "/teacher/attendance/%d" % sid, {"m_1": "present"}).status_code == 403


def test_teacher_does_not_see_phone_numbers(app):
    t = login(app, TEACHER)
    html = t.get("/teacher/groups/1").get_data(as_text=True)
    assert "0101234" not in html
    s = login(app, STUDENT)
    assert "0101234" not in s.get("/student").get_data(as_text=True)


def test_csrf_and_auth_basics(app):
    c = app.test_client()
    c.get("/login")
    assert c.post("/login", data={"email": ADMIN, "password": PW}).status_code == 400
    c.get("/login")
    with c.session_transaction() as s:
        t = s["csrf"]
    assert c.post("/login", data={"email": ADMIN, "password": "wrong", "_csrf": t}).status_code == 401
    a = login(app, ADMIN)
    assert a.post("/admin/groups/new", data={"name": "x"}).status_code == 400
    r = a.get("/admin/groups")
    assert r.headers["X-Frame-Options"] == "DENY" and "Content-Security-Policy" in r.headers
    # open redirect blocked
    c2 = app.test_client()
    c2.get("/login")
    with c2.session_transaction() as s:
        t = s["csrf"]
    r = c2.post("/login?next=//evil.com", data={"email": ADMIN, "password": PW, "_csrf": t})
    assert r.headers["Location"] in ("/", "http://localhost/")


def test_login_rate_limit(app):
    c = app.test_client()
    c.get("/login")
    with c.session_transaction() as s:
        t = s["csrf"]
    codes = [c.post("/login", data={"email": "who@x.com", "password": "bad%d" % i, "_csrf": t}).status_code for i in range(10)]
    assert 429 in codes
    # even the right password is blocked while throttled
    assert c.post("/login", data={"email": "who@x.com", "password": PW, "_csrf": t}).status_code == 429


def test_first_login_forces_password_change(app):
    a = login(app, ADMIN)
    new_student(app, a, "New Kid", "kid@x.com", 1)
    class pw:  # noqa
        @staticmethod
        def group(_):
            return PWS["kid@x.com"]
    k = login(app, "kid@x.com", pw.group(1))
    assert k.get("/student").status_code == 302  # forced to /password
    assert post(k, "/password", {"old": pw.group(1), "new": "short", "new2": "short"}).status_code == 200
    r = post(k, "/password", {"old": pw.group(1), "new": "NewPassw0rd!", "new2": "NewPassw0rd!"})
    assert r.status_code == 302
    assert k.get("/student").status_code == 200


def test_group_creation_makes_10_sessions_two_per_week(app):
    a = login(app, ADMIN)
    start = (datetime.now() + timedelta(days=30)).date()
    r = post(a, "/admin/groups/new", {"name": "T Group", "level_id": 4, "teacher_id": 1, "mode": "online", "days": ["0", "3"], "start_time": "17:00",
                                      "end_time": "18:30", "capacity": 6, "start_date": start.isoformat(), "min_students": 3})
    assert r.status_code == 302
    gid = dbq(app, "SELECT id FROM groups WHERE name='T Group'")[0]["id"]
    ss = dbq(app, "SELECT * FROM sessions WHERE group_id=? ORDER BY number", (gid,))
    assert len(ss) == 10
    wd = {datetime.strptime(s["date"], "%Y-%m-%d").weekday() for s in ss}
    assert wd == {0, 3}
    assert (datetime.strptime(ss[-1]["date"], "%Y-%m-%d") - datetime.strptime(ss[0]["date"], "%Y-%m-%d")).days <= 5 * 7  # about five weeks
    # validation
    for bad in [{"days": ["0"]}, {"days": ["0", "1", "2"]}, {"end_time": "16:00"}, {"name": ""}]:
        d = {"name": "Bad", "level_id": 4, "mode": "online", "days": ["0", "3"], "start_time": "17:00", "end_time": "18:30", "capacity": 6, "start_date": start.isoformat()}
        d.update(bad)
        n0 = len(dbq(app, "SELECT id FROM groups"))
        post(a, "/admin/groups/new", d)
        assert len(dbq(app, "SELECT id FROM groups")) == n0, bad


PWS = {}


def new_student(app, a, name, email, level=6):
    r = post(a, "/admin/students/new", {"name": name, "email": email, "phone": "0100000%04d" % abs(hash(email) % 9999), "level_id": level})
    sid = dbq(app, "SELECT id FROM users WHERE email=?", (email,))[0]["id"]
    html = a.get("/admin/students/%d" % sid).get_data(as_text=True)  # the temporary password is flashed here, once
    m = re.search(re.escape(email) + r" / ([A-Za-z0-9_-]+)", html)
    assert m, "temporary password not shown"
    PWS[email] = m.group(1)
    return sid


def test_payment_seats_student_then_waitlist_then_promotion(app):
    a = login(app, ADMIN)
    start = (datetime.now() + timedelta(days=20)).date().isoformat()
    post(a, "/admin/groups/new", {"name": "Tiny", "level_id": 8, "mode": "offline", "days": ["1", "3"], "start_time": "10:00", "end_time": "11:30",
                                  "capacity": 1, "start_date": start, "min_students": 1})
    gid = dbq(app, "SELECT id FROM groups WHERE name='Tiny'")[0]["id"]
    price = dbq(app, "SELECT price FROM levels WHERE number=8")[0]["price"]
    s1, s2 = new_student(app, a, "One", "one@x.com", 8), new_student(app, a, "Two", "two@x.com", 8)
    e1 = dbq(app, "SELECT id FROM enrollments WHERE student_id=?", (s1,))[0]["id"]
    e2 = dbq(app, "SELECT id FROM enrollments WHERE student_id=?", (s2,))[0]["id"]
    # partial payment does not seat
    post(a, "/admin/payments/new", {"eid": e1, "amount": price - 100, "method": "cash"})
    assert dbq(app, "SELECT status FROM enrollments WHERE id=?", (e1,))[0]["status"] == "pending_payment"
    post(a, "/admin/payments/new", {"eid": e1, "amount": 100, "method": "wallet"})
    assert dbq(app, "SELECT status, group_id FROM enrollments WHERE id=?", (e1,))[0]["group_id"] == gid
    # second paid student: no seat -> waitlist
    post(a, "/admin/payments/new", {"eid": e2, "amount": price, "method": "instapay", "reference": "IP1"})
    assert dbq(app, "SELECT status FROM enrollments WHERE id=?", (e2,))[0]["status"] == "waitlist"
    # remove first student: second one is promoted automatically
    post(a, "/admin/groups/%d/action" % gid, {"action": "remove", "eid": e1})
    r = dbq(app, "SELECT status, group_id FROM enrollments WHERE id=?", (e2,))[0]
    assert (r["status"], r["group_id"]) == ("active", gid)
    # welcome message logged
    assert dbq(app, "SELECT 1 FROM messages WHERE student_id=? AND kind='welcome'", (s2,))
    # adding a new group for the level promotes waitlisted students too
    s3 = new_student(app, a, "Three", "three@x.com", 8)
    e3 = dbq(app, "SELECT id FROM enrollments WHERE student_id=?", (s3,))[0]["id"]
    post(a, "/admin/payments/new", {"eid": e3, "amount": price, "method": "cash"})
    assert dbq(app, "SELECT status FROM enrollments WHERE id=?", (e3,))[0]["status"] == "waitlist"
    post(a, "/admin/groups/new", {"name": "Tiny2", "level_id": 8, "mode": "offline", "days": ["0", "2"], "start_time": "10:00", "end_time": "11:30", "capacity": 4, "start_date": start})
    assert dbq(app, "SELECT status FROM enrollments WHERE id=?", (e3,))[0]["status"] == "active"


def test_student_uploads_transfer_and_admin_approves(app):
    a = login(app, ADMIN)
    sid = new_student(app, a, "Pay Student", "pay@x.com", 1)
    start = (datetime.now() + timedelta(days=15)).date().isoformat()
    post(a, "/admin/groups/new", {"name": "L1 new", "level_id": 1, "mode": "offline", "days": ["5", "6"], "start_time": "10:00", "end_time": "11:30", "capacity": 8, "start_date": start})
    pw = PWS["pay@x.com"]
    s = login(app, "pay@x.com", pw)
    post(s, "/password", {"old": pw, "new": "NewPassw0rd!", "new2": "NewPassw0rd!"})
    eid = dbq(app, "SELECT id FROM enrollments WHERE student_id=?", (sid,))[0]["id"]
    # no file -> rejected input
    assert post(s, "/student/payments", {"eid": eid, "method": "instapay"}).status_code == 302
    assert not dbq(app, "SELECT 1 FROM payments WHERE student_id=?", (sid,))
    # bad extension
    r = post(s, "/student/payments", {"eid": eid, "method": "instapay", "proof": (io.BytesIO(b"x"), "evil.exe")}, content_type="multipart/form-data")
    assert not dbq(app, "SELECT 1 FROM payments WHERE student_id=?", (sid,))
    # a valid screenshot (PNG header)
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 50
    post(s, "/student/payments", {"eid": eid, "method": "instapay", "amount": "2850", "reference": "R1", "proof": (io.BytesIO(png), "proof.png")}, content_type="multipart/form-data")
    p = dbq(app, "SELECT * FROM payments WHERE student_id=?", (sid,))[0]
    assert p["status"] == "pending" and p["proof_file"]
    assert dbq(app, "SELECT status FROM enrollments WHERE id=?", (eid,))[0]["status"] == "pending_payment"
    assert s.get("/files/proof/%d" % p["id"]).status_code == 200
    other = login(app, STUDENT)
    assert other.get("/files/proof/%d" % p["id"]).status_code == 403
    post(a, "/admin/payments/%d/approve" % p["id"])
    assert dbq(app, "SELECT status FROM enrollments WHERE id=?", (eid,))[0]["status"] == "active"
    assert "2850" in s.get("/student/payments").get_data(as_text=True).replace(",", "")


def test_attendance_creates_followup_and_message(app):
    t = login(app, TEACHER)
    gid = 1
    sess = dbq(app, "SELECT * FROM sessions WHERE group_id=? AND status='scheduled' ORDER BY number LIMIT 1", (gid,))[0]
    mem = dbq(app, "SELECT student_id FROM enrollments WHERE group_id=? AND status='active'", (gid,))
    marks = {"m_%d" % m["student_id"]: "absent" for m in mem[:1]}
    for m in mem[1:]:
        marks["m_%d" % m["student_id"]] = "present"
    r = post(t, "/teacher/attendance/%d" % sess["id"], marks)
    assert r.status_code == 302
    assert dbq(app, "SELECT status FROM sessions WHERE id=?", (sess["id"],))[0]["status"] == "held"
    assert len(dbq(app, "SELECT * FROM attendance WHERE session_id=?", (sess["id"],))) == len(mem)
    absent = mem[0]["student_id"]
    st = S.attendance_stats(connect(app.config["DATABASE"]), absent, gid)
    assert st["absent"] >= 1
    # a student with >=2 absences has an open absence follow-up and a logged message
    db = connect(app.config["DATABASE"])
    bad = [r for r in db.execute("SELECT student_id FROM enrollments WHERE group_id=1 AND status='active'") if S.attendance_stats(db, r["student_id"], 1)["absent"] >= 2]
    assert bad
    assert db.execute("SELECT 1 FROM followups WHERE student_id=? AND kind='absence' AND status!='resolved'", (bad[0]["student_id"],)).fetchone()
    assert db.execute("SELECT 1 FROM messages WHERE student_id=? AND kind='absence'", (bad[0]["student_id"],)).fetchone()
    db.close()
    # invalid status is ignored
    post(t, "/teacher/attendance/%d" % sess["id"], {"m_%d" % absent: "hacked"})
    assert dbq(app, "SELECT status FROM attendance WHERE session_id=? AND student_id=?", (sess["id"], absent))[0]["status"] == "absent"
    # student of another group cannot be marked through this group's session
    other = dbq(app, "SELECT student_id FROM enrollments WHERE group_id=2 AND status='active' LIMIT 1")[0]["student_id"]
    post(t, "/teacher/attendance/%d" % sess["id"], {"m_%d" % other: "present"})
    assert not dbq(app, "SELECT 1 FROM attendance WHERE session_id=? AND student_id=?", (sess["id"], other))


def test_followup_log_and_resolve(app):
    a = login(app, ADMIN)
    fid = dbq(app, "SELECT id FROM followups WHERE status='open' LIMIT 1")[0]["id"]
    post(a, "/admin/followups/%d/log" % fid, {"channel": "whatsapp", "note": "Called, will come Sunday", "next_action_at": "2030-01-01"})
    r = dbq(app, "SELECT status, last_contact_at FROM followups WHERE id=?", (fid,))[0]
    assert r["status"] == "contacted" and r["last_contact_at"]
    post(a, "/admin/followups/%d/log" % fid, {"channel": "call", "note": "Back", "resolve": "1"})
    assert dbq(app, "SELECT status FROM followups WHERE id=?", (fid,))[0]["status"] == "resolved"
    assert len(dbq(app, "SELECT 1 FROM followup_log WHERE followup_id=?", (fid,))) == 2
    html = a.get("/admin/followups").get_data(as_text=True)
    assert "wa.me/20" in html


def test_finish_level_moves_students_up_and_opens_renewal(app):
    a = login(app, ADMIN)
    mem = [r["student_id"] for r in dbq(app, "SELECT student_id FROM enrollments WHERE group_id=1 AND status='active'")]
    post(a, "/admin/groups/1/action", {"action": "complete"})
    assert dbq(app, "SELECT status FROM groups WHERE id=1")[0]["status"] == "completed"
    for sid in mem:
        assert dbq(app, "SELECT l.number n FROM students s JOIN levels l ON l.id=s.level_id WHERE user_id=?", (sid,))[0]["n"] == 2
        assert dbq(app, "SELECT 1 FROM enrollments e JOIN levels l ON l.id=e.level_id WHERE e.student_id=? AND l.number=2 AND e.status IN ('pending_payment','waitlist','active')", (sid,))
        assert dbq(app, "SELECT 1 FROM followups WHERE student_id=? AND kind='renewal'", (sid,))


def test_level_12_has_no_next_level(app):
    db = connect(app.config["DATABASE"])
    assert db.execute("SELECT COUNT(*) c FROM levels").fetchone()["c"] == 12
    assert all((r["weeks"], r["lectures"], r["per_week"]) == (5, 10, 2) for r in db.execute("SELECT * FROM levels"))
    db.close()


def test_placement_test(app):
    db = connect(app.config["DATABASE"])
    qs = db.execute("SELECT * FROM placement_questions ORDER BY band").fetchall()
    assert len(qs) == 24
    perfect = {str(r["id"]): r["answer"] for r in qs}
    c, tot, lvl = S.score_placement(db, perfect)
    assert (c, tot, lvl) == (24, 24, 12)
    assert S.score_placement(db, {})[2] == 1
    half = {str(r["id"]): r["answer"] for r in qs if r["band"] <= 4}
    assert S.score_placement(db, half)[2] == 5
    # a good score in a high band does not skip failed lower bands
    high = {str(r["id"]): r["answer"] for r in qs if r["band"] >= 9}
    assert S.score_placement(db, high)[2] == 1
    db.close()
    c = app.test_client()
    c.get("/placement")
    with c.session_transaction() as s:
        t = s["csrf"]
    data = {"_csrf": t, "name": "Candidate", "phone": "01055556666"}
    for r in qs:
        data["q%d" % r["id"]] = r["answer"] if r["band"] <= 3 else 0 if r["answer"] != 0 else 1
    r = c.post("/placement", data=data)
    assert r.status_code == 200
    row = dbq(app, "SELECT * FROM placement_attempts WHERE name='Candidate'")[0]
    assert row["suggested_level"] == 4 and row["correct"] >= 6
    assert c.post("/placement", data={"_csrf": t, "name": "", "phone": "1"}).status_code == 400
    a = login(app, ADMIN)
    assert "Candidate" in a.get("/admin/placement").get_data(as_text=True)
    post(a, "/admin/students/new", {"name": "Candidate", "email": "cand@x.com", "level_id": 4, "attempt_id": row["id"], "phone": "01055556666"})
    assert dbq(app, "SELECT status FROM placement_attempts WHERE id=?", (row["id"],))[0]["status"] == "converted"


def test_reminders_24h_and_1h_are_sent_once(app):
    db = connect(app.config["DATABASE"])
    s = db.execute("SELECT * FROM sessions WHERE group_id=3 AND status='scheduled' ORDER BY number LIMIT 1").fetchone()
    start = datetime.strptime(s["date"] + " " + s["start_time"], "%Y-%m-%d %H:%M")
    r1 = S.run_checks(db, start - timedelta(hours=23))
    assert r1["reminders"] == 3
    assert S.run_checks(db, start - timedelta(hours=22))["reminders"] == 0  # no duplicates
    r2 = S.run_checks(db, start - timedelta(minutes=50))
    assert r2["reminders"] == 3
    kinds = {r["kind"] for r in db.execute("SELECT kind FROM messages WHERE kind LIKE 'reminder%'")}
    assert kinds == {"reminder24h", "reminder1h"}
    assert "meet.example.com" in " ".join(r["body"] for r in db.execute("SELECT body FROM messages WHERE kind='reminder1h'"))
    db.close()


def test_telegram_hooks_without_network(app):
    db = connect(app.config["DATABASE"])
    sent = []
    S.TG_SEND = lambda token, chat, text: sent.append((token, chat, text)) or True
    try:
        sid = db.execute("SELECT id FROM users WHERE email=?", (STUDENT,)).fetchone()["id"]
        S.send_message(db, sid, "t", "hello")
        assert not sent and db.execute("SELECT status FROM messages WHERE kind='t'").fetchone()["status"] == "logged"
        from zia.db import set_setting
        set_setting("telegram_token", "TOKEN", db=db)
        db.execute("UPDATE users SET telegram_code='abc123' WHERE id=?", (sid,))
        api = lambda url: {"result": [{"update_id": 5, "message": {"text": "/start abc123", "chat": {"id": 777}}}]}
        off = S.poll_telegram_once(db, "TOKEN", 0, api=api)
        assert off == 6
        assert db.execute("SELECT telegram_chat_id FROM users WHERE id=?", (sid,)).fetchone()[0] == "777"
        S.send_message(db, sid, "t2", "hi again")
        assert sent[-1][1] == "777" and db.execute("SELECT status,channel FROM messages WHERE kind='t2'").fetchone()["status"] == "sent"
        S.TG_SEND = lambda *a: (_ for _ in ()).throw(RuntimeError("net down"))
        S.send_message(db, sid, "t3", "x")
        assert db.execute("SELECT status FROM messages WHERE kind='t3'").fetchone()["status"] == "failed"
    finally:
        S.TG_SEND = S._tg_http
        db.close()


def test_private_sessions_clash_and_paid(app):
    a = login(app, ADMIN)
    d = (datetime.now() + timedelta(days=40)).date().isoformat()
    base = {"student_id": 5, "teacher_id": 1, "mode": "online", "date": d, "start_time": "16:00", "end_time": "17:00", "price": 700}
    post(a, "/admin/private/new", base)
    n = len(dbq(app, "SELECT id FROM private_sessions"))
    post(a, "/admin/private/new", dict(base, start_time="16:30", end_time="17:30"))
    assert len(dbq(app, "SELECT id FROM private_sessions")) == n  # clash rejected
    post(a, "/admin/private/new", dict(base, start_time="18:00", end_time="17:00"))
    assert len(dbq(app, "SELECT id FROM private_sessions")) == n
    pid = dbq(app, "SELECT id FROM private_sessions WHERE date=?", (d,))[0]["id"]
    post(a, "/admin/private/%d/paid" % pid)
    assert dbq(app, "SELECT paid FROM private_sessions WHERE id=?", (pid,))[0]["paid"] == 1


def test_materials_access_control_and_upload(app):
    t = login(app, TEACHER)
    r = post(t, "/admin/groups/1/material", {"title": "Doc", "kind": "pdf", "notify": "1", "file": (io.BytesIO(b"%PDF-1.4 hi"), "doc.pdf")}, content_type="multipart/form-data")
    assert r.status_code == 302
    m = dbq(app, "SELECT * FROM materials WHERE title='Doc'")[0]
    assert t.get("/files/material/%d" % m["id"]).status_code == 200
    assert login(app, STUDENT).get("/files/material/%d" % m["id"]).status_code == 200  # member of group 1
    outsider = login(app, "student12@zia-demo.test")
    assert outsider.get("/files/material/%d" % m["id"]).status_code == 403
    t2 = login(app, "teacher2@zia-demo.test")
    assert t2.get("/files/material/%d" % m["id"]).status_code == 403
    assert post(t2, "/admin/groups/1/material", {"title": "Hack", "url": "https://x.com"}).status_code == 403
    assert post(t, "/admin/groups/1/material", {"title": "Bad", "file": (io.BytesIO(b"x"), "a.php")}, content_type="multipart/form-data").status_code == 302
    assert not dbq(app, "SELECT 1 FROM materials WHERE title='Bad'")
    assert dbq(app, "SELECT 1 FROM messages WHERE kind='material'")


def test_management_numbers_match_database(app):
    k = S.kpis(connect(app.config["DATABASE"]))
    db = connect(app.config["DATABASE"])
    assert k["active_students"] == db.execute("SELECT COUNT(DISTINCT student_id) FROM enrollments WHERE status='active'").fetchone()[0]
    assert len(k["revenue_by_month"]) == 6
    html = login(app, MGMT).get("/management").get_data(as_text=True)
    assert "{:,}".format(k["revenue_month"]) in html


def test_every_template_string_is_translated():
    keys = set()
    for f in glob.glob(os.path.join(os.path.dirname(__file__), "..", "zia", "templates", "**", "*.html"), recursive=True):
        keys |= set(re.findall(r"_\('((?:[^'\\]|\\.)*)'\)", open(f).read()))
    missing = sorted(k for k in keys if k not in AR)
    assert not missing, missing


def test_arabic_pages_contain_arabic_and_no_untranslated_nav(app):
    c = login(app, ADMIN, lang="ar")
    html = c.get("/admin/groups").get_data(as_text=True)
    for w in ["المجموعات", "الطلاب", "المدفوعات", "المتابعة"]:
        assert w in html
    e = login(app, ADMIN, lang="en").get("/admin/groups").get_data(as_text=True)
    assert "Groups" in e and "المجموعات" not in e


def test_xss_is_escaped(app):
    a = login(app, ADMIN)
    post(a, "/admin/students/new", {"name": "<script>alert(1)</script>", "email": "xss@x.com", "level_id": 1})
    html = a.get("/admin/students").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in html and "&lt;script&gt;" in html
