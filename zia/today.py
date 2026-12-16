"""Who came in today, and what each one actually did.

The screen exists so a person can be called while the interest is still warm: an account created this morning, a
number left on the site, and the exact place each one stopped. Everything here is read live from the tables the site
already writes, so a new arrival shows up on the next look, not after a nightly run.
"""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from flask import abort, g, redirect, render_template, request, url_for

from . import cadence as C
from . import sales as SALES
from . import services as S
from .db import audit, q

CAIRO = ZoneInfo("Africa/Cairo")

STEP_NAMES = (
    ("/placement", "The placement test"),
    ("/stories", "The free development plan"),
    ("/courses", "The courses"),
    ("/course", "A course page"),
    ("/trial", "The free lecture"),
    ("/meeting", "The oral placement test"),
    ("/register", "Registration"),
    ("/login", "Sign-in"),
)


def utc_bounds(day):
    """The academy's day as UTC strings. Everything the site writes carries a UTC time, so a student who registers
    at one in the morning in Cairo must land on today's list, not yesterday's."""
    start = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=CAIRO)
    end = start + timedelta(days=1)
    fmt = "%Y-%m-%d %H:%M:%S"
    return start.astimezone(ZoneInfo("UTC")).strftime(fmt), end.astimezone(ZoneInfo("UTC")).strftime(fmt)


SOURCE_NAMES = {"manual": "Logged by the office", "site": "From the site", "whatsapp": "WhatsApp",
                "call": "A phone call", "walkin": "Came in person"}


def source_name(src):
    return SOURCE_NAMES.get((src or "").strip().lower(), src or "")


def step_name(path):
    """The place a person stopped, in words rather than a URL."""
    p = (path or "").split("?")[0]
    for prefix, label in STEP_NAMES:
        if p.startswith(prefix):
            return label
    return p or "—"


def rows_for(db, day):
    """Everyone who arrived that day: accounts created, and numbers left without an account. One row per person,
    with the journey counted from what the site already recorded."""
    lo, hi = utc_bounds(day)
    accounts = q("""SELECT u.id, u.name, u.phone, u.email, u.created_at,
                      (SELECT COUNT(*) FROM site_views v WHERE v.user_id=u.id AND v.day=?) pages,
                      (SELECT MAX(v.at) FROM site_views v WHERE v.user_id=u.id AND v.day=?) last_at,
                      (SELECT v.path FROM site_views v WHERE v.user_id=u.id AND v.day=?
                        ORDER BY v.at DESC, v.id DESC LIMIT 1) last_path,
                      (SELECT COUNT(*) FROM audit a WHERE a.user_id=u.id AND a.action='viewed_course'
                        AND a.at>=? AND a.at<?) viewed,
                      (SELECT COUNT(*) FROM audit a WHERE a.user_id=u.id AND a.action='placement_started'
                        AND a.at>=? AND a.at<?) p_started,
                      (SELECT COUNT(*) FROM audit a WHERE a.user_id=u.id AND a.action='placement_done'
                        AND a.at>=? AND a.at<?) p_done
                    FROM users u WHERE u.created_at>=? AND u.created_at<? AND u.role='student'
                    ORDER BY u.created_at""", (day, day, day, lo, hi, lo, hi, lo, hi, lo, hi), db=db)
    out = []
    seen_phone = set()
    for a in accounts:
        out.append(dict(kind="account", uid=a["id"], name=a["name"], phone=a["phone"] or "", email=a["email"] or "",
                        at=a["created_at"], pages=a["pages"], last_at=a["last_at"], last_path=a["last_path"],
                        viewed=a["viewed"], p_started=a["p_started"], p_done=a["p_done"],
                        trial=0, intro=0, enrolled=0, lead_id=None, note="", follow=None, stage="", owner=None,
                        source=""))
        if a["phone"]:
            seen_phone.add(S.norm_phone(a["phone"]) or a["phone"])
    for l in q("""SELECT * FROM leads WHERE created_at>=? AND created_at<? ORDER BY created_at""", (lo, hi), db=db):
        ph = S.norm_phone(l["phone"]) or (l["phone"] or "")
        if ph and ph in seen_phone:
            # the same person registered as well: one row, the account one, with the number it came from
            for r in out:
                if (S.norm_phone(r["phone"]) or r["phone"]) == ph:
                    r["note"] = l["note"] or r["note"]
            continue
        out.append(dict(kind="number", uid=None, name=l["name"], phone=l["phone"] or "", email="",
                        at=l["created_at"], pages=0, last_at=None, last_path=None, viewed=0, p_started=0, p_done=0,
                        trial=0, intro=0, enrolled=0, lead_id=l["id"], note=l["note"] or "",
                        follow=(l["next_action_at"] or ""), stage=l["stage"], owner=l["owner_id"],
                        source=l["source"] or ""))
    ids = [r["uid"] for r in out if r["uid"]]
    if ids:
        marks = ",".join("?" * len(ids))
        trial = {x["student_id"]: x["c"] for x in q(
            """SELECT student_id, COUNT(*) c FROM trial_requests WHERE created_at>=? AND created_at<?
               AND student_id IN (%s) GROUP BY student_id""" % marks, [lo, hi] + ids, db=db)}
        intro = {x["student_id"]: x["c"] for x in q(
            """SELECT student_id, COUNT(*) c FROM intro_requests WHERE created_at>=? AND created_at<?
               AND student_id IN (%s) GROUP BY student_id""" % marks, [lo, hi] + ids, db=db)}
        enr = {x["student_id"]: x["c"] for x in q(
            """SELECT student_id, COUNT(*) c FROM enrollments WHERE created_at>=? AND created_at<?
               AND student_id IN (%s) GROUP BY student_id""" % marks, [lo, hi] + ids, db=db)}
        for r in out:
            if r["uid"]:
                r["trial"] = trial.get(r["uid"], 0)
                r["intro"] = intro.get(r["uid"], 0)
                r["enrolled"] = enr.get(r["uid"], 0)
    out.sort(key=lambda r: (r["at"] or ""), reverse=True)
    return out


def register_today(app, ns):
    need = ns.need

    @app.route("/admin/today", methods=["GET", "POST"])
    @need("owner", "admin", "ops")
    def admin_today():
        """دخلوا النهاردة: who arrived today and where each one stopped, live from the site's own tables. A lead
        logged here is the same lead the sales inbox works, not a second list."""
        if not g.user or g.user["role"] not in ("owner", "admin", "ops"):
            abort(403)
        db = ns.get_db()
        if request.method == "POST":
            if request.form.get("action") == "promote":
                uid = ns.to_int(request.form.get("uid"))
                u = q("SELECT * FROM users WHERE id=? AND role='student'", (uid,), one=True, db=db)
                if u:
                    lid = SALES.add_lead(db, u["name"], u["phone"] or "", "site", g.user["id"],
                                         "عمل حساب وما حجزش", user_id=g.user["id"])
                    ex_ = "UPDATE leads SET student_id=? WHERE id=?"
                    db.execute(ex_, (uid, lid))
                    db.commit()
                    audit(g.user["id"], "lead_promoted_from_account", "%s %s" % (uid, lid), db=db)
                    db.commit()
                    ns.flash_(ns.tr(g.lang, "He is in the queue now."))
                return redirect(url_for("admin_today"))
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
                return redirect(url_for("admin_today", day=request.form.get("day") or ""))
            if request.form.get("action") == "skip":
                C.skip(db, ns.to_int(request.form.get("step")), g.user["id"])
                audit(g.user["id"], "lead_step_skipped", request.form.get("step") or "", db=db)
                db.commit()
                return redirect(url_for("admin_today", day=request.form.get("day") or ""))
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
            return redirect(url_for("admin_today"))
        day = (request.args.get("day") or "")[:10] or S.today().isoformat()
        rows = rows_for(db, day)
        return render_template("admin/today.html", rows=rows, day=day, today=S.today().isoformat(),
                               groups=C.queue(db, S.today()), loose=C.accounts_without_booking(db, 30),
                               step_state=C.state, source_name=source_name,
                               accounts=len([r for r in rows if r["kind"] == "account"]),
                               numbers=len([r for r in rows if r["kind"] == "number"]),
                               step_name=step_name)
