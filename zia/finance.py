"""Accounts: every pound in and out, expenses, receipts, cash-flow analysis and the financial statements."""
from datetime import datetime

from flask import abort, g, redirect, render_template, request, url_for

from . import services as S
from .db import audit, ex, get_db, get_setting, q, set_setting

METHODS = ("cash", "instapay", "wallet")
EXPENSE_METHODS = ("cash", "instapay", "wallet", "transfer", "card")
METHOD_AR = {"cash": "كاش", "instapay": "إنستاباي", "wallet": "محفظة", "transfer": "تحويل", "card": "فيزا/كارت", "visa": "فيزا"}
CATEGORIES = ["إيجار", "مرتبات", "كهربا ومياه", "إنترنت", "صيانة", "دعاية وإعلانات", "مستلزمات", "مواصلات", "مصاريف بنكية", "أخرى"]


def month_key(ts):
    return (ts or "")[:7]


def months_back(n=12, at=None):
    at = at or S.now()
    out = []
    y, m = at.year, at.month
    for _ in range(n):
        out.append("%04d-%02d" % (y, m))
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return list(reversed(out))


def is_accountant(user):
    if not user:
        return False
    return user["role"] in ("accountant", "owner", "admin", "management")


def money_in(db, month=None):
    """Approved student payments, plus private sessions that were paid for."""
    args, extra = [], ""
    if month:
        extra = " AND substr(p.paid_at,1,7)=?"
        args.append(month)
    pay = q("SELECT COALESCE(SUM(p.amount),0) s, COUNT(*) c FROM payments p WHERE p.status='approved'" + extra, tuple(args), one=True, db=db)
    args2, extra2 = [], ""
    if month:
        extra2 = " AND substr(pr.date,1,7)=?"
        args2.append(month)
    priv = q("SELECT COALESCE(SUM(pr.price),0) s, COUNT(*) c FROM private_sessions pr WHERE pr.paid=1" + extra2, tuple(args2), one=True, db=db)
    return pay["s"], pay["c"], priv["s"], priv["c"]


def money_out(db, month=None):
    args, extra = [], ""
    if month:
        extra = " AND substr(e.date,1,7)=?"
        args.append(month)
    r = q("SELECT COALESCE(SUM(e.amount),0) s, COUNT(*) c FROM expenses e WHERE 1=1" + extra, tuple(args), one=True, db=db)
    # a cash refund is money that left the business, so it is out of the books the same way an expense is.
    # a credit refund never left: it stays with the academy, so it is not money out anywhere.
    ref = q("SELECT COALESCE(SUM(amount),0) s, COUNT(*) c FROM refunds WHERE kind='cash'" +
            (" AND substr(date,1,7)=?" if month else ""), tuple(args), one=True, db=db)
    return r["s"] + ref["s"], r["c"] + ref["c"]


def expenses_by_category(db, month=None):
    args, extra = [], ""
    if month:
        extra = " AND substr(e.date,1,7)=?"
        args.append(month)
    return q("SELECT e.category, COALESCE(SUM(e.amount),0) total, COUNT(*) n FROM expenses e WHERE 1=1" + extra +
             " GROUP BY e.category ORDER BY total DESC", tuple(args), db=db)


def monthly_series(db, n=12):
    """Month by month: what came in, what went out, the net, and the running balance."""
    opening = to_int_setting(db, "opening_balance", 0)
    rows = []
    running = opening
    for m in months_back(n):
        pin, pn, sin, sn = money_in(db, m)
        out, on = money_out(db, m)
        net = pin + sin - out
        running += net
        rows.append(dict(month=m, payments=pin, private=sin, total_in=pin + sin, out=out, net=net,
                         balance=running, count=pn + sn + on))
    return rows, opening


def to_int_setting(db, key, default=0):
    try:
        return int(get_setting(key, str(default), db=db) or default)
    except (TypeError, ValueError):
        return default


ACCOUNTS = (("cash", "Cash"), ("instapay", "Bank / InstaPay"), ("wallet", "Wallet"), ("card", "Card"))


def account_balances(db, day=None):
    """What sits in each account: the approved money in, less the money out, plus and minus the transfers."""
    out = {k: 0 for k, _ in ACCOUNTS}
    for r in q("SELECT method, COALESCE(SUM(amount),0) s FROM payments WHERE status='approved' GROUP BY method", db=db):
        out[r["method"]] = out.get(r["method"], 0) + r["s"]
    for r in q("SELECT method, COALESCE(SUM(amount),0) s FROM expenses GROUP BY method", db=db):
        out[r["method"]] = out.get(r["method"], 0) - r["s"]
    for r in q("SELECT method, COALESCE(SUM(amount),0) s FROM refunds WHERE kind='cash' GROUP BY method", db=db):
        out[r["method"]] = out.get(r["method"], 0) - r["s"]
    for r in q("SELECT from_acct, to_acct, amount FROM transfers", db=db):
        out[r["from_acct"]] = out.get(r["from_acct"], 0) - r["amount"]
        out[r["to_acct"]] = out.get(r["to_acct"], 0) + r["amount"]
    return out


def day_cash(db, day):
    """What the cash drawer should hold at the end of a day: the opening balance, every cash pound in and out up to
    that day, and the cash moved in or out of the other accounts. Nothing is typed by hand except the count."""
    inn = q("""SELECT COALESCE(SUM(amount),0) s FROM payments WHERE status='approved' AND method='cash' AND paid_at<=?""",
            (day,), one=True, db=db)["s"]
    out = q("SELECT COALESCE(SUM(amount),0) s FROM expenses WHERE method='cash' AND date<=?", (day,), one=True, db=db)["s"]
    # cash handed back to a student leaves the drawer exactly like an expense paid in cash
    back = q("""SELECT COALESCE(SUM(amount),0) s FROM refunds
                WHERE kind='cash' AND method='cash' AND date<=?""", (day,), one=True, db=db)["s"]
    tin = q("SELECT COALESCE(SUM(amount),0) s FROM transfers WHERE to_acct='cash' AND date<=?", (day,), one=True, db=db)["s"]
    tout = q("SELECT COALESCE(SUM(amount),0) s FROM transfers WHERE from_acct='cash' AND date<=?", (day,), one=True, db=db)["s"]
    return to_int_setting(db, "opening_balance", 0) + inn - out - back + tin - tout


def register_finance(app, ns):
    app.jinja_env.globals["method_ar"] = lambda mm: METHOD_AR.get(mm or "", mm or "")
    need = ns.need
    commit = ns.commit
    flash_ = ns.flash_
    to_int = ns.to_int
    clean = ns.clean

    def guard(fn):
        from functools import wraps

        @wraps(fn)
        def wrap(*a, **kw):
            if not is_accountant(g.user):
                abort(403)
            return fn(*a, **kw)
        return wrap

    @app.route("/finance")
    @need("accountant", "management")
    @guard
    def finance_home():
        db = get_db()
        this = month_key(S.now().strftime("%Y-%m-%d"))
        pin, pn, sin, sn = money_in(db, this)
        out, on = money_out(db, this)
        total_in, total_out = pin + sin, out
        series, opening = monthly_series(db, 12)
        cash = series[-1]["balance"] if series else opening
        pending = q("SELECT COALESCE(SUM(amount),0) s, COUNT(*) c FROM payments WHERE status='pending'", one=True, db=db)
        no_receipt = q("SELECT COUNT(*) c FROM payments WHERE status='approved' AND COALESCE(receipt_no,'')=''", one=True, db=db)["c"]
        cats = expenses_by_category(db, this)
        movements = q("""SELECT 'in' dir, p.paid_at d, p.amount a, p.method, p.receipt_no, p.channel,
                                u.name who, COALESCE(l.number,0) lnum, p.id pid, NULL eid
                         FROM payments p JOIN users u ON u.id=p.student_id LEFT JOIN enrollments e ON e.id=p.enrollment_id
                         LEFT JOIN levels l ON l.id=e.level_id WHERE p.status='approved'
                         UNION ALL
                         SELECT 'out', e.date, e.amount, e.method, e.receipt_no, 'expense', e.category, 0, NULL, e.id
                         FROM expenses e
                         UNION ALL
                         SELECT 'out', r.date, r.amount, r.method, '', 'refund', u.name, 0, NULL, r.id
                         FROM refunds r JOIN users u ON u.id=r.student_id WHERE r.kind='cash'
                         ORDER BY d DESC LIMIT 12""", db=db)
        return render_template("finance/home.html", month=this, payments_in=pin, payments_n=pn, private_in=sin, private_n=sn,
                               total_in=total_in, total_out=total_out, net=total_in - total_out, cash=cash,
                               pending=pending["s"], pending_n=pending["c"], no_receipt=no_receipt, cats=cats,
                               series=series[-6:], movements=movements, opening=opening)

    @app.route("/finance/accounts", methods=["GET", "POST"])
    @need()
    @guard
    def finance_accounts():
        db = get_db()
        if request.method == "POST":
            f = request.form
            act = f.get("action")
            try:
                if act == "transfer":
                    a1, a2 = f.get("from_acct"), f.get("to_acct")
                    amount = to_int(f.get("amount"))
                    if a1 not in dict(ACCOUNTS) or a2 not in dict(ACCOUNTS) or a1 == a2 or amount <= 0:
                        raise ValueError("Choose two different accounts and an amount.")
                    q("INSERT INTO transfers(date,from_acct,to_acct,amount,note,by_user) VALUES(?,?,?,?,?,?)",
                      (clean(f.get("date"), 10) or S.today().isoformat(), a1, a2, amount, clean(f.get("note"), 200),
                       g.user["id"]), db=db)
                    audit(g.user["id"], "transfer", "%s->%s %s" % (a1, a2, amount), db=db)
                    commit()
                    flash_("تم النقل.")
                elif act == "close":
                    day = clean(f.get("date"), 10) or S.today().isoformat()
                    counted = to_int(f.get("counted"))
                    expected = day_cash(db, day)
                    q("""INSERT INTO cash_closes(date,expected,counted,note,by_user) VALUES(?,?,?,?,?)
                         ON CONFLICT(date) DO UPDATE SET expected=excluded.expected, counted=excluded.counted,
                         note=excluded.note, by_user=excluded.by_user""",
                      (day, expected, counted, clean(f.get("note"), 200), g.user["id"]), db=db)
                    audit(g.user["id"], "cash_close", "%s expected=%s counted=%s" % (day, expected, counted), db=db)
                    commit()
                    flash_("تم تقفيل اليوم.")
            except ValueError as e:
                db.rollback()
                flash_(str(e), "err")
            return redirect(url_for("finance_accounts"))
        day = clean(request.args.get("date"), 10) or S.today().isoformat()
        return render_template("finance/accounts.html", bal=account_balances(db), accounts=ACCOUNTS,
                               transfers=q("""SELECT t.*, u.name uname FROM transfers t LEFT JOIN users u ON u.id=t.by_user
                                              ORDER BY t.date DESC, t.id DESC LIMIT 40""", db=db),
                               closes=q("""SELECT c.*, u.name uname FROM cash_closes c LEFT JOIN users u ON u.id=c.by_user
                                           ORDER BY c.date DESC LIMIT 30""", db=db),
                               day=day, expected=day_cash(db, day), today=S.today().isoformat(),
                               closed=q("SELECT * FROM cash_closes WHERE date=?", (day,), one=True, db=db))

    @app.route("/finance/expenses", methods=["GET", "POST"])
    @need()
    @guard
    def finance_expenses():
        db = get_db()
        if request.method == "POST":
            f = request.form
            act = f.get("action")
            if act == "new":
                try:
                    amount = S.check_money(f.get("amount"))
                    if not f.get("date") or not clean(f.get("description")):
                        raise ValueError("Date, description and an amount are required.")
                    ex("""INSERT INTO expenses(date,category,description,amount,method,receipt_no,vendor,note,recorded_by)
                          VALUES(?,?,?,?,?,?,?,?,?)""",
                       (f["date"], clean(f.get("category"), 60), clean(f.get("description"), 200), amount,
                        f.get("method") if f.get("method") in EXPENSE_METHODS else "cash", clean(f.get("receipt_no"), 40),
                        clean(f.get("vendor"), 80), clean(f.get("note"), 200), g.user["id"]), db=db)
                    audit(g.user["id"], "expense_recorded", str(amount), db=db)
                    commit()
                    flash_("تم تسجيل المصروف.")
                except ValueError as err:
                    db.rollback()
                    flash_(str(err), "err")
            elif act == "delete":
                ex("DELETE FROM expenses WHERE id=?", (to_int(f.get("eid")),), db=db)
                audit(g.user["id"], "expense_deleted", f.get("eid", ""), db=db)
                commit()
                flash_("اتشال.")
            return redirect(url_for("finance_expenses"))
        month = request.args.get("month") or month_key(S.now().strftime("%Y-%m-%d"))
        rows = q("""SELECT e.*, u.name byname FROM expenses e LEFT JOIN users u ON u.id=e.recorded_by
                    WHERE substr(e.date,1,7)=? ORDER BY e.date DESC, e.id DESC""", (month,), db=db)
        total = sum(r["amount"] for r in rows)
        return render_template("finance/expenses.html", rows=rows, month=month, total=total, cats=CATEGORIES,
                               months=months_back(12), methods=EXPENSE_METHODS, today=S.today().isoformat())

    @app.route("/finance/payments", methods=["GET", "POST"])
    @need()
    @guard
    def finance_payments():
        db = get_db()
        if request.method == "POST":
            pid = to_int(request.form.get("pid"))
            p = q("SELECT * FROM payments WHERE id=?", (pid,), one=True, db=db)
            if p:
                ex("UPDATE payments SET receipt_no=? WHERE id=?", (clean(request.form.get("receipt_no"), 40), pid), db=db)
                audit(g.user["id"], "payment_receipt", "%s:%s" % (pid, clean(request.form.get("receipt_no"), 40)), db=db)
                commit()
                flash_("اتحفظ رقم الإيصال.")
            return redirect(request.form.get("next") or url_for("finance_payments"))
        month = request.args.get("month", "")
        status = request.args.get("status", "")
        missing = request.args.get("missing", "")
        sql = """SELECT p.*, u.name, l.number lnum, r.name byname FROM payments p JOIN users u ON u.id=p.student_id
                 LEFT JOIN enrollments e ON e.id=p.enrollment_id LEFT JOIN levels l ON l.id=e.level_id
                 LEFT JOIN users r ON r.id=p.recorded_by WHERE 1=1"""
        args = []
        if month:
            sql += " AND substr(p.paid_at,1,7)=?"
            args.append(month)
        if status:
            sql += " AND p.status=?"
            args.append(status)
        if missing:
            sql += " AND p.status='approved' AND COALESCE(p.receipt_no,'')=''"
        rows = q(sql + " ORDER BY p.paid_at DESC, p.id DESC", tuple(args), db=db)
        total = sum(r["amount"] for r in rows if r["status"] == "approved")
        balances = S.enrollment_money_map(db, [r["enrollment_id"] for r in rows])
        return render_template("finance/payments.html", rows=rows, month=month, status=status, missing=missing,
                               total=total, months=months_back(12), today=S.today().isoformat(), balances=balances)

    @app.route("/finance/receivables")
    @need()
    @guard
    def finance_receivables():
        db = get_db()
        only = request.args.get("only", "all")
        rows = S.receivables(db, only)
        totals = {"balance": sum(r["balance"] for r in rows), "late": sum(r["balance"] for r in rows if r["days_late"] > 0),
                  "count": len(rows), "late_count": sum(1 for r in rows if r["days_late"] > 0)}
        buckets = {"1-30": 0, "30-60": 0, "60-90": 0, "90+": 0, "not_due": 0}
        for r in rows:
            buckets[r["bucket"]] = buckets.get(r["bucket"], 0) + r["balance"]
        return render_template("finance/receivables.html", rows=rows, only=only, totals=totals, buckets=buckets,
                               today=S.today().isoformat())

    @app.route("/finance/reports")
    @need()
    @guard
    def finance_reports():
        db = get_db()
        series, opening = monthly_series(db, 12)
        cats = {}
        for m in months_back(12):
            for r in expenses_by_category(db, m):
                cats.setdefault(r["category"], {})[m] = r["total"]
        cat_rows = sorted(((k, sum(v.values()), v) for k, v in cats.items()), key=lambda x: -x[1])
        return render_template("finance/reports.html", series=series, opening=opening, cat_rows=cat_rows,
                               months=months_back(12), now=S.now())

    @app.route("/finance/opening", methods=["POST"])
    @need("admin", "management", "accountant")
    def finance_opening():
        db = get_db()
        set_setting("opening_balance", str(to_int(request.form.get("opening_balance"))), db=db)
        audit(g.user["id"], "opening_balance", request.form.get("opening_balance", ""), db=db)
        commit()
        flash_("اتحفظ الرصيد الافتتاحي.")
        return redirect(url_for("finance_home"))
