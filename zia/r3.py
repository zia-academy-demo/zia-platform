"""Round 3: intro meeting journey, session material + quizzes, score sheet, grades and certificates."""
import io
import json
import os
import secrets
import sys
from datetime import datetime, timedelta
from types import SimpleNamespace

from flask import abort, g, redirect, render_template, request, send_file, send_from_directory, url_for
from werkzeug.utils import secure_filename

from . import services as S
from . import zoom
from .db import audit, ex, get_setting, q, set_setting, get_db
from .i18n import tr

W = dict(absence=20, commitment=10, interaction=10, home=8, written=37, presentation=15)
ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
AUTO_KINDS = ("mcq", "listening")
AUDIO_EXT = {"mp3", "m4a", "wav", "ogg", "webm", "mp4", "aac"}


def letter(total):
    """Grade letters on the total out of 100. Scores between his published ranges (e.g. 74.5) fall to the lower letter."""
    if total is None:
        return ""
    for floor, l in ((95.0001, "A+"), (93, "A"), (90, "A-"), (85, "B+"), (80, "B"), (75, "B-")):
        if total >= floor:
            return l
    return "C"


def is_pass(l):
    return bool(l) and l != "C"


def fmt(v):
    if v is None:
        return ""
    return ("%.1f" % v).rstrip("0").rstrip(".")


def sheet(db, student_id, gid):
    """Score sheet of one student in one group (level). Automatic parts fill themselves; the rest is typed by the instructor."""
    row = q("SELECT * FROM score_sheets WHERE student_id=? AND group_id=?", (student_id, gid), one=True, db=db)
    st = S.attendance_stats(db, student_id, gid)
    n = q("""SELECT COUNT(*) n, SUM(a.status IN ('present','late','excused')) ok FROM attendance a JOIN sessions s ON s.id=a.session_id
             WHERE s.group_id=? AND a.student_id=?""", (gid, student_id), one=True, db=db)
    att = round(W["absence"] * (n["ok"] or 0) / n["n"], 1) if n["n"] else None
    written = None
    es = q("SELECT id FROM sessions WHERE group_id=? AND kind='exam' ORDER BY number DESC LIMIT 1", (gid,), one=True, db=db)
    if es:
        at = q("SELECT * FROM exam_attempts WHERE session_id=? AND student_id=?", (es["id"], student_id), one=True, db=db)
        if at:
            lv = q("SELECT level_id FROM groups WHERE id=?", (gid,), one=True, db=db)
            ex_ = S.exam_for_level(db, lv["level_id"])
            mx = at["max_score"]
            if at["manual_score"] is None and at["needs_review"] and ex_:
                mx = q("SELECT COALESCE(SUM(points),0) p FROM exam_questions WHERE exam_id=? AND kind='mcq'", (ex_["id"],), one=True, db=db)["p"]
            pts = at["manual_score"] if at["manual_score"] is not None else at["score"]
            if mx:
                written = round(W["written"] * pts / mx, 1)
    d = dict(att=att, written=written, commitment=row["commitment"] if row else None, interaction=row["interaction"] if row else None,
             home=row["home_tracker"] if row else None, presentation=row["presentation"] if row else None, absent=st["absent"],
             scored_by=(row["scored_by"] if row and "scored_by" in row.keys() else None))
    parts = [d[k] for k in ("att", "commitment", "interaction", "home", "written", "presentation")]
    d["complete"] = all(p is not None for p in parts)
    d["total"] = round(sum(p for p in parts if p is not None), 1)
    d["letter"] = letter(d["total"]) if d["complete"] else ""
    d["passed"] = d["complete"] and is_pass(d["letter"])
    return d


def quiz_questions(db, level_id, number):
    return q("SELECT * FROM quiz_questions WHERE level_id=? AND session_number=? ORDER BY position, id", (level_id, number), db=db)


def quiz_summary(db, student_id, session_id):
    s = q("SELECT s.*, g.level_id FROM sessions s JOIN groups g ON g.id=s.group_id WHERE s.id=?", (session_id,), one=True, db=db)
    qs = quiz_questions(db, s["level_id"], s["number"])
    if not qs:
        return None
    ans = {a["question_id"]: a for a in q("SELECT * FROM quiz_answers WHERE student_id=? AND session_id=?", (student_id, session_id), db=db)}
    if not ans:
        return dict(submitted=False, score=0, max=sum(x["points"] for x in qs), pending=0)
    score = sum((a["points"] or 0) for a in ans.values())
    pending = sum(1 for a in ans.values() if not a["graded"])
    return dict(submitted=True, score=score, max=sum(x["points"] for x in qs), pending=pending)


def cert_name(db, uid):
    return get_setting("certname:%d" % uid, "", db=db) or q("SELECT name FROM users WHERE id=?", (uid,), one=True, db=db)["name"]


def ensure_pil():
    """Pillow comes from requirements.txt; if the host has no network to install it, a copy can sit in zia/_vendor."""
    try:
        import PIL  # noqa: F401
        return True
    except ImportError:
        pass
    v = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_vendor")
    if os.path.isdir(v) and v not in sys.path:
        sys.path.insert(0, v)
    try:
        import PIL  # noqa: F401
        return True
    except ImportError:
        return False


def certificate_ready():
    """True when the two card images and the font open and the PDF writer works."""
    import io
    from PIL import Image, ImageDraw, ImageFont
    front = Image.open(os.path.join(ASSETS, "cert-front.jpg")).convert("RGB")
    back = Image.open(os.path.join(ASSETS, "cert-back.jpg")).convert("RGB")
    d = ImageDraw.Draw(front)
    f = ImageFont.truetype(os.path.join(ASSETS, "Quicksand-Medium.ttf"), 40)
    d.text((760, 470), "Zia", font=f, fill="white", anchor="ls")
    buf = io.BytesIO()
    front.save(buf, "PDF", resolution=150.0, save_all=True, append_images=[back], quality=95)
    return buf.getvalue()[:5] == b"%PDF-"


def build_certificate(db, uid, gid):
    """One PDF: front (filled in) + back card. Returns bytes."""
    from PIL import Image, ImageDraw, ImageFont
    gr = q("SELECT g.*, l.name_en lname, u.name tname FROM groups g JOIN levels l ON l.id=g.level_id LEFT JOIN users u ON u.id=g.teacher_id WHERE g.id=?", (gid,), one=True, db=db)
    sh = sheet(db, uid, gid)
    es = q("SELECT date FROM sessions WHERE group_id=? ORDER BY number DESC LIMIT 1", (gid,), one=True, db=db)
    when = S.parse_date(es["date"]) if es else S.today()
    front = Image.open(os.path.join(ASSETS, "cert-front.jpg")).convert("RGB")
    d = ImageDraw.Draw(front)
    fp = os.path.join(ASSETS, "Quicksand-Medium.ttf")

    def put(text, x0, x1, y, size, center=False):
        size_ = size
        while True:
            f = ImageFont.truetype(fp, size_)
            w = d.textlength(text, font=f)
            if w <= (x1 - x0) - 8 or size_ <= 16:
                break
            size_ -= 2
        x = x0 + ((x1 - x0) - w) / 2 if center else x0 + 6
        d.text((x, y), text, font=f, fill="white", anchor="ls")

    put(cert_name(db, uid), 727, 1217, 463, 40)
    put(gr["lname"], 1010, 1217, 526, 34)
    put(when.strftime("%d/%m/%Y"), 239, 380, 592, 27)
    put(sh["letter"], 352, 627, 872, 40, center=True)
    put(gr["tname"] or "", 745, 1020, 872, 34, center=True)
    back = Image.open(os.path.join(ASSETS, "cert-back.jpg")).convert("RGB")
    buf = io.BytesIO()
    front.save(buf, "PDF", resolution=150.0, save_all=True, append_images=[back], quality=95)
    return buf.getvalue(), front


def register_r3(app, H):
    need, clean, to_int, flash_, commit, save_upload = H.need, H.clean, H.to_int, H.flash_, H.commit, H.save_upload
    UP = app.config["UPLOAD_DIR"]

    def db():
        return get_db()

    def go_group(gid):
        return redirect(url_for("teacher_group" if g.user["role"] == "teacher" else "admin_group", gid=gid))

    def group_ok(gid):
        gr = q("SELECT g.*, l.number lnum FROM groups g JOIN levels l ON l.id=g.level_id WHERE g.id=?", (gid,), one=True)
        if not gr or (g.user["role"] == "teacher" and gr["teacher_id"] != g.user["id"]):
            abort(403)
        return gr

    def enrolled(sid_, uid):
        s = q("SELECT * FROM sessions WHERE id=?", (sid_,), one=True)
        if not s or not q("SELECT 1 FROM enrollments WHERE student_id=? AND group_id=? AND status IN ('active','completed')", (uid, s["group_id"]), one=True):
            abort(403)
        return s

    # ---------------- student journey: free lectures, intro meeting ----------------
    @app.route("/student/lectures")
    @need("student")
    def student_lectures():
        return render_template("r3/lectures_student.html", rows=q("SELECT * FROM free_lectures ORDER BY position, id"))

    def slot_options():
        days = [(S.today() + timedelta(days=i)) for i in range(1, 15)]
        times = ["%02d:%02d" % (h, m) for h in range(10, 22) for m in (0, 30)]
        return days, times

    @app.route("/student/meeting", methods=["GET", "POST"])
    @need("student")
    def student_meeting():
        d_ = db()
        req = q("SELECT r.*, t.name tname FROM intro_requests r LEFT JOIN users t ON t.id=r.instructor_id WHERE r.student_id=? ORDER BY r.id DESC LIMIT 1", (g.user["id"],), one=True)
        if request.method == "POST" and not req:
            slots, days_seen = [], set()
            for i in (1, 2, 3):
                dd, tt = request.form.get("d%d" % i, ""), request.form.get("t%d" % i, "")
                try:
                    dt = datetime.strptime(dd + " " + tt, "%Y-%m-%d %H:%M")
                except ValueError:
                    break
                if dt.date() <= S.today() or dd in days_seen:
                    break
                days_seen.add(dd)
                slots.append(dd + " " + tt)
            if len(slots) != 3:
                flash_(tr(g.lang, "Pick 3 time slots on 3 different days."), "err")
                return redirect(url_for("student_meeting"))
            ex("INSERT INTO intro_requests(student_id,slots) VALUES(?,?)", (g.user["id"], json.dumps(slots)), db=d_)
            S.notify_staff(d_, "meeting_request", "%s asked for a one-to-one meeting. Choose a slot and an instructor.", args=(g.user["name"],),
                           link="/admin/meetings", admins_first=True)
            audit(g.user["id"], "meeting_requested")
            commit()
            flash_(tr(g.lang, "Sent. The academy will contact you to confirm the time."))
            return redirect(url_for("student_meeting"))
        days, times = slot_options()
        raw = (req["feedback"] or "") if req else ""
        try:
            fb = json.loads(raw) if raw.strip() else None
        except ValueError:      # older rows hold plain text instead of JSON: show it as it is
            fb = {"strengths": raw}
        if fb is not None and not isinstance(fb, dict):
            fb = {"strengths": raw}
        return render_template("r3/meeting_student.html", req=req, slots=json.loads(req["slots"]) if req else [], days=days, times=times, fb=fb,
                               watched=bool(q("SELECT 1 FROM free_lectures", one=True)))

    # ---------------- admin: meeting requests, free lectures, quiz questions ----------------
    @app.route("/admin/meetings")
    @need("admin")
    def admin_meetings():
        rows = []
        for r in q("""SELECT r.*, u.name sname, u.phone, t.name tname FROM intro_requests r JOIN users u ON u.id=r.student_id
                      LEFT JOIN users t ON t.id=r.instructor_id ORDER BY r.status='done', r.id DESC LIMIT 100"""):
            dd = dict(r)
            dd["slot_list"] = json.loads(r["slots"])
            rows.append(dd)
        return render_template("r3/admin_meetings.html", rows=rows, teachers=q("SELECT id,name FROM users WHERE role='teacher' AND active=1 ORDER BY name"))

    @app.route("/admin/meetings/<int:rid>/assign", methods=["POST"])
    @need("admin")
    def admin_meeting_assign(rid):
        r = q("SELECT r.*, u.name sname FROM intro_requests r JOIN users u ON u.id=r.student_id WHERE r.id=?", (rid,), one=True)
        t = q("SELECT * FROM users WHERE id=? AND role='teacher' AND active=1", (to_int(request.form.get("teacher")),), one=True)
        slot = request.form.get("slot", "")
        if not r or not t or slot not in json.loads(r["slots"]) + [request.form.get("custom", "").strip()] or not slot:
            flash_(tr(g.lang, "Choose a slot and an instructor."), "err")
            return redirect(url_for("admin_meetings"))
        ex("UPDATE intro_requests SET instructor_id=?, chosen=?, status=CASE WHEN status='requested' THEN 'assigned' ELSE status END WHERE id=?", (t["id"], slot, rid))
        S.send_message(db(), t["id"], "meeting_assigned", "New one-to-one meeting: %s on %s. Open Intro meetings to send the Zoom link.", args=(r["sname"], slot), link="/teacher/meetings")
        audit(g.user["id"], "meeting_assigned", str(rid))
        commit()
        flash_(tr(g.lang, "Saved."))
        return redirect(url_for("admin_meetings"))

    @app.route("/admin/lectures", methods=["GET", "POST"])
    @need("admin")
    def admin_lectures():
        if request.method == "POST":
            f = request.form
            act = f.get("act")
            if act == "add" and clean(f.get("title"), 120) and f.get("url", "").startswith(("http://", "https://")):
                ex("INSERT INTO free_lectures(title,url,position) VALUES(?,?,?)", (clean(f.get("title"), 120), clean(f.get("url"), 500),
                   (q("SELECT COALESCE(MAX(position),0)+1 p FROM free_lectures", one=True)["p"])))
            elif act == "del":
                ex("DELETE FROM free_lectures WHERE id=?", (to_int(f.get("id")),))
            elif act == "links":
                set_setting("feedback_links", clean(f.get("links"), 2000))
            else:
                flash_(tr(g.lang, "Fill the title and a link starting with http."), "err")
                return redirect(url_for("admin_lectures"))
            commit()
            flash_(tr(g.lang, "Saved."))
            return redirect(url_for("admin_lectures"))
        return render_template("r3/admin_lectures.html", rows=q("SELECT * FROM free_lectures ORDER BY position, id"), links=get_setting("feedback_links", ""))

    @app.route("/admin/quiz", methods=["GET", "POST"])
    @need("admin")
    def admin_quiz():
        lv = to_int(request.values.get("level"), 0)
        no = to_int(request.values.get("no"), 1)
        levels = q("SELECT * FROM levels ORDER BY number")
        if not lv and levels:
            lv = levels[0]["id"]
        if request.method == "POST":
            f = request.form
            if f.get("act") == "del":
                ex("DELETE FROM quiz_questions WHERE id=?", (to_int(f.get("id")),))
            else:
                kind = f.get("kind")
                text = clean(f.get("text"), 1500)
                opts = [clean(x, 300) for x in f.get("options", "").splitlines() if x.strip()][:6]
                try:
                    audio = save_upload(request.files.get("audio"), AUDIO_EXT, "qa")
                except ValueError as e:
                    flash_(tr(g.lang, str(e)), "err")
                    return redirect(url_for("admin_quiz", level=lv, no=no))
                if kind not in ("mcq", "listening", "writing", "speaking") or not text or (kind in AUTO_KINDS and len(opts) < 2):
                    flash_(tr(g.lang, "Write the question; multiple-choice needs at least 2 options."), "err")
                    return redirect(url_for("admin_quiz", level=lv, no=no))
                ex("""INSERT INTO quiz_questions(level_id,session_number,position,kind,text,options,answer,points,audio) VALUES(?,?,?,?,?,?,?,?,?)""",
                   (lv, no, to_int(f.get("pos"), 0), kind, text, json.dumps(opts if kind in AUTO_KINDS else []),
                    max(0, min(len(opts) - 1, to_int(f.get("answer"), 1) - 1)) if kind in AUTO_KINDS else 0, max(1, to_int(f.get("points"), 1)), audio))
            commit()
            flash_(tr(g.lang, "Saved."))
            return redirect(url_for("admin_quiz", level=lv, no=no))
        qs = []
        for x in q("SELECT * FROM quiz_questions WHERE level_id=? AND session_number=? ORDER BY position, id", (lv, no)):
            dd = dict(x)
            dd["opts"] = json.loads(x["options"])
            qs.append(dd)
        counts = {r["session_number"]: r["c"] for r in q("SELECT session_number, COUNT(*) c FROM quiz_questions WHERE level_id=? GROUP BY session_number", (lv,))}
        return render_template("r3/admin_quiz.html", levels=levels, lv=lv, no=no, qs=qs, counts=counts)

    @app.route("/files/quizaudio/<int:qid>")
    @need()
    def file_quiz_audio(qid):
        x = q("SELECT * FROM quiz_questions WHERE id=?", (qid,), one=True)
        if not x or not x["audio"]:
            abort(404)
        return send_from_directory(UP, x["audio"])

    @app.route("/files/answer/<int:aid>")
    @need()
    def file_answer(aid):
        a = q("SELECT a.*, s.group_id FROM quiz_answers a JOIN sessions s ON s.id=a.session_id WHERE a.id=?", (aid,), one=True)
        if not a or not a["audio"]:
            abort(404)
        role = g.user["role"]
        if role == "student" and a["student_id"] != g.user["id"]:
            abort(403)
        if role == "teacher":
            group_ok(a["group_id"])
        if role == "management":
            abort(403)
        return send_from_directory(UP, a["audio"])

    # ---------------- instructor: session material box, quiz grading, score sheet ----------------
    @app.route("/teacher/session/<int:sid>/material", methods=["POST"])
    @need("teacher", "admin")
    def session_material(sid):
        s = q("SELECT * FROM sessions WHERE id=?", (sid,), one=True)
        if not s:
            abort(404)
        gr = group_ok(s["group_id"])
        f = request.form
        rec, mat = clean(f.get("recording"), 500), clean(f.get("material"), 500)
        for u in (rec, mat):
            if u and not u.startswith(("http://", "https://")):
                flash_(tr(g.lang, "Paste links that start with http."), "err")
                return go_group(gr["id"])
        rel = 1 if f.get("release") else 0
        old = q("SELECT * FROM session_material WHERE session_id=?", (sid,), one=True)
        ex("""INSERT INTO session_material(session_id,recording_url,material_url,task_released,released_at) VALUES(?,?,?,?,CASE WHEN ?=1 THEN datetime('now') END)
              ON CONFLICT(session_id) DO UPDATE SET recording_url=excluded.recording_url, material_url=excluded.material_url, task_released=excluded.task_released,
              released_at=CASE WHEN excluded.task_released=1 THEN COALESCE(session_material.released_at, datetime('now')) ELSE NULL END""",
           (sid, rec, mat, rel, rel))
        if rel and not (old and old["task_released"]):
            for m_ in S.members(db(), gr["id"]):
                S.send_message(db(), m_["id"], "session_material", "New content for session %s of %s is ready: recording, material and task.", args=(s["number"], gr["name"]),
                               link="/student/session/%d" % sid, dedupe="material-s%d" % sid)
        audit(g.user["id"], "session_material", str(sid))
        commit()
        flash_(tr(g.lang, "Saved and sent to the students.") if rel else tr(g.lang, "Saved. The students do not see it until you tick the box."))
        return redirect(url_for("teacher_group" if g.user["role"] == "teacher" else "admin_group", gid=gr["id"], session=sid))

    @app.route("/teacher/session/<int:sid>/grade", methods=["GET", "POST"])
    @need("teacher", "admin")
    def session_grade(sid):
        s = q("SELECT * FROM sessions WHERE id=?", (sid,), one=True)
        if not s:
            abort(404)
        gr = group_ok(s["group_id"])
        if request.method == "POST":
            for a in q("""SELECT a.id, qq.points, qq.kind FROM quiz_answers a JOIN quiz_questions qq ON qq.id=a.question_id
                          WHERE a.session_id=? AND qq.kind IN ('writing','speaking')""", (sid,)):
                v = request.form.get("p%d" % a["id"], "")
                if v != "":
                    try:
                        pts = max(0.0, min(float(a["points"]), float(v)))
                    except ValueError:
                        continue
                    ex("UPDATE quiz_answers SET points=?, graded=1 WHERE id=?", (pts, a["id"]))
            commit()
            flash_(tr(g.lang, "Saved."))
            return redirect(url_for("session_grade", sid=sid))
        rows = q("""SELECT a.*, u.name sname, qq.text qtext, qq.kind, qq.points qpoints FROM quiz_answers a JOIN users u ON u.id=a.student_id
                    JOIN quiz_questions qq ON qq.id=a.question_id WHERE a.session_id=? AND qq.kind IN ('writing','speaking') ORDER BY u.name, qq.position""", (sid,))
        return render_template("r3/grade_answers.html", s=s, g_=gr, rows=rows)

    @app.route("/teacher/groups/<int:gid>/scores", methods=["GET", "POST"])
    @need("teacher", "admin")
    def group_scores(gid):
        gr = group_ok(gid)
        d_ = db()
        mem = S.members(d_, gid)
        if request.method == "POST":
            lim = dict(commitment=W["commitment"], interaction=W["interaction"], home_tracker=W["home"], presentation=W["presentation"])
            for m_ in mem:
                vals = {}
                for k, mx in lim.items():
                    v = request.form.get("%s%d" % (k, m_["id"]), "").strip().replace(",", ".")
                    try:
                        vals[k] = max(0.0, min(float(mx), float(v))) if v != "" else None
                    except ValueError:
                        vals[k] = None
                ex("""INSERT INTO score_sheets(student_id,group_id,commitment,interaction,home_tracker,presentation,scored_by) VALUES(?,?,?,?,?,?,?)
                      ON CONFLICT(student_id,group_id) DO UPDATE SET commitment=excluded.commitment, interaction=excluded.interaction,
                      home_tracker=excluded.home_tracker, presentation=excluded.presentation, scored_by=excluded.scored_by""",
                   (m_["id"], gid, vals["commitment"], vals["interaction"], vals["home_tracker"], vals["presentation"], g.user["id"]))
                sh = sheet(d_, m_["id"], gid)
                if sh["passed"] and not q("SELECT certified_at FROM score_sheets WHERE student_id=? AND group_id=?", (m_["id"], gid), one=True)["certified_at"]:
                    ex("UPDATE score_sheets SET certified_at=datetime('now') WHERE student_id=? AND group_id=?", (m_["id"], gid))
                    S.send_message(d_, m_["id"], "certificate", "Congratulations! Your result is ready (%s) and your certificate can be downloaded.", args=(sh["letter"],),
                                   link="/student", dedupe="cert-g%d" % gid)
            audit(g.user["id"], "scores_saved", str(gid))
            commit()
            flash_(tr(g.lang, "Saved."))
            return redirect(url_for("group_scores", gid=gid))
        rows = []
        qsess = q("SELECT * FROM sessions WHERE group_id=? ORDER BY number", (gid,))
        for m_ in mem:
            sh = sheet(d_, m_["id"], gid)
            sh["id"], sh["name"] = m_["id"], m_["name"]
            sh["quiz"] = [(s["number"], quiz_summary(d_, m_["id"], s["id"])) for s in qsess if quiz_summary(d_, m_["id"], s["id"])]
            rows.append(sh)
        return render_template("r3/scores.html", g_=gr, rows=rows, W=W, fmt=fmt)

    # ---------------- instructor: intro meetings ----------------
    @app.route("/teacher/meetings")
    @need("teacher")
    def teacher_meetings():
        rows = []
        for r in q("""SELECT r.*, u.name sname FROM intro_requests r JOIN users u ON u.id=r.student_id WHERE r.instructor_id=? ORDER BY r.status='done', r.chosen""", (g.user["id"],)):
            dd = dict(r)
            raw = r["feedback"] or ""
            try:
                fb = json.loads(raw) if raw.strip() else {}
            except ValueError:      # older rows hold plain text instead of JSON: show it as it is
                fb = {"strengths": raw}
            dd["fb"] = fb if isinstance(fb, dict) else {"strengths": raw}
            rows.append(dd)
        return render_template("r3/teacher_meetings.html", rows=rows, links=get_setting("feedback_links", ""), zoom_ok=zoom.configured(db()))

    def my_meeting(rid):
        r = q("SELECT r.*, u.name sname FROM intro_requests r JOIN users u ON u.id=r.student_id WHERE r.id=? AND r.instructor_id=?", (rid, g.user["id"]), one=True)
        if not r:
            abort(403)
        return r

    @app.route("/teacher/meetings/<int:rid>/send", methods=["POST"])
    @need("teacher")
    def teacher_meeting_send(rid):
        r = my_meeting(rid)
        link = request.form.get("link", "").strip()
        if not link and zoom.configured(db()):
            try:
                link = zoom.create_meeting(db(), "Intro meeting - %s" % r["sname"], r["chosen"].replace(" ", "T") + ":00", 60)[0]
            except Exception as exc:
                flash_(tr(g.lang, "Zoom could not create the meeting: %s") % str(exc)[:120], "err")
                return redirect(url_for("teacher_meetings"))
        if not link.startswith(("http://", "https://")):
            flash_(tr(g.lang, "Paste a meeting link starting with http."), "err")
            return redirect(url_for("teacher_meetings"))
        ex("UPDATE intro_requests SET join_url=?, status='scheduled' WHERE id=?", (link, rid))
        S.send_message(db(), r["student_id"], "meeting_link", "Your one-to-one meeting is on %s with %s. Join here: %s", args=(r["chosen"], g.user["name"], link), link=link)
        commit()
        flash_(tr(g.lang, "The link was sent to the student."))
        return redirect(url_for("teacher_meetings"))

    @app.route("/teacher/meetings/<int:rid>/feedback", methods=["POST"])
    @need("teacher")
    def teacher_meeting_feedback(rid):
        r = my_meeting(rid)
        f = request.form
        fb = dict(strengths=clean(f.get("strengths"), 1500), work_on=clean(f.get("work_on"), 1500), plan=clean(f.get("plan"), 1500), links=get_setting("feedback_links", ""))
        if not (fb["strengths"] or fb["work_on"] or fb["plan"]):
            flash_(tr(g.lang, "Write the feedback first."), "err")
            return redirect(url_for("teacher_meetings"))
        ex("UPDATE intro_requests SET feedback=?, status='done', done_at=datetime('now') WHERE id=?", (json.dumps(fb), rid))
        S.send_message(db(), r["student_id"], "meeting_feedback", "Your instructor %s sent you feedback after the meeting. Open My Course to read it.", args=(g.user["name"],), link="/student/meeting")
        commit()
        flash_(tr(g.lang, "Feedback sent to the student."))
        return redirect(url_for("teacher_meetings"))

    # ---------------- student: session content, quiz, certificate ----------------
    @app.route("/student/session/<int:sid>")
    @need("student")
    def student_session(sid):
        s = enrolled(sid, g.user["id"])
        gr = q("SELECT g.*, l.number lnum FROM groups g JOIN levels l ON l.id=g.level_id WHERE g.id=?", (s["group_id"],), one=True)
        mat = q("SELECT * FROM session_material WHERE session_id=? AND task_released=1", (sid,), one=True)
        qs = quiz_questions(get_db(), gr["level_id"], s["number"]) if mat else []
        return render_template("r3/session_student.html", s=s, g_=gr, mat=mat, has_quiz=bool(qs), summary=quiz_summary(get_db(), g.user["id"], sid) if qs else None, fmt=fmt)

    @app.route("/student/quiz/<int:sid>", methods=["GET", "POST"])
    @need("student")
    def student_quiz(sid):
        s = enrolled(sid, g.user["id"])
        gr = q("SELECT g.*, l.number lnum FROM groups g JOIN levels l ON l.id=g.level_id WHERE g.id=?", (s["group_id"],), one=True)
        if not q("SELECT 1 FROM session_material WHERE session_id=? AND task_released=1", (sid,), one=True):
            abort(403)
        qs = quiz_questions(db(), gr["level_id"], s["number"])
        if not qs:
            return redirect(url_for("student_session", sid=sid))
        mine = {a["question_id"]: a for a in q("SELECT * FROM quiz_answers WHERE student_id=? AND session_id=?", (g.user["id"], sid))}
        if request.method == "POST" and not mine:
            for x in qs:
                choice, text, audio, pts, graded = None, "", "", None, 0
                if x["kind"] in AUTO_KINDS:
                    choice = to_int(request.form.get("q%d" % x["id"]), -1)
                    pts, graded = (x["points"] if choice == x["answer"] else 0), 1
                elif x["kind"] == "writing":
                    text = clean(request.form.get("q%d" % x["id"]), 4000)
                else:
                    try:
                        audio = save_upload(request.files.get("a%d" % x["id"]), AUDIO_EXT, "ans")
                    except ValueError:
                        audio = ""
                ex("INSERT INTO quiz_answers(question_id,student_id,session_id,choice,text,audio,points,graded) VALUES(?,?,?,?,?,?,?,?)",
                   (x["id"], g.user["id"], sid, choice, text, audio, pts, graded))
            if gr["teacher_id"]:
                S.send_message(db(), gr["teacher_id"], "quiz_done", "%s submitted the task of session %s (%s).", args=(g.user["name"], s["number"], gr["name"]),
                               link="/teacher/groups/%d" % gr["id"], dedupe="quizdone-s%d-u%d" % (sid, g.user["id"]))
            audit(g.user["id"], "quiz_submitted", str(sid))
            commit()
            flash_(tr(g.lang, "Submitted. Your result is below."))
            return redirect(url_for("student_quiz", sid=sid))
        items = []
        for x in qs:
            dd = dict(x)
            dd["opts"] = json.loads(x["options"])
            dd["mine"] = mine.get(x["id"])
            items.append(dd)
        return render_template("r3/quiz_student.html", s=s, g_=gr, items=items, done=bool(mine), summary=quiz_summary(db(), g.user["id"], sid), fmt=fmt)

    @app.route("/certificate/<int:uid>/<int:gid>.pdf")
    @need()
    def certificate(uid, gid):
        role = g.user["role"]
        if role == "student" and uid != g.user["id"]:
            abort(403)
        if role == "management":
            abort(403)
        gr = group_ok(gid) if role == "teacher" else q("SELECT * FROM groups WHERE id=?", (gid,), one=True)
        if not gr or not q("SELECT 1 FROM enrollments WHERE student_id=? AND group_id=?", (uid, gid), one=True):
            abort(404)
        if not sheet(db(), uid, gid)["passed"]:
            abort(404)
        pdf, _ = build_certificate(db(), uid, gid)
        return send_file(io.BytesIO(pdf), mimetype="application/pdf", download_name="Zia-certificate.pdf")


def reminders(db, at):
    """Intro meetings: reminder to the instructor the day before and about 30 minutes before."""
    n = 0
    for r in q("""SELECT r.*, u.name sname FROM intro_requests r JOIN users u ON u.id=r.student_id WHERE r.status IN ('assigned','scheduled')
                  AND r.chosen!='' AND r.instructor_id IS NOT NULL""", db=db):
        try:
            start = datetime.strptime(r["chosen"], "%Y-%m-%d %H:%M")
        except ValueError:
            continue
        delta = (start - at).total_seconds() / 3600
        if 0 < delta <= 0.6:
            if S.send_message(db, r["instructor_id"], "meeting_reminder30", "Your meeting with %s starts in about 30 minutes (%s).", args=(r["sname"], r["chosen"]),
                              link="/teacher/meetings", dedupe="im30-%d" % r["id"]):
                n += 1
        elif 0.6 < delta <= 24.5:
            if S.send_message(db, r["instructor_id"], "meeting_reminder24", "Reminder: you have a meeting with %s tomorrow (%s).", args=(r["sname"], r["chosen"]),
                              link="/teacher/meetings", dedupe="im24-%d" % r["id"]):
                n += 1
    return n
