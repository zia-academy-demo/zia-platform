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
from .i18n import tr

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

SEGMENTS = ("", "all", "accounts", "visitors", "tested", "untested")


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



FOLLOWUP_KINDS = {"absence": "Was absent", "late": "Came late", "cancelled": "A lecture was postponed",
                  "unpaid": "Owes money", "renewal": "Renewal",
                  "placement": "Wants the placement test", "manual": "Asked for something"}


def touch_words(n, lang):
    """How many times he was spoken to, in the words of the office: first time, second time, third time."""
    if not n:
        return "Not yet" if lang != "ar" else "لسه"
    if lang == "ar":
        return {1: "أول مرة", 2: "تاني مرة", 3: "تالت مرة", 4: "رابعة مرة", 5: "خامسة مرة"}.get(n, "%d مرة" % n)
    return {1: "First time", 2: "Second time", 3: "Third time", 4: "Fourth time", 5: "Fifth time"}.get(n, "%d times" % n)


def called_today(db, lo, hi):
    """How many people were actually spoken to today: one person counts once, whether he is a lead, a student with a
    follow-up record, or both."""
    keys = set()
    for r in q("""SELECT e.lead_id, (SELECT student_id FROM leads WHERE id=e.lead_id) sid FROM lead_events e
                  WHERE e.at>=? AND e.at<? AND e.note LIKE 'اتصال%'""", (lo, hi), db=db):
        keys.add(("u", r["sid"]) if r["sid"] else ("l", r["lead_id"]))
    for r in q("""SELECT f.student_id sid FROM followup_log l JOIN followups f ON f.id=l.followup_id
                  WHERE l.at>=? AND l.at<?""", (lo, hi), db=db):
        keys.add(("u", r["sid"]))
    return len(keys)


def calls_for(db, day):
    """The call list of the day, built only from what the platform already records: the follow-up plan's own steps,
    the people who came in today, whoever is waiting for a placement test, and every open follow-up record. One row
    per person, with how many times he was spoken to, when the last time was, and the last words written on him.
    Whoever was spoken to today leaves the list until his next step comes round."""
    d = day.isoformat()
    lo, hi = utc_bounds(d)
    out = {}
    for l in q("""SELECT l.id, l.name, l.phone, l.stage, l.note, l.created_at, l.student_id,
                   (SELECT MIN(s.due_on) FROM lead_steps s WHERE s.lead_id=l.id AND s.status='due') due_on,
                   (SELECT s.id FROM lead_steps s WHERE s.lead_id=l.id AND s.status='due' ORDER BY s.due_on LIMIT 1) step_id,
                   (SELECT COUNT(*) FROM lead_events e WHERE e.lead_id=l.id AND e.note LIKE 'اتصال%') touches,
                   (SELECT MAX(e.at) FROM lead_events e WHERE e.lead_id=l.id AND e.note LIKE 'اتصال%') last_contact,
                   (SELECT e.note FROM lead_events e WHERE e.lead_id=l.id ORDER BY e.id DESC LIMIT 1) last_note,
                   (SELECT COUNT(*) FROM enrollments e WHERE e.student_id=l.student_id AND e.status!='dropped') enrolled,
                   (SELECT COUNT(*) FROM lead_events e WHERE e.lead_id=l.id AND e.at>=? AND e.at<? AND e.note LIKE 'اتصال%') today
                 FROM leads l WHERE l.stage NOT IN ('registered','lost')""", (lo, hi), db=db):
        if l["enrolled"] or l["today"]:
            continue
        why = []
        if l["due_on"] and l["due_on"] <= d:
            why.append("The follow-up plan")
        if lo <= (l["created_at"] or "") < hi:
            why.append("Came in today")
        if l["stage"] == "placement":
            why.append("Wants the placement test")
        if not why:
            continue
        key = ("u", l["student_id"]) if l["student_id"] else ("l", l["id"])
        out[key] = dict(kind="lead", lead_id=l["id"], followup_id=None, uid=l["student_id"], name=l["name"],
                        phone=l["phone"] or "", why=why, touches=l["touches"], last_contact=l["last_contact"],
                        last_note=l["last_note"] or l["note"] or "", step_id=l["step_id"], due_on=l["due_on"],
                        fids=[], kinds=[], assigned_to=None)
    for f in q("""SELECT f.id, f.kind, f.note, f.next_action_at, f.assigned_to, u.id uid, u.name, u.phone,
                  (SELECT COUNT(*) FROM followup_log l WHERE l.followup_id=f.id) touches,
                  (SELECT MAX(l.at) FROM followup_log l WHERE l.followup_id=f.id) last_contact,
                  (SELECT l.note FROM followup_log l WHERE l.followup_id=f.id ORDER BY l.id DESC LIMIT 1) last_note,
                  (SELECT COUNT(*) FROM followup_log l WHERE l.followup_id=f.id AND l.at>=? AND l.at<?) today
                FROM followups f JOIN users u ON u.id=f.student_id WHERE f.status!='resolved'""", (lo, hi), db=db):
        if f["today"]:
            continue
        if f["next_action_at"] and (f["next_action_at"] or "")[:10] > d:
            continue
        key = ("u", f["uid"])
        row = dict(kind="followup", lead_id=None, followup_id=f["id"], uid=f["uid"], name=f["name"],
                   phone=f["phone"] or "", why=[FOLLOWUP_KINDS.get(f["kind"], "Asked for something")],
                   touches=f["touches"], last_contact=f["last_contact"],
                   last_note=f["last_note"] or f["note"] or "", step_id=None, due_on=f["next_action_at"],
                   fids=[f["id"]], kinds=[f["kind"]], assigned_to=f["assigned_to"] or None)
        if key in out:
            out[key]["why"] = out[key]["why"] + [w for w in row["why"] if w not in out[key]["why"]]
            out[key]["followup_id"] = f["id"]
            out[key]["fids"] = out[key].get("fids", []) + [f["id"]]
            if f["kind"] not in out[key].setdefault("kinds", []):
                out[key]["kinds"].append(f["kind"])
            out[key]["assigned_to"] = out[key].get("assigned_to") or (f["assigned_to"] or None)
        else:
            out[key] = row
    # anyone who came in today, and anyone nobody has spoken to yet: the list keeps him until somebody calls, so a
    # man who arrived after the shift is still at the top of the page in the morning. A student already in a group is
    # not chased here — his reasons arrive as their own follow-ups.
    since = (day - timedelta(days=30)).isoformat()
    for a in q("""SELECT u.id, u.name, u.phone, u.created_at,
                    (SELECT COUNT(*) FROM enrollments e WHERE e.student_id=u.id AND e.status!='dropped') enrolled,
                    (SELECT COUNT(*) FROM leads l JOIN lead_events e ON e.lead_id=l.id
                       WHERE l.student_id=u.id AND e.note LIKE 'اتصال%') calls,
                    (SELECT COUNT(*) FROM followup_log fl JOIN followups f ON f.id=fl.followup_id
                       WHERE f.student_id=u.id) fcalls,
                    (SELECT COUNT(*) FROM site_views v WHERE v.user_id=u.id AND v.day=?) seen_today
                  FROM users u WHERE u.role='student' AND u.created_at>=?""", (d, since), db=db):
        key = ("u", a["id"])
        if key in out or a["enrolled"]:
            continue
        why = []
        if lo <= (a["created_at"] or "") < hi:
            why.append("Came in today")
        if a["seen_today"]:
            why.append("Opened the platform today")
        if not (a["calls"] or a["fcalls"]):
            why.append("Nobody has called him yet")
        if not why:
            continue
        out[key] = dict(kind="account", lead_id=None, followup_id=None, uid=a["id"], name=a["name"],
                        phone=a["phone"] or "", why=why, touches=a["calls"] + a["fcalls"],
                        last_contact=None, last_note="", step_id=None, due_on=None,
                        fids=[], kinds=[], assigned_to=None)
    rows = []
    for r in out.values():
        r["days"] = days_waiting(r["last_contact"], day) if r["last_contact"] else None
        r["touch_text"] = touch_words(r["touches"], g.get("lang", "ar"))
        r["days_text"] = wait_words(r["days"] or 0, g.get("lang", "ar"))
        rows.append(r)
    # the plan's own steps first, the most overdue at the top, then the people who came in today
    rows.sort(key=lambda r: (0 if "The follow-up plan" in r["why"] else 1, r["due_on"] or "9999", r["name"] or ""))
    return rows


WA_OPENERS = {
    "absence": "Hi %s, we missed you in your last sessions. Is everything okay?",
    "late": "Hi %s, we noticed you came late. Is there anything we can help with?",
    "unpaid": "Hi %s, your level payment is still pending. Can we help?",
    "renewal": "Hi %s, congratulations on finishing your level! Ready for the next one?",
}


def wa_for(row, lang="ar"):
    """The WhatsApp link for the number on the row, opening with the reason he is on the list."""
    phone = (row.get("phone") or "").strip()
    if not phone:
        return ""
    opener = WA_OPENERS.get((row.get("kinds") or [""])[0], "Hi %s,")
    first = (row.get("name") or "").strip().split(" ")[0]
    return S.wa_link(phone, tr(lang, opener) % first)


def narrow_calls(rows, kind="", who="all", me=None):
    """The call list after the two filters: the reason he is on it, and who owns him. A person carries every open
    follow-up he has, so a reason filter keeps him when any of them is that reason."""
    out = []
    for r in rows:
        if kind == "account":
            if r.get("kind") != "account":
                continue
        elif kind and kind not in (r.get("kinds") or []):
            continue
        if who == "mine" and (r.get("assigned_to") or 0) != me:
            continue
        if who == "none" and r.get("assigned_to"):
            continue
        out.append(r)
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
            back = {"from": request.form.get("from") or "", "to": request.form.get("to") or "",
                    "kind": request.form.get("kind") or "", "who": request.form.get("who") or ""}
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
                        lid = C.done(db, step_id, g.user["id"], note)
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
            if request.form.get("action") == "called":
                kind = request.form.get("kind") or ""
                note = ns.clean(request.form.get("note"), 300)
                try:
                    if kind == "lead":
                        lid = ns.to_int(request.form.get("lead"))
                        step = ns.to_int(request.form.get("step"))
                        if step:
                            C.done(db, step, g.user["id"], note)
                        elif lid:
                            C.contact(db, lid, g.user["id"], note)
                        else:
                            raise ValueError("Choose a person first.")
                    elif kind == "followup":
                        # one man can carry several open records: the call is written on every one of them, so the
                        # office writes what was said once instead of once per reason
                        fids = [ns.to_int(x) for x in (request.form.get("fids") or "").split(",") if ns.to_int(x)]
                        fid = ns.to_int(request.form.get("followup"))
                        if fid and fid not in fids:
                            fids.insert(0, fid)
                        if not fids:
                            raise ValueError("This follow-up does not exist.")
                        close = request.form.get("outcome") == "close"
                        if close and not note:
                            raise ValueError("Write a line about what happened before you close it.")
                        for one in fids:
                            if not q("SELECT 1 FROM followups WHERE id=?", (one,), one=True, db=db):
                                raise ValueError("This follow-up does not exist.")
                            n = q("SELECT COUNT(*) c FROM followup_log WHERE followup_id=?", (one,), one=True, db=db)["c"]
                            nxt = (S.today() + timedelta(days=C.gap_after(n + 1))).isoformat()
                            S.log_contact_for(db, [one], "call", note or "اتصال", g.user["id"],
                                              next_action_at=None if close else nxt, resolve=close)
                    elif kind == "account":
                        uid = ns.to_int(request.form.get("uid"))
                        u = q("SELECT * FROM users WHERE id=? AND role='student'", (uid,), one=True, db=db)
                        if not u:
                            raise ValueError("This person does not exist.")
                        lid = SALES.add_lead(db, u["name"], u["phone"] or "", "site", g.user["id"], note,
                                             user_id=g.user["id"])
                        db.execute("UPDATE leads SET student_id=? WHERE id=?", (uid, lid))
                        db.commit()
                        st = q("SELECT id FROM lead_steps WHERE lead_id=? ORDER BY step_no LIMIT 1", (lid,),
                               one=True, db=db)
                        if st:
                            C.done(db, st["id"], g.user["id"], note)
                    else:
                        raise ValueError("Choose a person first.")
                    audit(g.user["id"], "lead_contacted", kind, db=db)
                    db.commit()
                    if request.form.get("outcome") == "close":
                        ns.flash_(ns.tr(g.lang, "The follow-up is closed with what was said."))
                    else:
                        ns.flash_(ns.tr(g.lang, "The call is recorded with its date, your name and what was said."))
                except ValueError as e:
                    db.rollback()
                    ns.flash_(ns.tr(g.lang, str(e)), "err")
                return redirect(url_for("admin_today", **back))
            if request.form.get("action") == "phone":
                # the number is written where the person is already standing: the call list, without a trip to his file
                raw = ns.clean(request.form.get("phone"), 20)
                digits = "".join(ch for ch in raw if ch.isdigit())
                uid = ns.to_int(request.form.get("uid"))
                lead = ns.to_int(request.form.get("lead"))
                try:
                    if len(digits) < 7 or len(digits) > 15:
                        raise ValueError("Write a number first.")
                    if uid:
                        if not q("SELECT 1 FROM users WHERE id=? AND role='student'", (uid,), one=True, db=db):
                            raise ValueError("This person does not exist.")
                        db.execute("UPDATE users SET phone=? WHERE id=?", (raw, uid))
                        audit(g.user["id"], "phone_saved", "%s %s" % (uid, digits), db=db)
                    elif lead:
                        if not q("SELECT 1 FROM leads WHERE id=?", (lead,), one=True, db=db):
                            raise ValueError("This person does not exist.")
                        db.execute("UPDATE leads SET phone=? WHERE id=?", (raw, lead))
                        audit(g.user["id"], "phone_saved_lead", "%s %s" % (lead, digits), db=db)
                    else:
                        raise ValueError("Choose a person first.")
                    db.commit()
                    ns.flash_(ns.tr(g.lang, "The number is saved."))
                except ValueError as e:
                    db.rollback()
                    ns.flash_(ns.tr(g.lang, str(e)), "err")
                return redirect(url_for("admin_today", **back))
            if request.form.get("action") == "assign":
                uid = ns.to_int(request.form.get("uid"))
                to = ns.to_int(request.form.get("assigned_to"))
                fids = [x["id"] for x in q("SELECT id FROM followups WHERE student_id=? AND status!='resolved'",
                                           (uid,), db=db)]
                if not fids:
                    ns.flash_(ns.tr(g.lang, "This person has no open follow-up."), "err")
                    return redirect(url_for("admin_today", **back))
                if to and not q("""SELECT 1 FROM users WHERE id=? AND active=1 AND COALESCE(deleted_at,'')=''
                                   AND role IN ('owner','admin','ops','supervisor','teacher')""", (to,), one=True, db=db):
                    to = None
                for one in fids:
                    db.execute("UPDATE followups SET assigned_to=? WHERE id=?", (to or None, one))
                audit(g.user["id"], "followup_assign", "%s:%s" % (uid, to or 0), db=db)
                db.commit()
                if to:
                    him = q("SELECT name FROM users WHERE id=?", (uid,), one=True, db=db)
                    lu = q("SELECT lang FROM users WHERE id=?", (to,), one=True, db=db)
                    S.send_message(db, to, "followup_assigned",
                                   ns.tr((lu or {}).get("lang") or g.lang,
                                         "A follow-up was assigned to you: %s.") % ((him or {}).get("name") or ""),
                                   wa=False, link="/admin/followups")
                    db.commit()
                ns.flash_(ns.tr(g.lang, "The follow-up is his now."))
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
        elif seg == "all":
            rows = people
        elif seg:
            rows = [r for r in people if seg in r["segs"]]
        else:
            rows = []
        today_day = S.today()
        calls = calls_for(db, today_day) if not seg else []
        kind = request.args.get("kind", "")
        if kind != "account" and kind not in FOLLOWUP_KINDS:
            kind = ""
        who = request.args.get("who", "all")
        if who not in ("all", "mine", "none"):
            who = "all"
        calls_total = len(calls)
        if calls and (kind or who != "all"):
            calls = narrow_calls(calls, kind, who, g.user["id"])
        for r in calls:
            r["wa"] = wa_for(r, g.lang)
        staff = q("""SELECT id, name FROM users WHERE role IN ('owner','admin','ops','supervisor','teacher')
                     AND active=1 AND COALESCE(deleted_at,'')='' ORDER BY name""", db=db)
        lo, hi = utc_bounds(today_day.isoformat())
        today = S.today()
        return render_template("admin/today.html", rows=rows, visitors=visitors if seg == "visitors" else [],
                               seg=seg, a=a, b=b, counts=counts, calls=calls,
                               called=called_today(db, lo, hi),
                               today=today.isoformat(),
                               week=(today - timedelta(days=6)).isoformat(),
                               month=(today - timedelta(days=29)).isoformat(),
                               source_name=source_name, step_name=step_name,
                               kind=kind, who=who, kinds=FOLLOWUP_KINDS, calls_total=calls_total,
                               staff_people=staff, staff_names={x["id"]: x["name"] for x in staff})
