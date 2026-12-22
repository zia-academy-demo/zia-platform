"""Error alerting: a page that breaks leaves a record and reaches the owner, instead of only a traceback in a log
file nobody opens. This host cannot send mail, so the alarm is inside the app: a notification in the owner's bell
and a red card on the overview that stays until someone has looked.

The record is written on its own connection and committed at once, on purpose. The request that just broke may have
half-finished work in its own transaction, and committing that alongside the error would save a partial change."""
import hashlib
import traceback

from .db import connect


def fingerprint(exc, path):
    """The same fault in the same place is one row, not a row per visit: the type, the deepest frame that threw,
    and the page. A different page is a different fault."""
    tb = exc.__traceback__
    where = ""
    while tb is not None:
        where = "%s:%s" % (tb.tb_frame.f_code.co_filename.rsplit("/", 1)[-1], tb.tb_lineno)
        tb = tb.tb_next
    raw = "%s|%s|%s" % (type(exc).__name__, where, path)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def alert(db_path, exc, path, method="GET", user_id=None):
    """Counts the fault instead of repeating it, and notifies at most once every six hours for the same one, so a
    page that breaks on every visit cannot flood the bell or the table. Never raises: failing to report a failure
    must not turn one broken page into two."""
    try:
        fp = fingerprint(exc, path)
        msg = ("%s: %s" % (type(exc).__name__, exc))[:300]
        tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))[-2000:]
        db = connect(db_path)
        try:
            row = db.execute("SELECT id, notified_at FROM errors WHERE fp=?", (fp,)).fetchone()
            if row:
                db.execute("UPDATE errors SET hits=hits+1, last_at=datetime('now'), msg=?, trace=? WHERE id=?",
                           (msg, tb, row["id"]))
                new_id, notified = row["id"], row["notified_at"]
            else:
                cur = db.execute("INSERT INTO errors(fp,path,method,user_id,msg,trace) VALUES(?,?,?,?,?,?)",
                                 (fp, path[:300], method, user_id, msg, tb))
                new_id, notified = cur.lastrowid, None
            db.commit()
            quiet = db.execute("SELECT 1 FROM errors WHERE id=? AND notified_at IS NOT NULL"
                               " AND notified_at>datetime('now','-6 hours')", (new_id,)).fetchone()
            if quiet:
                return new_id
            from .services import notify_staff
            notify_staff(db, "error", "A page broke: %s", args=(path[:120],), link="/admin/errors")
            db.execute("UPDATE errors SET notified_at=datetime('now') WHERE id=?", (new_id,))
            db.commit()
            return new_id
        finally:
            db.close()
    except Exception:
        return None


def unseen(db):
    return db.execute("SELECT COUNT(*) c FROM errors WHERE seen_at IS NULL").fetchone()["c"]


def recent(db, limit=100):
    return db.execute("""SELECT e.*, u.name uname FROM errors e LEFT JOIN users u ON u.id=e.user_id
                         ORDER BY (e.seen_at IS NULL) DESC, e.last_at DESC LIMIT ?""", (limit,)).fetchall()


def mark_seen(db_path):
    db = connect(db_path)
    try:
        db.execute("UPDATE errors SET seen_at=datetime('now') WHERE seen_at IS NULL")
        db.commit()
    finally:
        db.close()
