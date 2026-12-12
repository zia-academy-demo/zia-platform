"""Who did what: a stable colour per account and the movement log (سجل الحركات)."""
from flask import g

# readable on white and in a printed sheet, distinct from each other and from the burgundy brand
PALETTE = ["#7e1337", "#0b6b5b", "#1d4e89", "#8a5a00", "#5b2a86", "#a8321e",
           "#0f6674", "#6b3fa0", "#2f6b1f", "#8c2f5e", "#3d4a63", "#96631a"]

ACTION_AR = {
    "login": "دخول",
    "registered": "تسجيل حساب",
    "owners_created": "إنشاء حساب المالك",
    "password_changed": "تغيير كلمة السر",
    "password_reset": "تصفير كلمة سر",
    "placement_started": "بدء اختبار تحديد المستوى",
    "placement_done": "إنهاء اختبار تحديد المستوى",
    "group_created": "إنشاء مجموعة",
    "group_activated": "تفعيل مجموعة",
    "group_completed": "إنهاء مجموعة",
    "group_cancelled": "إلغاء مجموعة",
    "student_created": "إضافة طالب",
    "interview_level": "تحديد مستوى بعد المقابلة",
    "enrollment_plan": "خطة أقساط",
    "payment_recorded": "تسجيل دفعة",
    "payment_approved": "اعتماد دفعة",
    "payment_rejected": "رفض دفعة",
    "expense_added": "تسجيل مصروف",
    "expense_recorded": "تسجيل مصروف",
    "hr_pay_set": "تعديل بيانات راتب",
    "attendance": "حضور",
    "expense_deleted": "حذف مصروف",
    "student_note": "إضافة ملاحظة",
    "stage_set": "مرحلة الطالب",
    "broadcast": "رسالة جماعية",
    "offers_saved": "تعديل العروض",
    "zoom_settings": "إعدادات زووم",
    "user_created": "إنشاء مستخدم",
    "user_edited": "تعديل مستخدم",
    "teacher_message": "رسالة لمجموعة",
    "attendance_saved": "تسجيل حضور",
    "session_cancelled": "إلغاء محاضرة",
    "session_student_off": "إعفاء طالب من محاضرة",
    "session_cancel_undone": "تراجع عن إلغاء",
    "makeup_set": "تحديد محاضرة تعويضية",
    "hr_evaluation": "تقييم",
    "ops_evaluation": "تقييم من مدير التشغيل",
    "payroll_posted": "ترحيل مرتبات",
    "lead_added": "إضافة ليد",
    "lead_stage": "تحريك ليد",
    "viewed_course": "فتح محاضرة",
}


ACTION_EN = {
    "login": "Sign-in",
    "registered": "Account registered",
    "owners_created": "Owner account created",
    "password_changed": "Password changed",
    "password_reset": "Password reset",
    "placement_started": "Placement test started",
    "placement_done": "Placement test finished",
    "group_created": "Group created",
    "group_activated": "Group activated",
    "group_completed": "Group finished",
    "group_cancelled": "Group cancelled",
    "student_created": "Student added",
    "interview_level": "Level set after the interview",
    "enrollment_plan": "Instalment plan",
    "payment_recorded": "Payment recorded",
    "payment_approved": "Payment approved",
    "payment_rejected": "Payment rejected",
    "expense_added": "Expense recorded",
    "expense_recorded": "Expense recorded",
    "hr_pay_set": "Pay details edited",
    "attendance": "Attendance",
    "expense_deleted": "Expense deleted",
    "student_note": "Note added",
    "stage_set": "Student stage",
    "broadcast": "Group message",
    "offers_saved": "Offers edited",
    "zoom_settings": "Zoom settings",
    "user_created": "User created",
    "user_edited": "User edited",
    "teacher_message": "Message to a group",
    "attendance_saved": "Attendance recorded",
    "session_cancelled": "Lecture cancelled",
    "session_student_off": "Student excused from a lecture",
    "session_cancel_undone": "Cancellation undone",
    "makeup_set": "Makeup lecture set",
    "hr_evaluation": "Evaluation",
    "ops_evaluation": "Operations manager evaluation",
    "payroll_posted": "Payroll posted",
    "lead_added": "Lead added",
    "lead_stage": "Lead moved",
    "viewed_course": "Lecture opened",
}


def label(action, lang=None):
    """The action name in the interface language; unknown actions fall back to the stored key."""
    if lang is None:
        try:
            lang = g.get("lang", "ar")
        except Exception:
            lang = "ar"
    return (ACTION_EN if lang == "en" else ACTION_AR).get(action, action)


def pick(uid):
    """The same account always gets the same colour."""
    try:
        return PALETTE[int(uid) % len(PALETTE)]
    except Exception:
        return PALETTE[0]


def color_of(uid, db=None):
    if not uid:
        return "#8a8a8a"
    cache = getattr(g, "_who_cache", None) if g else None
    if cache is not None and uid in cache:
        return cache[uid][1]
    try:
        from zia.db import q
        r = q("SELECT color FROM users WHERE id=?", (uid,), one=True, db=db)
        c = (r["color"] if r and r["color"] else "") or pick(uid)
    except Exception:
        c = pick(uid)
    return c


def name_of(uid, db=None):
    if not uid:
        return "—"
    cache = getattr(g, "_who_cache", None) if g else None
    if cache is not None and uid in cache:
        return cache[uid][0]
    try:
        from zia.db import q
        r = q("SELECT name FROM users WHERE id=?", (uid,), one=True, db=db)
        n = r["name"] if r else "—"
    except Exception:
        n = "—"
    return n


def who(uid, db=None):
    """(name, colour) for a person, cached for the request."""
    if not uid:
        return ("—", "#8a8a8a")
    cache = getattr(g, "_who_cache", None)
    if cache is None:
        cache = {}
        try:
            g._who_cache = cache
        except Exception:
            pass
    if uid not in cache:
        cache[uid] = (name_of(uid, db), color_of(uid, db))
    return cache[uid]


def rows(db, uid=None, start=None, end=None, limit=400, students=False):
    sql = """SELECT a.*, u.name uname, u.color ucolor FROM audit a LEFT JOIN users u ON u.id=a.user_id WHERE 1=1"""
    args = []
    if not students:
        sql += " AND (u.role IS NULL OR u.role!='student')"
    if uid:
        sql += " AND a.user_id=?"
        args.append(int(uid))
    if start:
        sql += " AND date(a.at)>=?"
        args.append(start)
    if end:
        sql += " AND date(a.at)<=?"
        args.append(end)
    sql += " ORDER BY a.id DESC LIMIT ?"
    args.append(int(limit))
    out = []
    for r in db.execute(sql, args).fetchall():
        d = dict(r)
        d["label"] = label(d["action"])
        d["ucolor"] = d.get("ucolor") or pick(d.get("user_id"))
        out.append(d)
    return out


def people(db):
    return db.execute("""SELECT u.id, u.name, u.color, COUNT(a.id) n FROM users u
                         LEFT JOIN audit a ON a.user_id=u.id
                         WHERE u.role NOT IN ('student') GROUP BY u.id ORDER BY u.name""").fetchall()


def today_by_user(db, day=None):
    from zia.services import today
    day = day or today().isoformat()
    return db.execute("""SELECT a.user_id, u.name, u.color, COUNT(*) n FROM audit a JOIN users u ON u.id=a.user_id
                         WHERE date(a.at)=? GROUP BY a.user_id ORDER BY n DESC""", (day,)).fetchall()


def today_actions(db, day=None):
    """{uid: [(label, n), ...]} for the operation manager's 'what each did today'."""
    from zia.services import today
    day = day or today().isoformat()
    out = {}
    for r in db.execute("""SELECT user_id, action, COUNT(*) n FROM audit WHERE date(at)=? AND user_id IS NOT NULL
                           GROUP BY user_id, action ORDER BY n DESC""", (day,)).fetchall():
        out.setdefault(r["user_id"], []).append((label(r["action"]), r["n"]))
    return out


def register_audit(app, ns):
    need = ns.need
    commit = ns.commit
    clean = ns.clean
    to_int = ns.to_int
    from flask import render_template, request, g

    @app.route("/audit")
    @need("management", "ops", "supervisor", "accountant")
    def audit_log():
        from zia.db import get_db
        db = get_db()
        uid = to_int(request.args.get("uid")) or None
        start = clean(request.args.get("start"), 10) or ""
        end = clean(request.args.get("end"), 10) or ""
        students = request.args.get("students") == "1"
        return render_template("audit.html", rows=rows(db, uid, start, end, students=students or bool(uid)),
                               people=people(db), uid=uid, start=start, end=end, actions=(ACTION_EN if g.get("lang", "ar") == "en" else ACTION_AR),
                               students=students, today_rows=today_by_user(db))
