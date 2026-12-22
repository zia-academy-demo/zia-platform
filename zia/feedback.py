"""What the students say about us: twelve questions in four sections, asked at the first, fourth and tenth lecture.

The form is mandatory: it stays in front of the student until he sends it, and after he sends it it leaves his view.
The wording lives in the database, so the office rewrites a question without a deploy.
"""
from flask import abort, g, redirect, render_template, request, url_for

from .db import audit, ex, q

LECTURES = (1, 4, 10)
SECTIONS = (("admin", "الإدارة", "Management"), ("teacher", "المدربون", "Instructors"),
            ("academic", "التجربة الأكاديمية", "Academic Experience"),
            ("material", "المواد التعليمية", "Learning Materials"),
            ("nps", "تقييمك العام وترشيح الأكاديمية", "Overall and recommendation"))
OPEN_Q = "هل لديك أي اقتراحات أو ملاحظات تساعدنا على تحسين تجربتك في ZIA Academy؟"
OPEN_Q_EN = "Do you have any suggestions or notes that would help us improve your experience at ZIA Academy?"


def section_label(key, lang="ar"):
    for k, ar, en in SECTIONS:
        if k == key:
            return ar if lang == "ar" else en
    return key


def questions(db, active_only=True):
    sql = "SELECT * FROM fb_questions" + (" WHERE active=1" if active_only else "") + " ORDER BY number"
    return q(sql, db=db)


def asked_lectures(db, gid):
    """The lectures the form is asked at, the ones that already happened."""
    rows = q("""SELECT number, id, date FROM sessions WHERE group_id=? AND number IN (1,4,10)
                AND status!='cancelled' ORDER BY number""", (gid,), db=db)
    return [dict(r) for r in rows]


def answered(db, uid, gid, n):
    return q("SELECT * FROM fb_responses WHERE student_id=? AND group_id=? AND lecture_no=?",
             (uid, gid, n), one=True, db=db)


def pending_for(db, uid):
    """The forms still owed: one per lecture that happened and was not answered yet."""
    out = []
    for e in q("""SELECT e.group_id, g.name gname, l.number lnum FROM enrollments e
                  JOIN groups g ON g.id=e.group_id JOIN levels l ON l.id=g.level_id
                  WHERE e.student_id=? AND e.status='active' AND g.status IN ('forming','active')""",
               (uid,), db=db):
        for s in asked_lectures(db, e["group_id"]):
            if s["date"] and s["date"] <= __import__("zia.services", fromlist=["x"]).today().isoformat():
                if not answered(db, uid, e["group_id"], s["number"]):
                    out.append(dict(e, number=s["number"], session_id=s["id"], date=s["date"]))
    return out


def save(db, uid, gid, session_id, n, teacher_id, scores, whys, open_text):
    rid = ex("""INSERT INTO fb_responses(student_id,group_id,session_id,lecture_no,teacher_id,open_text)
                VALUES(?,?,?,?,?,?)""",
             (uid, gid, session_id, n, teacher_id, (open_text or "")[:1000]), db=db)
    for qid, score in scores.items():
        ex("INSERT INTO fb_answers(response_id,question_id,score,why) VALUES(?,?,?,?)",
           (rid, qid, score, (whys.get(qid) or "")[:600]), db=db)
    return rid


def section_percent(db, rows=None, where="", args=()):
    """The satisfaction of each section, as a percentage of the ten-point scale."""
    got = {}
    for r in q("""SELECT q.section s, AVG(a.score) a FROM fb_answers a JOIN fb_questions q ON q.id=a.question_id
                  %s GROUP BY q.section""" % where, args, db=db):
        got[r["s"]] = round((r["a"] or 0) * 10)
    return got


def summary(db, where="", args=()):
    got = section_percent(db, where=where, args=args)
    total = q("""SELECT COUNT(*) c, AVG(a.score) a, COUNT(DISTINCT a.response_id) r FROM fb_answers a %s""" % where,
              args, one=True, db=db)
    return dict(sections=got, responses=total["r"] or 0,
                overall=round((total["a"] or 0) * 10) if total["a"] else 0)


def group_renewal(db, gid):
    """Who carried on and who stopped: a student counts as renewed when he has a live subscription after this group."""
    g = q("SELECT * FROM groups WHERE id=?", (gid,), one=True, db=db)
    if not g:
        return dict(total=0, renewed=0, stopped=0, rows=[])
    last = q("SELECT MAX(date) d FROM sessions WHERE group_id=?", (gid,), one=True, db=db)["d"] or g["start_date"] or ""
    rows, renewed = [], 0
    for e in q("""SELECT e.student_id, u.name, u.phone, l.number lnum FROM enrollments e
                  JOIN users u ON u.id=e.student_id LEFT JOIN levels l ON l.id=e.level_id
                  WHERE e.group_id=? ORDER BY u.name""", (gid,), db=db):
        after = q("""SELECT 1 FROM enrollments e2 JOIN groups g2 ON g2.id=e2.group_id
                     WHERE e2.student_id=? AND e2.status='active' AND g2.id!=? AND g2.status IN ('forming','active')""",
                  (e["student_id"], gid), one=True, db=db)
        if after:
            renewed += 1
        rows.append(dict(e, renewed=bool(after), last=last))
    return dict(total=len(rows), renewed=renewed, stopped=len(rows) - renewed, rows=rows)


def nonrenewed(db, limit=200):
    """The students of finished groups who did not carry on: the list the owner works through."""
    out = []
    for g in q("""SELECT g.id, g.name, g.start_date, l.number lnum, t.name tname FROM groups g
                  JOIN levels l ON l.id=g.level_id LEFT JOIN users t ON t.id=g.teacher_id
                  WHERE g.status='completed' ORDER BY g.start_date DESC LIMIT 40""", db=db):
        r = group_renewal(db, g["id"])
        for row in r["rows"]:
            if not row["renewed"]:
                fu = q("""SELECT f.status, f.note, f.last_contact_at FROM followups f
                          WHERE f.student_id=? ORDER BY f.id DESC LIMIT 1""", (row["student_id"],), one=True, db=db)
                out.append(dict(row, gname=g["name"], gid=g["id"], lnum=g["lnum"], tname=g["tname"],
                                fu_status=(fu["status"] if fu else ""), fu_note=(fu["note"] if fu else "")))
    return out[:limit]


def register_feedback(app, ns):
    need, clean, to_int, flash_, commit, tr = ns.need, ns.clean, ns.to_int, ns.flash_, ns.commit, ns.tr

    @app.route("/feedback/<int:gid>/<int:n>", methods=["GET", "POST"])
    @need()
    def student_feedback(gid, n):
        """The form itself. It is not skippable: until it is sent it stays in front of the student."""
        db = __import__("zia.db", fromlist=["get_db"]).get_db()
        if n not in LECTURES:
            abort(404)
        e = q("""SELECT e.*, g.name gname, g.teacher_id, l.number lnum FROM enrollments e
                 JOIN groups g ON g.id=e.group_id JOIN levels l ON l.id=g.level_id
                 WHERE e.student_id=? AND e.group_id=?""", (g.user["id"], gid), one=True, db=db)
        if not e:
            abort(403)
        s = q("SELECT * FROM sessions WHERE group_id=? AND number=?", (gid, n), one=True, db=db)
        if not s:
            abort(404)
        already = answered(db, g.user["id"], gid, n)
        if already:
            flash_(tr(g.lang, "You sent this one already. Thank you."))
            return redirect(url_for("student_course"))
        qs = questions(db)
        if request.method == "POST":
            scores, whys, missing, needs_why = {}, {}, [], []
            for qq in qs:
                raw = request.form.get("q%d" % qq["id"])
                if not raw or not raw.isdigit() or not 1 <= int(raw) <= 10:
                    missing.append(qq["number"])
                    continue
                scores[qq["id"]] = int(raw)
                whys[qq["id"]] = clean(request.form.get("why%d" % qq["id"]), 600)
                if int(raw) < 5 and not whys[qq["id"]]:
                    needs_why.append(qq["number"])
            if missing:
                flash_(tr(g.lang, "Answer every question, from 1 to 10."), "err")
            elif needs_why:
                flash_(tr(g.lang, "You gave a low score, so tell us why in the box under it."), "err")
            else:
                save(db, g.user["id"], gid, s["id"], n, e["teacher_id"], scores, whys,
                     clean(request.form.get("open_text"), 1000))
                commit()
                flash_(tr(g.lang, "Thank you. What you wrote goes to the office."))
                return redirect(url_for("student_course"))
        return render_template("student/feedback.html", qs=qs, sections=SECTIONS, g_=e, n=n, s=s,
                               label=section_label, open_q=(OPEN_Q if g.lang == "ar" else OPEN_Q_EN))

    @app.route("/admin/feedback", methods=["GET", "POST"])
    @need("owner", "admin", "ops", "supervisor")
    def admin_feedback():
        """فيدباك الطلبة: the percentages, by section, by instructor and by group."""
        db = __import__("zia.db", fromlist=["get_db"]).get_db()
        if request.method == "POST":
            if g.user["role"] not in ("owner", "admin"):
                abort(403)
            for qq in questions(db, active_only=False):
                txt = clean(request.form.get("t%d" % qq["id"]), 300)
                if txt and txt != qq["text"]:
                    ex("UPDATE fb_questions SET text=? WHERE id=?", (txt, qq["id"]), db=db)
            commit()
            flash_(tr(g.lang, "The questions are saved."))
            return redirect(url_for("admin_feedback"))
        month = (request.args.get("month") or "")[:7]
        where, args = "", ()
        if len(month) == 7:
            where = "JOIN fb_responses r ON r.id=a.response_id WHERE substr(r.submitted_at,1,7)=?"
            args = (month,)
        overall = summary(db, where=where, args=args)
        by_teacher = q("""SELECT u.name, COUNT(DISTINCT r.id) n, AVG(a.score) s
                          FROM fb_answers a JOIN fb_responses r ON r.id=a.response_id
                          LEFT JOIN users u ON u.id=r.teacher_id
                          %s GROUP BY r.teacher_id ORDER BY s DESC""" % (where or ""), args, db=db)
        by_group = q("""SELECT gg.name, COUNT(DISTINCT r.id) n, AVG(a.score) s
                        FROM fb_answers a JOIN fb_responses r ON r.id=a.response_id
                        LEFT JOIN groups gg ON gg.id=r.group_id
                        %s GROUP BY r.group_id ORDER BY s DESC""" % (where or ""), args, db=db)
        renew = q("""SELECT g.id, g.name, t.name tname FROM groups g LEFT JOIN users t ON t.id=g.teacher_id
                     WHERE g.status='completed' ORDER BY g.start_date DESC LIMIT 20""", db=db)
        renew_rows = [dict(g, **{k: v for k, v in group_renewal(db, g["id"]).items() if k != "rows"}) for g in renew]
        notes = q("""SELECT a.why, a.score, r.submitted_at, u.name sname, qq.number
                     FROM fb_answers a JOIN fb_responses r ON r.id=a.response_id
                     JOIN fb_questions qq ON qq.id=a.question_id LEFT JOIN users u ON u.id=r.student_id
                     WHERE a.score<5 AND COALESCE(a.why,'')!='' ORDER BY a.id DESC LIMIT 30""", db=db)
        return render_template("admin/feedback.html", overall=overall, by_teacher=by_teacher, by_group=by_group,
                               notes=notes, month=month, qs=questions(db, active_only=False),
                               sections=SECTIONS, label=section_label, renew_rows=renew_rows,
                               stopped=sum(r["stopped"] for r in renew_rows),
                               renewed=sum(r["renewed"] for r in renew_rows))

    @app.route("/admin/nonrenewed")
    @need("owner", "admin", "ops", "supervisor")
    def admin_nonrenewed():
        """طلبة ماجددوش: name, level, the instructor, and whether anybody has called him yet."""
        db = __import__("zia.db", fromlist=["get_db"]).get_db()
        rows = nonrenewed(db)
        return render_template("admin/nonrenewed.html", rows=rows,
                               waiting=len([r for r in rows if not r["fu_status"]]),
                               touched=len([r for r in rows if r["fu_status"]]))
