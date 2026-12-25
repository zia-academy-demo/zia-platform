import os, sys, re
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import demo_data
from zia.app import create_app
from zia.db import connect, q
from zia import seed
from zia.ar import AR


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("ZIA_DATA", str(tmp_path))
    app = create_app({"TESTING": True, "SCHEDULER": False})
    db = connect(app.config["DATABASE"])
    info = demo_data.fill(db)
    db.close()
    return app, info


def client(app, email=None, lang="ar"):
    c = app.test_client()
    c.set_cookie("lang", lang)
    if email:
        c.get("/login")
        with c.session_transaction() as s:
            tok = s["csrf"]
        assert c.post("/login", data={"email": email, "password": demo_data.PW, "_csrf": tok}).status_code == 302
    return c


def test_fresh_install_has_no_demo_data(tmp_path, monkeypatch):
    monkeypatch.setenv("ZIA_DATA", str(tmp_path))
    app = create_app({"TESTING": True, "SCHEDULER": False})
    db = connect(app.config["DATABASE"])
    assert q("SELECT COUNT(*) c FROM users", one=True, db=db)["c"] == 0
    assert q("SELECT COUNT(*) c FROM levels", one=True, db=db)["c"] == 14
    db.close()
    c = app.test_client()
    assert c.get("/register").status_code == 302  # no owner yet -> setup
    assert c.get("/setup").status_code == 200


def test_setup_creates_two_owners_with_forced_change(tmp_path, monkeypatch):
    monkeypatch.setenv("ZIA_DATA", str(tmp_path))
    app = create_app({"TESTING": True, "SCHEDULER": False})
    c = app.test_client()
    c.get("/setup")
    with c.session_transaction() as s:
        s["csrf"] = "t"
    r = c.post("/setup", data={"_csrf": "t", "name1": "A", "email1": "a@x.com", "name2": "B", "email2": "b@x.com", "password": "LongEnough-1", "password2": "LongEnough-1"})
    assert r.status_code == 302
    db = connect(app.config["DATABASE"])
    rows = q("SELECT role, must_change_password FROM users", db=db)
    assert [r["role"] for r in rows] == ["owner", "owner"] and all(r["must_change_password"] for r in rows)
    assert c.get("/setup").status_code == 404


def _reg_client(app):
    c = app.test_client()
    c.set_cookie("lang", "ar")
    c.get("/register")
    with c.session_transaction() as s:
        tok = s["csrf"]
    return c, tok


def test_register_asks_for_a_required_email(env):
    """The email is a required part of the account now, next to the mobile number, and it is stored on the user."""
    app, info = env
    base = {"name": "New Person", "phone": "01099998888", "hear_about": "Facebook", "course_type": "general",
            "mode": "online", "format": "group", "password": "LongEnough-1", "password2": "LongEnough-1",
            "terms": "1"}
    c, tok = _reg_client(app)
    assert c.post("/register", data=dict(base, _csrf=tok)).status_code == 400  # no email at all
    c, tok = _reg_client(app)
    assert c.post("/register", data=dict(base, _csrf=tok, email="not-an-email")).status_code == 400
    c, tok = _reg_client(app)
    assert c.post("/register", data=dict(base, _csrf=tok, email="New.Person@Example.com")).status_code == 302
    db = connect(app.config["DATABASE"])
    u = q("SELECT email, phone FROM users WHERE phone=?", ("01099998888",), one=True, db=db)
    db.close()
    assert u["email"] == "new.person@example.com" and u["phone"] == "01099998888"
    # the same address on a second account is refused instead of hitting the unique index
    c, tok = _reg_client(app)
    assert c.post("/register", data=dict(base, _csrf=tok, phone="01099997777", email="new.person@example.com")).status_code == 400


@pytest.mark.parametrize("lang", ["ar", "en"])
def test_every_page_renders(env, lang):
    app, info = env
    g = info["group"]
    assert client(app, None, lang).get("/").status_code == 200
    o = client(app, "owner@test.local", lang)
    for u in ["/admin", "/admin/groups", "/admin/groups?ct=kids", "/admin/groups/%d" % g, "/admin/students?ct=business&mode=online",
              "/admin/students/%d" % info["students"][0], "/admin/placement", "/admin/levels", "/admin/offers", "/admin/integrations",
              "/admin/instructors", "/admin/users", "/admin/automation", "/admin/levels/7/exam", "/notifications", "/placement"]:
        assert o.get(u).status_code == 200, u
    db = connect(app.config["DATABASE"])
    sid = q("SELECT id FROM sessions WHERE group_id=? ORDER BY number LIMIT 1", (g,), one=True, db=db)["id"]
    lv = q("SELECT level_id FROM groups WHERE id=?", (g,), one=True, db=db)["level_id"]
    db.close()
    # /admin/lectures is gone: the recorded free lectures were removed on purpose, so the page is not part of the net
    for u in ["/admin/meetings", "/admin/quiz?level=%d&no=1" % lv, "/admin/quiz"]:
        assert o.get(u).status_code == 200, u
    t = client(app, "sara@test.local", lang)
    for u in ["/teacher/groups/%d" % g, "/teacher/meetings", "/teacher/groups/%d/scores" % g, "/teacher/session/%d/grade" % sid]:
        assert t.get(u).status_code == 200, u
    s = client(app, "ahmed@test.local", lang)
    # /student/lectures went with the recorded free lectures, same as its admin page
    for u in ["/student", "/student/schedule", "/student/materials", "/notifications", "/student/meeting",
              "/student/session/%d" % sid, "/student/quiz/%d" % sid]:
        assert s.get(u).status_code == 200, u


def test_reviews_page_shows_the_count_the_date_and_the_google_link(env):
    """The rating block is only honest if the count, the day it was read and a way to check it all show together."""
    from zia.reviews import GOOGLE
    app, info = env
    for lang, date_words in (("ar", "%d %s %d" % (17, "ديسمبر", 2026)), ("en", "17 December 2026")):
        html = client(app, None, lang).get("/reviews").get_data(as_text=True)
        assert GOOGLE["rating"] in html
        assert "%d %s" % (GOOGLE["count"], "تقييم على جوجل" if lang == "ar" else "reviews on Google") in html
        assert "cid=%s" % GOOGLE["cid"] in html
        assert date_words in html, lang
        assert '"ratingValue": 4.9' in html and '"reviewCount": 65' in html


def test_the_slogan_is_never_translated(env):
    """«Get ready for the world» is part of the mark: it prints in English on the Arabic site too, and the old
    Arabic translation is gone from the wording table so nothing can bring it back."""
    from zia.ar import AR
    assert "Get ready for the world." not in AR
    app, info = env
    for lang in ("ar", "en"):
        html = client(app, None, lang).get("/").get_data(as_text=True)
        assert 'class="slogan" dir="ltr">Get ready for the world</span>' in html, lang
        assert "جهّز نفسك" not in html, lang


def test_absence_notifies_admin_and_student(env):
    app, info = env
    from zia import services as S
    db = connect(app.config["DATABASE"])
    sess = q("SELECT id FROM sessions WHERE group_id=? ORDER BY number LIMIT 1", (info["group"],), one=True, db=db)["id"]
    a, b, _ = info["students"]
    S.save_attendance(db, sess, {str(a): "absent", str(b): "present"}, info["teacher"])
    db.commit()
    assert q("SELECT COUNT(*) c FROM messages WHERE kind='absence'", one=True, db=db)["c"] == 2  # both owners
    assert q("SELECT COUNT(*) c FROM messages WHERE kind='absence_student' AND student_id=?", (a,), one=True, db=db)["c"] == 1


def test_no_telegram_anywhere():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for d, _, fs in os.walk(os.path.join(root, "zia")):
        for f in fs:
            if f.endswith((".py", ".html", ".js")) and f != "ar.py":
                assert "telegram" not in open(os.path.join(d, f)).read().lower(), f
    assert not any("تيليجرام" in v for v in AR.values())


def test_arabic_covers_ui_keys(env):
    keys = open("/tmp/allkeys.txt").read().split("\n") if os.path.exists("/tmp/allkeys.txt") else []
    assert all(k in AR for k in keys)


def test_teacher_sees_no_contact_or_pay(env):
    app, info = env
    t = client(app, "sara@test.local")
    html = t.get("/teacher/groups/%d" % info["group"]).get_data(as_text=True)
    assert "01011111111" not in html and "ahmed@test.local" not in html


def test_admin_dashboard_and_stepwise_placement(env):
    app, info = env
    o = client(app, "owner@test.local", "en")
    h = o.get("/admin").get_data(as_text=True)
    assert "Instructor" in h
    p = client(app, "ahmed@test.local", "en")
    r = p.get("/placement")
    assert r.status_code == 200
    assert p.get("/placement?s=2").status_code in (200, 302)

def test_register_needs_the_terms_box(env):
    """No account without the box: the registration is refused, and when it goes through the agreement is recorded."""
    app, info = env
    c, tok = _reg_client(app)
    base = {"name": "Terms Person", "phone": "01099990001", "email": "terms@example.com", "hear_about": "Google",
            "course_type": "general", "mode": "online", "format": "group",
            "password": "LongEnough-1", "password2": "LongEnough-1"}
    assert c.post("/register", data=dict(base, _csrf=tok)).status_code == 400
    db = connect(app.config["DATABASE"])
    assert q("SELECT 1 FROM users WHERE phone=?", ("01099990001",), one=True, db=db) is None
    db.close()
    c, tok = _reg_client(app)
    assert c.post("/register", data=dict(base, _csrf=tok, terms="1")).status_code == 302
    db = connect(app.config["DATABASE"])
    u = q("SELECT id FROM users WHERE phone=?", ("01099990001",), one=True, db=db)
    row = q("SELECT version FROM consents WHERE user_id=?", (u["id"],), one=True, db=db)
    db.close()
    assert row and row["version"]


# ---- the three doors on the registration page (25 December) ----
# A man who walks in and is not ready to pay yet wants something free, and a long form wears him out. The free
# doors ask for a name, a number and how he heard of us; the course keeps the whole form. Both write the same
# record, and the office completes the empty fields from his page.

def test_the_register_page_opens_on_the_free_door(env):
    app, info = env
    c = app.test_client()
    c.set_cookie("lang", "ar")
    free = c.get("/register").get_data(as_text=True)
    assert 'name="hear_about"' in free and 'name="password"' not in free
    assert 'name="email"' not in free
    plan = c.get("/register?intent=plan").get_data(as_text=True)
    assert 'name="password"' not in plan and 'value="plan"' in plan
    course = c.get("/register?intent=course").get_data(as_text=True)
    assert 'name="password"' in course and 'name="email"' in course and 'name="course_type"' in course


def test_the_free_doors_ask_for_three_things(env):
    app, info = env
    c, tok = _reg_client(app)
    base = {"name": "Free Person", "phone": "01099992222", "hear_about": "TikTok", "terms": "1"}
    assert c.post("/register", data=dict(base, _csrf=tok, intent="test")).status_code == 302
    db = connect(app.config["DATABASE"])
    u = q("SELECT * FROM users WHERE phone=?", ("01099992222",), one=True, db=db)
    st = q("SELECT * FROM students WHERE user_id=?", (u["id"],), one=True, db=db)
    con = q("SELECT version FROM consents WHERE user_id=?", (u["id"],), one=True, db=db)
    db.close()
    assert u["role"] == "student" and not u["email"]           # no email asked, so none stored
    assert st["hear_about"] == "TikTok"                        # the one answer he gave is kept
    assert st["course_type"] == "" and st["mode"] == ""        # what he was not asked stays empty
    assert con and con["version"]                              # the legal box is still there and recorded
    # and the same number cannot open a second record
    c2, tok2 = _reg_client(app)
    assert c2.post("/register", data=dict(base, _csrf=tok2, intent="plan")).status_code == 400


def test_a_free_door_still_needs_the_number_and_the_box(env):
    app, info = env
    c, tok = _reg_client(app)
    good = {"name": "Free Person", "phone": "01099992223", "hear_about": "Google", "terms": "1", "intent": "plan"}
    assert c.post("/register", data=dict(good, _csrf=tok, phone="123")).status_code == 400
    assert c.post("/register", data=dict(good, _csrf=tok, hear_about="")).status_code == 400
    assert c.post("/register", data=dict(good, _csrf=tok, terms="")).status_code == 400
    assert c.post("/register", data=dict(good, _csrf=tok)).status_code == 302


def test_the_course_door_keeps_the_long_form(env):
    app, info = env
    c, tok = _reg_client(app)
    base = {"name": "Course Person", "phone": "01099993333", "hear_about": "Facebook", "course_type": "ielts",
            "mode": "offline", "format": "private", "password": "LongEnough-1", "password2": "LongEnough-1",
            "terms": "1", "intent": "course"}
    assert c.post("/register", data=dict(base, _csrf=tok)).status_code == 400          # the email is still required
    c, tok = _reg_client(app)
    assert c.post("/register", data=dict(base, _csrf=tok, email="course@test.local")).status_code == 302
    db = connect(app.config["DATABASE"])
    u = q("SELECT id, email FROM users WHERE phone=?", ("01099993333",), one=True, db=db)
    st = q("SELECT * FROM students WHERE user_id=?", (u["id"],), one=True, db=db)
    db.close()
    assert u["email"] == "course@test.local"
    assert (st["course_type"], st["mode"], st["format"]) == ("ielts", "offline", "private")


def test_the_office_completes_a_lead_from_his_page(env):
    app, info = env
    c, tok = _reg_client(app)
    c.post("/register", data={"_csrf": tok, "intent": "test", "name": "Lead Person", "phone": "01099994444",
                              "hear_about": "A friend", "terms": "1"})
    db = connect(app.config["DATABASE"])
    uid = q("SELECT id FROM users WHERE phone=?", ("01099994444",), one=True, db=db)["id"]
    db.close()
    o = client(app, "owner@test.local", "en")
    page = o.get("/admin/students/%d" % uid).get_data(as_text=True)
    assert "Not chosen yet" in page and "Came in through a free door" in page
    tok2 = re.search(r'name="_csrf" value="([^"]+)"', page).group(1)
    r = o.post("/admin/students/%d/edit" % uid, data={"_csrf": tok2, "action": "save", "name": "Lead Person",
                                                 "phone": "01099994444", "email": "lead@test.local",
                                                 "course_type": "general", "mode": "online", "status": "booking"})
    assert r.status_code == 302
    db = connect(app.config["DATABASE"])
    st = q("SELECT course_type, mode FROM students WHERE user_id=?", (uid,), one=True, db=db)
    u = q("SELECT email FROM users WHERE id=?", (uid,), one=True, db=db)
    db.close()
    assert (st["course_type"], st["mode"]) == ("general", "online") and u["email"] == "lead@test.local"
