"""The price list: one number per thing, with an effective date on every price.

A price change never rewrites what an existing student owes - the enrollment keeps the price it was sold at, and the
new price applies from its own date. The package picker and the installment plan read the current price here, and
every change is written to the movement log with the old and the new value.
"""
from flask import g, redirect, render_template, request, url_for

from .db import audit, get_db, get_setting, q
from .services import today

KINDS = (("package", "The packages he sells"), ("level", "A single level"), ("other", "Other prices"))


def keys(db):
    """Every price the academy keeps, in the order the owner thinks about them."""
    out = [("package:1", "One level"), ("package:2", "Two levels"), ("package:3", "Three levels")]
    for r in q("SELECT number, name_en FROM levels ORDER BY number", db=db):
        out.append(("level:%d" % r["number"], r["name_en"]))
    out += [("private", "Private session"), ("placement", "Placement test")]
    for k, label in q("SELECT key, label FROM prices WHERE key LIKE 'course:%' GROUP BY key", db=db):
        out.append((k, label))
    return out


# The rows the owner sees in his table. The per-level prices stay in the book untouched: sync() pushes them into
# levels.price on every save, and level_price() adds them up when a package price is missing, so hiding them here
# changes nothing for groups or enrollments.
SHOWN = ("package:1", "package:2", "package:3", "private", "placement")


def shown_keys(db):
    return [k for k in keys(db) if k[0] in SHOWN]


def current(db, key, day=None):
    """The price in force on a date: the latest change that has already taken effect."""
    day = day or today().isoformat()
    r = q("""SELECT amount FROM prices WHERE key=? AND effective_from<=? ORDER BY effective_from DESC, id DESC LIMIT 1""",
          (key, day), one=True, db=db)
    if r:
        return r["amount"]
    r = q("SELECT amount FROM prices WHERE key=? ORDER BY effective_from, id LIMIT 1", (key,), one=True, db=db)
    return r["amount"] if r else None


def all_current(db, day=None):
    day = day or today().isoformat()
    out = {}
    for k, _ in keys(db):
        v = current(db, k, day)
        if v is not None:
            out[k] = v
    return out


def history(db, key=None, limit=200):
    if key:
        return q("""SELECT p.*, u.name uname FROM prices p LEFT JOIN users u ON u.id=p.created_by
                    WHERE p.key=? ORDER BY p.effective_from DESC, p.id DESC LIMIT ?""", (key, limit), db=db)
    return q("""SELECT p.*, u.name uname FROM prices p LEFT JOIN users u ON u.id=p.created_by
                ORDER BY p.id DESC LIMIT ?""", (limit,), db=db)


def set_price(db, key, label, amount, effective_from, uid=None):
    amount = max(0, int(amount))
    old = current(db, key)
    q("INSERT INTO prices(key,label,amount,effective_from,created_by) VALUES(?,?,?,?,?)",
      (key, label or "", amount, effective_from, uid), db=db)
    if old is not None and old != amount:
        audit(uid, "price_changed", "%s %s->%s from %s" % (key, old, amount, effective_from), db=db)
    else:
        audit(uid, "price_set", "%s %s from %s" % (key, amount, effective_from), db=db)
    sync(db)


def sync(db):
    """Keep the tables the rest of the app already reads in step with today's price."""
    for r in q("SELECT number FROM levels", db=db):
        v = current(db, "level:%d" % r["number"])
        if v is not None:
            q("UPDATE levels SET price=? WHERE number=?", (v, r["number"]), db=db)
    for n in (1, 2, 3):
        v = current(db, "package:%d" % n)
        if v is not None:
            q("INSERT INTO packages(levels,price) VALUES(?,?) ON CONFLICT(levels) DO UPDATE SET price=excluded.price",
              (n, v), db=db)
    for key, setting in (("package:1", "price_group_1"), ("package:2", "price_group_2"),
                         ("package:3", "price_group_3"), ("private", "price_private")):
        v = current(db, key)
        if v:
            q("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
              (setting, str(v)), db=db)


def book_data(db):
    """Everything the price-book half of the offers page needs."""
    return dict(rows=[(k, l, current(db, k)) for k, l in shown_keys(db)],
                hist=history(db, limit=40), offers=offers(db),
                levels=q("SELECT * FROM levels ORDER BY number", db=db),
                today=today().isoformat(), kinds=KINDS,
                credit_default=get_setting("placement_credit_default", "0", db=db))


def offers(db, only_active=False):
    sql = """SELECT o.*, u.name uname FROM offers o LEFT JOIN users u ON u.id=o.created_by"""
    if only_active:
        sql += " WHERE o.active=1"
    return q(sql + " ORDER BY o.active DESC, o.levels, o.id DESC", db=db)


def register_prices(app, ns):
    need = ns.need
    commit = ns.commit
    flash_ = ns.flash_
    to_int = ns.to_int
    clean = ns.clean
    tr = ns.tr

    def guard(fn):
        from functools import wraps

        @wraps(fn)
        def wrap(*a, **kw):
            if not g.user or g.user["role"] not in ("owner", "management"):
                from flask import abort
                abort(403)
            return fn(*a, **kw)
        return wrap

    @app.route("/prices", methods=["GET", "POST"])
    @need("student", "teacher", "supervisor", "ops", "accountant", "management")
    @guard
    def price_list():
        """The price book now sits in the bottom half of the offers page. /prices keeps working for old links."""
        db = get_db()
        if request.method == "POST":
            act = request.form.get("action")
            day = clean(request.form.get("effective_from"), 10) or today().isoformat()
            if act == "price":
                key = clean(request.form.get("key"), 40)
                label = clean(request.form.get("label"), 60)
                try:
                    amount = to_int(request.form.get("amount"), -1)
                    if amount < 0:
                        raise ValueError("Enter the price.")
                    set_price(db, key, label, amount, day, g.user["id"])
                    commit()
                    flash_(tr(g.lang, "The price is saved."))
                except ValueError as e:
                    db.rollback()
                    flash_(tr(g.lang, str(e)), "err")
            elif act == "offer":
                label = clean(request.form.get("label"), 80)
                amount = to_int(request.form.get("amount"), 0)
                levels = max(1, to_int(request.form.get("levels"), 1))
                if not label or amount <= 0:
                    flash_(tr(g.lang, "A name and a price are needed."), "err")
                else:
                    lvn = to_int(request.form.get("level_number")) or None
                    if lvn and not q("SELECT 1 FROM levels WHERE number=?", (lvn,), one=True, db=db):
                        lvn = None
                    q("INSERT INTO offers(label,levels,amount,level_number,effective_from,created_by) VALUES(?,?,?,?,?,?)",
                      (label, levels, amount, lvn, day, g.user["id"]), db=db)
                    audit(g.user["id"], "offer_added", "%s %s" % (label, amount), db=db)
                    commit()
                    flash_(tr(g.lang, "The offer is added."))
            elif act == "credit_default":
                from .db import set_setting
                set_setting("placement_credit_default", "1" if request.form.get("credit_default") == "1" else "0", db=db)
                audit(g.user["id"], "placement_credit_default", request.form.get("credit_default", "0"), db=db)
                commit()
                flash_(tr(g.lang, "Saved."))
            elif act == "offer_off":
                oid = to_int(request.form.get("oid"))
                r = q("SELECT * FROM offers WHERE id=?", (oid,), one=True, db=db)
                if r:
                    q("UPDATE offers SET active=? WHERE id=?", (0 if r["active"] else 1, oid), db=db)
                    audit(g.user["id"], "offer_toggled", "%s %s" % (r["label"], "off" if r["active"] else "on"), db=db)
                    commit()
                    flash_(tr(g.lang, "Saved."))
            return redirect(url_for("admin_offers"))
        return redirect(url_for("admin_offers"))
