"""The terms a visitor agrees to when he makes an account: one text, one version, and a record of who agreed.

The text itself lives in the terms page (templates/public/terms.html), and this module keeps the version stamp and
the record. A new version is a new date here; an old agreement keeps pointing at the version it was made on.
"""

TERMS_VERSION = "1.0"
TERMS_DATE = "19 ديسمبر 2026"


def record(db, user_id, ip="", ua=""):
    """Write the agreement of one account to the current version of the terms."""
    from .db import ex
    ex("INSERT INTO consents(user_id,version,ip,ua) VALUES(?,?,?,?)",
       (user_id, TERMS_VERSION, (ip or "")[:60], (ua or "")[:200]), db=db)


def rows(db, limit=300):
    """Who agreed, when, and to which version, newest first."""
    from .db import q
    return q("""SELECT c.*, u.name uname, u.phone uphone, u.email uemail, u.role urole
                FROM consents c LEFT JOIN users u ON u.id=c.user_id
                ORDER BY c.id DESC LIMIT ?""", (limit,), db=db)


def count(db):
    from .db import q
    r = q("SELECT COUNT(*) c FROM consents", db=db, one=True)
    return r["c"] if r else 0
