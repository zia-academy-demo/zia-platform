"""Accounts: every pound in and out, expenses, receipts, cash-flow analysis and the financial statements."""
from datetime import date, datetime, timedelta

from flask import abort, g, redirect, render_template, request, url_for

from . import services as S
from .db import audit, ex, get_db, get_setting, q, set_setting
from .i18n import tr

METHODS = ("cash", "bank", "wallet")
EXPENSE_METHODS = ("cash", "bank", "wallet", "transfer", "card")
METHOD_AR = {"cash": "كاش", "bank": "حساب بنكى", "wallet": "محفظة", "transfer": "تحويل", "card": "فيزا/كارت", "visa": "فيزا"}
METHOD_EN = {"cash": "Cash", "bank": "Bank account", "wallet": "Wallet", "transfer": "Transfer",
             "card": "Card", "visa": "Visa", "offline": "Offline", "online": "Online"}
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
    return user["role"] in ("accountant", "owner", "admin", "management", "ops")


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
    ref = q("SELECT COALESCE(SUM(amount),0) s, COUNT(*) c FROM refunds WHERE kind='cash' AND status='confirmed'" +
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



def months_between(a, b, cap=36):
    """Every month the two dates touch, oldest first, so a report reads the months inside the chosen range."""
    out = []
    y, m = int(a[:4]), int(a[5:7])
    by, bm = int(b[:4]), int(b[5:7])
    while (y, m) <= (by, bm) and len(out) < cap:
        out.append("%04d-%02d" % (y, m))
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


def money_in_between(db, a, b_next):
    """Approved payments and paid private sessions dated inside the period, both ends inclusive."""
    pay = q("""SELECT COALESCE(SUM(amount),0) s, COUNT(*) c FROM payments
               WHERE status='approved' AND paid_at>=? AND paid_at<?""", (a, b_next), one=True, db=db)
    priv = q("""SELECT COALESCE(SUM(price),0) s, COUNT(*) c FROM private_sessions
                WHERE paid=1 AND date>=? AND date<?""", (a, b_next), one=True, db=db)
    return pay["s"], pay["c"], priv["s"], priv["c"]


def money_out_between(db, a, b_next):
    """Expenses, plus the cash handed back to students, inside the period."""
    ex_ = q("""SELECT COALESCE(SUM(amount),0) s, COUNT(*) c FROM expenses
               WHERE date>=? AND date<?""", (a, b_next), one=True, db=db)
    ref = q("""SELECT COALESCE(SUM(amount),0) s, COUNT(*) c FROM refunds
               WHERE kind='cash' AND status='confirmed' AND date>=? AND date<?""", (a, b_next), one=True, db=db)
    return ex_["s"] + ref["s"], ex_["c"] + ref["c"]


def balance_until(db, b_next):
    """What the academy holds at the end of the period: the opening balance, plus everything in, less everything out."""
    inn = q("""SELECT COALESCE(SUM(amount),0) s FROM payments WHERE status='approved' AND paid_at<?""",
            (b_next,), one=True, db=db)["s"]
    priv = q("""SELECT COALESCE(SUM(price),0) s FROM private_sessions WHERE paid=1 AND date<?""",
             (b_next,), one=True, db=db)["s"]
    out = q("SELECT COALESCE(SUM(amount),0) s FROM expenses WHERE date<?", (b_next,), one=True, db=db)["s"]
    back = q("""SELECT COALESCE(SUM(amount),0) s FROM refunds
                WHERE kind='cash' AND status='confirmed' AND date<?""", (b_next,), one=True, db=db)["s"]
    return to_int_setting(db, "opening_balance", 0) + inn + priv - out - back


def card_detail(db, card, a, bn, due_rows):
    """The rows behind one counter on /finance, all in one shape so a single table can draw any of them."""
    from datetime import date as _d

    def days_since(x):
        try:
            return max(0, (_d.fromisoformat(S.today().isoformat()) - _d.fromisoformat((x or "")[:10])).days)
        except Exception:
            return None

    rows = []
    if card in ("in", "out", "net", "cash"):
        if card in ("in", "net", "cash"):
            for r in q("""SELECT p.paid_at d, u.name who, COALESCE(l.number,0) lnum, g.name gname, p.amount amt,
                                 p.method, p.receipt_no, p.channel
                          FROM payments p JOIN users u ON u.id=p.student_id
                          LEFT JOIN enrollments e ON e.id=p.enrollment_id
                          LEFT JOIN levels l ON l.id=e.level_id LEFT JOIN groups g ON g.id=e.group_id
                          WHERE p.status='approved' AND p.paid_at>=? AND p.paid_at<?
                            AND (?!='cash' OR p.method='cash')""", (a, bn, card), db=db):
                rows.append({"d": r["d"], "who": r["who"], "kind": "payment", "lnum": r["lnum"],
                             "gname": r["gname"], "amt": r["amt"], "sign": 1, "method": r["method"],
                             "receipt": r["receipt_no"], "channel": r["channel"], "days": None})
            for r in q("""SELECT p.date d, u.name who, p.price amt, p.mode, p.receipt_no
                          FROM private_sessions p JOIN users u ON u.id=p.student_id
                          WHERE p.paid=1 AND p.date>=? AND p.date<?
                            AND (?!='cash' OR p.mode='offline')""", (a, bn, card), db=db):
                rows.append({"d": r["d"], "who": r["who"], "kind": "private", "lnum": 0, "gname": "",
                             "amt": r["amt"], "sign": 1, "method": r["mode"], "receipt": r["receipt_no"],
                             "channel": "", "days": None})
        if card in ("out", "net", "cash"):
            for r in q("""SELECT e.date d, e.category, e.description, e.vendor, e.amount amt, e.method, e.receipt_no
                          FROM expenses e WHERE e.date>=? AND e.date<?
                            AND (?!='cash' OR e.method='cash')""", (a, bn, card), db=db):
                rows.append({"d": r["d"], "who": r["vendor"] or r["description"] or r["category"], "kind": "expense",
                             "lnum": 0, "gname": r["category"], "amt": r["amt"], "sign": -1,
                             "method": r["method"], "receipt": r["receipt_no"], "channel": "", "days": None})
            for r in q("""SELECT r.date d, u.name who, r.amount amt, r.method
                          FROM refunds r JOIN users u ON u.id=r.student_id
                          WHERE r.kind='cash' AND r.status='confirmed' AND r.date>=? AND r.date<?
                            AND (?!='cash' OR COALESCE(r.method,'cash')='cash')""", (a, bn, card), db=db):
                rows.append({"d": r["d"], "who": r["who"], "kind": "refund", "lnum": 0, "gname": "",
                             "amt": r["amt"], "sign": -1, "method": r["method"] or "cash", "receipt": "",
                             "channel": "", "days": None})
        rows.sort(key=lambda x: (x["d"] or "", x["amt"]), reverse=True)
        if card == "cash":
            # the running balance is read forward from what the academy held when the period opened
            start = balance_until(db, a)
            run = start
            for r in sorted(rows, key=lambda x: x["d"] or ""):
                run += r["sign"] * r["amt"]
                r["balance"] = run
    elif card in ("pending", "noreceipt"):
        where = ("p.status='pending'" if card == "pending"
                 else "p.status='approved' AND COALESCE(p.receipt_no,'')=''")
        for r in q("""SELECT p.paid_at d, u.name who, COALESCE(l.number,0) lnum, g.name gname, p.amount amt,
                             p.method, p.receipt_no, p.status
                      FROM payments p JOIN users u ON u.id=p.student_id
                      LEFT JOIN enrollments e ON e.id=p.enrollment_id
                      LEFT JOIN levels l ON l.id=e.level_id LEFT JOIN groups g ON g.id=e.group_id
                      WHERE """ + where + """ AND p.paid_at>=? AND p.paid_at<? ORDER BY p.paid_at""",
                   (a, bn), db=db):
            rows.append({"d": r["d"], "who": r["who"], "kind": "payment", "lnum": r["lnum"], "gname": r["gname"],
                         "amt": r["amt"], "sign": 1, "method": r["method"], "receipt": r["receipt_no"],
                         "channel": "", "days": days_since(r["d"])})
        if card == "pending":
            rows.sort(key=lambda x: (x["days"] or 0), reverse=True)
    elif card == "due":
        for r in due_rows:
            rows.append({"d": "", "who": r["name"], "kind": "due", "lnum": r["lnum"], "gname": r["gname"],
                         "amt": r["balance"], "sign": 1, "method": "", "receipt": "",
                         "channel": r["phone"] or "", "days": None})
        rows.sort(key=lambda x: x["amt"], reverse=True)
    total = sum(r["sign"] * r["amt"] for r in rows)
    return rows, total


def expenses_by_category_between(db, a, b_next):
    return q("""SELECT e.category, COALESCE(SUM(e.amount),0) total, COUNT(*) n FROM expenses e
                WHERE e.date>=? AND e.date<? GROUP BY e.category ORDER BY total DESC""", (a, b_next), db=db)


def series_between(db, months):
    """The same month rows as monthly_series, but only for the months the chosen range touches."""
    rows = []
    for m in months:
        pin, pn, sin, sn = money_in(db, m)
        out, on = money_out(db, m)
        y, mm = int(m[:4]), int(m[5:7]) + 1
        if mm == 13:
            y, mm = y + 1, 1
        rows.append(dict(month=m, payments=pin, private=sin, total_in=pin + sin, out=out, net=pin + sin - out,
                         balance=balance_until(db, "%04d-%02d-01" % (y, mm)), count=pn + sn + on))
    return rows


ACCOUNTS = (("cash", "Cash"), ("bank", "Bank account"), ("wallet", "Wallet"), ("card", "Card"))


def account_balances(db, day=None):
    """What sits in each account: the approved money in, less the money out, plus and minus the transfers."""
    out = {k: 0 for k, _ in ACCOUNTS}
    for r in q("SELECT method, COALESCE(SUM(amount),0) s FROM payments WHERE status='approved' GROUP BY method", db=db):
        out[r["method"]] = out.get(r["method"], 0) + r["s"]
    for r in q("SELECT method, COALESCE(SUM(amount),0) s FROM expenses GROUP BY method", db=db):
        out[r["method"]] = out.get(r["method"], 0) - r["s"]
    for r in q("SELECT method, COALESCE(SUM(amount),0) s FROM refunds WHERE kind='cash' AND status='confirmed' GROUP BY method", db=db):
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
                WHERE kind='cash' AND status='confirmed' AND method='cash' AND date<=?""", (day,), one=True, db=db)["s"]
    tin = q("SELECT COALESCE(SUM(amount),0) s FROM transfers WHERE to_acct='cash' AND date<=?", (day,), one=True, db=db)["s"]
    tout = q("SELECT COALESCE(SUM(amount),0) s FROM transfers WHERE from_acct='cash' AND date<=?", (day,), one=True, db=db)["s"]
    return to_int_setting(db, "opening_balance", 0) + inn - out - back + tin - tout


def register_finance(app, ns):
    # the method of a payment is a label, not data: it reads in the language of whoever is looking at it
    app.jinja_env.globals["method_ar"] = lambda mm: tr(g.lang, METHOD_EN.get(mm or "", mm or ""))
    need = ns.need
    commit = ns.commit
    flash_ = ns.flash_
    to_int = ns.to_int
    clean = ns.clean
    chosen_year = ns.chosen_year

    def period_arg():
        """The period the finance screens read over: this month by default, a preset, or two dates picked by hand.
        It is the same component and the same rules as the arrivals block on the dashboard."""
        today = S.today()
        preset = request.args.get("range", "")
        if preset == "today":
            a = b = today
        elif preset == "year":
            a, b = today.replace(month=1, day=1), today
        elif preset == "month":
            a, b = today.replace(day=1), today
        else:
            a_s = clean(request.args.get("from"), 10)
            b_s = clean(request.args.get("to"), 10)
            if a_s or b_s:
                try:
                    a = date.fromisoformat(a_s or b_s)
                    b = date.fromisoformat(b_s or a_s)
                except ValueError:
                    a, b = today.replace(day=1), today
                preset = "custom"
            else:
                preset = "month"
                a, b = today.replace(day=1), today
        if b < a:
            a, b = b, a
        return a.isoformat(), b.isoformat(), (b + timedelta(days=1)).isoformat(), preset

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
        a, b, bn, rng = period_arg()
        pin, pn, sin, sn = money_in_between(db, a, bn)
        out, on = money_out_between(db, a, bn)
        total_in, total_out = pin + sin, out
        opening = to_int_setting(db, "opening_balance", 0)
        # the cash on hand is a balance at the end of the period, not a sum over it
        cash = balance_until(db, bn)
        series = series_between(db, months_between(a, b))
        pending = q("""SELECT COALESCE(SUM(amount),0) s, COUNT(*) c FROM payments
                       WHERE status='pending' AND paid_at>=? AND paid_at<?""", (a, bn), one=True, db=db)
        no_receipt = q("""SELECT COUNT(*) c FROM payments WHERE status='approved'
                          AND COALESCE(receipt_no,'')='' AND paid_at>=? AND paid_at<?""", (a, bn), one=True, db=db)["c"]
        cats = expenses_by_category_between(db, a, bn)
        # the same figure the receivables page shows, read from the same function so the two can never disagree
        due_rows = S.receivables(db, "all")
        due_total, due_n = sum(r["balance"] for r in due_rows), len(due_rows)
        card = (request.args.get("card") or "").strip()
        if card not in ("in", "out", "net", "cash", "pending", "noreceipt", "due"):
            card = ""
        detail, detail_total = ([], 0)
        if card:
            detail, detail_total = card_detail(db, card, a, bn, due_rows)
        titles = {"in": tr(g.lang, "Money in"), "out": tr(g.lang, "Money out"), "net": tr(g.lang, "Net"),
                  "cash": tr(g.lang, "Cash available"), "pending": tr(g.lang, "Waiting for review"),
                  "noreceipt": tr(g.lang, "Payments without a receipt number"), "due": tr(g.lang, "Still owed")}
        kinds = {"payment": tr(g.lang, "Payment"), "private": tr(g.lang, "Private lecture"),
                 "expense": tr(g.lang, "Expense"), "refund": tr(g.lang, "Cash refund"), "due": tr(g.lang, "Still owed")}
        cards = {"title": titles.get(card, ""), "kind": kinds}
        movements = q("""SELECT 'in' dir, p.paid_at d, p.amount a, p.method, p.receipt_no, p.channel,
                                u.name who, COALESCE(l.number,0) lnum, p.id pid, NULL eid
                         FROM payments p JOIN users u ON u.id=p.student_id LEFT JOIN enrollments e ON e.id=p.enrollment_id
                         LEFT JOIN levels l ON l.id=e.level_id WHERE p.status='approved' AND p.paid_at>=? AND p.paid_at<?
                         UNION ALL
                         SELECT 'out', e.date, e.amount, e.method, e.receipt_no, 'expense', e.category, 0, NULL, e.id
                         FROM expenses e WHERE e.date>=? AND e.date<?
                         UNION ALL
                         SELECT 'out', r.date, r.amount, r.method, '', 'refund', u.name, 0, NULL, r.id
                         FROM refunds r JOIN users u ON u.id=r.student_id
                         WHERE r.kind='cash' AND r.status='confirmed' AND r.date>=? AND r.date<?
                         ORDER BY d DESC LIMIT 12""", (a, bn, a, bn, a, bn), db=db)
        return render_template("finance/home.html", a=a, b=b, rng=rng, payments_in=pin, payments_n=pn, private_in=sin,
                               private_n=sn, total_in=total_in, total_out=total_out, net=total_in - total_out, cash=cash,
                               pending=pending["s"], pending_n=pending["c"], no_receipt=no_receipt, cats=cats,
                               series=series[-12:], movements=movements, opening=opening,
                               due_total=due_total, due_n=due_n, card=card, detail=detail, cards=cards,
                               detail_total=detail_total)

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
                    flash_(tr(g.lang, "Money moved between the accounts"))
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
                    flash_(tr(g.lang, "The day is closed."))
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
                    ex("""INSERT INTO expenses(date,category,description,amount,method,receipt_no,vendor,note,recorded_by,year_id)
                          VALUES(?,?,?,?,?,?,?,?,?,?)""",
                       (f["date"], clean(f.get("category"), 60), clean(f.get("description"), 200), amount,
                        f.get("method") if f.get("method") in EXPENSE_METHODS else "cash", clean(f.get("receipt_no"), 40),
                        clean(f.get("vendor"), 80), clean(f.get("note"), 200), g.user["id"],
                        S.year_id(db)), db=db)
                    audit(g.user["id"], "expense_recorded", str(amount), db=db)
                    commit()
                    flash_(tr(g.lang, "The expense is recorded."))
                except ValueError as err:
                    db.rollback()
                    flash_(str(err), "err")
            elif act == "delete":
                ex("DELETE FROM expenses WHERE id=?", (to_int(f.get("eid")),), db=db)
                audit(g.user["id"], "expense_deleted", f.get("eid", ""), db=db)
                commit()
                flash_(tr(g.lang, "It is deleted."))
            return redirect(url_for("finance_expenses"))
        a, b, bn, rng = period_arg()
        year, years = chosen_year()
        if year and request.args.get("year") and not (request.args.get("range") or request.args.get("from") or request.args.get("to")):
            # picking a year from the list reads that whole year, not the month that happened to be open before
            a, b = year["starts_on"], year["ends_on"]
            bn = (date.fromisoformat(b) + timedelta(days=1)).isoformat()
            rng = ""
        sql = """SELECT e.*, u.name byname FROM expenses e LEFT JOIN users u ON u.id=e.recorded_by
                 WHERE e.date>=? AND e.date<?"""
        args = [a, bn]
        if year:
            # the year the expense belongs to; it is stamped when the expense is written, so an old bill entered
            # late stays in the year it was paid from
            sql += " AND e.year_id=?"
            args.append(year["id"])
        rows = q(sql + " ORDER BY e.date DESC, e.id DESC", tuple(args), db=db)
        total = sum(r["amount"] for r in rows)
        return render_template("finance/expenses.html", rows=rows, a=a, b=b, rng=rng, total=total, cats=CATEGORIES,
                               methods=EXPENSE_METHODS, today=S.today().isoformat(), year=year, years=years)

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
                flash_(tr(g.lang, "The receipt number is saved."))
            return redirect(request.form.get("next") or url_for("finance_payments"))
        a, b, bn, rng = period_arg()
        status = request.args.get("status", "")
        missing = request.args.get("missing", "")
        sql = """SELECT p.*, u.name, l.number lnum, r.name byname FROM payments p JOIN users u ON u.id=p.student_id
                 LEFT JOIN enrollments e ON e.id=p.enrollment_id LEFT JOIN levels l ON l.id=e.level_id
                 LEFT JOIN users r ON r.id=p.recorded_by WHERE p.paid_at>=? AND p.paid_at<?"""
        args = [a, bn]
        if status:
            sql += " AND p.status=?"
            args.append(status)
        if missing:
            sql += " AND p.status='approved' AND COALESCE(p.receipt_no,'')=''"
        rows = q(sql + " ORDER BY p.paid_at DESC, p.id DESC", tuple(args), db=db)
        total = sum(r["amount"] for r in rows if r["status"] == "approved")
        balances = S.enrollment_money_map(db, [r["enrollment_id"] for r in rows])
        return render_template("finance/payments.html", rows=rows, a=a, b=b, rng=rng, status=status, missing=missing,
                               total=total, today=S.today().isoformat(), balances=balances)

    @app.route("/finance/receivables")
    @need()
    @guard
    def finance_receivables():
        db = get_db()
        only = request.args.get("only", "all")
        term = clean(request.args.get("q"), 60)
        group = to_int(request.args.get("group")) or ""
        a = clean(request.args.get("from"), 10)
        b = clean(request.args.get("to"), 10)
        rows = S.receivables(db, only, term=term, group=group, a=a, b=b)
        # the cards count instalments, not people: one man with two late instalments is in two slices, and each
        # slice carries only the money that is late in it. The cards always describe the whole list, never the
        # slice that is open, so the numbers do not move under him when he clicks from one to the next.
        slices = {k: {"n": 0, "money": 0, "students": 0} for k in ("1-30", "31-60", "61-90", "91+")}
        for r in rows:
            seen = set()
            for part in r.get("late_list") or []:
                cell = slices[part["bucket"]]
                cell["n"] += 1
                cell["money"] += part["left"]
                seen.add(part["bucket"])
            for b_ in seen:
                slices[b_]["students"] += 1
        totals = {"balance": sum(r["balance"] for r in rows),
                  "late": sum(r.get("late_money") or 0 for r in rows),
                  "count": len(rows),
                  "late_count": sum(r.get("late_count") or 0 for r in rows)}
        bucket = request.args.get("bucket", "")
        if bucket not in slices:
            bucket = ""
        shown = [r for r in rows if not bucket or any(p["bucket"] == bucket for p in (r.get("late_list") or []))]
        if bucket:
            for r in shown:
                r["slice_money"] = sum(p["left"] for p in r["late_list"] if p["bucket"] == bucket)
                r["slice_count"] = len([p for p in r["late_list"] if p["bucket"] == bucket])
        return render_template("finance/receivables.html", rows=shown, only=only, totals=totals, slices=slices,
                               bucket=bucket, q=term, group=group, a=a, b=b, today=S.today().isoformat(),
                               groups=q("SELECT id, name FROM groups ORDER BY name", db=db))

    @app.route("/finance/reports")
    @need()
    @guard
    def finance_reports():
        db = get_db()
        a, b, bn, rng = period_arg()
        months = months_between(a, b)
        series = series_between(db, months)
        opening = to_int_setting(db, "opening_balance", 0)
        cats = {}
        for m in months:
            for r in expenses_by_category(db, m):
                cats.setdefault(r["category"], {})[m] = r["total"]
        cat_rows = sorted(((k, sum(v.values()), v) for k, v in cats.items()), key=lambda x: -x[1])
        return render_template("finance/reports.html", series=series, opening=opening, cat_rows=cat_rows,
                               months=months, a=a, b=b, rng=rng, now=S.now())

    @app.route("/finance/opening", methods=["POST"])
    @need("admin", "management", "accountant")
    def finance_opening():
        db = get_db()
        set_setting("opening_balance", str(to_int(request.form.get("opening_balance"))), db=db)
        audit(g.user["id"], "opening_balance", request.form.get("opening_balance", ""), db=db)
        commit()
        flash_(tr(g.lang, "The opening balance is saved."))
        return redirect(url_for("finance_home"))
