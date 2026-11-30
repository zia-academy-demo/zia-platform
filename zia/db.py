"""SQLite helpers and schema for Zia Academy."""
import os
import sqlite3
from flask import g, current_app

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE, phone TEXT DEFAULT '',
  role TEXT NOT NULL CHECK(role IN ('admin','teacher','student','management')),
  password_hash TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, lang TEXT NOT NULL DEFAULT 'ar',
  telegram_chat_id TEXT DEFAULT '', telegram_code TEXT DEFAULT '', must_change_password INTEGER DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS levels(
  id INTEGER PRIMARY KEY, number INTEGER NOT NULL UNIQUE, name_en TEXT NOT NULL, name_ar TEXT NOT NULL,
  price INTEGER NOT NULL DEFAULT 0, weeks INTEGER NOT NULL DEFAULT 5, lectures INTEGER NOT NULL DEFAULT 10,
  per_week INTEGER NOT NULL DEFAULT 2);
CREATE TABLE IF NOT EXISTS students(
  user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  level_id INTEGER REFERENCES levels(id), placement_score INTEGER, notes TEXT DEFAULT '',
  status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','paused','left')));
CREATE TABLE IF NOT EXISTS groups(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, level_id INTEGER NOT NULL REFERENCES levels(id),
  teacher_id INTEGER REFERENCES users(id), mode TEXT NOT NULL DEFAULT 'offline' CHECK(mode IN ('online','offline')),
  days TEXT NOT NULL, start_time TEXT NOT NULL, end_time TEXT NOT NULL, capacity INTEGER NOT NULL DEFAULT 8,
  min_students INTEGER NOT NULL DEFAULT 4, status TEXT NOT NULL DEFAULT 'forming' CHECK(status IN ('forming','active','completed','cancelled')),
  start_date TEXT NOT NULL, location TEXT DEFAULT '', online_link TEXT DEFAULT '', created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS sessions(
  id INTEGER PRIMARY KEY, group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
  number INTEGER NOT NULL, date TEXT NOT NULL, start_time TEXT NOT NULL, end_time TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'scheduled' CHECK(status IN ('scheduled','held','cancelled')), UNIQUE(group_id, number));
CREATE TABLE IF NOT EXISTS enrollments(
  id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  level_id INTEGER NOT NULL REFERENCES levels(id), group_id INTEGER REFERENCES groups(id) ON DELETE SET NULL,
  status TEXT NOT NULL DEFAULT 'pending_payment' CHECK(status IN ('pending_payment','waitlist','active','completed','dropped')),
  created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS payments(
  id INTEGER PRIMARY KEY, enrollment_id INTEGER REFERENCES enrollments(id) ON DELETE SET NULL,
  student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, amount INTEGER NOT NULL,
  method TEXT NOT NULL CHECK(method IN ('cash','instapay','wallet')),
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
  teacher_id INTEGER NOT NULL REFERENCES users(id), mode TEXT NOT NULL DEFAULT 'offline',
  date TEXT NOT NULL, start_time TEXT NOT NULL, end_time TEXT NOT NULL, price INTEGER NOT NULL DEFAULT 0,
  paid INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'scheduled', note TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS placement_questions(
  id INTEGER PRIMARY KEY, band INTEGER NOT NULL, text TEXT NOT NULL, options TEXT NOT NULL,
  answer INTEGER NOT NULL, active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS placement_attempts(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, phone TEXT NOT NULL, answers TEXT NOT NULL, correct INTEGER NOT NULL,
  total INTEGER NOT NULL, suggested_level INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'new',
  student_id INTEGER REFERENCES users(id), created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS followups(
  id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  kind TEXT NOT NULL CHECK(kind IN ('absence','unpaid','renewal','placement','manual')),
  status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','contacted','resolved')),
  note TEXT DEFAULT '', last_contact_at TEXT, next_action_at TEXT, created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT (datetime('now')), resolved_at TEXT);
CREATE TABLE IF NOT EXISTS followup_log(
  id INTEGER PRIMARY KEY, followup_id INTEGER NOT NULL REFERENCES followups(id) ON DELETE CASCADE,
  channel TEXT NOT NULL DEFAULT 'whatsapp', note TEXT NOT NULL, user_id INTEGER REFERENCES users(id),
  at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS messages(
  id INTEGER PRIMARY KEY, student_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
  channel TEXT NOT NULL DEFAULT 'telegram', kind TEXT NOT NULL, body TEXT NOT NULL, dedupe TEXT,
  status TEXT NOT NULL DEFAULT 'queued', error TEXT DEFAULT '', created_at TEXT NOT NULL DEFAULT (datetime('now')),
  sent_at TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS msg_dedupe ON messages(student_id, dedupe) WHERE dedupe IS NOT NULL;
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS login_attempts(id INTEGER PRIMARY KEY, email TEXT, ip TEXT, at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, user_id INTEGER, action TEXT NOT NULL, detail TEXT DEFAULT '',
  at TEXT NOT NULL DEFAULT (datetime('now')));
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
    db.executescript(SCHEMA)
    db.commit()


def q(sql, args=(), one=False, db=None):
    db = db or get_db()
    cur = db.execute(sql, args)
    rows = cur.fetchall()
    return (rows[0] if rows else None) if one else rows


def ex(sql, args=(), db=None):
    db = db or get_db()
    cur = db.execute(sql, args)
    return cur.lastrowid


def get_setting(key, default="", db=None):
    r = q("SELECT value FROM settings WHERE key=?", (key,), one=True, db=db)
    return r["value"] if r else default


def set_setting(key, value, db=None):
    ex("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value), db=db)


def audit(user_id, action, detail="", db=None):
    ex("INSERT INTO audit(user_id,action,detail) VALUES(?,?,?)", (user_id, action, detail), db=db)
