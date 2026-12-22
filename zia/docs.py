"""The papers the office owns: for every course its own venue rules and two contracts, and each student's record of it.

A course that has not been given its own copy reads the shared default, and editing it for that course gives it its
own. Every paper is versioned on its own, and an agreement already made keeps the version it was made on.
"""
import html
import re

from flask import abort, g, redirect, render_template, request, url_for

from . import services as S
from .content import COURSE_TYPES
from .db import audit, ex, get_db, q

KINDS = ("rules", "private", "group")
TITLES = {"rules": "قواعد المكان", "private": "عقد البرايفت", "group": "عقد الجروب"}
DEFAULT = "*"


def clean_paper(text):
    """Only the words. Pasting from Word or a web page carries tags, class strings and entities; none of it is text."""
    t = (text or "")
    t = re.sub(r"<[^>]*>", "", t)          # tags, and any half tag the paste left behind
    t = html.unescape(t)
    t = re.sub(r"<[^>]*>", "", t)          # a tag that was escaped once and is now bare
    t = html.unescape(t)
    t = re.sub(r"[ \t]+\n", "\n", t)
    t = re.sub(r"[\u200b-\u200f\ufeff]", "", t)   # zero-width marks and a byte-order mark are not text either
    t = t.replace("\xa0", " ")
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def courses(db):
    """The courses the academy runs, the ones with groups first, then any course that has papers of its own."""
    seen = [r["c"] for r in q("SELECT course_type c, COUNT(*) n FROM groups GROUP BY course_type ORDER BY n DESC", db=db)]
    for r in q("SELECT DISTINCT course FROM policy_docs WHERE course!=?", (DEFAULT,), db=db):
        if r["course"] not in seen:
            seen.append(r["course"])
    return seen


def course_label(course, lang="ar"):
    """The course as the platform already names it: the Arabic name on the Arabic side, the English one in English."""
    for key, en, ar in COURSE_TYPES:
        if key == course:
            return ar if lang == "ar" else en
    return course


def paper(db, course, kind):
    """That course's own paper, or the shared default it falls back to."""
    own = q("SELECT * FROM policy_docs WHERE course=? AND kind=?", (course, kind), one=True, db=db)
    if own and (own["body"] or "").strip():
        return dict(own, inherited=False)
    dflt = q("SELECT * FROM policy_docs WHERE course=? AND kind=?", (DEFAULT, kind), one=True, db=db)
    if dflt and (dflt["body"] or "").strip():
        return dict(dflt, inherited=True)
    return dict(id=0, course=course, kind=kind, title=TITLES.get(kind, kind), body="", version=0,
                updated_at="", inherited=False)


def papers(db, course):
    """The three papers as they are shown: tags and entities never reach the page, whatever was pasted in."""
    out = {}
    for k in KINDS:
        p = paper(db, course, k)
        p["body"] = clean_paper(p["body"])
        out[k] = p
    return out


def student_kinds(db, uid):
    """The papers this student gets: the venue rules, and the contract of his own course type."""
    r = q("""SELECT g.format f FROM enrollments e JOIN groups g ON g.id=e.group_id
             WHERE e.student_id=? AND e.status='active' ORDER BY e.id DESC LIMIT 1""", (uid,), one=True, db=db)
    fmt = ((r["f"] if r else "") or "").lower()
    return ("rules", "private" if fmt == "private" else "group")


def course_of(db, uid):
    """The course the student is on, which decides whose papers he gets."""
    r = q("""SELECT g.course_type c FROM enrollments e JOIN groups g ON g.id=e.group_id
             WHERE e.student_id=? AND e.status='active' ORDER BY e.id DESC LIMIT 1""", (uid,), one=True, db=db)
    return (r["c"] if r else "") or "general"


def docs_of(db, uid):
    return {r["kind"]: dict(r) for r in q("SELECT * FROM student_docs WHERE student_id=? ORDER BY id DESC", (uid,), db=db)}


def send(db, uid, by=None):
    """Give the student his papers: one notification each, and a record that waits for his tick."""
    course = course_of(db, uid)
    made = 0
    for kind in student_kinds(db, uid):
        p = paper(db, course, kind)
        if not (p["body"] or "").strip():
            continue
        if q("SELECT 1 FROM student_docs WHERE student_id=? AND kind=? AND version=?",
             (uid, kind, p["version"]), one=True, db=db):
            continue
        ex("INSERT INTO student_docs(student_id,kind,version,course) VALUES(?,?,?,?)",
           (uid, kind, p["version"], p["course"]), db=db)
        S.send_message(db, uid, "docs", "The contract and the house rules are waiting for you",
                       args=(p["title"],), link="/my/documents", dedupe="docs-%s-%s-%s" % (uid, kind, p["version"]),
                       wa=False)
        made += 1
    if by:
        audit(by, "student_docs_sent", str(uid), db=db)
    return made


def due_today(db, day=None):
    """Students whose office-set day has come and who have not been given the papers yet."""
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
        """One card per course; opening it shows that course's three papers, each editable on its own."""
        db = get_db()
        course = (request.args.get("course") or "").strip()
        if request.method == "POST":
            kind = (request.form.get("kind") or "").strip()
            course = (request.form.get("course") or course).strip()
            if kind in KINDS and course:
                if request.form.get("move"):
                    to = clean(request.form.get("to"), 40)
                    if to and to != course:
                        ex("DELETE FROM policy_docs WHERE course=? AND kind=?", (to, kind), db=db)
                        ex("UPDATE policy_docs SET course=? WHERE course=? AND kind=?", (to, course, kind), db=db)
                        audit(g.user["id"], "policy_moved", "%s %s->%s" % (kind, course, to), db=db)
                        commit()
                        flash_(tr(g.lang, "Saved."))
                        return redirect(url_for("admin_policies", course=to))
                else:
                    body = clean_paper(request.form.get("body"))
                    title = clean(request.form.get("title"), 120)
                    row = q("SELECT * FROM policy_docs WHERE course=? AND kind=?", (course, kind), one=True, db=db)
                    if row:
                        changed = body != (row["body"] or "") or title != (row["title"] or "")
                        ex("""UPDATE policy_docs SET title=?, body=?, updated_at=datetime('now'),
                              version=version+? WHERE id=?""",
                           (title or row["title"], body, 1 if changed else 0, row["id"]), db=db)
                    else:
                        ex("""INSERT INTO policy_docs(course,kind,title,body,version) VALUES(?,?,?,?,1)""",
                           (course, kind, title or TITLES.get(kind, kind), body), db=db)
                    audit(g.user["id"], "policies_saved", "%s/%s" % (course, kind), db=db)
                    commit()
                    flash_(tr(g.lang, "Saved."))
                    return redirect(url_for("admin_policies", course=course))
        if not course:
            cs = courses(db)
            return render_template("admin/policies.html", courses=cs, course="", t={}, kinds=KINDS, titles=TITLES,
                                   labels={c: course_label(c, g.lang) for c in cs}, edit="")
        cs = courses(db)
        return render_template("admin/policies.html", courses=cs, course=course, t=papers(db, course),
                               kinds=KINDS, titles=TITLES, labels={c: course_label(c, g.lang) for c in cs},
                               edit=(request.args.get("edit") or "").strip())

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
        rows = q("""SELECT d.*, p.title, p.body FROM student_docs d
                    JOIN policy_docs p ON p.course=d.course AND p.kind=d.kind
                    WHERE d.student_id=? ORDER BY d.id""", (g.user["id"],), db=db)
        return render_template("student/documents.html", rows=rows)
