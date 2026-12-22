"""The contract and the house rules: two texts the office owns, and a student's own record of reading and agreeing."""
from flask import abort, g, redirect, render_template, request, url_for

from . import services as S
from .db import audit, ex, get_db, q

KINDS = ("contract", "rules")


def texts(db):
    return {r["kind"]: dict(r) for r in q("SELECT * FROM policy_texts", db=db)}


def docs_of(db, uid):
    return {r["kind"]: dict(r) for r in q("SELECT * FROM student_docs WHERE student_id=? ORDER BY id DESC", (uid,), db=db)}


def send(db, uid, by=None):
    """Give the student the two texts: one notification, and a record that waits for his tick."""
    t = texts(db)
    made = 0
    for kind in KINDS:
        row = t.get(kind)
        if not row or not (row["body"] or "").strip():
            continue
        if q("SELECT 1 FROM student_docs WHERE student_id=? AND kind=? AND version=?",
             (uid, kind, row["version"]), one=True, db=db):
            continue
        ex("INSERT INTO student_docs(student_id,kind,version) VALUES(?,?,?)", (uid, kind, row["version"]), db=db)
        S.send_message(db, uid, "docs", "The contract and the house rules are waiting for you",
                       args=(row["title"],), link="/my/documents", dedupe="docs-%s-%s-%s" % (uid, kind, row["version"]),
                       wa=False)
        made += 1
    if by:
        audit(by, "student_docs_sent", str(uid), db=db)
    return made


def due_today(db, day=None):
    """Students whose office-set day has come and who have not been given the texts yet."""
    day = (day or S.today().isoformat())[:10]
    n = 0
    for r in q("""SELECT id FROM users WHERE role='student' AND COALESCE(docs_send_on,'')!=''
                  AND docs_send_on<=? AND active=1""", (day,), db=db):
        n += send(db, r["id"])
    return n


def register_docs(app, ns):
    need, clean, flash_, commit, tr = ns.need, ns.clean, ns.flash_, ns.commit, ns.tr

    @app.route("/admin/policies", methods=["GET", "POST"])
    @need("owner", "admin")
    def admin_policies():
        """The two texts themselves. Pasting new words makes a new version, and old agreements keep theirs."""
        db = get_db()
        if request.method == "POST":
            for kind in KINDS:
                body = (request.form.get("body_" + kind) or "").strip()
                title = clean(request.form.get("title_" + kind), 120)
                row = q("SELECT * FROM policy_texts WHERE kind=?", (kind,), one=True, db=db)
                if not row:
                    continue
                changed = body != (row["body"] or "") or title != (row["title"] or "")
                ex("""UPDATE policy_texts SET title=?, body=?, updated_at=datetime('now'),
                      version=version+? WHERE kind=?""",
                   (title or row["title"], body, 1 if changed else 0, kind), db=db)
            audit(g.user["id"], "policies_saved", "", db=db)
            commit()
            flash_(tr(g.lang, "Saved."))
            return redirect(url_for("admin_policies"))
        return render_template("admin/policies.html", t=texts(db), kinds=KINDS)

    @app.route("/admin/students/<int:sid>/docs", methods=["POST"])
    @need("owner", "admin", "ops")
    def student_docs_send(sid):
        """Send them now, or set the day the office wants them to go."""
        db = get_db()
        if not q("SELECT 1 FROM users WHERE id=? AND role='student'", (sid,), one=True, db=db):
            abort(404)
        day = clean(request.form.get("docs_send_on"), 10)
        ex("UPDATE users SET docs_send_on=? WHERE id=?", (day, sid), db=db)
        made = send(db, sid, g.user["id"]) if request.form.get("now") else 0
        commit()
        flash_(tr(g.lang, "The texts are on their way.") if made else tr(g.lang, "Saved."))
        return redirect(url_for("admin_student", sid=sid))

    @app.route("/my/documents", methods=["GET", "POST"])
    @need()
    def my_documents():
        """The student's own copy: he opens each one and ticks that he agreed."""
        db = get_db()
        if request.method == "POST":
            did = ns.to_int(request.form.get("did"))
            row = q("SELECT * FROM student_docs WHERE id=? AND student_id=?", (did, g.user["id"]), one=True, db=db)
            if row:
                ex("""UPDATE student_docs SET read_at=COALESCE(read_at,datetime('now')), acked_at=datetime('now')
                      WHERE id=?""", (did,), db=db)
                audit(g.user["id"], "doc_acked", str(did), db=db)
                commit()
                flash_(tr(g.lang, "Recorded. Thank you."))
            return redirect(url_for("my_documents"))
        rows = q("""SELECT d.*, p.title, p.body FROM student_docs d JOIN policy_texts p ON p.kind=d.kind
                    WHERE d.student_id=? ORDER BY d.id""", (g.user["id"],), db=db)
        return render_template("student/documents.html", rows=rows)
