"""Full data export: one Excel workbook with a sheet per area, so the academy can keep a copy of everything."""
import os
from datetime import datetime
from io import BytesIO

from flask import abort, g, redirect, render_template, request, send_file, url_for

from . import content as C
from . import services as S
from . import xlsx
from .db import get_db, q
from .i18n import tr

DAYS_AR = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
NOTE_ROLES = ("student", "teacher", "admin", "supervisor", "ops", "owner")
NOTE_ROLE_AR = {"student": "الطالب", "teacher": "المدرس", "admin": "الأدمن",
                "supervisor": "السوبر فايزر", "ops": "التشغيل", "owner": "الإدارة"}


def note_roles_text(n):
    """The export shows who a note was opened to, read the same way the record reads it: an empty list on an older
    note keeps that note's old meaning."""
    raw = (n["audience_roles"] or "") if "audience_roles" in n.keys() else ""
    got = set(r for r in raw.split(",") if r in NOTE_ROLES)
    if not got:
        got = {"admin", "owner"} if n["audience"] == "admin" else set(NOTE_ROLES)
    if got >= set(NOTE_ROLES):
        return "الكل"
    return "، ".join(NOTE_ROLE_AR[r] for r in NOTE_ROLES if r in got)
ROLE_AR = {"owner": "مالك", "admin": "أدمن", "management": "إدارة", "supervisor": "مشرف",
           "teacher": "إنستراكتور", "student": "طالب"}
ATT_AR = {"present": "حاضر", "absent": "غايب", "late": "متأخر", "excused": "بعذر"}
ENR_AR = {"pending_payment": "مستني الدفع", "waitlist": "قائمة انتظار", "active": "شغال",
          "completed": "خلص", "dropped": "ساب"}
GRP_AR = {"forming": "بيتكون", "active": "شغال", "completed": "خلص", "cancelled": "ملغي"}
SES_AR = {"scheduled": "قادمة", "held": "اتعملت", "cancelled": "ملغية"}
PAY_AR = {"pending": "مستني المراجعة", "approved": "مقبول", "rejected": "مرفوض"}
KIND_AR = {"lecture": "محاضرة", "exam": "امتحان نهائي"}
STATUS_AR = {k: ar for k, _en, ar in C.STATUSES}
MODE_AR = {"online": "أونلاين", "offline": "أوفلاين — فرع المنصورة"}
YES = lambda v: "نعم" if v else "لا"


def days_ar(text):
    out = []
    for part in (text or "").split(","):
        part = part.strip()
        if part.isdigit() and int(part) < 7:
            out.append(DAYS_AR[int(part)])
    return " + ".join(out)


def _dt(ts):
    return (ts or "")[:16].replace("T", " ")


def sheet_list(db):
    """Every sheet of the workbook, in order: (name, headers, rows)."""
    s = []

    rows = q("""SELECT u.name, u.phone, u.email, l.number lnum, g.name gname, t.name tname, g.mode, e.status estatus, st.status sstatus, st.hear_about,
                       st.placement_score, st.stage, e.created_at, st.notes,
                       (SELECT COUNT(*) FROM attendance a WHERE a.student_id=u.id) marks,
                       (SELECT COUNT(*) FROM attendance a WHERE a.student_id=u.id AND a.status IN ('present','late')) present
                FROM users u
                LEFT JOIN students st ON st.user_id=u.id
                LEFT JOIN enrollments e ON e.student_id=u.id AND e.status!='dropped'
                LEFT JOIN levels l ON l.id=e.level_id
                LEFT JOIN groups g ON g.id=e.group_id
                LEFT JOIN users t ON t.id=g.teacher_id
                WHERE u.role='student' ORDER BY u.name""", db=db)
    s.append(("الطلاب", ["الاسم", "الموبايل", "الإيميل", "المستوى", "المجموعة", "الإنستراكتور", "النظام", "حالة التسجيل", "حالة الطالب", "عرفنا منين",
                        "درجة تحديد المستوى", "المرحلة", "تاريخ التسجيل", "ملاحظات", "مرات تسجيل الحضور", "مرات الحضور"],
              [[r["name"], r["phone"], r["email"], ("مستوى %s" % r["lnum"]) if r["lnum"] else "", r["gname"], r["tname"],
                MODE_AR.get(r["mode"], r["mode"] or ""), ENR_AR.get(r["estatus"], r["estatus"] or ""), STATUS_AR.get(r["sstatus"], r["sstatus"] or ""), r["hear_about"] or "", r["placement_score"],
                r["stage"] or "", _dt(r["created_at"]), r["notes"], r["marks"], r["present"]] for r in rows]))

    rows = q("""SELECT u.name, u.email, u.phone, u.active,
                       (SELECT COUNT(*) FROM groups g WHERE g.teacher_id=u.id AND g.status IN ('forming','active')) gn,
                       (SELECT COUNT(*) FROM enrollments e JOIN groups g ON g.id=e.group_id WHERE g.teacher_id=u.id AND e.status='active') sn,
                       (SELECT COUNT(*) FROM sessions s JOIN groups g ON g.id=s.group_id WHERE g.teacher_id=u.id AND s.status='held') held,
                       (SELECT COUNT(*) FROM attendance a JOIN sessions s ON s.id=a.session_id JOIN groups g ON g.id=s.group_id WHERE g.teacher_id=u.id) marks,
                       (SELECT COUNT(*) FROM attendance a JOIN sessions s ON s.id=a.session_id JOIN groups g ON g.id=s.group_id WHERE g.teacher_id=u.id AND a.status IN ('present','late')) present,
                       (SELECT ROUND(AVG(r.stars),2) FROM instructor_ratings r WHERE r.teacher_id=u.id) rating
                FROM users u WHERE u.role='teacher' AND COALESCE(u.deleted_at,'')='' ORDER BY u.name""", db=db)
    s.append(("الإنستراكتورز", ["الاسم", "الإيميل", "الموبايل", "نشط", "عدد المجموعات", "عدد الطلاب", "محاضرات اتعملت",
                             "مرات تسجيل الحضور", "مرات الحضور", "تقييم الطلاب"],
              [[r["name"], r["email"], r["phone"], YES(r["active"]), r["gn"], r["sn"], r["held"], r["marks"], r["present"],
                r["rating"]] for r in rows]))

    rows = q("""SELECT g.name, l.number lnum, t.name tname, g.mode, g.course_type, g.days, g.start_time, g.end_time, g.capacity,
                       (SELECT COUNT(*) FROM enrollments e WHERE e.group_id=g.id AND e.status='active') seats,
                       g.status, g.start_date, g.location, g.online_link,
                       (SELECT COUNT(*) FROM sessions s WHERE s.group_id=g.id AND s.status='held') held,
                       (SELECT COUNT(*) FROM sessions s WHERE s.group_id=g.id) total
                FROM groups g JOIN levels l ON l.id=g.level_id LEFT JOIN users t ON t.id=g.teacher_id
                ORDER BY g.status, g.start_date DESC""", db=db)
    s.append(("المجموعات", ["المجموعة", "المستوى", "الإنستراكتور", "النظام", "نوع الدورة", "الأيام", "من", "إلى", "السعة",
                          "عدد الطلاب", "الحالة", "تاريخ البداية", "المكان", "لينك أونلاين", "محاضرات اتعملت", "إجمالي المحاضرات"],
              [[r["name"], "مستوى %s" % r["lnum"], r["tname"], MODE_AR.get(r["mode"], r["mode"]), r["course_type"],
                days_ar(r["days"]), r["start_time"], r["end_time"], r["capacity"], r["seats"],
                GRP_AR.get(r["status"], r["status"]), r["start_date"], r["location"], r["online_link"], r["held"], r["total"]] for r in rows]))

    rows = q("""SELECT s.date, s.number, g.name gname, l.number lnum, t.name tname, s.start_time, s.end_time, s.kind, s.status,
                       s.started_at,
                       (SELECT COUNT(*) FROM attendance a WHERE a.session_id=s.id AND a.status IN ('present','late')) p,
                       (SELECT COUNT(*) FROM attendance a WHERE a.session_id=s.id AND a.status='absent') ab,
                       (SELECT COUNT(*) FROM session_material sm WHERE sm.session_id=s.id AND (COALESCE(sm.material_url,'')<>'' OR COALESCE(sm.recording_url,'')<>'')) mat,
                       COALESCE((SELECT sm.task_released FROM session_material sm WHERE sm.session_id=s.id),0) task
                FROM sessions s JOIN groups g ON g.id=s.group_id JOIN levels l ON l.id=g.level_id
                LEFT JOIN users t ON t.id=g.teacher_id
                ORDER BY s.date DESC, s.start_time""", db=db)
    s.append(("المحاضرات", ["التاريخ", "المجموعة", "المستوى", "الإنستراكتور", "رقم المحاضرة", "من", "إلى", "النوع", "الحالة",
                          "وقت دخول الإنستراكتور", "حاضر", "غايب", "المادة اتنزلت", "التاسك اتنزل"],
              [[r["date"], r["gname"], "مستوى %s" % r["lnum"], r["tname"], r["number"], r["start_time"], r["end_time"],
                KIND_AR.get(r["kind"], r["kind"]), SES_AR.get(r["status"], r["status"]), _dt(r["started_at"]),
                r["p"], r["ab"], YES(r["mat"]), YES(r["task"])] for r in rows]))

    rows = q("""SELECT s.date, g.name gname, s.number, u.name sname, a.status, m.name marked, a.marked_at
                FROM attendance a JOIN sessions s ON s.id=a.session_id JOIN groups g ON g.id=s.group_id
                JOIN users u ON u.id=a.student_id LEFT JOIN users m ON m.id=a.marked_by
                ORDER BY s.date DESC, s.number, u.name""", db=db)
    s.append(("الحضور", ["التاريخ", "المجموعة", "رقم المحاضرة", "الطالب", "الحالة", "سجله", "وقت التسجيل"],
              [[r["date"], r["gname"], r["number"], r["sname"], ATT_AR.get(r["status"], r["status"]), r["marked"],
                _dt(r["marked_at"])] for r in rows]))

    rows = q("""SELECT p.paid_at, u.name sname, l.number lnum, p.amount, p.method, p.status, p.reference, p.note, r.name reviewer,
                       p.receipt_no, p.channel
                FROM payments p JOIN users u ON u.id=p.student_id
                LEFT JOIN enrollments e ON e.id=p.enrollment_id LEFT JOIN levels l ON l.id=e.level_id
                LEFT JOIN users r ON r.id=p.reviewed_by ORDER BY p.paid_at DESC""", db=db)
    s.append(("المدفوعات", ["التاريخ", "الطالب", "المستوى", "المبلغ", "الطريقة", "الحالة", "رقم الإيصال", "المصدر", "المرجع", "ملاحظة", "راجعه"],
              [[_dt(r["paid_at"]), r["sname"], ("مستوى %s" % r["lnum"]) if r["lnum"] else "", r["amount"], r["method"],
                PAY_AR.get(r["status"], r["status"]), r["receipt_no"],
                {"desk": "الاستقبال", "online": "أونلاين"}.get(r["channel"], r["channel"]),
                r["reference"], r["note"], r["reviewer"]] for r in rows]))

    rows = q("""SELECT e.date, e.category, e.description, e.vendor, e.method, e.receipt_no, e.amount, e.note, u.name byname
                FROM expenses e LEFT JOIN users u ON u.id=e.recorded_by ORDER BY e.date DESC, e.id DESC""", db=db)
    s.append(("المصروفات", ["التاريخ", "النوع", "البيان", "الجهة", "الطريقة", "رقم الإيصال", "المبلغ", "ملاحظة", "سجله"],
              [[r["date"], r["category"], r["description"], r["vendor"], r["method"], r["receipt_no"], r["amount"],
                r["note"], r["byname"]] for r in rows]))

    rows = q("""SELECT qa.submitted_at, g.name gname, s.number, u.name sname, qq.text qtext, qq.kind qkind,
                       qa.points, qq.points maxp, qa.graded, qa.choice, qa.text atext
                FROM quiz_answers qa JOIN quiz_questions qq ON qq.id=qa.question_id
                JOIN sessions s ON s.id=qa.session_id JOIN groups g ON g.id=s.group_id JOIN users u ON u.id=qa.student_id
                ORDER BY qa.submitted_at DESC""", db=db)
    s.append(("الكويزات والدرجات", ["وقت التسليم", "المجموعة", "رقم المحاضرة", "الطالب", "السؤال", "نوع السؤال", "الدرجة",
                                "من", "مصحح", "اختيار الطالب", "إجابة الطالب"],
              [[_dt(r["submitted_at"]), r["gname"], r["number"], r["sname"], r["qtext"], r["qkind"], r["points"], r["maxp"],
                YES(r["graded"]), r["choice"], r["atext"]] for r in rows]))

    rows = q("""SELECT a.submitted_at, g.name gname, s.number, u.name sname, a.score, a.max_score, a.needs_review, a.manual_score
                FROM exam_attempts a JOIN sessions s ON s.id=a.session_id JOIN groups g ON g.id=s.group_id
                JOIN users u ON u.id=a.student_id ORDER BY a.submitted_at DESC""", db=db)
    s.append(("الامتحانات النهائية", ["وقت التسليم", "المجموعة", "رقم المحاضرة", "الطالب", "الدرجة", "من", "محتاج مراجعة", "درجة يدوية"],
              [[_dt(r["submitted_at"]), r["gname"], r["number"], r["sname"], r["score"], r["max_score"],
                YES(r["needs_review"]), r["manual_score"]] for r in rows]))

    rows = q("""SELECT n.created_at, u.name sname, a.name aname, n.kind, n.audience, n.audience_roles, n.body, n.video
                FROM student_notes n JOIN users u ON u.id=n.student_id LEFT JOIN users a ON a.id=n.author_id
                ORDER BY n.created_at DESC""", db=db)
    s.append(("الملاحظات", ["التاريخ", "الطالب", "كاتبها", "النوع", "تظهر لمين", "الملاحظة", "فيديو"],
              [[_dt(r["created_at"]), r["sname"], r["aname"], r["kind"], note_roles_text(r),
                r["body"], r["video"]] for r in rows]))

    rows = q("""SELECT m.created_at, g.name gname, m.session_number, m.title, m.kind, COALESCE(NULLIF(m.url,''), m.filename) src,
                       u.name uploader
                FROM materials m JOIN groups g ON g.id=m.group_id LEFT JOIN users u ON u.id=m.uploaded_by
                ORDER BY m.created_at DESC""", db=db)
    s.append(("المواد", ["التاريخ", "المجموعة", "رقم المحاضرة", "العنوان", "النوع", "اللينك أو الملف", "رفعها"],
              [[_dt(r["created_at"]), r["gname"], r["session_number"], r["title"], r["kind"], r["src"], r["uploader"]] for r in rows]))

    rows = q("""SELECT u.name, u.email, u.phone, u.role, u.supervisor, u.active, u.must_change_password, u.created_at
                FROM users u WHERE COALESCE(u.deleted_at,'')='' ORDER BY u.role, u.name""", db=db)
    s.append(("الحسابات", ["الاسم", "الإيميل", "الموبايل", "الدور", "مشرف كمان", "نشط", "لازم يغير الباسورد", "تاريخ الإنشاء"],
              [[r["name"], r["email"], r["phone"], ROLE_AR.get(r["role"], r["role"]), YES(r["supervisor"]), YES(r["active"]),
                YES(r["must_change_password"]), _dt(r["created_at"])] for r in rows]))

    rows = q("""SELECT qq.session_number, l.number lnum, qq.kind, qq.text, qq.points
                FROM quiz_questions qq JOIN levels l ON l.id=qq.level_id
                ORDER BY l.number, qq.session_number, qq.position""", db=db)
    s.append(("أسئلة الكويز", ["المستوى", "رقم المحاضرة", "نوع السؤال", "السؤال", "الدرجة"],
              [["مستوى %s" % r["lnum"], r["session_number"], r["kind"], r["text"], r["points"]] for r in rows]))

    rows = q("""SELECT l.number lnum, eq.kind, eq.text, eq.points FROM exam_questions eq
                JOIN exams e ON e.id=eq.exam_id JOIN levels l ON l.id=e.level_id ORDER BY l.number, eq.position""", db=db)
    s.append(("أسئلة الامتحان", ["المستوى", "نوع السؤال", "السؤال", "الدرجة"],
              [["مستوى %s" % r["lnum"], r["kind"], r["text"], r["points"]] for r in rows]))

    rows = q("SELECT number, name_en, cefr, price, weeks, lectures, per_week FROM levels ORDER BY number", db=db)
    s.append(("المستويات", ["الرقم", "الاسم", "CEFR", "السعر", "الأسابيع", "المحاضرات", "في الأسبوع"],
              [[r["number"], r["name_en"], r["cefr"], r["price"], r["weeks"], r["lectures"], r["per_week"]] for r in rows]))

    rows = q("""SELECT u.name sname, g.name gname, sc.commitment, sc.interaction, sc.home_tracker, sc.presentation, sc.certified_at
                FROM score_sheets sc JOIN users u ON u.id=sc.student_id JOIN groups g ON g.id=sc.group_id
                ORDER BY g.name, u.name""", db=db)
    s.append(("تقييم المهارات", ["الطالب", "المجموعة", "الالتزام", "التفاعل", "متابعة البيت", "العرض", "معتمد في"],
              [[r["sname"], r["gname"], r["commitment"], r["interaction"], r["home_tracker"], r["presentation"],
                _dt(r["certified_at"])] for r in rows]))

    rows = q("""SELECT r.created_at, u.name sname, t.name tname, g.name gname, r.stars, r.comment
                FROM instructor_ratings r JOIN users u ON u.id=r.student_id JOIN users t ON t.id=r.teacher_id
                JOIN groups g ON g.id=r.group_id ORDER BY r.created_at DESC""", db=db)
    s.append(("تقييمات الإنستراكتورز", ["التاريخ", "الطالب", "الإنستراكتور", "المجموعة", "النجوم", "التعليق"],
              [[_dt(r["created_at"]), r["sname"], r["tname"], r["gname"], r["stars"], r["comment"]] for r in rows]))

    rows = q("""SELECT f.created_at, u.name sname, f.kind, f.status, f.note, f.last_contact_at, f.next_action_at, f.resolved_at
                FROM followups f JOIN users u ON u.id=f.student_id ORDER BY f.created_at DESC""", db=db)
    s.append(("المتابعات", ["التاريخ", "الطالب", "النوع", "الحالة", "ملاحظة", "آخر تواصل", "الإجراء الجاي", "اتقفلت في"],
              [[_dt(r["created_at"]), r["sname"], r["kind"], r["status"], r["note"], _dt(r["last_contact_at"]),
                _dt(r["next_action_at"]), _dt(r["resolved_at"])] for r in rows]))

    rows = q("""SELECT l.at, u.name sname, f.kind, l.channel, l.note, w.name byname FROM followup_log l
                JOIN followups f ON f.id=l.followup_id JOIN users u ON u.id=f.student_id
                LEFT JOIN users w ON w.id=l.user_id ORDER BY l.at DESC""", db=db)
    s.append(("سجل المتابعات", ["التاريخ", "الطالب", "نوع المتابعة", "الوسيلة", "ملاحظة", "بواسطة"],
              [[_dt(r["at"]), r["sname"], r["kind"], r["channel"], r["note"], r["byname"]] for r in rows]))

    rows = q("""SELECT o.date, o.start_time, u.name sname, g.name gname, t.name tname, o.status, o.note
                FROM one_to_ones o JOIN users u ON u.id=o.student_id JOIN groups g ON g.id=o.group_id
                LEFT JOIN users t ON t.id=o.teacher_id ORDER BY o.date DESC""", db=db)
    s.append(("الجلسات الفردية", ["التاريخ", "الوقت", "الطالب", "المجموعة", "الإنستراكتور", "الحالة", "ملاحظة"],
              [[r["date"], r["start_time"], r["sname"], r["gname"], r["tname"], r["status"], r["note"]] for r in rows]))

    rows = q("""SELECT ir.created_at, u.name sname, ir.status, t.name tname, ir.chosen, ir.done_at, ir.feedback
                FROM intro_requests ir JOIN users u ON u.id=ir.student_id LEFT JOIN users t ON t.id=ir.instructor_id
                ORDER BY ir.created_at DESC""", db=db)
    s.append(("الاجتماعات التعريفية", ["التاريخ", "الطالب", "الحالة", "الإنستراكتور", "الموعد", "اتعمل في", "ملاحظات"],
              [[_dt(r["created_at"]), r["sname"], r["status"], r["tname"], r["chosen"], _dt(r["done_at"]), r["feedback"]] for r in rows]))

    rows = q("""SELECT m.created_at, u.name rname, m.kind, m.body, m.read_at FROM messages m
                JOIN users u ON u.id=m.student_id ORDER BY m.created_at DESC""", db=db)
    s.append(("الإشعارات", ["التاريخ", "المستلم", "النوع", "النص", "اتقرأ في"],
              [[_dt(r["created_at"]), r["rname"], r["kind"], r["body"], _dt(r["read_at"])] for r in rows]))

    rows = q("""SELECT ma.created_at, t.name tname, g.name gname, s.number, ma.step, ma.hours
                FROM material_alerts ma LEFT JOIN users t ON t.id=ma.teacher_id LEFT JOIN groups g ON g.id=ma.group_id
                LEFT JOIN sessions s ON s.id=ma.session_id ORDER BY ma.created_at DESC""", db=db)
    s.append(("تنبيهات المادة", ["التاريخ", "الإنستراكتور", "المجموعة", "رقم المحاضرة", "الخطوة", "بعد كام ساعة"],
              [[_dt(r["created_at"]), r["tname"], r["gname"], r["number"], r["step"], r["hours"]] for r in rows]))

    rows = q("""SELECT key, value FROM settings WHERE key NOT LIKE '%secret%' AND key NOT LIKE '%token%'
                AND key NOT LIKE '%password%' AND key NOT LIKE 'demo_seed%' ORDER BY key""", db=db)
    s.append(("الإعدادات", ["الإعداد", "القيمة"], [[r["key"], r["value"]] for r in rows]))
    return s


def register_export(app, ns):
    need = ns.need
    flash_ = ns.flash_
    tr = ns.tr

    @app.route("/admin/export", methods=["GET", "POST"])
    @need("management")
    def admin_export():
        db = get_db()
        from . import backup as B
        data_dir = os.path.dirname(app.config["DATABASE"])
        if request.method == "POST" and request.form.get("action") == "push":
            last = B.last_backup(os.path.join(data_dir, "backups"))
            if not last:
                flash_(tr(g.lang, "There is no archive on the host yet."), "err")
            else:
                rec = B.push_offsite(last["path"], data_dir)
                flash_(tr(g.lang, "The copy went out.") if rec["ok"]
                          else tr(g.lang, "The copy did not go out:") + " " + (rec["error"] or "—"),
                          "" if rec["ok"] else "err")
            return redirect(url_for("admin_export"))
        sheets = sheet_list(db)
        return render_template("admin/export.html", sheets=[(n, len(rows)) for n, _h, rows in sheets],
                               total=sum(len(rows) for _n, _h, rows in sheets), now=S.now(),
                               offsite=B.offsite_status(data_dir),
                               last_local=B.last_backup(os.path.join(data_dir, "backups")))

    @app.route("/admin/preflight")
    @need("owner")
    def admin_preflight():
        """The launch check, run from the platform: it reads the live site at the configured address and prints pass or
        fail for each thing only the real domain can answer."""
        from . import preflight, seo
        target = seo.site()
        rows, err = [], ""
        try:
            rows = preflight.run(target)
        except Exception as exc:
            err = str(exc)[:200]
        return render_template("admin/preflight.html", rows=rows, target=target, err=err)

    @app.route("/admin/export.xlsx")
    @need("management")
    def admin_export_xlsx():
        db = get_db()
        data = xlsx.build(sheet_list(db))
        name = "zia-academy-backup-%s.xlsx" % datetime.now().strftime("%Y-%m-%d-%H%M")
        return send_file(BytesIO(data), mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                         as_attachment=True, download_name=name)
