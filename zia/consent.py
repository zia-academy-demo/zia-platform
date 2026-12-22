"""The terms a visitor agrees to when he makes an account: one text, one version, and a record of who agreed.

The text itself lives in the terms page (templates/public/terms.html), and this module keeps the version stamp and
the record. A new version is a new date here; an old agreement keeps pointing at the version it was made on.
"""

TERMS_VERSION = "1.2"
TERMS_DATE = "19 ديسمبر 2026"


def record(db, user_id, ip="", ua="", text=""):
    """Write the agreement of one account to the current version of the terms, with the words he ticked."""
    from .db import ex
    ex("INSERT INTO consents(user_id,version,text,ip,ua) VALUES(?,?,?,?,?)",
       (user_id, TERMS_VERSION, (text or "")[:2000], (ip or "")[:60], (ua or "")[:200]), db=db)


def label(lang="ar"):
    """The sentence a visitor ticks, as it reads in his language: the line and the two under it."""
    from .i18n import tr
    return " ".join(tr(lang, k) for k in (
        "I agree to", "the terms and conditions of ZIA Academy",
        "ZIA Academy's team may contact me by phone and send me messages on WhatsApp.",
        'You can send the word "stop" at any time when you do not want to receive any WhatsApp messages.'))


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
