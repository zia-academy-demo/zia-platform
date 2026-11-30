"""Business rules for Zia Academy: levels, groups, sessions, payments, waitlist, follow-ups, reminders."""
import json
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta

from .db import q, ex, get_setting, audit
from .i18n import tr

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
METHODS = ["cash", "instapay", "wallet"]
LEVELS = 12
LECTURES = 10
PER_WEEK = 2
WEEKS = 5


# ---------- helpers ----------
def today():
    return date.today()


def now():
    return datetime.now()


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
def next_dates(start, weekdays, count):
    out, d = [], start
    while len(out) < count:
        if d.weekday() in weekdays:
            out.append(d)
        d += timedelta(days=1)
    return out


def create_group(db, name, level_id, teacher_id, mode, days, start_time, end_time, capacity, start_date,
                 min_students=4, location="", online_link=""):
    days = sorted(set(int(d) for d in days))
    if len(days) != PER_WEEK:
        raise ValueError("A group meets exactly %d days a week." % PER_WEEK)
    lvl = q("SELECT * FROM levels WHERE id=?", (level_id,), one=True, db=db)
    if not lvl:
        raise ValueError("Unknown level.")
    if start_time >= end_time:
        raise ValueError("End time must be after start time.")
    if int(capacity) < 1:
        raise ValueError("Capacity must be at least 1.")
    sd = parse_date(start_date)
    gid = ex("""INSERT INTO groups(name,level_id,teacher_id,mode,days,start_time,end_time,capacity,min_students,status,start_date,location,online_link)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
             (name, level_id, teacher_id or None, mode, ",".join(map(str, days)), start_time, end_time, int(capacity),
              int(min_students), "forming", start_date, location, online_link), db=db)
    for i, d in enumerate(next_dates(sd, days, lvl["lectures"]), 1):
        ex("INSERT INTO sessions(group_id,number,date,start_time,end_time) VALUES(?,?,?,?,?)",
           (gid, i, d.isoformat(), start_time, end_time), db=db)
    promote_waitlist(db, level_id)
    return gid


def reschedule_group(db, gid, start_date=None, start_time=None, end_time=None, days=None):
    """Regenerate sessions that have not been held yet."""
    g = q("SELECT * FROM groups WHERE id=?", (gid,), one=True, db=db)
    days = sorted(set(int(d) for d in (days or parse_days(g["days"]))))
    if len(days) != PER_WEEK:
        raise ValueError("A group meets exactly %d days a week." % PER_WEEK)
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
    for i, d in enumerate(next_dates(sd, days, lvl["lectures"]), 1):
        ex("INSERT INTO sessions(group_id,number,date,start_time,end_time) VALUES(?,?,?,?,?)",
           (gid, i, d.isoformat(), start_time, end_time), db=db)
    ex("UPDATE groups SET start_date=?,start_time=?,end_time=?,days=? WHERE id=?",
       (sd.isoformat(), start_time, end_time, ",".join(map(str, days)), gid), db=db)


def members(db, gid):
    return q("""SELECT u.*, e.id eid, e.status estatus FROM enrollments e JOIN users u ON u.id=e.student_id
                WHERE e.group_id=? AND e.status='active' ORDER BY u.name""", (gid,), db=db)


def seats_used(db, gid):
    return q("SELECT COUNT(*) c FROM enrollments WHERE group_id=? AND status='active'", (gid,), one=True, db=db)["c"]


def held_count(db, gid):
    return q("SELECT COUNT(*) c FROM sessions WHERE group_id=? AND status='held'", (gid,), one=True, db=db)["c"]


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


def enroll(db, student_id, level_id):
    ex_ = q("SELECT id FROM enrollments WHERE student_id=? AND level_id=? AND status IN ('pending_payment','waitlist','active')",
            (student_id, level_id), one=True, db=db)
    if ex_:
        return ex_["id"]
    return ex("INSERT INTO enrollments(student_id,level_id,status) VALUES(?,?,'pending_payment')", (student_id, level_id), db=db)


def find_group_for(db, level_id):
    rows = q("""SELECT g.*, (SELECT COUNT(*) FROM enrollments e WHERE e.group_id=g.id AND e.status='active') used
                FROM groups g WHERE g.level_id=? AND g.status IN ('forming','active')
                AND (SELECT COUNT(*) FROM sessions s WHERE s.group_id=g.id AND s.status='held')=0
                ORDER BY (g.status='forming') DESC, g.start_date""", (level_id,), db=db)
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
        ex("UPDATE enrollments SET group_id=?, status='active' WHERE id=?", (g["id"], eid), db=db)
        ex("UPDATE students SET level_id=? WHERE user_id=?", (e["level_id"], e["student_id"]), db=db)
        resolve_followups(db, e["student_id"], ("unpaid", "renewal"))
        send_message(db, e["student_id"], "welcome",
                     "Welcome to %s! Your first session is on %s.", dedupe="enr%d-welcome" % eid, args=(g["name"], g["start_date"]))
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


def add_payment(db, student_id, enrollment_id, amount, method, status="approved", reference="", proof="", user_id=None,
                paid_at=None, note=""):
    if method not in METHODS:
        raise ValueError("Invalid method.")
    amount = int(amount)
    if amount <= 0:
        raise ValueError("Amount must be positive.")
    pid = ex("""INSERT INTO payments(enrollment_id,student_id,amount,method,status,reference,proof_file,note,paid_at,reviewed_by)
                VALUES(?,?,?,?,?,?,?,?,?,?)""",
             (enrollment_id, student_id, amount, method, status, reference, proof, note,
              paid_at or today().isoformat(), user_id if status != "pending" else None), db=db)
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


def activate_due_groups(db):
    n = 0
    for g in q("SELECT * FROM groups WHERE status='forming' AND start_date<=?", (today().isoformat(),), db=db):
        if seats_used(db, g["id"]) >= g["min_students"]:
            ex("UPDATE groups SET status='active' WHERE id=?", (g["id"],), db=db)
            n += 1
    return n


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


# ---------- attendance ----------
def save_attendance(db, session_id, marks, user_id):
    s = q("SELECT * FROM sessions WHERE id=?", (session_id,), one=True, db=db)
    valid = {m["id"] for m in members(db, s["group_id"])}
    for sid, status in marks.items():
        if int(sid) not in valid:
            continue
        if status not in ("present", "absent", "late", "excused"):
            continue
        ex("""INSERT INTO attendance(session_id,student_id,status,marked_by) VALUES(?,?,?,?)
              ON CONFLICT(session_id,student_id) DO UPDATE SET status=excluded.status, marked_by=excluded.marked_by, marked_at=datetime('now')""",
           (session_id, int(sid), status, user_id), db=db)
    if s["status"] == "scheduled":
        ex("UPDATE sessions SET status='held' WHERE id=?", (session_id,), db=db)
    g = q("SELECT * FROM groups WHERE id=?", (s["group_id"],), one=True, db=db)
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
def open_followup(db, student_id, kind, note="", user_id=None):
    ex_ = q("SELECT id FROM followups WHERE student_id=? AND kind=? AND status!='resolved'", (student_id, kind), one=True, db=db)
    if ex_:
        return ex_["id"]
    return ex("INSERT INTO followups(student_id,kind,note,created_by) VALUES(?,?,?,?)", (student_id, kind, note, user_id), db=db)


def resolve_followups(db, student_id, kinds):
    marks = ",".join("?" * len(kinds))
    ex("UPDATE followups SET status='resolved', resolved_at=datetime('now') WHERE student_id=? AND status!='resolved' AND kind IN (%s)" % marks,
       (student_id, *kinds), db=db)


def check_absences(db, threshold=2):
    n = 0
    for e in q("SELECT * FROM enrollments WHERE status='active'", db=db):
        st = attendance_stats(db, e["student_id"], e["group_id"])
        if st["absent"] >= threshold:
            before = q("SELECT id FROM followups WHERE student_id=? AND kind='absence' AND status!='resolved'", (e["student_id"],), one=True, db=db)
            open_followup(db, e["student_id"], "absence", "%d absences in the current level." % st["absent"])
            if not before:
                send_message(db, e["student_id"], "absence",
                             "We missed you in your last sessions. Is everything okay? Reply here and we will help you catch up.",
                             dedupe="abs-e%d-%d" % (e["id"], st["absent"]))
                n += 1
    return n


def check_unpaid(db):
    n = 0
    for e in q("SELECT * FROM enrollments WHERE status IN ('pending_payment','waitlist')", db=db):
        if not enrollment_paid(db, e["id"]):
            open_followup(db, e["student_id"], "unpaid", "Level payment is not complete.")
            n += 1
    return n


def run_checks(db, at=None):
    """The scheduler job: activate groups, open follow-ups, queue 24h/1h reminders."""
    at = at or now()
    out = {"activated": activate_due_groups(db), "absences": check_absences(db), "unpaid": check_unpaid(db), "reminders": 0}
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
    return out


# ---------- messaging (Telegram optional, free Bot API) ----------
def _tg_http(token, chat_id, text):
    data = urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode()
    req = urllib.request.Request("https://api.telegram.org/bot%s/sendMessage" % token, data=data)
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode()).get("ok", False)


TG_SEND = _tg_http  # tests replace this


def send_message(db, student_id, kind, body, dedupe=None, args=()):
    """Always logs. Delivers through Telegram only when a bot token and the student's chat id exist."""
    u = q("SELECT * FROM users WHERE id=?", (student_id,), one=True, db=db)
    if not u:
        return None
    if dedupe and q("SELECT 1 FROM messages WHERE student_id=? AND dedupe=?", (student_id, dedupe), one=True, db=db):
        return None
    body = tr(u["lang"], body)
    if args:
        body = body % tuple(args)
    token = get_setting("telegram_token", db=db)
    channel, status, err = "log", "logged", ""
    if token and u["telegram_chat_id"]:
        channel = "telegram"
        try:
            status = "sent" if TG_SEND(token, u["telegram_chat_id"], body) else "failed"
        except Exception as exc:  # network down, bad token...
            status, err = "failed", str(exc)[:200]
    elif token and not u["telegram_chat_id"]:
        status, err = "logged", "Telegram not connected"
    return ex("INSERT INTO messages(student_id,channel,kind,body,dedupe,status,error,sent_at) VALUES(?,?,?,?,?,?,?,datetime('now'))",
              (student_id, channel, kind, body, dedupe, status, err), db=db)


def poll_telegram_once(db, token, offset=0, api=None):
    """Handle '/start CODE' messages so students can link their Telegram. Returns the next offset."""
    api = api or (lambda url: json.loads(urllib.request.urlopen(url, timeout=35).read().decode()))
    data = api("https://api.telegram.org/bot%s/getUpdates?timeout=20&offset=%d" % (token, offset))
    for upd in data.get("result", []):
        offset = upd["update_id"] + 1
        msg = upd.get("message") or {}
        text = (msg.get("text") or "").strip()
        chat = str((msg.get("chat") or {}).get("id", ""))
        if text.startswith("/start ") and chat:
            code = text.split(None, 1)[1].strip()
            u = q("SELECT id FROM users WHERE telegram_code=? AND telegram_code!=''", (code,), one=True, db=db)
            if u:
                ex("UPDATE users SET telegram_chat_id=?, telegram_code='' WHERE id=?", (chat, u["id"]), db=db)
                db.commit()
                TG_SEND(token, chat, "Connected to Zia Academy. You will get reminders here.")
    return offset


# ---------- placement test ----------
def score_placement(db, answers):
    """answers: {question_id: chosen_index}. A band (1..12) is passed with >=50% correct.
    Start level = the first band the student did not pass, capped to 1..12 (passes band 1 and 2 -> level 3)."""
    qs = q("SELECT * FROM placement_questions WHERE active=1", db=db)
    per_band, correct = {}, 0
    for r in qs:
        ok = str(r["id"]) in answers and answers[str(r["id"])] == r["answer"]
        b = per_band.setdefault(r["band"], [0, 0])
        b[1] += 1
        if ok:
            b[0] += 1
            correct += 1
    level = 1
    for band in range(1, LEVELS + 1):
        c, n = per_band.get(band, [0, 0])
        if n and c / n >= 0.5:
            level = min(band + 1, LEVELS)
        else:
            break
    return correct, len(qs), level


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
