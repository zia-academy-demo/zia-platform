"""Who came in, and what each one actually did.

The screen exists so a person can be called while the interest is still warm: an account created this morning, a
number left on the site, and the exact place each one stopped. Everything here is read live from the tables the site
already writes, so a new arrival shows up on the next look, not after a nightly run.

The screen answers one question: who do I call today. The four boxes at the top are the whole period at a glance,
each one opening the people behind its number, and the table underneath puts the one who has been waiting longest
first, with the words of what he is waiting for instead of a queue he cannot read.
"""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from flask import abort, g, redirect, render_template, request, url_for

from . import cadence as C
from . import sales as SALES
from . import services as S
from .db import audit, q

CAIRO = ZoneInfo("Africa/Cairo")
UTC = ZoneInfo("UTC")

STEP_NAMES = (
    ("/placement", "The placement test"),
    ("/stories", "The free development plan"),
    ("/courses", "The courses"),
    ("/course", "A course page"),
    ("/trial", "The free lecture"),
    ("/meeting", "The oral placement test"),
    ("/register", "Registration"),
    ("/login", "Sign-in"),
    ("/articles", "The articles"),
)

SEGMENTS = ("", "accounts", "visitors", "tested", "untested")


def utc_bounds(day):
    """The academy's day as UTC strings. Everything the site writes carries a UTC time, so a student who registers
    at one in the morning in Cairo must land on today's list, not yesterday's."""
    start = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=CAIRO)
    end = start + timedelta(days=1)
    fmt = "%Y-%m-%d %H:%M:%S"
    return start.astimezone(UTC).strftime(fmt), end.astimezone(UTC).strftime(fmt)


def period(a, b):
    """The two ends of the period the way the site stores them: from the first minute of the first day in Cairo to
    the first minute of the day after the last, both in UTC."""
    return utc_bounds(a)[0], utc_bounds(b)[1]


def cairo_day(stamp):
    """The day the person himself would name. Stored times are UTC and the office reads Cairo."""
    s = str(stamp or "").strip()
    if not s:
        return None
    try:
        d = datetime.fromisoformat(s)
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=UTC)
    return d.astimezone(CAIRO).date()


def days_waiting(stamp, today=None):
    """How many days he has been waiting, counted from the day he came in."""
    d = cairo_day(stamp)
    if not d:
        return 0
    return max(0, ((today or S.today()) - d).days)


def wait_words(days, lang):
    """The length of the wait in the words of the interface: one day, two days, three days, eighteen days."""
    if days <= 0:
        return ""
    if lang == "ar":
        if days == 1:
            return "يوم"
        if days == 2:
            return "يومين"
        if days <= 10:
            return "%d أيام" % days
        return "%d يوم" % days
    return "1 day" if days == 1 else "%d days" % days


SOURCE_NAMES = {"manual": "Logged by the office", "site": "From the site", "whatsapp": "WhatsApp",
                "call": "A phone call", "walkin": "Came in person"}


def source_name(src):
    return SOURCE_NAMES.get((src or "").strip().lower(), src or "")


def step_name(path):
    """The place a person stopped, in words rather than a URL."""
    p = (path or "").split("?")[0]
    if p in ("", "/"):
        return "The home page"
    for prefix, label in STEP_NAMES:
        if p.startswith(prefix):
            return label
    return p or "—"


def people_for(db, a, b):
    """Everyone who came in during the period: accounts created, and numbers left without an account. One row per
    person, with the journey counted from what the site already recorded and with the wait spelled out."""
    lo, hi = period(a, b)
    accounts = q("""SELECT u.id, u.name, u.phone, u.email, u.created_at FROM users u
                    WHERE u.role='student' AND u.created_at>=? AND u.created_at<? ORDER BY u.created_at""",
                 (lo, hi), db=db)
    ids = [x["id"] for x in accounts]
    pages, last_at, last_path, acts, attempts, enrolled = {}, {}, {}, {}, set(), {}
    if ids:
        marks = ",".join("?" * len(ids))
        for r in q("""SELECT user_id, COUNT(*) c, MAX(at) m FROM site_views
                      WHERE user_id IN (%s) AND day>=? AND day<=? GROUP BY user_id""" % marks,
                   ids + [a, b], db=db):
            pages[r["user_id"]] = r["c"]
            last_at[r["user_id"]] = r["m"]
        for r in q("""SELECT user_id, path FROM site_views WHERE id IN
                      (SELECT MAX(id) FROM site_views WHERE user_id IN (%s) AND day>=? AND day<=?
                        GROUP BY user_id)""" % marks, ids + [a, b], db=db):
            last_path[r["user_id"]] = r["path"]
        for r in q("""SELECT user_id, action, COUNT(*) c FROM audit WHERE user_id IN (%s) AND at>=? AND at<?
                      GROUP BY user_id, action""" % marks, ids + [lo, hi], db=db):
            acts.setdefault(r["user_id"], {})[r["action"]] = r["c"]
        attempts = {r["student_id"] for r in q(
            "SELECT DISTINCT student_id FROM placement_attempts WHERE student_id IN (%s)" % marks, ids, db=db)}
        enrolled = {r["student_id"]: r["m"] for r in q(
            """SELECT student_id, MAX(created_at) m FROM enrollments WHERE student_id IN (%s)
               AND status!='dropped' GROUP BY student_id""" % marks, ids, db=db)}
    out, seen_phone = [], set()
    for x in accounts:
        done = acts.get(x["id"], {}).get("placement_done", 0) or (1 if x["id"] in attempts else 0)
        out.append(dict(kind="account", uid=x["id"], lead_id=None, name=x["name"], phone=x["phone"] or "",
                        email=x["email"] or "", at=x["created_at"], pages=pages.get(x["id"], 0),
                        last_at=last_at.get(x["id"]), last_path=last_path.get(x["id"]),
                        viewed=acts.get(x["id"], {}).get("viewed_course", 0),
                        started=acts.get(x["id"], {}).get("placement_started", 0), done=done,
                        enrolled=1 if x["id"] in enrolled else 0, enrolled_at=enrolled.get(x["id"]),
                        stage="", note="", source="", due=None))
        if x["phone"]:
            seen_phone.add(S.norm_phone(x["phone"]) or x["phone"])
    for l in q("""SELECT l.*, (SELECT MIN(due_on) FROM lead_steps s WHERE s.lead_id=l.id AND s.status='due') due
                  FROM leads l WHERE l.created_at>=? AND l.created_at<? ORDER BY l.created_at""", (lo, hi), db=db):
        ph = S.norm_phone(l["phone"]) or (l["phone"] or "")
        if ph and ph in seen_phone:
            # the same person registered as well: one row, the account one, with the words the office wrote
            for r in out:
                if (S.norm_phone(r["phone"]) or r["phone"]) == ph:
                    r["note"] = l["note"] or r["note"]
                    r["lead_id"] = l["id"]
                    r["stage"] = l["stage"] or ""
                    r["due"] = l["due"]
            continue
        out.append(dict(kind="number", uid=None, lead_id=l["id"], name=l["name"], phone=l["phone"] or "",
                        email="", at=l["created_at"], pages=0, last_at=None, last_path=None, viewed=0,
                        started=0, done=0, enrolled=0, enrolled_at=None, stage=l["stage"] or "",
                        note=l["note"] or "", source=l["source"] or "", due=l["due"]))
    lang = g.get("lang", "ar")
    today = S.today()
    for r in out:
        r["days"] = days_waiting(r["at"], today)
        r["days_text"] = wait_words(r["days"], lang)
        _d = cairo_day(r["at"])
        r["since"] = _d.isoformat() if _d else (r["at"] or "")[:10]
        if r["enrolled"]:
            r["why"] = "In a group"
        elif r["done"]:
            r["why"] = "Finished the placement test, waiting for a group since %s"
        elif r["kind"] == "account":
            r["why"] = "Created an account and nobody called him since %s"
        else:
            r["why"] = "Left his number and is waiting for a call since %s"
        r["segs"] = {"accounts"} | ({"tested"} if r["done"] else {"untested"})
    # the one who has been waiting longest comes first, and anyone already in a group sits at the bottom: the page is
    # read from the top, and the first name is the first call
    out.sort(key=lambda r: (1 if r["enrolled"] else 0, -r["days"], r["name"] or ""))
    return out


def visitors_for(db, a, b):
    """The sessions that came, looked and left without an account. A session, not a person: the same man on two
    devices is counted twice, and he cannot be called, but he is the clearest sign of what the site is losing."""
    rows = q("""SELECT v.sid, COUNT(*) pages, MAX(v.at) last_at,
                  (SELECT x.path FROM site_views x WHERE x.sid=v.sid AND x.kind='page'
                    ORDER BY x.at DESC, x.id DESC LIMIT 1) last_path
                FROM site_views v WHERE v.kind='page' AND v.path<>'/login' AND v.day>=? AND v.day<=?
                  AND v.user_id IS NULL
                  AND v.sid NOT IN (SELECT sid FROM site_views WHERE user_id IS NOT NULL)
                GROUP BY v.sid ORDER BY last_at""", (a, b), db=db)
    lang = g.get("lang", "ar")
    out = []
    for r in rows:
        # site_views carries Cairo time already, so only the day/month order follows the interface
        when = (r["last_at"] or "")[:16]
        try:
            when = datetime.strptime(when, "%Y-%m-%d %H:%M").strftime(
                "%d/%m/%Y %H:%M" if lang == "ar" else "%m/%d/%Y %H:%M")
        except ValueError:
            pass
        out.append(dict(r, when=when))
    return out



def period_args():
    """The period on screen: two dates, one date, or the day an old link carried. A month back by default, because a
    single quiet day shows nothing and the page is read to find out who is still waiting."""
    today = S.today()
    one = (request.args.get("day") or "")[:10]
    a = (request.args.get("from") or "")[:10] or one or (today - timedelta(days=29)).isoformat()
    b = (request.args.get("to") or "")[:10] or one or today.isoformat()
    try:
        da = datetime.strptime(a, "%Y-%m-%d").date()
        db_ = datetime.strptime(b, "%Y-%m-%d").date()
    except ValueError:
        da = db_ = today
    if db_ < da:
        da, db_ = db_, da
    return da.isoformat(), db_.isoformat()


def register_today(app, ns):
    need = ns.need

    @app.route("/admin/today", methods=["GET", "POST"])
    @need("owner", "admin", "ops")
    def admin_today():
        """Who to call today: who came in during the period, what each one did on the site, and what he is waiting
        for since when. A lead logged here is the same lead the sales inbox works, not a second list."""
        if not g.user or g.user["role"] not in ("owner", "admin", "ops"):
            abort(403)
        db = ns.get_db()
        if request.method == "POST":
            back = {"from": request.form.get("from") or "", "to": request.form.get("to") or ""}
            if request.form.get("action") == "promote":
                uid = ns.to_int(request.form.get("uid"))
                u = q("SELECT * FROM users WHERE id=? AND role='student'", (uid,), one=True, db=db)
                if u:
                    lid = SALES.add_lead(db, u["name"], u["phone"] or "", "site", g.user["id"],
                                         "عمل حساب وما حجزش", user_id=g.user["id"])
                    db.execute("UPDATE leads SET student_id=? WHERE id=?", (uid, lid))
                    db.commit()
                    audit(g.user["id"], "lead_promoted_from_account", "%s %s" % (uid, lid), db=db)
                    db.commit()
                    ns.flash_(ns.tr(g.lang, "His follow-up has started, and he is in the follow-ups list."))
                return redirect(url_for("admin_today", **back))
            if request.form.get("action") == "contacted":
                try:
                    note = ns.clean(request.form.get("note"), 300)
                    step_id = ns.to_int(request.form.get("step"))
                    lead_id = ns.to_int(request.form.get("lead"))
                    if step_id:
                        lid = C.done(step_id, g.user["id"], note)
                    elif lead_id:
                        lid = C.contact(db, lead_id, g.user["id"], note)
                    else:
                        raise ValueError("Choose a person first.")
                    audit(g.user["id"], "lead_contacted", str(lid), db=db)
                    db.commit()
                    ns.flash_(ns.tr(g.lang, "The contact is recorded with its date and your name."))
                except ValueError as e:
                    db.rollback()
                    ns.flash_(ns.tr(g.lang, str(e)), "err")
                return redirect(url_for("admin_today", **back))
            name = ns.clean(request.form.get("name"), 80)
            phone = ns.clean(request.form.get("phone"), 20)
            note = ns.clean(request.form.get("note"), 200)
            if not name and not phone:
                ns.flash_(ns.tr(g.lang, "Write a name or a number."), "err")
            else:
                lid = SALES.add_lead(db, name or phone, phone, "manual", g.user["id"], note, user_id=g.user["id"])
                audit(g.user["id"], "lead_logged_today", "%s %s" % (lid, phone), db=db)
                db.commit()
                ns.flash_(ns.tr(g.lang, "The lead is logged. It is in the sales inbox and in the follow-ups."))
            return redirect(url_for("admin_today", **back))
        a, b = period_args()
        seg = request.args.get("seg", "")
        if seg not in SEGMENTS:
            seg = ""
        people = people_for(db, a, b)
        visitors = visitors_for(db, a, b)
        counts = dict(accounts=len([r for r in people if r["kind"] == "account"]),
                      tested=len([r for r in people if r["kind"] == "account" and r["done"]]),
                      untested=len([r for r in people if r["kind"] == "account" and not r["done"]]),
                      visitors=len(visitors))
        if seg == "visitors":
            rows = []
        elif seg:
            rows = [r for r in people if seg in r["segs"]]
        else:
            rows = people
        today = S.today()
        return render_template("admin/today.html", rows=rows, visitors=visitors if seg == "visitors" else [],
                               seg=seg, a=a, b=b, counts=counts,
                               today=today.isoformat(),
                               week=(today - timedelta(days=6)).isoformat(),
                               month=(today - timedelta(days=29)).isoformat(),
                               source_name=source_name, step_name=step_name)
