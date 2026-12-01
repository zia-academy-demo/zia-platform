"""First-run data: levels, placement test content, default settings, owner accounts. No demo data lives here."""
import json
import secrets

from werkzeug.security import generate_password_hash

from . import content as C
from .db import ex, q, set_setting, get_setting


def init_base(db):
    """Levels, placement questions and settings. Safe to run twice."""
    if not q("SELECT 1 FROM levels LIMIT 1", db=db, one=True):
        for n, code, en, ar, step in C.LEVELS:
            ex("INSERT INTO levels(number,name_en,name_ar,cefr,price,weeks,lectures,per_week) VALUES(?,?,?,?,?,?,?,?)",
               (n, en, ar, C.CEFR[step], C.LEVEL_PRICE, 5, 10, 2), db=db)
    if not q("SELECT 1 FROM placement_questions LIMIT 1", db=db, one=True):
        for step, text, opts, ans in C.GRAMMAR:
            ex("INSERT INTO placement_questions(section,step,text,options,answer) VALUES('grammar',?,?,?,?)", (step, text, json.dumps(opts), ans), db=db)
        for step, text, opts, ans in C.VOCAB:
            ex("INSERT INTO placement_questions(section,step,text,options,answer) VALUES('vocab',?,?,?,?)", (step, text, json.dumps(opts), ans), db=db)
        for section, items in (("reading", C.READING), ("listening", C.LISTENING)):
            for step, title, body, qs in items:
                pid = ex("INSERT INTO placement_passages(section,step,title,body) VALUES(?,?,?,?)", (section, step, title, body), db=db)
                for text, opts, ans in qs:
                    ex("INSERT INTO placement_questions(section,step,passage_id,text,options,answer) VALUES(?,?,?,?,?,?)",
                       (section, step, pid, text, json.dumps(opts), ans), db=db)
    for k, v in C.DEFAULT_SETTINGS.items():
        if get_setting(k, None, db=db) is None:
            set_setting(k, v, db=db)
    db.commit()


def make_password():
    """A strong temporary password: letters and digits only, easy to type on a phone."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(14))
        if any(c.isdigit() for c in pw) and any(c.isupper() for c in pw) and any(c.islower() for c in pw):
            return pw


def create_owner(db, name, email, password, must_change=True):
    email = email.strip().lower()
    if q("SELECT 1 FROM users WHERE email=?", (email,), one=True, db=db):
        raise ValueError("This email is already used.")
    return ex("INSERT INTO users(name,email,role,password_hash,must_change_password) VALUES(?,?,?,?,?)",
              (name, email, "owner", generate_password_hash(password), 1 if must_change else 0), db=db)


def has_owner(db):
    return bool(q("SELECT 1 FROM users WHERE role='owner' LIMIT 1", db=db, one=True))
