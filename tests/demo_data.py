"""TEST/SCREENSHOT ONLY. Never imported by the app. Fills a throwaway database with sample people."""
import json
import secrets

from werkzeug.security import generate_password_hash
from zia import seed, services as S
from zia.db import ex, q

PW = secrets.token_urlsafe(9)  # generated per run, never a real password


def user(db, name, email, phone, role, **kw):
    uid = ex("INSERT INTO users(name,email,phone,role,password_hash,lang) VALUES(?,?,?,?,?,?)",
             (name, email, phone, role, generate_password_hash(PW), kw.get("lang", "ar")), db=db)
    if role == "student":
        ex("INSERT INTO students(user_id,course_type,mode,format) VALUES(?,?,?,?)", (uid, kw.get("ct", "general"), kw.get("mode", "online"), "group"), db=db)
    return uid


def fill(db):
    seed.create_owner(db, "Academy Owner", "owner@test.local", PW, must_change=False)
    seed.create_owner(db, "Second Owner", "owner2@test.local", PW, must_change=False)
    t = user(db, "Instructor Sara", "sara@test.local", "01000000001", "teacher")
    a = user(db, "Ahmed Ali", "ahmed@test.local", "01011111111", "student", ct="business")
    b = user(db, "Mona Hassan", "mona@test.local", "01022222222", "student", ct="kids", mode="offline")
    c = user(db, "Omar Khaled", None, "01033333333", "student")
    lv = {r["number"]: r["id"] for r in q("SELECT * FROM levels", db=db)}
    gid = S.create_group(db, "General B1 Low - Sun/Wed", lv[7], t, "online", [6, 2], "18:00", "19:30", 8, "2026-12-06", 2, "", "")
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
    info = dict(group=gid, teacher=t, students=(a, b, c))
    fill_r3(db, info, lv)
    db.commit()
    return info


def fill_r3(db, info, lv=None):
    """Round-3 sample data: free lectures, an intro meeting, session material with a quiz, and score sheets."""
    lv = lv or {r["number"]: r["id"] for r in q("SELECT * FROM levels", db=db)}
    gid, t = info["group"], info["teacher"]
    a, b, c = info["students"]
    ex("INSERT INTO free_lectures(title,url,position) VALUES(?,?,?)", ("Lecture 1: How the levels work", "https://www.youtube.com/watch?v=ysz5S6PUM-U", 1), db=db)
    ex("INSERT INTO free_lectures(title,url,position) VALUES(?,?,?)", ("Lecture 2: How to study at home", "https://www.youtube.com/watch?v=aqz-KE-bpKQ", 2), db=db)
    ex("INSERT INTO intro_requests(student_id,slots,status,instructor_id,chosen) VALUES(?,?,?,?,?)",
       (c, json.dumps(["2026-12-08 18:00", "2026-12-09 19:00", "2026-12-10 20:00"]), "assigned", t, "2026-12-08 18:00"), db=db)
    ex("INSERT INTO intro_requests(student_id,slots,status) VALUES(?,?,?)",
       (b, json.dumps(["2026-12-11 17:00", "2026-12-12 18:30", "2026-12-13 19:00"]), "requested"), db=db)
    qs = [("mcq", "Choose the correct sentence.", ["She goes to school every day.", "She go to school every day.", "She going to school every day."], 0, 4),
          ("listening", "Listen and choose what you hear.", ["I have a meeting at nine.", "I have a cat at home.", "I had a meal at night."], 0, 4),
          ("writing", "Write four sentences about your last holiday.", [], 0, 6),
          ("speaking", "Record yourself describing your family in one minute.", [], 0, 6)]
    for i, (k, txt, opts, ans, pts) in enumerate(qs, 1):
        ex("INSERT INTO quiz_questions(level_id,session_number,position,kind,text,options,answer,points) VALUES(?,?,?,?,?,?,?,?)",
           (lv[7], 1, i, k, txt, json.dumps(opts), ans, pts), db=db)
    s1 = q("SELECT id FROM sessions WHERE group_id=? ORDER BY number LIMIT 1", (gid,), one=True, db=db)["id"]
    ex("INSERT INTO session_material(session_id,recording_url,material_url,task_released,released_at) VALUES(?,?,?,1,datetime('now'))",
       (s1, "https://zoom.us/rec/share/demo-session-1", "https://drive.google.com/file/d/demo-slides/view"), db=db)
    # attendance: Ahmed present in every session, Mona absent once
    for i, s in enumerate(q("SELECT id FROM sessions WHERE group_id=? ORDER BY number", (gid,), db=db)):
        ex("INSERT INTO attendance(session_id,student_id,status,marked_by) VALUES(?,?,?,?)", (s["id"], a, "present", t), db=db)
        ex("INSERT INTO attendance(session_id,student_id,status,marked_by) VALUES(?,?,?,?)", (s["id"], b, "absent" if i == 1 else "present", t), db=db)
    ex("INSERT INTO score_sheets(student_id,group_id,commitment,interaction,home_tracker,presentation) VALUES(?,?,?,?,?,?)", (a, gid, 10, 9, 8, 14), db=db)
    ex("INSERT INTO score_sheets(student_id,group_id,commitment,interaction,home_tracker,presentation) VALUES(?,?,?,?,?,?)", (b, gid, 7, 6, 5, 10), db=db)
    # Ahmed answered the session quiz: auto parts right, writing/speaking waiting for the instructor
    ans = {x["id"]: x for x in q("SELECT * FROM quiz_questions WHERE level_id=? AND session_number=1", (lv[7],), db=db)}
    for x in ans.values():
        if x["kind"] == "mcq":
            ex("INSERT INTO quiz_answers(question_id,student_id,session_id,choice,points,graded) VALUES(?,?,?,?,?,1)", (x["id"], a, s1, x["answer"], x["points"]), db=db)
        elif x["kind"] == "listening":
            ex("INSERT INTO quiz_answers(question_id,student_id,session_id,choice,points,graded) VALUES(?,?,?,?,?,1)", (x["id"], a, s1, 2, 0), db=db)
        elif x["kind"] == "writing":
            ex("INSERT INTO quiz_answers(question_id,student_id,session_id,text,graded) VALUES(?,?,?,?,0)",
               (x["id"], a, s1, "Last summer I went to Marsa Matruh with my family. We stayed in a small hotel near the sea. I swam every morning and read two books. The weather was hot but the water was perfect."), db=db)
        else:
            ex("INSERT INTO quiz_answers(question_id,student_id,session_id,audio,graded) VALUES(?,?,?,?,0)", (x["id"], a, s1, ""), db=db)
    # Ahmed's written exam for the last session: 30 of 37
    last = q("SELECT id FROM sessions WHERE group_id=? ORDER BY number DESC LIMIT 1", (gid,), one=True, db=db)["id"]
    ex("INSERT INTO exam_attempts(session_id,student_id,answers,score,max_score,needs_review,manual_score) VALUES(?,?,?,?,?,0,?)",
       (last, a, "{}", 30, 37, 30), db=db)
    db.commit()
