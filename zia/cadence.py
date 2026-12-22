"""The follow-up cadence of a lead: three days, three days, a week, a week, then weekly up to a month, then monthly.

The steps are written when the lead is created, so a due step exists whether or not anybody looked at the lead that
day. A step is never deleted: it is either waiting, done, or skipped, and the contact that closed it keeps its date
and the person who made it.
"""
from datetime import date, datetime, timedelta

from . import services as S
from .db import ex, q

# days after the lead came in: +3, +3, +1 week, +1 week, weekly to a month, then monthly
CADENCE = (3, 6, 13, 20, 27, 30, 60, 90, 120, 150, 180, 210, 240, 270, 300, 330, 365)


def gap_after(step_no):
    """The days the plan leaves between one touch and the next: three, three, a week, a week, a week, then the month
    steps the plan carries. A step number past the end keeps the last gap."""
    if step_no < 1:
        step_no = 1
    if step_no == 1:
        return CADENCE[0]
    if step_no > len(CADENCE):
        return CADENCE[-1] - CADENCE[-2]
    return CADENCE[step_no - 1] - CADENCE[step_no - 2]


def reanchor(db, lead_id, step_no, day=None):
    """After a real contact, the rest of the plan is anchored on the day of that contact: the next call comes the
    number of days the plan puts between the two touches, not the number it puts after the day he first asked. So a
    call made late does not leave the next one already overdue."""
    day = day or S.today()
    if isinstance(day, str):
        day = datetime.strptime(day[:10], "%Y-%m-%d").date()
    if not step_no:
        return 0
    moved = 0
    for st in q("SELECT id, step_no FROM lead_steps WHERE lead_id=? AND status='due' AND step_no>?",
                (lead_id, step_no), db=db):
        off = CADENCE[min(st["step_no"], len(CADENCE)) - 1] - CADENCE[min(step_no, len(CADENCE)) - 1]
        ex("UPDATE lead_steps SET due_on=? WHERE id=?", ((day + timedelta(days=off)).isoformat(), st["id"]), db=db)
        moved += 1
    return moved


def plan(db, lead_id, start=None):
    """Writes the whole schedule for a lead, once. Calling it again changes nothing."""
    start = start or S.today()
    if isinstance(start, str):
        start = datetime.strptime(start[:10], "%Y-%m-%d").date()
    if q("SELECT 1 FROM lead_steps WHERE lead_id=?", (lead_id,), one=True, db=db):
        return 0
    made = 0
    for i, off in enumerate(CADENCE, start=1):
        ex("""INSERT INTO lead_steps(lead_id,step_no,due_on) VALUES(?,?,?)""",
           (lead_id, i, (start + timedelta(days=off)).isoformat()), db=db)
        made += 1
    return made


# the buckets the owner reads the queue by: how long it has been since the person came in
BUCKETS = ((0, 0, "Asked today"), (1, 1, "Asked yesterday"), (2, 4, "Asked 3 days ago"), (5, 9, "Asked a week ago"),
           (10, 16, "Asked two weeks ago"), (17, 24, "Asked three weeks ago"), (25, 3650, "Asked 30 days ago"))


def reason_for(days):
    """The line that sits next to the person, so the caller knows why he is on the list before he dials."""
    if days <= 0:
        return "Asked today and did not book"
    if days == 1:
        return "Asked yesterday and did not book"
    if days <= 4:
        return "Asked 3 days ago and did not book"
    if days <= 9:
        return "Asked a week ago and did not book"
    if days <= 16:
        return "Asked two weeks ago and did not book"
    if days <= 24:
        return "Asked three weeks ago and did not book"
    return "Asked 30 days ago and did not book"


def bucket_of(days):
    for lo, hi, label in BUCKETS:
        if lo <= days <= hi:
            return label
    return BUCKETS[-1][2]


def days_since(stamp, day=None):
    day = day or S.today()
    try:
        d = datetime.strptime((stamp or "")[:10], "%Y-%m-%d").date()
    except ValueError:
        return None
    return max(0, (day - d).days)


def queue(db, day=None):
    """People who came in and did not book, grouped by how long it has been. A person leaves this queue on his own
    the moment he books: a registered or lost lead, or an account with an enrollment, never appears here."""
    day = day or S.today()
    rows = q("""SELECT l.*, (SELECT COUNT(*) FROM enrollments e WHERE e.student_id=l.student_id
                                          AND e.status!='dropped') enrolled,
                       (SELECT COUNT(*) FROM lead_steps s WHERE s.lead_id=l.id AND s.status='due'
                          AND s.due_on<=?) due_now
                FROM leads l WHERE l.stage NOT IN ('registered','lost')""", (day.isoformat(),), db=db)
    out = {}
    for r in rows:
        if r["enrolled"]:
            continue
        d = days_since(r["created_at"], day)
        if d is None or d > 365:
            continue
        out.setdefault(bucket_of(d), []).append(dict(r, days=d, reason=reason_for(d)))
    order = [b[2] for b in BUCKETS]
    return [(label, sorted(out.get(label, []), key=lambda x: -x["days"])) for label in order if out.get(label)]


def accounts_without_booking(db, days=30, day=None):
    """Accounts made recently that never became a booking and were never logged as a lead, so they can be pulled
    into the queue with one press instead of being lost between the two records."""
    day = day or S.today()
    lo = (day - timedelta(days=days)).isoformat()
    return q("""SELECT u.id, u.name, u.phone, u.created_at FROM users u
                WHERE u.role='student' AND substr(u.created_at,1,10)>=?
                  AND NOT EXISTS (SELECT 1 FROM enrollments e WHERE e.student_id=u.id AND e.status!='dropped')
                  AND NOT EXISTS (SELECT 1 FROM leads l WHERE l.student_id=u.id)
                ORDER BY u.created_at DESC""", (lo,), db=db)


def state(step, day=None):
    """What a step is, right now: done, overdue, due today, or still coming."""
    day = day or S.today()
    if step["status"] == "done":
        return "done"
    if step["status"] == "skipped":
        return "skipped"
    due = (step["due_on"] or "")[:10]
    if not due:
        return "coming"
    if due < day.isoformat():
        return "overdue"
    if due == day.isoformat():
        return "due"
    return "coming"


def open_steps(db, day=None, lead_id=None):
    """Everything still waiting, soonest first, with the lead beside it."""
    day = day or S.today()
    sql = """SELECT s.*, l.name, l.phone, l.stage, l.owner_id FROM lead_steps s JOIN leads l ON l.id=s.lead_id
             WHERE s.status='due' AND l.stage NOT IN ('registered','lost')"""
    args = []
    if lead_id:
        sql += " AND s.lead_id=?"
        args.append(lead_id)
    sql += " ORDER BY s.due_on"
    return [dict(r, state=state(r, day)) for r in q(sql, args, db=db)]


def due_today(db, day=None):
    rows = open_steps(db, day)
    return [r for r in rows if r["state"] in ("due", "overdue")]


def _mirror(db, lead_id, user_id, note):
    """If the person already has an account with an open المتابعات record, the same words land there too, so there is
    one record and not two. Nothing new is created: no account, no follow-up."""
    if not note:
        return 0
    row = q("SELECT student_id FROM leads WHERE id=?", (lead_id,), one=True, db=db)
    sid = row["student_id"] if row else None
    if not sid:
        return 0
    f = q("SELECT id FROM followups WHERE student_id=? AND status!='resolved' ORDER BY id DESC LIMIT 1", (sid,), one=True, db=db)
    if not f:
        return 0
    from .services import log_contact_for
    log_contact_for(db, [f["id"]], "phone", note, user_id)
    return 1


def done(db, step_id, user_id, note=""):
    """A contact happened: the step closes with its date and the person who made it, and the lead's own log keeps
    the note, so the next step knows what was said."""
    st = q("SELECT * FROM lead_steps WHERE id=?", (step_id,), one=True, db=db)
    if not st:
        raise ValueError("This step does not exist.")
    ex("""UPDATE lead_steps SET status='done', done_at=datetime('now'), done_by=?, note=? WHERE id=?""",
       (user_id, (note or "")[:300], step_id), db=db)
    ex("""INSERT INTO lead_events(lead_id,stage,note,by_user) VALUES(?,?,?,?)""",
       (st["lead_id"], "", ("اتصال: " + (note or ""))[:200], user_id), db=db)
    ex("""UPDATE leads SET updated_at=datetime('now'),
          next_action_at=(SELECT MIN(due_on) FROM lead_steps WHERE lead_id=? AND status='due') WHERE id=?""",
       (st["lead_id"], st["lead_id"]), db=db)
    reanchor(db, st["lead_id"], st["step_no"])
    _mirror(db, st["lead_id"], user_id, note)
    return st["lead_id"]


def contact(db, lead_id, user_id, note=""):
    """A contact on a lead: the note keeps its date and the person who made it, the next due step closes with it, and
    the next one moves to the front. Works whether or not a step was due that day."""
    if not q("SELECT 1 FROM leads WHERE id=?", (lead_id,), one=True, db=db):
        raise ValueError("This lead does not exist.")
    ex("""INSERT INTO lead_events(lead_id,stage,note,by_user) VALUES(?,?,?,?)""",
       (lead_id, "", ("اتصال: " + (note or ""))[:200], user_id), db=db)
    nxt = q("""SELECT id, step_no FROM lead_steps WHERE lead_id=? AND status='due' ORDER BY due_on LIMIT 1""",
            (lead_id,), one=True, db=db)
    if nxt:
        ex("""UPDATE lead_steps SET status='done', done_at=datetime('now'), done_by=?, note=? WHERE id=?""",
           (user_id, (note or "")[:300], nxt["id"]), db=db)
        reanchor(db, lead_id, nxt["step_no"])
    ex("""UPDATE leads SET updated_at=datetime('now'),
          next_action_at=(SELECT MIN(due_on) FROM lead_steps WHERE lead_id=? AND status='due') WHERE id=?""",
       (lead_id, lead_id), db=db)
    _mirror(db, lead_id, user_id, note)
    return lead_id


def skip(db, step_id, user_id):
    ex("UPDATE lead_steps SET status='skipped', done_at=datetime('now'), done_by=? WHERE id=?", (user_id, step_id), db=db)

# ---------- the daily nudge ----------
def _q(db, sql, a=(), one=False):
    from .db import q as _q2
    return _q2(sql, a, one=one, db=db)


def notify(db, roles, body, link, dedupe):
    """A notification for each active person in those roles. Returns how many were sent."""
    from .services import send_message
    n = 0
    marks = ",".join("?" * len(roles))
    for r in _q(db, "SELECT id FROM users WHERE active=1 AND role IN (%s)" % marks, tuple(roles)):
        if send_message(db, r["id"], "lead_due", body, dedupe=dedupe, link=link):
            n += 1
    return n


def daily(db, today=None):
    """Once a day: tell the admin and the ops team who is waiting for a call, and tell the owner when a
    lead has been sitting past its day with nobody writing anything. Nothing goes to any customer."""
    today = today or __import__("zia.services", fromlist=["x"]).today()
    due = due_today(db, today)
    if due:
        body = ("فيه عميل واحد مستني مكالمة النهاردة." if len(due) == 1
                else "فيه %d عميل مستنيين مكالمة النهاردة." % len(due))
        notify(db, ("admin", "ops"), body,
               "/admin/today", "lead_due:%s" % today.isoformat())
    try:
        from . import docs as _docs
        _docs.due_today(db, today)
    except Exception:
        pass
    late = _q(db, """SELECT COUNT(DISTINCT l.id) c FROM lead_steps s JOIN leads l ON l.id=s.lead_id
                     WHERE s.status='due' AND s.due_on < date(?, '-2 day')
                       AND l.stage NOT IN ('registered','lost')""", (today.isoformat(),), one=True)["c"]
    if late:
        notify(db, ("owner",),
               ("فيه عميل واحد عدّى ميعاد المتابعة بتاعته ومحدش سجل حاجة." if late == 1
                else "فيه %d عميل عدّوا ميعاد المتابعة بتاعتهم ومحدش سجل حاجة." % late),
               "/admin/today", "lead_esc:%s" % today.isoformat())
    return len(due), late
