"""TEST/SCREENSHOT ONLY. Never imported by the app. Fills a throwaway database with sample people."""
import json
from werkzeug.security import generate_password_hash
from zia import seed, services as S
from zia.db import ex, q

PW = "Test-pass-123"


def user(db, name, email, phone, role, **kw):
    uid = ex("INSERT INTO users(name,email,phone,role,password_hash,lang) VALUES(?,?,?,?,?,?)",
             (name, email, phone, role, generate_password_hash(PW), kw.get("lang", "ar")), db=db)
    if role == "student":
        ex("INSERT INTO students(user_id,course_type,mode,format) VALUES(?,?,?,?)", (uid, kw.get("ct", "general"), kw.get("mode", "online"), "group"), db=db)
    return uid


def fill(db):
    seed.create_owner(db, "Mousa Hamed", "mousa@test.local", PW, must_change=False)
    seed.create_owner(db, "Abeer Saeed", "abeer@test.local", PW, must_change=False)
    t = user(db, "Instructor Sara", "sara@test.local", "01000000001", "teacher")
    a = user(db, "Ahmed Ali", "ahmed@test.local", "01011111111", "student", ct="business")
    b = user(db, "Mona Hassan", "mona@test.local", "01022222222", "student", ct="kids", mode="offline")
    c = user(db, "Omar Khaled", None, "01033333333", "student")
    lv = {r["number"]: r["id"] for r in q("SELECT * FROM levels", db=db)}
    gid = S.create_group(db, "General B1 Low - Sat/Tue", lv[7], t, "online", [6, 1], "18:00", "19:30", 8, "2026-12-05", 2, "", "")
    qs = q("SELECT * FROM placement_questions", db=db)
    ans = {str(x["id"]): (x["answer"] if x["id"] % 3 else 0) for x in qs}
    S.save_placement(db, a, ans, "Hello. My name is Ahmed. I like to travel and learn English for work.")
    ex("UPDATE students SET level_id=?, stage='interviewed' WHERE user_id=?", (lv[7], a), db=db)
    S.add_student_to_group(db, a, gid, force=True)
    S.add_student_to_group(db, b, gid, force=True)
    S.save_placement(db, c, {str(x["id"]): x["answer"] for x in qs if x["step"] <= 2}, "I am student.")
    eid = ex("INSERT INTO exams(level_id,title,instructions) VALUES(?,?,?)", (lv[7], "B1 Low level exam", "Answer all questions."), db=db)
    ex("INSERT INTO exam_questions(exam_id,position,kind,text,options,answer,points) VALUES(?,?,?,?,?,?,?)", (eid, 1, "mcq", "She ___ to school every day.", json.dumps(["go", "goes", "going"]), 1, 1), db=db)
    ex("INSERT INTO exam_questions(exam_id,position,kind,text,options,answer,points) VALUES(?,?,?,?,?,?,?)", (eid, 2, "text", "Write 3 sentences about your weekend.", "[]", 0, 5), db=db)
    db.commit()
    return dict(group=gid, teacher=t, students=(a, b, c))
