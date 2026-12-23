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
    "booking_save": "حفظ حجز",
    "booking_edit": "تعديل حجز",
    "course_added": "إضافة دورة",
    "cash_close": "إقفال الخزنة",
    "contract": "عقد",
    "discount_approved": "اعتماد خصم",
    "doc_acked": "إقرار باستلام مستند",
    "email_changed": "تغيير البريد",
    "errors_seen": "مراجعة سجل الأخطاء",
    "feedback_file_deleted": "حذف ملف فيدباك",
    "feedback_files_added": "إضافة ملفات فيدباك",
    "feedback_links_saved": "حفظ روابط الفيدباك",
    "followup_assign": "إسناد متابعة",
    "group_add": "إضافة طالب لمجموعة",
    "group_remove": "إزالة طالب من مجموعة",
    "group_auto_cancelled": "إلغاء تلقائي لمجموعة",
    "group_note": "ملاحظة على مجموعة",
    "group_note_delete": "حذف ملاحظة مجموعة",
    "group_teacher_changed": "تغيير مدرس مجموعة",
    "group_rename_offline": "تغيير اسم مجموعة من غير المنصة",
    "groups_capacity_10": "سعة المجموعة عشرة",
    "hr_account_seat": "تعديل مقعد الحساب",
    "hr_account_account_off": "إيقاف حساب",
    "hr_account_account_on": "تشغيل حساب",
    "hr_account_account_delete": "حذف حساب",
    "hr_account_reset": "تصفير حساب",
    "hr_adjustment_approve": "اعتماد جزاء أو مكافأة",
    "hr_adjustment_reject": "رفض جزاء أو مكافأة",
    "hr_applicant_added": "إضافة متقدم للتوظيف",
    "hr_applicant_stage": "تحريك متقدم للتوظيف",
    "hr_attendance_clear": "مسح حضور الفريق",
    "hr_attendance_in": "تسجيل حضور فريق",
    "hr_attendance_out": "تسجيل انصراف فريق",
    "hr_attendance_self_in": "تسجيل حضور ذاتي",
    "hr_attendance_self_out": "تسجيل انصراف ذاتي",
    "hr_contract": "عقد موظف",
    "hr_contract_end": "إنهاء عقد",
    "hr_document_added": "إضافة مستند موظف",
    "hr_document_deleted": "حذف مستند موظف",
    "hr_employee_new": "إضافة موظف",
    "hr_profile_set": "تعديل بيانات موظف",
    "hr_rate_set": "تعديل سعر الساعة",
    "hr_seat": "تعديل مقعد",
    "hr_vacation_request": "طلب أجازة",
    "hr_vacation_approve": "اعتماد أجازة",
    "hr_vacation_reject": "رفض أجازة",
    "hr_bonus_proposed": "اقتراح مكافأة",
    "hr_penalty_proposed": "اقتراح جزاء",
    "interview": "مقابلة",
    "lead_contacted": "تواصل مع ليد",
    "lead_logged_today": "تسجيل متابعة اليوم",
    "lead_promoted_from_account": "تحويل حساب إلى ليد",
    "level_added": "إضافة مستوى",
    "level_deleted": "حذف مستوى",
    "level_hidden": "إخفاء مستوى",
    "level_price": "سعر مستوى",
    "level_removed": "إزالة مستوى",
    "level_stage_added": "إضافة مرحلة مستوى",
    "level_stage_renamed": "تغيير اسم مرحلة",
    "login_2fa": "دخول بخطوتين",
    "login_2fa_failed": "فشل خطوة التحقق",
    "login_2fa_recovery": "دخول بكود استرجاع",
    "material_alert_roles": "تنبيه المواد",
    "material_deleted": "حذف مادة",
    "meeting_assigned": "إسناد مقابلة",
    "meeting_free_toggled": "فتح أو قفل موعد",
    "meeting_requested": "طلب مقابلة",
    "meeting_started": "بدء مقابلة",
    "note_delete": "حذف ملاحظة",
    "offer_added": "إضافة عرض",
    "offer_removed": "حذف عرض",
    "offer_saved": "حفظ عرض",
    "offer_toggled": "تشغيل أو إيقاف عرض",
    "opening_balance": "رصيد افتتاحي",
    "password_reset_asked": "طلب تصفير كلمة سر",
    "password_reset_closed": "إغلاق طلب تصفير",
    "password_reset_done": "تنفيذ تصفير كلمة سر",
    "password_reset_sent": "إرسال كود تصفير",
    "payment_receipt": "إيصال دفع",
    "payout_reopened": "إعادة فتح مستحقات",
    "payout_settled": "تسوية مستحقات",
    "payroll_ack": "إقرار مرتبات",
    "payroll_approved": "اعتماد مرتبات",
    "payroll_cap": "سقف مرتبات",
    "placement_credit": "رصيد اختبار تحديد المستوى",
    "placement_credit_default": "رصيد تحديد المستوى الافتراضي",
    "placement_fee": "سعر اختبار تحديد المستوى",
    "policies_saved": "حفظ السياسات",
    "policy_moved": "نقل سياسة",
    "price_changed": "تغيير سعر",
    "price_set": "تحديد سعر",
    "private_lecture_added": "إضافة محاضرة خاصة",
    "private_lecture_cancelled": "إلغاء محاضرة خاصة",
    "private_lecture_paid": "دفع محاضرة خاصة",
    "q_import_answers": "استيراد إجابات",
    "q_import_saved": "حفظ أسئلة مستوردة",
    "q_import_uploaded": "رفع ملف أسئلة",
    "quick_test": "اختبار سريع",
    "quiz_submitted": "تسليم هوم تراكر",
    "rated_instructor": "تقييم مدرس",
    "redirects": "الروابط القديمة",
    "refund": "استرداد",
    "refund_confirmed": "اعتماد استرداد",
    "refund_rejected": "رفض استرداد",
    "scores_saved": "حفظ درجات",
    "session_compensated": "محاضرة تعويضية",
    "session_held": "محاضرة اتعملت",
    "session_link_set": "رابط المحاضرة",
    "session_material": "مادة محاضرة",
    "session_released": "إخلاء محاضرة",
    "session_taught_by": "تدريس محاضرة بديل",
    "session_teacher": "مدرس المحاضرة",
    "sessions_revoked": "إلغاء محاضرات",
    "site_settings": "إعدادات الموقع",
    "student_docs_sent": "إرسال مستندات الطالب",
    "student_no_group": "طالب بدون مجموعة",
    "team_evaluation": "تقييم فريق",
    "to_group": "نقل لمجموعة",
    "transfer": "تحويل",
    "trial_assigned": "إسناد محاضرة تجريبية",
    "trial_link_sent": "إرسال رابط التجريبية",
    "trial_requested": "طلب محاضرة تجريبية",
    "trial_session_created": "إنشاء محاضرة تجريبية",
    "trial_session_cancel": "إلغاء محاضرة تجريبية",
    "trial_session_confirm": "تأكيد محاضرة تجريبية",
    "trial_session_done": "إنهاء محاضرة تجريبية",
    "twofa_disabled": "إيقاف التحقق بخطوتين",
    "twofa_enabled": "تشغيل التحقق بخطوتين",
    "twofa_switch": "تغيير التحقق بخطوتين",
    "user_deleted": "حذف مستخدم",
    "user_restored": "استرجاع مستخدم",
    "year_open": "فتح سنة",
    "year_close": "إقفال سنة",
    "year_reopen": "إعادة فتح سنة",
    "refund_requested": "طلب استرداد",
    "payment_requested": "طلب دفع",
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
    "booking_save": "Booking saved",
    "booking_edit": "Booking edited",
    "course_added": "Course added",
    "cash_close": "Cash closed",
    "contract": "Contract",
    "discount_approved": "Discount approved",
    "doc_acked": "Document acknowledged",
    "email_changed": "Email changed",
    "errors_seen": "Error log reviewed",
    "feedback_file_deleted": "Feedback file deleted",
    "feedback_files_added": "Feedback files added",
    "feedback_links_saved": "Feedback links saved",
    "followup_assign": "Follow-up assigned",
    "group_add": "Student added to a group",
    "group_remove": "Student removed from a group",
    "group_auto_cancelled": "Group cancelled automatically",
    "group_note": "Group note",
    "group_note_delete": "Group note deleted",
    "group_teacher_changed": "Group instructor changed",
    "group_rename_offline": "Group renamed offline",
    "groups_capacity_10": "Group capacity of ten",
    "hr_account_seat": "Account seat changed",
    "hr_account_account_off": "Account deactivated",
    "hr_account_account_on": "Account reactivated",
    "hr_account_account_delete": "Account deleted",
    "hr_account_reset": "Account reset",
    "hr_adjustment_approve": "Penalty or bonus approved",
    "hr_adjustment_reject": "Penalty or bonus rejected",
    "hr_applicant_added": "Applicant added",
    "hr_applicant_stage": "Applicant moved",
    "hr_attendance_clear": "Team attendance cleared",
    "hr_attendance_in": "Team check-in",
    "hr_attendance_out": "Team check-out",
    "hr_attendance_self_in": "Self check-in",
    "hr_attendance_self_out": "Self check-out",
    "hr_contract": "Employee contract",
    "hr_contract_end": "Contract ended",
    "hr_document_added": "Employee document added",
    "hr_document_deleted": "Employee document deleted",
    "hr_employee_new": "Employee added",
    "hr_profile_set": "Employee profile updated",
    "hr_rate_set": "Hourly rate set",
    "hr_seat": "Seat changed",
    "hr_vacation_request": "Vacation requested",
    "hr_vacation_approve": "Vacation approved",
    "hr_vacation_reject": "Vacation rejected",
    "hr_bonus_proposed": "Bonus proposed",
    "hr_penalty_proposed": "Penalty proposed",
    "interview": "Interview",
    "lead_contacted": "Lead contacted",
    "lead_logged_today": "Today's follow-up logged",
    "lead_promoted_from_account": "Account turned into a lead",
    "level_added": "Level added",
    "level_deleted": "Level deleted",
    "level_hidden": "Level hidden",
    "level_price": "Level price",
    "level_removed": "Level removed",
    "level_stage_added": "Level stage added",
    "level_stage_renamed": "Level stage renamed",
    "login_2fa": "Two-step sign-in",
    "login_2fa_failed": "Two-step verification failed",
    "login_2fa_recovery": "Sign-in with a recovery code",
    "material_alert_roles": "Materials alert",
    "material_deleted": "Material deleted",
    "meeting_assigned": "Meeting assigned",
    "meeting_free_toggled": "Slot opened or closed",
    "meeting_requested": "Meeting requested",
    "meeting_started": "Meeting started",
    "note_delete": "Note deleted",
    "offer_added": "Offer added",
    "offer_removed": "Offer removed",
    "offer_saved": "Offer saved",
    "offer_toggled": "Offer switched",
    "opening_balance": "Opening balance",
    "password_reset_asked": "Password reset asked",
    "password_reset_closed": "Password reset closed",
    "password_reset_done": "Password reset done",
    "password_reset_sent": "Reset code sent",
    "payment_receipt": "Payment receipt",
    "payout_reopened": "Payout reopened",
    "payout_settled": "Payout settled",
    "payroll_ack": "Payroll acknowledged",
    "payroll_approved": "Payroll approved",
    "payroll_cap": "Payroll cap",
    "placement_credit": "Placement test credit",
    "placement_credit_default": "Default placement credit",
    "placement_fee": "Placement test fee",
    "policies_saved": "Policies saved",
    "policy_moved": "Policy moved",
    "price_changed": "Price changed",
    "price_set": "Price set",
    "private_lecture_added": "Private lecture added",
    "private_lecture_cancelled": "Private lecture cancelled",
    "private_lecture_paid": "Private lecture paid",
    "q_import_answers": "Answers imported",
    "q_import_saved": "Imported questions saved",
    "q_import_uploaded": "Question file uploaded",
    "quick_test": "Quick test",
    "quiz_submitted": "Home tracker submitted",
    "rated_instructor": "Instructor rated",
    "redirects": "Old links",
    "refund": "Refund",
    "refund_confirmed": "Refund confirmed",
    "refund_rejected": "Refund rejected",
    "scores_saved": "Scores saved",
    "session_compensated": "Compensatory lecture",
    "session_held": "Lecture held",
    "session_link_set": "Lecture link set",
    "session_material": "Lecture material",
    "session_released": "Lecture released",
    "session_taught_by": "Lecture taught by someone else",
    "session_teacher": "Lecture instructor",
    "sessions_revoked": "Lectures revoked",
    "site_settings": "Site settings",
    "student_docs_sent": "Student documents sent",
    "student_no_group": "Student without a group",
    "team_evaluation": "Team evaluation",
    "to_group": "Moved to a group",
    "transfer": "Transfer",
    "trial_assigned": "Trial lecture assigned",
    "trial_link_sent": "Trial link sent",
    "trial_requested": "Trial lecture requested",
    "trial_session_created": "Trial session created",
    "trial_session_cancel": "Trial session cancelled",
    "trial_session_confirm": "Trial session confirmed",
    "trial_session_done": "Trial session finished",
    "twofa_disabled": "Two-factor turned off",
    "twofa_enabled": "Two-factor turned on",
    "twofa_switch": "Two-factor switched",
    "user_deleted": "User deleted",
    "user_restored": "User restored",
    "year_open": "Year opened",
    "year_close": "Year closed",
    "year_reopen": "Year reopened",
    "refund_requested": "Refund requested",
    "payment_requested": "Payment requested",
}


def label(action, lang=None):
    """The action name in the interface language. An Arabic screen never shows an English key."""
    if lang is None:
        try:
            lang = g.get("lang", "ar")
        except Exception:
            lang = "ar"
    if lang == "en":
        return ACTION_EN.get(action) or (action or "").replace("_", " ").strip().capitalize()
    # Arabic: an unmapped code never shows an English word to the user
    return ACTION_AR.get(action) or "حركة"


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
    @need("management", "supervisor", "accountant")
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
