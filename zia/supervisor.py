"""Supervision: instructor activity, group drill-in, alerts, instructor comparison, student ratings,
and the lecture-material escalation chain (in-platform notifications only)."""
from datetime import datetime, timedelta
from functools import wraps

from flask import abort, g, redirect, render_template, request, url_for

from . import services as S
from .db import audit, ex, get_db, get_setting, q, set_setting
from .i18n import tr

DAYS = 90
ALERT_DAYS = 7                                  # the alerts panel looks this far back
ALERT_ROLES = "owner,admin,management,supervisor"   # who is on the material escalation chain; a person can be swapped by changing their role
ROLE_CHOICES = ("owner", "admin", "management", "supervisor")
STEP_HOURS = "2,6,12"                          # first alerts after a lecture ends
STEP_REPEAT = "12"                             # then every 12 hours until the material is up
LATE_MIN = 20                                  # starting the session this late counts as late


# ---------- small helpers ----------
def is_supervisor(user):
    """The supervisor seat: the supervisor role, or any staff account carrying the supervisor flag on top of its role."""
    if not user:
        return False
    if user["role"] in ("owner", "admin", "management", "supervisor", "ops"):
        return True
    try:
        return bool(user["supervisor"])
    except (IndexError, KeyError):
        return False


def pct(part, whole):
    if not whole:
        return None
    return int(round(100.0 * (part or 0) / whole))


def _dt(date_s, time_s):
    try:
        return datetime.strptime((date_s or "") + " " + (time_s or "00:00")[:5], "%Y-%m-%d %H:%M")
    except ValueError:
        return None


def local_ts(ts):
    """Session times are stored in academy wall-clock time, so they compare directly with the session start."""
    if not ts:
        return None
    naive = None
    for fmt, cut in (("%Y-%m-%d %H:%M:%S", 19), ("%Y-%m-%d %H:%M", 16), ("%Y-%m-%dT%H:%M:%S", 19)):
        try:
            naive = datetime.strptime(ts[:cut], fmt)
            break
        except ValueError:
            continue
    if naive is None:
        return None
    return naive


def _to_local(naive):
    try:
        from datetime import timezone
        return naive.replace(tzinfo=timezone.utc).astimezone(S.TZ).replace(tzinfo=None)
    except Exception:
        return naive


def hhmm(ts):
    d = local_ts(ts)
    return d.strftime("%H:%M") if d else ""


# ---------- session rows ----------
SESSION_SQL = """
SELECT s.id, s.number, s.date, s.start_time, s.end_time, s.kind, s.status, s.started_at,
       g.id gid, g.name gname, g.mode, g.teacher_id, t.name tname, l.number lnum,
       (SELECT COUNT(*) FROM attendance a WHERE a.session_id=s.id) att_n,
       (SELECT COUNT(*) FROM attendance a WHERE a.session_id=s.id AND a.status IN ('present','late')) att_p,
       (SELECT 1 FROM session_material sm WHERE sm.session_id=s.id
          AND (COALESCE(sm.material_url,'')<>'' OR COALESCE(sm.recording_url,'')<>'')) has_sm,
       (SELECT 1 FROM materials m WHERE m.group_id=s.group_id AND m.session_number=s.number
          AND (COALESCE(m.filename,'')<>'' OR COALESCE(m.url,'')<>'')) has_m
FROM sessions s JOIN groups g ON g.id=s.group_id JOIN levels l ON l.id=g.level_id
LEFT JOIN users t ON t.id=g.teacher_id
WHERE {where}
ORDER BY s.date DESC, s.start_time DESC, s.number DESC LIMIT {limit}
"""


def session_rows(db, where, args=(), limit=300, now=None):
    now = now or S.now()
    out = []
    sql = SESSION_SQL.replace("{where}", where).replace("{limit}", str(int(limit)))
    for r in q(sql, tuple(args), db=db):
        d = dict(r)
        entered = local_ts(d["started_at"])
        start = _dt(d["date"], d["start_time"])
        same_day = bool(entered and start and entered.date() == start.date())
        # a session entered on another day is shown with its date and is not called late
        d["entered_at"] = entered.strftime("%H:%M") if same_day else (entered.strftime("%d/%m %H:%M") if entered else "")
        d["attendance_done"] = (d["att_n"] or 0) > 0
        d["material"] = bool(d["has_sm"] or d["has_m"])
        end = _dt(d["date"], d["end_time"])
        d["ended"] = bool(end and end <= now)
        d["overdue_h"] = round((now - end).total_seconds() / 3600.0, 1) if d["ended"] else None
        d["late"] = bool(same_day and (entered - start).total_seconds() > LATE_MIN * 60)
        d["missed"] = bool(d["ended"] and d["status"] != "cancelled" and not d["started_at"] and not d["attendance_done"])
        d["material_due"] = bool(d["ended"] and d["status"] != "cancelled" and d["kind"] == "lecture" and not d["material"])
        d["att_pct"] = pct(d["att_p"], d["att_n"])
        out.append(d)
    return out


def instructor_options(db):
    return q("SELECT id, name FROM users WHERE role='teacher' AND active=1 ORDER BY name", db=db)


def instructor_stats(db, tid, name, now=None, days=DAYS):
    now = now or S.now()
    since = (now - timedelta(days=days)).strftime("%Y-%m-%d")
    rows = session_rows(db, "g.teacher_id=? AND s.date>=? AND s.kind='lecture' AND s.status!='cancelled'", (tid, since), 500, now)
    groups = q("SELECT COUNT(*) c FROM groups WHERE teacher_id=? AND status IN ('forming','active')", (tid,), one=True, db=db)["c"]
    att = q("""SELECT COUNT(*) c, SUM(CASE WHEN a.status IN ('present','late') THEN 1 ELSE 0 END) p FROM attendance a
               JOIN sessions s ON s.id=a.session_id JOIN groups g ON g.id=s.group_id
               WHERE g.teacher_id=? AND s.date>=?""", (tid, since), one=True, db=db)
    quiz = q("""SELECT SUM(qa.points) p, SUM(qq.points) m FROM quiz_answers qa JOIN quiz_questions qq ON qq.id=qa.question_id
                JOIN sessions s ON s.id=qa.session_id JOIN groups g ON g.id=s.group_id
                WHERE g.teacher_id=? AND s.date>=? AND qa.graded=1""", (tid, since), one=True, db=db)
    exam = q("""SELECT SUM(a.score) p, SUM(a.max_score) m FROM exam_attempts a JOIN sessions s ON s.id=a.session_id
                JOIN groups g ON g.id=s.group_id WHERE g.teacher_id=? AND s.date>=? AND a.needs_review=0""", (tid, since), one=True, db=db)
    rate = q("SELECT AVG(stars) a, COUNT(*) c FROM instructor_ratings WHERE teacher_id=?", (tid,), one=True, db=db)
    done = [r for r in rows if r["ended"]]
    mat_up = len([r for r in done if r["material"]])
    missed = [r for r in rows if r["missed"]]
    return dict(id=tid, name=name, groups=groups, sessions=len(rows),
                entered=len([r for r in rows if r["started_at"] or r["attendance_done"]]),
                late=len([r for r in rows if r["late"]]),
                att_pct=pct(att["p"], att["c"]), att_n=att["c"] or 0,
                quiz_pct=pct(quiz["p"], quiz["m"]), quiz_n=quiz["m"] or 0,
                exam_pct=pct(exam["p"], exam["m"]), exam_n=exam["m"] or 0,
                mat_due=len(done), mat_up=mat_up, mat_pct=pct(mat_up, len(done)),
                rating=(round(rate["a"], 1) if rate["a"] else None), rating_n=rate["c"] or 0,
                missed=len(missed), missed_rows=missed[:5])


def instructor_overview(db, tid=None, now=None):
    now = now or S.now()
    return [instructor_stats(db, t["id"], t["name"], now) for t in instructor_options(db) if not tid or t["id"] == tid]


def alerts(db, now=None):
    """Two live alert lists, worked out from the data itself: nobody entered the session, material never uploaded."""
    now = now or S.now()
    since = (now - timedelta(days=ALERT_DAYS)).strftime("%Y-%m-%d")
    rows = session_rows(db, "s.date>=? AND g.status IN ('forming','active')", (since,), 500, now)
    steps, _repeat = _steps(db)
    no_enter = [r for r in rows if r["missed"] and r["kind"] == "lecture"]
    no_material = [r for r in rows if r["material_due"] and (r["overdue_h"] or 0) >= steps[0]]
    return no_enter, no_material


# ---------- every alert, in one feed ----------
# The owner wants the whole picture on one page, not only the instructor who did not enter: what the student did
# not do, what the instructor did not do, and the detail behind each one. Each kind is one query over the sessions
# in the range, so the page reads the record itself and never a summary of it.
ALERT_KINDS = ("teacher_no_enter", "teacher_no_material", "student_absent", "student_missing", "student_no_quiz")
ALERT_TITLES = {
    "teacher_no_enter": "The instructor did not enter the lecture",
    "teacher_no_material": "The material was not uploaded",
    "student_absent": "The student was absent",
    "student_missing": "The student did not attend",
    "student_no_quiz": "The student did not do the assignment",
}
ALERT_CAP = 200          # per kind on screen; the count above the table is the real number


def _day(text):
    try:
        return datetime.strptime((text or "").strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def alert_range(f, now=None):
    """The days the page covers. Each filter narrows the range; with no date filter at all it is the last 30 days."""
    now = now or S.now()
    today = now.date()
    start = end = None
    if f.get("month"):
        try:
            y, m = [int(x) for x in str(f["month"]).split("-")]
            start = datetime(y, m, 1).date()
            end = (datetime(y + (m == 12), 1 if m == 12 else m + 1, 1) - timedelta(days=1)).date()
        except (ValueError, TypeError):
            pass
    d = _day(f.get("week"))
    if d:
        start, end = d, d + timedelta(days=6)
    d = _day(f.get("day"))
    if d:
        start = end = d
    d = _day(f.get("frm"))
    if d:
        start = d if start is None else max(start, d)
    d = _day(f.get("to"))
    if d:
        end = d if end is None else min(end, d)
    if start is None:
        start = today - timedelta(days=30)
    if end is None:
        end = today
    if end > today:
        end = today
    if start > end:
        start = end
    return start, end


period_range = S.period_range


def _alerts_sql(kind, start, end, now_str):
    """One query per kind. Every row carries who, which group, which lecture, when, and what was expected."""
    base = """SELECT s.id sid, s.number, s.date, s.start_time, s.end_time, s.kind skind,
                     g.id gid, g.name gname, g.mode, l.number lnum, l.name_en lname,
                     g.teacher_id tid, t.name tname"""
    tail = """ FROM sessions s JOIN groups g ON g.id=s.group_id JOIN levels l ON l.id=g.level_id
               LEFT JOIN users t ON t.id=g.teacher_id"""
    when = "s.date BETWEEN ? AND ? AND s.status!='cancelled'"
    args = [start.isoformat(), end.isoformat()]
    if kind == "teacher_no_enter":
        return (base + tail + " WHERE " + when + """ AND s.kind='lecture'
                  AND s.started_at IS NULL
                  AND NOT EXISTS (SELECT 1 FROM attendance a WHERE a.session_id=s.id)
                  AND (s.date || ' ' || s.end_time) <= ?
                  ORDER BY s.date DESC, s.start_time DESC LIMIT 2000""", args + [now_str])
    if kind == "teacher_no_material":
        return (base + tail + " WHERE " + when + """ AND s.kind='lecture'
                  AND (s.date || ' ' || s.end_time) <= ?
                  AND NOT EXISTS (SELECT 1 FROM session_material sm WHERE sm.session_id=s.id
                     AND (COALESCE(sm.material_url,'')<>'' OR COALESCE(sm.recording_url,'')<>''))
                  AND NOT EXISTS (SELECT 1 FROM materials m WHERE m.group_id=s.group_id AND m.session_number=s.number
                     AND (COALESCE(m.filename,'')<>'' OR COALESCE(m.url,'')<>''))
                  ORDER BY s.date DESC, s.start_time DESC LIMIT 2000""", args + [now_str])
    if kind == "student_absent":
        return ("""SELECT s.id sid, s.number, s.date, s.start_time, s.end_time, s.kind skind,
                          g.id gid, g.name gname, g.mode, l.number lnum, l.name_en lname,
                          g.teacher_id tid, t.name tname, u.id stid, u.name sname, u.phone sphone, a.status astatus,
                          a.marked_at
                   """ + tail + """ JOIN attendance a ON a.session_id=s.id JOIN users u ON u.id=a.student_id
                   WHERE """ + when + """ AND a.status='absent'
                   ORDER BY s.date DESC, s.start_time DESC, u.name LIMIT 4000""", args)
    if kind == "student_missing":
        return ("""SELECT s.id sid, s.number, s.date, s.start_time, s.end_time, s.kind skind,
                          g.id gid, g.name gname, g.mode, l.number lnum, l.name_en lname,
                          g.teacher_id tid, t.name tname, u.id stid, u.name sname, u.phone sphone
                   """ + tail + """ JOIN enrollments e ON e.group_id=g.id AND e.status='active'
                   JOIN users u ON u.id=e.student_id
                   WHERE """ + when + """ AND s.kind='lecture'
                     AND (s.date || ' ' || s.end_time) <= ?
                     AND (s.started_at IS NOT NULL OR EXISTS (SELECT 1 FROM attendance a2 WHERE a2.session_id=s.id))
                     AND NOT EXISTS (SELECT 1 FROM attendance a WHERE a.session_id=s.id AND a.student_id=e.student_id)
                   ORDER BY s.date DESC, s.start_time DESC, u.name LIMIT 4000""", args + [now_str])
    # student_no_quiz
    return ("""SELECT s.id sid, s.number, s.date, s.start_time, s.end_time, s.kind skind,
                      g.id gid, g.name gname, g.mode, l.number lnum, l.name_en lname,
                      g.teacher_id tid, t.name tname, u.id stid, u.name sname, u.phone sphone,
                      (SELECT COUNT(*) FROM quiz_questions qq WHERE qq.level_id=g.level_id AND qq.session_number=s.number) qn
               """ + tail + """ JOIN enrollments e ON e.group_id=g.id AND e.status='active'
               JOIN users u ON u.id=e.student_id
               WHERE """ + when + """ AND s.kind='lecture'
                 AND (s.date || ' ' || s.end_time) <= ?
                 AND EXISTS (SELECT 1 FROM quiz_questions qq WHERE qq.level_id=g.level_id AND qq.session_number=s.number)
                 AND NOT EXISTS (SELECT 1 FROM quiz_answers qa WHERE qa.session_id=s.id AND qa.student_id=e.student_id)
               ORDER BY s.date DESC, s.start_time DESC, u.name LIMIT 4000""", args + [now_str])


def alert_feed(db, f=None, start=None, end=None, now=None):
    """Every alert in the range, by kind, with the detail behind it. The text filters run over the rows so the page
    filters as he types, and each kind keeps its real count even when the table shows only the first few."""
    f = f or {}
    now = now or S.now()
    start = start or (now.date() - timedelta(days=30))
    end = end or now.date()
    now_str = now.strftime("%Y-%m-%d %H:%M")
    steps, _repeat = _steps(db)
    needle = (f.get("q") or "").strip().lower()
    digits = "".join(ch for ch in needle if ch.isdigit())
    out = {}
    for kind in ALERT_KINDS:
        sql, args = _alerts_sql(kind, start, end, now_str)
        rows = []
        for r in q(sql, tuple(args), db=db):
            d = dict(r)
            if f.get("teacher") and d["tid"] != f["teacher"]:
                continue
            if f.get("group") and d["gid"] != f["group"]:
                continue
            if needle:
                hay = " ".join(str(d.get(k) or "") for k in ("sname", "sphone", "tname", "gname")).lower()
                phone_ok = bool(digits) and digits in "".join(ch for ch in str(d.get("sphone") or "") if ch.isdigit())
                if needle not in hay and not phone_ok:
                    continue
            if kind == "teacher_no_material":
                end_dt = _dt(d["date"], d["end_time"])
                d["overdue_h"] = round((now - end_dt).total_seconds() / 3600.0, 1) if end_dt else 0
                if d["overdue_h"] < steps[0]:
                    continue
            rows.append(d)
        out[kind] = dict(rows=rows[:ALERT_CAP], total=len(rows))
    return out


def alert_options(db, now=None):
    """The groups and the instructors that have alerts, so a filter only offers what is really there."""
    now = now or S.now()
    return (q("""SELECT id, name FROM groups WHERE status IN ('forming','active','completed') ORDER BY name""", db=db),
            q("SELECT id, name FROM users WHERE role='teacher' AND active=1 ORDER BY name", db=db))


# ---------- the escalation chain ----------
def _steps(db=None):
    hours = [float(x) for x in (get_setting("material_alert_hours", STEP_HOURS, db=db) or STEP_HOURS).split(",") if x.strip()]
    repeat = float(get_setting("material_alert_repeat_hours", STEP_REPEAT, db=db) or STEP_REPEAT)
    if not hours:
        hours = [float(x) for x in STEP_HOURS.split(",")]
    return sorted(hours), repeat


def step_for(hours, steps, repeat):
    """Which alert in the chain the session has reached. 0 means nothing is due yet."""
    if hours < steps[0]:
        return 0
    n = 0
    for i, h in enumerate(steps, start=1):
        if hours >= h:
            n = i
    if hours >= steps[-1] + repeat:
        n = len(steps) + int((hours - steps[-1]) // repeat)
    return n


def material_done(db, sid, gid, number):
    """The instructor uploaded the material: a link or a file on the session, or a file in the group's materials."""
    r = q("SELECT recording_url, material_url FROM session_material WHERE session_id=?", (sid,), one=True, db=db)
    if r and ((r["material_url"] or "").strip() or (r["recording_url"] or "").strip()):
        return True
    for m in q("SELECT url, filename FROM materials WHERE group_id=? AND session_number=?", (gid, number), db=db):
        if (m["filename"] or "").strip() or (m["url"] or "").strip():
            return True
    return False


def alert_roles(db):
    raw = get_setting("material_alert_roles", ALERT_ROLES, db=db) or ALERT_ROLES
    return [r.strip() for r in raw.split(",") if r.strip()]


def alert_recipients(db):
    roles = alert_roles(db)
    if not roles:
        return []
    marks = ",".join("?" * len(roles))
    return [r["id"] for r in q("SELECT id FROM users WHERE active=1 AND (role IN (%s) OR supervisor=1)" % marks, tuple(roles), db=db)]


def material_escalations(db, at=None):
    """Runs from the scheduler: every lecture that ended without material gets one alert per step, never twice."""
    at = at or S.now()
    started = get_setting("material_alerts_started_at", "", db=db)
    if not started:
        # the chain starts from the day it was switched on: old lectures show in the alerts panel, they are not messaged
        set_setting("material_alerts_started_at", at.strftime("%Y-%m-%d %H:%M"), db=db)
        return 0
    start_at = (_dt(started[:10], started[11:16]) or at) - timedelta(hours=24)
    steps, repeat = _steps(db)
    people = alert_recipients(db)
    sent = 0
    since = (at - timedelta(days=30)).strftime("%Y-%m-%d")
    rows = q("""SELECT s.id, s.number, s.date, s.end_time, s.group_id, g.name gname, g.teacher_id, t.name tname
                FROM sessions s JOIN groups g ON g.id=s.group_id LEFT JOIN users t ON t.id=g.teacher_id
                WHERE s.kind='lecture' AND s.status!='cancelled' AND g.status IN ('forming','active') AND s.date>=?""",
             (since,), db=db)
    for s in rows:
        end = _dt(s["date"], s["end_time"])
        if not end or end > at or end < start_at:
            continue
        hours = (at - end).total_seconds() / 3600.0
        step = step_for(hours, steps, repeat)
        if step < 1:
            continue
        if not s["teacher_id"]:
            continue  # no instructor on the group yet: there is nobody who owes this material
        if material_done(db, s["id"], s["group_id"], s["number"]):
            continue
        last = q("SELECT MAX(step) m FROM material_alerts WHERE session_id=? AND kind='material'", (s["id"],), one=True, db=db)["m"] or 0
        if step <= last:
            continue
        ex("INSERT OR IGNORE INTO material_alerts(session_id,teacher_id,group_id,step,hours,kind) VALUES(?,?,?,?,?,'material')",
           (s["id"], s["teacher_id"], s["group_id"], step, round(hours, 1)), db=db)
        for uid in people:
            if S.send_message(db, uid, "material_alert",
                              "%s (%s): the lecture on %s ended %s hours ago and the material is still not uploaded.",
                              dedupe="mat-%d-s%d" % (s["id"], step),
                              args=(s["gname"], s["tname"] or "", s["date"], int(hours)),
                              link="/supervisor/group/%d" % s["group_id"], wa=False):
                sent += 1
    return sent


# ---------- routes ----------
def register_supervisor(app, ns):
    need = ns.need
    commit = ns.commit
    flash_ = ns.flash_
    to_int = ns.to_int
    note_visible = ns.note_visible
    GUARD = ("admin", "management", "supervisor")

    def guarded(fn):
        """Login is checked by need(); this adds the supervision seat on top of it."""
        @wraps(fn)
        def wrap(*a, **kw):
            if not is_supervisor(g.user):
                abort(403)
            return fn(*a, **kw)
        return wrap

    @app.route("/supervisor")
    @need("owner", "supervisor")
    @guarded
    def supervisor_home():
        db = get_db()
        args = request.args
        tid = to_int(args.get("teacher"))
        now = S.now()
        rows = instructor_overview(db, tid or None, now)
        # the period and the search box drive both the instructor alerts and the attendance list
        p_start, p_end, p_mode = period_range(args, ALERT_DAYS, now.date())
        needle = (args.get("q") or "").strip()
        feed = alert_feed(db, {"q": needle}, p_start, p_end, now)
        no_enter = (feed.get("teacher_no_enter") or {}).get("rows", [])
        no_material = (feed.get("teacher_no_material") or {}).get("rows", [])
        # the days he ticks for the running groups: a group has to run on every one of them
        f_days = sorted({int(x) for x in args.getlist("day") if str(x).strip().isdigit() and 0 <= int(x) <= 6})
        # every group that is running, with whom, and what it looks like from the outside: the seats taken, the
        # lectures held, the next one due, and the attendance of the group so far
        running = []
        for r in q("""SELECT g.*, l.number lnum, u.name tname,
                             (SELECT COUNT(*) FROM enrollments e WHERE e.group_id=g.id AND e.status='active') used,
                             (SELECT COUNT(*) FROM sessions s WHERE s.group_id=g.id AND s.status='held') held,
                             (SELECT MIN(s.date) FROM sessions s WHERE s.group_id=g.id
                                AND s.status='scheduled' AND s.date>=?) next_date
                      FROM groups g JOIN levels l ON l.id=g.level_id LEFT JOIN users u ON u.id=g.teacher_id
                      WHERE g.status='active' %s
                      ORDER BY (u.name IS NULL), u.name, g.start_date DESC""" % ("AND g.teacher_id=?" if tid else ""),
                    ((S.today().isoformat(),) + ((tid,) if tid else ())), db=db):
            d = dict(r)
            marks = q("""SELECT SUM(CASE WHEN a.status='present' THEN 1 ELSE 0 END) p, COUNT(*) n
                         FROM attendance a JOIN sessions s ON s.id=a.session_id
                         WHERE s.group_id=? AND s.status='held'""", (r["id"],), one=True, db=db)
            d["att"] = int(round(100.0 * (marks["p"] or 0) / marks["n"])) if marks and marks["n"] else None
            d["att_n"] = marks["n"] if marks else 0
            if f_days:
                gdays = {int(x) for x in (r["days"] or "").split(",") if x.strip().isdigit()}
                if not set(f_days).issubset(gdays):
                    continue
            running.append(d)
        # who attended and who did not, student by student, over the period he picked: the same feed the alerts page reads
        absences = (feed.get("student_absent") or {}).get("rows", [])[:10]
        absent_total = (feed.get("student_absent") or {}).get("total", 0)
        missing_total = (feed.get("student_missing") or {}).get("total", 0)
        # the trial lectures and the compensation lectures, on the same page as everything else about instructors
        today_s = S.today().isoformat()
        trial_waiting = q("SELECT COUNT(*) c FROM trial_requests WHERE status='requested'", one=True, db=db)["c"]
        trials = [dict(x) for x in q("""SELECT ts.*, t.name tname,
                                               (SELECT COUNT(*) FROM trial_requests r WHERE r.session_id=ts.id AND r.status='scheduled') n
                                        FROM trial_sessions ts LEFT JOIN users t ON t.id=ts.teacher_id
                                        WHERE ts.status='scheduled' AND ts.date>=?
                                        ORDER BY ts.date, ts.start_time LIMIT 6""", (today_s,), db=db)]
        comps = [dict(x) for x in q("""SELECT p.*, s.name sname, t.name tname FROM private_sessions p
                                       JOIN users s ON s.id=p.student_id JOIN users t ON t.id=p.teacher_id
                                       WHERE p.date>=? ORDER BY p.date, p.start_time LIMIT 6""", (today_s,), db=db)]
        # the words the page reads back for the period it is showing
        if p_mode == "today":
            period_word = tr(g.lang, "Today")
        elif p_mode == "month":
            period_word = tr(g.lang, "This month")
        elif p_mode == "year":
            period_word = tr(g.lang, "This year")
        else:
            period_word = ""
        return render_template("supervisor/home.html", rows=rows, teachers=instructor_options(db), tid=tid,
                               alerts_count=len(no_enter) + len(no_material), days=DAYS,
                               running=running, no_enter=no_enter, no_material=no_material,
                               absences=absences, absent_total=absent_total, missing_total=missing_total,
                               trials=trials, trial_waiting=trial_waiting, comps=comps,
                               p_start=p_start, p_end=p_end, p_mode=p_mode, period_word=period_word,
                               needle=needle, f_days=f_days, per=(args.get("per") or ""),
                               frm=(args.get("frm") or ""), to=(args.get("to") or ""))

    @app.route("/supervisor/instructor/<int:tid>")
    @need()
    @guarded
    def supervisor_instructor(tid):
        db = get_db()
        t = q("SELECT * FROM users WHERE id=? AND role='teacher'", (tid,), one=True)
        if not t:
            abort(404)
        now = S.now()
        st = instructor_stats(db, tid, t["name"], now)
        rows = session_rows(db, "g.teacher_id=? AND s.kind='lecture'", (tid,), 40, now)
        groups = q("""SELECT g.*, l.number lnum, (SELECT COUNT(*) FROM enrollments e WHERE e.group_id=g.id AND e.status='active') seats
                      FROM groups g JOIN levels l ON l.id=g.level_id WHERE g.teacher_id=? ORDER BY g.status='completed', g.start_date DESC""", (tid,), db=db)
        ratings = q("""SELECT r.*, u.name sname FROM instructor_ratings r JOIN users u ON u.id=r.student_id
                       WHERE r.teacher_id=? ORDER BY r.created_at DESC LIMIT 30""", (tid,), db=db)
        notes = [n for n in q("""SELECT n.*, u.name sname FROM student_notes n JOIN users u ON u.id=n.student_id
                     JOIN enrollments e ON e.student_id=n.student_id JOIN groups g ON g.id=e.group_id
                     WHERE g.teacher_id=? ORDER BY n.created_at DESC LIMIT 30""", (tid,), db=db)
                 if note_visible("supervisor", n)]
        return render_template("supervisor/instructor.html", t=t, st=st, sessions=rows, groups=groups, ratings=ratings, notes=notes)

    @app.route("/supervisor/group/<int:gid>")
    @need()
    @guarded
    def supervisor_group(gid):
        db = get_db()
        gr = q("""SELECT g.*, l.number lnum, t.name tname FROM groups g JOIN levels l ON l.id=g.level_id
                  LEFT JOIN users t ON t.id=g.teacher_id WHERE g.id=?""", (gid,), one=True)
        if not gr:
            abort(404)
        now = S.now()
        sessions = session_rows(db, "g.id=?", (gid,), 30, now)
        sessions.reverse()
        students = q("""SELECT u.id, u.name FROM enrollments e JOIN users u ON u.id=e.student_id
                        WHERE e.group_id=? AND e.status IN ('active','completed') ORDER BY u.name""", (gid,), db=db)
        att = {(a["session_id"], a["student_id"]): a["status"] for a in q(
            "SELECT a.session_id, a.student_id, a.status FROM attendance a JOIN sessions s ON s.id=a.session_id WHERE s.group_id=?", (gid,), db=db)}
        quiz = {(z["session_id"], z["student_id"]): z for z in q(
            """SELECT qa.session_id, qa.student_id, SUM(qa.points) p, COUNT(*) n, MIN(qa.graded) g
               FROM quiz_answers qa JOIN sessions s ON s.id=qa.session_id WHERE s.group_id=?
               GROUP BY qa.session_id, qa.student_id""", (gid,), db=db)}
        exam = {(z["session_id"], z["student_id"]): z for z in q(
            """SELECT a.session_id, a.student_id, a.score, a.max_score, a.needs_review FROM exam_attempts a
               JOIN sessions s ON s.id=a.session_id WHERE s.group_id=?""", (gid,), db=db)}
        notes = [n for n in q("""SELECT n.*, u.name sname, au.name aname FROM student_notes n JOIN users u ON u.id=n.student_id
                     LEFT JOIN users au ON au.id=n.author_id
                     JOIN enrollments e ON e.student_id=n.student_id AND e.group_id=?
                     WHERE e.status IN ('active','completed') ORDER BY n.created_at DESC LIMIT 60""", (gid,), db=db)
                 if note_visible("supervisor", n)]
        names = {st["id"]: st["name"] for st in students}
        # quizzes and tasks, one row per session: who sent it, who did not, what the grades look like
        quiz_rows = []
        for s in sessions:
            subs = {stid: z for (sid_, stid), z in quiz.items() if sid_ == s["id"]}
            if not subs:
                continue
            graded = [z["p"] for z in subs.values() if z["g"] and z["p"] is not None]
            quiz_rows.append(dict(session=s, sent=len(subs),
                                  sent_names=[names.get(i, "?") for i in subs],
                                  missing=[st["name"] for st in students if st["id"] not in subs],
                                  graded=len(graded), avg=(round(sum(graded) / len(graded), 1) if graded else None)))
        # per student: attendance, quiz points and exam score across the group
        per_student = []
        for st in students:
            marks = [v for (sid_, stid), v in att.items() if stid == st["id"]]
            present = len([m for m in marks if m in ("present", "late")])
            pts = sum(z["p"] or 0 for (sid_, stid), z in quiz.items() if stid == st["id"])
            ex_ = [z for (sid_, stid), z in exam.items() if stid == st["id"]]
            per_student.append(dict(name=st["name"], id=st["id"], att_pct=pct(present, len(marks)), marks=len(marks),
                                    points=round(pts, 1), exam=(("%s/%s" % (ex_[-1]["score"], ex_[-1]["max_score"])) if ex_ else "—")))
        return render_template("supervisor/group.html", gr=gr, sessions=sessions, students=students, att=att,
                               quiz=quiz, exam=exam, notes=notes, quiz_rows=quiz_rows, per_student=per_student)

    LOW_ATT = 70

    @app.route("/supervisor/dashboard")
    @need("supervisor", "admin", "management")
    @guarded
    def supervisor_dash():
        """The supervisor's landing page: the running groups, today's lectures, the average attendance,
        the groups whose attendance is low and the groups carrying an open make-up. No money on this page.
        Every counter is a link that opens the list behind it, the way the money pages work. The counters always
        describe the whole page, never the open list, so no number moves under him when he clicks from one to the next."""
        db = get_db()
        today = S.today()
        groups = q("""SELECT g.id, g.name, g.status, g.capacity, g.format, g.min_students, g.start_date,
                             l.number lnum, t.name tname,
                             (SELECT COUNT(*) FROM enrollments e WHERE e.group_id=g.id AND e.status='active') n
                      FROM groups g LEFT JOIN users t ON t.id=g.teacher_id LEFT JOIN levels l ON l.id=g.level_id
                      WHERE g.status IN ('forming','active') ORDER BY g.status='forming', g.name""", db=db)
        running = len([x for x in groups if x["status"] == "active"])
        today_sessions = q("""SELECT s.id, s.number, s.start_time, s.end_time, s.kind, g.id gid, g.name gname, t.name tname
                              FROM sessions s JOIN groups g ON g.id=s.group_id LEFT JOIN users t ON t.id=g.teacher_id
                              WHERE s.date=? AND s.status!='cancelled' AND COALESCE(s.on_hold,0)=0
                                AND g.status IN ('forming','active') ORDER BY s.start_time""", (today.isoformat(),), db=db)
        tot = q("""SELECT SUM(a.status IN ('present','late')) p, COUNT(*) n FROM attendance a
                   JOIN sessions s ON s.id=a.session_id JOIN groups g ON g.id=s.group_id
                   WHERE g.status IN ('forming','active')""", one=True, db=db)
        att_avg = pct(tot["p"] or 0, tot["n"] or 0)
        per = []
        for x in groups:
            m = q("""SELECT SUM(a.status IN ('present','late')) p, COUNT(*) n, SUM(a.status='excused') e
                     FROM attendance a JOIN sessions s ON s.id=a.session_id WHERE s.group_id=?""", (x["id"],), one=True, db=db)
            mk = q("SELECT COUNT(*) c FROM makeups WHERE group_id=? AND status!='done'", (x["id"],), one=True, db=db)["c"]
            per.append(dict(x, att=S.group_attendance_pct(db, x["id"]), makeups=mk,
                            pres=m["p"] or 0, marked=m["n"] or 0, excused=m["e"] or 0))
        act = [r for r in per if r["status"] == "active"]
        form = [r for r in per if r["status"] == "forming"]
        low = [r for r in per if r["att"] is not None and r["att"] < LOW_ATT]
        need_mk = [r for r in per if r["makeups"]]
        # worst first; a group with no marked lecture yet has no rate at all, so it stays out of this table
        att_rows = sorted([r for r in per if r["marked"]], key=lambda r: (r["att"] if r["att"] is not None else 999, r["name"]))
        cards = ("running", "forming", "today", "att", "low", "makeups")
        card = request.args.get("card", "")
        if card not in cards:
            card = ""
        return render_template("supervisor/dashboard.html", running=running, forming=len(form),
                               today=today, today_sessions=today_sessions, att_avg=att_avg, low=low,
                               need_mk=need_mk, low_line=LOW_ATT, card=card, act=act, form=form,
                               att_rows=att_rows, att_tot=tot, prv=len([r for r in act if r["format"] == "private"]),
                               act_students=sum(r["n"] for r in act), form_students=sum(r["n"] for r in form),
                               first_time=(today_sessions[0]["start_time"] if today_sessions else None))

    @app.route("/supervisor/alerts", methods=["GET", "POST"])
    @need()
    @guarded
    def supervisor_alerts():
        db = get_db()
        if request.method == "POST":
            roles = [r for r in request.form.getlist("roles") if r in ROLE_CHOICES]
            set_setting("material_alert_roles", ",".join(roles), db=db)
            audit(g.user["id"], "material_alert_roles", ",".join(roles), db=db)
            commit()
            flash_(tr(g.lang, "Saved."))
            return redirect(url_for("supervisor_alerts"))
        now = S.now()
        a = request.args
        f = dict(q=(a.get("q") or "").strip(), teacher=to_int(a.get("teacher")), group=to_int(a.get("group")),
                 month=(a.get("month") or "").strip(), week=(a.get("week") or "").strip(),
                 day=(a.get("day") or "").strip(), frm=(a.get("from") or "").strip(),
                 to=(a.get("to") or "").strip(), kind=(a.get("kind") or "").strip())
        start, end = alert_range(f, now)
        feed = alert_feed(db, f, start, end, now)
        shown = {k: v for k, v in feed.items() if not f["kind"] or f["kind"] == k}
        groups_f, teachers_f = alert_options(db, now)
        chosen = alert_roles(db)
        people = q("SELECT id, name, role FROM users WHERE active=1 AND role IN ('owner','admin','management','supervisor') ORDER BY role, name", db=db)
        steps, repeat = _steps(db)
        # the weeks and the months the filters offer, counted back from today
        today = now.date()
        sat = today - timedelta(days=(today.weekday() - 5) % 7)
        weeks = [(sat - timedelta(days=7 * i)).isoformat() for i in range(13)]
        weeks = [(w, "%s – %s" % (datetime.strptime(w, "%Y-%m-%d").strftime("%d/%m"),
                                  (datetime.strptime(w, "%Y-%m-%d") + timedelta(days=6)).strftime("%d/%m")))
                 for w in weeks]
        months = []
        y, m = today.year, today.month
        for _i in range(12):
            months.append("%04d-%02d" % (y, m))
            m -= 1
            if m == 0:
                y, m = y - 1, 12
        return render_template("supervisor/alerts.html", feed=shown, titles=ALERT_TITLES, kinds=ALERT_KINDS,
                               f=f, start=start, end=end, weeks=weeks, months=months, cap=ALERT_CAP,
                               groups_f=groups_f, teachers_f=teachers_f, chosen=chosen,
                               people=people, choices=ROLE_CHOICES, steps=steps, repeat=repeat)

    @app.route("/supervisor/compare")
    @need("owner", "supervisor")
    @guarded
    def supervisor_compare():
        db = get_db()
        rows = instructor_overview(db)
        # what the students said about each of them, from the feedback they send at lectures 1, 4 and 10
        sat = {r["tid"]: round((r["s"] or 0) * 10) for r in q("""SELECT r2.teacher_id tid, AVG(a.score) s
                                                                 FROM fb_answers a JOIN fb_responses r2 ON r2.id=a.response_id
                                                                 GROUP BY r2.teacher_id""", db=db)}
        for r in rows:
            r["sat"] = sat.get(r["id"])
        rows.sort(key=lambda r: (-(r["att_pct"] or 0), -(r["quiz_pct"] or 0), r["name"]))
        return render_template("supervisor/compare.html", rows=rows)

    @app.route("/student/rating/<int:gid>", methods=["POST"])
    @need("student")
    def student_rating(gid):
        db = get_db()
        enrolled = q("SELECT 1 FROM enrollments WHERE student_id=? AND group_id=? AND status IN ('active','completed')",
                     (g.user["id"], gid), one=True, db=db)
        stars = to_int(request.form.get("stars"))
        gr = q("SELECT id, teacher_id FROM groups WHERE id=?", (gid,), one=True, db=db)
        if not enrolled or not gr or not gr["teacher_id"]:
            abort(403)
        if stars not in (1, 2, 3, 4, 5):
            flash_(tr(g.lang, "Choose a rating from 1 to 5."), "err")
            return redirect(url_for("student_course"))
        ex("""INSERT INTO instructor_ratings(student_id,teacher_id,group_id,stars,comment) VALUES(?,?,?,?,?)
              ON CONFLICT(student_id,group_id) DO UPDATE SET stars=excluded.stars, comment=excluded.comment,
              teacher_id=excluded.teacher_id, updated_at=datetime('now')""",
           (g.user["id"], gr["teacher_id"], gid, stars, (request.form.get("comment") or "").strip()[:400]), db=db)
        audit(g.user["id"], "rated_instructor", str(gid), db=db)
        commit()
        flash_(tr(g.lang, "Thanks. Your rating of the instructor is saved."))
        return redirect(url_for("student_course"))
