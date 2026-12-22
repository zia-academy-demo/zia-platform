"""A forgotten password, handed back without a phone bill.

The academy's host cannot send mail and there is no SMS gateway, so the code is minted here and a person on the desk
sends it on WhatsApp with one press. The code lives thirty minutes, works once, and stops working after five wrong
tries. Nothing here tells a stranger whether a number is registered: the same sentence comes back either way.
"""
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import quote
from zoneinfo import ZoneInfo

from flask import g, redirect, render_template, request, url_for
from werkzeug.security import generate_password_hash

from . import services as S
from .db import audit, ex, q

CAIRO = ZoneInfo("Africa/Cairo")
LIFE_MINUTES = 30
MAX_TRIES = 5
ROLES = ("owner", "admin", "ops")


def now_utc():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def fresh_code():
    return "%06d" % secrets.randbelow(1000000)


def find_person(db, term):
    """The account behind what the person typed: the email on it, or the mobile number however he writes it, with a
    country code, with spaces, or with the leading zero the office drops."""
    term = (term or "").strip()
    if not term:
        return None
    if "@" in term:
        return q("SELECT * FROM users WHERE active=1 AND role='student' AND lower(email)=?",
                 (term.lower(),), one=True, db=db)
    digits = "".join(ch for ch in term if ch.isdigit())
    if len(digits) < 8:
        return None
    tail = digits[-9:]
    for r in q("SELECT * FROM users WHERE active=1 AND role='student' AND phone<>''", db=db):
        got = S.norm_phone(r["phone"]) or ""
        if got and (got == digits or got.endswith(tail)):
            return r
    return None


def open_request(db, user_id):
    """The one request that is still worth something: not used, not expired, and not out of tries."""
    return q("""SELECT * FROM password_resets WHERE user_id=? AND used_at IS NULL AND expires_at>?
                ORDER BY id DESC LIMIT 1""", (user_id, now_utc().strftime("%Y-%m-%d %H:%M:%S")), one=True, db=db)


def wa_link(phone, code):
    """The message the desk sends, ready to go, so the code never has to be typed by hand."""
    digits = "".join(ch for ch in (S.norm_phone(phone) or "") if ch.isdigit())
    body = ("كود استعادة كلمة السر في ZIA Academy: %s\n"
            "الكود صالح %d دقيقة ويشتغل مرة واحدة. لو مش انت اللي طلبته، اتجاهل الرسالة." % (code, LIFE_MINUTES))
    return "https://wa.me/%s?text=%s" % (digits, quote(body))


def register_reset(app, ns):
    need = ns.need

    @app.route("/forgot", methods=["GET", "POST"])
    def forgot_password():
        """Where a person says who he is. The answer is the same whether the number is registered or not."""
        if request.method == "POST":
            db = ns.get_db()
            who = ns.clean(request.form.get("who"), 80)
            person = find_person(db, who)
            if person:
                ex("""UPDATE password_resets SET used_at=? WHERE user_id=? AND used_at IS NULL""",
                   (now_utc().strftime("%Y-%m-%d %H:%M:%S"), person["id"]), db=db)
                ex("""INSERT INTO password_resets(user_id, code, expires_at, asked_by)
                      VALUES(?,?,?,?)""",
                   (person["id"], fresh_code(),
                    (now_utc() + timedelta(minutes=LIFE_MINUTES)).strftime("%Y-%m-%d %H:%M:%S"),
                    (request.remote_addr or "")[:40]), db=db)
                db.commit()
                audit(person["id"], "password_reset_asked", "", db=db)
                db.commit()
            ns.flash_(ns.tr(g.lang, "If that number or email is registered with us, the desk will send you a code on WhatsApp. Type it here with the new password."))
            return redirect(url_for("reset_password", who=who))
        return render_template("reset/ask.html")

    @app.route("/reset", methods=["GET", "POST"])
    def reset_password():
        """The code and the new password, in one form, on a page anybody can reach."""
        who = (request.values.get("who") or "").strip()
        if request.method == "POST":
            db = ns.get_db()
            code = "".join(ch for ch in (request.form.get("code") or "") if ch.isdigit())[:6]
            new = request.form.get("new") or ""
            person = find_person(db, who)
            row = open_request(db, person["id"]) if person else None
            if not person or not row:
                ns.flash_(ns.tr(g.lang, "The code is wrong or it has expired. Ask for a new one."), "err")
            elif int(row["tries"] or 0) >= MAX_TRIES:
                ns.flash_(ns.tr(g.lang, "Too many wrong tries on this code. Ask for a new one."), "err")
            elif code != row["code"]:
                ex("UPDATE password_resets SET tries=COALESCE(tries,0)+1 WHERE id=?", (row["id"],), db=db)
                db.commit()
                ns.flash_(ns.tr(g.lang, "The code is wrong or it has expired. Ask for a new one."), "err")
            elif len(new) < 8:
                ns.flash_(ns.tr(g.lang, "New password must be at least 8 characters."), "err")
            elif new != (request.form.get("new2") or ""):
                ns.flash_(ns.tr(g.lang, "Passwords do not match."), "err")
            else:
                ex("""UPDATE users SET password_hash=?, must_change_password=0,
                          session_epoch=COALESCE(session_epoch,0)+1 WHERE id=?""",
                   (generate_password_hash(new), person["id"]), db=db)
                ex("UPDATE password_resets SET used_at=? WHERE id=?",
                   (now_utc().strftime("%Y-%m-%d %H:%M:%S"), row["id"]), db=db)
                db.commit()
                audit(person["id"], "password_reset_done", "", db=db)
                db.commit()
                ns.flash_(ns.tr(g.lang, "Your password has been changed. Sign in with the new one."))
                return redirect(url_for("login"))
        return render_template("reset/code.html", who=who)

    @app.route("/admin/resets", methods=["GET", "POST"])
    @need("owner", "admin", "ops")
    def admin_resets():
        """The desk's side: who is waiting for a code, the code itself, and one press that opens WhatsApp with the
        message already written. Nothing is sent from here by itself."""
        db = ns.get_db()
        if request.method == "POST":
            rid = ns.to_int(request.form.get("id"))
            act = request.form.get("act")
            row = q("SELECT * FROM password_resets WHERE id=?", (rid,), one=True, db=db)
            if row:
                if act == "sent":
                    ex("UPDATE password_resets SET sent_at=? WHERE id=?",
                       (now_utc().strftime("%Y-%m-%d %H:%M:%S"), rid), db=db)
                    audit(g.user["id"], "password_reset_sent", str(rid), db=db)
                    ns.flash_(ns.tr(g.lang, "Marked as sent."))
                elif act == "close":
                    ex("UPDATE password_resets SET used_at=? WHERE id=?",
                       (now_utc().strftime("%Y-%m-%d %H:%M:%S"), rid), db=db)
                    audit(g.user["id"], "password_reset_closed", str(rid), db=db)
                    ns.flash_(ns.tr(g.lang, "The request is closed."))
                db.commit()
            return redirect(url_for("admin_resets"))
        rows = q("""SELECT r.*, u.name, u.phone, u.email FROM password_resets r JOIN users u ON u.id=r.user_id
                    WHERE r.used_at IS NULL AND r.expires_at>?
                    ORDER BY r.sent_at IS NOT NULL, r.id DESC""",
                 (now_utc().strftime("%Y-%m-%d %H:%M:%S"),), db=db)
        out = []
        for r in rows:
            out.append(dict(r, wa=wa_link(r["phone"] or "", r["code"]),
                            asked=(r["created_at"] or "")[:16], ends=(r["expires_at"] or "")[:16]))
        return render_template("admin/resets.html", rows=out)
