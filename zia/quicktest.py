"""A short free test that ends with an approximate level, a lead and a line on the student's own file.

It is deliberately small: twelve questions from the academy's own question bank, no essay, no fee. It does not issue
a certificate and it does not decide a level for good: it says «المستوى التقريبي» and sends the person to the full
test at the branch, which is the one that decides. It runs inside the account, because the account is what keeps the
name, the number and the result together for the follow-up. One account, one lead: a retake updates the note on the
lead that is already there instead of adding a second person to the queue.
"""
import json
import re

COUNT = 12
PHONE_RE = re.compile(r"^(?:\+?20|0)?1[0125][0-9]{8}$")


def phone_ok(raw):
    digits = re.sub(r"[^0-9+]", "", raw or "")
    digits = digits.replace("+20", "0", 1) if digits.startswith("+20") else digits
    if digits.startswith("0020"):
        digits = "0" + digits[4:]
    return bool(PHONE_RE.match(digits))


def clean_phone(raw):
    digits = re.sub(r"[^0-9+]", "", raw or "")
    if digits.startswith("+20"):
        digits = "0" + digits[3:]
    elif digits.startswith("0020"):
        digits = "0" + digits[4:]
    return digits


def questions(db):
    """Twelve questions spread across the bank, so a lucky guess on the easy ones cannot pass for a level."""
    from .db import q
    rows = q("""SELECT id, section, text, options, answer FROM placement_questions
                WHERE active=1 AND COALESCE(passage_id, 0)=0 AND COALESCE(options, '')!=''
                ORDER BY id""", db=db)
    if len(rows) <= COUNT:
        return [dict(r, options=json.loads(r["options"])) for r in rows]
    step = len(rows) / float(COUNT)
    picked = [rows[int(i * step)] for i in range(COUNT)]
    return [dict(r, options=json.loads(r["options"])) for r in picked]


def score(db, answers, qs):
    """How many are right. Answers arrive as {question id: chosen index}."""
    right = 0
    for x in qs:
        try:
            if int(answers.get(str(x["id"]), -1)) == int(x["answer"]):
                right += 1
        except (TypeError, ValueError):
            pass
    return right


def estimate(db, right):
    """The approximate level, from the number of right answers, as a level number out of the academy's own ladder."""
    from .db import q
    levels = q("SELECT number, name_en, cefr FROM levels WHERE active=1 ORDER BY number", db=db)
    if not levels:
        return None
    n = len(levels)
    # no answer right still starts at the first level; every level takes an equal slice of the twelve
    idx = min(n - 1, max(0, int(right * n / float(COUNT))))
    lv = levels[idx]
    return {"number": lv["number"], "name": lv["name_en"], "cefr": lv["cefr"], "of": n}


def save_lead(db, name, phone, level, right, student_id=None):
    """The lead, with the estimate in its note so the caller reads it before he dials. One lead per account."""
    from .db import q, ex
    from . import sales as SL
    owner = q("SELECT id FROM users WHERE active=1 AND role IN ('sales','ops','admin') ORDER BY role='sales' DESC, id LIMIT 1",
              one=True, db=db)
    note = "اختبار أونلاين: المستوى التقريبي %s (%d من %d)" % (level["name"] if level else "—", right, COUNT)
    if student_id:
        row = q("SELECT id FROM leads WHERE student_id=?", (student_id,), one=True, db=db)
        if row:
            ex("UPDATE leads SET note=?, updated_at=datetime('now') WHERE id=?", (note, row["id"]), db=db)
            ex("INSERT INTO lead_events(lead_id,stage,note,by_user) VALUES(?,?,?,?)",
               (row["id"], "lead", note[:200], None), db=db)
            return row["id"]
    lid = SL.add_lead(db, name, phone, "اختبار أونلاين", owner["id"] if owner else None, note=note,
                      user_id=student_id)
    if student_id:
        ex("UPDATE leads SET student_id=? WHERE id=?", (student_id, lid), db=db)
    return lid


def note_on_file(db, user_id, level, right):
    """The same result on the student's own file, so his page shows it without opening the queue."""
    from .db import q, ex
    line = "اختبار تحديد المستوى الأونلاين: %s (%d من %d)" % (level["name"] if level else "—", right, COUNT)
    row = q("SELECT notes FROM students WHERE user_id=?", (user_id,), one=True, db=db)
    if row is None:
        return
    old = (row["notes"] or "").strip()
    if line in old:
        return
    ex("UPDATE students SET notes=? WHERE user_id=?", ((old + "\n" + line).strip()[:4000], user_id), db=db)
