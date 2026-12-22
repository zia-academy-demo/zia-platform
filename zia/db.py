"""SQLite helpers and schema for ZIA Academy."""
import json
import os
import re
import sqlite3
from flask import g, current_app

SCHEMA_VERSION = 95
SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE, phone TEXT DEFAULT '',
  role TEXT NOT NULL CHECK(role IN ('owner','admin','teacher','student','management','supervisor','accountant','ops')),
  password_hash TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, lang TEXT NOT NULL DEFAULT 'ar',
  must_change_password INTEGER DEFAULT 0, supervisor INTEGER NOT NULL DEFAULT 0,
  color TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE UNIQUE INDEX IF NOT EXISTS users_phone ON users(phone) WHERE phone!='';
CREATE TABLE IF NOT EXISTS levels(
  id INTEGER PRIMARY KEY, number INTEGER NOT NULL UNIQUE, name_en TEXT NOT NULL, name_ar TEXT NOT NULL,
  cefr TEXT NOT NULL DEFAULT '', price INTEGER NOT NULL DEFAULT 0, weeks INTEGER NOT NULL DEFAULT 5,
  lectures INTEGER NOT NULL DEFAULT 10, per_week INTEGER NOT NULL DEFAULT 2);
CREATE TABLE IF NOT EXISTS students(
  user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  level_id INTEGER REFERENCES levels(id), placement_score INTEGER, notes TEXT DEFAULT '',
  status TEXT NOT NULL DEFAULT 'booking' CHECK(status IN ('booking','visitor','refund','invite','free_session')),
  status_prev TEXT DEFAULT '', hear_about TEXT DEFAULT '', cs_agent INTEGER REFERENCES users(id),
  booked_at TEXT DEFAULT '', contract_signed INTEGER NOT NULL DEFAULT 0, contract_at TEXT DEFAULT '',
  contract_by INTEGER REFERENCES users(id),
  course_type TEXT NOT NULL DEFAULT 'general', mode TEXT NOT NULL DEFAULT 'online', format TEXT NOT NULL DEFAULT 'group',
  stage TEXT NOT NULL DEFAULT 'registered' CHECK(stage IN ('registered','tested','interviewed','placed')),
  interview_when TEXT DEFAULT '', interview_notes TEXT DEFAULT '', interview_level_id INTEGER REFERENCES levels(id));
CREATE TABLE IF NOT EXISTS groups(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, level_id INTEGER NOT NULL REFERENCES levels(id),
  teacher_id INTEGER REFERENCES users(id), mode TEXT NOT NULL DEFAULT 'offline' CHECK(mode IN ('online','offline')),
  course_type TEXT NOT NULL DEFAULT 'general', format TEXT NOT NULL DEFAULT 'group',
  days TEXT NOT NULL, start_time TEXT NOT NULL, end_time TEXT NOT NULL, capacity INTEGER NOT NULL DEFAULT 8,
  min_students INTEGER NOT NULL DEFAULT 4, status TEXT NOT NULL DEFAULT 'forming' CHECK(status IN ('forming','active','completed','cancelled')),
  start_date TEXT NOT NULL, location TEXT DEFAULT '', online_link TEXT DEFAULT '', created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS sessions(
  id INTEGER PRIMARY KEY, group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
  number INTEGER NOT NULL, date TEXT NOT NULL, start_time TEXT NOT NULL, end_time TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'lecture', status TEXT NOT NULL DEFAULT 'scheduled' CHECK(status IN ('scheduled','held','cancelled')),
  join_url TEXT DEFAULT '', start_url TEXT DEFAULT '', started_at TEXT, exam_released_at TEXT,
  moved_from TEXT DEFAULT '', shift_note TEXT DEFAULT '', on_hold INTEGER NOT NULL DEFAULT 0,
  UNIQUE(group_id, number));
CREATE TABLE IF NOT EXISTS enrollments(
  id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  level_id INTEGER NOT NULL REFERENCES levels(id), group_id INTEGER REFERENCES groups(id) ON DELETE SET NULL,
  status TEXT NOT NULL DEFAULT 'pending_payment' CHECK(status IN ('pending_payment','waitlist','active','completed','dropped')),
  package_levels INTEGER NOT NULL DEFAULT 1, price INTEGER NOT NULL DEFAULT 0, discount INTEGER NOT NULL DEFAULT 0,
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS packages(
  levels INTEGER PRIMARY KEY, price INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS installments(
  id INTEGER PRIMARY KEY, enrollment_id INTEGER NOT NULL REFERENCES enrollments(id) ON DELETE CASCADE,
  position INTEGER NOT NULL, due_date TEXT NOT NULL, amount INTEGER NOT NULL, note TEXT DEFAULT '',
  created_at TEXT NOT NULL DEFAULT (datetime('now')), UNIQUE(enrollment_id, position));
CREATE TABLE IF NOT EXISTS payments(
  id INTEGER PRIMARY KEY, enrollment_id INTEGER REFERENCES enrollments(id) ON DELETE SET NULL,
  student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, amount INTEGER NOT NULL,
  method TEXT NOT NULL CHECK(method IN ('cash','wallet','bank')),
  status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','approved','rejected')),
  reference TEXT DEFAULT '', proof_file TEXT DEFAULT '', note TEXT DEFAULT '', paid_at TEXT NOT NULL,
  reviewed_by INTEGER REFERENCES users(id), created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS attendance(
  session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  status TEXT NOT NULL CHECK(status IN ('present','absent','late','excused')),
  marked_by INTEGER REFERENCES users(id), marked_at TEXT NOT NULL DEFAULT (datetime('now')),
  PRIMARY KEY(session_id, student_id));
CREATE TABLE IF NOT EXISTS materials(
  id INTEGER PRIMARY KEY, group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
  session_number INTEGER, title TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'pdf', url TEXT DEFAULT '',
  filename TEXT DEFAULT '', uploaded_by INTEGER REFERENCES users(id), created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS private_sessions(
  id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  teacher_id INTEGER NOT NULL REFERENCES users(id), mode TEXT NOT NULL DEFAULT 'offline', location TEXT DEFAULT '',
  date TEXT NOT NULL, start_time TEXT NOT NULL, end_time TEXT NOT NULL, price INTEGER NOT NULL DEFAULT 0,
  paid INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'scheduled', note TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS placement_passages(
  id INTEGER PRIMARY KEY, section TEXT NOT NULL CHECK(section IN ('reading','listening')), step INTEGER NOT NULL,
  title TEXT NOT NULL, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS placement_questions(
  id INTEGER PRIMARY KEY, section TEXT NOT NULL CHECK(section IN ('grammar','vocab','reading','listening')),
  step INTEGER NOT NULL, passage_id INTEGER REFERENCES placement_passages(id) ON DELETE CASCADE,
  text TEXT NOT NULL, options TEXT NOT NULL, answer INTEGER NOT NULL, active INTEGER NOT NULL DEFAULT 1,
  audio TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS placement_attempts(
  id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, answers TEXT NOT NULL,
  essay TEXT DEFAULT '', correct INTEGER NOT NULL, total INTEGER NOT NULL, per_step TEXT NOT NULL DEFAULT '{}',
  suggested_level INTEGER NOT NULL, essay_note TEXT DEFAULT '', created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS exams(
  id INTEGER PRIMARY KEY, level_id INTEGER NOT NULL UNIQUE REFERENCES levels(id) ON DELETE CASCADE,
  title TEXT NOT NULL DEFAULT '', instructions TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS exam_questions(
  id INTEGER PRIMARY KEY, exam_id INTEGER NOT NULL REFERENCES exams(id) ON DELETE CASCADE, position INTEGER NOT NULL DEFAULT 0,
  kind TEXT NOT NULL CHECK(kind IN ('mcq','text')), text TEXT NOT NULL, options TEXT NOT NULL DEFAULT '[]',
  answer INTEGER NOT NULL DEFAULT 0, points INTEGER NOT NULL DEFAULT 1, audio TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS exam_attempts(
  id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, answers TEXT NOT NULL DEFAULT '{}',
  score INTEGER NOT NULL DEFAULT 0, max_score INTEGER NOT NULL DEFAULT 0, needs_review INTEGER NOT NULL DEFAULT 0,
  manual_score INTEGER, submitted_at TEXT NOT NULL DEFAULT (datetime('now')), UNIQUE(session_id, student_id));
CREATE TABLE IF NOT EXISTS oral_exams(
  session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, score INTEGER, note TEXT DEFAULT '',
  when_text TEXT DEFAULT '', PRIMARY KEY(session_id, student_id));
CREATE TABLE IF NOT EXISTS followups(
  id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  kind TEXT NOT NULL CHECK(kind IN ('absence','late','cancelled','unpaid','renewal','placement','trial','manual')),
  status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','contacted','resolved')),
  note TEXT DEFAULT '', last_contact_at TEXT, next_action_at TEXT, created_by INTEGER REFERENCES users(id),
  assigned_to INTEGER REFERENCES users(id), reminded_at TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')), resolved_at TEXT);
CREATE TABLE IF NOT EXISTS followup_log(
  id INTEGER PRIMARY KEY, followup_id INTEGER NOT NULL REFERENCES followups(id) ON DELETE CASCADE,
  channel TEXT NOT NULL DEFAULT 'whatsapp', note TEXT NOT NULL, user_id INTEGER REFERENCES users(id),
  at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS messages(
  id INTEGER PRIMARY KEY, student_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
  channel TEXT NOT NULL DEFAULT 'inapp', kind TEXT NOT NULL, body TEXT NOT NULL, link TEXT DEFAULT '', dedupe TEXT,
  status TEXT NOT NULL DEFAULT 'unread', error TEXT DEFAULT '', created_at TEXT NOT NULL DEFAULT (datetime('now')),
  read_at TEXT, wa_status TEXT DEFAULT '');
CREATE UNIQUE INDEX IF NOT EXISTS msg_dedupe ON messages(student_id, dedupe) WHERE dedupe IS NOT NULL;
CREATE TABLE IF NOT EXISTS free_lectures(
  id INTEGER PRIMARY KEY, title TEXT NOT NULL, url TEXT NOT NULL, position INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS q_imports(
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL DEFAULT 'quiz', level_id INTEGER DEFAULT 0, quiz_no INTEGER DEFAULT 0,
  filename TEXT NOT NULL DEFAULT '', stored TEXT NOT NULL DEFAULT '', size INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'pending', note TEXT DEFAULT '', created_by INTEGER,
  created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS q_import_rows(
  id INTEGER PRIMARY KEY, import_id INTEGER NOT NULL REFERENCES q_imports(id) ON DELETE CASCADE,
  position INTEGER NOT NULL DEFAULT 0, kind TEXT NOT NULL DEFAULT 'mcq', text TEXT NOT NULL DEFAULT '',
  options TEXT NOT NULL DEFAULT '[]', answer INTEGER NOT NULL DEFAULT 0, points INTEGER NOT NULL DEFAULT 1,
  flag TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS feedback_files(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, filename TEXT NOT NULL, mime TEXT DEFAULT '',
  size INTEGER NOT NULL DEFAULT 0, uploaded_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS trial_sessions(
  id INTEGER PRIMARY KEY, teacher_id INTEGER REFERENCES users(id), mode TEXT NOT NULL DEFAULT 'online',
  location TEXT DEFAULT '', online_link TEXT DEFAULT '', date TEXT NOT NULL, start_time TEXT NOT NULL,
  end_time TEXT NOT NULL, capacity INTEGER NOT NULL DEFAULT 6, status TEXT NOT NULL DEFAULT 'scheduled',
  note TEXT DEFAULT '', created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS trial_requests(
  id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  level TEXT DEFAULT '', when_text TEXT DEFAULT '', slots TEXT NOT NULL DEFAULT '[]', note TEXT DEFAULT '',
  status TEXT NOT NULL DEFAULT 'requested' CHECK(status IN ('requested','scheduled','done','cancelled')),
  session_id INTEGER REFERENCES trial_sessions(id) ON DELETE SET NULL,
  created_at TEXT NOT NULL DEFAULT (datetime('now')), decided_at TEXT);
CREATE TABLE IF NOT EXISTS one_to_ones(
  id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE, teacher_id INTEGER REFERENCES users(id),
  slot INTEGER NOT NULL, lecture_number INTEGER NOT NULL, date TEXT NOT NULL, start_time TEXT DEFAULT '',
  status TEXT NOT NULL DEFAULT 'scheduled' CHECK(status IN ('scheduled','done','missed')),
  note TEXT DEFAULT '', created_at TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE(student_id, group_id, slot));
CREATE TABLE IF NOT EXISTS consents(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  version TEXT NOT NULL, accepted_at TEXT NOT NULL DEFAULT (datetime('now')),
  ip TEXT DEFAULT '', ua TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS student_notes(
  id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  author_id INTEGER REFERENCES users(id), audience TEXT NOT NULL DEFAULT 'all' CHECK(audience IN ('all','admin')),
  audience_roles TEXT NOT NULL DEFAULT '',
  kind TEXT NOT NULL DEFAULT 'evaluation', body TEXT NOT NULL DEFAULT '', video TEXT DEFAULT '',
  created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS intro_requests(
  id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, slots TEXT NOT NULL DEFAULT '[]',
  status TEXT NOT NULL DEFAULT 'requested' CHECK(status IN ('requested','assigned','scheduled','done')),
  chosen TEXT DEFAULT '', instructor_id INTEGER REFERENCES users(id), join_url TEXT DEFAULT '', feedback TEXT DEFAULT '',
  fee INTEGER NOT NULL DEFAULT 0, fee_method TEXT NOT NULL DEFAULT '', fee_at TEXT, fee_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT (datetime('now')), done_at TEXT);
CREATE TABLE IF NOT EXISTS session_material(
  session_id INTEGER PRIMARY KEY REFERENCES sessions(id) ON DELETE CASCADE, recording_url TEXT DEFAULT '', material_url TEXT DEFAULT '',
  task_released INTEGER NOT NULL DEFAULT 0, released_at TEXT);
CREATE TABLE IF NOT EXISTS quiz_questions(
  id INTEGER PRIMARY KEY, level_id INTEGER NOT NULL REFERENCES levels(id) ON DELETE CASCADE, session_number INTEGER NOT NULL,
  position INTEGER NOT NULL DEFAULT 0, kind TEXT NOT NULL CHECK(kind IN ('mcq','listening','writing','speaking')),
  text TEXT NOT NULL, options TEXT NOT NULL DEFAULT '[]', answer INTEGER NOT NULL DEFAULT 0, points INTEGER NOT NULL DEFAULT 1,
  audio TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS quiz_answers(
  id INTEGER PRIMARY KEY, question_id INTEGER NOT NULL REFERENCES quiz_questions(id) ON DELETE CASCADE,
  student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  choice INTEGER, text TEXT DEFAULT '', audio TEXT DEFAULT '', points REAL, graded INTEGER NOT NULL DEFAULT 0,
  submitted_at TEXT NOT NULL DEFAULT (datetime('now')), UNIQUE(question_id, student_id, session_id));
CREATE TABLE IF NOT EXISTS score_sheets(
  student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
  commitment REAL, interaction REAL, home_tracker REAL, presentation REAL, certified_at TEXT, PRIMARY KEY(student_id, group_id));
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS login_attempts(id INTEGER PRIMARY KEY, email TEXT, ip TEXT, at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, user_id INTEGER, action TEXT NOT NULL, detail TEXT DEFAULT '',
  at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS material_alerts(
  id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  teacher_id INTEGER REFERENCES users(id), group_id INTEGER REFERENCES groups(id) ON DELETE CASCADE,
  step INTEGER NOT NULL, hours REAL DEFAULT 0, kind TEXT NOT NULL DEFAULT 'material',
  created_at TEXT NOT NULL DEFAULT (datetime('now')), UNIQUE(session_id, step, kind));
CREATE TABLE IF NOT EXISTS expenses(
  id INTEGER PRIMARY KEY, date TEXT NOT NULL, category TEXT NOT NULL DEFAULT '', description TEXT NOT NULL DEFAULT '',
  amount INTEGER NOT NULL, method TEXT NOT NULL DEFAULT 'cash', receipt_no TEXT DEFAULT '', vendor TEXT DEFAULT '',
  note TEXT DEFAULT '', recorded_by INTEGER REFERENCES users(id), created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS session_cancellations(
  id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
  scope TEXT NOT NULL DEFAULT 'group' CHECK(scope IN ('group','student')),
  student_id INTEGER REFERENCES users(id) ON DELETE CASCADE, reason TEXT DEFAULT '',
  from_date TEXT, to_date TEXT, by_user INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT (datetime('now')), undone INTEGER NOT NULL DEFAULT 0, undo_at TEXT);
CREATE TABLE IF NOT EXISTS makeups(
  id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
  session_id INTEGER REFERENCES sessions(id) ON DELETE SET NULL, lecture_number INTEGER NOT NULL,
  date TEXT NOT NULL, start_time TEXT DEFAULT '', end_time TEXT DEFAULT '', note TEXT DEFAULT '',
  status TEXT NOT NULL DEFAULT 'scheduled' CHECK(status IN ('scheduled','done','missed')),
  created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS instructor_ratings(
  id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  teacher_id INTEGER NOT NULL REFERENCES users(id), group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
  stars INTEGER NOT NULL, comment TEXT DEFAULT '', created_at TEXT NOT NULL DEFAULT (datetime('now')), updated_at TEXT,
  UNIQUE(student_id, group_id));
"""



def connect(path):
    db = sqlite3.connect(path, timeout=15)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA journal_mode=WAL")
    return db


def get_db():
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_schema(db):
    """Create the schema. The old unversioned demo database (fake data only) is dropped once. Future versions must migrate, never drop."""
    ver = db.execute("PRAGMA user_version").fetchone()[0]
    tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    if ver == 0 and tables:  # only the pre-release demo database has no version number
        db.execute("PRAGMA foreign_keys=OFF")
        for t in tables:
            db.execute('DROP TABLE IF EXISTS "%s"' % t)
        db.commit()
    db.executescript(SCHEMA)
    if ver < 6:
        _migrate_6(db)
    if ver < 7:
        _migrate_7(db)
    if ver < 8:
        _migrate_8(db)
    if ver < 9:
        _migrate_9(db)
    if ver < 10:
        _migrate_10(db)
    if ver < 11:
        _migrate_11(db)
    if ver < 12:
        _migrate_12(db)
    if ver < 13:
        _migrate_13(db)
    if ver < 14:
        _migrate_14(db)
    if ver < 15:
        _migrate_15(db)
    if ver < 16:
        _migrate_16(db)
    if ver < 17:
        _migrate_17(db)
    if ver < 18:
        _migrate_18(db)
    if ver < 19:
        _migrate_19(db)
    if ver < 20:
        _migrate_20(db)
    if ver < 21:
        _migrate_21(db)
    if ver < 22:
        _migrate_22(db)
    if ver < 23:
        _migrate_23(db)
    if ver < 24:
        _migrate_24(db)
    if ver < 25:
        _migrate_25(db)
    if ver < 26:
        _migrate_26(db)
    if ver < 27:
        _migrate_27(db)
    if ver < 29:
        _migrate_29(db)
    if ver < 30:
        _migrate_30(db)
    if ver < 33:
        _migrate_33(db)
    if ver < 34:
        _migrate_34(db)
    if ver < 35:
        _migrate_35(db)
    if ver < 36:
        _migrate_36(db)
    if ver < 37:
        _migrate_37(db)
    if ver < 38:
        _migrate_38(db)
    if ver < 39:
        _migrate_39(db)
    if ver < 40:
        _migrate_40(db)
    if ver < 41:
        _migrate_41(db)
    if ver < 42:
        _migrate_42(db)
    if ver < 43:
        _migrate_43(db)
    if ver < 44:
        _migrate_44(db)
    if ver < 45:
        _migrate_45(db)
    if ver < 46:
        _migrate_46(db)
    if ver < 47:
        _migrate_47(db)
    if ver < 48:
        _migrate_48(db)
    if ver < 49:
        _migrate_49(db)
    if ver < 50:
        _migrate_50(db)
    if ver < 51:
        _migrate_51(db)
    if ver < 52:
        _migrate_52(db)
    if ver < 53:
        _migrate_53(db)
    if ver < 54:
        _migrate_54(db)
    if ver < 68:
        _migrate_68(db)
    if ver < 70:
        _migrate_70(db)
    if ver < 71:
        _migrate_71(db)
    if ver < 72:
        _migrate_72(db)
    if ver < 73:
        _migrate_73(db)
    if ver < 74:
        _migrate_74(db)
    if ver < 75:
        _migrate_75(db)
    if ver < 76:
        _migrate_76(db)
    if ver < 77:
        _migrate_77(db)
    if ver < 78:
        _migrate_78(db)
    if ver < 79:
        _migrate_79(db)
    if ver < 80:
        _migrate_80(db)
    if ver < 95:
        _migrate_95(db)
    if ver < 94:
        _migrate_94(db)
    if ver < 93:
        _migrate_93(db)
    if ver < 92:
        _migrate_92(db)
    if ver < 91:
        _migrate_91(db)
    if ver < 90:
        _migrate_90(db)
    if ver < 89:
        _migrate_89(db)
    if ver < 88:
        _migrate_88(db)
    if ver < 87:
        _migrate_87(db)
    if ver < 86:
        _migrate_86(db)
    if ver < 85:
        _migrate_85(db)
    if ver < 84:
        _migrate_84(db)
    if ver < 83:
        _migrate_83(db)
    if ver < 82:
        _migrate_82(db)
    if ver < 81:
        _migrate_81(db)
    if ver < 69:
        _migrate_69(db)
    if ver < 67:
        _migrate_67(db)
    if ver < 66:
        _migrate_66(db)
    if ver < 65:
        _migrate_65(db)
    if ver < 64:
        _migrate_64(db)
    if ver < 63:
        _migrate_63(db)
    if ver < 62:
        _migrate_62(db)
    if ver < 61:
        _migrate_61(db)
    if ver < 60:
        _migrate_60(db)
    if ver < 59:
        _migrate_59(db)
    if ver < 58:
        _migrate_58(db)
    if ver < 57:
        _migrate_57(db)
    if ver < 56:
        _migrate_56(db)
    if ver < 55:
        _migrate_55(db)
    _create_indexes(db)
    db.execute("PRAGMA user_version=%d" % SCHEMA_VERSION)
    db.commit()


INDEXES = """
CREATE INDEX IF NOT EXISTS ix_pay_enr ON payments(enrollment_id, status);
CREATE INDEX IF NOT EXISTS ix_pay_student ON payments(student_id);
CREATE INDEX IF NOT EXISTS ix_enr_group ON enrollments(group_id, status);
CREATE INDEX IF NOT EXISTS ix_enr_student ON enrollments(student_id);
CREATE INDEX IF NOT EXISTS ix_sess_group_status ON sessions(group_id, status);
CREATE INDEX IF NOT EXISTS ix_sess_date ON sessions(date);
CREATE INDEX IF NOT EXISTS ix_att_session ON attendance(session_id);
CREATE INDEX IF NOT EXISTS ix_att_marked ON attendance(marked_by);
CREATE INDEX IF NOT EXISTS ix_refund_enr ON refunds(enrollment_id);
CREATE INDEX IF NOT EXISTS ix_msg_student ON messages(student_id, read_at);
CREATE INDEX IF NOT EXISTS ix_audit_user_at ON audit(user_id, at);
CREATE INDEX IF NOT EXISTS ix_audit_at ON audit(at);
"""


def _migrate_39(db):
    """A follow-up gets an owner and a due reminder, and the notes the system writes stop drifting: any older
    Arabic wording of a system note is folded back onto the one canonical text the screen translates."""
    cols = [r[1] for r in db.execute("PRAGMA table_info(followups)")]
    if "assigned_to" not in cols:
        db.execute("ALTER TABLE followups ADD COLUMN assigned_to INTEGER")
    if "reminded_at" not in cols:
        db.execute("ALTER TABLE followups ADD COLUMN reminded_at TEXT")
    for bad, good in (("دفع المستوى ليس مش كامل", "Level payment is not complete."),
                      ("دفع المستوى مش كامل.", "Level payment is not complete."),
                      ("الدفع مش كامل.", "Level payment is not complete."),
                      ("2 غياب في المستوى الحالي.", "2 absences in the current level.")):
        db.execute("UPDATE followups SET note=? WHERE trim(note)=?", (good, bad))


def _migrate_40(db):
    """The one-to-one meeting can be paid: the amount the student handed over, how, and who recorded it. A free
    meeting keeps 0 and shows no money field anywhere."""
    cols = [r[1] for r in db.execute("PRAGMA table_info(intro_requests)")]
    for col, ddl in (("fee", "INTEGER NOT NULL DEFAULT 0"), ("fee_method", "TEXT NOT NULL DEFAULT ''"),
                     ("fee_at", "TEXT"), ("fee_by", "INTEGER")):
        if col not in cols:
            db.execute("ALTER TABLE intro_requests ADD COLUMN %s %s" % (col, ddl))


def _migrate_41(db):
    """The money moves in three ways and no more: cash, wallet, or a bank account. InstaPay was a fourth name for a
    bank transfer, so every row that says instapay becomes bank and the payments CHECK is rebuilt around the three.
    No amount, date or student changes; only the name of the method."""
    sql = db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='payments'").fetchone()[0]
    if "instapay" in sql:
        db.commit()
        db.execute("PRAGMA foreign_keys=OFF")
        new = sql.replace('CREATE TABLE "payments"', "CREATE TABLE payments_new", 1)
        if new == sql:
            new = sql.replace("CREATE TABLE payments", "CREATE TABLE payments_new", 1)
        new = new.replace("CHECK(method IN ('cash','instapay','wallet'))", "CHECK(method IN ('cash','wallet','bank'))")
        db.executescript(new + ";")
        names = [r[1] for r in db.execute("PRAGMA table_info(payments)")]
        cols_now = ", ".join('"%s"' % c for c in names)
        pick = []
        for c in names:
            if c == "method":
                pick.append("CASE WHEN method='instapay' THEN 'bank' ELSE method END")
            else:
                pick.append('"%s"' % c)
        db.execute("INSERT INTO payments_new (%s) SELECT %s FROM payments" % (cols_now, ", ".join(pick)))
        db.execute("DROP TABLE payments")
        db.execute("ALTER TABLE payments_new RENAME TO payments")
        db.commit()
        db.execute("PRAGMA foreign_keys=ON")
    for table in ("expenses", "refunds", "transfers"):
        cols = [r[1] for r in db.execute("PRAGMA table_info(%s)" % table)]
        for col in ("method", "from_acct", "to_acct"):
            if col in cols:
                db.execute("UPDATE %s SET %s='bank' WHERE %s='instapay'" % (table, col, col))


def _migrate_42(db):
    """A notification can carry a picture or a video: the file sits beside the message so the student sees it in
    the bell without leaving the platform."""
    cols = [r[1] for r in db.execute("PRAGMA table_info(messages)")]
    for col, ddl in (("attachment", "TEXT DEFAULT ''"), ("attachment_name", "TEXT DEFAULT ''"),
                     ("attachment_mime", "TEXT DEFAULT ''"), ("attachment_size", "INTEGER DEFAULT 0")):
        if col not in cols:
            db.execute("ALTER TABLE messages ADD COLUMN %s %s" % (col, ddl))


def _migrate_43(db):
    """Notifications written before their Arabic text existed: an English body on an Arabic account is replaced
    by the Arabic the reader should have had. Only the known system sentences are touched, never a message a
    person typed."""
    fixes = (
        ("asked for a one-to-one meeting. Choose a slot and an instructor.", "طلب اجتماع فردي. اختار ميعاد ومدرس."),
        ("Your free trial lecture was cancelled. We will offer you another time.", "محاضرتك التجريبية المجانية اتلغت. هنعرضلك ميعاد تاني."),
        ("New one-to-one meeting:", "اجتماع فردي جديد:"),
        ("Open Intro meetings to send the Zoom link.", "افتح اجتماعات التعريف وابعت لينك الزوم."),
    )
    import re as _re
    arabic = _re.compile(r"[\u0600-\u06FF]")
    latin = _re.compile(r"[A-Za-z]")
    for row in db.execute("SELECT id, body FROM messages").fetchall():
        body = row[1] or ""
        if not latin.search(body) or arabic.search(body):
            continue
        new = body
        for en, ar in fixes:
            new = new.replace(en, ar)
        if new != body and arabic.search(new):      # a person's name may stay as it is; the sentence does not
            db.execute("UPDATE messages SET body=? WHERE id=?", (new, row[0]))


def _migrate_44(db):
    """The trial session that was made only to test the notifications is removed: the session, the request it held
    and the three messages it produced. It is recognised by its own note, so nothing else can match."""
    row = db.execute("SELECT id, note FROM trial_sessions WHERE id=1").fetchone()
    if not row or "trial test" not in (row[1] or ""):
        return
    sids = [r[0] for r in db.execute("SELECT student_id FROM trial_requests WHERE session_id=1").fetchall()]
    people = [r[0] for r in db.execute("SELECT student_id FROM messages WHERE id IN (636, 637)").fetchall()]
    db.execute("DELETE FROM trial_requests WHERE session_id=1")
    db.execute("DELETE FROM trial_sessions WHERE id=1")
    for mid in (636, 637):
        m = db.execute("SELECT kind, body FROM messages WHERE id=?", (mid,)).fetchone()
        if m and m[0] in ("trial_set", "trial_session") and "2026-12-13" in (m[1] or ""):
            db.execute("DELETE FROM messages WHERE id=?", (mid,))
    # the cancellation notice that went with it, to the same people, is part of the same test
    for pid in people:
        db.execute("""DELETE FROM messages WHERE kind='trial_back' AND student_id=?
                      AND body LIKE '%اتلغت%'""", (pid,))


def _create_indexes(db):
    """Indexes for the columns the screens filter and join on. Created after the migrations, because some of the
    tables they cover are added by a migration rather than by the base schema."""
    db.executescript(INDEXES)


def _migrate_33(db):
    """Schema 33: a message records where it went - the platform, WhatsApp, or both."""
    cols = [r[1] for r in db.execute("PRAGMA table_info(messages)")]
    if "via" not in cols:
        db.execute("ALTER TABLE messages ADD COLUMN via TEXT NOT NULL DEFAULT 'platform'")
        db.commit()



def _migrate_36(db):
    """Schema 36: a placement question can carry its own listening audio, the way a home-tracker question does.
    The column starts empty, so every question written so far reads exactly as before."""
    cols = [r[1] for r in db.execute("PRAGMA table_info(placement_questions)")]
    if "audio" not in cols:
        db.execute("ALTER TABLE placement_questions ADD COLUMN audio TEXT NOT NULL DEFAULT ''")
    db.commit()


def _migrate_35(db):
    """Schema 35: a final-exam question can carry its listening audio, the way a quiz question does. The column
    starts empty: every exam question written so far keeps no audio and reads exactly as before."""
    cols = [r[1] for r in db.execute("PRAGMA table_info(exam_questions)")]
    if "audio" not in cols:
        db.execute("ALTER TABLE exam_questions ADD COLUMN audio TEXT NOT NULL DEFAULT ''")
    db.commit()


def _migrate_34(db):
    """A question read out of a file can carry a note: what could not be read cleanly."""
    cols = [r[1] for r in db.execute("PRAGMA table_info(q_import_rows)")]
    if "flag" not in cols:
        db.execute("ALTER TABLE q_import_rows ADD COLUMN flag TEXT NOT NULL DEFAULT ''")

def _migrate_30(db):
    """Schema 30: an intro meeting can be marked free for a student instead of paid."""
    cols = [r[1] for r in db.execute("PRAGMA table_info(intro_requests)")]
    if "free" not in cols:
        db.execute("ALTER TABLE intro_requests ADD COLUMN free INTEGER NOT NULL DEFAULT 0")
        db.commit()


def _migrate_29(db):
    """Schema 29: a session can be put on hold, then either deferred to the next slot or compensated once."""
    cols = [r[1] for r in db.execute("PRAGMA table_info(sessions)")]
    if "on_hold" not in cols:
        db.execute("ALTER TABLE sessions ADD COLUMN on_hold INTEGER NOT NULL DEFAULT 0")
        db.commit()


def _migrate_27(db):
    """Schema 27: a compensatory lecture records the branch it is held at when it is offline."""
    cols = [r[1] for r in db.execute("PRAGMA table_info(private_sessions)")]
    if "location" not in cols:
        db.execute("ALTER TABLE private_sessions ADD COLUMN location TEXT DEFAULT ''")
        db.commit()


def _migrate_26(db):
    """Schema 26: a note written on a student inside a group page. It belongs to the pair (student, group): it is not
    the student-page record note and not the instructor's note on the student, and the three never appear in each
    other's place. The author's role is stored with the note so the office's notes can be told from anyone else's
    without looking the author up again."""
    db.executescript("""
CREATE TABLE IF NOT EXISTS group_notes(
  id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
  author_id INTEGER REFERENCES users(id), author_role TEXT NOT NULL DEFAULT '',
  body TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE INDEX IF NOT EXISTS ix_gnote_pair ON group_notes(group_id, student_id);
""")
    db.commit()


def _migrate_25(db):
    """Schema 25: a booking can repeat a level the student already covered. A student books three levels from
    Starter, then comes back for A1 Low: the second booking covers a level he has already done, and that repeated
    level is the one he is on now. The booking records which levels in its run were already covered, so the student
    page can show the repeat without recomputing the history every time. Existing bookings are untouched: the column
    starts empty, and empty means no repeat."""
    cols = [r[1] for r in db.execute("PRAGMA table_info(bookings)")]
    if "repeat_levels" not in cols:
        db.execute("ALTER TABLE bookings ADD COLUMN repeat_levels TEXT NOT NULL DEFAULT ''")
    db.commit()


def _migrate_24(db):
    """Schema 24: a booking records the run of levels it covers. A student can book three levels from Starter, and
    the three are not one level: they are Starter, A1 Low and A1 Intermediate in order. Keeping that run on the
    booking is what later tells the office that a newly booked level was already covered before. Existing bookings
    are untouched: the column starts empty and the screens read it only when it is set."""
    cols = [r[1] for r in db.execute("PRAGMA table_info(bookings)")]
    if "level_sequence" not in cols:
        db.execute("ALTER TABLE bookings ADD COLUMN level_sequence TEXT NOT NULL DEFAULT ''")
    db.commit()


def _migrate_23(db):
    """Schema 23: who may read a note is a set of roles, not one of two choices. The record used to offer
    "instructors and the student" or "admins and management only"; the office needs to hand a note to the student, the
    instructor, the admin, the supervisor or operations separately, and only the owner sets it. The set lives in
    audience_roles as a comma separated list of those roles. An empty value keeps the old meaning, so every note
    written before today reads exactly as it did: the ones marked for admins and management stay there, the rest stay
    open to everyone. No student data is touched."""
    cols = [r[1] for r in db.execute("PRAGMA table_info(student_notes)")]
    if "audience_roles" not in cols:
        db.execute("ALTER TABLE student_notes ADD COLUMN audience_roles TEXT NOT NULL DEFAULT ''")
    db.commit()


def _migrate_22(db):
    """Schema 22: a booking becomes a row of its own, and an offer carries the level it starts at. Until now the
    booking only overwrote "the latest enrollment": a student with none lost the offer silently, and the price agreed
    on the day was never written anywhere, so a later change to the offer rewrote what he had been promised. The
    bookings table keeps the offer, the amount at the moment of booking, how many levels, the level, the customer
    service agent and the date, and the enrollment (created when the student has none, in "pending payment") carries
    the same price so the money block reads from it. Existing students are untouched: the table starts empty and
    offers only gain a nullable column."""
    ocols = [r[1] for r in db.execute("PRAGMA table_info(offers)")]
    if "level_number" not in ocols:
        db.execute("ALTER TABLE offers ADD COLUMN level_number INTEGER")
    db.execute("""CREATE TABLE IF NOT EXISTS bookings(
      id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      enrollment_id INTEGER REFERENCES enrollments(id) ON DELETE SET NULL,
      offer_id INTEGER REFERENCES offers(id), offer_label TEXT NOT NULL DEFAULT '',
      amount INTEGER NOT NULL DEFAULT 0, levels INTEGER NOT NULL DEFAULT 1,
      level_id INTEGER REFERENCES levels(id), cs_agent INTEGER REFERENCES users(id),
      booked_at TEXT NOT NULL DEFAULT '', level_sequence TEXT NOT NULL DEFAULT '',
      repeat_levels TEXT NOT NULL DEFAULT '',
      created_by INTEGER REFERENCES users(id),
      created_at TEXT NOT NULL DEFAULT (datetime('now')))""")
    db.commit()


def _migrate_21(db):
    """Schema 21: the status the academy actually uses (booking, visitor, refund, invite, a free session) in place of
    active/paused/left, plus what the record needs to show about the booking: how he heard about us, the customer
    service agent who took the booking, the contract he signed, and the offer he was sold. Every student who was on an
    old value moves to a booking and keeps his old word in status_prev, so nothing is lost and the office can move him
    to another of the five from the students list."""
    cols = [r[1] for r in db.execute("PRAGMA table_info(students)")]
    for col, ddl in (("status_prev", "TEXT DEFAULT ''"), ("hear_about", "TEXT DEFAULT ''"), ("cs_agent", "INTEGER"),
                     ("booked_at", "TEXT DEFAULT ''"), ("contract_signed", "INTEGER NOT NULL DEFAULT 0"),
                     ("contract_at", "TEXT DEFAULT ''"), ("contract_by", "INTEGER")):
        if col not in cols:
            db.execute("ALTER TABLE students ADD COLUMN %s %s" % (col, ddl))
    # the status column carries a CHECK on the old three words, and SQLite cannot alter a CHECK: rebuild the table
    sql = db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='students'").fetchone()[0]
    if "'booking'" not in sql:
        db.commit()
        db.execute("PRAGMA foreign_keys=OFF")
        # the stored text may quote the name ("students"), as the live database does
        new = sql.replace('CREATE TABLE "students"', "CREATE TABLE students_new", 1)
        if new == sql:
            new = sql.replace("CREATE TABLE students", "CREATE TABLE students_new", 1)
        new = re.sub(r"CHECK\s*\(status IN\s*\([^)]*\)\)",
                     "CHECK(status IN ('booking','visitor','refund','invite','free_session'))", new, count=1)
        new = new.replace("DEFAULT 'active'", "DEFAULT 'booking'")
        db.executescript(new + ";")
        names = [r[1] for r in db.execute("PRAGMA table_info(students)")]
        cols_now = ", ".join('"%s"' % c for c in names)
        # an old word becomes a booking and is kept beside him in status_prev, so nothing is lost and the office can
        # move him to another of the five from the students list
        pick = []
        for c in names:
            if c == "status":
                pick.append("CASE WHEN status IN ('active','paused','left') THEN 'booking' ELSE status END")
            elif c == "status_prev":
                pick.append("CASE WHEN status IN ('active','paused','left') THEN status ELSE COALESCE(status_prev,'') END")
            else:
                pick.append('"%s"' % c)
        db.execute("INSERT INTO students_new (%s) SELECT %s FROM students" % (cols_now, ", ".join(pick)))
        db.execute("DROP TABLE students")
        db.execute("ALTER TABLE students_new RENAME TO students")
        db.commit()
        db.execute("PRAGMA foreign_keys=ON")

    ecols = [r[1] for r in db.execute("PRAGMA table_info(enrollments)")]
    if "offer_id" not in ecols:
        db.execute("ALTER TABLE enrollments ADD COLUMN offer_id INTEGER REFERENCES offers(id)")
    db.commit()


def _migrate_20(db):
    """Schema 20: the student stage, the five labels the academy already uses (waiting, deferred, Re-level, Visitor,
    Last Level). An empty value means nobody recorded one, and the screen says so instead of guessing."""
    cols = [r[1] for r in db.execute("PRAGMA table_info(students)")]
    for col, ddl in (("stage_tag", "TEXT DEFAULT ''"), ("stage_tag_level", "TEXT DEFAULT ''"),
                     ("stage_tag_note", "TEXT DEFAULT ''"), ("stage_tag_at", "TEXT DEFAULT ''"),
                     ("stage_tag_by", "INTEGER")):
        if col not in cols:
            db.execute("ALTER TABLE students ADD COLUMN %s %s" % (col, ddl))
    db.commit()


def _migrate_19(db):
    """Schema 19: a discount carries its reason and the person who approved it, so a scholarship is never a number
    nobody can explain."""
    cols = [r[1] for r in db.execute("PRAGMA table_info(enrollments)")]
    for col, ddl in (("discount_reason", "TEXT DEFAULT ''"), ("discount_approved_by", "INTEGER"),
                     ("discount_approved_at", "TEXT DEFAULT ''")):
        if col not in cols:
            db.execute("ALTER TABLE enrollments ADD COLUMN %s %s" % (col, ddl))
    db.commit()


def _migrate_18(db):
    """Schema 18: refunds (money back to the student, or kept as credit with the academy) and the credit balance."""
    db.execute("""CREATE TABLE IF NOT EXISTS refunds(
      id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      enrollment_id INTEGER REFERENCES enrollments(id) ON DELETE SET NULL, amount INTEGER NOT NULL,
      kind TEXT NOT NULL DEFAULT 'cash' CHECK(kind IN ('cash','credit')), method TEXT DEFAULT 'cash',
      reason TEXT DEFAULT '', by_user INTEGER REFERENCES users(id),
      date TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT (datetime('now')))""")
    db.execute("""CREATE TABLE IF NOT EXISTS student_credits(
      id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      amount INTEGER NOT NULL, remaining INTEGER NOT NULL, reason TEXT DEFAULT '',
      by_user INTEGER REFERENCES users(id), created_at TEXT NOT NULL DEFAULT (datetime('now')))""")
    db.commit()


def _migrate_17(db):
    """Schema 17: the placement test fee. It is a payment like any other, with a switch on it saying whether it is
    credited against the package when the student registers, and a credit line on the enrollment for when it is."""
    pcols = [r[1] for r in db.execute("PRAGMA table_info(payments)")]
    if "credit_package" not in pcols:
        db.execute("ALTER TABLE payments ADD COLUMN credit_package INTEGER NOT NULL DEFAULT 0")
    if "credit_applied" not in pcols:
        db.execute("ALTER TABLE payments ADD COLUMN credit_applied INTEGER NOT NULL DEFAULT 0")
    ecols = [r[1] for r in db.execute("PRAGMA table_info(enrollments)")]
    if "credit" not in ecols:
        db.execute("ALTER TABLE enrollments ADD COLUMN credit INTEGER NOT NULL DEFAULT 0")
    db.commit()


def _migrate_16(db):
    """Schema 16: the money split by where it actually sits - cash, bank/InstaPay, wallet, card - money moved between
    them, and the daily cash close the desk signs off at the end of the day."""
    db.execute("""CREATE TABLE IF NOT EXISTS transfers(
      id INTEGER PRIMARY KEY, date TEXT NOT NULL, from_acct TEXT NOT NULL, to_acct TEXT NOT NULL,
      amount INTEGER NOT NULL, note TEXT DEFAULT '', by_user INTEGER REFERENCES users(id),
      created_at TEXT NOT NULL DEFAULT (datetime('now')))""")
    db.execute("""CREATE TABLE IF NOT EXISTS cash_closes(
      id INTEGER PRIMARY KEY, date TEXT NOT NULL UNIQUE, expected INTEGER NOT NULL DEFAULT 0,
      counted INTEGER NOT NULL DEFAULT 0, note TEXT DEFAULT '', by_user INTEGER REFERENCES users(id),
      created_at TEXT NOT NULL DEFAULT (datetime('now')))""")
    db.commit()


def _migrate_15(db):
    """Schema 15: the price list with an effective date on every price (a change never rewrites what an existing
    student owes), the offers he can add and switch off, and who entered a score sheet."""
    db.execute("""CREATE TABLE IF NOT EXISTS prices(
      id INTEGER PRIMARY KEY, key TEXT NOT NULL, label TEXT DEFAULT '', amount INTEGER NOT NULL DEFAULT 0,
      effective_from TEXT NOT NULL, created_by INTEGER REFERENCES users(id),
      created_at TEXT NOT NULL DEFAULT (datetime('now')))""")
    db.execute("CREATE INDEX IF NOT EXISTS prices_key ON prices(key, effective_from)")
    db.execute("""CREATE TABLE IF NOT EXISTS offers(
      id INTEGER PRIMARY KEY, label TEXT NOT NULL, levels INTEGER NOT NULL DEFAULT 1, amount INTEGER NOT NULL DEFAULT 0,
      level_number INTEGER, effective_from TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, created_by INTEGER REFERENCES users(id),
      created_at TEXT NOT NULL DEFAULT (datetime('now')))""")
    db.execute("""CREATE TABLE IF NOT EXISTS bookings(
      id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      enrollment_id INTEGER REFERENCES enrollments(id) ON DELETE SET NULL,
      offer_id INTEGER REFERENCES offers(id), offer_label TEXT NOT NULL DEFAULT '',
      amount INTEGER NOT NULL DEFAULT 0, levels INTEGER NOT NULL DEFAULT 1,
      level_id INTEGER REFERENCES levels(id), cs_agent INTEGER REFERENCES users(id),
      booked_at TEXT NOT NULL DEFAULT '', created_by INTEGER REFERENCES users(id),
      created_at TEXT NOT NULL DEFAULT (datetime('now')))""")
    cols = [r[1] for r in db.execute("PRAGMA table_info(score_sheets)")]
    if "scored_by" not in cols:
        db.execute("ALTER TABLE score_sheets ADD COLUMN scored_by INTEGER")
    if not db.execute("SELECT 1 FROM prices").fetchone():
        today = db.execute("SELECT date('now')").fetchone()[0]
        for r in db.execute("SELECT number, name_en, price FROM levels").fetchall():
            db.execute("INSERT INTO prices(key,label,amount,effective_from) VALUES(?,?,?,?)",
                       ("level:%d" % r[0], r[1], r[2] or 0, today))
        for r in db.execute("SELECT levels, price FROM packages").fetchall():
            db.execute("INSERT INTO prices(key,label,amount,effective_from) VALUES(?,?,?,?)",
                       ("package:%d" % r[0], "%d levels" % r[0], r[1] or 0, today))
        for key, label in (("private", "Private session"), ("placement", "Placement test")):
            row = db.execute("SELECT value FROM settings WHERE key=?", ("price_" + key if key == "private" else "placement_price",)).fetchone()
            db.execute("INSERT INTO prices(key,label,amount,effective_from) VALUES(?,?,?,?)",
                       (key, label, int(row[0]) if row and str(row[0]).isdigit() else 0, today))
    db.commit()


def _migrate_14(db):
    """Schema 14: a stable colour per account, so every record can show who made it in their own colour."""
    cols = [r[1] for r in db.execute("PRAGMA table_info(users)")]
    if "color" not in cols:
        db.execute("ALTER TABLE users ADD COLUMN color TEXT NOT NULL DEFAULT ''")
    import zia.audit as A
    for r in db.execute("SELECT id FROM users WHERE color IS NULL OR color=''").fetchall():
        db.execute("UPDATE users SET color=? WHERE id=?", (A.pick(r[0]), r[0]))
    db.commit()


def _migrate_13(db):
    """Schema 13: leads, the sales journey (ليد -> تحديد المستوى -> Visitor -> waiting -> مسجل, or lost) and the
    follow-up date on each one. New tables only."""
    db.execute("""CREATE TABLE IF NOT EXISTS leads(
      id INTEGER PRIMARY KEY, name TEXT NOT NULL, phone TEXT DEFAULT '', source TEXT DEFAULT '',
      owner_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
      stage TEXT NOT NULL DEFAULT 'lead' CHECK(stage IN ('lead','placement','visitor','waiting','registered','lost')),
      next_action_at TEXT DEFAULT '', note TEXT DEFAULT '', lost_reason TEXT DEFAULT '',
      student_id INTEGER REFERENCES users(id) ON DELETE SET NULL, stage_at TEXT DEFAULT '',
      created_at TEXT NOT NULL DEFAULT (datetime('now')), updated_at TEXT)""")
    cols = [r[1] for r in db.execute("PRAGMA table_info(enrollments)")]
    if "created_by" not in cols:
        db.execute("ALTER TABLE enrollments ADD COLUMN created_by INTEGER")
    db.execute("""CREATE TABLE IF NOT EXISTS lead_events(
      id INTEGER PRIMARY KEY, lead_id INTEGER NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
      stage TEXT NOT NULL DEFAULT '', note TEXT DEFAULT '', by_user INTEGER REFERENCES users(id),
      at TEXT NOT NULL DEFAULT (datetime('now')))""")
    db.commit()


def _migrate_12(db):
    """Schema 12: the Operation Manager role - the admins, sales and the call center report to him - and who each
    account reports to. The users table is rebuilt only to widen the role check; every row is copied, nothing dropped."""
    row = db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='users'").fetchone()
    if row and "'ops'" not in (row[0] or ""):
        db.commit()
        db.execute("PRAGMA foreign_keys=OFF")
        try:
            db.executescript("""
BEGIN;
CREATE TABLE users_new(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE, phone TEXT DEFAULT '',
  role TEXT NOT NULL CHECK(role IN ('owner','admin','teacher','student','management','supervisor','accountant','ops')),
  password_hash TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, lang TEXT NOT NULL DEFAULT 'ar',
  must_change_password INTEGER DEFAULT 0, supervisor INTEGER NOT NULL DEFAULT 0,
  pay_type TEXT DEFAULT '', rate INTEGER NOT NULL DEFAULT 0, job TEXT DEFAULT '',
  start_date TEXT DEFAULT '', voda_cash TEXT DEFAULT '', instapay TEXT DEFAULT '',
  upto TEXT DEFAULT '', dob TEXT DEFAULT '', created_at TEXT NOT NULL DEFAULT (datetime('now')));
INSERT INTO users_new(id,name,email,phone,role,password_hash,active,lang,must_change_password,supervisor,pay_type,rate,job,start_date,voda_cash,instapay,upto,dob,created_at)
  SELECT id,name,email,phone,role,password_hash,active,lang,must_change_password,supervisor,
         COALESCE(pay_type,''),COALESCE(rate,0),COALESCE(job,''),COALESCE(start_date,''),COALESCE(voda_cash,''),
         COALESCE(instapay,''),COALESCE(upto,''),COALESCE(dob,''),created_at FROM users;
DROP TABLE users;
ALTER TABLE users_new RENAME TO users;
CREATE UNIQUE INDEX IF NOT EXISTS users_phone ON users(phone) WHERE phone!='';
COMMIT;
""")
        finally:
            db.execute("PRAGMA foreign_keys=ON")
        db.commit()
    cols = [r[1] for r in db.execute("PRAGMA table_info(users)")]
    if "manager_id" not in cols:
        db.execute("ALTER TABLE users ADD COLUMN manager_id INTEGER")
    db.commit()


def _migrate_11(db):
    """Schema 11: the team. How each staff member is paid, what they teach up to, how to send them money, and the
    supervisor's monthly evaluation. Columns and two new tables; nothing is dropped."""
    cols = [r[1] for r in db.execute("PRAGMA table_info(users)")]
    for col, ddl in (("pay_type", "TEXT DEFAULT ''"), ("rate", "INTEGER NOT NULL DEFAULT 0"), ("job", "TEXT DEFAULT ''"),
                     ("start_date", "TEXT DEFAULT ''"), ("voda_cash", "TEXT DEFAULT ''"), ("instapay", "TEXT DEFAULT ''"),
                     ("upto", "TEXT DEFAULT ''"), ("dob", "TEXT DEFAULT ''")):
        if col not in cols:
            db.execute("ALTER TABLE users ADD COLUMN %s %s" % (col, ddl))
    db.execute("""CREATE TABLE IF NOT EXISTS hr_evaluations(
      id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, month TEXT NOT NULL,
      score INTEGER NOT NULL DEFAULT 0, note TEXT DEFAULT '', by_user INTEGER REFERENCES users(id),
      created_at TEXT NOT NULL DEFAULT (datetime('now')), UNIQUE(user_id, month))""")
    db.execute("""CREATE TABLE IF NOT EXISTS payroll_posts(
      month TEXT NOT NULL, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      expense_id INTEGER, amount INTEGER NOT NULL DEFAULT 0, hours REAL DEFAULT 0, sessions INTEGER DEFAULT 0,
      created_at TEXT NOT NULL DEFAULT (datetime('now')), PRIMARY KEY(month, user_id))""")
    db.commit()


def _migrate_10(db):
    """Schema 10: the enrollment carries what was sold (a package of one, two or three levels at their prices), the
    installments plan and the balance. Every existing enrollment gets its level price and one installment, so the
    receivables report has a due date to measure lateness against."""
    cols = [r[1] for r in db.execute("PRAGMA table_info(enrollments)")]
    for col, ddl in (("package_levels", "INTEGER NOT NULL DEFAULT 1"), ("price", "INTEGER NOT NULL DEFAULT 0"),
                     ("discount", "INTEGER NOT NULL DEFAULT 0")):
        if col not in cols:
            db.execute("ALTER TABLE enrollments ADD COLUMN %s %s" % (col, ddl))
    db.execute("""CREATE TABLE IF NOT EXISTS installments(
      id INTEGER PRIMARY KEY, enrollment_id INTEGER NOT NULL REFERENCES enrollments(id) ON DELETE CASCADE,
      position INTEGER NOT NULL, due_date TEXT NOT NULL, amount INTEGER NOT NULL, note TEXT DEFAULT '',
      created_at TEXT NOT NULL DEFAULT (datetime('now')), UNIQUE(enrollment_id, position))""")
    db.execute("""CREATE TABLE IF NOT EXISTS packages(levels INTEGER PRIMARY KEY, price INTEGER NOT NULL DEFAULT 0)""")
    if not db.execute("SELECT 1 FROM packages").fetchone():
        base = db.execute("SELECT COALESCE(MIN(price),0) FROM levels").fetchone()[0] or 0
        for n, price in ((1, base), (2, 1600), (3, 2100)):
            db.execute("INSERT OR IGNORE INTO packages(levels,price) VALUES(?,?)", (n, price))
    db.execute("""UPDATE enrollments SET price=(SELECT price FROM levels WHERE levels.id=enrollments.level_id)
                  WHERE COALESCE(price,0)=0""")
    db.execute("""INSERT OR IGNORE INTO installments(enrollment_id,position,due_date,amount)
                  SELECT e.id, 1, COALESCE(substr(e.created_at,1,10), date('now')), e.price FROM enrollments e
                  WHERE COALESCE(e.price,0)>0 AND NOT EXISTS (SELECT 1 FROM installments i WHERE i.enrollment_id=e.id)""")
    db.commit()


def _migrate_9(db):
    """Schema 9: a session can be cancelled or postponed, for the whole group or for one student, and the lectures
    after it shift so nobody loses one. Columns only; nothing is dropped."""
    cols = [r[1] for r in db.execute("PRAGMA table_info(sessions)")]
    if "moved_from" not in cols:
        db.execute("ALTER TABLE sessions ADD COLUMN moved_from TEXT DEFAULT ''")
    if "shift_note" not in cols:
        db.execute("ALTER TABLE sessions ADD COLUMN shift_note TEXT DEFAULT ''")
    db.execute("""CREATE TABLE IF NOT EXISTS session_cancellations(
      id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
      group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
      scope TEXT NOT NULL DEFAULT 'group' CHECK(scope IN ('group','student')),
      student_id INTEGER REFERENCES users(id) ON DELETE CASCADE, reason TEXT DEFAULT '',
      from_date TEXT, to_date TEXT, by_user INTEGER REFERENCES users(id),
      created_at TEXT NOT NULL DEFAULT (datetime('now')), undone INTEGER NOT NULL DEFAULT 0, undo_at TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS makeups(
      id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
      session_id INTEGER REFERENCES sessions(id) ON DELETE SET NULL, lecture_number INTEGER NOT NULL,
      date TEXT NOT NULL, start_time TEXT DEFAULT '', end_time TEXT DEFAULT '', note TEXT DEFAULT '',
      status TEXT NOT NULL DEFAULT 'scheduled' CHECK(status IN ('scheduled','done','missed')),
      created_at TEXT NOT NULL DEFAULT (datetime('now')))""")
    db.commit()


def _migrate_8(db):
    """Schema 8: the accountant role, the receipt number and source on every payment, and the expenses ledger."""
    row = db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='users'").fetchone()
    if row and "accountant" not in (row[0] or ""):
        db.commit()
        db.execute("PRAGMA foreign_keys=OFF")
        try:
            db.executescript("""
BEGIN;
CREATE TABLE users_new(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE, phone TEXT DEFAULT '',
  role TEXT NOT NULL CHECK(role IN ('owner','admin','teacher','student','management','supervisor','accountant')),
  password_hash TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, lang TEXT NOT NULL DEFAULT 'ar',
  must_change_password INTEGER DEFAULT 0, supervisor INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT (datetime('now')));
INSERT INTO users_new(id,name,email,phone,role,password_hash,active,lang,must_change_password,supervisor,created_at)
  SELECT id,name,email,phone,role,password_hash,active,lang,must_change_password,supervisor,created_at FROM users;
DROP TABLE users;
ALTER TABLE users_new RENAME TO users;
CREATE UNIQUE INDEX IF NOT EXISTS users_phone ON users(phone) WHERE phone!='';
COMMIT;
""")
        finally:
            db.execute("PRAGMA foreign_keys=ON")
    for table, col, ddl in (("payments", "receipt_no", "TEXT DEFAULT ''"),
                            ("payments", "channel", "TEXT NOT NULL DEFAULT 'desk'"),
                            ("payments", "recorded_by", "INTEGER"),
                            ("private_sessions", "receipt_no", "TEXT DEFAULT ''")):
        cols = [r[1] for r in db.execute("PRAGMA table_info(%s)" % table)]
        if col not in cols:
            db.execute("ALTER TABLE %s ADD COLUMN %s %s" % (table, col, ddl))
    db.commit()


def _migrate_7(db):
    """Schema 7: a staff member can be a supervisor as well as keep the role they already have."""
    cols = [r[1] for r in db.execute("PRAGMA table_info(users)")]
    if "supervisor" not in cols:
        db.execute("ALTER TABLE users ADD COLUMN supervisor INTEGER NOT NULL DEFAULT 0")
        db.commit()


def _migrate_6(db):
    """Schema 6: the supervisor gets its own role. Data is copied across, never dropped; foreign keys are off only
    while the users table is rebuilt, so nothing that points at a user is touched."""
    row = db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='users'").fetchone()
    if row and "supervisor" in (row[0] or ""):
        return
    db.commit()
    db.execute("PRAGMA foreign_keys=OFF")
    try:
        db.executescript("""
BEGIN;
CREATE TABLE users_new(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE, phone TEXT DEFAULT '',
  role TEXT NOT NULL CHECK(role IN ('owner','admin','teacher','student','management','supervisor')),
  password_hash TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, lang TEXT NOT NULL DEFAULT 'ar',
  must_change_password INTEGER DEFAULT 0, created_at TEXT NOT NULL DEFAULT (datetime('now')));
INSERT INTO users_new(id,name,email,phone,role,password_hash,active,lang,must_change_password,created_at)
  SELECT id,name,email,phone,role,password_hash,active,lang,must_change_password,created_at FROM users;
DROP TABLE users;
ALTER TABLE users_new RENAME TO users;
CREATE UNIQUE INDEX IF NOT EXISTS users_phone ON users(phone) WHERE phone!='';
COMMIT;
""")
    finally:
        db.execute("PRAGMA foreign_keys=ON")
    db.commit()


def q(sql, args=(), one=False, db=None):
    db = db or get_db()
    cur = db.execute(sql, args)
    rows = cur.fetchall()
    return (rows[0] if rows else None) if one else rows


def ex(sql, args=(), db=None):
    db = db or get_db()
    try:  # a write invalidates the per-request money cache, so a page never shows a figure from before its own save
        from flask import g as _g
        if getattr(_g, "_enr_money", None):
            _g._enr_money = {}
    except Exception:
        pass
    cur = db.execute(sql, args)
    return cur.lastrowid


def throttle(bucket, limit, seconds, db=None):
    """True while this action is still inside its allowance. One place counts and records, so every guarded action
    behaves the same way, and each check prunes its own expired rows."""
    db = db or get_db()
    db.execute("DELETE FROM throttle WHERE bucket=? AND at<=datetime('now','-%d seconds')" % int(seconds), (bucket,))
    n = db.execute("SELECT COUNT(*) c FROM throttle WHERE bucket=?", (bucket,)).fetchone()["c"]
    if n >= limit:
        db.commit()
        return False
    db.execute("INSERT INTO throttle(bucket) VALUES(?)", (bucket,))
    db.commit()
    return True


def get_setting(key, default="", db=None):
    r = q("SELECT value FROM settings WHERE key=?", (key,), one=True, db=db)
    return r["value"] if r else default


def set_setting(key, value, db=None):
    ex("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value), db=db)



def _migrate_45(db):
    """Schema 45: a refund waits for a confirmation before it counts towards anything, and it remembers who decided.
    A refund recorded before this version took effect the moment it was saved, so those are confirmed, not left
    hanging. The history keeps every refund whatever its state: nothing is deleted."""
    cols = [r[1] for r in db.execute("PRAGMA table_info(refunds)")]
    for col, ddl in (("status", "TEXT DEFAULT 'pending'"), ("reviewed_by", "INTEGER"), ("reviewed_at", "TEXT DEFAULT ''")):
        if col not in cols:
            db.execute("ALTER TABLE refunds ADD COLUMN %s %s" % (col, ddl))
    db.execute("UPDATE refunds SET status='confirmed' WHERE COALESCE(status,'') IN ('', 'pending')")
    db.commit()



def _migrate_46(db):
    """Schema 46: a placement question carries its own files — the passage with its questions as a document, and its
    own audio — several of each, and never shared with another question. The single audio column questions already
    had is copied in, so nothing that was uploaded goes missing."""
    db.execute("""CREATE TABLE IF NOT EXISTS placement_question_files(
      id INTEGER PRIMARY KEY, question_id INTEGER NOT NULL REFERENCES placement_questions(id) ON DELETE CASCADE,
      kind TEXT NOT NULL CHECK(kind IN ('doc','audio')), filename TEXT NOT NULL, stored TEXT NOT NULL,
      mime TEXT DEFAULT '', created_at TEXT NOT NULL DEFAULT (datetime('now')))""")
    db.execute("""INSERT INTO placement_question_files(question_id,kind,filename,stored)
                  SELECT id,'audio',COALESCE(NULLIF(audio_name,''),audio),audio FROM placement_questions
                  WHERE COALESCE(audio,'')!=''""") if "audio_name" in [r[1] for r in db.execute("PRAGMA table_info(placement_questions)")] else \
        db.execute("""INSERT INTO placement_question_files(question_id,kind,filename,stored)
                      SELECT id,'audio',audio,audio FROM placement_questions WHERE COALESCE(audio,'')!=''""")
    db.commit()


def _migrate_47(db):
    """Schema 47: the owner keeps the levels himself from one settings page. The stages (Starter, A1, A2 ...) become
    data he can rename and add to instead of a list in the code, every level is placed in one of them, and a level
    can be hidden so it leaves the public roadmap and the pickers without losing the groups that already use it."""
    db.execute("""CREATE TABLE IF NOT EXISTS level_stages(
      id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, position INTEGER NOT NULL DEFAULT 0)""")
    cols = [r[1] for r in db.execute("PRAGMA table_info(levels)")]
    if "stage_id" not in cols:
        db.execute("ALTER TABLE levels ADD COLUMN stage_id INTEGER REFERENCES level_stages(id)")
    if "active" not in cols:
        db.execute("ALTER TABLE levels ADD COLUMN active INTEGER NOT NULL DEFAULT 1")
    from .content import STAGES as _ST
    for pos, (name, nums) in enumerate(_ST):
        db.execute("INSERT INTO level_stages(name,position) VALUES(?,?) ON CONFLICT(name) DO NOTHING", (name, pos))
        sid = db.execute("SELECT id FROM level_stages WHERE name=?", (name,)).fetchone()[0]
        db.execute("UPDATE levels SET stage_id=? WHERE number IN (%s)" % ",".join("?" * len(nums)), [sid] + list(nums))
    # a level the old list did not cover lands in a stage named after its own CEFR value, so none is left homeless
    for r in db.execute("SELECT id, cefr FROM levels WHERE stage_id IS NULL").fetchall():
        name = (r[1] or "Other").strip() or "Other"
        db.execute("INSERT INTO level_stages(name,position) VALUES(?,?) ON CONFLICT(name) DO NOTHING", (name, 99))
        sid = db.execute("SELECT id FROM level_stages WHERE name=?", (name,)).fetchone()[0]
        db.execute("UPDATE levels SET stage_id=? WHERE id=?", (sid, r[0]))
    db.commit()


def _migrate_48(db):
    """Schema 48: an import can carry two files — the questions, and the answers on their own — so the answers are
    read off the second file and matched to the questions by number. The answers file is kept with the import, so a
    wrong key can be read again without uploading the questions a second time."""
    cols = [r[1] for r in db.execute("PRAGMA table_info(q_imports)")]
    if "answers_filename" not in cols:
        db.execute("ALTER TABLE q_imports ADD COLUMN answers_filename TEXT NOT NULL DEFAULT ''")
    if "answers_stored" not in cols:
        db.execute("ALTER TABLE q_imports ADD COLUMN answers_stored TEXT NOT NULL DEFAULT ''")
    db.commit()


def _migrate_49(db):
    """Schema 49: a questions import can carry its own audio files. Each question then points at one of them, so a
    listening question keeps its sound all the way from the review page to the saved question."""
    db.execute("""CREATE TABLE IF NOT EXISTS q_import_audio(
      id INTEGER PRIMARY KEY, import_id INTEGER NOT NULL REFERENCES q_imports(id) ON DELETE CASCADE,
      filename TEXT NOT NULL DEFAULT '', stored TEXT NOT NULL DEFAULT '',
      created_at TEXT NOT NULL DEFAULT (datetime('now')))""")
    cols = [r[1] for r in db.execute("PRAGMA table_info(q_import_rows)")]
    if "audio" not in cols:
        db.execute("ALTER TABLE q_import_rows ADD COLUMN audio TEXT NOT NULL DEFAULT ''")
    db.commit()


def _migrate_50(db):
    """Schema 50: a course is the container of its levels. The academy sells more than one course and each has its
    own ladder, so a level belongs to a course. The levels that exist today go under General English, untouched: no
    number, name, price or group moves."""
    db.execute("""CREATE TABLE IF NOT EXISTS courses(
      id INTEGER PRIMARY KEY, name TEXT NOT NULL, code TEXT NOT NULL DEFAULT '',
      position INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1,
      created_at TEXT NOT NULL DEFAULT (datetime('now')))""")
    cols = [r[1] for r in db.execute("PRAGMA table_info(levels)")]
    if "course_id" not in cols:
        db.execute("ALTER TABLE levels ADD COLUMN course_id INTEGER REFERENCES courses(id)")
    row = db.execute("SELECT id FROM courses ORDER BY position, id LIMIT 1").fetchone()
    if not row:
        db.execute("INSERT INTO courses(name,code,position) VALUES('General English','general',0)")
        row = db.execute("SELECT id FROM courses ORDER BY position, id LIMIT 1").fetchone()
    db.execute("UPDATE levels SET course_id=? WHERE course_id IS NULL", (row[0],))
    db.commit()


def _migrate_51(db):
    """Schema 51: the year. A year runs from the first of January to the end of December, money counts in the year it
    was actually paid, and every row that belongs to a year is stamped with it. Everything that exists today goes
    into one open year that covers it, so no figure and no group moves."""
    db.execute("""CREATE TABLE IF NOT EXISTS years(
      id INTEGER PRIMARY KEY, name TEXT NOT NULL, starts_on TEXT NOT NULL, ends_on TEXT NOT NULL,
      status TEXT NOT NULL DEFAULT 'open', created_at TEXT NOT NULL DEFAULT (datetime('now')))""")
    row = db.execute("SELECT id FROM years ORDER BY starts_on LIMIT 1").fetchone()
    if not row:
        import datetime as _dt
        y = _dt.date.today().year
        db.execute("INSERT INTO years(name,starts_on,ends_on,status) VALUES(?,?,?,'open')",
                   (str(y), "%d-01-01" % y, "%d-12-31" % y))
        row = db.execute("SELECT id FROM years ORDER BY starts_on LIMIT 1").fetchone()
    yid = row[0]
    for table in ("payments", "refunds", "expenses", "enrollments", "bookings", "groups"):
        cols = [r[1] for r in db.execute("PRAGMA table_info(%s)" % table)]
        if "year_id" not in cols:
            db.execute("ALTER TABLE %s ADD COLUMN year_id INTEGER REFERENCES years(id)" % table)
        db.execute("UPDATE %s SET year_id=? WHERE year_id IS NULL" % table, (yid,))
    db.commit()


QUESTIONS_88 = [
    ('admin', 1, 'ما مدى سهولة التواصل مع فريق الإدارة؟'),
    ('admin', 2, 'ما مدى سرعة استجابة الإدارة لاستفساراتك وطلباتك؟'),
    ('admin', 3, 'ما مدى احترافية واحترام فريق الإدارة في التعامل معك؟'),
    ('admin', 4, 'ما مدى وضوح المعلومات المقدمة لك بخصوص الكورسات والمواعيد والتفاصيل؟'),
    ('admin', 5, 'ما مدى اهتمام الإدارة بحل المشكلات والشكاوى التي تواجهك؟'),
    ('teacher', 6, 'ما مدى تمكن المدرب من المادة العلمية وشرحها بشكل واضح؟'),
    ('teacher', 7, 'ما مدى قدرة المدرب على توصيل المعلومة وتبسيطها؟'),
    ('teacher', 8, 'ما مدى تفاعل المدرب مع الطلاب وتشجيعهم على المشاركة؟'),
    ('teacher', 9, 'ما مدى التزام المدرب بمواعيد المحاضرات وإدارة وقت المحاضرة؟'),
    ('teacher', 10, 'ما مدى اهتمام المدرب بمتابعة مستواك والإجابة عن أسئلتك؟'),
    ('academic', 11, 'ما مدى مناسبة مستوى الكورس لمستواك الحالي؟'),
    ('academic', 12, 'ما مدى تنظيم المحتوى الأكاديمي وتسلسل المستويات؟'),
    ('academic', 13, 'ما مدى مناسبة عدد المحاضرات ومدة كل محاضرة لتحقيق الاستفادة؟'),
    ('academic', 14, 'ما مدى استفادتك وتطور مستواك من بداية الكورس حتى الآن؟'),
    ('academic', 15, 'ما مدى مناسبة نظام الاختبارات والتقييم لقياس مستواك وتقدمك؟'),
    ('material', 16, 'ما مدى جودة المحتوى الموجود في المواد التعليمية؟'),
    ('material', 17, 'ما مدى سهولة فهم وتنظيم المواد التعليمية؟'),
    ('material', 18, 'ما مدى ارتباط المواد التعليمية بما يتم شرحه في المحاضرات؟'),
    ('material', 19, 'ما مدى تنوع التدريبات والأنشطة الموجودة في المواد التعليمية؟'),
    ('material', 20, 'ما مدى استفادتك من المواد التعليمية في المذاكرة والتطبيق وتحسين مستواك؟'),
    ('nps', 21, 'ما مدى احتمالية أن ترشّح ZIA Academy لأصدقائك أو معارفك؟'),
]


def _seed_policies(db):
    """Fill any paper that is still empty from the module the deploy carries. Never overwrites words already there."""
    try:
        from .policy_seed import SEED
    except Exception:
        SEED = {}
    for kind, body in (SEED or {}).items():
        if kind in ("rules", "private", "group") and (body or "").strip():
            row = db.execute("SELECT body FROM policy_texts WHERE kind=?", (kind,)).fetchone()
            if row is not None and not (row[0] or "").strip():
                db.execute("UPDATE policy_texts SET body=?, updated_at=datetime('now') WHERE kind=?", (body, kind))


def _migrate_95(db):
    """Schema 95: the white-heart emoji the owner sent prints as an empty box on Windows, so it comes out of the rules.

    One character, at the end of the first line. The words around it are untouched.
    """
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='policy_docs'").fetchone():
        return
    for r in db.execute("SELECT id, body FROM policy_docs").fetchall():
        body = r[1] or ""
        if "\U0001F90D" in body:
            db.execute("""UPDATE policy_docs SET body=?, version=version+1, updated_at=datetime('now') WHERE id=?""",
                       (body.replace(" \U0001F90D", "").replace("\U0001F90D", ""), r[0]))


def _migrate_94(db):
    """Schema 94: the two contracts lose the markup that came in with the Word files.

    The .docx carried a stretch of its own XML inside the refund paragraph, and the page printed it as text. Every
    paper that still holds a tag is replaced by the same words with the tags taken out; the words themselves are
    untouched. The version goes up by one so the change is on the record.
    """
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='policy_docs'").fetchone():
        return
    try:
        from .policy_seed import SEED
    except Exception:
        SEED = {}
    for r in db.execute("SELECT id, kind, body FROM policy_docs").fetchall():
        body = r[2] or ""
        if "<" not in body and "&" not in body:
            continue
        clean = (SEED or {}).get(r[1], "")
        if not (clean or "").strip():
            clean = re.sub(r"<[^>]*>", "", body)
            clean = re.sub(r"\n{3,}", "\n\n", clean).strip()
        db.execute("""UPDATE policy_docs SET body=?, version=version+1, updated_at=datetime('now') WHERE id=?""",
                   (clean, r[0]))


def _migrate_93(db):
    """Schema 93: the papers belong to a course.

    Each course has its own three papers. A course without its own copy reads the shared default ('*'), and editing it
    gives that course its own. The words the owner already wrote move over with their version: the two contracts stay
    the shared default, and the venue rules go to one course until he says which course they are for.
    """
    db.executescript("""
    CREATE TABLE IF NOT EXISTS policy_docs(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      course TEXT NOT NULL DEFAULT '*',
      kind TEXT NOT NULL,
      title TEXT NOT NULL DEFAULT '',
      body TEXT NOT NULL DEFAULT '',
      version INTEGER NOT NULL DEFAULT 1,
      updated_at TEXT NOT NULL DEFAULT (datetime('now')),
      UNIQUE(course, kind));
    """)
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='student_docs'").fetchone():
        if "course" not in {r[1] for r in db.execute("PRAGMA table_info(student_docs)")}:
            db.execute("ALTER TABLE student_docs ADD COLUMN course TEXT DEFAULT '*'")
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='policy_texts'").fetchone():
        return
    have = {(r[0], r[1]) for r in db.execute("SELECT course, kind FROM policy_docs")}
    row = db.execute("SELECT course_type FROM groups GROUP BY course_type ORDER BY COUNT(*) DESC LIMIT 1").fetchone()
    placeholder = (row[0] if row else "") or "general"
    for r in db.execute("SELECT kind,title,body,version,updated_at FROM policy_texts"):
        kind = r[0]
        course = placeholder if kind == "rules" else "*"
        if (course, kind) in have:
            continue
        db.execute("""INSERT INTO policy_docs(course,kind,title,body,version,updated_at) VALUES(?,?,?,?,?,?)""",
                   (course, kind, r[1], r[2], r[3], r[4]))


def _migrate_92(db):
    """Schema 92: the venue rules arrive, so all three papers are complete."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='policy_texts'").fetchone():
        return
    _seed_policies(db)


def _migrate_91(db):
    """Schema 91: the paper that was only "the contract" is named for what it is, the group contract."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='policy_texts'").fetchone():
        return
    db.execute("UPDATE policy_texts SET title='عقد الجروب' WHERE kind='group' AND (title='' OR title='العقد')")
    db.execute("UPDATE policy_texts SET title='عقد البرايفت' WHERE kind='private' AND title=''")
    db.execute("UPDATE policy_texts SET title='قواعد المكان' WHERE kind='rules' AND title=''")


def _migrate_90(db):
    """Schema 90: three papers, not two.

    The venue rules and two contracts, one for a private course and one for a group course. The row that used to be
    called "contract" becomes the group contract, and every agreement already made follows it. Each keeps its own
    version, so changing one never touches the others.
    """
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='policy_texts'").fetchone():
        return
    kinds = {r[0] for r in db.execute("SELECT kind FROM policy_texts")}
    if "contract" in kinds:
        db.execute("UPDATE policy_texts SET kind='group' WHERE kind='contract'")
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='student_docs'").fetchone():
            db.execute("UPDATE student_docs SET kind='group' WHERE kind='contract'")
    for kind, title in (("rules", "قواعد المكان"), ("private", "عقد البرايفت"), ("group", "عقد الجروب")):
        db.execute("INSERT INTO policy_texts(kind,title) VALUES(?,?) ON CONFLICT(kind) DO NOTHING", (kind, title))
    # the owner's own words, dropped in once: the module is not in the repository, it travels with the deploy
    try:
        from .policy_seed import SEED
    except Exception:
        SEED = {}
    for kind, body in (SEED or {}).items():
        if kind in ("rules", "private", "group") and (body or "").strip():
            row = db.execute("SELECT body FROM policy_texts WHERE kind=?", (kind,)).fetchone()
            if row is not None and not (row[0] or "").strip():
                db.execute("UPDATE policy_texts SET body=?, updated_at=datetime('now') WHERE kind=?", (body, kind))


def _migrate_89(db):
    """Schema 89: the first lecture asks one short question, not twenty-one.

    Was the session good, or is there something to say. The answer sits in the same table as the form, marked as a
    check-in, so it never counts among the scored questions and the percentages stay about the form alone.
    """
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='fb_responses'").fetchone():
        return
    if "checkin" not in {r[1] for r in db.execute("PRAGMA table_info(fb_responses)")}:
        db.execute("ALTER TABLE fb_responses ADD COLUMN checkin TEXT DEFAULT ''")


def _migrate_88(db):
    """Schema 88: the owner's own form, word for word.

    Twenty questions in four sections plus the one that asks whether he would recommend us, all from his document.
    The twelve we drafted are switched off rather than deleted, so an answer given to them keeps its question.
    """
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='fb_questions'").fetchone():
        return
    db.execute("UPDATE fb_questions SET active=0")
    if db.execute("SELECT COUNT(*) FROM fb_questions WHERE active=1").fetchone()[0] == 0:
        db.executemany("INSERT INTO fb_questions(section,number,text,active) VALUES(?,?,?,1)",
                       [(sec, n, txt) for sec, n, txt in QUESTIONS_88])


def _migrate_87(db):
    """Schema 87: the contract and the house rules the student signs for.

    The two texts live in the database so the owner pastes his own wording without a deploy, and each student keeps
    his own record: when it reached him, when he opened it, and when he ticked that he agreed.
    """
    db.executescript("""
    CREATE TABLE IF NOT EXISTS policy_texts(
      kind TEXT PRIMARY KEY, title TEXT NOT NULL DEFAULT '', body TEXT NOT NULL DEFAULT '',
      version INTEGER NOT NULL DEFAULT 1, updated_at TEXT NOT NULL DEFAULT (datetime('now')));
    CREATE TABLE IF NOT EXISTS student_docs(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      kind TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1,
      sent_at TEXT NOT NULL DEFAULT (datetime('now')), read_at TEXT, acked_at TEXT);
    CREATE UNIQUE INDEX IF NOT EXISTS ix_student_docs ON student_docs(student_id, kind, version);
    """)
    for kind, title in (("contract", "العقد"), ("rules", "قواعد المكان")):
        db.execute("INSERT INTO policy_texts(kind,title) VALUES(?,?) ON CONFLICT(kind) DO NOTHING", (kind, title))
    if "docs_send_on" not in {r[1] for r in db.execute("PRAGMA table_info(users)")}:
        db.execute("ALTER TABLE users ADD COLUMN docs_send_on TEXT DEFAULT ''")


def _migrate_86(db):
    """Schema 86: what the students say about us.

    Twelve questions in four sections, asked at the first, the fourth and the tenth lecture. The wording lives in the
    table, so the office changes a question without touching the code; the answers keep the question they answered.
    """
    db.executescript("""
    CREATE TABLE IF NOT EXISTS fb_questions(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      section TEXT NOT NULL, number INTEGER NOT NULL, text TEXT NOT NULL,
      active INTEGER NOT NULL DEFAULT 1);
    CREATE TABLE IF NOT EXISTS fb_responses(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
      session_id INTEGER, lecture_no INTEGER, teacher_id INTEGER,
      open_text TEXT DEFAULT '',
      checkin TEXT DEFAULT '',
      submitted_at TEXT NOT NULL DEFAULT (datetime('now')),
      UNIQUE(student_id, group_id, lecture_no));
    CREATE TABLE IF NOT EXISTS fb_answers(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      response_id INTEGER NOT NULL REFERENCES fb_responses(id) ON DELETE CASCADE,
      question_id INTEGER NOT NULL, score INTEGER NOT NULL, why TEXT DEFAULT '');
    """)
    seed = QUESTIONS_88
    if not db.execute("SELECT COUNT(*) FROM fb_questions").fetchone()[0]:
        for sec, n, txt in seed:
            db.execute("INSERT INTO fb_questions(section,number,text) VALUES(?,?,?)", (sec, n, txt))


def _migrate_85(db):
    """Schema 85: the finished level is the unit of pay.

    A level is ten lectures at the track's own length: twenty hours on the group track, fifteen on the private one.
    The hours are the ones actually taught, priced at the rate in force on the day the level finished, and the line
    waits for the office until they settle it.
    """
    db.executescript("""
    CREATE TABLE IF NOT EXISTS payouts(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      group_id INTEGER, level_number INTEGER,
      track TEXT NOT NULL DEFAULT 'group',
      lectures INTEGER NOT NULL DEFAULT 0, hours REAL NOT NULL DEFAULT 0,
      rate INTEGER NOT NULL DEFAULT 0, amount INTEGER NOT NULL DEFAULT 0,
      finished_on TEXT NOT NULL DEFAULT '',
      status TEXT NOT NULL DEFAULT 'pending',
      settled_by INTEGER, settled_at TEXT, note TEXT DEFAULT '',
      created_at TEXT NOT NULL DEFAULT (datetime('now')));
    CREATE INDEX IF NOT EXISTS ix_payouts_user ON payouts(user_id, status);
    """)


def _migrate_84(db):
    """Schema 84: how a person's days are set. Two days a week at six hours, or six days as a full week: the office
    writes the days and the hours on the file, and the hourly rate is what turns them into money."""
    cols = {r[1] for r in db.execute("PRAGMA table_info(users)")}
    for col, ddl in (("pay_note", "TEXT DEFAULT ''"), ("days_per_week", "INTEGER NOT NULL DEFAULT 0"),
                     ("hours_per_day", "REAL NOT NULL DEFAULT 0")):
        if col not in cols:
            db.execute("ALTER TABLE users ADD COLUMN %s %s" % (col, ddl))


def _migrate_83(db):
    """Schema 83: the employee file the office asked for.

    A rate now has a period (from a date, and closed by the next one) and can be set for one level or for all of
    them; the employee's own papers (national id, address, who to call in an emergency) and the way his money reaches
    him sit on his account; a lecture can name the colleague it covered for; and the month's payslip carries his own
    acknowledgement that he took the money.
    """
    db.executescript("""
    CREATE TABLE IF NOT EXISTS pay_rates(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      kind TEXT NOT NULL DEFAULT 'hourly' CHECK(kind IN ('hourly','monthly')),
      amount INTEGER NOT NULL DEFAULT 0,
      level_number INTEGER,
      starts_on TEXT NOT NULL DEFAULT '',
      ends_on TEXT NOT NULL DEFAULT '',
      note TEXT DEFAULT '', created_by INTEGER,
      created_at TEXT NOT NULL DEFAULT (datetime('now')));
    CREATE INDEX IF NOT EXISTS ix_pay_rates_user ON pay_rates(user_id, starts_on);
    CREATE TABLE IF NOT EXISTS payroll_acks(
      month TEXT NOT NULL, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      acked_at TEXT NOT NULL DEFAULT (datetime('now')), acked_by INTEGER, note TEXT DEFAULT '',
      PRIMARY KEY(month, user_id));
    """)
    cols = {r[1] for r in db.execute("PRAGMA table_info(users)")}
    for col, ddl in (("hr_seat", "INTEGER NOT NULL DEFAULT 0"), ("pay_method", "TEXT DEFAULT ''"),
                     ("pay_number", "TEXT DEFAULT ''"), ("national_id", "TEXT DEFAULT ''"),
                     ("address", "TEXT DEFAULT ''"), ("emergency_name", "TEXT DEFAULT ''"),
                     ("emergency_phone", "TEXT DEFAULT ''")):
        if col not in cols:
            db.execute("ALTER TABLE users ADD COLUMN %s %s" % (col, ddl))
    if "covered_for" not in {r[1] for r in db.execute("PRAGMA table_info(sessions)")}:
        db.execute("ALTER TABLE sessions ADD COLUMN covered_for INTEGER")
    # the rate already written on a file becomes its first period: nothing he sees today changes hands
    for row in db.execute("""SELECT id, pay_type, rate FROM users
                             WHERE rate>0 AND NOT EXISTS (SELECT 1 FROM pay_rates r WHERE r.user_id=users.id)""").fetchall():
        first = db.execute("""SELECT MIN(substr(s.date,1,7)) m FROM sessions s JOIN groups g ON g.id=s.group_id
                              WHERE s.taught_by=? AND s.status='held'""", (row[0],)).fetchone()[0]
        start = (first + "-01") if first else datetime_now_month()
        db.execute("""INSERT INTO pay_rates(user_id,kind,amount,starts_on,note) VALUES(?,?,?,?,?)""",
                   (row[0], row[1] if row[1] in ("hourly", "monthly") else "hourly", row[2], start,
                    "السعر اللي كان على الملف"))
    db.execute("INSERT INTO settings(key,value) VALUES('discount_cap_pct','20') ON CONFLICT(key) DO NOTHING")


def datetime_now_month():
    """The first day of this month, for a rate that has no lecture history to start from."""
    import datetime as _dt
    return _dt.date.today().strftime("%Y-%m-01")


def _migrate_82(db):
    """Schema 82: the owner's rate (2026-12-22): a hundred pounds an hour for every instructor on the team.

    It is written once, on the accounts that carry no rate yet, so a copy that already has its own rates is never
    overwritten. The rate is what the payroll reads for every month, so each month's figure comes out at the rate he
    set without any month being edited by hand.
    """
    db.execute("""UPDATE users SET pay_type='hourly', rate=100
                  WHERE role='teacher' AND (rate IS NULL OR rate=0)
                    AND COALESCE(pay_type,'') IN ('', 'hourly')""")


def _migrate_81(db):
    """Schema 81: a free trial lecture he asked for is a reason to call him, like the placement test.

    SQLite cannot change a CHECK in place, so the table is rebuilt with its rows carried over untouched and the
    dedupe index made again.
    """
    sql = db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='followups'").fetchone()
    if sql and "'trial'" in (sql[0] or ""):
        return
    cols = {r[1] for r in db.execute("PRAGMA table_info(followups)")}
    db.execute("""CREATE TABLE followups_new(
      id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      kind TEXT NOT NULL CHECK(kind IN ('absence','late','cancelled','unpaid','renewal','placement','trial','manual')),
      status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','contacted','resolved')),
      note TEXT DEFAULT '', last_contact_at TEXT, next_action_at TEXT, created_by INTEGER REFERENCES users(id),
      assigned_to INTEGER REFERENCES users(id), reminded_at TEXT,
      created_at TEXT NOT NULL DEFAULT (datetime('now')), resolved_at TEXT,
      dedupe TEXT NOT NULL DEFAULT '')""")
    keep = [c for c in ("id", "student_id", "kind", "status", "note", "last_contact_at", "next_action_at",
                        "created_by", "assigned_to", "reminded_at", "created_at", "resolved_at", "dedupe") if c in cols]
    marks = ",".join(keep)
    db.execute("INSERT INTO followups_new(%s) SELECT %s FROM followups" % (marks, marks))
    db.execute("DROP TABLE followups")
    db.execute("ALTER TABLE followups_new RENAME TO followups")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_followups_dedupe ON followups(dedupe) WHERE dedupe<>''")
    db.commit()


def _migrate_80(db):
    """Schema 80: a lecture that was postponed or cancelled is a reason to call the student, like an absence."""
    sql = db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='followups'").fetchone()
    if sql and "'cancelled'" in (sql[0] or ""):
        return
    cols = {r[1] for r in db.execute("PRAGMA table_info(followups)")}
    db.execute("""CREATE TABLE followups_new(
      id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      kind TEXT NOT NULL CHECK(kind IN ('absence','late','cancelled','unpaid','renewal','placement','manual')),
      status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','contacted','resolved')),
      note TEXT DEFAULT '', last_contact_at TEXT, next_action_at TEXT, created_by INTEGER REFERENCES users(id),
      assigned_to INTEGER REFERENCES users(id), reminded_at TEXT,
      created_at TEXT NOT NULL DEFAULT (datetime('now')), resolved_at TEXT,
      dedupe TEXT NOT NULL DEFAULT '')""")
    keep = [c for c in ("id", "student_id", "kind", "status", "note", "last_contact_at", "next_action_at",
                        "created_by", "assigned_to", "reminded_at", "created_at", "resolved_at", "dedupe") if c in cols]
    marks = ",".join(keep)
    db.execute("INSERT INTO followups_new(%s) SELECT %s FROM followups" % (marks, marks))
    db.execute("DROP TABLE followups")
    db.execute("ALTER TABLE followups_new RENAME TO followups")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_followups_dedupe ON followups(dedupe) WHERE dedupe<>''")
    db.commit()


def _migrate_79(db):
    """Schema 79: a late arrival is a reason of its own, so the list of reasons grows by one.

    SQLite cannot change a CHECK in place, so the table is rebuilt with its rows carried over untouched. The dedupe
    index is made again on the new table.
    """
    sql = db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='followups'").fetchone()
    if sql and "'late'" in (sql[0] or ""):
        return
    cols = {r[1] for r in db.execute("PRAGMA table_info(followups)")}
    db.execute("""CREATE TABLE followups_new(
      id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      kind TEXT NOT NULL CHECK(kind IN ('absence','late','cancelled','unpaid','renewal','placement','manual')),
      status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','contacted','resolved')),
      note TEXT DEFAULT '', last_contact_at TEXT, next_action_at TEXT, created_by INTEGER REFERENCES users(id),
      assigned_to INTEGER REFERENCES users(id), reminded_at TEXT,
      created_at TEXT NOT NULL DEFAULT (datetime('now')), resolved_at TEXT,
      dedupe TEXT NOT NULL DEFAULT '')""")
    keep = [c for c in ("id", "student_id", "kind", "status", "note", "last_contact_at", "next_action_at",
                        "created_by", "assigned_to", "reminded_at", "created_at", "resolved_at", "dedupe") if c in cols]
    marks = ",".join(keep)
    db.execute("INSERT INTO followups_new(%s) SELECT %s FROM followups" % (marks, marks))
    db.execute("DROP TABLE followups")
    db.execute("ALTER TABLE followups_new RENAME TO followups")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_followups_dedupe ON followups(dedupe) WHERE dedupe<>''")
    db.commit()


def _migrate_78(db):
    """Schema 78: every absence and every late arrival is its own follow-up, so the office sees each one.

    dedupe is the event's own name — the session and the student — so the daily check can run as often as it likes
    and still open each event exactly once. Empty for a follow-up opened by hand, which needs no such key.
    """
    cols = {r[1] for r in db.execute("PRAGMA table_info(followups)")}
    if "dedupe" not in cols:
        db.execute("ALTER TABLE followups ADD COLUMN dedupe TEXT NOT NULL DEFAULT ''")
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_followups_dedupe ON followups(dedupe) WHERE dedupe<>''")
    db.commit()


def _migrate_77(db):
    """Schema 77: the lecture belongs to the man who taught it, not to whoever's name is on the group.

    taught_by is filled by a person — the attendance was taken, or the office said who gave it — never by the clock.
    A lecture nobody confirmed is in nobody's pay, and waits in the list of lectures to confirm. What was already
    marked by hand is read back: a session whose attendance was taken was given by the group's instructor.
    """
    cols = {r[1] for r in db.execute("PRAGMA table_info(sessions)")}
    if "taught_by" not in cols:
        db.execute("ALTER TABLE sessions ADD COLUMN taught_by INTEGER")
        db.execute("""UPDATE sessions SET taught_by=(SELECT g.teacher_id FROM groups g WHERE g.id=sessions.group_id)
                      WHERE status='held' AND taught_by IS NULL
                        AND EXISTS (SELECT 1 FROM attendance a WHERE a.session_id=sessions.id)""")
    db.commit()


def _migrate_76(db):
    """Schema 76: a group opens before it has a teacher, and the money follows the day he took it over.

    teacher_from is the day the group became his. Sessions before it are not his work: the office opens a group and
    fills it, then hands it to an instructor once it is full. A group that was given a teacher at the start keeps its
    first session date, so nothing already counted moves.
    """
    cols = {r[1] for r in db.execute("PRAGMA table_info(groups)")}
    if "teacher_from" not in cols:
        db.execute("ALTER TABLE groups ADD COLUMN teacher_from TEXT NOT NULL DEFAULT ''")
        db.execute("""UPDATE groups SET teacher_from=COALESCE(
                        (SELECT MIN(s.date) FROM sessions s WHERE s.group_id=groups.id), COALESCE(start_date,''))
                      WHERE teacher_id IS NOT NULL AND COALESCE(teacher_from,'')=''""")
    db.commit()


def _migrate_75(db):
    """Schema 75: the team's own browsing is not a visitor, and a closed account leaves a hole, not a row.

    Two marks. site_views.staff keeps the team's visits out of the site's numbers while leaving every row in the log,
    so nothing is deleted and the history still reads. users.deleted_at hides a closed account from every list and
    from sign-in without touching a single row that refers to it: the lectures, the payments and the payroll keep
    their man, and last month's report still adds up.
    """
    cols = {r[1] for r in db.execute("PRAGMA table_info(users)")}
    if "deleted_at" not in cols:
        db.execute("ALTER TABLE users ADD COLUMN deleted_at TEXT NOT NULL DEFAULT ''")
    cols = {r[1] for r in db.execute("PRAGMA table_info(site_views)")}
    if "staff" not in cols:
        db.execute("ALTER TABLE site_views ADD COLUMN staff INTEGER NOT NULL DEFAULT 0")
        # the team's visits already in the log: a browser session that carried a staff account is the team's session
        db.execute("""UPDATE site_views SET staff=1 WHERE sid IN
                      (SELECT sid FROM site_views WHERE user_id IN
                         (SELECT id FROM users WHERE role<>'student'))""")
    db.commit()


def _migrate_74(db):
    """Schema 74: a code for a forgotten password, minted for the desk to send and good for one use.

    The host cannot send mail and there is no SMS gateway, so the code is written here and a person sends it on
    WhatsApp. It carries its own expiry and its own try count: a code nobody used is worth nothing after the hour.
    """
    db.execute("""CREATE TABLE IF NOT EXISTS password_resets(
      id INTEGER PRIMARY KEY,
      user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      code TEXT NOT NULL,
      created_at TEXT NOT NULL DEFAULT (datetime('now')),
      expires_at TEXT NOT NULL,
      sent_at TEXT, used_at TEXT,
      tries INTEGER NOT NULL DEFAULT 0,
      asked_by TEXT DEFAULT ''
    )""")
    db.execute("CREATE INDEX IF NOT EXISTS ix_pwreset_user ON password_resets(user_id, used_at)")
    db.commit()


def _migrate_73(db):
    """Schema 73: the agreement keeps the words it was made on, not only the version number.

    The version still names the text (and the terms page carries it), but a log that says only "1.2" cannot show
    what a person actually ticked. The label he agreed to is written beside it, in the language he registered in.
    """
    cols = [r[1] for r in db.execute("PRAGMA table_info(consents)")]
    if "text" not in cols:
        db.execute("ALTER TABLE consents ADD COLUMN text TEXT DEFAULT ''")
    db.commit()


def _migrate_72(db):
    """Schema 72: a follow-up notification carries its reason as an argument, not glued to the person's name.

    The reason was already translated when the notification was written, so it froze in that language. Split out, it
    is translated again whenever the row is drawn, the same way the sentence around it is.
    """
    from .ar import AR
    back = {}
    for k, v in AR.items():
        if k.startswith("Reason: "):
            back.setdefault(v.strip().rstrip("."), k)
    rows = db.execute("SELECT id, targs FROM messages WHERE tkey = 'A follow-up is due: %s.'").fetchall()
    for row in rows:
        try:
            args = json.loads(row[1] or "[]")
        except ValueError:
            continue
        if len(args) != 1 or ". السبب: " not in args[0]:
            continue
        name, reason = args[0].split(". السبب: ", 1)
        key = back.get(("السبب: " + reason.strip()).rstrip("."))
        if not key:
            continue
        db.execute("UPDATE messages SET tkey=?, targs=? WHERE id=?",
                   ("A follow-up is due: %s. %s", json.dumps([name.strip(), key], ensure_ascii=False), row[0]))
    db.commit()


def _migrate_71(db):
    """Schema 71: an old notification is matched back to the sentence it was written from.

    A notification stored before schema 70 carries only its finished text, with the names and numbers already inside
    it. Most of those sentences are still in the dictionary, so the text is matched against every sentence that has
    a placeholder in it, word for word and in order: a full match gives back the sentence and its arguments, and from
    then on the row follows the reader's language. The stored body is never touched, and a sentence whose wording has
    since changed simply does not match: it keeps showing exactly what it said.
    """
    import re

    from .ar import AR
    from .wording import fix
    exact = {}
    pats = []
    for key, ar in AR.items():
        ar = (ar or "").strip()
        if not ar:
            continue
        if "%" not in ar:
            exact.setdefault(ar, key)
            continue
        if re.search(r"%\([^)]*\)s", ar):
            continue
        parts = ar.split("%s")
        if len(parts) < 2 or len("".join(parts)) < 10:
            continue
        pats.append((key, re.compile("^" + "(.+?)".join(re.escape(p) for p in parts) + "$", re.S),
                     len("".join(parts))))
    pats.sort(key=lambda t: -t[2])
    rows = db.execute("SELECT id, body FROM messages WHERE COALESCE(tkey, '') = ''").fetchall()
    for row in rows:
        body = fix("ar", (row[1] or "").strip())
        if not body:
            continue
        key = exact.get(body)
        args = []
        if not key:
            found = [(k, rx.match(body), ln) for k, rx, ln in pats if rx.match(body)]
            if not found:
                continue
            if len(found) > 1 and found[0][2] == found[1][2]:
                continue  # two sentences fit equally well: leave the row alone rather than guess
            key = found[0][0]
            args = list(found[0][1].groups())
        db.execute("UPDATE messages SET tkey=?, targs=? WHERE id=?",
                   (key, json.dumps(args, ensure_ascii=False) if args else "", row[0]))
    db.commit()


def _migrate_70(db):
    """Schema 70: a notification keeps the sentence it was written from, so it can be read in the reader's language.

    Until now the body was translated once, at the moment it was sent, into the language the account had that day;
    a reader who switched language afterwards kept reading the old one. The body stays exactly as it was (nothing is
    rewritten and no old notification is lost), and the sentence and its arguments are stored beside it: the screen
    translates them when it draws the row. Old rows that are a known sentence word for word are matched back to it,
    so they follow the language too; a sentence with numbers in it cannot be matched safely and stays as written.
    """
    cols = [r[1] for r in db.execute("PRAGMA table_info(messages)")]
    for col, ddl in (("tkey", "TEXT DEFAULT ''"), ("targs", "TEXT DEFAULT ''")):
        if col not in cols:
            db.execute("ALTER TABLE messages ADD COLUMN %s %s" % (col, ddl))
    from .ar import AR
    back = {}
    for k, v in AR.items():
        v = (v or "").strip()
        if v and "%" not in v and v not in back:
            back[v] = k
    for row in db.execute("SELECT id, body FROM messages WHERE COALESCE(tkey, '') = ''").fetchall():
        key = back.get((row[1] or "").strip())
        if key:
            db.execute("UPDATE messages SET tkey=? WHERE id=?", (key, row[0]))
    db.commit()


def _migrate_69(db):
    """Schema 69: the old site's addresses and where each one now lives.

    The platform is moving onto a domain that has been live for years. Every address the old site earned in search
    must answer with a permanent redirect to the page that now owns that content, or the ranking it earned is lost
    within days. The map is data, not code, so it can be built from the old sitemap before the move and corrected
    afterwards without touching the app.
    """
    db.execute("""CREATE TABLE IF NOT EXISTS redirects(
        from_path TEXT PRIMARY KEY,
        to_path TEXT NOT NULL,
        note TEXT,
        hits INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL DEFAULT (datetime('now')))""")
    db.execute("CREATE INDEX IF NOT EXISTS ix_redirects_to ON redirects(to_path)")


def _migrate_68(db):
    """Schema 68: the follow-up cadence of a lead. Every lead gets its whole schedule when it is created, so a due
    step exists even on a day nobody opened the leads screen."""
    db.execute("""CREATE TABLE IF NOT EXISTS lead_steps(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        lead_id INTEGER NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
        step_no INTEGER NOT NULL, due_on TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'due',
        done_at TEXT, done_by INTEGER, note TEXT, escalated_at TEXT,
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        UNIQUE(lead_id, step_no))""")
    db.execute("CREATE INDEX IF NOT EXISTS ix_lead_steps_due ON lead_steps(status, due_on)")
    # every lead that already exists gets its schedule from the day it came in, so no open lead is left without one
    from . import cadence as C
    for lead in db.execute("""SELECT l.id, l.created_at FROM leads l
                              WHERE NOT EXISTS (SELECT 1 FROM lead_steps s WHERE s.lead_id=l.id)""").fetchall():
        C.plan(db, lead["id"], (lead["created_at"] or "")[:10] or None)
    db.commit()


def _migrate_67(db):
    """Schema 67: two-factor sign-in. Off by default for the whole platform and for every account: nothing changes
    until the owner switches it on, and even then only an account that has enrolled is asked for a code."""
    cols = [r[1] for r in db.execute("PRAGMA table_info(users)")]
    for col, kind in (("totp_secret", "TEXT"), ("totp_enabled", "INTEGER NOT NULL DEFAULT 0"),
                      ("totp_recovery", "TEXT"), ("totp_confirmed_at", "TEXT")):
        if col not in cols:
            db.execute("ALTER TABLE users ADD COLUMN %s %s" % (col, kind))
    db.execute("INSERT INTO settings(key,value) VALUES('twofa_enabled','0') ON CONFLICT(key) DO NOTHING")
    db.commit()


def _migrate_66(db):
    """Schema 66: hiring, as a pipeline of people who are not on the team yet, and the documents each person holds
    with the date each one runs out."""
    db.execute("""CREATE TABLE IF NOT EXISTS hr_applicants(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL, phone TEXT, email TEXT,
        role_wanted TEXT, stage TEXT NOT NULL DEFAULT 'new',
        note TEXT, created_by INTEGER,
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        decided_at TEXT, user_id INTEGER)""")
    db.execute("""CREATE TABLE IF NOT EXISTS hr_documents(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL, kind TEXT NOT NULL DEFAULT 'id',
        number TEXT, issued_on TEXT, expires_on TEXT,
        file TEXT, file_name TEXT, note TEXT, created_by INTEGER,
        created_at TEXT NOT NULL DEFAULT (datetime('now')))""")
    db.execute("CREATE INDEX IF NOT EXISTS ix_hr_docs_user ON hr_documents(user_id)")
    db.commit()


def _migrate_65(db):
    """Schema 65: a month's payroll is approved by the owner before anything is posted to expenses, and each posted
    row keeps its own lines (base, bonus, penalty) instead of one number with no explanation."""
    db.execute("""CREATE TABLE IF NOT EXISTS payroll_approvals(
        month TEXT PRIMARY KEY, approved_by INTEGER, approved_at TEXT, note TEXT)""")
    cols = [r[1] for r in db.execute("PRAGMA table_info(payroll_posts)")]
    for col in ("bonus", "penalty", "base"):
        if col not in cols:
            db.execute("ALTER TABLE payroll_posts ADD COLUMN %s INTEGER NOT NULL DEFAULT 0" % col)
    db.commit()


def _migrate_64(db):
    """Schema 64: penalties and bonuses as a record. A penalty is money, so it is proposed by the office and does
    nothing until the owner approves it; nothing here posts to expenses on its own."""
    db.execute("""CREATE TABLE IF NOT EXISTS hr_adjustments(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        kind TEXT NOT NULL DEFAULT 'penalty',
        amount INTEGER NOT NULL DEFAULT 0,
        month TEXT,
        reason TEXT,
        status TEXT NOT NULL DEFAULT 'proposed',
        proposed_by INTEGER, proposed_at TEXT NOT NULL DEFAULT (datetime('now')),
        decided_by INTEGER, decided_at TEXT, decision_note TEXT)""")
    db.execute("CREATE INDEX IF NOT EXISTS ix_hr_adj_user ON hr_adjustments(user_id, month)")
    db.commit()


def _migrate_63(db):
    """Schema 63: the team's own attendance and its vacations. Attendance here is the employee's day, not the
    students' attendance in a lecture, and it is what a penalty or a deduction will later hang on."""
    db.execute("""CREATE TABLE IF NOT EXISTS hr_attendance(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL, day TEXT NOT NULL,
        check_in TEXT, check_out TEXT,
        source TEXT NOT NULL DEFAULT 'ops',
        recorded_by INTEGER, note TEXT,
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        UNIQUE(user_id, day))""")
    db.execute("""CREATE TABLE IF NOT EXISTS hr_vacations(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        kind TEXT NOT NULL DEFAULT 'vacation',
        starts_on TEXT NOT NULL, ends_on TEXT NOT NULL, days INTEGER NOT NULL DEFAULT 1,
        reason TEXT, cover_note TEXT,
        status TEXT NOT NULL DEFAULT 'pending',
        decided_by INTEGER, decided_at TEXT,
        created_at TEXT NOT NULL DEFAULT (datetime('now')))""")
    db.execute("CREATE INDEX IF NOT EXISTS ix_hr_vac_user ON hr_vacations(user_id, status)")
    db.execute("CREATE INDEX IF NOT EXISTS ix_hr_att_day ON hr_attendance(day)")
    db.commit()


def _migrate_62(db):
    """Schema 62: the real social profiles the owner sent (Facebook and Instagram, both verified as the academy's own
    pages), so the structured data points at them instead of nothing. Only fills an empty field: anything he has typed
    himself wins, and he can clear or change it in Admin > Integrations."""
    row = db.execute("SELECT value FROM settings WHERE key='social_links'").fetchone()
    if not row or not (row[0] or "").strip():
        db.execute("INSERT INTO settings(key,value) VALUES('social_links',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                   ("https://www.facebook.com/61561263837726/, https://www.instagram.com/_zia_academy_/",))
        db.commit()


def _migrate_61(db):
    """Schema 61: the HR section starts with the paper that was living outside the platform, the contract: its kind,
    its dates, and a copy of the signed page if one is uploaded. Nothing here moves money."""
    db.execute("""CREATE TABLE IF NOT EXISTS hr_contracts(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        kind TEXT, job TEXT,
        starts_on TEXT, ends_on TEXT, note TEXT,
        file TEXT, file_name TEXT,
        status TEXT NOT NULL DEFAULT 'active',
        ended_on TEXT, created_by INTEGER,
        created_at TEXT NOT NULL DEFAULT (datetime('now')))""")
    db.execute("CREATE INDEX IF NOT EXISTS ix_hr_contracts_user ON hr_contracts(user_id, status)")
    db.commit()


def _migrate_60(db):
    """Schema 60: a per-action allowance, so an export or a payment form cannot be hammered. Rows prune themselves
    as they are counted, so the table never grows past the busiest window."""
    db.execute("""CREATE TABLE IF NOT EXISTS throttle(
        id INTEGER PRIMARY KEY AUTOINCREMENT, bucket TEXT NOT NULL, at TEXT NOT NULL DEFAULT (datetime('now')))""")
    db.execute("CREATE INDEX IF NOT EXISTS ix_throttle_bucket ON throttle(bucket, at)")
    db.commit()


def _migrate_59(db):
    """Schema 59: a broken page leaves a record the owner can see, with a count instead of one row per visit."""
    db.execute("""CREATE TABLE IF NOT EXISTS errors(
        id INTEGER PRIMARY KEY AUTOINCREMENT, fp TEXT NOT NULL, path TEXT, method TEXT, user_id INTEGER,
        msg TEXT, trace TEXT, hits INTEGER NOT NULL DEFAULT 1,
        first_at TEXT NOT NULL DEFAULT (datetime('now')), last_at TEXT NOT NULL DEFAULT (datetime('now')),
        notified_at TEXT, seen_at TEXT)""")
    db.execute("CREATE INDEX IF NOT EXISTS ix_errors_fp ON errors(fp)")
    db.commit()


def _migrate_58(db):
    """Schema 58: the Zoom and WhatsApp credentials stop sitting in the database in the clear. They are rewritten
    through the host key, and a host with no key keeps them as they are rather than locking the app out of them."""
    from . import secrets as SEC
    if not SEC.available():
        return
    for key in SEC.SECRET_KEYS:
        row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        if row and row[0] and not str(row[0]).startswith(SEC.PREFIX):
            db.execute("UPDATE settings SET value=? WHERE key=?", (SEC.encrypt(row[0]), key))
    db.commit()


def _migrate_57(db):
    """Schema 57: every user carries a session stamp. Changing a password, or pressing «sign out everywhere»,
    moves the stamp on, and every session holding the old one stops being accepted. Nothing else moves."""
    cols = [r[1] for r in db.execute("PRAGMA table_info(users)")]
    if "session_epoch" not in cols:
        db.execute("ALTER TABLE users ADD COLUMN session_epoch INTEGER NOT NULL DEFAULT 0")
    db.commit()


def _migrate_56(db):
    """Schema 56: a group's name reads the way he reads it — the level, its number inside that level, and the
    instructor: «A1 Low 1 — دينا أبو المجد». The name is written into groups.name so every list, table, dropdown,
    filter and export shows the same words; it is rewritten whenever the level, the dates or the instructor change."""
    rows = db.execute("""SELECT g.id, g.level_id, l.name_en lname, t.name tname FROM groups g
                         LEFT JOIN levels l ON l.id=g.level_id LEFT JOIN users t ON t.id=g.teacher_id
                         ORDER BY g.level_id, COALESCE(g.start_date,''), g.id""").fetchall()
    seen = {}
    for r in rows:
        seen[r["level_id"]] = seen.get(r["level_id"], 0) + 1
        head = ("%s %d" % (r["lname"], seen[r["level_id"]])) if r["lname"] else ("Group %d" % r["id"])
        name = (head + " — " + r["tname"]) if r["tname"] else head
        db.execute("UPDATE groups SET name=? WHERE id=? AND COALESCE(name,'')<>?", (name, r["id"], name))
    db.commit()


def _migrate_55(db):
    """Schema 55: how a student got into his group — by the system when his payment was confirmed (auto), by the
    office picking the group (manual), or by a group opened for him on the spot (new_group). Nothing moves."""
    cols = [r[1] for r in db.execute("PRAGMA table_info(enrollments)")]
    if "source" not in cols:
        db.execute("ALTER TABLE enrollments ADD COLUMN source TEXT")
    db.commit()


def _migrate_54(db):
    """Schema 54: the instructor-chat appointments keep their history. Until now the student row held one appointment
    and a new one overwrote it; now every appointment is a row of its own, and the one on the student row stays as the
    latest so nothing that reads it changes. The appointments already recorded are copied in, not moved."""
    db.execute("""CREATE TABLE IF NOT EXISTS student_appointments(
      id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL, at TEXT NOT NULL, teacher_id INTEGER,
      created_by INTEGER, created_at TEXT NOT NULL DEFAULT (datetime('now')))""")
    db.execute("CREATE INDEX IF NOT EXISTS ix_appt_student ON student_appointments(student_id, at)")
    for r in db.execute("""SELECT user_id, interview_when, interview_teacher_id FROM students
                           WHERE COALESCE(interview_when,'')<>''""").fetchall():
        db.execute("INSERT INTO student_appointments(student_id, at, teacher_id) VALUES(?,?,?)",
                   (r[0], r[1], r[2]))
    db.commit()


def _migrate_53(db):
    """Schema 53: the public site's own visit log, first-party and server-side. One row per page view carrying the
    visitor's own session id, so the dashboard can show visits, unique visitors, who actually reached the courses,
    and who left without creating an account. No third-party account is involved and no visitor is identified."""
    db.execute("""CREATE TABLE IF NOT EXISTS site_views(
      id INTEGER PRIMARY KEY, at TEXT NOT NULL, day TEXT NOT NULL, sid TEXT NOT NULL,
      path TEXT NOT NULL DEFAULT '', kind TEXT NOT NULL DEFAULT 'page', user_id INTEGER)""")
    db.execute("CREATE INDEX IF NOT EXISTS ix_site_views_day ON site_views(day, kind)")
    db.commit()


def _migrate_52(db):
    """Schema 52: the offers belong to a course. Each row is a fixed number of levels at its own price, with the old
    price beside it, and a group or private kind, so a course can sell "two levels" and "three levels" and a private
    row of its own. The rows that already exist go into the one course there is; no amount changes."""
    cols = [r[1] for r in db.execute("PRAGMA table_info(offers)")]
    for name, ddl in (("course_id", "INTEGER REFERENCES courses(id)"), ("old_price", "INTEGER"),
                      ("kind", "TEXT NOT NULL DEFAULT 'group'"), ("position", "INTEGER NOT NULL DEFAULT 0")):
        if name not in cols:
            db.execute("ALTER TABLE offers ADD COLUMN %s %s" % (name, ddl))
    row = db.execute("SELECT id FROM courses ORDER BY position, id LIMIT 1").fetchone()
    if row:
        db.execute("UPDATE offers SET course_id=? WHERE course_id IS NULL", (row[0],))
    # the rows already there say برايفت in their own label: their kind follows the label, and the order follows the id
    db.execute("UPDATE offers SET kind='private' WHERE label LIKE '%برايفت%' AND kind='group'")
    db.execute("UPDATE offers SET position=id WHERE position=0")
    db.commit()


def audit(user_id, action, detail="", db=None):
    ex("INSERT INTO audit(user_id,action,detail) VALUES(?,?,?)", (user_id, action, detail), db=db)


def _migrate_37(db):
    """Schema 37: the placement chat records which instructor will hold it, so the appointment can reach
    that instructor as well as the student. Empty on every student written before it."""
    cols = [r[1] for r in db.execute("PRAGMA table_info(students)")]
    if "interview_teacher_id" not in cols:
        db.execute("ALTER TABLE students ADD COLUMN interview_teacher_id INTEGER")
        db.commit()


def _migrate_38(db):
    """Schema 38: the status and the stage carry the same six words (حجز، زائر، استرد، دعوة، مؤجل، انتظار). The status
    column has a CHECK on the old five, and SQLite cannot alter a CHECK, so the table is rebuilt. A free session, which
    is no longer one of the six, becomes a booking so no student loses his row, and every stage value that is not one
    of the six is carried to the nearest of them: a booked or a re-levelled student is a booking, a student at the exam
    stage is waiting, and "last level" is no longer stored because the booking now proves it."""
    sql = db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='students'").fetchone()[0]
    if "'deferred'" not in sql:
        db.commit()
        db.execute("PRAGMA foreign_keys=OFF")
        # the stored text may quote the name ("students"), as the live database does
        new = sql.replace('CREATE TABLE "students"', "CREATE TABLE students_new", 1)
        if new == sql:
            new = sql.replace("CREATE TABLE students", "CREATE TABLE students_new", 1)
        new = re.sub(r"CHECK\s*\(status IN\s*\([^)]*\)\)",
                     "CHECK(status IN ('booking','visitor','refund','invite','deferred','waiting'))", new, count=1)
        db.executescript(new + ";")
        names = [r[1] for r in db.execute("PRAGMA table_info(students)")]
        cols_now = ", ".join('"%s"' % c for c in names)
        pick = []
        for c in names:
            if c == "status":
                pick.append("CASE WHEN status='free_session' THEN 'booking' ELSE status END")
            else:
                pick.append('"%s"' % c)
        db.execute("INSERT INTO students_new (%s) SELECT %s FROM students" % (cols_now, ", ".join(pick)))
        db.execute("DROP TABLE students")
        db.execute("ALTER TABLE students_new RENAME TO students")
        db.commit()
        db.execute("PRAGMA foreign_keys=ON")
    # a stage word that is not one of the six moves to the nearest of them, so nothing a student holds is dropped
    for old, new_tag in (("booked", "booking"), ("relevel", "booking"), ("exam", "waiting"), ("last_level", "")):
        db.execute("UPDATE students SET stage_tag=? WHERE stage_tag=?", (new_tag, old))
    db.commit()
