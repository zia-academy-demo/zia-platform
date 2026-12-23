"""The management layer over a team: the supervisor heads the instructors, the operations manager heads the admins.

Each seat sees the analytics of the people below it, writes their monthly evaluation, and (for the supervisor) can
move a group from one instructor to another. Account changes stay with the owner: nothing here creates an account,
changes a role or a password. Money stays exactly as each seat has it today: this module neither adds nor removes it.
"""
from datetime import date, timedelta

from flask import abort, g, redirect, render_template, request, url_for

from . import hr
from . import services as S
from .audit import label as action_label
from .db import audit, ex, get_db, q
from .i18n import tr

HEAD_OF = {"supervisor": "teacher", "ops": "admin"}

# what each seat reaches today, read off the route gates. own = only their own groups.
ROWS = [
    ("Groups: the group page, hold, defer and compensate", ("owner", "admin", "supervisor", "ops"), ()),
    ("Groups: create, edit, add and remove students", ("owner", "admin"), ()),
    ("Attendance taking", ("owner", "admin"), ("teacher",)),
    ("Materials, the homework and quiz publish", ("owner", "admin"), ("teacher",)),
    ("Exams, grades and the score sheet", ("owner", "admin"), ("teacher",)),
    ("Students: the list and the student profile", ("owner", "admin", "ops"), ()),
    ("Make-up lectures: scheduling one for a student", ("owner", "admin", "supervisor", "ops"), ()),
    ("Free trial lectures: the sessions and placing a student", ("owner", "admin", "supervisor", "ops"), ()),
    ("Oral placement test: the slot, the instructor and the free flag", ("owner", "admin", "supervisor", "ops"), ()),
    ("Money: recording a payment", ("owner", "admin", "management", "ops", "accountant"), ()),
    ("Money: approving or rejecting a payment", ("owner", "accountant"), ()),
    ("Money: recording a refund", ("owner", "admin", "management", "ops", "accountant"), ()),
    ("Money: confirming or rejecting a refund", ("owner", "accountant"), ()),
    ("Money: receivables and payroll", ("owner", "admin", "accountant", "management"), ()),
    ("The students' phone numbers and the money on the group page", ("owner", "admin", "supervisor", "ops"), ()),
    ("Accounts: create, roles, passwords", ("owner", "management"), ()),
    ("Instructor analytics and evaluations", ("owner", "admin", "management", "supervisor"), ()),
    ("Admin analytics and evaluations", ("owner", "admin", "management", "ops"), ()),
    ("The movement log", ("owner", "admin", "management", "supervisor", "ops", "accountant"), ()),
    ("Sales, leads and follow-ups", ("owner", "admin", "ops"), ()),
]
COLS = ("owner", "admin", "management", "supervisor", "ops", "teacher", "accountant")


def register_team(app, ns):
    need, clean, to_int, flash_, commit = ns.need, ns.clean, ns.to_int, ns.flash_, ns.commit

    def this_month():
        return S.today().strftime("%Y-%m")

    def month_arg():
        m = request.args.get("month", "")
        return m if len(m) == 7 and m[4] == "-" else this_month()

    def range_arg():
        """The window the team figures are read over: today, this month, this year, or two dates picked by hand.
        The monthly evaluation stays monthly; this only changes the numbers the operations manager watches."""
        today = S.today()
        preset = request.args.get("range", "")
        if preset == "today":
            a = b = today
        elif preset == "year":
            a, b = today.replace(month=1, day=1), today
        elif preset == "month":
            a, b = today.replace(day=1), today
        else:
            a_s, b_s = clean(request.args.get("from"), 10), clean(request.args.get("to"), 10)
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
        return a.isoformat(), b.isoformat(), (b + timedelta(days=1)).isoformat(), preset

    def kind_of(user, want=None):
        """The team this seat heads. The supervisor heads the instructors, the operations manager heads the admin
        team, and the owner sees both on one page; the admin and management seats keep their own switch."""
        mine = HEAD_OF.get(user["role"])
        if user["role"] == "owner":
            return want if want in ("teacher", "admin", "both") else "both"
        if user["role"] in ("admin", "management"):
            return want if want in ("teacher", "admin") else (mine or "teacher")
        if not mine:
            abort(403)
        return mine

    def team(db, kind):
        if kind == "teacher":
            return q("SELECT * FROM users WHERE role='teacher' ORDER BY active DESC, name", db=db)
        # the admins are his team by role. Anyone else the owner points at him (sales, the call center, a telesales
        # seat) sits under him through users.manager_id, so the team grows with the people he actually heads.
        return q("""SELECT * FROM users WHERE role='admin' OR (job IN ('admin','sales','callcenter') AND role NOT IN ('student','teacher'))
                    OR manager_id IN (SELECT id FROM users WHERE role='ops')
                    ORDER BY active DESC, name""", db=db)

    def may_manage(user, person, kind):
        if person["id"] == user["id"]:
            return False
        if user["role"] in ("owner", "admin", "management"):
            return True
        return HEAD_OF.get(user["role"]) == kind

    def figures(db, person, kind, month, rng):
        # every figure follows the period on screen; the monthly evaluation stays the month it names
        a_r, b_r = rng[0], rng[1]
        out = dict(hr.stats_range(db, person["id"], a_r, b_r))
        out["act"] = hr.today_activity(db, person["id"], S.today().isoformat())
        out["ev"] = q("SELECT * FROM hr_evaluations WHERE user_id=? AND month=?", (person["id"], month), one=True, db=db)
        if kind == "teacher":
            out["groups"] = q("""SELECT COUNT(DISTINCT s.group_id) c FROM sessions s JOIN groups g ON g.id=s.group_id
                                 WHERE COALESCE(s.taught_by, g.teacher_id)=? AND s.date>=? AND s.date<=?""",
                              (person["id"], a_r, b_r), one=True, db=db)["c"]
            r = q("SELECT COUNT(*) n, AVG(stars) a FROM instructor_ratings WHERE teacher_id=?", (person["id"],), one=True, db=db)
            out["ratings"], out["stars"] = (r["n"] or 0), (round(r["a"], 1) if r["a"] else None)
            a = q("""SELECT SUM(a.status IN ('present','late')) p, COUNT(*) n FROM attendance a
                     JOIN sessions s ON s.id=a.session_id JOIN groups g ON g.id=s.group_id
                     WHERE g.teacher_id=? AND s.date>=? AND s.date<=?""",
                  (person["id"], a_r, b_r), one=True, db=db)
            out["att"] = round(100 * (a["p"] or 0) / a["n"]) if a["n"] else None
        else:
            out["enrollments"] = q("SELECT COUNT(*) c FROM enrollments WHERE created_by=? AND substr(created_at,1,7)=?",
                                   (person["id"], month), one=True, db=db)["c"]
            a0, b1 = rng[0], rng[2]
            out["actions"] = q("SELECT COUNT(*) c FROM audit WHERE user_id=? AND at>=? AND at<?",
                               (person["id"], a0, b1), one=True, db=db)["c"]
            # who came in through him: the clients he booked, and the money on those bookings
            bk = q("""SELECT COUNT(*) n, COUNT(DISTINCT student_id) clients, COALESCE(SUM(amount),0) amount
                      FROM bookings WHERE cs_agent=? AND booked_at>=? AND booked_at<?""",
                   (person["id"], a0, b1), one=True, db=db)
            out["bookings"], out["clients"], out["booked_amount"] = bk["n"] or 0, bk["clients"] or 0, bk["amount"] or 0
            fu = q("""SELECT SUM(CASE WHEN status='open' THEN 1 ELSE 0 END) o, COUNT(*) n FROM followups
                      WHERE (assigned_to=? OR created_by=?) AND substr(created_at,1,10)>=? AND substr(created_at,1,10)<=?""",
                   (person["id"], person["id"], a0, rng[1]), one=True, db=db)
            out["followups"], out["followups_open"] = fu["n"] or 0, fu["o"] or 0
            out["recent"] = [dict(r, label=action_label(r["action"])) for r in q("""SELECT action, detail, at FROM audit
                                 WHERE user_id=? AND at>=? AND at<? ORDER BY at DESC, id DESC LIMIT 8""",
                                 (person["id"], a0, b1), db=db)]
        return out

    @app.route("/team", methods=["GET", "POST"])
    @need("supervisor", "ops", "management", "admin")
    def team_home():
        db = get_db()
        kind = kind_of(g.user, request.args.get("team"))
        month = month_arg()
        if request.method == "POST":
            uid = to_int(request.form.get("uid"))
            person = q("SELECT * FROM users WHERE id=?", (uid,), one=True, db=db)
            if not person or not may_manage(g.user, person, kind):
                abort(403)
            score = max(0, min(20, to_int(request.form.get("score"), 0)))
            ex("""INSERT INTO hr_evaluations(user_id,month,score,note,by_user) VALUES(?,?,?,?,?)
                  ON CONFLICT(user_id,month) DO UPDATE SET score=excluded.score, note=excluded.note, by_user=excluded.by_user""",
               (uid, month, score, clean(request.form.get("note"), 400), g.user["id"]), db=db)
            audit(g.user["id"], "team_evaluation", "%s %s %s" % (uid, month, score), db=db)
            commit()
            flash_(tr(g.lang, "The evaluation is saved."))
            return redirect(url_for("team_home", team=kind, month=month))
        a, b, bn, rng_name = range_arg()
        rng = (a, b, bn)
        rows_t = [dict(p, f=figures(db, p, "teacher", month, rng)) for p in team(db, "teacher")] if kind in ("teacher", "both") else []
        rows_a = [dict(p, f=figures(db, p, "admin", month, rng)) for p in team(db, "admin")] if kind in ("admin", "both") else []
        return render_template("team/index.html", rows_t=rows_t, rows_a=rows_a, kind=kind, month=month, a=a, b=b, rng=rng_name,
                               instructors=q("SELECT id,name FROM users WHERE role='teacher' AND active=1 ORDER BY name", db=db))

    @app.route("/team/<int:uid>")
    @need("supervisor", "ops", "management", "admin")
    def team_person(uid):
        db = get_db()
        person = q("SELECT * FROM users WHERE id=?", (uid,), one=True, db=db)
        if not person:
            abort(404)
        kind = "teacher" if person["role"] == "teacher" else "admin"
        if not may_manage(g.user, person, kind) and g.user["id"] != uid:
            abort(403)
        month = month_arg()
        f = figures(db, person, kind, month)
        evals = q("""SELECT e.*, b.name bname FROM hr_evaluations e LEFT JOIN users b ON b.id=e.by_user
                     WHERE e.user_id=? ORDER BY e.month DESC LIMIT 12""", (uid,), db=db)
        groups = q("""SELECT g.*, l.number lnum, (SELECT COUNT(*) FROM enrollments e WHERE e.group_id=g.id AND e.status='active') n
                      FROM groups g JOIN levels l ON l.id=g.level_id WHERE g.teacher_id=? ORDER BY g.status='completed', g.start_date DESC""",
                   (uid,), db=db) if kind == "teacher" else []
        ratings = q("""SELECT r.*, u.name sname FROM instructor_ratings r JOIN users u ON u.id=r.student_id
                       WHERE r.teacher_id=? ORDER BY r.created_at DESC LIMIT 12""", (uid,), db=db) if kind == "teacher" else []
        log = [dict(r, label=action_label(r["action"])) for r in
               q("SELECT action, at FROM audit WHERE user_id=? ORDER BY id DESC LIMIT 15", (uid,), db=db)]
        return render_template("team/person.html", p=person, kind=kind, f=f, month=month, evals=evals, groups=groups,
                               ratings=ratings, log=log,
                               instructors=q("SELECT id,name FROM users WHERE role='teacher' AND active=1 ORDER BY name", db=db))

    @app.route("/team/group/<int:gid>/teacher", methods=["POST"])
    @need("supervisor", "management", "admin")
    def team_group_teacher(gid):
        """Move a group to another instructor. The head of the instructors manages who teaches what; the accounts
        and the money stay out of this."""
        db = get_db()
        if HEAD_OF.get(g.user["role"]) not in (None, "teacher"):
            abort(403)
        gr = q("SELECT * FROM groups WHERE id=?", (gid,), one=True, db=db)
        tid = to_int(request.form.get("teacher_id")) or None
        t = q("SELECT * FROM users WHERE id=? AND role='teacher' AND active=1", (tid,), one=True, db=db) if tid else None
        if not gr:
            abort(404)
        if tid and not t:
            flash_(tr(g.lang, "Choose an active instructor."), "err")
            return redirect(url_for("team_person", uid=gr["teacher_id"] or g.user["id"]))
        ex("UPDATE groups SET teacher_id=? WHERE id=?", (tid, gid), db=db)
        from .services import refresh_group_names
        refresh_group_names(db)
        audit(g.user["id"], "group_teacher_changed", "%s %s->%s" % (gid, gr["teacher_id"], tid), db=db)
        commit()
        flash_(tr(g.lang, "The group moved to another instructor."))
        return redirect(request.form.get("next") or url_for("team_person", uid=tid or g.user["id"]))

    @app.route("/team/permissions")
    @need("owner")
    def team_permissions():
        db = get_db()
        kind = kind_of(g.user, request.args.get("team"))
        if kind == "both":
            kind = "teacher"
        rows = team(db, kind)
        return render_template("team/permissions.html", rows=rows, kind=kind, matrix=ROWS, cols=COLS)
