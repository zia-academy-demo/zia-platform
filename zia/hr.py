"""The team: who is on it, what they actually taught, how committed they were, and the month's payroll.

The pay rule is the owner's (2026-12-07): part-time is hourly and the hours are the session's own length
(a group session is 2 hours, a private one 1.5); full-time and admin carry a monthly salary. The payroll here is the
one number the finance screens post, so the same instructor is never paid two different figures.
"""
from datetime import date, datetime

from flask import abort, g, redirect, render_template, request, url_for

from . import services as S
from .audit import label as action_label
from .db import audit, ex, get_db, q

GROUP_HOURS = 2.0
PRIVATE_HOURS = 1.5
PAY_TYPES = ("hourly", "monthly")
PAY_METHODS = ("cash", "vodafone", "instapay")
EMPLOYEE_ROLES = ("teacher", "admin", "accountant", "supervisor", "ops")
JOBS = ("instructor", "admin", "sales", "callcenter")
STAFF_ROLES = ("admin", "owner", "supervisor", "ops")
OPS_ROLES = ("ops", "owner", "admin")
MONTHLY_CATEGORY = "مرتبات"
CONTRACT_EXT = {"pdf", "png", "jpg", "jpeg"}
CONTRACT_KINDS = ("hourly", "monthly")
CONTRACT_DAYS_WARNING = 60
VACATION_KINDS = ("vacation", "sick", "unpaid")
ADJUSTMENT_KINDS = ("penalty", "bonus")
APPLICANT_STAGES = ("new", "interview", "trial", "hired", "rejected")
DOC_KINDS = ("id", "degree", "training", "permit", "other")
DOC_EXT = {"pdf", "png", "jpg", "jpeg"}
HR_TEAM_ROLES = ("teacher", "admin", "supervisor", "ops")
# what a person earns is the owner's, management's and the supervisor's business, and nobody else's
MONEY_ROLES = ("owner", "supervisor")
# a lecture before the day he took the group over is not his work: every payroll figure reads through these two
TAUGHT_SESSION = " AND (COALESCE(g.teacher_from,'')='' OR s.date>=g.teacher_from)"
TAUGHT_CANCEL = " AND (COALESCE(g.teacher_from,'')='' OR c.from_date>=g.teacher_from)"


def days_left(ends_on):
    """Days until a contract ends. None when there is no end date, negative when it already passed."""
    if not (ends_on or "").strip():
        return None
    try:
        end = datetime.strptime(ends_on[:10], "%Y-%m-%d").date()
    except ValueError:
        return None
    return (end - S.today()).days


def active_contract(db, uid):
    """The contract in force: the one that has not ended, latest start first."""
    return q("""SELECT * FROM hr_contracts WHERE user_id=? AND status='active'
                ORDER BY starts_on DESC, id DESC LIMIT 1""", (uid,), one=True, db=db)


def contract_history(db, uid):
    return q("SELECT * FROM hr_contracts WHERE user_id=? ORDER BY status, starts_on DESC, id DESC", (uid,), db=db)


def contracts_ending(db, days=CONTRACT_DAYS_WARNING):
    """Contracts that end inside the warning window, soonest first. A contract with no end date never appears."""
    out = []
    for c in q("""SELECT c.*, u.name, u.role FROM hr_contracts c JOIN users u ON u.id=c.user_id
                  WHERE c.status='active' AND COALESCE(c.ends_on,'')!='' ORDER BY c.ends_on""", db=db):
        left = days_left(c["ends_on"])
        if left is not None and 0 <= left <= days:
            out.append(dict(c, days_left=left))
    return out


def today_str():
    return S.today().isoformat()


def attendance_on(db, day):
    """Everyone on the team with their attendance row for that day, if there is one."""
    rows = q("""SELECT u.id, u.name, u.role, u.job, a.check_in, a.check_out, a.source, a.note, a.recorded_by
                FROM users u LEFT JOIN hr_attendance a ON a.user_id=u.id AND a.day=?
                WHERE u.active=1 AND u.role IN ('teacher','admin','management','supervisor','ops')
                ORDER BY (a.check_in IS NULL), u.name""", (day,), db=db)
    return [dict(r) for r in rows]


def attendance_of(db, uid, day):
    return q("SELECT * FROM hr_attendance WHERE user_id=? AND day=?", (uid, day), one=True, db=db)


def attendance_month(db, uid, month):
    rows = q("""SELECT * FROM hr_attendance WHERE user_id=? AND substr(day,1,7)=? ORDER BY day""", (uid, month), db=db)
    present = len([r for r in rows if r["check_in"]])
    return dict(days=rows, present=present)


def vacations_of(db, uid):
    return q("""SELECT * FROM hr_vacations WHERE user_id=? ORDER BY (status='pending') DESC, starts_on DESC""", (uid,), db=db)


def vacations_pending(db):
    return q("""SELECT v.*, u.name FROM hr_vacations v JOIN users u ON u.id=v.user_id
                WHERE v.status='pending' ORDER BY v.starts_on""", db=db)


def on_vacation_today(db, day=None):
    day = day or today_str()
    return q("""SELECT v.*, u.name FROM hr_vacations v JOIN users u ON u.id=v.user_id
                WHERE v.status='approved' AND v.starts_on<=? AND v.ends_on>=? ORDER BY u.name""", (day, day), db=db)


def adjustments_of(db, uid, month=None):
    if month:
        return q("""SELECT * FROM hr_adjustments WHERE user_id=? AND month=? ORDER BY (status='proposed') DESC, id DESC""",
                 (uid, month), db=db)
    return q("""SELECT * FROM hr_adjustments WHERE user_id=? ORDER BY (status='proposed') DESC, id DESC LIMIT 60""",
             (uid,), db=db)


def adjustments_month(db, uid, month):
    """What the approved penalties and bonuses add up to for one person in one month. A proposal counts for nothing
    until the owner approves it, which is the whole point of the record."""
    rows = q("""SELECT kind, COALESCE(SUM(amount),0) s FROM hr_adjustments
                WHERE user_id=? AND month=? AND status='approved' GROUP BY kind""", (uid, month), db=db)
    got = {r["kind"]: r["s"] for r in rows}
    return dict(bonus=got.get("bonus", 0), penalty=got.get("penalty", 0),
                net=got.get("bonus", 0) - got.get("penalty", 0))


def adjustments_pending(db):
    return q("""SELECT a.*, u.name FROM hr_adjustments a JOIN users u ON u.id=a.user_id
                WHERE a.status='proposed' ORDER BY a.id""", db=db)


def discount_cap(db):
    """The share of a month's due that penalties may not pass. The owner sets it, and twenty percent is the default."""
    row = q("SELECT value FROM settings WHERE key='discount_cap_pct'", one=True, db=db)
    try:
        return max(0, min(100, int(row["value"]))) if row else 20
    except (TypeError, ValueError):
        return 20


def cap_room(db, uid, month, kind="penalty"):
    """How much more may still be deducted this month, and the ceiling itself, so the office sees the number."""
    u = q("SELECT * FROM users WHERE id=?", (uid,), one=True, db=db)
    if not u:
        return 0, 0
    st = stats(db, uid, month)
    due = pay(u, st, rate_at(db, uid, month + "-01"))["amount"]
    ceiling = int(round(due * discount_cap(db) / 100.0))
    used = q("""SELECT COALESCE(SUM(amount),0) s FROM hr_adjustments
                WHERE user_id=? AND month=? AND kind='penalty' AND status IN ('approved','proposed')""",
             (uid, month), one=True, db=db)["s"]
    return max(0, ceiling - int(used or 0)), ceiling


def ack_of(db, uid, month):
    return q("SELECT * FROM payroll_acks WHERE user_id=? AND month=?", (uid, month), one=True, db=db)


def rates_of(db, uid):
    """Every rate period on one file, oldest first. A rate written for a level sits above the one written for all."""
    return q("""SELECT * FROM pay_rates WHERE user_id=?
                ORDER BY COALESCE(starts_on,''), (level_number IS NULL), id""", (uid,), db=db)


def rate_at(db, uid, day=None, level=None):
    """The rate in force on a day. A period written for that level wins over the one written for all levels."""
    day = (day or S.today().isoformat())[:10]
    rows = q("""SELECT * FROM pay_rates WHERE user_id=? AND COALESCE(starts_on,'')<=?
                AND (COALESCE(ends_on,'')='' OR ends_on>=?) ORDER BY (level_number IS NULL), id DESC""",
             (uid, day, day), db=db)
    if level is not None:
        for r in rows:
            if r["level_number"] is not None and int(r["level_number"]) == int(level):
                return r
    for r in rows:
        if r["level_number"] is None:
            return r
    return rows[0] if rows else None


def rate_now(db, uid):
    return rate_at(db, uid)


def close_rate(db, uid, start, level=None):
    """Close the period the new one replaces, the day before it starts, so no two periods ever overlap."""
    from datetime import date, timedelta
    try:
        before = (date.fromisoformat(start[:10]) - timedelta(days=1)).isoformat()
    except ValueError:
        before = start
    ex("""UPDATE pay_rates SET ends_on=? WHERE user_id=? AND COALESCE(ends_on,'')=''
          AND ((? IS NULL AND level_number IS NULL) OR level_number=?)""", (before, uid, level, level), db=db)


def load_rows(db, month):
    """How the teaching is spread: groups, students and hours per teacher, with the ceiling he wrote on the file.
    One grouped query for the groups and the students, so the screen does not ask per person."""
    gcount = {r["teacher_id"]: r for r in q("""SELECT g.teacher_id, COUNT(*) groups,
                                                (SELECT COUNT(DISTINCT e.student_id) FROM enrollments e
                                                 WHERE e.group_id=g.id AND e.status='active') students
                                          FROM groups g WHERE g.status IN ('forming','active') AND g.teacher_id IS NOT NULL
                                          GROUP BY g.teacher_id""", db=db)}
    out = []
    for r in staff_rows(db, month):
        if r["role"] != "teacher":
            continue
        g = dict(gcount.get(r["id"]) or {})
        ceiling = 0
        try:
            ceiling = int(str(r.get("upto") or "").strip() or 0)
        except ValueError:
            ceiling = 0
        out.append(dict(r, groups=g.get("groups", 0), students=g.get("students", 0), ceiling=ceiling))
    out.sort(key=lambda x: (-x["groups"], -x["st"]["hours"], x["name"]))
    return out


def documents_of(db, uid):
    return q("SELECT * FROM hr_documents WHERE user_id=? ORDER BY COALESCE(expires_on,'9999')", (uid,), db=db)


def documents_expiring(db, days=CONTRACT_DAYS_WARNING):
    out = []
    for d in q("""SELECT d.*, u.name FROM hr_documents d JOIN users u ON u.id=d.user_id
                  WHERE COALESCE(d.expires_on,'')!='' ORDER BY d.expires_on""", db=db):
        left = days_left(d["expires_on"])
        if left is not None and left <= days:
            out.append(dict(d, days_left=left))
    return out


def applicants(db, stage=None):
    if stage:
        return q("SELECT * FROM hr_applicants WHERE stage=? ORDER BY id DESC", (stage,), db=db)
    return q("""SELECT * FROM hr_applicants ORDER BY (stage IN ('hired','rejected')), id DESC LIMIT 200""", db=db)


def _days_between(a, b):
    try:
        return (datetime.strptime(b[:10], "%Y-%m-%d").date() - datetime.strptime(a[:10], "%Y-%m-%d").date()).days + 1
    except (ValueError, TypeError):
        return 0


def this_month():
    return S.today().strftime("%Y-%m")


def hours_between(a, b):
    """The session's own length. Falls back to the standard length when the times are missing or odd."""
    try:
        s = datetime.strptime((a or "")[:5], "%H:%M")
        e = datetime.strptime((b or "")[:5], "%H:%M")
        h = (e - s).total_seconds() / 3600.0
        return round(h, 2) if 0 < h <= 8 else None
    except (ValueError, TypeError):
        return None


def minutes_late(session):
    """How many minutes after the session's own start time the instructor opened it."""
    st = session["started_at"]
    if not st:
        return 0
    try:
        hh, mm = [int(x) for x in session["start_time"][:5].split(":")]
        got = datetime.strptime(st[:16], "%Y-%m-%d %H:%M")
        return max(0, (got.hour * 60 + got.minute) - (hh * 60 + mm))
    except (ValueError, TypeError):
        return 0


def _stats_of(sess, priv, materials, tasks, postponements, cancellations, entered, ev):
    """The figures for one person, from data already fetched. One place computes them, whether it is one person or
    the whole team."""
    held = [s for s in sess if s["status"] == "held"]
    group_hours = sum((hours_between(s["start_time"], s["end_time"]) or GROUP_HOURS) for s in held)
    late = 0
    late_minutes = 0
    for s in held:
        m = minutes_late(s)
        if m > 10:
            late += 1
            late_minutes += m
    priv = [p for p in priv if (p["status"] or "scheduled") != "cancelled"]
    private_hours = sum((hours_between(p["start_time"], p["end_time"]) or PRIVATE_HOURS) for p in priv)
    manual = int(ev["score"]) if ev else 0
    penalty = 5 * postponements + 8 * cancellations + min(15, late)
    if held and (tasks / max(1, len(held))) < 0.7:
        penalty += 10
    commitment = max(0, 100 - penalty)
    return dict(sessions=len(held), private=len(priv), group_hours=round(group_hours, 2),
                private_hours=round(private_hours, 2), hours=round(group_hours + private_hours, 2),
                late=late, late_minutes=late_minutes, materials=materials, tasks=tasks,
                postponements=postponements, cancellations=cancellations, attendance_entered=entered,
                manual=manual, commitment=commitment, total=commitment + manual,
                eval_note=(ev["note"] if ev else ""))


def stats(db, uid, month):
    # his work starts the day he took the group over: the lectures before that were not his
    sess = q("""SELECT s.* FROM sessions s JOIN groups g ON g.id=s.group_id
                WHERE COALESCE(s.taught_by, g.teacher_id)=? AND substr(s.date,1,7)=?""" + TAUGHT_SESSION + """ ORDER BY s.date""",
             (uid, month), db=db)
    priv = q("SELECT * FROM private_sessions WHERE teacher_id=? AND substr(date,1,7)=?", (uid, month), db=db)
    materials = q("SELECT COUNT(*) c FROM materials WHERE uploaded_by=? AND substr(created_at,1,7)=?", (uid, month), one=True, db=db)["c"]
    tasks = q("""SELECT COUNT(*) c FROM session_material sm JOIN sessions s ON s.id=sm.session_id
                 JOIN groups g ON g.id=s.group_id WHERE s.taught_by=? AND sm.task_released=1
                 AND substr(s.date,1,7)=?""" + TAUGHT_SESSION, (uid, month), one=True, db=db)["c"]
    postponements = q("""SELECT COUNT(*) c FROM session_cancellations c JOIN groups g ON g.id=c.group_id
                         WHERE g.teacher_id=? AND c.scope='group' AND c.undone=0
                         AND substr(c.from_date,1,7)=?""" + TAUGHT_CANCEL, (uid, month), one=True, db=db)["c"]
    cancellations = q("""SELECT COUNT(*) c FROM sessions s JOIN groups g ON g.id=s.group_id
                         WHERE s.taught_by=? AND s.status='cancelled' AND substr(s.date,1,7)=?"""
                      + TAUGHT_SESSION, (uid, month), one=True, db=db)["c"]
    entered = q("""SELECT COUNT(*) c FROM attendance a JOIN sessions s ON s.id=a.session_id
                   WHERE a.marked_by=? AND substr(s.date,1,7)=?""", (uid, month), one=True, db=db)["c"]
    ev = q("SELECT * FROM hr_evaluations WHERE user_id=? AND month=?", (uid, month), one=True, db=db)
    return _stats_of(sess, priv, materials, tasks, postponements, cancellations, entered, ev)


def stats_range(db, uid, a, b):
    """The same figures as stats(), read over any two dates instead of one calendar month: the team page's period
    control has to move every column, not only the admin ones. The evaluation is not here: it stays monthly."""
    sess = q("""SELECT s.* FROM sessions s JOIN groups g ON g.id=s.group_id
                WHERE COALESCE(s.taught_by, g.teacher_id)=? AND s.date>=? AND s.date<=?""" + TAUGHT_SESSION + """ ORDER BY s.date""",
             (uid, a, b), db=db)
    priv = q("SELECT * FROM private_sessions WHERE teacher_id=? AND date>=? AND date<=?", (uid, a, b), db=db)
    materials = q("SELECT COUNT(*) c FROM materials WHERE uploaded_by=? AND substr(created_at,1,10)>=? AND substr(created_at,1,10)<=?",
                  (uid, a, b), one=True, db=db)["c"]
    tasks = q("""SELECT COUNT(*) c FROM session_material sm JOIN sessions s ON s.id=sm.session_id
                 JOIN groups g ON g.id=s.group_id WHERE s.taught_by=? AND sm.task_released=1
                 AND s.date>=? AND s.date<=?""" + TAUGHT_SESSION, (uid, a, b), one=True, db=db)["c"]
    postponements = q("""SELECT COUNT(*) c FROM session_cancellations c JOIN groups g ON g.id=c.group_id
                         WHERE g.teacher_id=? AND c.scope='group' AND c.undone=0
                         AND c.from_date>=? AND c.from_date<=?""" + TAUGHT_CANCEL, (uid, a, b), one=True, db=db)["c"]
    cancellations = q("""SELECT COUNT(*) c FROM sessions s JOIN groups g ON g.id=s.group_id
                         WHERE s.taught_by=? AND s.status='cancelled' AND s.date>=? AND s.date<=?""" + TAUGHT_SESSION,
                      (uid, a, b), one=True, db=db)["c"]
    entered = q("""SELECT COUNT(*) c FROM attendance a JOIN sessions s ON s.id=a.session_id
                   WHERE a.marked_by=? AND s.date>=? AND s.date<=?""", (uid, a, b), one=True, db=db)["c"]
    return _stats_of(sess, priv, materials, tasks, postponements, cancellations, entered, None)


def stats_map(db, uids, month):
    """stats() for a whole team in eight queries instead of seven per person: the payroll screen was 87 queries."""
    uids = sorted({int(u) for u in uids if u})
    if not uids:
        return {}
    marks = ",".join("?" * len(uids))
    a = tuple(uids) + (month,)
    sess_by, priv_by = {}, {}
    for r in q("""SELECT s.*, COALESCE(s.taught_by, g.teacher_id) tid FROM sessions s JOIN groups g ON g.id=s.group_id
                  WHERE COALESCE(s.taught_by, g.teacher_id) IN (%s) AND substr(s.date,1,7)=?""" % marks + TAUGHT_SESSION
                + """ ORDER BY s.date""", a, db=db):
        sess_by.setdefault(r["tid"], []).append(r)
    for r in q("SELECT * FROM private_sessions WHERE teacher_id IN (%s) AND substr(date,1,7)=?" % marks, a, db=db):
        priv_by.setdefault(r["teacher_id"], []).append(r)
    def counts(sql):
        return {r["u"]: r["c"] for r in q(sql % marks, a, db=db)}
    materials = counts("SELECT uploaded_by u, COUNT(*) c FROM materials WHERE uploaded_by IN (%s) AND substr(created_at,1,7)=? GROUP BY uploaded_by")
    tasks = counts("""SELECT COALESCE(s.taught_by, g.teacher_id) u, COUNT(*) c FROM session_material sm JOIN sessions s ON s.id=sm.session_id
                      JOIN groups g ON g.id=s.group_id WHERE COALESCE(s.taught_by, g.teacher_id) IN (%s) AND sm.task_released=1
                      AND substr(s.date,1,7)=?""" + TAUGHT_SESSION + """ GROUP BY s.taught_by""")
    postponements = counts("""SELECT g.teacher_id u, COUNT(*) c FROM session_cancellations c JOIN groups g ON g.id=c.group_id
                              WHERE g.teacher_id IN (%s) AND c.scope='group' AND c.undone=0
                              AND substr(c.from_date,1,7)=?""" + TAUGHT_CANCEL + """ GROUP BY g.teacher_id""")
    cancellations = counts("""SELECT COALESCE(s.taught_by, g.teacher_id) u, COUNT(*) c FROM sessions s JOIN groups g ON g.id=s.group_id
                              WHERE COALESCE(s.taught_by, g.teacher_id) IN (%s) AND s.status='cancelled' AND substr(s.date,1,7)=?"""
                           + TAUGHT_SESSION + """ GROUP BY s.taught_by""")
    entered = counts("""SELECT a.marked_by u, COUNT(*) c FROM attendance a JOIN sessions s ON s.id=a.session_id
                        WHERE a.marked_by IN (%s) AND substr(s.date,1,7)=? GROUP BY a.marked_by""")
    evs = {r["user_id"]: r for r in q("SELECT * FROM hr_evaluations WHERE user_id IN (%s) AND month=?" % marks, a, db=db)}
    return {uid: _stats_of(sess_by.get(uid, []), priv_by.get(uid, []), materials.get(uid, 0), tasks.get(uid, 0),
                           postponements.get(uid, 0), cancellations.get(uid, 0), entered.get(uid, 0), evs.get(uid))
            for uid in uids}


def pay(u, st, rate=None):
    """Hourly for part-time (the hours they actually taught), a monthly salary for full-time and admin.

    The figure comes from the rate period in force, so a raise dated in March never rewrites February.
    """
    kind = (rate["kind"] if rate is not None else (u["pay_type"] or ""))
    amount = int((rate["amount"] if rate is not None else u["rate"]) or 0)
    if kind == "monthly":
        return {"kind": "monthly", "hours": 0.0, "sessions": 0, "amount": amount, "rate": amount}
    return {"kind": "hourly", "hours": st["hours"], "sessions": st["sessions"] + st["private"],
            "amount": int(round(st["hours"] * amount)), "rate": amount}


def today_activity(db, uid, day):
    """What the platform actually knows about someone's day: payments they recorded, follow-ups they touched and
    everything else they did. Registrations have no "created by" column yet, so they are not counted here."""
    pays = q("SELECT COUNT(*) c, COALESCE(SUM(amount),0) s FROM payments WHERE recorded_by=? AND substr(paid_at,1,10)=?",
             (uid, day), one=True, db=db)
    fups = q("SELECT COUNT(*) c FROM followup_log WHERE user_id=? AND substr(at,1,10)=?", (uid, day), one=True, db=db)["c"]
    regs = q("SELECT COUNT(*) c FROM enrollments WHERE created_by=? AND substr(created_at,1,10)=?", (uid, day), one=True, db=db)["c"]
    acts = q("SELECT COUNT(*) c FROM audit WHERE user_id=? AND substr(at,1,10)=?", (uid, day), one=True, db=db)["c"]
    last = q("SELECT action, at FROM audit WHERE user_id=? ORDER BY id DESC LIMIT 1", (uid,), one=True, db=db)
    return {"payments": pays["c"], "collected": pays["s"], "followups": fups, "registrations": regs, "actions": acts,
            "last_action": (action_label(last["action"]) if last else ""), "last_at": (last["at"] if last else "")}


def activity_in(db, uid, a, b):
    """What one account did inside a period: the actions it took, the money it recorded, the follow-ups it touched."""
    pays = q("""SELECT COUNT(*) c, COALESCE(SUM(amount),0) s FROM payments
                WHERE recorded_by=? AND substr(paid_at,1,10) BETWEEN ? AND ?""", (uid, a, b), one=True, db=db)
    fups = q("SELECT COUNT(*) c FROM followup_log WHERE user_id=? AND substr(at,1,10) BETWEEN ? AND ?",
             (uid, a, b), one=True, db=db)["c"]
    regs = q("SELECT COUNT(*) c FROM enrollments WHERE created_by=? AND substr(created_at,1,10) BETWEEN ? AND ?",
             (uid, a, b), one=True, db=db)["c"]
    acts = q("SELECT COUNT(*) c FROM audit WHERE user_id=? AND substr(at,1,10) BETWEEN ? AND ?",
             (uid, a, b), one=True, db=db)["c"]
    last = q("SELECT action, at FROM audit WHERE user_id=? ORDER BY id DESC LIMIT 1", (uid,), one=True, db=db)
    return {"actions": acts, "payments": pays["c"], "collected": pays["s"], "followups": fups,
            "registrations": regs,
            "last_action": (action_label(last["action"]) if last else ""),
            "last_at": (last["at"] if last else "")}


def actions_in(db, uid, a, b):
    """The breakdown of what one account did in the period, biggest first."""
    return [(action_label(r["action"]), r["n"]) for r in db.execute(
        """SELECT action, COUNT(*) n FROM audit WHERE user_id=? AND substr(at,1,10) BETWEEN ? AND ?
           GROUP BY action ORDER BY n DESC LIMIT 6""", (uid, a, b)).fetchall()]


def board_people(db, scope, a, b, month):
    """The people on the operations board. scope = all (the owner sees everyone), instructors (the supervisor's own
    team), or ops (the admins, sales and the call center the operations manager heads)."""
    if scope == "instructors":
        users = q("SELECT * FROM users WHERE role='teacher' AND active=1 ORDER BY name", db=db)
    elif scope == "all":
        users = q("""SELECT * FROM users WHERE role NOT IN ('student','parent') AND (active=1 OR role='owner')
                     ORDER BY role, name""", db=db)
    else:
        users = q("""SELECT * FROM users WHERE active=1 AND (role IN ('admin','ops')
                     OR job IN ('admin','sales','callcenter')) ORDER BY name""", db=db)
    out, seen = [], set()
    for u in users:
        if u["id"] in seen:
            continue
        seen.add(u["id"])
        ev = q("SELECT score, note FROM hr_evaluations WHERE user_id=? AND month=?", (u["id"], month), one=True, db=db)
        out.append(dict(u, act=activity_in(db, u["id"], a, b), did=actions_in(db, u["id"], a, b),
                        ev={"manual": (ev["score"] if ev else 0), "note": (ev["note"] if ev else "")}))
    return out


def ops_team(db, month):
    """The people who report to the operation manager: the admins, sales and the call center."""
    rows = []
    for u in q("""SELECT * FROM users WHERE active=1 AND role IN ('admin','ops') OR (active=1 AND job IN ('admin','sales','callcenter'))
                  ORDER BY name""", db=db):
        st = stats(db, u["id"], month)
        rows.append(dict(u, st=st, act=today_activity(db, u["id"], S.today().isoformat())))
    seen, out = set(), []
    for r in rows:
        if r["id"] not in seen:
            seen.add(r["id"])
            out.append(r)
    return out


def staff_rows(db, month=None):
    month = month or this_month()
    users = q("""SELECT * FROM users WHERE active=1 AND role IN ('teacher','admin','management','owner','supervisor')
                 ORDER BY role, name""", db=db)
    sm = stats_map(db, [u["id"] for u in users], month)
    out = []
    for u in users:
        st = sm.get(u["id"]) or _stats_of([], [], 0, 0, 0, 0, 0, None)
        out.append(dict(u, st=st, pay=pay(u, st, rate_now(db, u["id"]))))
    return out


def register_hr(app, ns):
    need = ns.need
    commit = ns.commit
    flash_ = ns.flash_
    to_int = ns.to_int
    clean = ns.clean
    tr = ns.tr

    ns_save_upload = getattr(ns, "save_upload", None)

    def guard(fn):
        from functools import wraps

        @wraps(fn)
        def wrap(*a, **kw):
            if not g.user or g.user["role"] not in STAFF_ROLES:
                abort(403)
            return fn(*a, **kw)
        return wrap

    def can_hr():
        """The owner and the HR seat: the two who write a person's file and the rate on it."""
        return bool(g.user) and (g.user["role"] in ("owner",) or int(g.user["hr_seat"] or 0) == 1)

    def month_arg():
        m = request.args.get("month", "")
        return m if len(m) == 7 and m[4] == "-" else this_month()

    @app.route("/hr")
    @need()
    @guard
    def hr_home():
        db = get_db()
        month = month_arg()
        rows = staff_rows(db, month)
        teachers = [r for r in rows if r["role"] == "teacher"]
        total = sum(r["pay"]["amount"] for r in rows)
        best = max(teachers, key=lambda r: r["st"]["total"], default=None)
        card = (request.args.get("card") or "").strip()
        if card not in ("team", "teachers", "payroll", "best"):
            card = ""
        shown = rows
        if card == "teachers":
            shown = teachers
        elif card == "payroll":
            shown = sorted(rows, key=lambda r: -r["pay"]["amount"])
        elif card == "best":
            shown = [best] if best else []
        return render_template("hr/home.html", rows=shown, month=month, total=total, best=best,
                               teachers=len(teachers), team=len(rows), can_add=can_hr(), card=card)

    @app.route("/hr/person/<int:uid>", methods=["GET", "POST"])
    @need()
    @guard
    def hr_person(uid):
        db = get_db()
        u = q("SELECT * FROM users WHERE id=?", (uid,), one=True, db=db)
        if not u:
            abort(404)
        month = month_arg()
        f = request.form
        if request.method == "POST":
            a = f.get("action")
            try:
                if a == "evaluate":
                    if g.user["role"] not in ("supervisor", "admin", "management", "owner"):
                        abort(403)
                    score = max(0, min(20, to_int(f.get("score"), 0)))
                    ex("""INSERT INTO hr_evaluations(user_id,month,score,note,by_user) VALUES(?,?,?,?,?)
                          ON CONFLICT(user_id,month) DO UPDATE SET score=excluded.score, note=excluded.note, by_user=excluded.by_user""",
                       (uid, month, score, clean(f.get("note"), 400), g.user["id"]), db=db)
                    audit(g.user["id"], "hr_evaluation", "%s %s %s" % (uid, month, score), db=db)
                    flash_(tr(g.lang, "The evaluation is saved."))
                elif a == "contract":
                    if g.user["role"] not in ("owner", "admin", "ops", "management"):
                        abort(403)
                    kind = f.get("kind") if f.get("kind") in CONTRACT_KINDS else ""
                    starts = clean(f.get("starts_on"), 10)
                    ends = clean(f.get("ends_on"), 10)
                    if not kind:
                        raise ValueError("Choose the contract kind.")
                    if not starts:
                        raise ValueError("The contract needs a start date.")
                    if ends and ends < starts:
                        raise ValueError("The end date is before the start date.")
                    # one contract in force at a time: the new one closes the old one on its own start date
                    for old_c in q("SELECT id FROM hr_contracts WHERE user_id=? AND status='active'", (uid,), db=db):
                        ex("UPDATE hr_contracts SET status='ended', ended_on=? WHERE id=?",
                           (starts, old_c["id"]), db=db)
                    doc = ns_save_upload(request.files.get("file"), CONTRACT_EXT, "c", max_mb=5)
                    ex("""INSERT INTO hr_contracts(user_id,kind,job,starts_on,ends_on,note,file,file_name,created_by)
                          VALUES(?,?,?,?,?,?,?,?,?)""",
                       (uid, kind, f.get("job") if f.get("job") in JOBS else "", starts, ends,
                        clean(f.get("note"), 300), doc,
                        clean(getattr(request.files.get("file"), "filename", ""), 120) if doc else "",
                        g.user["id"]), db=db)
                    audit(g.user["id"], "hr_contract", "%s %s %s..%s" % (uid, kind, starts, ends), db=db)
                    flash_(tr(g.lang, "The contract is saved."))
                elif a == "contract_end":
                    if g.user["role"] not in ("owner", "admin", "ops", "management"):
                        abort(403)
                    ex("UPDATE hr_contracts SET status='ended', ended_on=? WHERE id=? AND user_id=?",
                       (S.today().isoformat(), to_int(f.get("cid")), uid), db=db)
                    audit(g.user["id"], "hr_contract_end", "%s %s" % (uid, f.get("cid")), db=db)
                    flash_(tr(g.lang, "The contract is ended."))
                elif a == "pay":
                    if not can_hr():
                        abort(403)
                    ex("""UPDATE users SET job=?, start_date=?, upto=?, dob=?, days_per_week=?, hours_per_day=?,
                          pay_note=? WHERE id=?""",
                       (f.get("job") if f.get("job") in JOBS else "", clean(f.get("start_date"), 10),
                        clean(f.get("upto"), 20), clean(f.get("dob"), 10),
                        max(0, min(7, to_int(f.get("days_per_week"), 0))),
                        max(0.0, min(24.0, float(f.get("hours_per_day") or 0))),
                        clean(f.get("pay_note"), 200), uid), db=db)
                    audit(g.user["id"], "hr_pay_set", str(uid), db=db)
                    flash_(tr(g.lang, "Saved."))
                elif a == "seat":
                    if g.user["role"] != "owner":
                        abort(403)
                    ex("UPDATE users SET hr_seat=? WHERE id=?", (1 if f.get("hr_seat") else 0, uid), db=db)
                    audit(g.user["id"], "hr_seat", "%s %s" % (uid, 1 if f.get("hr_seat") else 0), db=db)
                    flash_(tr(g.lang, "Saved."))
                elif a in ("account_off", "account_on"):
                    if not can_hr():
                        abort(403)
                    if uid == g.user["id"]:
                        raise ValueError("You cannot deactivate yourself.")
                    ex("UPDATE users SET active=? WHERE id=?", (0 if a == "account_off" else 1, uid), db=db)
                    audit(g.user["id"], "hr_account_" + a, str(uid), db=db)
                    flash_(tr(g.lang, "Saved."))
                elif a == "account_delete":
                    if not can_hr():
                        abort(403)
                    if uid == g.user["id"]:
                        raise ValueError("You cannot delete your own account.")
                    if u["role"] == "owner":
                        raise ValueError("The owner's account is not deleted.")
                    runs = [r["name"] for r in q("""SELECT name FROM groups WHERE teacher_id=?
                                                   AND status IN ('forming','active') ORDER BY name""", (uid,), db=db)]
                    if runs:
                        raise ValueError(tr(g.lang, "He still runs these groups. Hand them to another instructor first:")
                                         + " " + "، ".join(runs))
                    from werkzeug.security import generate_password_hash as _gh
                    import secrets as _secrets
                    ex("""UPDATE users SET deleted_at=datetime('now'), active=0, password_hash=?, totp_secret='',
                          totp_enabled=0, totp_recovery='', session_epoch=COALESCE(session_epoch,0)+1 WHERE id=?""",
                       (_gh(_secrets.token_urlsafe(24)), uid), db=db)
                    audit(g.user["id"], "hr_account_delete", str(uid), db=db)
                    flash_(tr(g.lang, "The account is deleted. His records stay in the reports."))
                elif a == "account_reset":
                    if not can_hr():
                        abort(403)
                    from werkzeug.security import generate_password_hash as _gh
                    pw = ns.new_password()
                    ex("UPDATE users SET password_hash=?, must_change_password=1 WHERE id=?", (_gh(pw), uid), db=db)
                    audit(g.user["id"], "hr_account_reset", str(uid), db=db)
                    flash_("%s %s" % (tr(g.lang, "New temporary password (shown once):"), pw), "ok")
                elif a == "profile":
                    if not can_hr():
                        abort(403)
                    ex("""UPDATE users SET national_id=?, address=?, emergency_name=?, emergency_phone=?,
                          pay_method=?, pay_number=?, voda_cash=?, instapay=? WHERE id=?""",
                       (clean(f.get("national_id"), 20), clean(f.get("address"), 200),
                        clean(f.get("emergency_name"), 80), clean(f.get("emergency_phone"), 20),
                        f.get("pay_method") if f.get("pay_method") in PAY_METHODS else "",
                        clean(f.get("pay_number"), 20), clean(f.get("voda_cash"), 20), clean(f.get("instapay"), 20),
                        uid), db=db)
                    audit(g.user["id"], "hr_profile_set", str(uid), db=db)
                    flash_(tr(g.lang, "Saved."))
                elif a == "rate":
                    if not can_hr():
                        abort(403)
                    kind = f.get("kind") if f.get("kind") in PAY_TYPES else "hourly"
                    amount = max(0, to_int(f.get("amount"), 0))
                    lvl = to_int(f.get("level_number")) or None
                    start = clean(f.get("starts_on"), 10) or S.today().isoformat()
                    if amount <= 0:
                        raise ValueError("Write the amount.")
                    close_rate(db, uid, start, lvl)
                    ex("""INSERT INTO pay_rates(user_id,kind,amount,level_number,starts_on,note,created_by)
                          VALUES(?,?,?,?,?,?,?)""",
                       (uid, kind, amount, lvl, start, clean(f.get("note"), 200), g.user["id"]), db=db)
                    # the newest period is what the older screens read, so nothing shows a stale figure
                    ex("UPDATE users SET pay_type=?, rate=? WHERE id=?", (kind, amount, uid), db=db)
                    audit(g.user["id"], "hr_rate_set", "%s %s %s %s" % (uid, kind, amount, start), db=db)
                    flash_(tr(g.lang, "The rate is saved."))
                commit()
            except ValueError as e:
                db.rollback()
                flash_(tr(g.lang, str(e)), "err")
            return redirect(url_for("hr_person", uid=uid, month=month))
        st = stats(db, uid, month)
        groups = q("""SELECT g.*, l.number lnum FROM groups g JOIN levels l ON l.id=g.level_id
                      WHERE g.teacher_id=? ORDER BY g.start_date DESC""", (uid,), db=db)
        posted = q("SELECT * FROM payroll_posts WHERE month=? AND user_id=?", (month, uid), one=True, db=db)
        contract = active_contract(db, uid)
        cur = rate_now(db, uid)
        return render_template("hr/person.html", u=u, st=st, pay=pay(u, st, cur), month=month, groups=groups,
                               rates=rates_of(db, uid), rate=cur, pay_methods=PAY_METHODS, can_hr=can_hr(),
                               levels=q("SELECT number FROM levels ORDER BY number", db=db), today=today_str(),
                               payouts=q("""SELECT p.*, g.name gname FROM payouts p LEFT JOIN groups g ON g.id=p.group_id
                                            WHERE p.user_id=? ORDER BY p.finished_on DESC, p.id DESC LIMIT 20""",
                                         (uid,), db=db),
                               posted=posted, pay_types=PAY_TYPES, jobs=JOBS,
                               contract=contract, contract_left=days_left(contract["ends_on"]) if contract else None,
                               contracts=contract_history(db, uid), kinds=CONTRACT_KINDS,
                               adjustments=adjustments_of(db, uid), adj_month=adjustments_month(db, uid, month),
                               adj_kinds=ADJUSTMENT_KINDS, documents=documents_of(db, uid), doc_kinds=DOC_KINDS,
                               evals=q("SELECT * FROM hr_evaluations WHERE user_id=? ORDER BY month DESC LIMIT 12", (uid,), db=db))

    @app.route("/hr/employee/new", methods=["GET", "POST"])
    @need()
    @guard
    def hr_employee_new():
        """The office adds a person: the account, the papers and the way he is paid, in one form."""
        if not can_hr():
            abort(403)
        db = get_db()
        f = request.form
        levels = q("SELECT number FROM levels ORDER BY number", db=db)
        if request.method == "POST":
            from werkzeug.security import generate_password_hash
            name = clean(f.get("name"), 80)
            email = clean(f.get("email")).lower()
            phone = S.norm_phone(f.get("phone"))
            role = f.get("role") if f.get("role") in EMPLOYEE_ROLES else "teacher"
            if not name or "@" not in email:
                flash_(tr(g.lang, "Name and a valid email are required."), "err")
            elif q("SELECT 1 FROM users WHERE email=?", (email,), one=True, db=db) or (
                    phone and q("SELECT 1 FROM users WHERE phone=?", (phone,), one=True, db=db)):
                flash_(tr(g.lang, "This email or phone is already used."), "err")
            else:
                pw = ns.new_password()
                kind = f.get("kind") if f.get("kind") in PAY_TYPES else "hourly"
                amount = max(0, to_int(f.get("amount"), 0))
                uid = ex("""INSERT INTO users(name,email,phone,role,password_hash,must_change_password,pay_type,rate,job,
                            start_date,dob,national_id,address,emergency_name,emergency_phone,pay_method,pay_number,
                            upto,days_per_week,hours_per_day,pay_note,active)
                            VALUES(?,?,?,?,?,1,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)""",
                         (name, email, phone, role, generate_password_hash(pw), kind, amount,
                          f.get("job") if f.get("job") in JOBS else "", clean(f.get("start_date"), 10),
                          clean(f.get("dob"), 10), clean(f.get("national_id"), 20), clean(f.get("address"), 200),
                          clean(f.get("emergency_name"), 80), clean(f.get("emergency_phone"), 20),
                          f.get("pay_method") if f.get("pay_method") in PAY_METHODS else "",
                          clean(f.get("pay_number"), 20), clean(f.get("upto"), 20),
                          max(0, min(7, to_int(f.get("days_per_week"), 0))),
                          max(0.0, min(24.0, float(f.get("hours_per_day") or 0))),
                          clean(f.get("pay_note"), 200)), db=db)
                if amount:
                    lvl = to_int(f.get("level_number")) or None
                    ex("""INSERT INTO pay_rates(user_id,kind,amount,level_number,starts_on,note,created_by)
                          VALUES(?,?,?,?,?,?,?)""",
                       (uid, kind, amount, lvl, clean(f.get("starts_on"), 10) or S.today().isoformat(),
                        tr("ar", "The rate he started on"), g.user["id"]), db=db)
                audit(g.user["id"], "hr_employee_new", "%s:%s" % (role, email), db=db)
                commit()
                flash_("%s %s / %s" % (tr(g.lang, "The person is added. Temporary password (shown once):"), email, pw), "ok")
                return redirect(url_for("hr_person", uid=uid))
        return render_template("hr/employee_new.html", roles=EMPLOYEE_ROLES, jobs=JOBS, pay_types=PAY_TYPES,
                               pay_methods=PAY_METHODS, levels=levels, today=today_str())

    @app.route("/hr/contracts")
    @need()
    @guard
    def hr_contracts():
        """Every contract on the team in one table, with the ones running out at the top."""
        if g.user["role"] not in ("owner", "admin", "ops", "management", "supervisor"):
            abort(403)
        db = get_db()
        ending = contracts_ending(db)
        rows = q("""SELECT c.*, u.name, u.role FROM hr_contracts c JOIN users u ON u.id=c.user_id
                    ORDER BY (c.status!='active'), COALESCE(c.ends_on,'9999'), u.name""", db=db)
        without = q("""SELECT u.id, u.name, u.role FROM users u
                       WHERE u.active=1 AND u.role IN ('teacher','admin','management','supervisor','ops')
                         AND NOT EXISTS (SELECT 1 FROM hr_contracts c WHERE c.user_id=u.id AND c.status='active')
                       ORDER BY u.name""", db=db)
        return render_template("hr/contracts.html", rows=[dict(r, left=days_left(r["ends_on"])) for r in rows],
                               ending=ending, without=without, warn=CONTRACT_DAYS_WARNING)

    @app.route("/hr/me", methods=["GET", "POST"])
    @need()
    def hr_me():
        """A person's own file: their contract, their month, their evaluations. Never another person's numbers,
        and never the pay figure: that belongs to the owner and the accountant."""
        if not g.user:
            abort(403)
        db = get_db()
        uid = g.user["id"]
        month = month_arg()
        if request.method == "POST":
            act = request.form.get("action")
            day = today_str()
            try:
                if act == "in":
                    if attendance_of(db, uid, day):
                        flash_(tr(g.lang, "Your day is recorded already."), "err")
                    else:
                        ex("INSERT INTO hr_attendance(user_id,day,check_in,source) VALUES(?,?,?,'self')",
                           (uid, day, S.now().strftime("%H:%M")), db=db)
                        audit(uid, "hr_attendance_self_in", day, db=db)
                        flash_(tr(g.lang, "Your arrival is recorded."))
                elif act == "out":
                    row = attendance_of(db, uid, day)
                    if not row:
                        flash_(tr(g.lang, "Record your arrival first."), "err")
                    else:
                        ex("UPDATE hr_attendance SET check_out=? WHERE id=?", (S.now().strftime("%H:%M"), row["id"]), db=db)
                        audit(uid, "hr_attendance_self_out", day, db=db)
                        flash_(tr(g.lang, "Your departure is recorded."))
                elif act == "vacation":
                    kind = request.form.get("kind") if request.form.get("kind") in VACATION_KINDS else "vacation"
                    a = clean(request.form.get("starts_on"), 10)
                    b = clean(request.form.get("ends_on"), 10) or a
                    if not a:
                        raise ValueError("Choose the first day of the vacation.")
                    if b < a:
                        raise ValueError("The last day is before the first day.")
                    ex("""INSERT INTO hr_vacations(user_id,kind,starts_on,ends_on,days,reason,cover_note)
                          VALUES(?,?,?,?,?,?,?)""",
                       (uid, kind, a, b, _days_between(a, b), clean(request.form.get("reason"), 200),
                        clean(request.form.get("cover_note"), 200)), db=db)
                    audit(uid, "hr_vacation_request", "%s %s..%s" % (kind, a, b), db=db)
                    flash_(tr(g.lang, "Your request is sent. It waits for approval."))
                commit()
            except ValueError as e:
                db.rollback()
                flash_(tr(g.lang, str(e)), "err")
            return redirect(url_for("hr_me"))
        u = q("SELECT * FROM users WHERE id=?", (uid,), one=True, db=db)
        contract = active_contract(db, uid)
        groups = q("""SELECT g.*, l.number lnum FROM groups g JOIN levels l ON l.id=g.level_id
                      WHERE g.teacher_id=? ORDER BY g.start_date DESC""", (uid,), db=db)
        return render_template("hr/me.html", u=u, month=month, groups=groups, contract=contract,
                               contract_left=days_left(contract["ends_on"]) if contract else None,
                               contracts=contract_history(db, uid), st=stats(db, uid, month),
                               att=attendance_of(db, uid, today_str()), att_month=attendance_month(db, uid, month),
                               today=today_str(), vacations=vacations_of(db, uid), kinds=VACATION_KINDS,
                               documents=documents_of(db, uid),
                               evals=q("SELECT * FROM hr_evaluations WHERE user_id=? ORDER BY month DESC LIMIT 12",
                                       (uid,), db=db))

    @app.route("/files/contract/<int:cid>")
    @need()
    def file_contract(cid):
        """The uploaded contract page: the person it belongs to, and the people who keep the files."""
        c = q("SELECT * FROM hr_contracts WHERE id=?", (cid,), one=True)
        if not c or not c["file"]:
            abort(404)
        if g.user["id"] != c["user_id"] and g.user["role"] not in ("owner", "admin", "ops", "management"):
            abort(403)
        from flask import send_from_directory
        from flask import current_app
        return send_from_directory(current_app.config["UPLOAD_DIR"], c["file"],
                                   download_name=c["file_name"] or c["file"])

    @app.route("/hr/attendance", methods=["GET", "POST"])
    @need()
    @guard
    def hr_attendance():
        """The team's own day: who is in, who is late, who is on a vacation. The ops office records it, and a person
        can also press «حاضر» on their own file, which is what his default said."""
        if g.user["role"] not in ("owner", "admin", "ops", "management"):
            abort(403)
        db = get_db()
        day = (request.args.get("day") or request.form.get("day") or today_str())[:10]
        if request.method == "POST":
            uid = to_int(request.form.get("uid"))
            u = q("SELECT * FROM users WHERE id=?", (uid,), one=True, db=db)
            if not u:
                abort(404)
            act = request.form.get("action")
            row = attendance_of(db, uid, day)
            now_hm = S.now().strftime("%H:%M") if hasattr(S, "now") else None
            if act == "in":
                stamp = now_hm or clean(request.form.get("time"), 5) or "09:00"
                if row:
                    ex("UPDATE hr_attendance SET check_in=COALESCE(check_in,?), source='ops', recorded_by=? WHERE id=?",
                       (stamp, g.user["id"], row["id"]), db=db)
                else:
                    ex("INSERT INTO hr_attendance(user_id,day,check_in,source,recorded_by) VALUES(?,?,?,'ops',?)",
                       (uid, day, stamp, g.user["id"]), db=db)
                audit(g.user["id"], "hr_attendance_in", "%s %s %s" % (uid, day, stamp), db=db)
                flash_(tr(g.lang, "Attendance recorded."))
            elif act == "out":
                stamp = now_hm or clean(request.form.get("time"), 5) or "17:00"
                if row:
                    ex("UPDATE hr_attendance SET check_out=?, source='ops', recorded_by=? WHERE id=?",
                       (stamp, g.user["id"], row["id"]), db=db)
                    audit(g.user["id"], "hr_attendance_out", "%s %s %s" % (uid, day, stamp), db=db)
                    flash_(tr(g.lang, "Departure recorded."))
                else:
                    flash_(tr(g.lang, "Record the arrival first."), "err")
            elif act == "clear":
                ex("DELETE FROM hr_attendance WHERE user_id=? AND day=?", (uid, day), db=db)
                audit(g.user["id"], "hr_attendance_clear", "%s %s" % (uid, day), db=db)
                flash_(tr(g.lang, "The day is cleared."))
            commit()
            return redirect(url_for("hr_attendance", day=day))
        return render_template("hr/attendance.html", rows=attendance_on(db, day), day=day,
                               away=on_vacation_today(db, day), today=today_str())

    @app.route("/hr/vacations", methods=["GET", "POST"])
    @need()
    @guard
    def hr_vacations():
        """Vacations: a person asks, the office or the owner approves, and an approved vacation shows on the
        attendance screen so nobody wonders why someone is missing."""
        if g.user["role"] not in ("owner", "admin", "ops", "management", "supervisor"):
            abort(403)
        db = get_db()
        if request.method == "POST":
            rid = to_int(request.form.get("rid"))
            act = request.form.get("action")
            if act in ("approve", "reject") and g.user["role"] in ("owner", "admin", "ops", "management"):
                ex("""UPDATE hr_vacations SET status=?, decided_by=?, decided_at=datetime('now')
                      WHERE id=? AND status='pending'""",
                   ("approved" if act == "approve" else "rejected", g.user["id"], rid), db=db)
                audit(g.user["id"], "hr_vacation_" + act, str(rid), db=db)
                flash_(tr(g.lang, "The vacation is approved." if act == "approve" else "The vacation is rejected."))
                commit()
                return redirect(url_for("hr_vacations"))
        rows = q("""SELECT v.*, u.name, u.role FROM hr_vacations v JOIN users u ON u.id=v.user_id
                    ORDER BY (v.status='pending') DESC, v.starts_on DESC LIMIT 200""", db=db)
        return render_template("hr/vacations.html", rows=rows, pending=vacations_pending(db),
                               kinds=VACATION_KINDS, away=on_vacation_today(db))

    @app.route("/hr/adjustments", methods=["GET", "POST"])
    @need()
    @guard
    def hr_adjustments():
        """Penalties and bonuses: proposed by the office or the supervisor, decided by the owner alone. An approved
        one is a record; it still posts nothing to expenses, and the payroll is where it becomes money."""
        if g.user["role"] not in MONEY_ROLES:
            abort(403)
        if g.user["role"] not in ("owner", "admin", "ops", "management", "supervisor"):
            abort(403)
        db = get_db()
        month = month_arg()
        if request.method == "POST":
            act = request.form.get("action")
            if act == "propose":
                uid = to_int(request.form.get("uid"))
                if not q("SELECT 1 FROM users WHERE id=?", (uid,), one=True, db=db):
                    abort(404)
                amount = abs(to_int(request.form.get("amount"), 0))
                if amount <= 0:
                    flash_(tr(g.lang, "Write the amount."), "err")
                else:
                    kind = request.form.get("kind") if request.form.get("kind") in ADJUSTMENT_KINDS else "penalty"
                    the_month = clean(request.form.get("month"), 7) or month
                    if kind == "penalty":
                        room, ceiling = cap_room(db, uid, the_month)
                        if amount > room:
                            flash_(tr(g.lang, "The penalties of this month cannot pass the ceiling: %s is the most still allowed.")
                                   % room, "err")
                            return redirect(url_for("hr_adjustments", month=month, kind="penalty"))
                    ex("""INSERT INTO hr_adjustments(user_id,kind,amount,month,reason,proposed_by)
                          VALUES(?,?,?,?,?,?)""",
                       (uid, kind, amount, the_month, clean(request.form.get("reason"), 200), g.user["id"]), db=db)
                    audit(g.user["id"], "hr_" + kind + "_proposed", "%s %s %s" % (uid, amount, month), db=db)
                    flash_(tr(g.lang, "It is saved as a proposal and waits for the owner."))
            elif act in ("approve", "reject"):
                if g.user["role"] != "owner":
                    abort(403)
                ex("""UPDATE hr_adjustments SET status=?, decided_by=?, decided_at=datetime('now'), decision_note=?
                      WHERE id=? AND status='proposed'""",
                   ("approved" if act == "approve" else "rejected", g.user["id"],
                    clean(request.form.get("decision_note"), 200), to_int(request.form.get("aid"))), db=db)
                audit(g.user["id"], "hr_adjustment_" + act, str(to_int(request.form.get("aid"))), db=db)
                flash_(tr(g.lang, "The decision is saved."))
            commit()
            return redirect(url_for("hr_adjustments", month=month))
        kind_filter = request.args.get("kind") if request.args.get("kind") in ADJUSTMENT_KINDS else ""
        if kind_filter:
            rows = q("""SELECT a.*, u.name FROM hr_adjustments a JOIN users u ON u.id=a.user_id WHERE a.kind=?
                        ORDER BY (a.status='proposed') DESC, a.id DESC LIMIT 200""", (kind_filter,), db=db)
        else:
            rows = q("""SELECT a.*, u.name FROM hr_adjustments a JOIN users u ON u.id=a.user_id
                        ORDER BY (a.status='proposed') DESC, a.id DESC LIMIT 200""", db=db)
        people = q("""SELECT id, name, role FROM users WHERE active=1 AND role IN ('teacher','admin','management','supervisor','ops')
                      ORDER BY name""", db=db)
        return render_template("hr/adjustments.html", rows=rows, pending=adjustments_pending(db), month=month,
                               kinds=ADJUSTMENT_KINDS, people=people, kind_filter=kind_filter)

    @app.route("/hr/load")
    @need()
    @guard
    def hr_load():
        """The teaching load per teacher: how many groups, how many students, how many hours this month, and the
        ceiling he wrote on the file. No pay figure on this screen."""
        if g.user["role"] not in ("owner", "admin", "ops", "management", "supervisor"):
            abort(403)
        db = get_db()
        month = month_arg()
        rows = load_rows(db, month)
        return render_template("hr/load.html", rows=rows, month=month,
                               groups=sum(r["groups"] for r in rows), students=sum(r["students"] for r in rows),
                               hours=round(sum(r["st"]["hours"] for r in rows), 1))

    @app.route("/hr/applicants", methods=["GET", "POST"])
    @need()
    @guard
    def hr_applicants():
        """Hiring as a pipeline: a name comes in, an interview, a trial lecture, a decision. Hiring here records the
        decision only; the login itself is still created on the accounts screen, by the owner."""
        if g.user["role"] not in ("owner", "admin", "ops", "management", "supervisor"):
            abort(403)
        db = get_db()
        if request.method == "POST":
            act = request.form.get("action")
            if act == "add":
                name = clean(request.form.get("name"), 80)
                if not name:
                    flash_(tr(g.lang, "Write the name."), "err")
                else:
                    ex("""INSERT INTO hr_applicants(name,phone,email,role_wanted,note,created_by) VALUES(?,?,?,?,?,?)""",
                       (name, S.norm_phone(request.form.get("phone")) or clean(request.form.get("phone"), 20),
                        clean(request.form.get("email"), 120).lower(), clean(request.form.get("role_wanted"), 40),
                        clean(request.form.get("note"), 300), g.user["id"]), db=db)
                    audit(g.user["id"], "hr_applicant_added", name, db=db)
                    flash_(tr(g.lang, "Saved."))
            elif act == "stage":
                stage = request.form.get("stage") if request.form.get("stage") in APPLICANT_STAGES else None
                if stage:
                    ex("""UPDATE hr_applicants SET stage=?, decided_at=CASE WHEN ? IN ('hired','rejected')
                          THEN datetime('now') ELSE decided_at END WHERE id=?""",
                       (stage, stage, to_int(request.form.get("aid"))), db=db)
                    audit(g.user["id"], "hr_applicant_stage", "%s %s" % (request.form.get("aid"), stage), db=db)
                    flash_(tr(g.lang, "Saved."))
            commit()
            return redirect(url_for("hr_applicants"))
        return render_template("hr/applicants.html", rows=applicants(db), stages=APPLICANT_STAGES)

    @app.route("/hr/documents", methods=["GET", "POST"])
    @need()
    @guard
    def hr_documents():
        """Each person's papers and the date each one runs out, with a warning before it does. A person sees his own
        papers on his own file; the office keeps them."""
        if g.user["role"] not in ("owner", "admin", "ops", "management"):
            abort(403)
        db = get_db()
        if request.method == "POST":
            act = request.form.get("action")
            if act == "add":
                uid = to_int(request.form.get("uid"))
                if not q("SELECT 1 FROM users WHERE id=?", (uid,), one=True, db=db):
                    abort(404)
                doc = ns_save_upload(request.files.get("file"), DOC_EXT, "d", max_mb=5) if ns_save_upload else ""
                ex("""INSERT INTO hr_documents(user_id,kind,number,issued_on,expires_on,file,file_name,note,created_by)
                      VALUES(?,?,?,?,?,?,?,?,?)""",
                   (uid, request.form.get("kind") if request.form.get("kind") in DOC_KINDS else "id",
                    clean(request.form.get("number"), 60), clean(request.form.get("issued_on"), 10),
                    clean(request.form.get("expires_on"), 10), doc,
                    clean(getattr(request.files.get("file"), "filename", ""), 120) if doc else "",
                    clean(request.form.get("note"), 200), g.user["id"]), db=db)
                audit(g.user["id"], "hr_document_added", "%s %s" % (uid, request.form.get("kind")), db=db)
                flash_(tr(g.lang, "Saved."))
            elif act == "delete":
                if g.user["role"] not in ("owner", "admin", "ops"):
                    abort(403)
                ex("DELETE FROM hr_documents WHERE id=?", (to_int(request.form.get("did")),), db=db)
                audit(g.user["id"], "hr_document_deleted", str(to_int(request.form.get("did"))), db=db)
                flash_(tr(g.lang, "Deleted."))
            commit()
            return redirect(url_for("hr_documents"))
        people = q("""SELECT id, name FROM users WHERE active=1 AND role IN ('teacher','admin','management','supervisor','ops')
                      ORDER BY name""", db=db)
        rows = q("""SELECT d.*, u.name FROM hr_documents d JOIN users u ON u.id=d.user_id
                    ORDER BY COALESCE(d.expires_on,'9999')""", db=db)
        return render_template("hr/documents.html", rows=[dict(r, left=days_left(r["expires_on"])) for r in rows],
                               people=people, kinds=DOC_KINDS, expiring=documents_expiring(db),
                               warn=CONTRACT_DAYS_WARNING)

    @app.route("/files/document/<int:did>")
    @need()
    def file_document(did):
        d = q("SELECT * FROM hr_documents WHERE id=?", (did,), one=True)
        if not d or not d["file"]:
            abort(404)
        if g.user["id"] != d["user_id"] and g.user["role"] not in ("owner", "admin", "ops", "management"):
            abort(403)
        from flask import current_app, send_from_directory
        return send_from_directory(current_app.config["UPLOAD_DIR"], d["file"],
                                   download_name=d["file_name"] or d["file"])

    def ops_period():
        """The period the board reads over: this month by default, today, the year, or two dates picked by hand."""
        today = S.today()
        preset = request.args.get("range", "")
        if preset == "today":
            a = b = today
        elif preset == "year":
            a, b = today.replace(month=1, day=1), today
        elif preset == "month":
            a, b = today.replace(day=1), today
        else:
            a_s = clean(request.args.get("from"), 10)
            b_s = clean(request.args.get("to"), 10)
            if a_s or b_s:
                try:
                    a = date.fromisoformat(a_s or b_s)
                    b = date.fromisoformat(b_s or a_s)
                except ValueError:
                    a, b = today.replace(day=1), today
                preset = "custom"
            else:
                preset = "month"
                a, b = today.replace(day=1), today
        if b < a:
            a, b = b, a
        return a.isoformat(), b.isoformat(), preset

    @app.route("/ops", methods=["GET", "POST"])
    @need()
    def ops_home():
        if not g.user or g.user["role"] not in ("ops", "owner", "admin", "management", "supervisor"):
            abort(403)
        db = get_db()
        a, b, preset = ops_period()
        month = (b or "")[:7] or this_month()
        if request.method == "POST":
            uid = to_int(request.form.get("uid"))
            score = max(0, min(20, to_int(request.form.get("score"), 0)))
            ex("""INSERT INTO hr_evaluations(user_id,month,score,note,by_user) VALUES(?,?,?,?,?)
                  ON CONFLICT(user_id,month) DO UPDATE SET score=excluded.score, note=excluded.note, by_user=excluded.by_user""",
               (uid, month, score, clean(request.form.get("note"), 400), g.user["id"]), db=db)
            audit(g.user["id"], "ops_evaluation", "%s %s %s" % (uid, month, score), db=db)
            commit()
            flash_(tr(g.lang, "The evaluation is saved."))
            return redirect(url_for("ops_home", **{"from": a, "to": b}))
        scope = "all" if g.user["role"] == "owner" else ("instructors" if g.user["role"] == "supervisor" else "ops")
        rows = board_people(db, scope, a, b, month)
        card = (request.args.get("card") or "").strip()
        if card not in ("people", "actions", "collected", "followups"):
            card = ""
        if card == "actions":
            rows = [r for r in rows if r["act"]["actions"]]
        elif card == "collected":
            rows = [r for r in rows if r["act"]["collected"]]
        elif card == "followups":
            rows = [r for r in rows if r["act"]["followups"]]
        if card:
            key = {"people": "name", "actions": lambda r: -r["act"]["actions"],
                   "collected": lambda r: -r["act"]["collected"],
                   "followups": lambda r: -r["act"]["followups"]}[card]
            rows = sorted(rows, key=key) if card != "people" else rows
        totals = {"actions": sum(r["act"]["actions"] for r in rows),
                  "collected": sum(r["act"]["collected"] for r in rows),
                  "followups": sum(r["act"]["followups"] for r in rows)}
        return render_template("hr/ops.html", rows=rows, month=month, today=S.today().isoformat(),
                               a=a, b=b, rng=preset, scope=scope, totals=totals, card=card)

    @app.route("/ops/dashboard")
    @need("ops", "admin", "management")
    def ops_dash():
        """The operations landing page: the running groups, today's lectures, the students who joined this week,
        and the lectures whose attendance has not been recorded yet. No money on this page."""
        from datetime import timedelta
        from . import cadence as C
        db = get_db()
        today = S.today()
        try:
            C.daily(db, today)
        except Exception:
            pass
        groups = q("""SELECT g.id, g.name, g.status, g.capacity, l.number lnum, t.name tname,
                             (SELECT COUNT(*) FROM enrollments e WHERE e.group_id=g.id AND e.status='active') n
                      FROM groups g LEFT JOIN users t ON t.id=g.teacher_id LEFT JOIN levels l ON l.id=g.level_id
                      WHERE g.status IN ('forming','active') ORDER BY g.status='forming', g.name""", db=db)
        running = len([x for x in groups if x["status"] == "active"])
        today_sessions = q("""SELECT s.id, s.number, s.start_time, s.end_time, s.kind, g.id gid, g.name gname, t.name tname,
                                     (SELECT COUNT(*) FROM attendance a WHERE a.session_id=s.id) marked
                              FROM sessions s JOIN groups g ON g.id=s.group_id LEFT JOIN users t ON t.id=g.teacher_id
                              WHERE s.date=? AND s.status!='cancelled' AND COALESCE(s.on_hold,0)=0
                                AND g.status IN ('forming','active') ORDER BY s.start_time""", (today.isoformat(),), db=db)
        since = (today - timedelta(days=7)).isoformat()
        new_students = q("SELECT COUNT(*) c FROM users WHERE role='student' AND date(created_at)>=?", (since,), one=True, db=db)["c"]
        missing = q("""SELECT s.id, s.number, s.date, s.start_time, s.end_time, s.kind, g.id gid, g.name gname, t.name tname
                       FROM sessions s JOIN groups g ON g.id=s.group_id LEFT JOIN users t ON t.id=g.teacher_id
                       WHERE g.status IN ('forming','active') AND s.status!='cancelled' AND COALESCE(s.on_hold,0)=0
                         AND s.date<=? AND NOT EXISTS (SELECT 1 FROM attendance a WHERE a.session_id=s.id)
                       ORDER BY s.date DESC, s.start_time LIMIT 20""", (today.isoformat(),), db=db)
        return render_template("hr/ops_dash.html", running=running, forming=len(groups) - running, today=today,
                               today_sessions=today_sessions, new_students=new_students, missing=missing, since=since,
                               leads_due=C.due_today(db, today))

    @app.route("/hr/payslip/<int:uid>/<month>", methods=["GET", "POST"])
    @need()
    def hr_payslip(uid, month):
        """One month on one page: what the work came to, what was added, what was taken, and what he took home.

        The man himself sees his own and presses «I took it». Nobody else's payslip opens from his account.
        """
        db = get_db()
        if len(month) != 7:
            month = this_month()
        u = q("SELECT * FROM users WHERE id=?", (uid,), one=True, db=db)
        if not u:
            abort(404)
        money_ok = g.user["role"] in MONEY_ROLES or int(g.user["hr_seat"] or 0) == 1
        if g.user["id"] != uid and not money_ok:
            abort(403)
        st = stats(db, uid, month)
        pay_ = pay(u, st, rate_at(db, uid, month + "-01"))
        adj = adjustments_month(db, uid, month)
        net = max(0, pay_["amount"] + adj["bonus"] - adj["penalty"])
        posted = q("SELECT * FROM payroll_posts WHERE month=? AND user_id=?", (month, uid), one=True, db=db)
        approval = q("SELECT * FROM payroll_approvals WHERE month=?", (month,), one=True, db=db)
        ack = ack_of(db, uid, month)
        if request.method == "POST":
            if g.user["id"] != uid and not money_ok:
                abort(403)
            note = clean(request.form.get("note"), 200)
            ex("""INSERT INTO payroll_acks(month,user_id,acked_by,note) VALUES(?,?,?,?)
                  ON CONFLICT(month,user_id) DO UPDATE SET acked_at=datetime('now'), acked_by=excluded.acked_by,
                  note=excluded.note""", (month, uid, g.user["id"], note), db=db)
            audit(g.user["id"], "payroll_ack", "%s %s" % (uid, month), db=db)
            commit()
            flash_(tr(g.lang, "Recorded. Thank you."))
            return redirect(url_for("hr_payslip", uid=uid, month=month))
        rows = adjustments_of(db, uid, month)
        return render_template("hr/payslip.html", u=u, month=month, st=st, pay=pay_, adj=adj, net=net,
                               rows=rows, posted=posted, approval=approval, ack=ack, mine=(g.user["id"] == uid))

    @app.route("/hr/payouts", methods=["GET", "POST"])
    @need()
    @guard
    def hr_payouts():
        """The finished levels: what each one came to, who taught it, and whether the office has settled it."""
        if not (can_hr() or g.user["role"] in ("management", "supervisor")):
            abort(403)
        db = get_db()
        if request.method == "POST":
            if not can_hr():
                abort(403)
            pid = to_int(request.form.get("pid"))
            act = request.form.get("action")
            if act == "settle":
                ex("""UPDATE payouts SET status='settled', settled_by=?, settled_at=datetime('now'), note=?
                      WHERE id=? AND status='pending'""",
                   (g.user["id"], clean(request.form.get("note"), 200), pid), db=db)
                audit(g.user["id"], "payout_settled", str(pid), db=db)
                flash_(tr(g.lang, "Settled."))
            elif act == "undo":
                ex("""UPDATE payouts SET status='pending', settled_by=NULL, settled_at=NULL
                      WHERE id=?""", (pid,), db=db)
                audit(g.user["id"], "payout_reopened", str(pid), db=db)
                flash_(tr(g.lang, "Back to pending."))
            commit()
            return redirect(url_for("hr_payouts"))
        pending = q("""SELECT p.*, u.name, g.name gname FROM payouts p JOIN users u ON u.id=p.user_id
                       LEFT JOIN groups g ON g.id=p.group_id WHERE p.status='pending'
                       ORDER BY p.finished_on DESC, p.id DESC""", db=db)
        settled = q("""SELECT p.*, u.name, g.name gname FROM payouts p JOIN users u ON u.id=p.user_id
                       LEFT JOIN groups g ON g.id=p.group_id WHERE p.status='settled'
                       ORDER BY p.settled_at DESC LIMIT 100""", db=db)
        return render_template("hr/payouts.html", pending=pending, settled=settled,
                               total=sum(p["amount"] for p in pending), can_hr=can_hr())

    @app.route("/hr/payroll", methods=["GET", "POST"])
    @need()
    @guard
    def hr_payroll():
        """The month's payroll, line by line: what the work earned, plus the bonuses he approved, minus the penalties
        he approved, and the net. Nothing reaches the expenses until he approves the month himself."""
        if g.user["role"] not in MONEY_ROLES:
            abort(403)
        db = get_db()
        month = month_arg()
        rows = staff_rows(db, month)
        for r in rows:
            adj = adjustments_month(db, r["id"], month)
            r["adj"] = adj
            r["net"] = max(0, r["pay"]["amount"] + adj["bonus"] - adj["penalty"])
        approval = q("SELECT * FROM payroll_approvals WHERE month=?", (month,), one=True, db=db)
        if request.method == "POST":
            act = request.form.get("action")
            if act == "cap":
                if g.user["role"] != "owner":
                    abort(403)
                pct = max(0, min(100, to_int(request.form.get("cap"), 20)))
                ex("""INSERT INTO settings(key,value) VALUES('discount_cap_pct',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value""",
                   (str(pct),), db=db)
                audit(g.user["id"], "payroll_cap", str(pct), db=db)
                commit()
                flash_(tr(g.lang, "Saved."))
                return redirect(url_for("hr_payroll", month=month))
            if act == "approve":
                if g.user["role"] != "owner":
                    abort(403)
                ex("""INSERT INTO payroll_approvals(month,approved_by,approved_at,note) VALUES(?,?,datetime('now'),?)
                      ON CONFLICT(month) DO UPDATE SET approved_by=excluded.approved_by, approved_at=excluded.approved_at,
                      note=excluded.note""", (month, g.user["id"], clean(request.form.get("note"), 200)), db=db)
                audit(g.user["id"], "payroll_approved", month, db=db)
                commit()
                flash_(tr(g.lang, "The month is approved. The accountant can post it now."))
                return redirect(url_for("hr_payroll", month=month))
            if act == "post":
                if g.user["role"] not in ("owner", "accountant"):
                    abort(403)
                if not approval:
                    flash_(tr(g.lang, "The month needs the owner's approval first."), "err")
                    return redirect(url_for("hr_payroll", month=month))
                made = 0
                for r in rows:
                    amount = r["net"]
                    if amount <= 0 or q("SELECT 1 FROM payroll_posts WHERE month=? AND user_id=?",
                                        (month, r["id"]), one=True, db=db):
                        continue
                    eid = ex("""INSERT INTO expenses(date,category,description,amount,method,receipt_no,vendor,note,recorded_by,year_id)
                                VALUES(?,?,?,?,?,?,?,?,?,?)""",
                             (S.today().isoformat(), MONTHLY_CATEGORY,
                              tr("ar", "Payroll") + " · " + r["name"] + " · " + month,
                              amount, "cash", "", r["name"], "%s %s" % (r["pay"]["kind"], month), g.user["id"],
                              S.year_id(db)), db=db)
                    ex("""INSERT INTO payroll_posts(month,user_id,expense_id,amount,hours,sessions,base,bonus,penalty)
                          VALUES(?,?,?,?,?,?,?,?,?)""",
                       (month, r["id"], eid, amount, r["pay"]["hours"], r["pay"]["sessions"],
                        r["pay"]["amount"], r["adj"]["bonus"], r["adj"]["penalty"]), db=db)
                    made += 1
                audit(g.user["id"], "payroll_posted", "%s %s" % (month, made), db=db)
                commit()
                flash_(tr(g.lang, "Payroll posted to the expenses."))
                return redirect(url_for("hr_payroll", month=month))
            abort(400)
        posted = {r["user_id"]: r for r in q("SELECT * FROM payroll_posts WHERE month=?", (month,), db=db)}
        total = sum(r["net"] for r in rows)
        base_total = sum(r["pay"]["amount"] for r in rows)
        return render_template("hr/payroll.html", rows=rows, month=month, posted=posted, total=total, cap_pct=discount_cap(db),
                               base_total=base_total, approval=approval,
                               bonus_total=sum(r["adj"]["bonus"] for r in rows),
                               penalty_total=sum(r["adj"]["penalty"] for r in rows))

    @app.route("/hr/leaderboard")
    @need()
    @guard
    def hr_leaderboard():
        db = get_db()
        month = month_arg()
        rows = staff_rows(db, month)
        # what the students said about each of them: the same feedback the aggregate screen reads
        sat = {r["tid"]: round((r["s"] or 0) * 10) for r in q("""SELECT r2.teacher_id tid, AVG(a.score) s
                                                                 FROM fb_answers a JOIN fb_responses r2 ON r2.id=a.response_id
                                                                 GROUP BY r2.teacher_id""", db=db)}
        for r in rows:
            r["sat"] = sat.get(r["id"])
        teachers = sorted([r for r in rows if r["role"] == "teacher"], key=lambda r: -r["st"]["total"])
        admins = sorted([r for r in rows if r["role"] in ("admin", "management")], key=lambda r: -r["st"]["total"])
        return render_template("hr/leaderboard.html", month=month, teachers=teachers, admins=admins)
