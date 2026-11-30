"""Zia Academy management platform: Flask application."""
import csv
import io
import json
import os
import secrets
import threading
import time
from datetime import timedelta
from functools import wraps

from flask import (Flask, abort, flash, g, make_response, redirect, render_template, request, send_from_directory,
                   session, url_for, Response)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from . import services as S
from .db import audit, close_db, connect, ex, get_db, get_setting, init_schema, q, set_setting
from .i18n import DAY_AR, tr

ALLOWED_EXT = {"pdf", "png", "jpg", "jpeg", "mp3", "m4a", "wav", "mp4", "doc", "docx", "ppt", "pptx", "xls", "xlsx", "txt", "zip"}
PROOF_EXT = {"png", "jpg", "jpeg", "pdf"}
HOME = {"admin": "admin_groups", "teacher": "teacher_groups", "student": "student_course", "management": "management_dashboard"}


def create_app(config=None):
    base = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    data_dir = os.environ.get("ZIA_DATA", os.path.join(base, "data"))
    os.makedirs(data_dir, exist_ok=True)
    app = Flask(__name__)
    app.config.update(
        DATABASE=os.path.join(data_dir, "zia.db"),
        UPLOAD_DIR=os.path.join(data_dir, "uploads"),
        MAX_CONTENT_LENGTH=15 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
        SCHEDULER=os.environ.get("ZIA_SCHEDULER", "1") == "1",
        TESTING=False,
    )
    if config:
        app.config.update(config)
    os.makedirs(app.config["UPLOAD_DIR"], exist_ok=True)
    keyfile = os.path.join(os.path.dirname(app.config["DATABASE"]), "secret.key")
    if not app.config.get("SECRET_KEY"):
        if os.environ.get("ZIA_SECRET"):
            app.config["SECRET_KEY"] = os.environ["ZIA_SECRET"]
        else:
            if not os.path.exists(keyfile):
                with open(keyfile, "w") as f:
                    f.write(secrets.token_hex(32))
                os.chmod(keyfile, 0o600)
            app.config["SECRET_KEY"] = open(keyfile).read().strip()
    db = connect(app.config["DATABASE"])
    init_schema(db)
    db.close()
    app.teardown_appcontext(close_db)
    register(app)
    if app.config["SCHEDULER"] and not app.config["TESTING"]:
        start_background(app)
    return app


def start_background(app):
    """Every 10 minutes: scheduled checks. If a Telegram token is set, also poll for /start codes."""
    def loop():
        offset = 0
        while True:
            try:
                db = connect(app.config["DATABASE"])
                S.run_checks(db)
                db.commit()
                token = get_setting("telegram_token", db=db)
                if token:
                    try:
                        offset = S.poll_telegram_once(db, token, offset)
                        db.commit()
                    except Exception:
                        pass
                db.close()
            except Exception as exc:
                app.logger.warning("scheduler error: %s", exc)
            time.sleep(600)
    threading.Thread(target=loop, daemon=True).start()


def register(app):
    # ---------- request plumbing ----------
    @app.before_request
    def load():
        g.user = None
        uid = session.get("uid")
        if uid:
            u = q("SELECT * FROM users WHERE id=? AND active=1", (uid,), one=True)
            if u:
                g.user = u
            else:
                session.clear()
        g.lang = request.cookies.get("lang", "ar")
        if g.lang not in ("ar", "en"):
            g.lang = "ar"
        if request.method == "POST":
            tok = request.form.get("_csrf") or request.headers.get("X-CSRF")
            if not tok or tok != session.get("csrf"):
                abort(400, "Invalid CSRF token")

    @app.after_request
    def headers(resp):
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "same-origin"
        resp.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; frame-ancestors 'none'"
        if request.endpoint not in ("static",):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.context_processor
    def inject():
        lang = g.get("lang", "ar")

        def _(text):
            return tr(lang, text)

        def csrf():
            if "csrf" not in session:
                session["csrf"] = secrets.token_hex(16)
            return session["csrf"]

        def day(i):
            return DAY_AR[int(i)] if lang == "ar" else S.DAYS[int(i)]

        def lvl(row_or_num):
            n = row_or_num if isinstance(row_or_num, int) else row_or_num["number"]
            r = q("SELECT * FROM levels WHERE number=?", (n,), one=True)
            return ("المستوى %d" % n if lang == "ar" else "Level %d" % n) if r else str(n)

        def days_text(s):
            return " + ".join(day(d) for d in S.parse_days(s))

        return dict(_=_, csrf=csrf, lang=lang, dir="rtl" if lang == "ar" else "ltr", day=day, lvl=lvl, days_text=days_text,
                    me=g.get("user"), wa_link=S.wa_link, money=lambda v: "{:,}".format(int(v or 0)), today=S.today().isoformat())

    @app.errorhandler(403)
    def e403(e):
        return render_template("error.html", code=403, msg="You do not have access to this page."), 403

    @app.errorhandler(404)
    def e404(e):
        return render_template("error.html", code=404, msg="Page not found."), 404

    @app.errorhandler(400)
    def e400(e):
        return render_template("error.html", code=400, msg=getattr(e, "description", "Bad request")), 400

    @app.errorhandler(413)
    def e413(e):
        return render_template("error.html", code=413, msg="File too large (max 15 MB)."), 413

    def need(*roles):
        def deco(fn):
            @wraps(fn)
            def wrap(*a, **kw):
                if not g.user:
                    return redirect(url_for("login", next=request.path))
                if g.user["must_change_password"] and request.endpoint not in ("password", "logout"):
                    return redirect(url_for("password"))
                if roles and g.user["role"] not in roles:
                    abort(403)
                return fn(*a, **kw)
            return wrap
        return deco

    def flash_(msg, cat="ok"):
        flash(msg, cat)

    def back(default):
        return redirect(request.form.get("next") or request.referrer or url_for(default))

    def new_password():
        return secrets.token_urlsafe(9)

    def clean(s, n=200):
        return (s or "").strip()[:n]

    def to_int(v, d=0):
        try:
            return int(v)
        except (TypeError, ValueError):
            return d

    def save_upload(f, allowed, prefix):
        if not f or not f.filename:
            return ""
        ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
        if ext not in allowed:
            raise ValueError("File type not allowed.")
        name = "%s-%s-%s" % (prefix, secrets.token_hex(6), secure_filename(f.filename) or "file." + ext)
        f.save(os.path.join(app.config["UPLOAD_DIR"], name))
        return name

    def commit():
        get_db().commit()

    # ---------- auth ----------
    @app.route("/")
    def index():
        if g.user:
            return redirect(url_for(HOME[g.user["role"]]))
        return redirect(url_for("login"))

    @app.route("/lang/<code>")
    def set_lang(code):
        resp = make_response(redirect(request.referrer or url_for("index")))
        if code in ("ar", "en"):
            resp.set_cookie("lang", code, max_age=365 * 86400, samesite="Lax")
        return resp

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if g.user:
            return redirect(url_for("index"))
        if request.method == "POST":
            email = clean(request.form.get("email")).lower()
            ip = request.remote_addr or ""
            fails = q("SELECT COUNT(*) c FROM login_attempts WHERE (email=? OR ip=?) AND at>datetime('now','-15 minutes')",
                      (email, ip), one=True)["c"]
            if fails >= 8:
                flash_(tr(g.lang, "Too many attempts. Try again in 15 minutes."), "err")
                return render_template("login.html"), 429
            u = q("SELECT * FROM users WHERE email=? AND active=1", (email,), one=True)
            if u and check_password_hash(u["password_hash"], request.form.get("password", "")):
                session.clear()
                session.permanent = True
                session["uid"] = u["id"]
                session["csrf"] = secrets.token_hex(16)
                ex("DELETE FROM login_attempts WHERE email=?", (email,))
                audit(u["id"], "login")
                commit()
                nxt = request.args.get("next", "")
                if nxt.startswith("/") and not nxt.startswith("//"):
                    return redirect(nxt)
                return redirect(url_for("index"))
            ex("INSERT INTO login_attempts(email,ip) VALUES(?,?)", (email, ip))
            commit()
            flash_(tr(g.lang, "Wrong email or password."), "err")
            return render_template("login.html"), 401
        return render_template("login.html")

    @app.route("/logout", methods=["POST"])
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.route("/password", methods=["GET", "POST"])
    @need()
    def password():
        if request.method == "POST":
            if not check_password_hash(g.user["password_hash"], request.form.get("old", "")):
                flash_(tr(g.lang, "Current password is wrong."), "err")
            elif len(request.form.get("new", "")) < 8:
                flash_(tr(g.lang, "New password must be at least 8 characters."), "err")
            elif request.form.get("new") != request.form.get("new2"):
                flash_(tr(g.lang, "Passwords do not match."), "err")
            else:
                ex("UPDATE users SET password_hash=?, must_change_password=0 WHERE id=?",
                   (generate_password_hash(request.form["new"]), g.user["id"]))
                audit(g.user["id"], "password_changed")
                commit()
                flash_(tr(g.lang, "Password changed."))
                return redirect(url_for("index"))
        return render_template("password.html")

    # ---------- public placement test ----------
    @app.route("/placement", methods=["GET", "POST"])
    def placement():
        qs = q("SELECT * FROM placement_questions WHERE active=1 ORDER BY band, id")
        qs = [dict(id=r["id"], band=r["band"], text=r["text"], options=json.loads(r["options"])) for r in qs]
        if request.method == "POST":
            name, phone = clean(request.form.get("name"), 80), clean(request.form.get("phone"), 20)
            if not name or len("".join(c for c in phone if c.isdigit())) < 10:
                flash_(tr(g.lang, "Enter your name and a valid phone number."), "err")
                return render_template("placement.html", qs=qs), 400
            answers = {str(x["id"]): to_int(request.form.get("q%d" % x["id"]), -1) for x in qs}
            correct, total, level = S.score_placement(get_db(), answers)
            aid = ex("INSERT INTO placement_attempts(name,phone,answers,correct,total,suggested_level) VALUES(?,?,?,?,?,?)",
                     (name, phone, json.dumps(answers), correct, total, level))
            commit()
            return render_template("placement_result.html", correct=correct, total=total, level=level, name=name)
        return render_template("placement.html", qs=qs)

    # ---------- files ----------
    @app.route("/files/material/<int:mid>")
    @need()
    def file_material(mid):
        m = q("SELECT * FROM materials WHERE id=?", (mid,), one=True)
        if not m:
            abort(404)
        gr = q("SELECT * FROM groups WHERE id=?", (m["group_id"],), one=True)
        role = g.user["role"]
        ok = role == "admin" or (role == "teacher" and gr["teacher_id"] == g.user["id"]) or (
            role == "student" and q("SELECT 1 FROM enrollments WHERE student_id=? AND group_id=? AND status IN ('active','completed')",
                                    (g.user["id"], m["group_id"]), one=True))
        if not ok:
            abort(403)
        if m["url"] and not m["filename"]:
            return redirect(m["url"])
        return send_from_directory(app.config["UPLOAD_DIR"], m["filename"], as_attachment=True)

    @app.route("/files/proof/<int:pid>")
    @need()
    def file_proof(pid):
        p = q("SELECT * FROM payments WHERE id=?", (pid,), one=True)
        if not p or not p["proof_file"]:
            abort(404)
        if not (g.user["role"] in ("admin", "management") or p["student_id"] == g.user["id"]):
            abort(403)
        return send_from_directory(app.config["UPLOAD_DIR"], p["proof_file"])

    # ======================= ADMIN =======================
    def student_rows(search="", level="", status=""):
        sql = """SELECT u.*, s.level_id, s.status sstatus, s.placement_score, l.number lnum,
                 (SELECT e.status FROM enrollments e WHERE e.student_id=u.id ORDER BY e.id DESC LIMIT 1) estatus,
                 (SELECT e.id FROM enrollments e WHERE e.student_id=u.id ORDER BY e.id DESC LIMIT 1) eid,
                 (SELECT g.name FROM enrollments e JOIN groups g ON g.id=e.group_id WHERE e.student_id=u.id AND e.status='active' LIMIT 1) gname,
                 (SELECT g.id FROM enrollments e JOIN groups g ON g.id=e.group_id WHERE e.student_id=u.id AND e.status='active' LIMIT 1) gid
                 FROM users u JOIN students s ON s.user_id=u.id LEFT JOIN levels l ON l.id=s.level_id WHERE u.role='student'"""
        args = []
        if search:
            sql += " AND (u.name LIKE ? OR u.phone LIKE ? OR u.email LIKE ?)"
            args += ["%" + search + "%"] * 3
        if level:
            sql += " AND l.number=?"
            args.append(to_int(level))
        if status:
            sql += " AND s.status=?"
            args.append(status)
        return q(sql + " ORDER BY u.name", args)

    @app.route("/admin/groups")
    @need("admin")
    def admin_groups():
        f_level, f_mode, f_status = request.args.get("level", ""), request.args.get("mode", ""), request.args.get("status", "")
        sql = """SELECT g.*, l.number lnum, t.name tname FROM groups g JOIN levels l ON l.id=g.level_id
                 LEFT JOIN users t ON t.id=g.teacher_id WHERE 1=1"""
        args = []
        for col, val in (("l.number", f_level), ("g.mode", f_mode), ("g.status", f_status)):
            if val:
                sql += " AND %s=?" % col
                args.append(to_int(val) if col == "l.number" else val)
        rows = []
        for r in q(sql + " ORDER BY g.status='completed', g.start_date DESC", args):
            d = dict(r)
            d["used"] = S.seats_used(get_db(), r["id"])
            d["held"] = S.held_count(get_db(), r["id"])
            rows.append(d)
        wait = q("""SELECT e.id, u.name, l.number lnum, e.status FROM enrollments e JOIN users u ON u.id=e.student_id
                    JOIN levels l ON l.id=e.level_id WHERE e.status IN ('waitlist','pending_payment') ORDER BY e.created_at""")
        return render_template("admin/groups.html", groups=rows, wait=wait, levels=q("SELECT * FROM levels ORDER BY number"),
                               teachers=q("SELECT id,name FROM users WHERE role='teacher' AND active=1 ORDER BY name"),
                               f=dict(level=f_level, mode=f_mode, status=f_status))

    @app.route("/admin/groups/new", methods=["POST"])
    @need("admin")
    def admin_group_new():
        f = request.form
        try:
            if not clean(f.get("name")):
                raise ValueError("Group name is required.")
            gid = S.create_group(get_db(), clean(f.get("name"), 80), to_int(f.get("level_id")), to_int(f.get("teacher_id")) or None,
                                 f.get("mode", "offline"), f.getlist("days"), f.get("start_time", ""), f.get("end_time", ""),
                                 to_int(f.get("capacity"), 8), f.get("start_date", ""), to_int(f.get("min_students"), 4),
                                 clean(f.get("location")), clean(f.get("online_link")))
            if not clean(f.get("name")):
                raise ValueError("Group name is required.")
        except (ValueError, TypeError) as e:
            get_db().rollback()
            flash_(tr(g.lang, str(e)), "err")
            return redirect(url_for("admin_groups"))
        audit(g.user["id"], "group_created", str(gid))
        commit()
        flash_(tr(g.lang, "Group created. 10 sessions were scheduled."))
        return redirect(url_for("admin_group", gid=gid))

    @app.route("/admin/groups/<int:gid>")
    @need("admin")
    def admin_group(gid):
        db = get_db()
        gr = q("SELECT g.*, l.number lnum, l.lectures, t.name tname FROM groups g JOIN levels l ON l.id=g.level_id LEFT JOIN users t ON t.id=g.teacher_id WHERE g.id=?", (gid,), one=True)
        if not gr:
            abort(404)
        mem = []
        for m in S.members(db, gid):
            d = dict(m)
            d.update(S.attendance_stats(db, m["id"], gid))
            d["pay"] = S.payment_state(db, m["eid"])
            mem.append(d)
        cands = q("""SELECT e.id eid, u.name FROM enrollments e JOIN users u ON u.id=e.student_id WHERE e.level_id=?
                     AND e.status IN ('waitlist','pending_payment') ORDER BY u.name""", (gr["level_id"],))
        return render_template("admin/group.html", g_=gr, members=mem, sessions=q("SELECT * FROM sessions WHERE group_id=? ORDER BY number", (gid,)),
                               materials=q("SELECT * FROM materials WHERE group_id=? ORDER BY created_at DESC", (gid,)),
                               cands=cands, att=S.group_attendance_pct(db, gid), used=S.seats_used(db, gid),
                               teachers=q("SELECT id,name FROM users WHERE role='teacher' AND active=1 ORDER BY name"),
                               msgs=q("""SELECT m.*, u.name FROM messages m JOIN users u ON u.id=m.student_id
                                         WHERE m.student_id IN (SELECT student_id FROM enrollments WHERE group_id=?) ORDER BY m.id DESC LIMIT 8""", (gid,)))

    @app.route("/admin/groups/<int:gid>/edit", methods=["POST"])
    @need("admin")
    def admin_group_edit(gid):
        f = request.form
        try:
            if not clean(f.get("name")):
                raise ValueError("Group name is required.")
            ex("UPDATE groups SET name=?, teacher_id=?, mode=?, capacity=?, min_students=?, location=?, online_link=? WHERE id=?",
               (clean(f.get("name"), 80), to_int(f.get("teacher_id")) or None, f.get("mode", "offline") if f.get("mode") in ("online", "offline") else "offline",
                max(1, to_int(f.get("capacity"), 8)), max(1, to_int(f.get("min_students"), 4)), clean(f.get("location")), clean(f.get("online_link")), gid))
            if f.get("days") or f.get("start_date"):
                S.reschedule_group(get_db(), gid, f.get("start_date") or None, f.get("start_time") or None, f.get("end_time") or None,
                                   f.getlist("days") or None)
            S.promote_waitlist(get_db(), q("SELECT level_id FROM groups WHERE id=?", (gid,), one=True)["level_id"])
            commit()
            flash_(tr(g.lang, "Saved."))
        except (ValueError, TypeError) as e:
            get_db().rollback()
            flash_(tr(g.lang, str(e)), "err")
        return redirect(url_for("admin_group", gid=gid))

    @app.route("/admin/groups/<int:gid>/action", methods=["POST"])
    @need("admin")
    def admin_group_action(gid):
        a, db = request.form.get("action"), get_db()
        gr = q("SELECT * FROM groups WHERE id=?", (gid,), one=True)
        try:
            if a == "start":
                if S.seats_used(db, gid) < 1:
                    raise ValueError("A group needs at least one student to start.")
                ex("UPDATE groups SET status='active' WHERE id=?", (gid,))
            elif a == "complete":
                S.complete_group(db, gid)
            elif a == "cancel":
                for e in q("SELECT id FROM enrollments WHERE group_id=? AND status='active'", (gid,)):
                    ex("UPDATE enrollments SET status='waitlist', group_id=NULL WHERE id=?", (e["id"],))
                ex("UPDATE groups SET status='cancelled' WHERE id=?", (gid,))
                S.promote_waitlist(db, gr["level_id"])
            elif a == "add":
                eid = to_int(request.form.get("eid"))
                e = q("SELECT * FROM enrollments WHERE id=?", (eid,), one=True)
                if not e:
                    raise ValueError("Student not found.")
                S.move_to_group(db, eid, gid)
            elif a == "remove":
                S.drop_enrollment(db, to_int(request.form.get("eid")))
            else:
                abort(400)
            audit(g.user["id"], "group_" + a, str(gid))
            commit()
            flash_(tr(g.lang, "Done."))
        except ValueError as e:
            db.rollback()
            flash_(tr(g.lang, str(e)), "err")
        return redirect(url_for("admin_group", gid=gid))

    @app.route("/admin/groups/<int:gid>/material", methods=["POST"])
    @need("admin", "teacher")
    def group_material(gid):
        gr = q("SELECT * FROM groups WHERE id=?", (gid,), one=True)
        if not gr or (g.user["role"] == "teacher" and gr["teacher_id"] != g.user["id"]):
            abort(403)
        f = request.form
        try:
            title = clean(f.get("title"), 120)
            if not title:
                raise ValueError("Title is required.")
            fname = save_upload(request.files.get("file"), ALLOWED_EXT, "m")
            url = clean(f.get("url"), 300)
            if not fname and not url.startswith(("http://", "https://")):
                raise ValueError("Upload a file or paste a link starting with http.")
            mid = ex("INSERT INTO materials(group_id,session_number,title,kind,url,filename,uploaded_by) VALUES(?,?,?,?,?,?,?)",
                     (gid, to_int(f.get("session_number")) or None, title, f.get("kind", "pdf") if f.get("kind") in ("pdf", "audio", "video", "link", "other") else "other",
                      url if not fname else "", fname, g.user["id"]))
            if f.get("notify"):
                for m in S.members(get_db(), gid):
                    S.send_message(get_db(), m["id"], "material", "New material in %s: %s", dedupe="mat%d" % mid, args=(gr["name"], title))
            commit()
            flash_(tr(g.lang, "Material added."))
        except ValueError as e:
            get_db().rollback()
            flash_(tr(g.lang, str(e)), "err")
        return redirect(url_for("teacher_group" if g.user["role"] == "teacher" else "admin_group", gid=gid))

    @app.route("/admin/materials/<int:mid>/delete", methods=["POST"])
    @need("admin", "teacher")
    def material_delete(mid):
        m = q("SELECT m.*, g.teacher_id FROM materials m JOIN groups g ON g.id=m.group_id WHERE m.id=?", (mid,), one=True)
        if not m or (g.user["role"] == "teacher" and m["teacher_id"] != g.user["id"]):
            abort(403)
        ex("DELETE FROM materials WHERE id=?", (mid,))
        commit()
        return back("index")

    # students
    @app.route("/admin/students")
    @need("admin")
    def admin_students():
        s, lv, st = request.args.get("q", ""), request.args.get("level", ""), request.args.get("status", "")
        return render_template("admin/students.html", rows=student_rows(s, lv, st), f=dict(q=s, level=lv, status=st),
                               levels=q("SELECT * FROM levels ORDER BY number"))

    @app.route("/admin/students/new", methods=["POST"])
    @need("admin")
    def admin_student_new():
        f = request.form
        name, email, phone = clean(f.get("name"), 80), clean(f.get("email")).lower(), clean(f.get("phone"), 20)
        lvl_id = to_int(f.get("level_id")) or q("SELECT id FROM levels WHERE number=1", one=True)["id"]
        if not name or "@" not in email:
            flash_(tr(g.lang, "Name and a valid email are required."), "err")
            return redirect(url_for("admin_students"))
        if q("SELECT 1 FROM users WHERE email=?", (email,), one=True):
            flash_(tr(g.lang, "This email is already used."), "err")
            return redirect(url_for("admin_students"))
        pw = new_password()
        uid = ex("INSERT INTO users(name,email,phone,role,password_hash,must_change_password) VALUES(?,?,?,?,?,1)",
                 (name, email, phone, "student", generate_password_hash(pw)))
        ex("INSERT INTO students(user_id,level_id,placement_score) VALUES(?,?,?)", (uid, lvl_id, to_int(f.get("placement_attempt")) or None))
        eid = S.enroll(get_db(), uid, lvl_id)
        if f.get("attempt_id"):
            ex("UPDATE placement_attempts SET status='converted', student_id=? WHERE id=?", (uid, to_int(f["attempt_id"])))
        audit(g.user["id"], "student_created", str(uid))
        commit()
        flash("%s %s / %s" % (tr(g.lang, "Student created. Temporary password (shown once):"), email, pw), "ok")
        return redirect(url_for("admin_student", sid=uid))

    @app.route("/admin/students/<int:sid>")
    @need("admin")
    def admin_student(sid):
        db = get_db()
        u = q("SELECT u.*, s.level_id, s.notes, s.status sstatus, s.placement_score, l.number lnum FROM users u JOIN students s ON s.user_id=u.id LEFT JOIN levels l ON l.id=s.level_id WHERE u.id=?", (sid,), one=True)
        if not u:
            abort(404)
        enr = []
        for e in q("SELECT e.*, l.number lnum, l.price, g.name gname FROM enrollments e JOIN levels l ON l.id=e.level_id LEFT JOIN groups g ON g.id=e.group_id WHERE e.student_id=? ORDER BY e.id DESC", (sid,)):
            d = dict(e)
            d["pay"] = S.payment_state(db, e["id"])
            d["att"] = S.attendance_stats(db, sid, e["group_id"]) if e["group_id"] else None
            enr.append(d)
        return render_template("admin/student.html", u=u, enr=enr, levels=q("SELECT * FROM levels ORDER BY number"),
                               pays=q("SELECT p.*, l.number lnum FROM payments p LEFT JOIN enrollments e ON e.id=p.enrollment_id LEFT JOIN levels l ON l.id=e.level_id WHERE p.student_id=? ORDER BY p.id DESC", (sid,)),
                               fups=q("SELECT * FROM followups WHERE student_id=? ORDER BY id DESC", (sid,)),
                               msgs=q("SELECT * FROM messages WHERE student_id=? ORDER BY id DESC LIMIT 10", (sid,)))

    @app.route("/admin/students/<int:sid>/edit", methods=["POST"])
    @need("admin")
    def admin_student_edit(sid):
        f = request.form
        a = f.get("action", "save")
        if not q("SELECT 1 FROM students WHERE user_id=?", (sid,), one=True):
            abort(404)
        if a == "reset":
            pw = new_password()
            ex("UPDATE users SET password_hash=?, must_change_password=1 WHERE id=?", (generate_password_hash(pw), sid))
            audit(g.user["id"], "password_reset", str(sid))
            commit()
            flash("%s %s" % (tr(g.lang, "New temporary password (shown once):"), pw), "ok")
        elif a == "telegram_code":
            code = secrets.token_hex(4)
            ex("UPDATE users SET telegram_code=? WHERE id=?", (code, sid))
            commit()
            flash("%s /start %s" % (tr(g.lang, "Ask the student to send this to the academy bot:"), code), "ok")
        elif a == "enroll":
            lv = to_int(f.get("level_id"))
            if q("SELECT 1 FROM levels WHERE id=?", (lv,), one=True):
                S.enroll(get_db(), sid, lv)
                ex("UPDATE students SET level_id=? WHERE user_id=?", (lv, sid))
                commit()
                flash_(tr(g.lang, "Enrollment created. It waits for payment."))
        else:
            name, phone = clean(f.get("name"), 80), clean(f.get("phone"), 20)
            email = clean(f.get("email")).lower()
            if not name or "@" not in email:
                flash_(tr(g.lang, "Name and a valid email are required."), "err")
            elif q("SELECT 1 FROM users WHERE email=? AND id!=?", (email, sid), one=True):
                flash_(tr(g.lang, "This email is already used."), "err")
            else:
                ex("UPDATE users SET name=?, phone=?, email=?, active=? WHERE id=?", (name, phone, email, 0 if f.get("status") == "left" else 1, sid))
                st = f.get("status") if f.get("status") in ("active", "paused", "left") else "active"
                ex("UPDATE students SET notes=?, status=? WHERE user_id=?", (clean(f.get("notes"), 1000), st, sid))
                if st == "left":
                    for e in q("SELECT id FROM enrollments WHERE student_id=? AND status IN ('active','waitlist','pending_payment')", (sid,)):
                        S.drop_enrollment(get_db(), e["id"])
                commit()
                flash_(tr(g.lang, "Saved."))
        return redirect(url_for("admin_student", sid=sid))

    # payments
    @app.route("/admin/payments")
    @need("admin")
    def admin_payments():
        st, mt = request.args.get("status", ""), request.args.get("method", "")
        sql = """SELECT p.*, u.name, l.number lnum FROM payments p JOIN users u ON u.id=p.student_id
                 LEFT JOIN enrollments e ON e.id=p.enrollment_id LEFT JOIN levels l ON l.id=e.level_id WHERE 1=1"""
        args = []
        if st:
            sql += " AND p.status=?"
            args.append(st)
        if mt:
            sql += " AND p.method=?"
            args.append(mt)
        opts = q("""SELECT e.id eid, u.name, l.number lnum, l.price FROM enrollments e JOIN users u ON u.id=e.student_id JOIN levels l ON l.id=e.level_id
                    WHERE e.status IN ('pending_payment','waitlist','active') ORDER BY u.name""")
        return render_template("admin/payments.html", rows=q(sql + " ORDER BY p.paid_at DESC, p.id DESC", args), f=dict(status=st, method=mt), opts=opts)

    @app.route("/admin/payments/new", methods=["POST"])
    @need("admin")
    def admin_payment_new():
        f = request.form
        e = q("SELECT * FROM enrollments WHERE id=?", (to_int(f.get("eid")),), one=True)
        try:
            if not e:
                raise ValueError("Choose a student enrollment.")
            S.add_payment(get_db(), e["student_id"], e["id"], to_int(f.get("amount")), f.get("method", ""), "approved",
                          clean(f.get("reference"), 80), "", g.user["id"], f.get("paid_at") or None, clean(f.get("note"), 200))
            audit(g.user["id"], "payment_recorded", str(e["id"]))
            commit()
            flash_(tr(g.lang, "Payment recorded."))
        except ValueError as ex_:
            get_db().rollback()
            flash_(tr(g.lang, str(ex_)), "err")
        return redirect(url_for("admin_payments"))

    @app.route("/admin/payments/<int:pid>/<act>", methods=["POST"])
    @need("admin")
    def admin_payment_review(pid, act):
        if act not in ("approve", "reject"):
            abort(404)
        try:
            S.review_payment(get_db(), pid, act == "approve", g.user["id"])
            commit()
            flash_(tr(g.lang, "Done."))
        except ValueError as e:
            get_db().rollback()
            flash_(tr(g.lang, str(e)), "err")
        return back("admin_payments")

    @app.route("/admin/export/<what>.csv")
    @need("admin", "management")
    def export_csv(what):
        out = io.StringIO()
        w = csv.writer(out)
        if what == "payments":
            w.writerow(["id", "student", "level", "amount", "method", "status", "date", "reference"])
            for r in q("""SELECT p.*, u.name, l.number lnum FROM payments p JOIN users u ON u.id=p.student_id
                          LEFT JOIN enrollments e ON e.id=p.enrollment_id LEFT JOIN levels l ON l.id=e.level_id ORDER BY p.paid_at"""):
                w.writerow([r["id"], r["name"], r["lnum"], r["amount"], r["method"], r["status"], r["paid_at"], r["reference"]])
        elif what == "students" and g.user["role"] == "admin":
            w.writerow(["id", "name", "phone", "email", "level", "status"])
            for r in student_rows():
                w.writerow([r["id"], r["name"], r["phone"], r["email"], r["lnum"], r["sstatus"]])
        else:
            abort(404)
        return Response("\ufeff" + out.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": "attachment; filename=%s.csv" % what})

    # private sessions
    @app.route("/admin/private")
    @need("admin")
    def admin_private():
        rows = q("""SELECT p.*, s.name sname, t.name tname FROM private_sessions p JOIN users s ON s.id=p.student_id
                    JOIN users t ON t.id=p.teacher_id ORDER BY p.date DESC, p.start_time""")
        return render_template("admin/private.html", rows=rows,
                               students=q("SELECT u.id,u.name FROM users u JOIN students s ON s.user_id=u.id WHERE u.active=1 ORDER BY u.name"),
                               teachers=q("SELECT id,name FROM users WHERE role='teacher' AND active=1 ORDER BY name"), tab=request.args.get("tab", "list"))

    @app.route("/admin/private/new", methods=["POST"])
    @need("admin")
    def admin_private_new():
        f = request.form
        try:
            if f.get("start_time", "") >= f.get("end_time", "") or not f.get("date"):
                raise ValueError("Enter a date and a valid time range.")
            t = to_int(f.get("teacher_id"))
            clash = q("""SELECT 1 FROM private_sessions WHERE teacher_id=? AND date=? AND status='scheduled' AND start_time<? AND end_time>?""",
                      (t, f["date"], f["end_time"], f["start_time"]), one=True)
            dow = S.parse_date(f["date"]).weekday()
            clash2 = q("""SELECT 1 FROM sessions s JOIN groups g ON g.id=s.group_id WHERE g.teacher_id=? AND s.date=? AND s.status!='cancelled'
                          AND s.start_time<? AND s.end_time>?""", (t, f["date"], f["end_time"], f["start_time"]), one=True)
            if clash or clash2:
                raise ValueError("The teacher already has a session at that time.")
            ex("INSERT INTO private_sessions(student_id,teacher_id,mode,date,start_time,end_time,price,paid) VALUES(?,?,?,?,?,?,?,?)",
               (to_int(f.get("student_id")), t, "online" if f.get("mode") == "online" else "offline", f["date"], f["start_time"], f["end_time"],
                max(0, to_int(f.get("price"))), 1 if f.get("paid") else 0))
            commit()
            flash_(tr(g.lang, "Private session booked."))
        except ValueError as e:
            get_db().rollback()
            flash_(tr(g.lang, str(e)), "err")
        return redirect(url_for("admin_private"))

    @app.route("/admin/private/<int:pid>/<act>", methods=["POST"])
    @need("admin")
    def admin_private_act(pid, act):
        if act == "paid":
            ex("UPDATE private_sessions SET paid=1 WHERE id=?", (pid,))
        elif act == "cancel":
            ex("UPDATE private_sessions SET status='cancelled' WHERE id=?", (pid,))
        else:
            abort(404)
        commit()
        return redirect(url_for("admin_private"))

    # follow-ups
    @app.route("/admin/followups")
    @need("admin")
    def admin_followups():
        st = request.args.get("status", "open")
        kind = request.args.get("kind", "")
        sql = "SELECT f.*, u.name, u.phone FROM followups f JOIN users u ON u.id=f.student_id WHERE 1=1"
        args = []
        if st == "open":
            sql += " AND f.status!='resolved'"
        elif st in ("contacted", "resolved"):
            sql += " AND f.status=?"
            args.append(st)
        if kind:
            sql += " AND f.kind=?"
            args.append(kind)
        rows = []
        for r in q(sql + " ORDER BY f.status='resolved', f.created_at DESC", args):
            d = dict(r)
            d["log"] = q("SELECT l.*, u.name uname FROM followup_log l LEFT JOIN users u ON u.id=l.user_id WHERE followup_id=? ORDER BY l.id DESC", (r["id"],))
            tmpl = {"absence": "Hi %s, we missed you in your last sessions. Is everything okay?",
                    "unpaid": "Hi %s, your level payment is still pending. Can we help?",
                    "renewal": "Hi %s, congratulations on finishing your level! Ready for the next one?"}.get(r["kind"], "Hi %s,")
            d["wa"] = S.wa_link(r["phone"], tr(g.lang, tmpl) % r["name"].split()[0])
            rows.append(d)
        return render_template("admin/followups.html", rows=rows, f=dict(status=st, kind=kind),
                               students=q("SELECT u.id,u.name FROM users u JOIN students s ON s.user_id=u.id ORDER BY u.name"))

    @app.route("/admin/followups/new", methods=["POST"])
    @need("admin")
    def admin_followup_new():
        sid = to_int(request.form.get("student_id"))
        if q("SELECT 1 FROM students WHERE user_id=?", (sid,), one=True):
            S.open_followup(get_db(), sid, "manual", clean(request.form.get("note"), 300), g.user["id"])
            commit()
        return redirect(url_for("admin_followups"))

    @app.route("/admin/followups/<int:fid>/log", methods=["POST"])
    @need("admin")
    def admin_followup_log(fid):
        f = request.form
        note = clean(f.get("note"), 300)
        if not q("SELECT 1 FROM followups WHERE id=?", (fid,), one=True):
            abort(404)
        if note:
            ex("INSERT INTO followup_log(followup_id,channel,note,user_id) VALUES(?,?,?,?)",
               (fid, f.get("channel") if f.get("channel") in ("whatsapp", "call", "telegram", "in_person") else "whatsapp", note, g.user["id"]))
            ex("UPDATE followups SET status='contacted', last_contact_at=datetime('now'), next_action_at=? WHERE id=? AND status!='resolved'",
               (f.get("next_action_at") or None, fid))
        if f.get("resolve"):
            ex("UPDATE followups SET status='resolved', resolved_at=datetime('now') WHERE id=?", (fid,))
        commit()
        return redirect(url_for("admin_followups", status=request.args.get("status", "open")))

    # automation
    @app.route("/admin/automation", methods=["GET", "POST"])
    @need("admin")
    def admin_automation():
        db = get_db()
        if request.method == "POST":
            a = request.form.get("action")
            if a == "run":
                r = S.run_checks(db)
                commit()
                flash_(tr(g.lang, "Checks done:") + " %d %s, %d %s, %d %s" % (r["reminders"], tr(g.lang, "reminders"), r["absences"], tr(g.lang, "absence follow-ups"), r["unpaid"], tr(g.lang, "unpaid follow-ups")))
            elif a == "broadcast":
                body = clean(request.form.get("body"), 500)
                target = request.form.get("target", "")
                if not body:
                    flash_(tr(g.lang, "Write a message first."), "err")
                else:
                    if target.startswith("g"):
                        ids = [m["id"] for m in S.members(db, to_int(target[1:]))]
                    elif target.startswith("l"):
                        ids = [r["student_id"] for r in q("SELECT DISTINCT student_id FROM enrollments WHERE status='active' AND level_id=?", (to_int(target[1:]),))]
                    else:
                        ids = [r["student_id"] for r in q("SELECT DISTINCT student_id FROM enrollments WHERE status='active'")]
                    for sid in ids:
                        S.send_message(db, sid, "broadcast", body)
                    audit(g.user["id"], "broadcast", "%d recipients" % len(ids))
                    commit()
                    flash_(tr(g.lang, "Message queued for") + " %d" % len(ids))
            elif a == "token":
                tok = clean(request.form.get("token"), 120)
                set_setting("telegram_token", tok)
                commit()
                flash_(tr(g.lang, "Telegram settings saved."))
            return redirect(url_for("admin_automation"))
        msgs = q("SELECT m.*, u.name FROM messages m JOIN users u ON u.id=m.student_id ORDER BY m.id DESC LIMIT 40")
        stat = q("SELECT COUNT(*) c, SUM(status='sent') s, SUM(status='logged') l, SUM(status='failed') f FROM messages WHERE created_at>=datetime('now','-7 days')", one=True)
        return render_template("admin/automation.html", msgs=msgs, stat=stat, has_token=bool(get_setting("telegram_token")),
                               groups=q("SELECT id,name FROM groups WHERE status IN ('forming','active') ORDER BY name"),
                               levels=q("SELECT * FROM levels ORDER BY number"))

    # placement management
    @app.route("/admin/placement", methods=["GET", "POST"])
    @need("admin")
    def admin_placement():
        if request.method == "POST":
            f = request.form
            opts = [clean(f.get("o%d" % i), 120) for i in range(4)]
            if not clean(f.get("text"), 300) or any(not o for o in opts):
                flash_(tr(g.lang, "Fill the question and all 4 options."), "err")
            else:
                ex("INSERT INTO placement_questions(band,text,options,answer) VALUES(?,?,?,?)",
                   (min(12, max(1, to_int(f.get("band"), 1))), clean(f.get("text"), 300), json.dumps(opts), min(3, max(0, to_int(f.get("answer"))))))
                commit()
                flash_(tr(g.lang, "Question added."))
            return redirect(url_for("admin_placement"))
        return render_template("admin/placement.html", attempts=q("SELECT * FROM placement_attempts ORDER BY id DESC LIMIT 100"),
                               qs=q("SELECT * FROM placement_questions ORDER BY band, id"), levels=q("SELECT * FROM levels ORDER BY number"))

    @app.route("/admin/placement/q/<int:qid>/toggle", methods=["POST"])
    @need("admin")
    def admin_placement_toggle(qid):
        ex("UPDATE placement_questions SET active=1-active WHERE id=?", (qid,))
        commit()
        return redirect(url_for("admin_placement"))

    # levels & users
    @app.route("/admin/levels", methods=["GET", "POST"])
    @need("admin")
    def admin_levels():
        if request.method == "POST":
            for r in q("SELECT id FROM levels"):
                p = request.form.get("price%d" % r["id"])
                if p is not None and to_int(p, -1) >= 0:
                    ex("UPDATE levels SET price=?, name_en=?, name_ar=? WHERE id=?",
                       (to_int(p), clean(request.form.get("en%d" % r["id"]), 60) or "Level", clean(request.form.get("ar%d" % r["id"]), 60) or "مستوى", r["id"]))
            commit()
            flash_(tr(g.lang, "Saved."))
            return redirect(url_for("admin_levels"))
        return render_template("admin/levels.html", levels=q("SELECT * FROM levels ORDER BY number"))

    @app.route("/admin/users", methods=["GET", "POST"])
    @need("admin")
    def admin_users():
        if request.method == "POST":
            f = request.form
            a = f.get("action")
            if a == "new":
                email = clean(f.get("email")).lower()
                role = f.get("role")
                if role not in ("admin", "teacher", "management") or not clean(f.get("name")) or "@" not in email:
                    flash_(tr(g.lang, "Name and a valid email are required."), "err")
                elif q("SELECT 1 FROM users WHERE email=?", (email,), one=True):
                    flash_(tr(g.lang, "This email is already used."), "err")
                else:
                    pw = new_password()
                    ex("INSERT INTO users(name,email,phone,role,password_hash,must_change_password) VALUES(?,?,?,?,?,1)",
                       (clean(f.get("name"), 80), email, clean(f.get("phone"), 20), role, generate_password_hash(pw)))
                    commit()
                    flash("%s %s / %s" % (tr(g.lang, "User created. Temporary password (shown once):"), email, pw), "ok")
            elif a in ("reset", "toggle"):
                uid = to_int(f.get("uid"))
                u = q("SELECT * FROM users WHERE id=? AND role!='student'", (uid,), one=True)
                if u and a == "reset":
                    pw = new_password()
                    ex("UPDATE users SET password_hash=?, must_change_password=1 WHERE id=?", (generate_password_hash(pw), uid))
                    commit()
                    flash("%s %s" % (tr(g.lang, "New temporary password (shown once):"), pw), "ok")
                elif u and a == "toggle":
                    if u["id"] == g.user["id"]:
                        flash_(tr(g.lang, "You cannot deactivate yourself."), "err")
                    else:
                        ex("UPDATE users SET active=1-active WHERE id=?", (uid,))
                        commit()
            return redirect(url_for("admin_users"))
        return render_template("admin/users.html", rows=q("SELECT * FROM users WHERE role!='student' ORDER BY role, name"))

    # ======================= MANAGEMENT =======================
    @app.route("/management")
    @need("management", "admin")
    def management_dashboard():
        return render_template("management/dashboard.html", k=S.kpis(get_db()))

    @app.route("/management/payments")
    @need("management", "admin")
    def management_payments():
        return render_template("management/payments.html", rows=q(
            """SELECT p.*, u.name, l.number lnum FROM payments p JOIN users u ON u.id=p.student_id
               LEFT JOIN enrollments e ON e.id=p.enrollment_id LEFT JOIN levels l ON l.id=e.level_id ORDER BY p.paid_at DESC, p.id DESC LIMIT 200"""))

    # ======================= TEACHER =======================
    def my_group(gid):
        gr = q("SELECT g.*, l.number lnum FROM groups g JOIN levels l ON l.id=g.level_id WHERE g.id=?", (gid,), one=True)
        if not gr or gr["teacher_id"] != g.user["id"]:
            abort(403)
        return gr

    @app.route("/teacher/groups")
    @need("teacher")
    def teacher_groups():
        rows = []
        for r in q("SELECT g.*, l.number lnum FROM groups g JOIN levels l ON l.id=g.level_id WHERE g.teacher_id=? ORDER BY g.status='completed', g.start_date", (g.user["id"],)):
            d = dict(r)
            d["used"] = S.seats_used(get_db(), r["id"])
            d["next"] = q("SELECT * FROM sessions WHERE group_id=? AND status='scheduled' AND date>=? ORDER BY date LIMIT 1", (r["id"], S.today().isoformat()), one=True)
            rows.append(d)
        return render_template("teacher/groups.html", rows=rows)

    @app.route("/teacher/groups/<int:gid>")
    @need("teacher")
    def teacher_group(gid):
        gr = my_group(gid)
        sessions = q("SELECT * FROM sessions WHERE group_id=? ORDER BY number", (gid,))
        sel = to_int(request.args.get("session"))
        cur = next((s for s in sessions if s["id"] == sel), None)
        if not cur:
            t = S.today().isoformat()
            cur = next((s for s in sessions if s["date"] >= t and s["status"] != "cancelled"), sessions[-1] if sessions else None)
        mem = []
        for m in S.members(get_db(), gid):
            d = dict(m)
            d.update(S.attendance_stats(get_db(), m["id"], gid))
            a = q("SELECT status FROM attendance WHERE session_id=? AND student_id=?", (cur["id"], m["id"]), one=True) if cur else None
            d["mark"] = a["status"] if a else ""
            mem.append(d)
        return render_template("teacher/group.html", g_=gr, sessions=sessions, cur=cur, members=mem,
                               materials=q("SELECT * FROM materials WHERE group_id=? ORDER BY created_at DESC", (gid,)))

    @app.route("/teacher/attendance/<int:sid>", methods=["POST"])
    @need("teacher", "admin")
    def save_att(sid):
        s = q("SELECT * FROM sessions WHERE id=?", (sid,), one=True)
        if not s:
            abort(404)
        gr = q("SELECT * FROM groups WHERE id=?", (s["group_id"],), one=True)
        if g.user["role"] == "teacher" and gr["teacher_id"] != g.user["id"]:
            abort(403)
        marks = {k[2:]: v for k, v in request.form.items() if k.startswith("m_")}
        S.save_attendance(get_db(), sid, marks, g.user["id"])
        audit(g.user["id"], "attendance_saved", str(sid))
        commit()
        flash_(tr(g.lang, "Attendance saved."))
        return redirect(url_for("teacher_group" if g.user["role"] == "teacher" else "admin_group", gid=s["group_id"], session=sid))

    @app.route("/teacher/schedule")
    @need("teacher")
    def teacher_schedule():
        start = S.today() - timedelta(days=S.today().weekday())
        off = to_int(request.args.get("w"))
        start = start + timedelta(weeks=off)
        days = []
        for i in range(7):
            d = start + timedelta(days=i)
            items = [dict(kind="group", title=r["gname"], start=r["start_time"], end=r["end_time"], mode=r["mode"], gid=r["group_id"]) for r in
                     q("""SELECT s.*, g.name gname, g.mode FROM sessions s JOIN groups g ON g.id=s.group_id WHERE g.teacher_id=? AND s.date=? AND s.status!='cancelled'""", (g.user["id"], d.isoformat()))]
            items += [dict(kind="private", title=r["sname"], start=r["start_time"], end=r["end_time"], mode=r["mode"]) for r in
                      q("""SELECT p.*, u.name sname FROM private_sessions p JOIN users u ON u.id=p.student_id WHERE p.teacher_id=? AND p.date=? AND p.status='scheduled'""", (g.user["id"], d.isoformat()))]
            days.append((d, sorted(items, key=lambda x: x["start"])))
        return render_template("teacher/schedule.html", days=days, off=off)

    @app.route("/teacher/materials")
    @need("teacher")
    def teacher_materials():
        return render_template("teacher/materials.html", rows=q("""SELECT m.*, g.name gname FROM materials m JOIN groups g ON g.id=m.group_id
                                                                    WHERE g.teacher_id=? ORDER BY m.created_at DESC""", (g.user["id"],)))

    # ======================= STUDENT =======================
    def my_enrollment():
        return q("""SELECT e.*, l.number lnum, l.lectures, l.price, g.name gname, g.days, g.start_time, g.end_time, g.mode, g.location, g.online_link,
                    g.status gstatus, t.name tname FROM enrollments e JOIN levels l ON l.id=e.level_id LEFT JOIN groups g ON g.id=e.group_id
                    LEFT JOIN users t ON t.id=g.teacher_id WHERE e.student_id=? AND e.status IN ('active','waitlist','pending_payment')
                    ORDER BY e.status='active' DESC, e.id DESC LIMIT 1""", (g.user["id"],), one=True)

    @app.route("/student")
    @need("student")
    def student_course():
        e = my_enrollment()
        st = q("SELECT s.*, l.number lnum FROM students s LEFT JOIN levels l ON l.id=s.level_id WHERE user_id=?", (g.user["id"],), one=True)
        att = nxt = None
        if e and e["group_id"]:
            att = S.attendance_stats(get_db(), g.user["id"], e["group_id"])
            nxt = q("SELECT * FROM sessions WHERE group_id=? AND status='scheduled' AND date>=? ORDER BY date LIMIT 1", (e["group_id"], S.today().isoformat()), one=True)
        return render_template("student/course.html", e=e, st=st, att=att, nxt=nxt, pay=S.payment_state(get_db(), e["id"]) if e else None,
                               held=S.held_count(get_db(), e["group_id"]) if e and e["group_id"] else 0,
                               tg=bool(g.user["telegram_chat_id"]))

    @app.route("/student/schedule")
    @need("student")
    def student_schedule():
        sessions = q("""SELECT s.*, g.name gname, g.mode, g.location, t.name tname FROM sessions s JOIN groups g ON g.id=s.group_id
                        JOIN enrollments e ON e.group_id=g.id AND e.student_id=? AND e.status='active' LEFT JOIN users t ON t.id=g.teacher_id
                        WHERE s.status!='cancelled' ORDER BY s.date""", (g.user["id"],))
        priv = q("SELECT p.*, t.name tname FROM private_sessions p JOIN users t ON t.id=p.teacher_id WHERE p.student_id=? AND p.status='scheduled' ORDER BY p.date", (g.user["id"],))
        return render_template("student/schedule.html", sessions=sessions, priv=priv)

    @app.route("/student/materials")
    @need("student")
    def student_materials():
        rows = q("""SELECT m.* FROM materials m JOIN enrollments e ON e.group_id=m.group_id AND e.student_id=? AND e.status IN ('active','completed')
                    ORDER BY COALESCE(m.session_number,0), m.created_at""", (g.user["id"],))
        return render_template("student/materials.html", rows=rows)

    @app.route("/student/payments", methods=["GET", "POST"])
    @need("student")
    def student_payments():
        db = get_db()
        if request.method == "POST":
            f = request.form
            e = q("SELECT * FROM enrollments WHERE id=? AND student_id=?", (to_int(f.get("eid")), g.user["id"]), one=True)
            try:
                if not e:
                    raise ValueError("Choose a level.")
                proof = save_upload(request.files.get("proof"), PROOF_EXT, "p")
                if not proof:
                    raise ValueError("Attach the transfer screenshot.")
                lvl = q("SELECT price FROM levels WHERE id=?", (e["level_id"],), one=True)
                S.add_payment(db, g.user["id"], e["id"], to_int(f.get("amount"), lvl["price"]), f.get("method", ""), "pending",
                              clean(f.get("reference"), 80), proof)
                commit()
                flash_(tr(g.lang, "Sent. The academy will review your payment."))
            except ValueError as ex_:
                db.rollback()
                flash_(tr(g.lang, str(ex_)), "err")
            return redirect(url_for("student_payments"))
        enr = []
        for e in q("SELECT e.*, l.number lnum, l.price FROM enrollments e JOIN levels l ON l.id=e.level_id WHERE e.student_id=? AND e.status!='dropped' ORDER BY e.id DESC", (g.user["id"],)):
            d = dict(e)
            d["pay"] = S.payment_state(db, e["id"])
            enr.append(d)
        return render_template("student/payments.html", enr=enr, pays=q("SELECT p.*, l.number lnum FROM payments p LEFT JOIN enrollments e ON e.id=p.enrollment_id LEFT JOIN levels l ON l.id=e.level_id WHERE p.student_id=? ORDER BY p.id DESC", (g.user["id"],)))

    @app.route("/student/telegram", methods=["POST"])
    @need("student")
    def student_telegram():
        code = secrets.token_hex(4)
        ex("UPDATE users SET telegram_code=? WHERE id=?", (code, g.user["id"]))
        commit()
        flash("%s /start %s" % (tr(g.lang, "Send this to the academy Telegram bot:"), code), "ok")
        return redirect(url_for("student_course"))
