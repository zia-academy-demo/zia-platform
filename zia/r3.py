"""Round 3: intro meeting journey, session material + quizzes, score sheet, grades and certificates."""
import io
import json
import os
import re
import secrets
import sys
from datetime import datetime, timedelta
from types import SimpleNamespace

from flask import abort, g, redirect, render_template, request, send_file, send_from_directory, url_for
from werkzeug.utils import secure_filename

from . import qparse

from . import services as S
from . import zoom
from .db import audit, ex, get_setting, q, set_setting, get_db
from .i18n import tr

W = dict(absence=20, commitment=10, interaction=10, home=10, written=35, presentation=15)
ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
AUTO_KINDS = ("mcq", "listening")
HT_LECTURES = 8            # the home tracker covers lectures 1-8; 9 and 10 have none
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


def home_points(db, student_id, gid, maximum=None):
    """Out of 10, from the quizzes the student submitted after his sessions. No quiz yet counts as zero."""
    maximum = W["home"] if maximum is None else maximum
    got = tot = 0.0
    any_ = False
    for s_ in q("SELECT id FROM sessions WHERE group_id=? ORDER BY number", (gid,), db=db):
        qs = quiz_summary(db, student_id, s_["id"])
        if qs and qs.get("submitted") and qs.get("max"):
            got += qs["score"]
            tot += qs["max"]
            any_ = True
    if not any_ or not tot:
        return 0
    return round(maximum * got / tot, 1)


def sheet(db, student_id, gid):
    """Score sheet of one student in one group (level). Automatic parts fill themselves; the rest is typed by the instructor."""
    row = q("SELECT * FROM score_sheets WHERE student_id=? AND group_id=?", (student_id, gid), one=True, db=db)
    st = S.attendance_stats(db, student_id, gid)
    n = q("""SELECT COUNT(*) n, SUM(a.status IN ('present','late','excused')) ok FROM attendance a JOIN sessions s ON s.id=a.session_id
             WHERE s.group_id=? AND a.student_id=?""", (gid, student_id), one=True, db=db)
    att = round(W["absence"] * (n["ok"] or 0) / n["n"], 1) if n["n"] else 0
    written = 0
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
             home=home_points(db, student_id, gid), presentation=row["presentation"] if row else None, absent=st["absent"],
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


def save_score_sheet(db, gid, user_id, form, members=None):
    """The four parts the instructor types, one row per student in the group. The score sheet page and the final exam
    page both call this, so the two screens can never disagree."""
    mem = members if members is not None else S.members(db, gid)
    lim = dict(commitment=W["commitment"], interaction=W["interaction"], presentation=W["presentation"])
    for m_ in mem:
        vals = {}
        for k, mx in lim.items():
            v = (form.get("%s%d" % (k, m_["id"]), "") or "").strip().replace(",", ".")
            try:
                vals[k] = max(0.0, min(float(mx), float(v))) if v != "" else None
            except ValueError:
                vals[k] = None
        ex("""INSERT INTO score_sheets(student_id,group_id,commitment,interaction,presentation,scored_by) VALUES(?,?,?,?,?,?)
              ON CONFLICT(student_id,group_id) DO UPDATE SET commitment=excluded.commitment, interaction=excluded.interaction,
              presentation=excluded.presentation, scored_by=excluded.scored_by""",
           (m_["id"], gid, vals["commitment"], vals["interaction"], vals["presentation"], user_id))
        sh = sheet(db, m_["id"], gid)
        if sh["passed"] and not q("SELECT certified_at FROM score_sheets WHERE student_id=? AND group_id=?", (m_["id"], gid), one=True)["certified_at"]:
            ex("UPDATE score_sheets SET certified_at=datetime('now') WHERE student_id=? AND group_id=?", (m_["id"], gid))
            S.send_message(db, m_["id"], "certificate", "Congratulations! Your result is ready (%s) and your certificate can be downloaded.", args=(sh["letter"],),
                           link="/student", dedupe="cert-g%d" % gid)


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
    d.text((760, 470), "ZIA", font=f, fill="white", anchor="ls")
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

    # ---------------- student journey: intro meeting ----------------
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
            slots = []
            for i in (1, 2, 3):
                dd, tt = request.form.get("d%d" % i, ""), request.form.get("t%d" % i, "")
                try:
                    dt = datetime.strptime(dd + " " + tt, "%Y-%m-%d %H:%M")
                except ValueError:
                    break
                if dt.date() <= S.today():
                    break
                slots.append(dd + " " + tt)
            if len(slots) != 3:
                flash_(tr(g.lang, "Pick 3 time slots."), "err")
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
        return render_template("r3/meeting_student.html", req=req, slots=json.loads(req["slots"]) if req else [], days=days, times=times, fb=fb)

    # ---------------- free trial lecture: the student asks, the academy sets the time ----------------
    @app.route("/student/trial", methods=["GET", "POST"])
    @need("student")
    def student_trial():
        d_ = db()
        req = q("""SELECT r.*, t.name tname, ts.date sdate, ts.start_time sstart, ts.end_time send_, ts.mode smode,
                          ts.location slocation, ts.online_link slink
                   FROM trial_requests r
                   LEFT JOIN trial_sessions ts ON ts.id=r.session_id
                   LEFT JOIN users t ON t.id=ts.teacher_id
                   WHERE r.student_id=? ORDER BY r.id DESC LIMIT 1""", (g.user["id"],), one=True)
        if request.method == "POST":
            if req and req["status"] in ("requested", "scheduled"):
                flash_(tr(g.lang, "You already have a free trial lecture request."), "err")
                return redirect(url_for("student_trial"))
            slots = []
            for i in (1, 2, 3):
                dd, tt = request.form.get("d%d" % i, ""), request.form.get("t%d" % i, "")
                if not dd or not tt:
                    continue
                try:
                    dt = datetime.strptime(dd + " " + tt, "%Y-%m-%d %H:%M")
                except ValueError:
                    continue
                if dt.date() <= S.today():
                    continue
                slots.append(dd + " " + tt)
            when_text = clean(request.form.get("when_text"), 200)
            if len(slots) != 3:
                flash_(tr(g.lang, "Pick 3 time slots."), "err")
                return redirect(url_for("student_trial"))
            ex("INSERT INTO trial_requests(student_id,level,when_text,slots,note) VALUES(?,?,?,?,?)",
               (g.user["id"], clean(request.form.get("level"), 40), when_text, json.dumps(slots),
                clean(request.form.get("note"), 300)), db=d_)
            # the same reason the daily run would open: it goes on the call sheet the moment he asks
            S.open_followup(d_, g.user["id"], "trial", "Asked for a free trial lecture.")
            S.notify_staff(d_, "trial_request", "%s asked for a free trial lecture.", args=(g.user["name"],),
                           link="/admin/trial", admins_first=True)
            audit(g.user["id"], "trial_requested")
            commit()
            flash_(tr(g.lang, "Sent. The academy will confirm the time with you."))
            return redirect(url_for("student_trial"))
        days, times = slot_options()
        return render_template("r3/trial_student.html", req=req,
                               slots=json.loads(req["slots"] or "[]") if req else [], days=days, times=times,
                               levels=q("SELECT * FROM levels ORDER BY number"))

    @app.route("/admin/trial")
    @need("admin", "supervisor", "ops", "teacher")
    def admin_trial():
        rows = []
        mine = g.user["role"] == "teacher"
        mw = " WHERE ts.teacher_id=?" if mine else ""
        ma = (g.user["id"],) if mine else ()
        for r in q("""SELECT r.*, u.name sname, u.phone sphone, ts.date sdate, ts.start_time sstart, ts.end_time send_,
                             t.name tname, ts.mode smode, ts.location slocation
                      FROM trial_requests r JOIN users u ON u.id=r.student_id
                      LEFT JOIN trial_sessions ts ON ts.id=r.session_id LEFT JOIN users t ON t.id=ts.teacher_id"""
                    + mw + """ ORDER BY r.status!='requested', r.id DESC LIMIT 200""", ma):
            dd = dict(r)
            dd["slot_list"] = json.loads(r["slots"] or "[]")
            rows.append(dd)
        sessions = []
        for s_ in q("""SELECT ts.*, t.name tname,
                              (SELECT COUNT(*) FROM trial_requests r WHERE r.session_id=ts.id AND r.status='scheduled') n
                       FROM trial_sessions ts LEFT JOIN users t ON t.id=ts.teacher_id"""
                    + mw + """ ORDER BY ts.status!='scheduled', ts.date DESC, ts.start_time""", ma):
            dd = dict(s_)
            dd["students"] = q("""SELECT u.name FROM trial_requests r JOIN users u ON u.id=r.student_id
                                  WHERE r.session_id=? AND r.status='scheduled' ORDER BY u.name""", (s_["id"],))
            sessions.append(dd)
        return render_template("r3/admin_trial.html", rows=rows, sessions=sessions,
                               teachers=q("SELECT id,name FROM users WHERE role='teacher' AND active=1 ORDER BY name"),
                               students=q("""SELECT u.id, u.name, u.phone FROM users u
                                             WHERE u.role='student' AND u.active=1 ORDER BY u.name"""))

    @app.route("/admin/trial/session/new", methods=["POST"])
    @need("admin", "supervisor", "ops")
    def admin_trial_session_new():
        f = request.form
        try:
            if not f.get("date") or not f.get("start_time") or f.get("start_time", "") >= f.get("end_time", ""):
                raise ValueError("Enter a date and a valid time range.")
            mode = "offline" if f.get("mode") == "offline" else "online"
            loc = clean(f.get("location"), 120) if mode == "offline" else ""
            t = to_int(f.get("teacher_id")) or None
            sid_ = ex("""INSERT INTO trial_sessions(teacher_id,mode,location,online_link,date,start_time,end_time,capacity,note)
                         VALUES(?,?,?,?,?,?,?,?,?)""",
                      (t, mode, loc, clean(f.get("online_link"), 300), f["date"], f["start_time"], f["end_time"],
                       max(1, to_int(f.get("capacity"), 6)), clean(f.get("note"), 300)))
            if t:
                where = loc or tr(g.lang, "Offline") if mode == "offline" else tr(g.lang, "Online")
                S.send_message(db(), t, "trial_session", "You have a free trial lecture on %s, %s–%s (%s).",
                               args=(f["date"], f["start_time"], f["end_time"], where), link="/teacher/schedule")
            # the students picked in the form go on this session: a student with a request already
            # waiting has that request attached, and one with none gets a request that is already set,
            # so the session and the student's own page say the same thing.
            picked = []
            for raw in f.getlist("student_ids"):
                v = to_int(raw)
                if v and v not in picked:
                    picked.append(v)
            cap = max(1, to_int(f.get("capacity"), 6))
            where = (loc or tr(g.lang, "Offline")) if mode == "offline" else tr(g.lang, "Online")
            added = 0
            for st in picked:
                if added >= cap:
                    break
                wait = q("SELECT id FROM trial_requests WHERE student_id=? AND status='requested' ORDER BY id DESC LIMIT 1",
                         (st,), one=True)
                if wait:
                    ex("UPDATE trial_requests SET session_id=?, status='scheduled', decided_at=datetime('now') WHERE id=?",
                       (sid_, wait["id"]))
                else:
                    ex("""INSERT INTO trial_requests(student_id,level,when_text,slots,note,status,session_id,decided_at)
                          VALUES(?,?,?,?,?,'scheduled',?,datetime('now'))""", (st, "", "", "[]", "", sid_))
                added += 1
                S.send_message(db(), st, "trial_set", "Your free trial lecture is set: %s, %s–%s (%s).%s",
                               args=(f["date"], f["start_time"], f["end_time"], where, _join_note(f.get("online_link"), mode)),
                               link="/student/trial")
            if len(picked) > added:
                flash_(tr(g.lang, "The session is full, so the rest were not added."), "err")
            audit(g.user["id"], "trial_session_created", str(sid_))
            commit()
            flash_(tr(g.lang, "Saved."))
        except ValueError as e:
            get_db().rollback()
            flash_(tr(g.lang, str(e)), "err")
        return redirect(url_for("admin_trial"))

    def _join_note(link, mode):
        """The link rides in the same message the student already gets, so nothing new has to be set up."""
        link = clean(link, 300)
        if mode == "online" and link:
            return " " + tr(g.lang, "Join here:") + " " + link
        return ""

    @app.route("/admin/trial/session/<int:sid>/send-link", methods=["POST"])
    @need("admin", "supervisor", "ops")
    def admin_trial_send_link(sid):
        """Sends the online link again to every student on the session."""
        s_ = q("SELECT * FROM trial_sessions WHERE id=?", (sid,), one=True)
        if not s_:
            abort(404)
        if s_["mode"] != "online" or not (s_["online_link"] or "").strip():
            flash_(tr(g.lang, "This session has no online link."), "err")
            return redirect(url_for("admin_trial"))
        n = 0
        for r in q("SELECT student_id FROM trial_requests WHERE session_id=? AND status='scheduled'", (sid,)):
            S.send_message(db(), r["student_id"], "trial_link",
                           "Your free trial lecture is set: %s, %s–%s (%s).%s",
                           args=(s_["date"], s_["start_time"], s_["end_time"], tr(g.lang, "Online"),
                                 _join_note(s_["online_link"], "online")), link="/student/trial")
            n += 1
        commit()
        audit(g.user["id"], "trial_link_sent", "%s %d" % (sid, n))
        flash_(tr(g.lang, "The link was sent to the students on this session."))
        return redirect(url_for("admin_trial"))

    @app.route("/admin/trial/<int:rid>/assign", methods=["POST"])
    @need("admin", "supervisor", "ops")
    def admin_trial_assign(rid):
        r = q("SELECT r.*, u.name sname FROM trial_requests r JOIN users u ON u.id=r.student_id WHERE r.id=?", (rid,), one=True)
        f = request.form
        cdate, cstart, cend = f.get("cdate", "").strip(), f.get("cstart", "").strip(), f.get("cend", "").strip()
        if cdate and cstart and cend:
            if cstart >= cend:
                flash_(tr(g.lang, "Enter a date and a valid time range."), "err")
                return redirect(url_for("admin_trial"))
            teacher = to_int(f.get("teacher")) or None
            s_ = q("""SELECT ts.*, t.name tname FROM trial_sessions ts LEFT JOIN users t ON t.id=ts.teacher_id
                      WHERE ts.date=? AND ts.start_time=? AND ts.status='scheduled'
                        AND (ts.teacher_id IS ? OR ts.teacher_id=?)""", (cdate, cstart, teacher, teacher), one=True)
            if not s_:
                sid_new = ex("""INSERT INTO trial_sessions(teacher_id,mode,location,date,start_time,end_time,capacity,note)
                                VALUES(?,?,?,?,?,?,?,?)""",
                             (teacher, "offline", "فرع المنصورة", cdate, cstart, cend, max(1, to_int(f.get("capacity"), 6)), ""))
                if teacher:
                    S.send_message(db(), teacher, "trial_session", "You have a free trial lecture on %s, %s–%s (%s).",
                                   args=(cdate, cstart, cend, tr(g.lang, "Offline")), link="/teacher/schedule")
                s_ = q("""SELECT ts.*, t.name tname FROM trial_sessions ts LEFT JOIN users t ON t.id=ts.teacher_id
                          WHERE ts.id=?""", (sid_new,), one=True)
        else:
            s_ = q("""SELECT ts.*, t.name tname FROM trial_sessions ts LEFT JOIN users t ON t.id=ts.teacher_id
                      WHERE ts.id=?""", (to_int(f.get("session")),), one=True)
        if not r or not s_ or s_["status"] != "scheduled":
            flash_(tr(g.lang, "Choose a scheduled session."), "err")
            return redirect(url_for("admin_trial"))
        taken = q("SELECT COUNT(*) c FROM trial_requests WHERE session_id=? AND status='scheduled'", (s_["id"],), one=True)["c"]
        if taken >= (s_["capacity"] or 0):
            flash_(tr(g.lang, "This trial session is full."), "err")
            return redirect(url_for("admin_trial"))
        ex("UPDATE trial_requests SET session_id=?, status='scheduled', decided_at=datetime('now') WHERE id=?", (s_["id"], rid))
        where = (s_["location"] or tr(g.lang, "Offline")) if s_["mode"] == "offline" else tr(g.lang, "Online")
        S.send_message(db(), r["student_id"], "trial_set", "Your free trial lecture is set: %s, %s–%s (%s) with %s.",
                       args=(s_["date"], s_["start_time"], s_["end_time"], where, s_["tname"] or ""), link="/student/trial")
        if s_["teacher_id"]:
            S.send_message(db(), s_["teacher_id"], "trial_join", "A student joined your free trial lecture: %s.",
                           args=(r["sname"],), link="/teacher/schedule")
        audit(g.user["id"], "trial_assigned", str(rid))
        commit()
        flash_(tr(g.lang, "Saved."))
        return redirect(url_for("admin_trial"))

    @app.route("/admin/trial/session/<int:sid>/<act>", methods=["POST"])
    @need("admin", "supervisor", "ops")
    def admin_trial_session_act(sid, act):
        if act == "cancel":
            ex("UPDATE trial_sessions SET status='cancelled' WHERE id=?", (sid,))
            for r in q("SELECT * FROM trial_requests WHERE session_id=? AND status='scheduled'", (sid,)):
                ex("UPDATE trial_requests SET session_id=NULL, status='requested', decided_at=NULL WHERE id=?", (r["id"],))
                S.send_message(db(), r["student_id"], "trial_back",
                               "Your free trial lecture was cancelled. We will offer you another time.", link="/student/trial")
        elif act == "done":
            ex("UPDATE trial_sessions SET status='done' WHERE id=?", (sid,))
            ex("UPDATE trial_requests SET status='done' WHERE session_id=?", (sid,))
        else:
            abort(404)
        audit(g.user["id"], "trial_session_" + act, str(sid))
        commit()
        flash_(tr(g.lang, "Saved."))
        return redirect(url_for("admin_trial"))

    # ---------------- admin: meeting requests, free lectures, quiz questions ----------------
    @app.route("/admin/meetings")
    @need("admin", "supervisor", "ops", "teacher")
    def admin_meetings():
        rows = []
        mine = g.user["role"] == "teacher"
        for r in q("""SELECT r.*, u.name sname, u.phone, t.name tname FROM intro_requests r JOIN users u ON u.id=r.student_id
                      LEFT JOIN users t ON t.id=r.instructor_id"""
                   + (" WHERE r.instructor_id=?" if mine else "")
                   + """ ORDER BY r.status='done', r.id DESC LIMIT 100""", ((g.user["id"],) if mine else ())):
            dd = dict(r)
            dd["slot_list"] = json.loads(r["slots"])
            rows.append(dd)
        paid = {r["student_id"] for r in q("SELECT DISTINCT student_id FROM payments WHERE status='approved'")}
        return render_template("r3/admin_meetings.html", rows=rows, paid=paid, links=get_setting("feedback_links", ""),
                               show_money=g.user["role"] in ("owner", "admin", "ops"),
                               files=q("SELECT * FROM feedback_files ORDER BY id"),
                               teachers=q("SELECT id,name FROM users WHERE role='teacher' AND active=1 ORDER BY name"))

    @app.route("/admin/meetings/<int:rid>/free", methods=["POST"])
    @need("admin", "supervisor", "ops")
    def admin_meeting_free(rid):
        r = q("SELECT * FROM intro_requests WHERE id=?", (rid,), one=True)
        if not r:
            abort(404)
        ex("UPDATE intro_requests SET free=? WHERE id=?", (0 if r["free"] else 1, rid))
        audit(g.user["id"], "meeting_free_toggled", str(rid))
        commit()
        flash_(tr(g.lang, "Saved."))
        return redirect(url_for("admin_meetings"))

    @app.route("/admin/meetings/<int:rid>/assign", methods=["POST"])
    @need("admin", "supervisor", "ops")
    def admin_meeting_assign(rid):
        r = q("SELECT r.*, u.name sname FROM intro_requests r JOIN users u ON u.id=r.student_id WHERE r.id=?", (rid,), one=True)
        t = q("SELECT * FROM users WHERE id=? AND role='teacher' AND active=1", (to_int(request.form.get("teacher")),), one=True)
        slot = request.form.get("slot", "")
        cdate, ctime = request.form.get("cdate", "").strip(), request.form.get("ctime", "").strip()
        if cdate and ctime:
            slot = cdate + " " + ctime
        if not r or not t or not slot:
            flash_(tr(g.lang, "Choose a slot and an instructor."), "err")
            return redirect(url_for("admin_meetings"))
        ex("UPDATE intro_requests SET instructor_id=?, chosen=?, status=CASE WHEN status='requested' THEN 'assigned' ELSE status END WHERE id=?", (t["id"], slot, rid))
        # the fee goes down the same payments path as the rest of the money, so it lands in the accounts and
        # shows in the student's payments. Only the owner, an admin or ops may set it; a free meeting has none.
        if g.user["role"] in ("owner", "admin", "ops") and not r["free"]:
            fee = to_int(request.form.get("fee"))
            if fee > 0 and not r["fee"]:      # the fee is recorded once; saving the form again cannot charge twice
                method = request.form.get("fee_method") if request.form.get("fee_method") in ("cash", "bank", "wallet") else "cash"
                ex("INSERT INTO payments(student_id,enrollment_id,amount,method,status,note,paid_at,reviewed_by,channel)"
                   " VALUES(?,NULL,?,?,'approved',?,?,?,'meeting')",
                   (r["student_id"], fee, method, "Intro meeting fee", S.today().isoformat(), g.user["id"]))
                ex("UPDATE intro_requests SET fee=?, fee_method=?, fee_at=datetime('now'), fee_by=? WHERE id=?",
                   (fee, method, g.user["id"], rid))
        S.send_message(db(), t["id"], "meeting_assigned", "New one-to-one meeting: %s on %s. Open Intro meetings to send the Zoom link.", args=(r["sname"], slot), link="/teacher/meetings")
        S.send_message(db(), r["student_id"], "meeting_set", "Your one-to-one meeting is set: %s with %s.", args=(slot, t["name"]), link="/student/meeting")
        audit(g.user["id"], "meeting_assigned", str(rid))
        commit()
        flash_(tr(g.lang, "Saved."))
        return redirect(url_for("admin_meetings"))

    @app.route("/admin/meetings/links", methods=["POST"])
    @need("admin")
    def admin_meeting_links():
        set_setting("feedback_links", clean(request.form.get("links"), 2000))
        audit(g.user["id"], "feedback_links_saved", "")
        commit()
        flash_(tr(g.lang, "Saved."))
        return redirect(url_for("admin_meetings"))

    FEEDBACK_EXT = {"pdf", "doc", "docx"}
    FEEDBACK_MAX = 10 * 1024 * 1024      # 10 MB a file; the request as a whole is capped at 15 MB

    @app.route("/admin/meetings/files", methods=["POST"])
    @need("admin")
    def admin_meeting_files():
        added = 0
        for f in request.files.getlist("files"):
            if not f or not f.filename:
                continue
            ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
            if ext not in FEEDBACK_EXT:
                flash_(tr(g.lang, "Only PDF and Word files."), "err")
                continue
            data = f.read()
            if len(data) > FEEDBACK_MAX:
                flash_(tr(g.lang, "The file is bigger than 10 MB."), "err")
                continue
            if not data:
                continue
            f.stream.seek(0)
            stored = save_upload(f, FEEDBACK_EXT, "fb", max_mb=8)
            ex("INSERT INTO feedback_files(name,filename,mime,size) VALUES(?,?,?,?)",
               (clean(f.filename, 120), stored, f.mimetype or "", len(data)))
            added += 1
        if added:
            audit(g.user["id"], "feedback_files_added", str(added))
            commit()
            flash_(tr(g.lang, "Saved."))
        return redirect(url_for("admin_meetings"))

    @app.route("/admin/meetings/files/<int:fid>/delete", methods=["POST"])
    @need("admin")
    def admin_meeting_file_delete(fid):
        r = q("SELECT * FROM feedback_files WHERE id=?", (fid,), one=True)
        if r:
            try:
                os.remove(os.path.join(UP, r["filename"]))
            except OSError:
                pass
            ex("DELETE FROM feedback_files WHERE id=?", (fid,))
            audit(g.user["id"], "feedback_file_deleted", str(fid))
            commit()
            flash_(tr(g.lang, "Saved."))
        return redirect(url_for("admin_meetings"))

    @app.route("/files/feedback/<int:fid>")
    @need("student", "teacher", "admin")
    def feedback_file(fid):
        r = q("SELECT * FROM feedback_files WHERE id=?", (fid,), one=True)
        if not r:
            abort(404)
        return send_from_directory(UP, r["filename"], as_attachment=True, download_name=r["name"])

    # ---------------- owner: questions in from a file, reviewed before they save ----------------
    Q_KINDS = ("quiz", "exam", "placement")

    def q_rows_from_text(iid, raw):
        """Replace the review rows of import iid with the questions read out of raw."""
        set_setting("q_import_text_%d" % iid, raw[:20000])
        ex("DELETE FROM q_import_rows WHERE import_id=?", (iid,))
        pos = 0
        for row in qparse.parse_questions(raw):
            pos += 1
            ex("""INSERT INTO q_import_rows(import_id,position,kind,text,options,answer,points,flag)
                  VALUES(?,?,?,?,?,?,?,?)""",
               (iid, pos, row["kind"], row["text"], json.dumps(row["options"]), row["answer"],
                row["points"], row["flag"]))
        q_audio_in_order(iid)
        ex("UPDATE q_imports SET status='ready' WHERE id=?", (iid,))
        return pos

    def q_audio_in_order(iid):
        """The files take the questions in the order they were uploaded: the first file on the first question, the
        second on the second, and so on. He sees the result on the review page and changes any of them there."""
        files = [dict(x) for x in q("SELECT * FROM q_import_audio WHERE import_id=? ORDER BY id", (iid,))]
        if not files:
            return 0
        rows = [dict(x) for x in q("SELECT id FROM q_import_rows WHERE import_id=? ORDER BY position, id", (iid,))]
        for i, r in enumerate(rows):
            ex("UPDATE q_import_rows SET audio=? WHERE id=?",
               (files[i]["stored"] if i < len(files) else "", r["id"]))
        return min(len(files), len(rows))

    def _nums(text):
        """Digits in a message the code builds: ٤ in Arabic, 4 in English, the same as the pages show."""
        t = str(text)
        return t.translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")) if g.lang == "ar" else t

    def q_apply_answers(iid, answers_raw):
        """Read an answers file onto the questions already read for this import, by question number. A question the
        key does not cover keeps no answer and stays flagged, and a number the key has but no question matches is
        reported back — nothing is guessed."""
        key, odd = qparse.parse_answer_key(answers_raw)
        rows = [dict(r) for r in q("SELECT * FROM q_import_rows WHERE import_id=? ORDER BY position, id", (iid,))]
        for r in rows:
            r["options"] = json.loads(r["options"] or "[]")
            r["answer"] = -1 if r["answer"] is None else r["answer"]
        info = qparse.apply_answer_key(rows, key)
        for r in rows:
            ex("UPDATE q_import_rows SET answer=?, flag=? WHERE id=?", (r["answer"], r["flag"], r["id"]))
        set_setting("q_import_answers_%d" % iid, (answers_raw or "")[:20000])
        info["odd"] = odd[:6]
        info["read"] = len(key)
        set_setting("q_import_key_%d" % iid, json.dumps(info)[:4000])
        return info

    @app.route("/admin/questions/upload", methods=["POST"])
    @need("owner")
    def q_import_upload():
        kind = request.form.get("kind", "quiz")
        if kind not in Q_KINDS:
            abort(400)
        lv, no = to_int(request.form.get("level"), 0), to_int(request.form.get("no"), 0)

        def back():
            if kind == "placement":
                return redirect(url_for("admin_placement"))
            if kind == "exam" and lv:
                return redirect(url_for("admin_exam", lid=lv))
            return redirect(url_for("admin_quiz"))
        try:
            stored = save_upload(request.files.get("file"), {"pdf", "docx", "txt"}, "q", max_mb=10)
        except ValueError:
            flash_(tr(g.lang, "Upload a PDF, a Word file or a text file."), "err")
            return back()
        if not stored:
            flash_(tr(g.lang, "Upload a PDF, a Word file or a text file."), "err")
            return back()
        ex("INSERT INTO q_imports(kind,level_id,quiz_no,filename,stored,status,created_by) VALUES(?,?,?,?,?, 'pending', ?)",
           (kind, lv, no, clean(request.files["file"].filename, 120), stored, g.user["id"]))
        iid = q("SELECT last_insert_rowid() i", one=True)["i"]
        audit(g.user["id"], "q_import_uploaded", "%s %s" % (kind, iid))
        commit()
        text = ""
        try:
            text, how = qparse.read_text(os.path.join(app.config["UPLOAD_DIR"], stored),
                                         clean(request.files["file"].filename, 120))
        except Exception:
            text = ""
        if text.strip():
            found = q_rows_from_text(iid, text)
            commit()
            flash_(tr(g.lang, "Read the file. %d questions came out; check them before saving.") % found)
        else:
            flash_(tr(g.lang, "Nothing readable came out of this file. If it is a scan or a picture, paste the questions below and press read again."), "err")
        # the answers may come in a file of their own: read it onto the questions by number
        ans_file = request.files.get("file2")
        if ans_file and ans_file.filename:
            ans_name = clean(ans_file.filename, 120)
            try:
                stored2 = save_upload(ans_file, {"pdf", "docx", "txt"}, "q", max_mb=10)
            except ValueError:
                stored2 = None
                flash_(tr(g.lang, "The answers file has to be a PDF, a Word file or a text file."), "err")
            if stored2:
                ex("UPDATE q_imports SET answers_filename=?, answers_stored=? WHERE id=?", (ans_name, stored2, iid))
                ans_text = ""
                try:
                    ans_text, _how = qparse.read_text(os.path.join(app.config["UPLOAD_DIR"], stored2), ans_name, answers=True)
                except Exception:
                    ans_text = ""
                if ans_text.strip():
                    info = q_apply_answers(iid, ans_text)
                    commit()
                    flash_(tr(g.lang, "The answers file: %(n)s answers matched to their questions, %(m)s question still "
                                      "without a correct answer.") % {"n": _nums(info["matched"]), "m": _nums(info["missing"])},
                           "ok" if not info["missing"] else "err")
                    if info["extra"]:
                        flash_(tr(g.lang, "The answers file has numbers with no question: %s") %
                               ("، " if g.lang == "ar" else ", ").join(_nums(x) for x in info["extra"]))
                else:
                    flash_(tr(g.lang, "Nothing readable came out of the answers file."), "err")
        # the sound of the questions: one or more files uploaded with the questions, kept with the import, and
        # handed to a question from the review page. One file and it belongs to the listening questions by itself.
        kept = 0
        for af in [x for x in request.files.getlist("audio") if x and x.filename][:12]:
            try:
                st_audio = save_upload(af, AUDIO_EXT, "qa", max_mb=12)
            except ValueError:
                st_audio = None
                flash_(tr(g.lang, "The audio has to be an mp3, m4a, wav or ogg file."), "err")
            if st_audio:
                ex("INSERT INTO q_import_audio(import_id,filename,stored) VALUES(?,?,?)",
                   (iid, clean(af.filename, 120), st_audio))
                kept += 1
        if kept:
            laid = q_audio_in_order(iid)
            commit()
            flash_(tr(g.lang, "The audio: %(n)s files kept. Each one went to its own question in the order you "
                              "uploaded them: the first file on the first question, the second on the second, and "
                              "so on. Check the order on the review page and change any of them there.")
                   % {"n": _nums(kept)} if laid else
                   tr(g.lang, "The audio: %(n)s files kept with the import. Read the questions again and they will "
                              "take them in order.") % {"n": _nums(kept)})
        return redirect(url_for("q_import_review", iid=iid))

    @app.route("/files/qaudio/<int:aid>")
    @need("owner")
    def file_q_import_audio(aid):
        r = q("SELECT * FROM q_import_audio WHERE id=?", (aid,), one=True)
        if not r:
            abort(404)
        return send_from_directory(UP, r["stored"])

    @app.route("/admin/questions/<int:iid>/audio/<int:aid>/all", methods=["POST"])
    @need("owner")
    def q_import_audio_all(iid, aid):
        """One file for the whole import: a listening exam where every question plays the same sound. Any question
        that needs another sound is changed on its own row afterwards."""
        a = q("SELECT * FROM q_import_audio WHERE id=? AND import_id=?", (aid, iid), one=True)
        if not a:
            abort(404)
        ex("UPDATE q_import_rows SET audio=? WHERE import_id=?", (a["stored"], iid))
        commit()
        flash_(tr(g.lang, "The file is on every question. Change the ones that need another sound."))
        return redirect(url_for("q_import_review", iid=iid))

    @app.route("/admin/questions/<int:iid>")
    @need("owner")
    def q_import_review(iid):
        imp = q("SELECT * FROM q_imports WHERE id=?", (iid,), one=True)
        if not imp:
            abort(404)
        rows = [dict(r) for r in q("SELECT * FROM q_import_rows WHERE import_id=? ORDER BY position, id", (iid,))]
        for r in rows:
            r["opts"] = json.loads(r["options"] or "[]")
        try:
            answers_info = json.loads(get_setting("q_import_key_%d" % iid, "") or "{}")
        except ValueError:
            answers_info = {}
        files = [dict(a) for a in q("SELECT * FROM q_import_audio WHERE import_id=? ORDER BY id", (iid,))]
        for f in files:
            f["questions"] = [r["position"] for r in rows if (r.get("audio") or "") == f["stored"]]
        return render_template("r3/q_import.html", imp=imp, rows=rows,
                               audio=files,
                               levels=q("SELECT * FROM levels ORDER BY number"),
                               answers_info=answers_info,
                               preview=get_setting("q_import_text_%d" % iid, ""))

    @app.route("/admin/questions/<int:iid>/parse", methods=["POST"])
    @need("owner")
    def q_import_parse(iid):
        imp = q("SELECT * FROM q_imports WHERE id=?", (iid,), one=True)
        if not imp:
            abort(404)
        raw = request.form.get("block", "")
        q_rows_from_text(iid, raw)
        commit()
        flash_(tr(g.lang, "Read the questions. Check them before saving."))
        return redirect(url_for("q_import_review", iid=iid))

    @app.route("/admin/questions/<int:iid>/answers", methods=["POST"])
    @need("owner")
    def q_import_answers(iid):
        """The answers on their own, again: a file or a line of text, read onto the questions already on the page."""
        imp = q("SELECT * FROM q_imports WHERE id=?", (iid,), one=True)
        if not imp:
            abort(404)
        raw = clean(request.form.get("key"), 4000)
        f = request.files.get("answers")
        if f and f.filename:
            try:
                stored = save_upload(f, {"pdf", "docx", "txt"}, "q", max_mb=10)
            except ValueError:
                stored = None
                flash_(tr(g.lang, "The answers file has to be a PDF, a Word file or a text file."), "err")
            if stored:
                name = clean(f.filename, 120)
                ex("UPDATE q_imports SET answers_filename=?, answers_stored=? WHERE id=?", (name, stored, iid))
                try:
                    raw, _how = qparse.read_text(os.path.join(app.config["UPLOAD_DIR"], stored), name, answers=True)
                except Exception:
                    raw = ""
        if not (raw or "").strip():
            flash_(tr(g.lang, "Pick the answers file, or paste the answers."), "err")
            return redirect(url_for("q_import_review", iid=iid))
        info = q_apply_answers(iid, raw)
        audit(g.user["id"], "q_import_answers", "%s %s" % (iid, info.get("matched")))
        commit()
        flash_(tr(g.lang, "The answers file: %(n)s answers matched to their questions, %(m)s question still without a "
                          "correct answer.") % {"n": _nums(info["matched"]), "m": _nums(info["missing"])},
               "ok" if not info["missing"] else "err")
        if info["extra"]:
            flash_(tr(g.lang, "The answers file has numbers with no question: %s") % ("، " if g.lang == "ar" else ", ").join(_nums(x) for x in info["extra"]))
        return redirect(url_for("q_import_review", iid=iid))

    @app.route("/admin/questions/<int:iid>/row/<int:rid>", methods=["POST"])
    @need("owner")
    def q_import_row(iid, rid):
        if request.form.get("act") == "del":
            ex("DELETE FROM q_import_rows WHERE id=? AND import_id=?", (rid, iid))
        else:
            opts = [clean(x, 300) for x in request.form.get("options", "").splitlines() if x.strip()][:6]
            kind = request.form.get("kind")
            if kind not in ("mcq", "listening", "writing", "speaking"):
                kind = "mcq"
            ans = to_int(request.form.get("answer"), 0) - 1          # 0 in the form means "no answer chosen yet"
            if kind in ("writing", "speaking") or not (0 <= ans < len(opts)):
                ans = -1 if kind in ("mcq", "listening") else -1
            aud = clean(request.form.get("audio"), 120)
            if aud and not q("SELECT 1 FROM q_import_audio WHERE import_id=? AND stored=?", (iid, aud), one=True):
                aud = ""
            ex("""UPDATE q_import_rows SET kind=?, text=?, options=?, answer=?, points=?, flag=?, audio=?
                  WHERE id=? AND import_id=?""",
               (kind, clean(request.form.get("text"), 1500), json.dumps(opts), ans,
                max(1, to_int(request.form.get("points"), 1)), "", aud, rid, iid))
        commit()
        flash_(tr(g.lang, "Saved."))
        return redirect(url_for("q_import_review", iid=iid))

    @app.route("/admin/questions/<int:iid>/save", methods=["POST"])
    @need("owner")
    def q_import_save(iid):
        imp = q("SELECT * FROM q_imports WHERE id=?", (iid,), one=True)
        if not imp:
            abort(404)
        rows = q("SELECT * FROM q_import_rows WHERE import_id=? ORDER BY position, id", (iid,))
        if not rows:
            flash_(tr(g.lang, "Nothing to save yet."), "err")
            return redirect(url_for("q_import_review", iid=iid))
        def ready(r):
            if not (r["text"] or "").strip():
                return False
            if r["kind"] in ("mcq", "listening"):
                return len(json.loads(r["options"] or "[]")) >= 2 and 0 <= r["answer"] < len(json.loads(r["options"] or "[]"))
            return True

        usable = [r for r in rows if ready(r)]
        left = len(rows) - len(usable)
        if not usable:
            flash_(tr(g.lang, "Nothing is ready to save yet: every question still needs its text, and a choice question needs its options and the correct one."), "err")
            return redirect(url_for("q_import_review", iid=iid))
        rows = usable
        if imp["kind"] == "quiz":
            base = q("SELECT coalesce(max(position),-1) p FROM quiz_questions WHERE level_id=? AND session_number=?",
                     (imp["level_id"], imp["quiz_no"] or 1), one=True)["p"]
            for i, r in enumerate(rows, 1):
                ex("""INSERT INTO quiz_questions(level_id,session_number,position,kind,text,options,answer,points,audio)
                      VALUES(?,?,?,?,?,?,?,?,?)""",
                   (imp["level_id"], imp["quiz_no"] or 1, base + i, r["kind"], r["text"], r["options"], r["answer"],
                    r["points"], r["audio"] if "audio" in r.keys() else ""))
        elif imp["kind"] == "exam":
            exm = q("SELECT * FROM exams WHERE level_id=?", (imp["level_id"],), one=True)
            if not exm:
                ex("INSERT INTO exams(level_id,title) VALUES(?,?)", (imp["level_id"], "Final exam"))
                eid = q("SELECT last_insert_rowid() i", one=True)["i"]
            else:
                eid = exm["id"]
            for i, r in enumerate(rows, 1):
                ex("""INSERT INTO exam_questions(exam_id,position,kind,text,options,answer,points,audio)
                      VALUES(?,?,?,?,?,?,?,?)""",
                   (eid, i, "mcq" if r["kind"] in ("mcq", "listening") else "text", r["text"], r["options"],
                    r["answer"], r["points"], r["audio"] if "audio" in r.keys() else ""))
        else:
            for i, r in enumerate(rows, 1):
                ex("""INSERT INTO placement_questions(section,step,text,options,answer,active,audio)
                      VALUES('grammar',?,?,?,?,1,?)""",
                   (i, r["text"], r["options"], r["answer"], r["audio"] if "audio" in r.keys() else ""))
        ex("UPDATE q_imports SET status='done' WHERE id=?", (iid,))
        audit(g.user["id"], "q_import_saved", "%s %s rows" % (imp["kind"], len(rows)))
        commit()
        if left:
            flash_(tr(g.lang, "%d questions were saved. %d stayed behind because something is still missing.") % (len(rows), left))
        else:
            flash_(tr(g.lang, "Questions saved."))
        if imp["kind"] == "exam" and imp["level_id"]:
            lv = q("SELECT * FROM levels WHERE id=?", (imp["level_id"],), one=True)
            if lv:
                return redirect(url_for("admin_exam", lid=lv["id"]))
        if imp["kind"] == "placement":
            return redirect(url_for("admin_placement_questions"))
        return redirect(url_for("admin_quiz"))

    @app.route("/admin/quiz", methods=["GET", "POST"])
    @need("owner")
    def admin_quiz():
        lv = to_int(request.values.get("level"), 0)
        no = to_int(request.values.get("no"), 1)
        if no < 1 or no > HT_LECTURES:            # the home tracker runs for lectures 1-8 only
            no = 1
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
                    audio = save_upload(request.files.get("audio"), AUDIO_EXT, "qa", max_mb=12)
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
        imports = q("SELECT * FROM q_imports ORDER BY id DESC LIMIT 12")
        qs = []
        for x in q("SELECT * FROM quiz_questions WHERE level_id=? AND session_number=? ORDER BY position, id", (lv, no)):
            dd = dict(x)
            dd["opts"] = json.loads(x["options"])
            qs.append(dd)
        counts = {r["session_number"]: r["c"] for r in q("SELECT session_number, COUNT(*) c FROM quiz_questions WHERE level_id=? GROUP BY session_number", (lv,))}
        return render_template("r3/admin_quiz.html", imports=imports, levels=levels, lv=lv, no=no, qs=qs, counts=counts)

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
            save_score_sheet(d_, gid, g.user["id"], request.form, mem)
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
        return render_template("r3/teacher_meetings.html", rows=rows, links=get_setting("feedback_links", ""),
                               files=q("SELECT id,name FROM feedback_files ORDER BY id"), zoom_ok=zoom.configured(db()))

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
        fb = dict(strengths=clean(f.get("strengths"), 1500), work_on=clean(f.get("work_on"), 1500), plan=clean(f.get("plan"), 1500), links=get_setting("feedback_links", ""),
                  files=[dict(id=x["id"], name=x["name"]) for x in q("SELECT id,name FROM feedback_files ORDER BY id")])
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
                        audio = save_upload(request.files.get("a%d" % x["id"]), AUDIO_EXT, "ans", max_mb=12)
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
        return send_file(io.BytesIO(pdf), mimetype="application/pdf", download_name="ZIA-certificate.pdf")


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
