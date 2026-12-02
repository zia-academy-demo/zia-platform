"""Remove the demo seed data in one go.

Every demo row is tagged: demo students have @demo.ziaacademy.com emails, and the
`demo_seed` setting lists the group ids, user ids and the extra row ids the seed
created (quiz questions, level exams, notifications, follow-ups, lectures).
Staff accounts, the real levels, the placement test and the settings are never touched.
"""
import json

from .db import ex, get_setting, q, set_setting

DEMO_DOMAIN = 'demo.ziaacademy.com'
TAG_TABLES = ('quiz_questions', 'exams', 'followups', 'messages', 'intro_requests', 'free_lectures', 'audit')


def wipe(db):
    raw = get_setting('demo_seed', '', db=db)
    groups, users, rows = [], [], {}
    if raw:
        try:
            info = json.loads(raw)
            groups = info.get('groups') or []
            users = info.get('users') or []
            rows = info.get('rows') or {}
        except ValueError:
            groups, users, rows = [], [], {}
    for gid in groups:
        ex('DELETE FROM groups WHERE id=?', (gid,), db=db)
    ids = {r['id'] for r in q('SELECT id FROM users WHERE email LIKE ?', ('%@' + DEMO_DOMAIN,), db=db)} | set(users)
    for uid in ids:
        ex('DELETE FROM users WHERE id=?', (uid,), db=db)
    for table in TAG_TABLES:
        for rid in rows.get(table) or []:
            ex('DELETE FROM %s WHERE id=?' % table, (rid,), db=db)
    ex("DELETE FROM free_lectures WHERE url LIKE 'https://example.com/zia/%'", db=db)
    ex("DELETE FROM exam_questions WHERE exam_id NOT IN (SELECT id FROM exams)", db=db)
    set_setting('demo_seed', '', db=db)
    db.commit()
    return {'groups': len(groups), 'users': len(ids),
            'rows': {t: len(rows.get(t) or []) for t in TAG_TABLES}}
