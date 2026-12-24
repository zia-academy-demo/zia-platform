"""Business rules for ZIA Academy: levels, groups, sessions, payments, waitlist, follow-ups, reminders."""
import json
import os
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta

from . import content as C
from . import zoom
from .demo import DEMO_DOMAIN
from .db import q, ex, get_setting, audit
from .i18n import tr

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
METHODS = ["cash", "bank", "wallet"]
LEVELS = len(C.LEVELS)
LECTURES = 10
WEEKS = 5


# ---------- helpers ----------
def _academy_tz():
    """The academy runs on Cairo wall-clock time; the server may not (PythonAnywhere runs on UTC)."""
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(os.environ.get("ZIA_TZ", "Africa/Cairo"))
    except Exception:
        return None


TZ = _academy_tz()


def year_id(db=None):
    """The year a new row belongs to: the open one, and if none is open, the latest there is. Money counts in the
    year it was actually paid, so a payment is stamped with the open year on the day it is written."""
    r = q("SELECT id FROM years WHERE status='open' ORDER BY starts_on DESC LIMIT 1", one=True, db=db)
    if not r:
        r = q("SELECT id FROM years ORDER BY starts_on DESC LIMIT 1", one=True, db=db)
    return r["id"] if r else None


def _today():
    """The academy's today, for the helpers above that take it as a default."""
    return today()


def today():
    return datetime.now(TZ).date() if TZ else date.today()


def now():
    """Naive local time of the academy, so it compares directly with the times typed into the platform."""
    return datetime.now(TZ).replace(tzinfo=None) if TZ else datetime.now()


def parse_date(s):
    return datetime.strptime(s, "%Y-%m-%d").date()


def parse_days(s):
    return [int(x) for x in s.split(",") if x != ""]


def wa_link(phone, text=""):
    p = "".join(ch for ch in (phone or "") if ch.isdigit())
    if p.startswith("00"):
        p = p[2:]
    if p.startswith("0"):
        p = "20" + p[1:]
    if not p:
        return ""
    return "https://wa.me/%s?text=%s" % (p, urllib.parse.quote(text))


# ---------- groups & sessions ----------
def check_days(days):
    """The weekdays a group meets: one or two, any of Monday..Sunday."""
    try:
        out = sorted(set(int(d) for d in days))
    except (TypeError, ValueError):
        raise ValueError("Choose a day of the week.")
    if any(d < 0 or d > 6 for d in out):
        raise ValueError("Choose a day of the week.")
    if not out:
        raise ValueError("Choose at least one day a week.")
    if len(out) > 7:
        raise ValueError("A week has seven days.")
    return out


def next_dates(start, weekdays, count):
    out, d = [], start
    while len(out) < count:
        if d.weekday() in weekdays:
            out.append(d)
        d += timedelta(days=1)
    return out


def period_range(args, default_days=7, day=None):
    """The period a page is looking at. A preset — today, the last seven days, this month, this year — or two dates
    picked by hand. Anything else falls back to the last `default_days` days, which is what the page showed before."""
    today = day or _today()
    per = (args.get("per") or "").strip()
    def _day(v):
        try:
            return parse_date(v) if v else None
        except (ValueError, TypeError):
            return None
    frm = _day(args.get("frm"))
    to = _day(args.get("to"))
    if per == "today":
        return today, today, "today"
    if per == "month":
        return today.replace(day=1), today, "month"
    if per == "year":
        return today.replace(month=1, day=1), today, "year"
    if per == "7":
        return today - timedelta(days=default_days - 1), today, "last"
    if frm or to:
        start = frm or (today - timedelta(days=default_days - 1))
        end = to or today
        if end > today:
            end = today
        if start > end:
            start = end
        return start, end, "range"
    return today - timedelta(days=default_days - 1), today, "last"


def refresh_group_names(db):
    """A group's name reads the way he reads it: the level, its number inside that level, and the instructor —
    «A1 Low 1 — دينا أبو المجد». Numbers are per level in start-date order, so two groups of one level read apart.
    Called after anything that can change a group, its dates, its level, or the name of the instructor teaching it,
    so the same words show in every list, table, dropdown, filter and export."""
    rows = q("""SELECT g.id, g.level_id, l.name_en lname, t.name tname FROM groups g
                LEFT JOIN levels l ON l.id=g.level_id LEFT JOIN users t ON t.id=g.teacher_id
                ORDER BY g.level_id, COALESCE(g.start_date,''), g.id""", db=db)
    seen = {}
    for r in rows:
        seen[r["level_id"]] = seen.get(r["level_id"], 0) + 1
        head = ("%s %d" % (r["lname"], seen[r["level_id"]])) if r["lname"] else ("Group %d" % r["id"])
        name = (head + " — " + r["tname"]) if r["tname"] else head
        ex("UPDATE groups SET name=? WHERE id=? AND COALESCE(name,'')<>?", (name, r["id"], name), db=db)


def create_group(db, name, level_id, teacher_id, mode, days, start_time, end_time, capacity, start_date,
                 min_students=4, location="", online_link="", course_type="general", fmt="group", end_date=None):
    if course_type not in C.CT_KEYS:
        raise ValueError("Choose a course type.")
    if mode not in C.MODES:
        raise ValueError("Choose online or offline.")
    if fmt not in ("group", "private"):
        fmt = "group"
    if fmt == "private":
        capacity, min_students = 1, 1
    days = check_days(days)
    lvl = q("SELECT * FROM levels WHERE id=?", (level_id,), one=True, db=db)
    if not lvl:
        raise ValueError("Unknown level.")
    if start_time >= end_time:
        raise ValueError("End time must be after start time.")
    if int(capacity) < 1:
        raise ValueError("Capacity must be at least 1.")
    sd = parse_date(start_date)
    gid = ex("""INSERT INTO groups(name,level_id,teacher_id,mode,days,start_time,end_time,capacity,min_students,status,start_date,location,online_link,course_type,format,year_id)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
             (name, level_id, teacher_id or None, mode, ",".join(map(str, days)), start_time, end_time, int(capacity),
              int(min_students), "forming", start_date, location, online_link, course_type, fmt, year_id(db)), db=db)
    if teacher_id:
        # his from the first session: the group was his from the day it was opened
        ex("UPDATE groups SET teacher_from=? WHERE id=?", (start_date, gid), db=db)
    make_sessions(db, gid, lvl["lectures"], sd, days, start_time, end_time, end_date=end_date)
    promote_waitlist(db, level_id)
    refresh_group_names(db)
    return gid


def make_sessions(db, gid, count, sd, days, start_time, end_time, end_date=None):
    """The last session of a level is the level exam. A date the employee picked for the last session wins: the
    sessions before it keep the weekly rhythm, and the exam lands on his own date."""
    dates = next_dates(sd, days, count)
    if end_date and dates:
        try:
            ed = parse_date(end_date)
        except ValueError:
            ed = None
        if ed and ed != dates[-1]:
            prev = dates[-2] if count > 1 else sd
            if ed <= prev:
                raise ValueError("The last session date has to come after the session before it.")
            dates = dates[:-1] + [ed]
    for i, d in enumerate(dates, 1):
        ex("INSERT INTO sessions(group_id,number,date,start_time,end_time,kind) VALUES(?,?,?,?,?,?)",
           (gid, i, d.isoformat(), start_time, end_time, "exam" if i == count else "lecture"), db=db)


def reschedule_group(db, gid, start_date=None, start_time=None, end_time=None, days=None):
    """Regenerate sessions that have not been held yet."""
    g = q("SELECT * FROM groups WHERE id=?", (gid,), one=True, db=db)
    days = check_days(days or parse_days(g["days"]))
    held = q("SELECT COUNT(*) c FROM sessions WHERE group_id=? AND status='held'", (gid,), one=True, db=db)["c"]
    if held:
        raise ValueError("Cannot reschedule: sessions were already held.")
    start_time = start_time or g["start_time"]
    end_time = end_time or g["end_time"]
    if start_time >= end_time:
        raise ValueError("End time must be after start time.")
    sd = parse_date(start_date or g["start_date"])
    lvl = q("SELECT * FROM levels WHERE id=?", (g["level_id"],), one=True, db=db)
    ex("DELETE FROM sessions WHERE group_id=?", (gid,), db=db)
    make_sessions(db, gid, lvl["lectures"], sd, days, start_time, end_time)
    ex("UPDATE groups SET start_date=?,start_time=?,end_time=?,days=? WHERE id=?",
       (sd.isoformat(), start_time, end_time, ",".join(map(str, days)), gid), db=db)
    refresh_group_names(db)  # an earlier start date can move it up a number inside its level


# ---------- cancelling and postponing a session ----------
def _shift_tail(db, group_id, from_number, first_date, days):
    """Move every session from `from_number` on (the ones not held yet) into the free slots, starting at first_date.
    The lecture numbers never change: lecture 7 stays lecture 7, it just happens on the next scheduled day."""
    tail = q("""SELECT * FROM sessions WHERE group_id=? AND number>=? AND status='scheduled' ORDER BY number""",
             (group_id, from_number), db=db)
    moved = []
    for sess, d in zip(tail, next_dates(first_date, days, len(tail))):
        nd = d.isoformat()
        if sess["date"] != nd:
            moved.append({"number": sess["number"], "from": sess["date"], "to": nd, "id": sess["id"]})
        orig = sess["moved_from"] or ""
        if orig and orig == nd:
            keep = ""
        else:
            keep = orig or sess["date"]
        ex("UPDATE sessions SET date=?, moved_from=? WHERE id=?", (nd, keep, sess["id"]), db=db)
        ex("UPDATE one_to_ones SET date=? WHERE group_id=? AND lecture_number=? AND status='scheduled'",
           (nd, group_id, sess["number"]), db=db)
    return moved


def hold_session(db, sid, uid):
    """Takes one session out of everyone's schedule and leaves it there, waiting for the admin to defer it or compensate it."""
    s = q("SELECT * FROM sessions WHERE id=?", (sid,), one=True, db=db)
    if not s:
        raise ValueError("Session not found.")
    if s["status"] == "held":
        raise ValueError("This session already happened.")
    ex("UPDATE sessions SET on_hold=1 WHERE id=?", (sid,), db=db)


def release_session(db, sid, uid):
    s = q("SELECT * FROM sessions WHERE id=?", (sid,), one=True, db=db)
    if not s:
        raise ValueError("Session not found.")
    ex("UPDATE sessions SET on_hold=0 WHERE id=?", (sid,), db=db)


def compensate_session(db, sid, date, start_time, end_time, uid):
    """Gives the lecture once at another time. The order and the numbering do not change: the next lecture stays where it was."""
    s = q("SELECT * FROM sessions WHERE id=?", (sid,), one=True, db=db)
    if not s:
        raise ValueError("Session not found.")
    if s["status"] == "held":
        raise ValueError("This session already happened.")
    if not date or not start_time or not end_time or start_time >= end_time:
        raise ValueError("Enter a date and a valid time range.")
    clash = q("""SELECT 1 FROM sessions WHERE group_id=? AND id!=? AND date=? AND status!='cancelled' AND on_hold=0
                 AND start_time<? AND end_time>?""", (s["group_id"], sid, date, end_time, start_time), one=True, db=db)
    if clash:
        raise ValueError("There is another lecture on that date and time.")
    ex("UPDATE sessions SET date=?, start_time=?, end_time=?, on_hold=0, shift_note='compensated', moved_from=CASE WHEN moved_from='' THEN date ELSE moved_from END WHERE id=?",
       (date, start_time, end_time, sid), db=db)
    return {"from": s["date"], "to": date}


def cancel_group_session(db, session_id, reason="", user_id=None):
    """The instructor cancels: the lecture moves to the next scheduled day and every lecture after it shifts one slot,
    so the group still takes all of them and the level ends one slot later."""
    s = q("SELECT * FROM sessions WHERE id=?", (session_id,), one=True, db=db)
    if not s:
        raise ValueError("This session does not exist.")
    if s["status"] == "held":
        raise ValueError("This session was already held, it cannot be cancelled.")
    grp = q("SELECT * FROM groups WHERE id=?", (s["group_id"],), one=True, db=db)
    if not grp:
        raise ValueError("This group does not exist.")
    days = parse_days(grp["days"])
    moved = _shift_tail(db, s["group_id"], s["number"], parse_date(s["date"]) + timedelta(days=1), days)
    to_date = next((m["to"] for m in moved if m["number"] == s["number"]), s["date"])
    cid = ex("""INSERT INTO session_cancellations(session_id,group_id,scope,reason,from_date,to_date,by_user)
                VALUES(?,?,'group',?,?,?,?)""",
             (session_id, s["group_id"], (reason or "")[:200], s["date"], to_date, user_id), db=db)
    for m in members(db, s["group_id"]):
        send_message(db, m["id"], "schedule",
                     tr(m["lang"], "Session %s moved from %s to %s. The lectures after it moved with it, so you take all of them.") % (s["number"], s["date"], to_date), wa=False)
    if grp["teacher_id"]:
        send_message(db, grp["teacher_id"], "schedule",
                     tr("ar", "Session %s in %s moved from %s to %s. The lectures after it moved with it.") % (s["number"], grp["name"], s["date"], to_date), wa=False)
    # a lecture that moved is a reason to call: the student has to know, and the office has to know he knows
    for m in members(db, s["group_id"]):
        open_followup(db, m["id"], "cancelled",
                      "Postponed: %s, lecture %s moved from %s to %s." % (grp["name"], s["number"], s["date"], to_date),
                      dedupe="moved-s%d-u%d" % (session_id, m["id"]))
    return {"id": cid, "from": s["date"], "to": to_date, "moved": moved}


def undo_group_cancellation(db, cid, user_id=None):
    """Put a session back where it was and pull the lectures after it back too."""
    c = q("SELECT * FROM session_cancellations WHERE id=? AND undone=0", (cid,), one=True, db=db)
    if not c:
        raise ValueError("Nothing to undo.")
    if c["scope"] != "group":
        raise ValueError("Only a whole-session cancellation can be undone.")
    newer = q("""SELECT 1 FROM session_cancellations WHERE group_id=? AND scope='group' AND undone=0 AND id>?""",
              (c["group_id"], cid), one=True, db=db)
    if newer:
        raise ValueError("Undo the newest cancellation first.")
    grp = q("SELECT * FROM groups WHERE id=?", (c["group_id"],), one=True, db=db)
    s = q("SELECT * FROM sessions WHERE id=?", (c["session_id"],), one=True, db=db)
    moved = _shift_tail(db, c["group_id"], s["number"], parse_date(c["from_date"]), parse_days(grp["days"]))
    ex("UPDATE session_cancellations SET undone=1, undo_at=datetime('now') WHERE id=?", (cid,), db=db)
    for m in members(db, c["group_id"]):
        send_message(db, m["id"], "schedule",
                     tr(m["lang"], "Session %s is back on %s.") % (s["number"], c["from_date"]), wa=False)
    return {"moved": moved}


def cancel_student_session(db, session_id, student_id, reason="", user_id=None):
    """One student only: they are excused from this lecture and get a make-up after the group ends, so the lectures
    they have left stay honest."""
    s = q("SELECT * FROM sessions WHERE id=?", (session_id,), one=True, db=db)
    if not s:
        raise ValueError("This session does not exist.")
    if s["status"] == "held":
        raise ValueError("This session was already held. Mark the student absent instead.")
    grp = q("SELECT * FROM groups WHERE id=?", (s["group_id"],), one=True, db=db)
    ex("""INSERT INTO attendance(session_id,student_id,status,marked_by) VALUES(?,?,'excused',?)
          ON CONFLICT(session_id,student_id) DO UPDATE SET status='excused', marked_by=excluded.marked_by""",
       (session_id, student_id, user_id), db=db)
    mid = q("SELECT id FROM makeups WHERE student_id=? AND session_id=?", (student_id, session_id), one=True, db=db)
    if not mid:
        last = q("SELECT MAX(date) d FROM sessions WHERE group_id=?", (s["group_id"],), one=True, db=db)["d"] or s["date"]
        md = next_dates(parse_date(last) + timedelta(days=1), parse_days(grp["days"]), 1)[0].isoformat()
        mid = ex("""INSERT INTO makeups(student_id,group_id,session_id,lecture_number,date,start_time,end_time,note)
                    VALUES(?,?,?,?,?,?,?,?)""",
                 (student_id, s["group_id"], session_id, s["number"], md, grp["start_time"], grp["end_time"], (reason or "")[:200]), db=db)
        ex("""INSERT INTO session_cancellations(session_id,group_id,scope,student_id,reason,from_date,to_date,by_user)
              VALUES(?,?,'student',?,?,?,?,?)""",
           (session_id, s["group_id"], student_id, (reason or "")[:200], s["date"], md, user_id), db=db)
        send_message(db, student_id, "schedule",
                     tr("ar", "You are excused from session %s on %s. A make-up session is booked for you on %s.") % (s["number"], s["date"], md), wa=False)
        # the instructor who teaches that group carries the make-up, so he hears about it too and the notice opens the list
        if grp["teacher_id"]:
            sname = q("SELECT name FROM users WHERE id=?", (student_id,), one=True, db=db)
            send_message(db, grp["teacher_id"], "compensatory",
                         tr("ar", "A make-up lecture was booked for %s in %s on %s.") % (
                             (sname["name"] if sname else ""), grp["name"], md),
                         link="/admin/private", wa=False)
    open_followup(db, student_id, "cancelled",
                  "Missed a lecture: %s, lecture %s on %s. A make-up is booked." % (grp["name"], s["number"], s["date"]),
                  dedupe="missed-s%d-u%d" % (session_id, student_id))
    return {"makeup_id": mid, "session_number": s["number"], "from": s["date"]}


def set_makeup(db, mid, action, date=None, user_id=None):
    m = q("SELECT * FROM makeups WHERE id=?", (mid,), one=True, db=db)
    if not m:
        raise ValueError("This make-up session does not exist.")
    if action in ("done", "missed", "scheduled"):
        ex("UPDATE makeups SET status=? WHERE id=?", (action, mid), db=db)
    if date:
        ex("UPDATE makeups SET date=? WHERE id=?", (date, mid), db=db)
        send_message(db, m["student_id"], "schedule",
                     tr("ar", "Your make-up session is now on %s.") % date, wa=False)


def group_cancellations(db, group_id):
    return q("""SELECT c.*, s.number snum, u.name sname FROM session_cancellations c
                JOIN sessions s ON s.id=c.session_id LEFT JOIN users u ON u.id=c.student_id
                WHERE c.group_id=? ORDER BY c.id DESC LIMIT 20""", (group_id,), db=db)


def group_makeups(db, group_id):
    return q("""SELECT m.*, u.name sname FROM makeups m JOIN users u ON u.id=m.student_id
                WHERE m.group_id=? ORDER BY m.date, m.lecture_number""", (group_id,), db=db)


def student_makeups(db, student_id):
    return q("""SELECT m.*, g.name gname FROM makeups m JOIN groups g ON g.id=m.group_id
                WHERE m.student_id=? ORDER BY m.date""", (student_id,), db=db)


def members(db, gid):
    return q("""SELECT u.*, e.id eid, e.status estatus FROM enrollments e JOIN users u ON u.id=e.student_id
                WHERE e.group_id=? AND e.status='active' ORDER BY u.name""", (gid,), db=db)


def seats_used(db, gid):
    return q("SELECT COUNT(*) c FROM enrollments WHERE group_id=? AND status='active'", (gid,), one=True, db=db)["c"]


def held_count(db, gid):
    return q("SELECT COUNT(*) c FROM sessions WHERE group_id=? AND status='held'", (gid,), one=True, db=db)["c"]


# ---------- what was sold, what is paid, what is still owed ----------
def level_price(db, level_id, n=1):
    """The price of the package he sells: 1 level 1100, 2 levels 1600, 3 levels 2100 (the academy's own table).
    Falls back to the level prices added up if a package is not set."""
    n = max(1, int(n or 1))
    from . import prices as P
    v = P.current(db, "package:%d" % n)
    if v:
        return v
    row = q("SELECT price FROM packages WHERE levels=?", (n,), one=True, db=db)
    if row and row["price"]:
        return row["price"]
    lvl = q("SELECT number FROM levels WHERE id=?", (level_id,), one=True, db=db)
    if not lvl:
        return 0
    return sum(r["price"] for r in q("SELECT price FROM levels WHERE number>=? ORDER BY number LIMIT ?", (lvl["number"], n), db=db))


def enrollment_money(db, eid):
    # cached for the request: one page asks for the same enrollment many times, and every write clears it
    try:
        from flask import g as _g
        cache = getattr(_g, "_enr_money", None)
        if cache is not None and eid in cache:
            return cache[eid]
    except Exception:
        cache = None
    e = q("SELECT * FROM enrollments WHERE id=?", (eid,), one=True, db=db)
    if not e:
        return {"price": 0, "discount": 0, "net": 0, "paid": 0, "balance": 0}
    # what he paid is what the payments say, less the cash we handed back. The payment and the refund both stay in
    # the history as they happened; the account is the net of them. A credit refund never left the academy, so it
    # stays in student_credits and moves nothing here.
    paid = q("SELECT COALESCE(SUM(amount),0) s FROM payments WHERE enrollment_id=? AND status='approved'", (eid,), one=True, db=db)["s"]
    refunded = q("""SELECT COALESCE(SUM(amount),0) s FROM refunds
                    WHERE enrollment_id=? AND kind='cash' AND status='confirmed'""", (eid,), one=True, db=db)["s"]
    paid = max(0, paid - refunded)
    credit = e["credit"] if "credit" in e.keys() else 0
    net = max(0, (e["price"] or 0) - (e["discount"] or 0) - (credit or 0))
    out = {"price": e["price"] or 0, "discount": e["discount"] or 0, "credit": credit or 0, "net": net,
           "paid": paid, "refunded": refunded, "balance": max(0, net - paid)}
    try:
        from flask import g as _g
        if getattr(_g, "_enr_money", None) is None:
            _g._enr_money = {}
        _g._enr_money[eid] = out
    except Exception:
        pass
    return out


def enrollment_money_map(db, eids):
    """The same numbers enrollment_money gives, for many enrollments at once: three queries for the whole page
    instead of three per row. A payment list of 114 rows used to be 342 queries on its own."""
    eids = sorted({int(e) for e in eids if e})
    if not eids:
        return {}
    marks = ",".join("?" * len(eids))
    args = tuple(eids)
    rows = {r["id"]: r for r in q("SELECT * FROM enrollments WHERE id IN (%s)" % marks, args, db=db)}
    paid = {r["eid"]: r["s"] for r in q("""SELECT enrollment_id eid, COALESCE(SUM(amount),0) s FROM payments
                                           WHERE status='approved' AND enrollment_id IN (%s) GROUP BY enrollment_id""" % marks, args, db=db)}
    out = {}
    for eid in eids:
        e = rows.get(eid)
        if not e:
            out[eid] = {"price": 0, "discount": 0, "credit": 0, "net": 0, "paid": 0, "balance": 0}
            continue
        credit = e["credit"] if "credit" in e.keys() else 0
        net = max(0, (e["price"] or 0) - (e["discount"] or 0) - (credit or 0))
        p_ = paid.get(eid, 0)
        out[eid] = {"price": e["price"] or 0, "discount": e["discount"] or 0, "credit": credit or 0,
                    "net": net, "paid": p_, "balance": max(0, net - p_)}
    return out


def credit_balance(db, student_id):
    """What the student has with us as credit, not tied to one enrollment."""
    return q("SELECT COALESCE(SUM(remaining),0) s FROM student_credits WHERE student_id=?", (student_id,), one=True, db=db)["s"]


def refund(db, student_id, enrollment_id, amount, kind, method, reason, user_id=None, day=None):
    """Money back to the student, or kept as credit with the academy. It is its own record and it is never erased:
    the payment stays, the refund stays under it. A cash refund comes off what he has paid, so the account and what
    he still owes move by it; a credit refund stays with the academy as credit, so it moves neither."""
    amount = check_money(amount)
    if kind not in ("cash", "credit"):
        raise ValueError("Choose cash or credit.")
    if method not in METHODS:
        raise ValueError("Invalid method.")
    paid = q("SELECT COALESCE(SUM(amount),0) s FROM payments WHERE enrollment_id=? AND status='approved'",
             (enrollment_id,), one=True, db=db)["s"] if enrollment_id else 0
    # a refund waiting for its confirmation already claims that money, so it counts here: nothing is refunded twice
    already = q("SELECT COALESCE(SUM(amount),0) s FROM refunds WHERE enrollment_id=? AND status!='rejected'",
                (enrollment_id,), one=True, db=db)["s"] if enrollment_id else 0
    if enrollment_id and amount > max(0, paid - already):
        raise ValueError("A refund cannot be more than what was actually paid.")
    # it is saved as pending: it shows in the history at once and changes no figure until somebody confirms it
    rid = ex("""INSERT INTO refunds(student_id,enrollment_id,amount,kind,method,reason,by_user,date,status,year_id)
                VALUES(?,?,?,?,?,?,?,?,'pending',?)""",
             (student_id, enrollment_id, amount, kind, method, reason, user_id, day or today().isoformat(),
              year_id(db)), db=db)
    if kind == "credit":
        ex("INSERT INTO student_credits(student_id,amount,remaining,reason,by_user) VALUES(?,?,?,?,?)",
           (student_id, amount, amount, reason, user_id), db=db)
    from .db import audit
    audit(user_id, "refund", "%s %s %s %s" % (student_id, amount, kind, reason or ""), db=db)
    return rid


def review_refund(db, rid, confirm, user_id):
    """The accountant or the owner confirms a refund, or rejects it. Confirmed money is out of the account; a rejected
    refund stays in the history as rejected and moves nothing."""
    r = q("SELECT * FROM refunds WHERE id=?", (rid,), one=True, db=db)
    if not r:
        raise ValueError("This refund does not exist.")
    if (r["status"] or "pending") != "pending":
        raise ValueError("This refund has already been decided.")
    ex("UPDATE refunds SET status=?, reviewed_by=?, reviewed_at=? WHERE id=?",
       ("confirmed" if confirm else "rejected", user_id, now(), rid), db=db)
    from .db import audit
    audit(user_id, "refund_" + ("confirmed" if confirm else "rejected"), str(rid), db=db)


def _receipt_ranges(pays):
    """Where each approved payment sits in the money that has come in, in the order it came, with its receipt number.
    A payment with no number still moves the money, it just cannot name a receipt."""
    out, at = [], 0
    for p in pays:
        amt = p["amount"] or 0
        if amt <= 0:
            continue
        no = (p["receipt_no"] or "").strip()
        if no:
            out.append((at, at + amt, no))
        at += amt
    return out


def _receipts_in(ranges, start, end):
    """The receipt numbers of the payments that paid the part of the plan between start and end."""
    if end <= start:
        return []
    seen, out = set(), []
    for s, e, no in ranges:
        if s < end and e > start and no not in seen:
            seen.add(no)
            out.append(no)
    return out


def installments_for(db, eid):
    """Each installment is settled out of the approved payments in order, so the money lives in one place only."""
    rows = q("SELECT * FROM installments WHERE enrollment_id=? ORDER BY position", (eid,), db=db)
    paid = enrollment_money(db, eid)["paid"]
    # the receipts ride with the money: an installment names the receipt numbers of the payments that covered it
    covers = _receipt_ranges(q("""SELECT amount, receipt_no FROM payments
                                  WHERE enrollment_id=? AND status='approved'
                                  ORDER BY COALESCE(paid_at,''), id""", (eid,), db=db))
    out, cum = [], 0
    t = today().isoformat()
    for r in rows:
        before, cum = cum, cum + r["amount"]
        covered = max(0, min(r["amount"], paid - before))
        if covered >= r["amount"]:
            state = "paid"
        elif r["due_date"] < t:
            state = "late"
        else:
            state = "due"
        out.append(dict(r, paid_part=covered, left=r["amount"] - covered, state=state,
                        days_late=(parse_date(t) - parse_date(r["due_date"])).days if state == "late" else 0,
                        receipts=_receipts_in(covers, before, before + covered)))
    return out


def installments_map(db, eids, money=None):
    """installments_for for a whole page at once: one query for the installments and the batched money, instead of
    two queries per row."""
    eids = sorted({int(e) for e in eids if e})
    if not eids:
        return {}
    marks = ",".join("?" * len(eids))
    rows = q("SELECT * FROM installments WHERE enrollment_id IN (%s) ORDER BY enrollment_id, position" % marks,
             tuple(eids), db=db)
    money = money if money is not None else enrollment_money_map(db, eids)
    pays = q("""SELECT enrollment_id, amount, receipt_no FROM payments
                WHERE status='approved' AND enrollment_id IN (%s)
                ORDER BY enrollment_id, COALESCE(paid_at,''), id""" % marks, tuple(eids), db=db)
    covers = {}
    for p in pays:
        covers.setdefault(p["enrollment_id"], []).append(p)
    covers = {e: _receipt_ranges(v) for e, v in covers.items()}
    t = today().isoformat()
    out = {e: [] for e in eids}
    cum = {e: 0 for e in eids}
    for r in rows:
        eid = r["enrollment_id"]
        paid = money.get(eid, {}).get("paid", 0)
        before = cum.get(eid, 0)
        cum[eid] = before + r["amount"]
        covered = max(0, min(r["amount"], paid - before))
        if covered >= r["amount"]:
            state = "paid"
        elif r["due_date"] < t:
            state = "late"
        else:
            state = "due"
        out.setdefault(eid, []).append(dict(r, paid_part=covered, left=r["amount"] - covered, state=state,
                                            days_late=(parse_date(t) - parse_date(r["due_date"])).days if state == "late" else 0,
                                            receipts=_receipts_in(covers.get(eid, []), before, before + covered)))
    return out


def plan_installments(db, eid, parts=1, first_due=None, schedule=None, down=0):
    """Split what is still owed into equal installments, one every 30 days from the first due date.
    A schedule the desk wrote itself wins: each row carries its own date and amount, and the down payment is money
    taken at the desk, so it is never one of the rows."""
    m = enrollment_money(db, eid)
    ex("DELETE FROM installments WHERE enrollment_id=?", (eid,), db=db)
    if schedule:
        for i, (due, amount) in enumerate(schedule, 1):
            ex("INSERT INTO installments(enrollment_id,position,due_date,amount) VALUES(?,?,?,?)",
               (eid, i, due, int(amount or 0)), db=db)
        return installments_for(db, eid)
    total = max(0, m["net"] - (down or 0))
    if total <= 0:
        return []
    parts = max(1, min(5, int(parts or 1)))
    first = parse_date(first_due or today().isoformat())
    share = total // parts
    for i in range(parts):
        amount = share if i < parts - 1 else total - share * (parts - 1)
        ex("INSERT INTO installments(enrollment_id,position,due_date,amount) VALUES(?,?,?,?)",
           (eid, i + 1, (first + timedelta(days=30 * i)).isoformat(), amount), db=db)
    return installments_for(db, eid)


APPROVERS = ("owner", "management")


def set_enrollment_plan(db, eid, levels_n=1, price=None, discount=0, parts=1, first_due=None,
                        reason="", user=None, down=0, schedule=None):
    """A discount needs a reason, and only the owner or management approves it. Anyone else's discount waits."""
    e = q("SELECT * FROM enrollments WHERE id=?", (eid,), one=True, db=db)
    if not e:
        raise ValueError("This enrollment does not exist.")
    levels_n = max(1, min(12, int(levels_n or 1)))
    auto = level_price(db, e["level_id"], levels_n)
    total = check_money(price, allow_zero=True) or auto
    disc = check_money(discount, allow_zero=True)
    if disc and not (reason or "").strip():
        raise ValueError("Write the reason for the discount.")
    approver, approved_at = None, ""
    role = (user or {}).get("role") if isinstance(user, dict) else None
    if disc and role in APPROVERS:
        approver, approved_at = (user or {}).get("id"), now()
    ex("""UPDATE enrollments SET package_levels=?, price=?, discount=?, discount_reason=?,
          discount_approved_by=?, discount_approved_at=? WHERE id=?""",
       (levels_n, total, disc, (reason or "").strip(), approver, approved_at, eid), db=db)
    from .db import audit
    if disc:
        audit((user or {}).get("id") if isinstance(user, dict) else None, "discount_set",
              "%s %s %s %s" % (eid, disc, "approved" if approver else "waiting", (reason or "").strip()), db=db)
    return plan_installments(db, eid, parts, first_due, schedule=schedule, down=down)


def approve_discount(db, eid, user_id):
    e = q("SELECT * FROM enrollments WHERE id=?", (eid,), one=True, db=db)
    if not e:
        raise ValueError("This enrollment does not exist.")
    if not (e["discount"] or 0):
        raise ValueError("There is no discount on this enrollment.")
    ex("UPDATE enrollments SET discount_approved_by=?, discount_approved_at=? WHERE id=?", (user_id, now(), eid), db=db)
    from .db import audit
    audit(user_id, "discount_approved", "%s %s" % (eid, e["discount"]), db=db)


def balance_of_student(db, student_id):
    """What the student still owes on their open enrollments."""
    rows = q("""SELECT id FROM enrollments WHERE student_id=? AND status IN ('active','pending_payment','waitlist')""",
             (student_id,), db=db)
    return sum(enrollment_money(db, r["id"])["balance"] for r in rows)


def lateness_bucket(days):
    """The slice a single instalment falls in. Boundaries are inclusive at the top of each slice: 30 days is still
    the first month, 31 is the second."""
    if days > 90:
        return "91+"
    if days > 60:
        return "61-90"
    if days > 30:
        return "31-60"
    if days > 0:
        return "1-30"
    return "not_due"


def receivables(db, only="all", term="", group="", a="", b=""):
    """Who owes money, how much, and for how long. only = all | late | due.
    term matches a student name or the digits of a phone. group narrows it to one group. A period (a, b) keeps only
    the money whose installment falls due inside it, so the same page answers "who owes me in December"."""
    sql = """SELECT e.id eid, e.price, e.discount, e.package_levels, u.id sid, u.name, u.phone, l.number lnum, g.name gname,
                       (SELECT COALESCE(SUM(p.amount),0) FROM payments p WHERE p.enrollment_id=e.id AND p.status='approved')
                       - (SELECT COALESCE(SUM(r.amount),0) FROM refunds r
                          WHERE r.enrollment_id=e.id AND r.kind='cash' AND r.status='confirmed') paid
                FROM enrollments e JOIN users u ON u.id=e.student_id JOIN levels l ON l.id=e.level_id
                LEFT JOIN groups g ON g.id=e.group_id
                WHERE e.status IN ('active','pending_payment','waitlist')"""
    args = []
    if group:
        sql += " AND g.id=?"
        args.append(group)
    rows = q(sql, tuple(args), db=db)
    want = (term or "").strip().lower()
    want_digits = "".join(ch for ch in want if ch.isdigit())
    out = []
    mm = enrollment_money_map(db, [r["eid"] for r in rows])
    im = installments_map(db, [r["eid"] for r in rows], mm)
    for r in rows:
        if want:
            name_hit = want in (r["name"] or "").lower()
            phone_digits = "".join(ch for ch in (r["phone"] or "") if ch.isdigit())
            if not (name_hit or (want_digits and want_digits in phone_digits)):
                continue
        net = max(0, (r["price"] or 0) - (r["discount"] or 0))
        bal = max(0, net - (r["paid"] or 0))
        if bal <= 0:
            continue
        inst = im.get(r["eid"], [])
        open_inst = [i for i in inst if i["state"] in ("late", "due")]
        if a or b:
            # the period asks a different question: what falls due inside it, not the whole outstanding balance
            open_inst = [i for i in open_inst
                         if (not a or i["due_date"] >= a) and (not b or i["due_date"] <= b)]
            if not open_inst:
                continue
            bal = sum(i["left"] for i in open_inst)
        late = [i for i in open_inst if i["state"] == "late"]
        days = max([i["days_late"] for i in late], default=0)
        bucket = lateness_bucket(days)
        # every late instalment counts on its own: a man with two of them is in two slices, and each slice carries
        # the money that is actually late in it, not his whole balance
        late_list = [dict(due=i["due_date"], amount=i["amount"], left=i["left"], days=i["days_late"],
                          position=i["position"], bucket=lateness_bucket(i["days_late"])) for i in late]
        late_list.sort(key=lambda x: -x["days"])
        out.append(dict(r, net=net, balance=bal, next_due=(open_inst[0]["due_date"] if open_inst else ""),
                        days_late=days, bucket=bucket, parts=len(inst), late_list=late_list,
                        late_count=len(late_list), late_money=sum(x["left"] for x in late_list)))
    if only == "late":
        out = [r for r in out if r["days_late"] > 0]
    elif only == "due":
        out = [r for r in out if r["days_late"] == 0]
    out.sort(key=lambda x: (-x["days_late"], -x["balance"]))
    return out


def enrollment_paid(db, eid):
    e = q("SELECT * FROM enrollments WHERE id=?", (eid,), one=True, db=db)
    lvl = q("SELECT price FROM levels WHERE id=?", (e["level_id"],), one=True, db=db)
    s = q("SELECT COALESCE(SUM(amount),0) s FROM payments WHERE enrollment_id=? AND status='approved'", (eid,), one=True, db=db)["s"]
    return s >= lvl["price"] and lvl["price"] >= 0 and (s > 0 or lvl["price"] == 0)


def payment_state(db, eid):
    if enrollment_paid(db, eid):
        return "paid"
    p = q("SELECT 1 FROM payments WHERE enrollment_id=? AND status='pending'", (eid,), one=True, db=db)
    return "pending" if p else "unpaid"


def payment_states(db, eids):
    """payment_state for a whole page in three queries: a student page used to ask three questions per enrollment."""
    eids = sorted({int(e) for e in eids if e})
    if not eids:
        return {}
    marks = ",".join("?" * len(eids))
    args = tuple(eids)
    prices = {r["id"]: (r["price"] or 0) for r in q("""SELECT e.id, l.price FROM enrollments e
                                                      LEFT JOIN levels l ON l.id=e.level_id WHERE e.id IN (%s)""" % marks, args, db=db)}
    paid = {r["enrollment_id"]: r["s"] for r in q("""SELECT enrollment_id, COALESCE(SUM(amount),0) s FROM payments
                                                     WHERE status='approved' AND enrollment_id IN (%s) GROUP BY enrollment_id""" % marks, args, db=db)}
    pending = {r["enrollment_id"] for r in q("SELECT DISTINCT enrollment_id FROM payments WHERE status='pending' AND enrollment_id IN (%s)" % marks, args, db=db)}
    out = {}
    for eid in eids:
        price = prices.get(eid, 0)
        s = paid.get(eid, 0)
        if s >= price and price >= 0 and (s > 0 or price == 0):
            out[eid] = "paid"
        else:
            out[eid] = "pending" if eid in pending else "unpaid"
    return out


def enroll(db, student_id, level_id, created_by=None):
    """Registrations record who entered them, so "what each person did today" is complete."""
    ex_ = q("SELECT id FROM enrollments WHERE student_id=? AND level_id=? AND status IN ('pending_payment','waitlist','active')",
            (student_id, level_id), one=True, db=db)
    if ex_:
        return ex_["id"]
    eid = ex("INSERT INTO enrollments(student_id,level_id,status,created_by,year_id) VALUES(?,?,'pending_payment',?,?)",
             (student_id, level_id, created_by, year_id(db)), db=db)
    apply_placement_credit(db, student_id, eid, created_by)
    return eid


def apply_placement_credit(db, student_id, eid, user_id=None):
    """A placement fee marked «تتخصم من الاشتراك» comes off this enrollment once, and the movement log says so."""
    rows = q("""SELECT * FROM payments WHERE student_id=? AND enrollment_id IS NULL AND status='approved'
                AND credit_package=1 AND credit_applied=0""", (student_id,), db=db)
    total = 0
    for r in rows:
        total += r["amount"]
        ex("UPDATE payments SET credit_applied=? WHERE id=?", (eid, r["id"]), db=db)
    if total:
        ex("UPDATE enrollments SET credit=COALESCE(credit,0)+? WHERE id=?", (total, eid), db=db)
        from .db import audit
        audit(user_id, "placement_credit", "%s -> enrollment %s %s" % (student_id, eid, total), db=db)
    return total


def first_session_date(db, gid, after=None):
    """The first session a student actually attends. A student who joins a group that has already started does
    not begin at the group's first lecture: he begins at the first one that falls on or after the day he booked,
    and a session that has already begun today does not count."""
    day = after or today().isoformat()
    now_hm = now().strftime("%H:%M")  # the academy's own clock, the same one the sessions are typed in
    for r in q("SELECT date, start_time FROM sessions WHERE group_id=? AND date>=? ORDER BY date, start_time",
               (gid, day), db=db):
        if r["date"] > today().isoformat() or (r["start_time"] or "00:00") > now_hm:
            return r["date"]
    return None


def nice_day(day, lang="ar"):
    """A date the way the reader writes it: dd/mm/yyyy in Arabic, mm/dd/yyyy in English."""
    try:
        d = parse_date(day)
    except ValueError:
        return day or ""
    return d.strftime("%d/%m/%Y" if (lang or "ar") == "ar" else "%m/%d/%Y")


def welcome_first(db, student_id, gid, eid, gname, link=""):
    """The welcome names the day he actually starts: the first session after he booked, never the group's
    first lecture when the group was already running."""
    u = q("SELECT lang FROM users WHERE id=?", (student_id,), one=True, db=db)
    first = first_session_date(db, gid, booking_day(db, eid))
    if first:
        return send_message(db, student_id, "welcome", "Welcome to %s! Your first session is on %s.",
                            dedupe="enr%d-welcome" % eid,
                            args=(gname, nice_day(first, u["lang"] if u else "ar")), link=link)
    return send_message(db, student_id, "welcome", "Welcome to %s! The office will set your first session.",
                        dedupe="enr%d-welcome" % eid, args=(gname,), link=link)


def booking_day(db, eid, e=None):
    """The day the student booked, which is the floor for his first lecture."""
    b = q("SELECT booked_at FROM bookings WHERE enrollment_id=? ORDER BY id DESC LIMIT 1", (eid,), one=True, db=db)
    if b and b["booked_at"]:
        return b["booked_at"]
    e = e or q("SELECT * FROM enrollments WHERE id=?", (eid,), one=True, db=db)
    return (e["created_at"] or "")[:10] if e else today().isoformat()


def find_group_for(db, level_id):
    # only a group that has not started yet: a student who is paid and has no group goes into a group that is
    # still forming. A group that already started is the office's own call, never an automatic one.
    rows = q("""SELECT g.*, (SELECT COUNT(*) FROM enrollments e WHERE e.group_id=g.id AND e.status='active') used
                FROM groups g WHERE g.level_id=? AND g.status='forming'
                AND (SELECT COUNT(*) FROM sessions s WHERE s.group_id=g.id AND s.status='held')=0
                ORDER BY g.start_date""", (level_id,), db=db)
    rows = [r for r in rows if r["used"] < r["capacity"]]
    rows.sort(key=lambda r: (-r["used"], r["start_date"]))  # fill the fullest group first
    return rows[0] if rows else None


def process_enrollment(db, eid):
    """If paid, seat the student in a group of that level, otherwise put them on the waitlist."""
    e = q("SELECT * FROM enrollments WHERE id=?", (eid,), one=True, db=db)
    if not e or e["status"] not in ("pending_payment", "waitlist"):
        return e["status"] if e else None
    if not enrollment_paid(db, eid):
        return e["status"]
    g = find_group_for(db, e["level_id"])
    if g:
        ex("UPDATE enrollments SET group_id=?, status='active', source=COALESCE(source,'auto') WHERE id=?", (g["id"], eid), db=db)
        ex("UPDATE students SET level_id=? WHERE user_id=?", (e["level_id"], e["student_id"]), db=db)
        resolve_followups(db, e["student_id"], ("unpaid", "renewal"))
        welcome_first(db, e["student_id"], g["id"], eid, g["name"])
        return "active"
    ex("UPDATE enrollments SET status='waitlist' WHERE id=?", (eid,), db=db)
    return "waitlist"


def promote_waitlist(db, level_id=None):
    sql = "SELECT id FROM enrollments WHERE status IN ('waitlist','pending_payment')"
    args = ()
    if level_id:
        sql += " AND level_id=?"
        args = (level_id,)
    n = 0
    for r in q(sql + " ORDER BY created_at, id", args, db=db):
        if process_enrollment(db, r["id"]) == "active":
            n += 1
    return n


MAX_MONEY = 1000000   # one payment, refund, expense or price above a million EGP is a typo, not money


def check_money(value, allow_zero=False):
    """Every money field goes through here: a whole number, not negative, not absurd. Returns the number."""
    try:
        n = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError("Enter a number.")
    if n < 0:
        raise ValueError("The amount cannot be negative.")
    if n == 0 and not allow_zero:
        raise ValueError("Enter an amount.")
    if n > MAX_MONEY:
        raise ValueError("That amount is too large. The most this field accepts is 1,000,000.")
    return n


def add_payment(db, student_id, enrollment_id, amount, method, status="approved", reference="", proof="", user_id=None,
                paid_at=None, note="", receipt_no="", channel="desk"):
    if method not in METHODS:
        raise ValueError("Invalid method.")
    amount = check_money(amount)
    pid = ex("""INSERT INTO payments(enrollment_id,student_id,amount,method,status,reference,proof_file,note,paid_at,reviewed_by,
                                    receipt_no,channel,recorded_by,year_id)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
             (enrollment_id, student_id, amount, method, status, reference, proof, note,
              paid_at or today().isoformat(), user_id if status != "pending" else None,
              receipt_no, channel, user_id, year_id(db)), db=db)
    if status == "approved" and enrollment_id:
        process_enrollment(db, enrollment_id)
    return pid


def review_payment(db, pid, approve, user_id):
    p = q("SELECT * FROM payments WHERE id=?", (pid,), one=True, db=db)
    if not p or p["status"] != "pending":
        raise ValueError("Payment is not pending.")
    ex("UPDATE payments SET status=?, reviewed_by=? WHERE id=?", ("approved" if approve else "rejected", user_id, pid), db=db)
    if approve and p["enrollment_id"]:
        process_enrollment(db, p["enrollment_id"])
    audit(user_id, "payment_" + ("approved" if approve else "rejected"), str(pid), db=db)


def drop_enrollment(db, eid):
    e = q("SELECT * FROM enrollments WHERE id=?", (eid,), one=True, db=db)
    ex("UPDATE enrollments SET status='dropped', group_id=NULL WHERE id=?", (eid,), db=db)
    promote_waitlist(db, e["level_id"])


def move_to_group(db, eid, gid):
    e = q("SELECT * FROM enrollments WHERE id=?", (eid,), one=True, db=db)
    g = q("SELECT * FROM groups WHERE id=?", (gid,), one=True, db=db)
    if g["level_id"] != e["level_id"]:
        raise ValueError("Group level does not match the student's level.")
    if g["status"] not in ("forming", "active"):
        raise ValueError("Group is closed.")
    if seats_used(db, gid) >= g["capacity"] and e["group_id"] != gid:
        raise ValueError("Group is full.")
    ex("UPDATE enrollments SET group_id=?, status='active' WHERE id=?", (gid, eid), db=db)


def add_student_to_group(db, student_id, gid, force=False):
    """Admin puts a student in a group directly (found by phone). The student's level must match unless forced."""
    g = q("SELECT * FROM groups WHERE id=?", (gid,), one=True, db=db)
    if not g:
        raise ValueError("Group not found.")
    if g["status"] not in ("forming", "active"):
        raise ValueError("Group is closed.")
    if q("SELECT 1 FROM enrollments WHERE student_id=? AND group_id=? AND status='active'", (student_id, gid), one=True, db=db):
        raise ValueError("This student is already in the group.")
    if seats_used(db, gid) >= g["capacity"]:
        raise ValueError("Group is full.")
    st = q("SELECT * FROM students WHERE user_id=?", (student_id,), one=True, db=db)
    if not st:
        raise ValueError("Student not found.")
    if not force and st["level_id"] and st["level_id"] != g["level_id"]:
        raise ValueError("Group level does not match the student's level.")
    eid = enroll(db, student_id, g["level_id"])
    ex("UPDATE enrollments SET group_id=?, status='active', source='manual' WHERE id=?", (gid, eid), db=db)
    ex("UPDATE students SET level_id=?, stage='placed' WHERE user_id=?", (g["level_id"], student_id), db=db)
    resolve_followups(db, student_id, ("placement",))
    welcome_first(db, student_id, gid, eid, g["name"], link="/student")
    return eid


ONE_TO_ONE_LECTURES = (3, 8)


def ensure_one_to_ones(db, student_id, group_id):
    """Every student gets two one-to-one meetings per group: right after lecture 3 and after lecture 8."""
    g = q("SELECT * FROM groups WHERE id=?", (group_id,), one=True, db=db)
    if not g:
        return []
    by_num = {r["number"]: r for r in q("SELECT * FROM sessions WHERE group_id=? ORDER BY number", (group_id,), db=db)}
    made = []
    for slot, num in enumerate(ONE_TO_ONE_LECTURES, 1):
        if q("SELECT 1 FROM one_to_ones WHERE student_id=? AND group_id=? AND slot=?", (student_id, group_id, slot), one=True, db=db):
            continue
        s = by_num.get(num)
        date = (s["date"] if s else g["start_date"]) or today().isoformat()
        start = (s["end_time"] if s else g["end_time"]) or ""
        ex("INSERT INTO one_to_ones(student_id,group_id,teacher_id,slot,lecture_number,date,start_time) VALUES(?,?,?,?,?,?,?)",
           (student_id, group_id, g["teacher_id"], slot, num, date, start), db=db)
        made.append(slot)
    return made


def ensure_all_one_to_ones(db):
    """Every student in a running group gets their two meetings without anyone opening the page first, so the
    reminders go out on their own."""
    made = 0
    # only the enrollments that are short of their two meetings: once everyone has theirs, a run touches nothing
    for e in q("""SELECT e.student_id, e.group_id FROM enrollments e JOIN groups g ON g.id=e.group_id
                  WHERE e.status='active' AND g.status IN ('forming','active')
                    AND (SELECT COUNT(*) FROM one_to_ones o
                         WHERE o.student_id=e.student_id AND o.group_id=e.group_id) < 2""", db=db):
        made += len(ensure_one_to_ones(db, e["student_id"], e["group_id"]))
    return made


def is_demo_email(email):
    return (email or "").lower().endswith("@" + DEMO_DOMAIN)


def one_to_one_reminders(db, at=None):
    """Twice per one-to-one meeting: a day before it, and an hour before it. The instructor and the student both get
    the reminder; the rest of the group is not bothered. Demo students never ping a real person: while the demo data
    is on the platform those meetings are skipped unless the academy switches demo notifications on."""
    at = at or now()
    sent = 0
    demo_on = get_setting("notify_demo", "0", db=db) == "1"
    horizon = (at + timedelta(hours=25)).strftime("%Y-%m-%d")
    for m in q("""SELECT o.*, g.name gname, u.name sname, u.email semail, t.email temail
                  FROM one_to_ones o JOIN groups g ON g.id=o.group_id
                  JOIN users u ON u.id=o.student_id
                  LEFT JOIN users t ON t.id=o.teacher_id
                  WHERE o.status='scheduled' AND o.date>=? AND o.date<=?""",
               (at.strftime("%Y-%m-%d"), horizon), db=db):
        try:
            start = datetime.strptime(m["date"] + " " + (m["start_time"] or "00:00"), "%Y-%m-%d %H:%M")
        except ValueError:
            continue
        if not demo_on and (is_demo_email(m["semail"]) or is_demo_email(m["temail"])):
            continue
        delta = (start - at).total_seconds() / 3600
        soon = 0 < delta <= 1.05
        tomorrow = 1.05 < delta <= 24.5
        if not (soon or tomorrow):
            continue
        if m["teacher_id"]:
            if soon:
                ok = send_message(db, m["teacher_id"], "one_to_one_teacher",
                                  "One-to-one meeting with %s in an hour at %s.",
                                  dedupe="o2o-t%d-h1" % m["id"], args=(m["sname"], m["start_time"]),
                                  link="/teacher/students/%d" % m["student_id"])
            else:
                ok = send_message(db, m["teacher_id"], "one_to_one_teacher",
                                  "One-to-one meeting with %s tomorrow at %s.",
                                  dedupe="o2o-t%d" % m["id"], args=(m["sname"], m["start_time"]),
                                  link="/teacher/students/%d" % m["student_id"])
            if ok:
                sent += 1
        if soon:
            ok = send_message(db, m["student_id"], "one_to_one_student",
                              "One-to-one meeting with the instructor in an hour at %s (%s).",
                              dedupe="o2o-s%d-h1" % m["id"], args=(m["start_time"], m["gname"]),
                              link="/student/evaluations")
        else:
            ok = send_message(db, m["student_id"], "one_to_one_student",
                              "One-to-one meeting with the instructor tomorrow at %s (%s).",
                              dedupe="o2o-g%d-u%d" % (m["id"], m["student_id"]), args=(m["start_time"], m["gname"]),
                              link="/student/evaluations")
        if ok:
            sent += 1
    return sent


def owners_exist(db):
    return bool(q("SELECT 1 FROM users WHERE role='owner' LIMIT 1", one=True, db=db))


def find_student_by_phone(db, phone):
    d = norm_phone(phone)
    if len(d) < 6:
        return []
    return q("""SELECT u.*, s.level_id FROM users u JOIN students s ON s.user_id=u.id
                WHERE u.role='student' AND u.active=1 AND (u.phone=? OR u.phone LIKE ?) ORDER BY u.name LIMIT 8""", (d, "%" + d), db=db)


def norm_phone(p):
    d = "".join(ch for ch in (p or "") if ch.isdigit())
    if d.startswith("0020"):
        d = "0" + d[4:]
    elif d.startswith("20") and len(d) == 12:
        d = "0" + d[2:]
    return d


def activate_due_groups(db):
    n = 0
    for g in q("SELECT * FROM groups WHERE status='forming' AND start_date<=?", (today().isoformat(),), db=db):
        if seats_used(db, g["id"]) >= g["min_students"]:
            ex("UPDATE groups SET status='active' WHERE id=?", (g["id"],), db=db)
            n += 1
    return n


PAYOUT_LECTURES = 10
PAYOUT_GROUP_HOURS = 2.0
PAYOUT_PRIVATE_HOURS = 1.5


def level_payouts(db, gid, finished_on=None):
    """A finished level is the unit of pay: ten lectures, at the track's own length, at the rate in force that day.

    The hours are the ones actually taught, so a lecture a substitute covered is his and not the group instructor's.
    A line is written once per person per group, and it waits for the office until they settle it.
    """
    g = q("""SELECT g.*, l.number lnum FROM groups g JOIN levels l ON l.id=g.level_id WHERE g.id=?""",
          (gid,), one=True, db=db)
    if not g:
        return []
    finished_on = finished_on or today().isoformat()
    track = "private" if (g["format"] or "group") == "private" else "group"
    per = PAYOUT_PRIVATE_HOURS if track == "private" else PAYOUT_GROUP_HOURS
    made = []
    for r in q("""SELECT COALESCE(s.taught_by, g2.teacher_id) tid, COUNT(*) n FROM sessions s
                  JOIN groups g2 ON g2.id=s.group_id
                  WHERE s.group_id=? AND s.status='held' GROUP BY tid""", (gid,), db=db):
        tid = r["tid"]
        if not tid or not r["n"]:
            continue
        if q("SELECT 1 FROM payouts WHERE group_id=? AND user_id=?", (gid, tid), one=True, db=db):
            continue
        hours = round(int(r["n"]) * per, 2)
        rate = 0
        rows = q("""SELECT * FROM pay_rates WHERE user_id=? AND COALESCE(starts_on,'')<=?
                    AND (COALESCE(ends_on,'')='' OR ends_on>=?) ORDER BY (level_number IS NULL), id DESC""",
                 (tid, finished_on, finished_on), db=db)
        for rr in rows:
            if rr["level_number"] is not None and int(rr["level_number"]) == int(g["lnum"]):
                rate = int(rr["amount"])
                break
        if not rate:
            for rr in rows:
                if rr["level_number"] is None:
                    rate = int(rr["amount"])
                    break
        if not rate:
            u = q("SELECT rate FROM users WHERE id=?", (tid,), one=True, db=db)
            rate = int((u["rate"] if u else 0) or 0)
        amount = int(round(hours * rate))
        if amount <= 0:
            continue
        pid = ex("""INSERT INTO payouts(user_id,group_id,level_number,track,lectures,hours,rate,amount,finished_on)
                    VALUES(?,?,?,?,?,?,?,?,?)""",
                 (tid, gid, g["lnum"], track, int(r["n"]), hours, rate, amount, finished_on), db=db)
        made.append(pid)
        who = q("SELECT name FROM users WHERE id=?", (tid,), one=True, db=db)
        for office in q("""SELECT id FROM users WHERE active=1 AND (role='owner' OR hr_seat=1)""", db=db):
            send_message(db, office["id"], "payout", "A level is finished and its pay waits for you",
                         args=((who["name"] if who else ""), g["lnum"], hours, amount), link="/hr/payouts",
                         dedupe="payout-%s" % pid)
    return made


def complete_group(db, gid):
    """Finish a level: students move to the next level, an unpaid next-level enrollment and a renewal follow-up are created."""
    g = q("SELECT * FROM groups WHERE id=?", (gid,), one=True, db=db)
    lvl = q("SELECT * FROM levels WHERE id=?", (g["level_id"],), one=True, db=db)
    nxt = q("SELECT * FROM levels WHERE number=?", (lvl["number"] + 1,), one=True, db=db)
    for e in q("SELECT * FROM enrollments WHERE group_id=? AND status='active'", (gid,), db=db):
        ex("UPDATE enrollments SET status='completed' WHERE id=?", (e["id"],), db=db)
        if nxt:
            ex("UPDATE students SET level_id=? WHERE user_id=?", (nxt["id"], e["student_id"]), db=db)
            enroll(db, e["student_id"], nxt["id"])
            open_followup(db, e["student_id"], "renewal", "Finished level %d. Next: level %d." % (lvl["number"], nxt["number"]))
    ex("UPDATE sessions SET status='held' WHERE group_id=? AND status='scheduled' AND date<=?", (gid, today().isoformat()), db=db)
    ex("UPDATE groups SET status='completed' WHERE id=?", (gid,), db=db)
    level_payouts(db, gid)


# ---------- attendance ----------
def save_attendance(db, session_id, marks, user_id):
    s = q("SELECT * FROM sessions WHERE id=?", (session_id,), one=True, db=db)
    g = q("SELECT g.*, l.number lnum FROM groups g JOIN levels l ON l.id=g.level_id WHERE g.id=?", (s["group_id"],), one=True, db=db)
    valid = {m["id"]: m for m in members(db, s["group_id"])}
    for sid, status in marks.items():
        if int(sid) not in valid:
            continue
        if status not in ("present", "absent", "late", "excused"):
            continue
        ex("""INSERT INTO attendance(session_id,student_id,status,marked_by) VALUES(?,?,?,?)
              ON CONFLICT(session_id,student_id) DO UPDATE SET status=excluded.status, marked_by=excluded.marked_by, marked_at=datetime('now')""",
           (session_id, int(sid), status, user_id), db=db)
        if status == "absent":
            m = valid[int(sid)]
            # instant notice to the owners/admins and a message to the student (once per student per session)
            notify_staff(db, "absence", "%s was absent. Level %s, group %s, session %s.", args=(m["name"], g["lnum"], g["name"], s["number"]),
                         link="/admin/students/%d" % m["id"], dedupe="abs-s%d-u%d" % (session_id, m["id"]))
            send_message(db, m["id"], "absence_student",
                         "We missed you in %s (session %s). Is everything okay? Please tell your instructor why, and try to catch up on the material so you stay on track.",
                         args=(g["name"], s["number"]), link="/student/materials", dedupe="absst-s%d" % session_id)
    if s["status"] == "scheduled":
        ex("UPDATE sessions SET status='held' WHERE id=?", (session_id,), db=db)
    # a person marked this lecture, so it happened and it was the group's instructor who gave it until someone says
    # otherwise: the payroll follows the man, not the name on the group
    if not s["taught_by"] and g["teacher_id"]:
        ex("UPDATE sessions SET taught_by=? WHERE id=?", (g["teacher_id"], session_id), db=db)
    if g["status"] == "forming":
        ex("UPDATE groups SET status='active' WHERE id=?", (g["id"],), db=db)
    check_absences(db)


def attendance_stats(db, student_id, gid):
    r = q("""SELECT SUM(a.status IN ('present','late')) p, SUM(a.status='absent') ab, COUNT(*) n
             FROM attendance a JOIN sessions s ON s.id=a.session_id WHERE s.group_id=? AND a.student_id=?""",
          (gid, student_id), one=True, db=db)
    p, ab, n = (r["p"] or 0), (r["ab"] or 0), r["n"] or 0
    return {"present": p, "absent": ab, "recorded": n, "pct": round(100 * p / n) if n else None}


def group_attendance_pct(db, gid):
    r = q("""SELECT SUM(a.status IN ('present','late')) p, COUNT(*) n FROM attendance a JOIN sessions s ON s.id=a.session_id
             WHERE s.group_id=?""", (gid,), one=True, db=db)
    return round(100 * (r["p"] or 0) / r["n"]) if r["n"] else None


# ---------- follow-ups ----------
def open_followup(db, student_id, kind, note="", user_id=None, dedupe=""):
    """One follow-up per event. With a dedupe name the same event never opens twice, so the daily check can run as
    often as it likes; without one the rule is the old one — a single open follow-up of that kind per student."""
    if dedupe:
        had = q("SELECT id FROM followups WHERE dedupe=?", (dedupe,), one=True, db=db)
        if had:
            return had["id"]
        return ex("INSERT INTO followups(student_id,kind,note,created_by,dedupe) VALUES(?,?,?,?,?)",
                  (student_id, kind, note, user_id, dedupe), db=db)
    ex_ = q("SELECT id FROM followups WHERE student_id=? AND kind=? AND status!='resolved'", (student_id, kind), one=True, db=db)
    if ex_:
        return ex_["id"]
    return ex("INSERT INTO followups(student_id,kind,note,created_by) VALUES(?,?,?,?)", (student_id, kind, note, user_id), db=db)


def resolve_followups(db, student_id, kinds):
    marks = ",".join("?" * len(kinds))
    ex("UPDATE followups SET status='resolved', resolved_at=datetime('now') WHERE student_id=? AND status!='resolved' AND kind IN (%s)" % marks,
       (student_id, *kinds), db=db)


def check_absences(db, threshold=1):
    """Every absence and every late arrival is its own follow-up: the office sees each event, not a running count.

    One query finds the events that have no follow-up yet — the dedupe name is the event itself — so a run costs
    only what is new, however often it runs."""
    n = 0
    rows = q("""SELECT a.session_id, a.student_id, a.status, s.date, s.number, g.name gname,
                       u.name sname, COALESCE(g.teacher_id,0) tid
                FROM attendance a JOIN sessions s ON s.id=a.session_id
                JOIN groups g ON g.id=s.group_id
                JOIN users u ON u.id=a.student_id
                JOIN enrollments e ON e.student_id=a.student_id AND e.group_id=g.id AND e.status='active'
                WHERE a.status IN ('absent','late')
                  AND NOT EXISTS (SELECT 1 FROM followups f
                                  WHERE f.dedupe = a.status || '-s' || a.session_id || '-u' || a.student_id)""", db=db)
    for r in rows:
        kind = "absence" if r["status"] == "absent" else "late"
        note = ("%s: %s, lecture %s." % ("Absent" if kind == "absence" else "Late",
                                         r["gname"], r["number"]))
        open_followup(db, r["student_id"], kind, note,
                      dedupe="%s-s%d-u%d" % (r["status"], r["session_id"], r["student_id"]))
        n += 1
    return n


def check_unpaid(db):
    """Who is still short of the money, and late with it. The running enrolment counts too, not only the one still
    waiting to pay: a student in a group whose instalment has come and gone is the same chase. What is not chased is
    a man on his plan who simply has not paid the next instalment yet — his date has not come."""
    n = 0
    rows = q("""SELECT DISTINCT e.student_id, e.id eid FROM enrollments e JOIN levels l ON l.id=e.level_id
                WHERE e.status IN ('active','pending_payment','waitlist')
                  AND (SELECT COALESCE(SUM(p.amount),0) FROM payments p
                       WHERE p.enrollment_id=e.id AND p.status='approved') < l.price""", db=db)
    late_eids = set()
    for inst in installments_map(db, [r["eid"] for r in rows]).items():
        if any(i["state"] == "late" for i in inst[1]):
            late_eids.add(inst[0])
    rows = [r for r in rows if r["eid"] in late_eids]
    for r in rows:
        had = q("SELECT id FROM followups WHERE student_id=? AND kind='unpaid' AND status!='resolved'", (r["student_id"],), one=True, db=db)
        open_followup(db, r["student_id"], "unpaid", "Level payment is not complete.")
        if not had:                      # the number the screen shows is what this run opened, not what it saw
            n += 1
    return n


def check_trial_requests(db):
    """A free trial lecture that was asked for and not yet given is a call to make. One open reason per student: the
    daily run and the moment of asking open the same record, never two."""
    n = 0
    for r in q("""SELECT t.student_id, u.name FROM trial_requests t JOIN users u ON u.id=t.student_id
                  WHERE t.status='requested'""", db=db):
        had = q("SELECT id FROM followups WHERE student_id=? AND kind='trial' AND status!='resolved'",
                (r["student_id"],), one=True, db=db)
        open_followup(db, r["student_id"], "trial", "Asked for a free trial lecture.")
        if not had:
            n += 1
    return n


FOLLOWUP_REASONS = {
    "absence": "Reason: he was absent.",
    "late": "Reason: he came late.",
    "cancelled": "Reason: a lecture was postponed or he missed one.",
    "unpaid": "Reason: the level payment is not complete.",
    "renewal": "Reason: the level is finished (renewal).",
    "placement": "Reason: the placement test is waiting for a call.",
    "trial": "Reason: he asked for a free trial lecture.",
    "manual": "Reason: opened by hand.",
}


def open_followups_count(db):
    """The number on the sidebar: every follow-up still open or only contacted."""
    return q("SELECT COUNT(*) c FROM followups WHERE status!='resolved'", one=True, db=db)["c"]


def check_followups_due(db, at=None):
    """A follow-up whose next step date has arrived comes back to the top of the list and rings the bell once.
    Nothing leaves the site: the notification goes to whoever owns the follow-up, or to the admins when it has no
    owner. It is sent once per next-step date, so moving the date forward asks again and leaving it alone does not."""
    day = (at or now()).strftime("%Y-%m-%d")
    n = 0
    rows = q("""SELECT f.id, f.kind, f.assigned_to, f.next_action_at, u.name FROM followups f JOIN users u ON u.id=f.student_id
                WHERE f.status!='resolved' AND COALESCE(f.next_action_at,'')!=''
                  AND substr(f.next_action_at,1,10)<=?
                  AND (f.reminded_at IS NULL OR f.reminded_at < f.next_action_at)""", (day,), db=db)
    for r in rows:
        ex("UPDATE followups SET reminded_at=? WHERE id=?", (now().strftime("%Y-%m-%d %H:%M:%S"), r["id"]), db=db)
        if r["assigned_to"]:
            targets = [r["assigned_to"]]
        else:
            targets = [x["id"] for x in q("SELECT id FROM users WHERE role IN ('owner','admin') AND active=1", db=db)]
        for uid in targets:
            u = q("SELECT lang FROM users WHERE id=?", (uid,), one=True, db=db)
            if not u:
                continue
            # the reason is a sentence of its own, handed over as an argument rather than glued to the text,
            # so the notification can be read again in the other language with its reason translated too
            reason = FOLLOWUP_REASONS.get(r["kind"], "")
            if reason:
                body, args = "A follow-up is due: %s. %s", (r["name"], reason)
            else:
                body, args = "A follow-up is due: %s.", (r["name"],)
            if send_message(db, uid, "followup_due", body, args=args, dedupe="fudue-%d-%s" % (r["id"], day),
                            wa=False, link="/admin/followups"):
                n += 1
    return n


def open_followups_for(db, student_ids, kind, note="", user_id=None, assigned_to=None):
    """The same follow-up for a whole group in one go. A student who already has it open is skipped, never doubled."""
    made = 0
    for sid in student_ids:
        had = q("SELECT id FROM followups WHERE student_id=? AND kind=? AND status!='resolved'", (sid, kind), one=True, db=db)
        fid = open_followup(db, sid, kind, note, user_id)
        if assigned_to:
            ex("UPDATE followups SET assigned_to=? WHERE id=?", (assigned_to, fid), db=db)
        if not had:
            made += 1
    return made


def log_contact_for(db, followup_ids, channel, note, user_id, next_action_at=None, resolve=False):
    """One log entry per follow-up, from the group form: the same words recorded against each student."""
    n = 0
    for fid in followup_ids:
        if not q("SELECT 1 FROM followups WHERE id=?", (fid,), one=True, db=db):
            continue
        if note:
            ex("INSERT INTO followup_log(followup_id,channel,note,user_id) VALUES(?,?,?,?)", (fid, channel, note, user_id), db=db)
            ex("UPDATE followups SET status='contacted', last_contact_at=datetime('now'), next_action_at=? WHERE id=? AND status!='resolved'",
               (next_action_at or None, fid), db=db)
        if resolve:
            ex("UPDATE followups SET status='resolved', resolved_at=datetime('now') WHERE id=?", (fid,), db=db)
        n += 1
    return n


def message_students_in_site(db, student_ids, body):
    """A message to a whole group that stays inside the platform: it lands in each student's bell. WhatsApp is not
    connected, so nothing is handed outside and no send is attempted."""
    n = 0
    for sid in student_ids:
        if send_message(db, sid, "admin_note", body, wa=False, inapp=True):
            n += 1
    return n


def run_checks(db, at=None):
    """The scheduler job: activate groups, open follow-ups, queue 24h/1h reminders."""
    at = at or now()
    out = {"activated": activate_due_groups(db), "absences": check_absences(db), "unpaid": check_unpaid(db),
           "trials": check_trial_requests(db), "reminders": 0}
    horizon = (at + timedelta(hours=25)).strftime("%Y-%m-%d")
    for s in q("""SELECT s.*, g.name gname, g.mode, g.location, g.online_link FROM sessions s JOIN groups g ON g.id=s.group_id
                  WHERE s.status='scheduled' AND g.status IN ('forming','active') AND s.date>=? AND s.date<=?""",
               (at.strftime("%Y-%m-%d"), horizon), db=db):
        start = datetime.strptime(s["date"] + " " + s["start_time"], "%Y-%m-%d %H:%M")
        delta = (start - at).total_seconds() / 3600
        kind = None
        if 0 < delta <= 1.05:
            kind = "reminder1h"
            text, targs = "%s starts in 1 hour (%s).", [s["gname"], s["start_time"]]
            if s["mode"] == "online" and s["online_link"]:
                text += " Join: %s"
                targs.append(s["online_link"])
        elif 1.05 < delta <= 24.5:
            kind = "reminder24h"
            where = "online" if s["mode"] == "online" else (s["location"] or "at the academy")
            text, targs = "Reminder: %s is tomorrow at %s (%s).", [s["gname"], s["start_time"], where]
        if kind:
            for m in members(db, s["group_id"]):
                if send_message(db, m["id"], kind, text, dedupe="%s-s%d" % (kind, s["id"]), args=targs):
                    out["reminders"] += 1
    # the last session of a level is the exam: at its start time the exam link goes to the whole group
    out["exams"] = 0
    for s in q("""SELECT s.* FROM sessions s JOIN groups g ON g.id=s.group_id WHERE s.kind='exam' AND s.exam_released_at IS NULL
                  AND s.status='scheduled' AND g.status IN ('forming','active') AND s.date<=?""", (at.strftime("%Y-%m-%d"),), db=db):
        start = datetime.strptime(s["date"] + " " + s["start_time"], "%Y-%m-%d %H:%M")
        if start <= at:
            try:
                release_exam(db, s["id"])
                out["exams"] += 1
            except ValueError:
                pass
    out["followups_due"] = check_followups_due(db, at)
    out["one_to_one_made"] = ensure_all_one_to_ones(db)
    out["one_to_one_reminders"] = one_to_one_reminders(db, at)
    from . import r3
    out["intro_reminders"] = r3.reminders(db, at)
    from . import supervisor
    out["material_alerts"] = supervisor.material_escalations(db, at)
    return out


# ---------- notifications (in the site now; WhatsApp plugs in through deliver_whatsapp later) ----------
def wa_number(phone):
    """The number WhatsApp can actually reach, or '' when the stored phone is unusable.
    Egyptian numbers are normalised to 20XXXXXXXXXX; anything else keeps its country code."""
    if not phone:
        return ""
    d = "".join(ch for ch in str(phone) if ch.isdigit())
    if not d:
        return ""
    if d.startswith("00"):
        d = d[2:]
    if d.startswith("20"):
        rest = d[2:]
        if rest.startswith("0"):
            rest = rest[1:]
        return "20" + rest if len(rest) == 10 else ""
    if d.startswith("0"):
        rest = d[1:]
        return "20" + rest if len(rest) == 10 else ""
    if 10 <= len(d) <= 15:
        return d
    return ""


def deliver_whatsapp(db, user, body, link=""):
    """Send one WhatsApp text through the Meta Cloud API.
    Returns 'sent', 'failed', 'no_number', 'no_gateway' or '' when WhatsApp is switched off.
    Needs three settings: whatsapp_enabled=1, whatsapp_token (permanent token) and whatsapp_phone_id."""
    if get_setting("whatsapp_enabled", "0", db=db) != "1":
        return ""
    to = wa_number(user["phone"] if "phone" in user.keys() else "")
    if not to:
        return "no_number"
    from .secrets import get_setting as _secret
    token = _secret("whatsapp_token", "", db=db)
    pid = get_setting("whatsapp_phone_id", "", db=db)
    if not token or not pid:
        return "no_gateway"
    text = body if not link else "%s\n%s" % (body, link)
    payload = {"messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": text[:4000]}}
    req = urllib.request.Request("https://graph.facebook.com/v21.0/%s/messages" % pid,
                                 data=json.dumps(payload).encode("utf-8"), method="POST",
                                 headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return "sent" if resp.status in (200, 201) else "failed"
    except Exception:
        return "failed"


def send_message(db, user_id, kind, body, dedupe=None, args=(), link="", wa=True, inapp=True):
    """Saves a notification for one user and optionally hands it to WhatsApp.
    inapp=False keeps it out of the bell (WhatsApp only); wa=False never hands it to WhatsApp.
    via records where it went: 'platform', 'whatsapp' or 'both'."""
    u = q("SELECT * FROM users WHERE id=?", (user_id,), one=True, db=db)
    if not u:
        return None
    if dedupe and q("SELECT 1 FROM messages WHERE student_id=? AND dedupe=?", (user_id, dedupe), one=True, db=db):
        return None
    key = body
    targs = json.dumps([str(a) for a in args], ensure_ascii=False) if args else ""
    body = tr(u["lang"], key)
    if args:
        body = body % tuple(args)
    wa_status = deliver_whatsapp(db, u, body, link) if wa else ""
    via = "both" if (wa and inapp) else ("whatsapp" if wa else "platform")
    return ex("INSERT INTO messages(student_id,channel,kind,body,tkey,targs,link,dedupe,status,wa_status,via)"
              " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
              (user_id, "inapp", kind, body, key, targs, link, dedupe, "unread", wa_status, via), db=db)


# A group used to be named with the words of whoever opened it («A1 Low · إنجليزي عام · أونلاين»), and that
# label went into the notification written at the time. The words are few and fixed, so an old notification can
# still read in English: each part is looked up here. Nothing else in an argument is touched.
LEGACY_PART_EN = {
    "أونلاين": "Online",
    "أوفلاين": "Offline",
    "أوفلاين — فرع المنصورة": "Offline — Mansoura branch",
    "أوفلاين (خلصت)": "Offline (finished)",
    "برايفت": "Private",
    "إنجليزي عام": "General English",
    "إنجليزي أعمال": "Business English",
    "مراهقين": "Teens",
    "أطفال": "Kids",
    "كورس مكثف": "Intensive",
    "آيلتس": "IELTS",
}


def arg_text(value, lang):
    """An argument of a notification, in the reader's language: a sentence becomes its translation, and an old
    group label has each of its parts read in the same words the platform uses today."""
    text = str(value)
    if lang != "en" or " · " not in text:
        return tr(lang, text)
    return " · ".join(LEGACY_PART_EN.get(p.strip(), p.strip()) for p in text.split(" · "))


def msg_text(row, lang=None):
    """One notification as the reader reads it now, not as it was written the day it was sent.

    The row keeps the sentence it came from (tkey) and its arguments (targs); a row written before that existed has
    only its body, and is shown exactly as it was stored.
    """
    try:
        key = row["tkey"] or ""
    except (IndexError, KeyError, TypeError):
        key = ""
    if not key:
        return row["body"]
    from flask import g as _g
    txt = tr(lang or getattr(_g, "lang", "ar"), key)
    try:
        raw = row["targs"] or ""
    except (IndexError, KeyError, TypeError):
        raw = ""
    if raw:
        try:
            args = tuple(arg_text(a, lang or getattr(_g, "lang", "ar")) for a in json.loads(raw))
            return txt % args
        except (TypeError, ValueError):
            return row["body"]
    return txt


def notify_staff(db, kind, body, args=(), link="", dedupe=None, admins_first=False):
    """admins_first: goes to the admin users; if the academy has no admin account yet, to the owners."""
    n = 0
    roles = "('owner','admin')"
    if admins_first and q("SELECT 1 FROM users WHERE role='admin' AND active=1", one=True, db=db):
        roles = "('admin')"
    for r in q("SELECT id FROM users WHERE role IN %s AND active=1" % roles, db=db):
        if send_message(db, r["id"], kind, body, dedupe=dedupe, args=args, link=link):
            n += 1
    return n


def unread_count(db, user_id):
    return q("SELECT COUNT(*) c FROM messages WHERE student_id=? AND read_at IS NULL AND via!='whatsapp'", (user_id,), one=True, db=db)["c"]


# ---------- Zoom: instructor starts a meeting inside the group, students are notified ----------
def start_session_meeting(db, session_id, user_id, manual_link=""):
    """Creates (or reuses) a Zoom meeting for a session and notifies every student of the group. Returns (join_url, start_url)."""
    s = q("SELECT * FROM sessions WHERE id=?", (session_id,), one=True, db=db)
    g = q("SELECT g.*, l.number lnum FROM groups g JOIN levels l ON l.id=g.level_id WHERE g.id=?", (s["group_id"],), one=True, db=db)
    join, start = s["join_url"], s["start_url"]
    manual_link = (manual_link or "").strip()
    if manual_link:
        if not manual_link.startswith(("http://", "https://")):
            raise ValueError("Paste a meeting link starting with http.")
        join, start = manual_link, manual_link
    elif not join:
        if zoom.configured(db):
            try:
                join, start, _mid = zoom.create_meeting(db, "%s - session %s" % (g["name"], s["number"]), s["date"] + "T" + s["start_time"] + ":00")
            except Exception as exc:
                raise ValueError("Zoom could not create the meeting: %s" % str(exc)[:120])
        elif g["online_link"]:
            join, start = g["online_link"], g["online_link"]
        else:
            raise ValueError("Zoom is not connected yet. Paste your meeting link to start.")
    # stored in academy wall-clock time (not UTC) so the supervisor screen shows the real minute the instructor joined
    ex("UPDATE sessions SET join_url=?, start_url=?, started_at=? WHERE id=?",
       (join, start, now().strftime("%Y-%m-%d %H:%M:%S"), session_id), db=db)
    for m in members(db, s["group_id"]):
        send_message(db, m["id"], "meeting", "Your class %s is starting now. Join here: %s", args=(g["name"], join),
                     link=join, dedupe="meet-s%d" % session_id)
    audit(user_id, "meeting_started", str(session_id), db=db)
    return join, start


# ---------- level exams ----------
def exam_for_level(db, level_id):
    return q("SELECT * FROM exams WHERE level_id=?", (level_id,), one=True, db=db)


def exam_questions(db, exam_id):
    out = []
    for r in q("SELECT * FROM exam_questions WHERE exam_id=? ORDER BY position, id", (exam_id,), db=db):
        d = dict(r)
        d["options"] = json.loads(r["options"] or "[]")
        out.append(d)
    return out


def release_exam(db, session_id, user_id=None):
    """Sends the exam link to every student in the group (once)."""
    s = q("SELECT * FROM sessions WHERE id=?", (session_id,), one=True, db=db)
    g = q("SELECT * FROM groups WHERE id=?", (s["group_id"],), one=True, db=db)
    ex_ = exam_for_level(db, g["level_id"])
    if not ex_ or not q("SELECT 1 FROM exam_questions WHERE exam_id=?", (ex_["id"],), one=True, db=db):
        raise ValueError("This level has no exam questions yet. Add them under Levels > Exam.")
    if not s["exam_released_at"]:
        ex("UPDATE sessions SET exam_released_at=datetime('now') WHERE id=?", (session_id,), db=db)
    for m in members(db, s["group_id"]):
        send_message(db, m["id"], "exam", "Your level exam for %s is open. Solve it now.", args=(g["name"],),
                     link="/student/exam/%d" % session_id, dedupe="exam-s%d" % session_id)
    return True


def submit_exam(db, session_id, student_id, answers):
    s = q("SELECT * FROM sessions WHERE id=?", (session_id,), one=True, db=db)
    g = q("SELECT * FROM groups WHERE id=?", (s["group_id"],), one=True, db=db)
    if not s["exam_released_at"]:
        raise ValueError("The exam is not open yet.")
    if q("SELECT 1 FROM exam_attempts WHERE session_id=? AND student_id=?", (session_id, student_id), one=True, db=db):
        raise ValueError("You already submitted this exam.")
    ex_ = exam_for_level(db, g["level_id"])
    score = mx = 0
    review = 0
    clean = {}
    for qu in exam_questions(db, ex_["id"]):
        a = answers.get(str(qu["id"]), "")
        clean[str(qu["id"])] = a
        mx += qu["points"]
        if qu["kind"] == "mcq":
            if str(a) == str(qu["answer"]):
                score += qu["points"]
        else:
            review = 1
    ex("INSERT INTO exam_attempts(session_id,student_id,answers,score,max_score,needs_review) VALUES(?,?,?,?,?,?)",
       (session_id, student_id, json.dumps(clean), score, mx, review), db=db)
    if g["teacher_id"]:
        u = q("SELECT name FROM users WHERE id=?", (student_id,), one=True, db=db)
        send_message(db, g["teacher_id"], "exam_done", "%s submitted the level exam (%s).", args=(u["name"], g["name"]),
                     link="/teacher/groups/%d" % g["id"], dedupe="examdone-s%d-u%d" % (session_id, student_id))
    return score, mx


# ---------- placement test ----------
SUBLEVELS = {1: (2, 3, 4), 2: (5, 6, 7), 3: (8, 9, 10), 4: (11, 12, 13)}  # CEFR step -> level numbers (low, intermediate, high)


def score_placement(db, answers):
    """answers: {question_id: chosen_index}. Items are graded by CEFR step (0 Starter ... 5 C1). A step is passed with
    at least 60% correct. The student starts at the first step not passed; inside that step the share correct picks
    Low / Intermediate / High (under 40% Low, under 70% Intermediate, else High). Returns (correct, total, level number, per-step dict)."""
    qs = q("SELECT * FROM placement_questions WHERE active=1", db=db)
    per, correct = {}, 0
    for r in qs:
        ok = str(r["id"]) in answers and answers[str(r["id"])] == r["answer"]
        b = per.setdefault(r["step"], [0, 0])
        b[1] += 1
        if ok:
            b[0] += 1
            correct += 1
    steps = sorted(per)
    start = steps[-1] if steps else 0
    passed_all = True
    for st in steps:
        c, n = per[st]
        if c / n < 0.6:
            start, passed_all = st, False
            break
    if passed_all:
        level = LEVELS
    elif start == 0:
        level = 1
    elif start == 5:
        level = LEVELS
    else:
        c, n = per[start]
        r = c / n
        low, mid, high = SUBLEVELS[start]
        level = low if r < 0.4 else (mid if r < 0.7 else high)
    return correct, len(qs), level, {str(k): v for k, v in per.items()}


def placement_attempt_for(db, student_id):
    return q("SELECT * FROM placement_attempts WHERE student_id=? ORDER BY id DESC LIMIT 1", (student_id,), one=True, db=db)


def save_placement(db, student_id, answers, essay):
    correct, total, level, per = score_placement(db, answers)
    lv = q("SELECT id FROM levels WHERE number=?", (level,), one=True, db=db)
    aid = ex("INSERT INTO placement_attempts(student_id,answers,essay,correct,total,per_step,suggested_level) VALUES(?,?,?,?,?,?,?)",
             (student_id, json.dumps(answers), essay, correct, total, json.dumps(per), level), db=db)
    st = q("SELECT stage FROM students WHERE user_id=?", (student_id,), one=True, db=db)
    ex("UPDATE students SET level_id=?, placement_score=?, stage=CASE WHEN stage='registered' THEN 'tested' ELSE stage END WHERE user_id=?",
       (lv["id"], correct, student_id), db=db)
    u = q("SELECT name FROM users WHERE id=?", (student_id,), one=True, db=db)
    notify_staff(db, "placement", "%s finished the placement test: level %s (%s/%s).", args=(u["name"], level, correct, total),
                 link="/admin/students/%d" % student_id, dedupe="placement-a%d" % aid)
    open_followup(db, student_id, "placement", "Placement test done. Book the instructor chat.")
    return aid, correct, total, level


# ---------- management numbers ----------
def kpis(db, month=None):
    month = month or today().strftime("%Y-%m")
    r = {}
    r["active_students"] = q("SELECT COUNT(DISTINCT student_id) c FROM enrollments WHERE status='active'", one=True, db=db)["c"]
    r["active_groups"] = q("SELECT COUNT(*) c FROM groups WHERE status='active'", one=True, db=db)["c"]
    r["forming_groups"] = q("SELECT COUNT(*) c FROM groups WHERE status='forming'", one=True, db=db)["c"]
    r["revenue_month"] = q("SELECT COALESCE(SUM(amount),0) s FROM payments WHERE status='approved' AND substr(paid_at,1,7)=?", (month,), one=True, db=db)["s"]
    pend = q("SELECT COUNT(*) c, COALESCE(SUM(amount),0) s FROM payments WHERE status='pending'", one=True, db=db)
    r["pending_count"], r["pending_amount"] = pend["c"], pend["s"]
    a = q("SELECT SUM(status IN ('present','late')) p, COUNT(*) n FROM attendance", one=True, db=db)
    r["attendance_pct"] = round(100 * (a["p"] or 0) / a["n"]) if a["n"] else None
    r["waitlist"] = q("SELECT COUNT(*) c FROM enrollments WHERE status='waitlist'", one=True, db=db)["c"]
    r["revenue_by_month"] = []
    d = today().replace(day=1)
    months = []
    for i in range(5, -1, -1):
        y, m = d.year, d.month - i
        while m <= 0:
            m += 12
            y -= 1
        months.append("%04d-%02d" % (y, m))
    for mo in months:
        s = q("SELECT COALESCE(SUM(amount),0) s FROM payments WHERE status='approved' AND substr(paid_at,1,7)=?", (mo,), one=True, db=db)["s"]
        r["revenue_by_month"].append((mo, s))
    r["by_level"] = q("""SELECT l.number, COUNT(*) c FROM enrollments e JOIN levels l ON l.id=e.level_id
                         WHERE e.status='active' GROUP BY l.number ORDER BY l.number""", db=db)
    r["fill"] = []
    for g in q("SELECT * FROM groups WHERE status IN ('active','forming') ORDER BY name", db=db):
        r["fill"].append({"id": g["id"], "name": g["name"], "used": seats_used(db, g["id"]), "cap": g["capacity"],
                          "status": g["status"], "min": g["min_students"]})
    r["at_risk"] = q("""SELECT f.id, f.kind, f.note, u.name FROM followups f JOIN users u ON u.id=f.student_id
                        WHERE f.status!='resolved' AND f.kind IN ('absence','unpaid','renewal') ORDER BY f.created_at DESC LIMIT 12""", db=db)
    r["messages_week"] = q("SELECT COUNT(*) c FROM messages WHERE created_at>=datetime('now','-7 days')", one=True, db=db)["c"]
    return r
