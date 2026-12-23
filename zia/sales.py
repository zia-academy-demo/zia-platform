"""Sales: the leads inbox, the journey from a lead to a registered student, the follow-up date and the lost reason.

Stages are the owner's own words from the sheet (2026-12-07): ليد -> تحديد المستوى -> Visitor -> waiting -> مسجل,
with Lost off to the side. A sales person sees only his own leads; the owner and the operation manager see everyone
plus the conversion by source and who closes the most.
"""
from flask import abort, g, redirect, render_template, request, url_for

from . import services as S
from .db import audit, ex, get_db, get_setting, q, set_setting

STAGES = ("lead", "placement", "visitor", "waiting", "registered", "lost")
STAGE_AR = {"lead": "ليد", "placement": "تحديد المستوى", "visitor": "الزوار", "waiting": "الانتظار",
            "registered": "مسجل", "lost": "مرفوض"}
SOURCES = ("From Others", "Facebook", "Instagram", "TikTok", "WhatsApp", "Google", "Friend", "Walk-in", "Call")
REASONS = ("غالي", "بعيد", "مش فاضي", "ماعجبوش", "غيّر رأيه", "مردش", "رقم غلط", "أخرى")
SEES_ALL = ("owner", "admin", "management", "ops", "supervisor")


def sees_all(user):
    return bool(user) and (user["role"] in SEES_ALL)


def my_leads_filter(user):
    """A sales person is scoped to his own leads; everyone above him sees the lot."""
    if sees_all(user):
        return "", []
    return " AND owner_id=?", [user["id"]]


def add_lead(db, name, phone, source, owner_id, note="", user_id=None):
    lid = ex("""INSERT INTO leads(name,phone,source,owner_id,note,stage_at) VALUES(?,?,?,?,?,?)""",
             (name.strip()[:80], (phone or "").strip()[:20], (source or "").strip()[:40], owner_id or None,
              (note or "")[:400], S.today().isoformat()), db=db)
    ex("INSERT INTO lead_events(lead_id,stage,note,by_user) VALUES(?,?,?,?)", (lid, "lead", (note or "")[:200], user_id), db=db)
    # the cadence is written with the lead, so a due follow-up exists from the first day
    from . import cadence as C
    C.plan(db, lid)
    return lid


def move_stage(db, lead_id, stage, note="", reason="", user_id=None, next_action_at=None):
    if stage not in STAGES:
        raise ValueError("Unknown stage.")
    lead = q("SELECT * FROM leads WHERE id=?", (lead_id,), one=True, db=db)
    if not lead:
        raise ValueError("This lead does not exist.")
    ex("""UPDATE leads SET stage=?, stage_at=?, updated_at=datetime('now'), lost_reason=?, note=CASE WHEN ?!='' THEN ? ELSE note END
          WHERE id=?""",
       (stage, S.today().isoformat(), (reason or "")[:120] if stage == "lost" else "", note or "", note or "", lead_id), db=db)
    if next_action_at is not None:
        ex("UPDATE leads SET next_action_at=? WHERE id=?", (next_action_at, lead_id), db=db)
    ex("INSERT INTO lead_events(lead_id,stage,note,by_user) VALUES(?,?,?,?)", (lead_id, stage, (note or reason or "")[:200], user_id), db=db)
    return stage


def leads(db, user, stage="", mine="", today_only=False):
    sql = """SELECT l.*, u.name ownername,
                    CAST(julianday(date('now')) - julianday(COALESCE(NULLIF(l.stage_at,''), l.created_at)) AS INTEGER) days
             FROM leads l LEFT JOIN users u ON u.id=l.owner_id WHERE 1=1"""
    args = []
    where, wargs = my_leads_filter(user)
    sql += where
    args += wargs
    if stage:
        sql += " AND l.stage=?"
        args.append(stage)
    if mine == "1":
        sql += " AND l.owner_id=?"
        args.append(user["id"])
    if today_only:
        sql += " AND l.next_action_at!='' AND l.next_action_at<=date('now') AND l.stage NOT IN ('registered','lost')"
    return q(sql + " ORDER BY COALESCE(NULLIF(l.next_action_at,''), '9999') ASC, l.id DESC", tuple(args), db=db)


def counts(db, user):
    where, args = my_leads_filter(user)
    out = {}
    for r in q("SELECT stage, COUNT(*) c FROM leads l WHERE 1=1" + where + " GROUP BY stage", tuple(args), db=db):
        out[r["stage"]] = r["c"]
    out["all"] = sum(out.values())
    out["due"] = q("SELECT COUNT(*) c FROM leads l WHERE 1=1" + where +
                   " AND l.next_action_at!='' AND l.next_action_at<=date('now') AND l.stage NOT IN ('registered','lost')",
                   tuple(args), one=True, db=db)["c"]
    return out


def by_source(db):
    return q("""SELECT COALESCE(NULLIF(source,''),'—') src, COUNT(*) n,
                       SUM(stage='registered') won
                FROM leads GROUP BY src ORDER BY n DESC""", db=db)


def by_owner(db):
    return q("""SELECT u.name, COUNT(*) n, SUM(l.stage='registered') won
                FROM leads l JOIN users u ON u.id=l.owner_id GROUP BY l.owner_id ORDER BY won DESC, n DESC""", db=db)


def register_sales(app, ns):
    need = ns.need
    commit = ns.commit
    flash_ = ns.flash_
    to_int = ns.to_int
    clean = ns.clean
    tr = ns.tr

    def guard(fn):
        from functools import wraps

        @wraps(fn)
        def wrap(*a, **kw):
            if not g.user or g.user["role"] not in ("owner", "admin", "management", "ops", "supervisor"):
                abort(403)
            return fn(*a, **kw)
        return wrap

    @app.route("/sales", methods=["GET", "POST"])
    @need()
    @guard
    def sales_home():
        db = get_db()
        if request.method == "POST":
            name = clean(request.form.get("name"), 80)
            if not name:
                flash_(tr(g.lang, "A name is required."), "err")
            else:
                lid = add_lead(db, name, clean(request.form.get("phone"), 20), clean(request.form.get("source"), 40),
                               to_int(request.form.get("owner_id")) or g.user["id"],
                               clean(request.form.get("note"), 400), g.user["id"])
                audit(g.user["id"], "lead_added", str(lid))
                commit()
                flash_(tr(g.lang, "The lead is added."))
            return redirect(url_for("sales_home"))
        stage = request.args.get("stage", "")
        rows = leads(db, g.user, stage, request.args.get("mine", ""), request.args.get("due") == "1")
        return render_template("sales/home.html", rows=rows, stage=stage, counts=counts(db, g.user),
                               stages=STAGES, stage_ar=STAGE_AR, sources=SOURCES, today=S.today().isoformat(),
                               mine=request.args.get("mine", ""), due=request.args.get("due") == "1",
                               team=q("SELECT id,name FROM users WHERE active=1 AND role IN ('admin','ops','management') ORDER BY name", db=db),
                               src=by_source(db), own=by_owner(db),
                               target=get_setting("sales_target", "0", db=db), sees_all=sees_all(g.user),
                               all_stages=[(s, STAGE_AR[s]) for s in STAGES])

    @app.route("/sales/target", methods=["POST"])
    @need("admin", "management", "ops")
    def sales_target():
        set_setting("sales_target", str(max(0, to_int(request.form.get("target"), 0))), db=get_db())
        commit()
        flash_(tr(g.lang, "Saved."))
        return redirect(url_for("sales_home"))

    @app.route("/sales/<int:lid>", methods=["GET", "POST"])
    @need()
    @guard
    def sales_lead(lid):
        db = get_db()
        lead = q("SELECT l.*, u.name ownername FROM leads l LEFT JOIN users u ON u.id=l.owner_id WHERE l.id=?", (lid,), one=True, db=db)
        if not lead:
            abort(404)
        if not sees_all(g.user) and lead["owner_id"] != g.user["id"]:
            abort(403)
        if request.method == "POST":
            try:
                move_stage(db, lid, request.form.get("stage"), clean(request.form.get("note"), 200),
                           clean(request.form.get("reason"), 120), g.user["id"],
                           request.form.get("next_action_at") or None)
                audit(g.user["id"], "lead_stage", "%s %s" % (lid, request.form.get("stage")))
                commit()
                flash_(tr(g.lang, "Saved."))
            except ValueError as e:
                db.rollback()
                flash_(tr(g.lang, str(e)), "err")
            return redirect(url_for("sales_lead", lid=lid))
        return render_template("sales/lead.html", lead=lead, stages=STAGES, stage_ar=STAGE_AR, reasons=REASONS,
                               events=q("""SELECT e.*, u.name byname FROM lead_events e LEFT JOIN users u ON u.id=e.by_user
                                           WHERE e.lead_id=? ORDER BY e.id DESC""", (lid,), db=db),
                               today=S.today().isoformat(),
                               team=q("SELECT id,name FROM users WHERE active=1 AND role IN ('admin','ops','management') ORDER BY name", db=db))
