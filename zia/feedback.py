"""What the students say about us.

The first lecture asks one short question: was the session good, or is there something to say. The fourth and the tenth
ask the twenty-one questions in five sections. Both are part of the course: they stay in front of the student until he
answers, and after he answers they leave his view. The wording of the twenty-one lives in the database, so the office
rewrites a question without a deploy.
"""
from flask import abort, g, redirect, render_template, request, url_for

from .db import audit, ex, q

LECTURES = (1, 4, 10)
CHECKIN = 1
SCORED = (4, 10)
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
    out, seen = [], set()
    for e in q("""SELECT e.group_id, g.name gname, l.number lnum FROM enrollments e
                  JOIN groups g ON g.id=e.group_id JOIN levels l ON l.id=g.level_id
                  WHERE e.student_id=? AND e.status='active' AND g.status IN ('forming','active')""",
               (uid,), db=db):
        # a student can carry more than one enrollment in the same group: the lecture is still owed once
        if e["group_id"] in seen:
            continue
        seen.add(e["group_id"])
        for s in asked_lectures(db, e["group_id"]):
            if s["date"] and s["date"] <= __import__("zia.services", fromlist=["x"]).today().isoformat():
                if not answered(db, uid, e["group_id"], s["number"]):
                    out.append(dict(e, number=s["number"], session_id=s["id"], date=s["date"],
                                    kind=("checkin" if s["number"] == CHECKIN else "form")))
    return out


def save(db, uid, gid, session_id, n, teacher_id, scores, whys, open_text):
    rid = ex("""INSERT INTO fb_responses(student_id,group_id,session_id,lecture_no,teacher_id,open_text)
                VALUES(?,?,?,?,?,?)""",
             (uid, gid, session_id, n, teacher_id, (open_text or "")[:1000]), db=db)
    for qid, score in scores.items():
        ex("INSERT INTO fb_answers(response_id,question_id,score,why) VALUES(?,?,?,?)",
           (rid, qid, score, (whys.get(qid) or "")[:600]), db=db)
    return rid


def save_checkin(db, uid, gid, session_id, teacher_id, verdict, comment):
    """The first lecture: one answer, either it was good or a comment. It never enters the scored answers."""
    return ex("""INSERT INTO fb_responses(student_id,group_id,session_id,lecture_no,teacher_id,open_text,checkin)
                  VALUES(?,?,?,?,?,?,?)""",
              (uid, gid, session_id, CHECKIN, teacher_id, (comment or "")[:600], verdict), db=db)


def scope(f):
    """The conditions the whole page is computed from: instructor, group, student, and the date range."""
    conds, vals = ["COALESCE(r.checkin,'')=''"], []
    if f.get("teacher"):
        conds.append("r.teacher_id=?")
        vals.append(f["teacher"])
    if f.get("group"):
        conds.append("r.group_id=?")
        vals.append(f["group"])
    if f.get("student"):
        conds.append("r.student_id=?")
        vals.append(f["student"])
    if f.get("dfrom"):
        conds.append("date(r.submitted_at)>=date(?)")
        vals.append(f["dfrom"])
    if f.get("dto"):
        conds.append("date(r.submitted_at)<=date(?)")
        vals.append(f["dto"])
    return conds, tuple(vals)


def checkin_rows(db, conds, args, limit=50):
    """The first-lecture comments under the same filter.

    Only the comments: a student who said the session was good leaves nothing behind, and nothing here counts towards
    any score. The office, the supervisor, the admin and the owner read these; the HR side does not.
    """
    c = [x for x in conds if "checkin" not in x] + ["r.checkin='comment'", "COALESCE(r.open_text,'')!=''"]
    return q("""SELECT r.open_text, r.submitted_at, u.name sname, gg.name gname
                FROM fb_responses r LEFT JOIN users u ON u.id=r.student_id
                LEFT JOIN groups gg ON gg.id=r.group_id
                WHERE %s ORDER BY r.id DESC LIMIT ?""" % " AND ".join(c), tuple(args) + (limit,), db=db)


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


def nonrenewed(db, limit=300, group=0, teacher=0, name="", dfrom="", dto=""):
    """The students of finished groups who did not carry on, under whatever filter is on.

    The date filter reads the group's last lecture: that is when the student stopped, so "this month" means the groups
    that finished this month.
    """
    last = "(SELECT MAX(s.date) FROM sessions s WHERE s.group_id=g.id AND s.status!='cancelled')"
    where, vals = ["g.status='completed'"], []
    if group:
        where.append("g.id=?")
        vals.append(group)
    if teacher:
        where.append("g.teacher_id=?")
        vals.append(teacher)
    if dfrom:
        where.append("date(%s)>=date(?)" % last)
        vals.append(dfrom)
    if dto:
        where.append("date(%s)<=date(?)" % last)
        vals.append(dto)
    out = []
    for g in q("""SELECT g.id, g.name, g.start_date, l.number lnum, t.name tname FROM groups g
                  JOIN levels l ON l.id=g.level_id LEFT JOIN users t ON t.id=g.teacher_id
                  WHERE %s ORDER BY g.start_date DESC LIMIT 80""" % " AND ".join(where), tuple(vals), db=db):
        r = group_renewal(db, g["id"])
        for row in r["rows"]:
            if row["renewed"]:
                continue
            if name and name.strip().lower() not in (row["name"] or "").lower():
                continue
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
        """The form itself, or the first lecture's one-line check-in. Neither is skippable."""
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
        if n == CHECKIN:
            verdict = (request.form.get("verdict") or "").strip()
            comment = clean(request.form.get("comment"), 600)
            if request.method == "POST":
                if verdict not in ("good", "comment"):
                    flash_(tr(g.lang, "Pick one of the two: the session was good, or you have a comment."), "err")
                elif verdict == "comment" and not comment:
                    flash_(tr(g.lang, "Write your comment in the box, or choose that it was good."), "err")
                else:
                    save_checkin(db, g.user["id"], gid, s["id"], e["teacher_id"], verdict, comment)
                    commit()
                    flash_(tr(g.lang, "Thank you. The office reads every word."))
                    return redirect(url_for("student_course"))
            return render_template("student/checkin.html", g_=e, n=n, s=s, verdict=verdict)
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
        """فيدباك الطلاب: the percentages and the tables, recomputed under whatever filter is on."""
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
        today = __import__("zia.services", fromlist=["today"]).today()
        f = dict(teacher=to_int(request.args.get("f_teacher"), 0),
                 group=to_int(request.args.get("f_group"), 0),
                 student=to_int(request.args.get("f_student"), 0),
                 dfrom=(request.args.get("f_from") or "").strip()[:10],
                 dto=(request.args.get("f_to") or "").strip()[:10],
                 period=(request.args.get("period") or "").strip())
        if f["period"] == "today":
            f["dfrom"] = f["dto"] = today.isoformat()
        elif f["period"] == "month":
            f["dfrom"], f["dto"] = today.replace(day=1).isoformat(), today.isoformat()
        elif f["period"] == "year":
            f["dfrom"], f["dto"] = today.replace(month=1, day=1).isoformat(), today.isoformat()
        conds, vals = scope(f)
        join = "JOIN fb_responses r ON r.id=a.response_id"
        where = "WHERE " + " AND ".join(conds)
        overall = summary(db, where=join + " " + where, args=vals)
        by_teacher = q("""SELECT u.name, COUNT(DISTINCT r.id) n, AVG(a.score) s
                          FROM fb_answers a %s LEFT JOIN users u ON u.id=r.teacher_id
                          %s GROUP BY r.teacher_id ORDER BY s DESC""" % (join, where), vals, db=db)
        by_group = q("""SELECT gg.name, COUNT(DISTINCT r.id) n, AVG(a.score) s
                        FROM fb_answers a %s LEFT JOIN groups gg ON gg.id=r.group_id
                        %s GROUP BY r.group_id ORDER BY s DESC""" % (join, where), vals, db=db)
        notes = q("""SELECT a.why, a.score, r.submitted_at, u.name sname, qq.number
                     FROM fb_answers a %s JOIN fb_questions qq ON qq.id=a.question_id
                     LEFT JOIN users u ON u.id=r.student_id %s AND a.score<5 AND COALESCE(a.why,'')!=''
                     ORDER BY a.id DESC LIMIT 30""" % (join, where), vals, db=db)
        ck_rows = checkin_rows(db, conds, vals)
        rg = q("""SELECT g.id, g.name, t.name tname FROM groups g LEFT JOIN users t ON t.id=g.teacher_id
                  WHERE g.status='completed'""" + (" AND g.id=?" if f["group"] else "") +
               " ORDER BY g.start_date DESC LIMIT 20", ((f["group"],) if f["group"] else ()), db=db)
        renew_rows = [dict(x, **{k: v for k, v in group_renewal(db, x["id"]).items() if k != "rows"}) for x in rg]
        edit = request.args.get("edit") == "1"
        return render_template("admin/feedback.html", overall=overall, by_teacher=by_teacher, by_group=by_group,
                               notes=notes, ck_rows=ck_rows, f=f, edit=edit,
                               filtered=any([f["teacher"], f["group"], f["student"], f["dfrom"], f["dto"]]),
                               teachers=q("""SELECT DISTINCT u.id, u.name FROM fb_responses r
                                             JOIN users u ON u.id=r.teacher_id ORDER BY u.name""", db=db),
                               groups_=q("""SELECT DISTINCT gg.id, gg.name FROM fb_responses r
                                           JOIN groups gg ON gg.id=r.group_id ORDER BY gg.name""", db=db),
                               students=q("""SELECT DISTINCT u.id, u.name FROM fb_responses r
                                             JOIN users u ON u.id=r.student_id ORDER BY u.name""", db=db),
                               qs=questions(db, active_only=False), sections=SECTIONS, label=section_label,
                               renew_rows=renew_rows,
                               stopped=sum(r["stopped"] for r in renew_rows),
                               renewed=sum(r["renewed"] for r in renew_rows))

    @app.route("/admin/nonrenewed")
    @need("owner", "admin", "ops", "supervisor")
    def admin_nonrenewed():
        """طلاب لم يجددوا: name, level, the instructor, and whether anybody has called him yet."""
        db = __import__("zia.db", fromlist=["get_db"]).get_db()
        today = __import__("zia.services", fromlist=["today"]).today()
        f = dict(group=to_int(request.args.get("f_group"), 0),
                 teacher=to_int(request.args.get("f_teacher"), 0),
                 name=(request.args.get("f_name") or "").strip()[:60],
                 dfrom=(request.args.get("f_from") or "").strip()[:10],
                 dto=(request.args.get("f_to") or "").strip()[:10],
                 period=(request.args.get("period") or "").strip())
        if f["period"] == "today":
            f["dfrom"] = f["dto"] = today.isoformat()
        elif f["period"] == "month":
            f["dfrom"], f["dto"] = today.replace(day=1).isoformat(), today.isoformat()
        elif f["period"] == "year":
            f["dfrom"], f["dto"] = today.replace(month=1, day=1).isoformat(), today.isoformat()
        rows = nonrenewed(db, group=f["group"], teacher=f["teacher"], name=f["name"],
                          dfrom=f["dfrom"], dto=f["dto"])
        return render_template("admin/nonrenewed.html", rows=rows, f=f,
                               filtered=any([f["group"], f["teacher"], f["name"], f["dfrom"], f["dto"]]),
                               groups_=q("""SELECT g.id, g.name FROM groups g WHERE g.status='completed'
                                            ORDER BY g.start_date DESC""", db=db),
                               teachers=q("""SELECT DISTINCT u.id, u.name FROM groups g
                                             JOIN users u ON u.id=g.teacher_id
                                             WHERE g.status='completed' ORDER BY u.name""", db=db),
                               waiting=len([r for r in rows if not r["fu_status"]]),
                               touched=len([r for r in rows if r["fu_status"]]))
