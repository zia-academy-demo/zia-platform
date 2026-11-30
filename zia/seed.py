"""Initial data (levels, placement questions, first admin) and optional demo data."""
import json
import random
import secrets
from datetime import timedelta

from werkzeug.security import generate_password_hash

from . import services as S
from .db import ex, q, set_setting

DEMO_PASSWORD = "ZiaDemo#2026"

# (band, question, [options], correct index). Two questions per level band, easy -> hard.
QUESTIONS = [
    (1, "She ___ a teacher.", ["am", "is", "are", "be"], 1),
    (1, "What ___ your name?", ["is", "are", "do", "does"], 0),
    (2, "I ___ coffee every morning.", ["drinks", "drink", "drinking", "am drink"], 1),
    (2, "There ___ two books on the table.", ["is", "am", "are", "be"], 2),
    (3, "Yesterday we ___ to the cinema.", ["go", "goes", "went", "gone"], 2),
    (3, "How ___ water do you drink a day?", ["many", "much", "few", "a lot"], 1),
    (4, "I ___ my homework when you called.", ["do", "was doing", "have done", "does"], 1),
    (4, "He is taller ___ his brother.", ["that", "then", "than", "as"], 2),
    (5, "If it rains tomorrow, we ___ at home.", ["stay", "stayed", "will stay", "would stay"], 2),
    (5, "I have lived in Mansoura ___ 2015.", ["for", "since", "from", "during"], 1),
    (6, "The report ___ by the manager yesterday.", ["wrote", "was written", "has wrote", "is writing"], 1),
    (6, "She asked me where ___.", ["do I live", "I lived", "did I live", "I live is"], 1),
    (7, "If I ___ more time, I would learn another language.", ["have", "had", "will have", "would have"], 1),
    (7, "He suggested ___ the meeting to Sunday.", ["to move", "moving", "move", "moved"], 1),
    (8, "By next year, she ___ her degree.", ["will finish", "will have finished", "finishes", "is finishing"], 1),
    (8, "I wish I ___ harder when I was at school.", ["studied", "had studied", "have studied", "would study"], 1),
    (9, "Not only ___ late, but he also forgot the documents.", ["he arrived", "did he arrive", "he did arrive", "arrived he"], 1),
    (9, "The company is looking to ___ its costs.", ["cut down on", "cut in", "cut off", "cut across"], 0),
    (10, "Had I known about the delay, I ___ earlier.", ["would leave", "would have left", "had left", "left"], 1),
    (10, "The new law will come into ___ next month.", ["effect", "affect", "effort", "efficient"], 0),
    (11, "Hardly ___ the building when the alarm went off.", ["we had entered", "had we entered", "we entered", "did we enter"], 1),
    (11, "His argument was convincing, ___ the evidence was weak.", ["albeit", "whereas not", "despite of", "in spite"], 0),
    (12, "The politician's remarks were deemed ___, causing public outrage.", ["innocuous", "inflammatory", "ubiquitous", "ephemeral"], 1),
    (12, "She is known for her ___ attention to detail.", ["meticulous", "meticulously", "meticulosity", "meticule"], 0),
]


def init_base(db, admin_email="admin@zia.local", admin_password=None):
    """Levels, placement questions and the first admin. Safe to run twice."""
    if not q("SELECT 1 FROM levels LIMIT 1", db=db, one=True):
        for n in range(1, S.LEVELS + 1):
            ex("INSERT INTO levels(number,name_en,name_ar,price,weeks,lectures,per_week) VALUES(?,?,?,?,?,?,?)",
               (n, "Level %d" % n, "المستوى %d" % n, 2850 + 150 * (n - 1), S.WEEKS, S.LECTURES, S.PER_WEEK), db=db)
    if not q("SELECT 1 FROM placement_questions LIMIT 1", db=db, one=True):
        for band, text, opts, ans in QUESTIONS:
            ex("INSERT INTO placement_questions(band,text,options,answer) VALUES(?,?,?,?)", (band, text, json.dumps(opts), ans), db=db)
    created = None
    if not q("SELECT 1 FROM users WHERE role='admin' LIMIT 1", db=db, one=True):
        pw = admin_password or secrets.token_urlsafe(9)
        ex("INSERT INTO users(name,email,role,password_hash,must_change_password) VALUES(?,?,?,?,1)",
           ("Academy Admin", admin_email, "admin", generate_password_hash(pw)), db=db)
        created = (admin_email, pw)
    db.commit()
    return created


def demo(db):
    """Fake people and classes so every screen has something in it. NOT for production."""
    if q("SELECT 1 FROM users WHERE email='teacher1@zia-demo.test'", db=db, one=True):
        return False
    rnd = random.Random(7)
    ph = generate_password_hash(DEMO_PASSWORD)
    t0 = S.today()

    def user(name, email, role, phone=""):
        return ex("INSERT INTO users(name,email,phone,role,password_hash) VALUES(?,?,?,?,?)", (name, email, phone, role, ph), db=db)

    ex("UPDATE users SET password_hash=?, must_change_password=0, email='admin@zia-demo.test' WHERE role='admin'", (ph,), db=db)
    teachers = [user("Mariam Adel", "teacher1@zia-demo.test", "teacher", "01010000001"),
                user("Ahmed El-Sayed", "teacher2@zia-demo.test", "teacher", "01010000002"),
                user("Omar Mostafa", "teacher3@zia-demo.test", "teacher", "01010000003")]
    user("Hesham Zaki", "management@zia-demo.test", "management", "01010000009")
    names = ["Youssef Ahmed", "Farida Mahmoud", "Mohamed Hassan", "Menna Tarek", "Ahmed Khaled", "Aya Mostafa", "Omar Adel", "Nada Samir",
             "Salma Hany", "Mahmoud Ibrahim", "Hana Ashraf", "Karim Wael", "Habiba Essam", "Amr Mohamed", "Dina Sherif", "Mostafa Saad",
             "Rahma Nabil", "Ali Hossam", "Nour Ahmed", "Yasmin Fathy", "Hassan Emad", "Malak Ayman", "Taha Farouk", "Basma Gamal"]
    lv = {r["number"]: r["id"] for r in q("SELECT * FROM levels", db=db)}
    students = []
    for i, n in enumerate(names):
        email = "student%d@zia-demo.test" % (i + 1)
        uid = user(n, email, "student", "0101234%04d" % i)
        ex("INSERT INTO students(user_id,level_id) VALUES(?,?)", (uid, lv[1]), db=db)
        students.append(uid)
    # (name, level, teacher, mode, days, start, end, start offset in days, first student idx, count)
    plan = [("Level 1 · Sun/Tue Evening", 1, 0, "offline", [6, 1], "18:00", "19:30", -12, 0, 6),
            ("Level 3 · Mon/Wed Evening", 3, 1, "offline", [0, 2], "19:00", "20:30", -8, 6, 5),
            ("Level 5 · Fri/Sat Online", 5, 2, "online", [4, 5], "14:00", "15:30", 5, 11, 3),
            ("Level 2 · Sun/Tue Morning", 2, 0, "offline", [6, 1], "10:00", "11:30", 9, 14, 2)]
    gids = []
    for name, level, ti, mode, days, st, en, off, first, cnt in plan:
        gid = S.create_group(db, name, lv[level], teachers[ti], mode, days, st, en, 8,
                             (t0 + timedelta(days=off)).isoformat(), 4,
                             "Mansoura branch" if mode == "offline" else "", "https://meet.example.com/zia" if mode == "online" else "")
        gids.append(gid)
        for sid in students[first:first + cnt]:
            ex("UPDATE students SET level_id=? WHERE user_id=?", (lv[level], sid), db=db)
            eid = S.enroll(db, sid, lv[level])
            price = q("SELECT price FROM levels WHERE id=?", (lv[level],), one=True, db=db)["price"]
            S.add_payment(db, sid, eid, price, rnd.choice(S.METHODS), "approved", "", "", None, (t0 - timedelta(days=rnd.randint(8, 20))).isoformat())
    # started groups: sessions in the past are held, with attendance
    for gid in gids[:2]:
        ex("UPDATE groups SET status='active' WHERE id=?", (gid,), db=db)
        sess = q("SELECT * FROM sessions WHERE group_id=? AND date<? ORDER BY number", (gid, t0.isoformat()), db=db)
        for s in sess:
            ex("UPDATE sessions SET status='held' WHERE id=?", (s["id"],), db=db)
            for m in S.members(db, gid):
                miss = (m["name"] in ("Youssef Ahmed", "Mohamed Hassan")) or rnd.random() < 0.08  # a few absences on purpose
                ex("INSERT INTO attendance(session_id,student_id,status,marked_by) VALUES(?,?,?,?)",
                   (s["id"], m["id"], "absent" if miss else rnd.choice(["present", "present", "present", "late"]), teachers[0]), db=db)
    # waitlist (paid, no seat at level 7) and unpaid students
    for idx in (18, 19):
        ex("UPDATE students SET level_id=? WHERE user_id=?", (lv[7], students[idx]), db=db)
        eid = S.enroll(db, students[idx], lv[7])
        S.add_payment(db, students[idx], eid, 3750, "instapay", "approved", "IP%d" % (1000 + idx), "", None, t0.isoformat())
    for idx in (20, 21):
        S.enroll(db, students[idx], lv[1])
    eid = S.enroll(db, students[22], lv[1])
    S.add_payment(db, students[22], eid, 2850, "instapay", "pending", "IP7781", "", None, t0.isoformat())
    # older revenue for the chart
    for mo in range(1, 6):
        base = (t0.replace(day=1) - timedelta(days=30 * mo))
        for k in range(4 + mo % 3):
            ex("INSERT INTO payments(student_id,amount,method,status,paid_at,note) VALUES(?,?,?,?,?,?)",
               (rnd.choice(students), rnd.choice([2850, 3150, 3300, 3450]), rnd.choice(S.METHODS), "approved", base.replace(day=3 + k * 5).isoformat(), "history"), db=db)
    for i, (sid, tid, mode, off, price, paid) in enumerate([(students[0], teachers[0], "online", 1, 650, 0), (students[1], teachers[1], "offline", 2, 750, 1), (students[5], teachers[0], "offline", 4, 850, 1)]):
        ex("INSERT INTO private_sessions(student_id,teacher_id,mode,date,start_time,end_time,price,paid) VALUES(?,?,?,?,?,?,?,?)",
           (sid, tid, mode, (t0 + timedelta(days=off)).isoformat(), "16:00", "17:00", price, paid), db=db)
    for title, kind, num in [("Practice workbook (Unit 1)", "pdf", 1), ("Listening practice", "audio", 1), ("Session 1 recording", "video", 1)]:
        ex("INSERT INTO materials(group_id,session_number,title,kind,url,uploaded_by) VALUES(?,?,?,?,?,?)",
           (gids[0], num, title, kind, "https://example.com/zia/" + title.split()[0].lower(), teachers[0]), db=db)
    for nm, ph_, c, tot, lvl_ in [("Sara Walid", "01099990001", 9, 24, 4), ("Ibrahim Samy", "01099990002", 3, 24, 2)]:
        ex("INSERT INTO placement_attempts(name,phone,answers,correct,total,suggested_level) VALUES(?,?,?,?,?,?)", (nm, ph_, "{}", c, tot, lvl_), db=db)
    S.run_checks(db)
    db.commit()
    return True
