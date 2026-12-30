"""ZIA Academy management platform: Flask application."""
import csv
import io
import json
import os
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from functools import wraps
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from flask import (Flask, abort, flash, g, make_response, redirect, render_template, request, send_from_directory,
                   session, url_for, Response)
from markupsafe import Markup, escape
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from . import content as C
from . import seed
from . import seo
from .articles import ARTICLES
from . import prices as PR
from . import services as S
from . import zoom
from . import today as _today
from . import reset as _reset
from . import twofa
from .db import audit, close_db, connect, ex, get_db, get_setting, init_schema, q, set_setting, throttle
from .i18n import DAY_AR, tr
from .landing import LANDING
from .reviews import REVIEWS
from . import article_meta as AM

# a real address shape, not a full RFC parser: something@something.tld, no spaces
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}")

EXAM_AUDIO_EXT = {"mp3", "m4a", "wav", "ogg", "webm", "mp4", "aac"}
PQ_DOC_EXT = {"pdf", "doc", "docx"}

ALLOWED_EXT = {"pdf", "png", "jpg", "jpeg", "mp3", "m4a", "wav", "mp4", "doc", "docx", "ppt", "pptx", "xls", "xlsx", "txt", "zip"}
PROOF_EXT = {"png", "jpg", "jpeg", "pdf"}
_LATIN_RUN = re.compile(r"([A-Za-z][A-Za-z0-9'’\-]*(?:[ ,.;:!?][A-Za-z0-9'’\-]+)*)")
# Every role in the users table needs a home page here. tests/test_roles.py fails the build if one is missing.
HOME = {"owner": "admin_home", "admin": "admin_home", "teacher": "teacher_groups", "student": "student_course",
        "supervisor": "supervisor_dash", "accountant": "finance_home",
        "ops": "admin_today"}


def level_stages(db=None):
    """The stages the owner keeps, in his order, each with its levels in order. One list for the settings page, the
    public roadmap and the pickers, so a stage he adds is in all of them at once."""
    out = []
    for s in q("SELECT * FROM level_stages ORDER BY position, id", db=db):
        rows = q("SELECT * FROM levels WHERE stage_id=? ORDER BY number", (s["id"],), db=db)
        out.append(dict(id=s["id"], name=s["name"], position=s["position"], rows=rows,
                        nums=[r["number"] for r in rows]))
    return out


def active_levels(db=None):
    """The levels a new group or a new booking can pick, and the ones the public roadmap shows."""
    return q("SELECT * FROM levels WHERE active=1 ORDER BY number", db=db)


def create_app(config=None):
    base = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    data_dir = os.environ.get("ZIA_DATA", os.path.join(base, "data"))
    os.makedirs(data_dir, exist_ok=True)
    app = Flask(__name__)
    app.config.update(
        DATABASE=os.path.join(data_dir, "zia.db"),
        UPLOAD_DIR=os.path.join(data_dir, "uploads"),
        MAX_CONTENT_LENGTH=15 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=True,
        PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
        SCHEDULER=os.environ.get("ZIA_SCHEDULER", "1") == "1",
        CHECKS_ON_REQUEST=os.environ.get("ZIA_CHECKS_ON_REQUEST", "1") == "1",
        TESTING=False,
    )
    if config:
        app.config.update(config)
    if app.config.get("TESTING"):   # the test client speaks plain http, so the Secure flag would drop its cookie
        app.config["SESSION_COOKIE_SECURE"] = False
    os.makedirs(app.config["UPLOAD_DIR"], exist_ok=True)
    keyfile = os.path.join(os.path.dirname(app.config["DATABASE"]), "secret.key")
    if not app.config.get("SECRET_KEY"):
        if os.environ.get("ZIA_SECRET"):
            app.config["SECRET_KEY"] = os.environ["ZIA_SECRET"]
        else:
            if not os.path.exists(keyfile):
                with open(keyfile, "w") as f:
                    f.write(secrets.token_hex(32))
                os.chmod(keyfile, 0o600)
            app.config["SECRET_KEY"] = open(keyfile).read().strip()
    db = connect(app.config["DATABASE"])
    init_schema(db)
    seed.init_base(db)
    db.close()
    app.teardown_appcontext(close_db)
    register(app)
    if app.config["SCHEDULER"] and not app.config["TESTING"]:
        start_background(app)
    return app


def start_background(app):
    """Every 10 minutes: scheduled checks (class reminders, exam release, follow-ups)."""
    def loop():
        while True:
            try:
                db = connect(app.config["DATABASE"])
                S.run_checks(db)
                db.commit()
                db.close()
            except Exception as exc:
                app.logger.warning("scheduler error: %s", exc)
            time.sleep(600)
    threading.Thread(target=loop, daemon=True).start()


NOTE_STAFF_ROLES = ("owner", "management", "ops")   # who reads and writes the admin note log


def register(app):
    def clean_orphan_bulk_files():
        """A picture or a video picked in the bulk form is saved before the send, so a preview that was never sent
        leaves a file behind. Anything the messages table does not point at, older than a day, is removed."""
        folder = app.config["UPLOAD_DIR"]
        try:
            used = {r[0] for r in q("SELECT attachment FROM messages WHERE COALESCE(attachment,'')!=''")}
        except Exception:
            return 0
        cut = time.time() - 24 * 3600
        gone = 0
        try:
            for name in os.listdir(folder):
                if not name.startswith("bulk-") or name in used:
                    continue
                path = os.path.join(folder, name)
                try:
                    if os.path.isfile(path) and os.path.getmtime(path) < cut:
                        os.remove(path)
                        gone += 1
                except OSError:
                    continue
        except OSError:
            return gone
        return gone

    def run_checks_once():
        """PythonAnywhere stops idle workers, so the background thread above can die and never come back. The
        scheduled checks (class reminders, exams, one-to-one meetings and their reminders) therefore also run from
        ordinary requests, at most once every nine minutes."""
        try:
            db = get_db()
            try:
                last = float(get_setting("checks_at", "0", db=db) or 0)
            except (TypeError, ValueError):
                last = 0
            if time.time() - last < 540:
                return
            set_setting("checks_at", str(time.time()), db=db)   # claim the slot before doing the work
            db.commit()
            S.run_checks(db)
            clean_orphan_bulk_files()
            db.commit()
        except Exception as exc:  # never break a page because a background check failed
            app.logger.warning("checks on request failed: %s", exc)

    _backup_lock = threading.Lock()

    def backup_async():
        """The nightly archive, taken beside the request and never inside it: the day is claimed first, then a thread
        does the work while the visitor reads the page they asked for. PythonAnywhere free accounts have no scheduled
        tasks, so this is the one place the work can happen without making somebody wait for it."""
        from . import backup as B
        data_dir = os.path.dirname(app.config["DATABASE"])
        try:
            db = get_db()
            last = float(get_setting("backup_at", "0", db=db) or 0)
            if time.time() - last < 86400:
                return
            if not _backup_lock.acquire(blocking=False):
                return                      # another request already started today's copy
        except Exception:
            return
        try:
            set_setting("backup_at", str(time.time()), db=db)
            db.commit()
        except Exception:
            _backup_lock.release()
            return

        def work():
            try:
                path, man = B.make_backup(app.config["DATABASE"], app.config["UPLOAD_DIR"],
                                          os.path.join(data_dir, "backups"))
                app.logger.info("backup taken: %s rows=%s", path, man.get("counts"))
                if B.offsite_configured():
                    off = B.push_offsite(path, data_dir)
                    app.logger.info("off-site copy: ok=%s name=%s error=%s", off["ok"], off["name"], off["error"])
            except Exception as exc:
                app.logger.warning("backup failed: %s", exc)
            finally:
                _backup_lock.release()

        threading.Thread(target=work, name="zia-backup", daemon=True).start()

    def backup_once():
        """Kept for the manual path only: the nightly archive is taken by the scheduled task on the host, never inside
        a visit. A page that made a visitor wait for a backup was the wrong place to put it."""
        try:
            from . import backup as B
            db = get_db()
            last = float(get_setting("backup_at", "0", db=db) or 0)
            if time.time() - last < 86400:
                return
            set_setting("backup_at", str(time.time()), db=db)   # claim the day first, so two requests do not race
            db.commit()
            data_dir = os.path.dirname(app.config["DATABASE"])
            path, man = B.make_backup(app.config["DATABASE"], app.config["UPLOAD_DIR"],
                                      os.path.join(data_dir, "backups"))
            app.logger.info("backup taken: %s rows=%s", path, man.get("counts"))
            # and a copy leaves the account, so a lapsed hosting plan cannot take the data with it. Only when the
            # host has been told where to send it; otherwise the nightly archive stays exactly as it always was
            if B.offsite_configured():
                off = B.push_offsite(path, data_dir)
                app.logger.info("off-site copy: ok=%s name=%s error=%s", off["ok"], off["name"], off["error"])
        except Exception as exc:  # a failed backup must never break a page, but it must be visible
            app.logger.warning("backup failed: %s", exc)

    # ---------- request plumbing ----------
    @app.before_request
    def load():
        g.user = None
        uid = session.get("uid")
        if uid:
            u = q("SELECT * FROM users WHERE id=? AND active=1", (uid,), one=True)
            if u and int(session.get("se", 0) or 0) != int((u["session_epoch"] if "session_epoch" in u.keys() else 0) or 0):
                # the password changed, or the owner signed this account out everywhere: the old session is dead
                session.clear()
                u = None
            if u:
                g.user = u
            else:
                session.clear()
        # The story recordings live under static/ on disk but must not be public: the only way to
        # them is the story_audio route, which checks the session.
        if request.path.startswith("/static/stories/audio/"):
            abort(404)
        g.lang = request.cookies.get("lang", "ar")
        if g.lang not in ("ar", "en"):
            g.lang = "ar"
        # ?lang=en serves the English version at an address of its own, so search engines can
        # index the two languages separately (the cookie alone leaves them one address).
        q_lang = request.args.get("lang")
        if q_lang == "fr" and request.method == "GET" and request.endpoint == "article":
            # French exists on the articles written for the Maghreb, and nowhere else on the site.
            g.lang = "fr"
            g.lang_pinned = True
        elif q_lang in ("ar", "en") and request.method == "GET":
            g.lang = q_lang
            g.lang_pinned = True
        if request.method == "POST" and request.endpoint != "site_seen":
            tok = request.form.get("_csrf") or request.headers.get("X-CSRF")
            if not tok or tok != session.get("csrf"):
                abort(400, "Invalid CSRF token")
        note_site_view()
        if app.config.get("CHECKS_ON_REQUEST") and not app.config.get("TESTING") and request.endpoint != "static":
            run_checks_once()
            backup_async()      # starts a thread and returns: the visitor never waits for the archive

    # ---------- the public site's own visit log ----------
    # First-party and server-side: a random id in a cookie of our own, and one row per page view. It answers what a
    # third-party counter cannot: who looked and left without an account. No visitor is named and nothing is shared.
    # the pages a visitor reads. The login page is not one of them: a session that expires bounces a page's own
    # poll through /login, and counting those would turn one visitor into dozens of visits.
    PUBLIC_VIEWS = {"index": "home", "articles": "article", "article_page": "article", "stories": "story",
                    "register_student": "register"}
    BOT_MARKS = ("bot", "crawl", "spider", "preview", "monitor", "headless", "curl", "wget", "python-", "httpclient")

    def note_site_view():
        g.site_view = None
        if request.method != "GET" or request.endpoint not in PUBLIC_VIEWS:
            return
        ua = (request.headers.get("User-Agent") or "").lower()
        if not ua or any(b in ua for b in BOT_MARKS):
            return
        sid = request.cookies.get("zia_vid") or ""
        if not sid or len(sid) < 12:
            sid = secrets.token_hex(12)
            g.new_vid = sid
        # the team's own browsing is not a visitor: the mark rides on the row, and the row stays in the log
        team = 1 if (g.user and g.user["role"] != "student") else 0
        g.site_view = (S.now().strftime("%Y-%m-%d %H:%M:%S"), S.today().isoformat(), sid,
                       request.path[:120], "page", g.user["id"] if g.user else None, team)

    def write_site_view():
        row = getattr(g, "site_view", None)
        if not row:
            return
        try:
            db = get_db()
            db.execute("""INSERT INTO site_views(at,day,sid,path,kind,user_id,staff) VALUES(?,?,?,?,?,?,?)""", row)
            db.commit()
        except Exception:
            pass

    @app.after_request
    def headers(resp):
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "same-origin"
        # the site is served over HTTPS only, so tell the browser to refuse plain http for it from now on
        if request.is_secure or request.headers.get("X-Forwarded-Proto", "") == "https" or "pythonanywhere" in request.host:
            resp.headers["Strict-Transport-Security"] = "max-age=31536000"
        resp.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; font-src 'self'; script-src 'self'; frame-ancestors 'none'"
        if request.endpoint in PUBLIC_VIEWS and resp.status_code < 400:
            write_site_view()
            vid = getattr(g, "new_vid", "")
            if vid:
                resp.set_cookie("zia_vid", vid, max_age=180 * 24 * 3600, httponly=True, samesite="Lax")
        if request.endpoint == "static":
            # style.css and app.js carry ?v= stamps built from their own bytes, so a changed file arrives under a new
            # address at once; an hour of caching is enough for an unchanged one, and no browser can hold a copy that
            # outlives a deploy
            resp.headers["Cache-Control"] = "public, max-age=3600"
        elif request.endpoint == "story_audio":
            # a recording is a whole megabyte or two: the browser should keep it for the day and
            # stop asking, but a shared cache must not hold a copy. no-store here would push every
            # play of every story through Flask again.
            resp.headers["Cache-Control"] = "private, max-age=86400"
        else:
            resp.headers["Cache-Control"] = "no-store"
        if not seo.indexing():
            # staging: keep every page out of the index, whatever its endpoint
            if request.endpoint not in ("static", "robots_txt", "sitemap_xml"):
                resp.headers["X-Robots-Tag"] = "noindex, nofollow"
        elif request.endpoint != "static" and request.endpoint not in seo.INDEXABLE:
            resp.headers["X-Robots-Tag"] = "noindex, nofollow"
        if getattr(g, "force_noindex", False):
            resp.headers["X-Robots-Tag"] = "noindex, nofollow"
        if getattr(g, "lang_pinned", False):
            resp.set_cookie("lang", g.lang, max_age=365 * 86400, samesite="Lax")
        return resp

    cairo_tz = ZoneInfo("Africa/Cairo")

    @app.template_global()
    def lvword(n):
        """The word after a count of levels, in the form Arabic actually uses: ١ مستوى، مستويان، ٣ مستويات، ١٤ مستوى."""
        try:
            n = int(n or 1)
        except (TypeError, ValueError):
            n = 1
        if g.get("lang", "ar") != "ar":
            return "level" if n == 1 else "levels"
        if n == 2:
            return "مستويان"
        return "مستوى" if (n == 1 or n >= 11) else "مستويات"

    @app.template_global()
    def lvcount(n):
        """How many levels, said the way a person says it: ١ مستوى، ٣ مستويات، ١٤ مستوى."""
        try:
            n = int(n or 1)
        except (TypeError, ValueError):
            n = 1
        if g.get("lang", "ar") != "ar":
            return "%d %s" % (n, lvword(n))
        if n == 2:
            return "مستويان"
        return "%s %s" % (_arn(n), lvword(n))

    @app.template_filter("arn")
    def _arn(n):
        """Every figure on the site is written in Latin digits, 3 in Arabic and in English alike: the owner's rule is
        that a number never changes shape with the language, and never sits beside a word for the same figure."""
        return str(n)

    @app.template_filter("nbparen")
    def _nbparen(text):
        """Keep a bracketed name in one piece, so «(General English)» never splits across two lines on a phone. The
        spaces inside the brackets become non-breaking ones: no tag goes into the page, so nothing can be printed as
        text, and the reader sees the same name it started with."""
        def glue(m):
            return "(" + m.group(1).replace(" ", "\u00a0") + ")"
        return re.sub(r"\(([^)]*)\)", glue, str(text or ""))

    @app.template_filter("dt")
    def _dt(value, fmt=None):
        """Stored times are UTC; the office reads them in Cairo. With no format the day/month order
        follows the interface language: day first in Arabic, month first in English."""
        s = str(value or "").strip()
        if not s:
            return ""
        if fmt is None:
            fmt = "%d/%m/%Y %H:%M" if g.get("lang", "ar") == "ar" else "%m/%d/%Y %H:%M"
        try:
            d = datetime.fromisoformat(s)
        except ValueError:
            return s
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d.astimezone(cairo_tz).strftime(fmt)

    @app.template_filter("d")
    def _d(value):
        """The date alone, in the interface language's day/month order."""
        return _dt(value, "%d/%m/%Y" if g.get("lang", "ar") == "ar" else "%m/%d/%Y")

    @app.template_filter("mo")
    def _mo(value):
        """A stored YYYY-MM month shown as a month name in the interface language."""
        s = str(value or "").strip()
        m = re.match(r"^(\d{4})-(\d{2})$", s)
        if not m or not 1 <= int(m.group(2)) <= 12:
            return s
        names = (["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
                 if g.get("lang", "ar") == "ar" else
                 ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"])
        return "%s %s" % (names[int(m.group(2)) - 1], m.group(1))

    @app.template_filter("sl")
    def _sl(value):
        """A stored "YYYY-MM-DD HH:MM" slot (student-suggested meeting or trial time) shown in the
        interface language's day/month order. Anything unreadable comes back untouched."""
        s = str(value or "").strip()
        if not s:
            return ""
        try:
            d = datetime.fromisoformat(s)
        except ValueError:
            return s
        fmt = "%d/%m/%Y %H:%M" if g.get("lang", "ar") == "ar" else "%m/%d/%Y %H:%M"
        return d.strftime(fmt)

    @app.context_processor
    def inject():
        lang = g.get("lang", "ar")

        def _(text):
            return tr(lang, text)

        def csrf():
            if "csrf" not in session:
                session["csrf"] = secrets.token_hex(16)
            return session["csrf"]

        def once():
            """A one-time token for a money form, so a double click cannot record the same payment twice."""
            tok = secrets.token_urlsafe(9)
            session["_once"] = (session.get("_once") or [])[-25:] + [tok]
            return tok

        def day(i):
            return DAY_AR[int(i)] if lang == "ar" else S.DAYS[int(i)]

        def lvl(row_or_num):
            n = row_or_num if isinstance(row_or_num, int) else row_or_num["number"]
            # one query for the whole request: the levels table is read on almost every row of almost every page
            cache = getattr(g, "_lvl_cache", None)
            if cache is None:
                cache = {x["number"]: x for x in q("SELECT * FROM levels ORDER BY number")}
                g._lvl_cache = cache
            r = cache.get(n) or LEVEL_CACHE.get(n)
            if not r:
                return str(n)
            return r["name_en"]

        def ct_name(key):
            for k, en, ar in C.COURSE_TYPES:
                if k == key:
                    return ar if lang == "ar" else en
            return key

        def who(uid):
            from zia import audit as A
            n, c = A.who(uid)
            return Markup('<span class="who" style="color:%s">%s</span>' % (c, escape(n)))

        def fup_count():
            """The number beside Follow-ups in the sidebar: everything still open or only contacted."""
            if not g.get("user") or g.user["role"] not in ("owner", "admin", "ops", "management"):
                return 0
            if getattr(g, "_fup_count", None) is None:
                g._fup_count = S.open_followups_count(get_db())
            return g._fup_count

        def unread():
            if not g.get("user"):
                return 0
            if getattr(g, "_unread", None) is None:
                g._unread = S.unread_count(get_db(), g.user["id"])
            return g._unread

        def days_text(s):
            # the week reads Saturday to Friday everywhere, whatever order the numbers were stored in
            ds = sorted(S.parse_days(s), key=lambda d: C.DAY_ORDER.index(d) if d in C.DAY_ORDER else 9)
            return " + ".join(day(d) for d in ds)

        page = request.endpoint or ""
        info = getattr(g, "page_meta", None) or seo.meta(page, lang)
        canon = seo.canonical(request.path, lang) if page in seo.INDEXABLE else ""
        from . import courses as _CS
        # «دوراتنا» shows the menu name when a course has one, and skips the pages the owner keeps out of the list
        # the name of a course is spelled in one place only: the course-type list. The menu, the contact form and
        # every form inside the platform all read it from there, so the same eight names show up everywhere.
        nav_courses = [(slug, C.course_label(entry["type"], lang))
                       for slug, entry in _CS.listed() if entry.get("type") and entry.get("in_menu", True)]
        # every course the academy teaches, the ones kept out of the menu included: the contact form offers them all
        pick_courses = [(slug, C.course_label(entry["type"], lang))
                        for slug, entry in _CS.listed() if entry.get("type")]
        return dict(_=_, csrf=csrf, lang=lang, L=LANDING.get(lang, LANDING["en"]), nav_courses=nav_courses, pick_courses=pick_courses,
                    meta_title=info["title"], meta_description=info["description"],
                    robots_meta=seo.robots_meta(), asset_base=seo.base(),
                    canonical=canon, alternates=getattr(g, "page_alternates", None) or (seo.alternates(request.path) if canon else []), ct_name=ct_name, course_types=C.COURSE_TYPES, unread=unread, fup_count=fup_count, prices=prices, msg_text=S.msg_text, C=C, dir="rtl" if lang == "ar" else "ltr", day=day, lvl=lvl, days_text=days_text,
                    me=g.get("user"), who=who, once=once, wa_link=S.wa_link, money=lambda v: "{:,}".format(int(v or 0)), today=S.today().isoformat())

    MONTH_AR = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
    MONTH_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]

    @app.template_global()
    def startpicker(value="", days="", months=2):
        """A calendar that offers only the group's own weekdays, so a start date can never land on a day the group does not meet."""
        today = S.today()
        lg = g.get("lang") or "ar"
        names = MONTH_AR if lg == "ar" else MONTH_EN
        wdays = DAY_AR if lg == "ar" else S.DAYS
        label = ""
        if value:
            try:
                dv = S.parse_date(value)
                label = "%s %d %s" % (wdays[dv.weekday()], dv.day, names[dv.month - 1])
            except ValueError:
                label = value
        out = ['<div class="dp" data-datepicker>']
        out.append('<input type="hidden" name="start_date" value="%s">' % escape(value or ""))
        out.append('<div class="dp-val">%s</div>' % escape(label or ("اختار يوم من أيام المجموعة" if lg == "ar" else "Pick one of the group's days")))
        y, m = today.year, today.month
        for _ in range(months):
            first = datetime(y, m, 1).date()
            out.append('<div class="dp-m"><div class="dp-h">%s %d</div><div class="dp-grid">' % (names[m - 1], y))
            for i in range(7):
                out.append('<span class="dp-w">%s</span>' % wdays[i])
            for _i in range(first.weekday()):
                out.append('<span class="dp-e"></span>')
            d = first
            while d.month == m:
                cls = "dp-d"
                if d < today:
                    cls += " dp-past"
                if value and d.isoformat() == value:
                    cls += " dp-on"
                out.append('<button type="button" class="%s" data-wd="%d" data-date="%s" data-label="%s %d %s">%d</button>'
                           % (cls, d.weekday(), d.isoformat(), wdays[d.weekday()], d.day, names[d.month - 1], d.day))
                d += timedelta(days=1)
            out.append('</div></div>')
            m += 1
            if m > 12:
                m = 1
                y += 1
        out.append('</div>')
        return Markup("".join(out))

    def check_start_day(start_date, days):
        """The picker only offers the group's days; this is the same rule on the server, so a hand-made post cannot slip another day in."""
        if not start_date or not days:
            return
        if not isinstance(days, str):
            days = ",".join(str(x) for x in days)
        try:
            wd = S.parse_date(start_date).weekday()
        except ValueError:
            raise ValueError("Enter a valid start date.")
        if wd not in S.parse_days(days):
            raise ValueError("Start date must be one of the group's days.")

    @app.template_global()
    def asset_v(name):
        """The version stamp on a static file: a hash of the file's own bytes.

        Static files are cached, so the address has to change whenever the content changes, and only then. A stamp
        built from the modification time and the size looks right until a deploy lands with the same size, or until a
        browser keeps a copy it fetched just before the file changed: that is how a visitor was served an old
        stylesheet and saw the contact form broken. The bytes cannot lie about themselves, so the hash is the stamp.
        """
        import hashlib
        import os
        path = os.path.join(app.static_folder, name)
        try:
            st = os.stat(path)
        except OSError:
            return "0"
        key = (path, st.st_mtime_ns, st.st_size)
        cache = app.config.setdefault("_asset_v_cache", {})
        hit = cache.get(name)
        if hit and hit[0] == key:
            return hit[1]
        try:
            with open(path, "rb") as f:
                stamp = hashlib.sha256(f.read()).hexdigest()[:12]
        except OSError:
            return "0"
        cache[name] = (key, stamp)
        return stamp

    @app.template_global()
    def para(text):
        """Arabic paragraphs carry English words and phrases; without isolation the browser reorders
        the punctuation around them and the sentence reads wrong. <bdi> keeps each run in its own
        direction without changing a word of the text."""
        if g.get("lang") != "ar" or not isinstance(text, str):
            return text
        return Markup(_LATIN_RUN.sub(r"<bdi>\1</bdi>", str(escape(text))))

    @app.template_global()
    def mixed(text):
        """A heading that puts a Latin term and its Arabic gloss together flips the number and the word
        around; isolating just that Latin run keeps the term whole and the gloss beside it."""
        if not isinstance(text, str) or not re.search(r"[\u0600-\u06FF]", text):
            return text
        return Markup(re.sub(r"^(\d+\s*-\s*[A-Za-z][A-Za-z0-9 .&'-]*?)\s*(?=\()",
                             r"<bdi>\1</bdi> ", str(escape(text))))

    @app.template_global()
    def jsonld_home():
        lang = g.get("lang", "ar")
        # the home page shows the organisation, the introduction and the vision, so its structured data says exactly
        # that: the courses and the questions live on the pages that show them
        return seo.home_jsonld(lang, LANDING.get(lang, LANDING["en"]), prices()["contact_phone"],
                               asset_base=seo.base(), include_faq=False, include_courses=False)

    @app.errorhandler(403)
    def e403(e):
        return render_template("error.html", code=403, msg="You do not have access to this page."), 403

    @app.errorhandler(404)
    def e404(e):
        """An address the old site used to answer is redirected to the page that owns it now, permanently. This is
        what keeps the rankings the old domain earned. Nothing is redirected until a mapping exists, and the
        catch-all stays empty until the owner switches it on."""
        from . import redirects as R
        try:
            to = R.lookup(get_db(), request.path)
        except Exception:
            to = None
        if to:
            return redirect(to, code=301)
        fallback = ""
        try:
            fallback = (get_setting("old_site_fallback", "") or "").strip()
        except Exception:
            fallback = ""
        if fallback and request.method == "GET":
            return redirect(fallback, code=301)
        return render_template("error.html", code=404, msg="Page not found."), 404



    @app.errorhandler(400)
    def e400(e):
        return render_template("error.html", code=400, msg="The request could not be understood. Go back and try again."), 400

    @app.errorhandler(413)
    def e413(e):
        return render_template("error.html", code=413, msg="File too large (max 15 MB)."), 413

    @app.errorhandler(429)
    def e429(e):
        return render_template("error.html", code=429, msg="Too many tries. Wait a few minutes, then try again."), 429

    @app.errorhandler(500)
    def e500(e):
        """A broken page is the one place a person must not read a stack trace. The detail goes to the log; the
        page says, in his own language, that it broke and what to do."""
        try:
            app.logger.exception("unhandled error on %s", request.path)
        except Exception:
            pass
        # the alarm: a record the owner can see, and a notification, because this host cannot send mail.
        # The signed-in person is read with a subscript, not .get(): the row object has no .get, and that raised
        # before anything was written, which is why every fault on a signed-in page went unrecorded.
        try:
            from . import errors as E
            real = getattr(e, "original_exception", None) or e
            uid = None
            try:
                u = g.get("user")
                uid = u["id"] if u is not None else None
            except Exception:
                uid = None
            E.alert(app.config["DATABASE"], real, request.path, request.method, uid)
        except Exception:
            # a failure inside the alarm must not be silent too: it goes to the host's own log
            try:
                app.logger.exception("the error log itself failed on %s", request.path)
            except Exception:
                pass
        return render_template("error500.html", lang=g.get("lang", "ar")), 500

    # The owner runs the academy, so he holds every staff role. Teacher and student pages are personas, not
    # permissions, so he does not inherit those.
    OWNER_INHERITS = {"admin", "management", "ops", "supervisor", "accountant", "hr"}

    def need(*roles):
        roles = set(roles)
        if roles & OWNER_INHERITS:
            roles.add("owner")

        def deco(fn):
            @wraps(fn)
            def wrap(*a, **kw):
                if not g.user:
                    return redirect(url_for("login", next=request.path))
                if g.user["must_change_password"] and request.endpoint not in ("password", "logout"):
                    return redirect(url_for("password"))
                if roles and g.user["role"] not in roles:
                    abort(403)
                return fn(*a, **kw)
            return wrap
        return deco

    LEVEL_CACHE = {}

    def chosen_year():
        """The year the lists are read in. The open one by default, and the owner can step back to an older one."""
        db = get_db()
        ys = q("SELECT * FROM years ORDER BY starts_on DESC", db=db)
        if not ys:
            return None, []
        want = to_int(request.args.get("year") or session.get("year"))
        cur = next((y for y in ys if y["id"] == want), None)
        if cur is None:
            cur = next((y for y in ys if y["status"] == "open"), ys[0])
        session["year"] = cur["id"]
        return cur, ys

    def prices():
        d = {k: get_setting(k) for k in C.DEFAULT_SETTINGS if k.startswith(("price", "offer", "contact", "show_prices"))}
        d["offer_days"] = None
        if d.get("offer_ends"):
            try:
                d["offer_days"] = (S.parse_date(d["offer_ends"]) - S.today()).days
            except ValueError:
                pass
        return d

    def flash_(msg, cat="ok"):
        flash(msg, cat)

    def back(default):
        return redirect(request.form.get("next") or request.referrer or url_for(default))

    def new_password():
        return secrets.token_urlsafe(9)

    def clean(s, n=200):
        return (s or "").strip()[:n]

    def form_days(f):
        """Day numbers from the form: one "5,1" value from the pair select, or several checkbox values."""
        out = []
        for chunk in f.getlist("days"):
            for part in str(chunk).replace(" ", "").split(","):
                if part:
                    out.append(int(part))
        return out

    def to_int(v, d=0):
        try:
            return int(v)
        except (TypeError, ValueError):
            return d

    def save_upload(f, allowed, prefix, max_mb=None):
        """Saves one upload and returns its stored name. The host caps every request at 15 MB; a kind that never
        needs that much says so here, so a screenshot of a transfer cannot arrive as 15 MB."""
        if not f or not f.filename:
            return ""
        ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
        if ext not in allowed:
            raise ValueError("File type not allowed.")
        if max_mb:
            pos = f.stream.tell() if hasattr(f.stream, "tell") else 0
            f.stream.seek(0, 2)
            size = f.stream.tell()
            f.stream.seek(pos)
            if size > max_mb * 1024 * 1024:
                raise ValueError(tr(g.lang, "The file is too large.") + " (%d MB)" % max_mb)
        name = "%s-%s-%s" % (prefix, secrets.token_hex(6), secure_filename(f.filename) or "file." + ext)
        f.save(os.path.join(app.config["UPLOAD_DIR"], name))
        return name

    def claim_once(tok):
        """True the first time a money form's token is used, False on a repeat submit."""
        lst = session.get("_once") or []
        if not tok or tok not in lst:
            return False
        lst.remove(tok)
        session["_once"] = lst
        return True

    def commit():
        get_db().commit()
        try:  # the money cache is per request and must not survive a save
            if getattr(g, "_enr_money", None):
                g._enr_money = {}
        except Exception:
            pass

    # ---------- public site, sign in, register ----------
    @app.route("/healthz")
    def healthz():
        from . import r3 as _r3
        pil, cert = "", False
        try:
            _r3.ensure_pil()
            from PIL import __version__ as pil
            cert = _r3.certificate_ready()
        except Exception:
            pass
        return {"ok": True, "round": 3, "pillow": pil, "cert": cert}

    @app.route("/")
    def index():
        if g.user:
            dest = HOME.get(g.user["role"])
            if not dest:  # a role added to the users table but not to HOME must not 500 the sign-in
                return render_template("error.html", code=403, msg="This account has no home page yet."), 403
            return redirect(url_for(dest))
        # each course shows its own rows and its own prices on the homepage, with its own labels
        price_courses = []
        for c in q("SELECT * FROM courses WHERE active=1 ORDER BY position, id"):
            rows = [dict(o) for o in q("""SELECT * FROM offers WHERE active=1 AND course_id=?
                                          ORDER BY kind, levels, position, id""", (c["id"],))]
            if rows:
                price_courses.append(dict(c, rows=rows))
        from . import courses as CS
        return render_template("public/home.html", levels=active_levels(), stages=level_stages(), reviews=REVIEWS,
                               price_courses=price_courses, home_courses=CS.listed())

    @app.route("/t/seen", methods=["POST"])
    def site_seen():
        """The public page tells the server when a visitor actually got to the courses or the levels. On a one-page
        site that is the only honest way to count "looked around", and it stays first-party."""
        data = request.get_json(silent=True) or {}
        which = data.get("section")
        if which not in ("courses", "levels", "prices"):
            return ("", 204)
        sid = request.cookies.get("zia_vid") or ""
        if sid:
            try:
                ex("""INSERT INTO site_views(at,day,sid,path,kind,user_id,staff) VALUES(?,?,?,?,?,?,?)""",
                   (S.now().strftime("%Y-%m-%d %H:%M:%S"), S.today().isoformat(), sid, "/#" + which, which,
                    g.user["id"] if g.user else None,
                    1 if (g.user and g.user["role"] != "student") else 0))
                commit()
            except Exception:
                pass
        return ("", 204)

    @app.route("/contact", methods=["POST"])
    def contact_send():
        """The short form on the home page: a name, a number, the course he wants, and online or the branch.

        It writes a lead in the sales queue, so the person is in one place the academy can act on, and answers on the
        page itself. WhatsApp stays as the second way to reach us, not the only proof that the message went anywhere.
        """
        from . import sales as SL
        lang = g.get("lang", "ar")
        db = get_db()
        name = (request.form.get("name") or "").strip()[:80]
        phone = (request.form.get("phone") or "").strip()[:20]
        course = (request.form.get("course") or "").strip()[:60]
        mode = (request.form.get("mode") or "").strip()[:10]
        from . import courses as _CS
        # the picker offers exactly the courses the site lists, and the lead carries the one he chose
        wanted = dict((slug, C.course_label(entry["type"], lang))
                      for slug, entry in _CS.listed() if entry.get("type"))
        if course not in wanted:
            course = ""
        if mode not in ("online", "branch"):
            mode = ""
        flat = re.sub(r"[\s-]", "", phone)
        ok_phone = re.fullmatch(r"(\+?20|0)?1[0125]\d{8}", flat) is not None
        if not name or not ok_phone:
            return redirect(url_for("index") + "?sent=0#contact")
        if not throttle("contact:%s" % (request.remote_addr or "-"), 4, 3600, db=db):
            return redirect(url_for("index") + "?sent=0#contact")
        course_word = wanted.get(course, "—")
        mode_word = {"online": "أونلاين", "branch": "الفرع في المنصورة"}.get(mode, "—")
        owner = q("""SELECT id FROM users WHERE active=1 AND role IN ('sales','ops','admin')
                     ORDER BY role='sales' DESC, id LIMIT 1""", one=True, db=db)
        SL.add_lead(db, name, phone, "فورم الموقع", owner["id"] if owner else None,
                    note="فورم التواصل: %s · %s" % (course_word, mode_word))
        S.notify_staff(db, "contact_form", "%s left a number on the site (%s, %s).", args=(name, course_word, mode_word))
        db.commit()
        return redirect(url_for("index") + "?sent=1#contact")

    @app.route("/why")
    def why_page():
        """What ZIA is, why it teaches the way it does, and how a learner moves through it: the long reading that
        used to sit in the middle of the home page."""
        g.page_meta = seo.meta("why_page", g.get("lang", "ar"))
        return render_template("public/why.html")

    @app.route("/terms")
    def terms_page():
        """The terms a visitor agrees to at registration, and the enrollment terms and privacy policy under them."""
        from . import consent as CNS
        g.page_meta = seo.meta("terms", g.get("lang", "ar"))
        tpl = "public/terms_en.html" if g.get("lang", "ar") == "en" else "public/terms.html"
        return render_template(tpl, terms_version=CNS.TERMS_VERSION)

    @app.route("/admin/consents")
    @need("owner")
    def admin_consents():
        """Who agreed to the terms, when, and to which version: the record behind the box on the register page."""
        from . import consent as CNS
        db = get_db()
        roles = {"student": tr(g.lang, "Student"), "teacher": tr(g.lang, "Teacher"), "owner": tr(g.lang, "Owner"),
                 "admin": tr(g.lang, "Admin"),
                 "supervisor": tr(g.lang, "Supervisor"), "accountant": tr(g.lang, "Accountant")}
        return render_template("admin/consents.html", rows=CNS.rows(db), version=CNS.TERMS_VERSION,
                               total=CNS.count(db), roles=roles)

    @app.route("/how-it-works")
    def how_page():
        """How a learner actually moves through ZIA: the five steps and the follow-up system, on their own page.

        They used to sit inside «لماذا ZIA», where a visitor reading about the academy got the whole method as well.
        Two questions, two pages: why ZIA, and how it works.
        """
        g.page_meta = seo.meta("how_page", g.get("lang", "ar"))
        return render_template("public/how.html")

    @app.route("/test", methods=["GET", "POST"])
    def quick_test():
        """The free test, behind an account.

        Registration comes first, and the reason is in his words: so the person's name, number and result sit in one
        place the academy can act on. The result becomes a lead in the queue with the level in its note, the same
        result is written on the student's own file, and the academy calls him about it. A visitor who lands here
        without an account reads what the test is and gets two doors, register or sign in; he cannot take it.
        """
        from . import quicktest as QT
        db = get_db()
        lang = g.get("lang", "ar")
        g.page_meta = seo.meta("quick_test", lang)
        student = g.user if (g.user and g.user["role"] == "student") else None
        if request.method == "POST" and student:
            form = {k: v for k, v in request.form.items()}
            qs = QT.questions(db)
            if not throttle("quicktest:%s" % student["id"], 6, 3600):
                return render_template("public/test.html", stage="test", qs=qs, me=student,
                                       error=tr(lang, "You tried the test more than once in a short time. Try again in a little while.")), 429
            answers = {k[1:]: v for k, v in form.items() if k.startswith("q") and k[1:].isdigit()}
            right = QT.score(db, answers, qs)
            level = QT.estimate(db, right)
            QT.save_lead(db, student["name"], student["phone"] or "", level, right, student_id=student["id"])
            QT.note_on_file(db, student["id"], level, right)
            S.notify_staff(db, "quick_test", "%s finished the online placement test: %s.",
                           args=(student["name"], level["name"] if level else "—"),
                           link="/admin/today", dedupe="qt-u%s" % student["id"], admins_first=True)
            audit(student["id"], "quick_test", "%s/%s" % (right, QT.COUNT), db=db)
            db.commit()
            session["qt_result"] = dict(level=level, right=right, total=QT.COUNT)
            return redirect(url_for("quick_test", done=1))
        if student:
            if request.args.get("done") and session.get("qt_result"):
                return render_template("public/test.html", stage="result", result=session["qt_result"], me=student)
            return render_template("public/test.html", stage="test", qs=QT.questions(db), me=student)
        return render_template("public/test.html", stage="intro")

    @app.route("/reviews")
    def reviews_page():
        """The reviews on their own page, with the rating the academy actually has as structured data."""
        from .reviews import REVIEWS, GOOGLE, checked_note
        lang = g.get("lang", "ar")
        g.page_meta = seo.meta("reviews_page", lang)
        # the rating, the count and the day they were read from Google all come from one place, so they cannot drift apart
        return render_template("public/reviews.html", reviews=REVIEWS, g_rating=GOOGLE["rating"],
                               g_count=GOOGLE["count"], g_checked=checked_note(lang), g_cid=GOOGLE["cid"],
                               jsonld=seo.reviews_jsonld(lang, REVIEWS, float(GOOGLE["rating"]), GOOGLE["count"], seo.base()))

    @app.route("/faq")
    def faq_page():
        """The questions and answers, on their own page, with their own structured data."""
        lang = g.get("lang", "ar")
        g.page_meta = seo.meta("faq_page", lang)
        return render_template("public/faq.html", jsonld=seo.faq_jsonld(lang, LANDING.get(lang, LANDING["en"]), seo.base()))

    @app.route("/courses")
    def course_index():
        """The courses page: every course on its own line, so the home page can stay short."""
        from . import courses as CS
        lang = g.get("lang", "ar")
        # the card carries the same name as the menu and the register list, so the site never spells a course twice
        items = [(slug, entry, C.course_label(entry["type"], lang) if entry.get("type") else entry[lang]["h1"])
                 for slug, entry in CS.listed()]
        g.page_meta = {"title": "دوراتنا | ZIA Academy" if lang == "ar" else "Our courses | ZIA Academy",
                       "description": ("كل دورة في صفحتها: هي إيه، ولمين، وإزاي تبدأ. أو اعمل اختبار تحديد المستوى المجاني."
                                       if lang == "ar" else
                                       "Every course on its own page: what it is, who it is for, and how to start.")}
        return render_template("public/courses.html", items=items, lang=lang,
                               jsonld=CS.index_jsonld(items, lang, seo.base()))

    @app.route("/courses/<slug>")
    def course_page(slug):
        """One page per search question: the answer at the top, the facts under it, then the questions people ask.
        The level list comes from the levels table so the page cannot promise a level the academy does not run."""
        from . import courses as CS
        if slug in CS.RETIRED:
            # a page the owner retired: the old address goes to the list rather than sitting at 200 or 404, and an
            # English visitor keeps his language on the way
            target = CS.RETIRED[slug]
            if request.args.get("lang") == "en":
                target += "?lang=en"
            return redirect(target, code=301)
        shell = CS.draft(slug)
        if shell:
            # a page with its frame built and the owner's text still to come: nothing is invented, and the page
            # stays out of the index and out of the courses list until he writes it
            g.force_noindex = True
            g.page_meta = {"title": "ZIA Academy", "description": ""}
            return render_template("public/course_draft.html", slug=slug, slots=shell["slots"],
                                   robots_meta="noindex, nofollow")
        data = CS.get(slug)
        if not data:
            abort(404)
        lang = g.get("lang", "ar")
        page = data.get(lang) or data["ar"]
        g.page_meta = {"title": page["meta_title"], "description": page["meta_desc"]}
        levels = q("""SELECT number, name_en, cefr, weeks, lectures, per_week FROM levels
                      WHERE active=1 ORDER BY number""")
        # the numbers on the page are counted from the levels table, never typed: how many levels this course
        # covers, how many lectures that is in total and per level, and how long a level runs. A course with no
        # range of its own gets no level count rather than an invented one.
        rng = data.get("range") or {}
        picked = [r for r in levels if rng.get("from") and rng["from"] <= r["number"] <= rng["to"]]
        per = picked or levels
        nums = {
            "levels": len(picked),
            "lectures": max([r["lectures"] for r in per], default=0),
            "per_week": max([r["per_week"] for r in per], default=0),
            "weeks": max([r["weeks"] for r in per], default=0),
            "total": sum(r["lectures"] for r in picked),
            # a course with no stretch of the ladder stated gets no numbers at all, rather than the general ones
            "known": bool(rng.get("from")),
        }
        # the stages of the ladder this course covers: the stage names and the level names come from the settings
        # tables exactly as the owner wrote them, and a stage with no level inside the course's range is left out
        stg = []
        for st in (level_stages(get_db()) if rng.get("from") else []):
            inside = [r for r in st["rows"] if r["active"] and rng["from"] <= r["number"] <= rng["to"]]
            if inside:
                stg.append({"name": st["name"], "count": len(inside),
                            "levels": [r["name_en"] for r in inside],
                            # a chip under a card that already says A1 does not say A1 again: «A1 Low» reads «Low»
                            "chips": [r["name_en"][len(st["name"]) + 1:] if r["name_en"].startswith(st["name"] + " ")
                                      else r["name_en"] for r in inside]})
        from . import course_theme as CT
        return render_template("public/course.html", c=page, slug=slug, levels=levels, nums=nums, stg=stg, lang=lang,
                               theme=CT.get(slug),
                               jsonld=CS.jsonld(slug, page, lang, seo.base()))

    @app.route("/articles")
    def articles():
        published = [a for a in ARTICLES if not a.get("draft")]
        return render_template("public/articles.html", articles=published, AM=AM,
                               jsonld=seo.article_list_jsonld(g.lang, published))

    @app.route("/articles/<slug>")
    def article(slug):
        from . import courses as CS
        for a in ARTICLES:
            if a["slug"] == slug:
                langs = seo.article_langs(a)
                if g.lang not in langs:
                    # French is written only for the articles that carry it; the rest have no French page
                    if g.lang == "fr":
                        abort(404)
                    g.lang = "ar" if "ar" in langs else "en"
                if a.get("draft"):
                    # a draft is reachable by its link for a preview and stays out of every index
                    g.force_noindex = True
                g.page_meta = seo.article_meta(a, g.lang)
                g.page_alternates = seo.article_alternates(a)
                published = [x for x in ARTICLES if not x.get("draft")]
                cs = AM.COURSE.get(slug)
                cpage = CS.COURSES.get(cs) if cs else None
                if cpage and g.lang == "fr":
                    course = (cs, C.course_label_fr(cpage.get("type") or ""))
                elif cpage:
                    course = (cs, (cpage.get(g.lang) or cpage["en"])["h1"])
                else:
                    course = None
                return render_template("public/article.html", a=a, AM=AM, course=course,
                                       related=AM.related(slug, published), jsonld=seo.article_jsonld(a, g.lang))
        abort(404)

    @app.route("/stories")
    def stories():
        from . import stories as lib
        # a signed-out visitor sees the hero, the level tabs and the free-account box;
        # the stories themselves open once they have an account
        if not g.user:
            return render_template("public/stories.html", levels=lib.LEVELS, cur_level=None, story=None,
                                   total=len(lib.STORIES), txt=lib.TXT[g.lang])
        lv, story = lib.pick(request.args.get("level"), request.args.get("story"))
        return render_template("public/stories.html", levels=lib.LEVELS, cur_level=lv, story=story,
                               total=len(lib.STORIES), txt=lib.TXT[g.lang])

    @app.route("/media/story-audio/<path:name>")
    def story_audio(name):
        """The story recordings and the word clips. The files sit under static/ on disk, but they
        are not served from there (see the guard in load()): this route asks for a session first,
        so a signed-out request gets a refusal instead of a file. conditional=True keeps Range
        requests working, so seeking in the player still works; the private cache header keeps the
        browser from re-fetching on every play without letting a shared cache keep a copy."""
        from . import stories as lib
        if not g.user:
            abort(403)
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*\.mp3", name):
            abort(404)
        folder = os.path.join(app.root_path, "static", lib.AUDIO_DIR)
        resp = send_from_directory(folder, name, conditional=True, max_age=0)
        resp.headers["Cache-Control"] = "private, max-age=86400"
        resp.headers["X-Content-Type-Options"] = "nosniff"
        return resp

    @app.route("/lang/<code>")
    def set_lang(code):
        # back to where the visitor was, dropping any ?lang= so the switch is not undone by it
        nxt = request.referrer or url_for("index")
        parts = urlsplit(nxt)
        if parts.netloc and parts.netloc != request.host:
            nxt = url_for("index")
        else:
            keep = [(k, v) for k, v in parse_qsl(parts.query) if k != "lang"]
            nxt = urlunsplit(("", "", parts.path or "/", urlencode(keep), parts.fragment))
        resp = make_response(redirect(nxt))
        if code in ("ar", "en"):
            resp.set_cookie("lang", code, max_age=365 * 86400, samesite="Lax")
        return resp

    @app.route("/robots.txt")
    def robots_txt():
        return Response(seo.robots_txt(), mimetype="text/plain")

    @app.route("/sitemap.xml")
    def sitemap_xml():
        extra = ["/articles"] + ["/articles/" + a["slug"] for a in ARTICLES if not a.get("draft")]
        fr = ["/articles/" + a["slug"] for a in ARTICLES if not a.get("draft") and "fr" in a]
        return Response(seo.sitemap_xml(extra, fr), mimetype="application/xml")

    def find_login(ident):
        ident = clean(ident).lower()
        if "@" in ident:
            return q("SELECT * FROM users WHERE email=? AND active=1", (ident,), one=True)
        ph = S.norm_phone(ident)
        return q("SELECT * FROM users WHERE phone=? AND phone!='' AND active=1", (ph,), one=True) if ph else None

    def start_session(u):
        session.clear()
        session.permanent = True
        session["uid"] = u["id"]
        # this browser session is this account from now on: the team's visits are marked, so the site's numbers
        # count the visitors and not the people running the place
        vid = request.cookies.get("zia_vid") or ""
        if vid:
            try:
                db_ = get_db()
                db_.execute("UPDATE site_views SET user_id=?, staff=? WHERE sid=?",
                            (u["id"], 0 if u["role"] == "student" else 1, vid))
                db_.commit()
            except Exception:
                pass
        # the stamp this session was born with: change the password and every older session stops matching
        try:
            session["se"] = int(u["session_epoch"] or 0)
        except (IndexError, KeyError, TypeError):
            session["se"] = 0
        session["csrf"] = secrets.token_hex(16)

    def safe_next(default=None):
        nxt = request.values.get("next", "")
        return nxt if nxt.startswith("/") and not nxt.startswith("//") else default

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if g.user:
            return redirect(url_for("index"))
        if request.method == "POST":
            ident = clean(request.form.get("email")).lower()
            # phone is the account's real key, so a number typed here has to be a valid Egyptian mobile;
            # an email still works when the account has one.
            if "@" not in ident:
                ident = S.norm_phone(ident)
                if not re.fullmatch(r"01[0125][0-9]{8}", ident or ""):
                    flash_(tr(g.lang, "Enter your Egyptian mobile number, like 01012345678, or your email."), "err")
                    return render_template("login.html"), 400
            ip = request.remote_addr or ""
            fails = q("SELECT COUNT(*) c FROM login_attempts WHERE (email=? OR ip=?) AND at>datetime('now','-15 minutes') AND email!='register'",
                      (ident, ip), one=True)["c"]
            if fails >= 8:
                flash_(tr(g.lang, "Too many attempts. Try again in 15 minutes."), "err")
                return render_template("login.html"), 429
            u = find_login(ident)
            if u and check_password_hash(u["password_hash"], request.form.get("password", "")):
                if second_factor_needed(u):
                    # the password was right; the code comes before any session exists
                    session["pending_2fa"] = u["id"]
                    session["pending_2fa_next"] = safe_next(url_for("index"))
                    session.permanent = False
                    commit()
                    return redirect(url_for("login_2fa"))
                start_session(u)
                ex("DELETE FROM login_attempts WHERE email=?", (ident,))
                audit(u["id"], "login")
                commit()
                return redirect(safe_next(url_for("index")))
            ex("INSERT INTO login_attempts(email,ip) VALUES(?,?)", (ident, ip))
            commit()
            flash_(tr(g.lang, "Wrong email, phone or password."), "err")
            return render_template("login.html"), 401
        return render_template("login.html")

    def twofa_on():
        return get_setting("twofa_enabled") == "1"

    def second_factor_needed(u):
        """Only an owner or admin account that has enrolled is asked for a code, and only while the platform switch
        is on. An account that never enrolled signs in exactly as it does today."""
        return bool(twofa_on() and u and u["role"] in ("owner", "admin")
                    and u["totp_enabled"] and u["totp_secret"])

    @app.route("/login/2fa", methods=["GET", "POST"])
    def login_2fa():
        """The second step: a six-digit code, or one of the recovery codes if the phone is gone."""
        uid = session.get("pending_2fa")
        if not uid:
            return redirect(url_for("login"))
        db = get_db()
        u = q("SELECT * FROM users WHERE id=? AND active=1", (uid,), one=True)
        if not u:
            session.pop("pending_2fa", None)
            return redirect(url_for("login"))
        if request.method == "POST":
            from .secrets import decrypt as _dec
            code = clean(request.form.get("code"), 20)
            if request.form.get("use_recovery"):
                left, used = twofa.take_recovery(u["totp_recovery"], code)
                if used:
                    ex("UPDATE users SET totp_recovery=? WHERE id=?", (left, uid), db=db)
                    audit(uid, "login_2fa_recovery", "", db=db)
                    commit()
                    nxt = session.pop("pending_2fa_next", None) or url_for("index")
                    session.pop("pending_2fa", None)
                    start_session(u)
                    flash_(tr(g.lang, "One recovery code was used. The rest still work."))
                    return redirect(nxt)
                flash_(tr(g.lang, "That recovery code is not right, or it was used already."), "err")
            elif twofa.verify(_dec(u["totp_secret"] or ""), code):
                audit(uid, "login_2fa", "", db=db)
                commit()
                nxt = session.pop("pending_2fa_next", None) or url_for("index")
                session.pop("pending_2fa", None)
                start_session(u)
                return redirect(nxt)
            else:
                audit(uid, "login_2fa_failed", "", db=db)
                commit()
                flash_(tr(g.lang, "The code is not right. Check the app and try again."), "err")
            return render_template("login_2fa.html"), 401
        return render_template("login_2fa.html")

    @app.route("/admin/twofa", methods=["GET", "POST"])
    @need("owner", "admin")
    def admin_twofa():
        """Switching two-factor on: the platform switch (owner only) and the account's own enrolment. Nothing here
        can lock anyone out, because the switch alone asks nobody for a code."""
        from .secrets import decrypt as _dec, encrypt as _enc
        db = get_db()
        u = q("SELECT * FROM users WHERE id=?", (g.user["id"],), one=True, db=db)
        new_codes = None
        if request.method == "POST":
            act = request.form.get("action")
            if act == "switch":
                if g.user["role"] != "owner":
                    abort(403)
                set_setting("twofa_enabled", "1" if request.form.get("on") else "0")
                audit(g.user["id"], "twofa_switch", get_setting("twofa_enabled"), db=db)
                commit()
                flash_(tr(g.lang, "Saved."))
                return redirect(url_for("admin_twofa"))
            if act == "start":
                secret = twofa.new_secret()
                ex("UPDATE users SET totp_secret=?, totp_enabled=0, totp_recovery=NULL WHERE id=?",
                   (_enc(secret), u["id"]), db=db)
                commit()
                return redirect(url_for("admin_twofa"))
            if act == "confirm":
                secret = _dec(u["totp_secret"] or "")
                if not secret:
                    flash_(tr(g.lang, "Start again: there is no secret to confirm."), "err")
                    return redirect(url_for("admin_twofa"))
                if not twofa.verify(secret, clean(request.form.get("code"), 10)):
                    flash_(tr(g.lang, "The code is not right. Check the app and try again."), "err")
                    return redirect(url_for("admin_twofa"))
                codes = twofa.new_recovery_codes()
                import json as _json
                ex("UPDATE users SET totp_enabled=1, totp_confirmed_at=datetime('now'), totp_recovery=? WHERE id=?",
                   (_json.dumps([twofa.hash_code(c) for c in codes]), u["id"]), db=db)
                audit(g.user["id"], "twofa_enabled", "", db=db)
                commit()
                new_codes = codes
            if act == "off":
                secret = _dec(u["totp_secret"] or "")
                ok = twofa.verify(secret, clean(request.form.get("code"), 10))
                if not ok:
                    left, used = twofa.take_recovery(u["totp_recovery"], clean(request.form.get("code"), 20))
                    ok = used
                if not ok:
                    flash_(tr(g.lang, "Enter a current code to turn it off."), "err")
                    return redirect(url_for("admin_twofa"))
                ex("UPDATE users SET totp_enabled=0, totp_secret=NULL, totp_recovery=NULL WHERE id=?", (u["id"],), db=db)
                audit(g.user["id"], "twofa_disabled", "", db=db)
                commit()
                flash_(tr(g.lang, "Two-factor is off for this account."))
                return redirect(url_for("admin_twofa"))
        u = q("SELECT * FROM users WHERE id=?", (g.user["id"],), one=True, db=db)
        secret = _dec(u["totp_secret"] or "") if u["totp_secret"] else ""
        return render_template("admin/twofa.html", u=u, on=twofa_on(), secret=secret,
                               uri=twofa.otpauth_uri(secret, u["email"] or u["phone"] or str(u["id"])) if secret else "",
                               new_codes=new_codes, enrolled=bool(u["totp_enabled"]),
                               codes_left=len(__import__("json").loads(u["totp_recovery"] or "[]")))

    @app.route("/register", methods=["GET", "POST"])
    def register_student():
        """One page, three doors: a course, the free placement test, or the free development plan.

        His words, 25 December: the man who walks in and is not ready to pay yet wants something free, and a long
        form wears him out. So the page opens on the choice and only the course asks for the whole form. The two
        free doors ask for a name, a mobile number and how he heard of us. Everything else stays empty on the same
        record (one users row and one students row in both cases) and the office completes it from his page when he
        is ready to book.
        """
        if g.user:
            return redirect(url_for("index"))
        if not S.owners_exist(get_db()):
            return redirect(url_for("setup"))
        doors = ("course", "test", "plan")
        if request.method == "POST":
            f = request.form
            # a post that names no door is the long form, so an old link or an old page keeps working unchanged
            door = f.get("intent") if f.get("intent") in doors else "course"
            # the account is the mobile number, and the email is now asked for as well: he signs in with either one.
            # Staff accounts created by an owner keep their own email and sign in the same way.
            name, phone = clean(f.get("name"), 80), S.norm_phone(f.get("phone"))
            email = clean(f.get("email"), 120).lower()
            pw = f.get("password", "")
            ct, mode = f.get("course_type", ""), f.get("mode", "online")
            err = None
            if door == "course":
                if not name:
                    err = "Enter your name."
                elif not re.fullmatch(r"01[0125][0-9]{8}", phone):
                    err = "Enter an Egyptian mobile number, like 01012345678."
                elif not EMAIL_RE.fullmatch(email or ""):
                    err = "Enter a valid email address, like name@example.com."
                elif q("SELECT 1 FROM users WHERE lower(email)=?", (email,), one=True):
                    err = "This email is already used. Sign in instead."
                elif not clean(f.get("hear_about"), 120):
                    err = "Tell us how you heard about us."
                elif len(pw) < 8:
                    err = "Password must be at least 8 characters."
                elif pw != f.get("password2", ""):
                    err = "Passwords do not match."
                elif f.get("terms") != "1":
                    err = "Tick the box to agree to the terms and conditions first."
                elif ct not in C.CT_KEYS or mode not in C.MODES:
                    err = "Choose a course type."
                elif phone and q("SELECT 1 FROM users WHERE phone=?", (phone,), one=True):
                    err = "This phone number is already registered. Sign in instead."
                elif q("SELECT COUNT(*) c FROM login_attempts WHERE email='register' AND ip=? AND at>datetime('now','-1 hour')", (request.remote_addr or "",), one=True)["c"] >= 10:
                    err = "Too many attempts. Try again in 15 minutes."
            else:
                # three answers and he is in: no email, no password, and no course to choose before he knows us
                if not name:
                    err = "Enter your name."
                elif not re.fullmatch(r"01[0125][0-9]{8}", phone):
                    err = "Enter an Egyptian mobile number, like 01012345678."
                elif not clean(f.get("hear_about"), 120):
                    err = "Tell us how you heard about us."
                elif phone and q("SELECT 1 FROM users WHERE phone=?", (phone,), one=True):
                    err = "This phone number is already registered. Sign in instead."
                elif f.get("terms") != "1":
                    err = "Tick the box to agree to the terms and conditions first."
                elif q("SELECT COUNT(*) c FROM login_attempts WHERE email='register' AND ip=? AND at>datetime('now','-1 hour')", (request.remote_addr or "",), one=True)["c"] >= 10:
                    err = "Too many attempts. Try again in 15 minutes."
            if err:
                flash_(tr(g.lang, err), "err")
                return render_template("register.html", form=f, intent=door), 400
            ex("INSERT INTO login_attempts(email,ip) VALUES('register',?)", (request.remote_addr or "",))
            hear = clean(f.get("hear_about"), 120)
            if door == "course":
                uid = ex("INSERT INTO users(name,email,phone,role,password_hash,lang) VALUES(?,?,?,?,?,?)",
                         (name, email, phone, "student", generate_password_hash(pw), g.lang))
                ex("INSERT INTO students(user_id,course_type,mode,format,hear_about) VALUES(?,?,?,?,?)",
                   (uid, ct, mode, "private" if f.get("format") == "private" else "group", hear))
                where = safe_next(url_for("placement"))
            else:
                # the number is the account and he is inside it the moment he sends the form. The course, the mode
                # and the group type stay empty until the office knows them, and the free door he came through is
                # the one the record opens on.
                uid = ex("INSERT INTO users(name,email,phone,role,password_hash,lang) VALUES(?,?,?,?,?,?)",
                         (name, None, phone, "student", generate_password_hash(secrets.token_urlsafe(24)), g.lang))
                ex("INSERT INTO students(user_id,course_type,mode,format,hear_about) VALUES(?,?,?,?,?)",
                   (uid, "", "", "", hear))
                where = url_for("stories") if door == "plan" else safe_next(url_for("placement"))
            from . import consent as CNS
            CNS.record(get_db(), uid, request.remote_addr or "", request.headers.get("User-Agent", ""),
                       text=CNS.label(g.lang))
            if door == "course":
                S.notify_staff(get_db(), "registered", "New client registered: %s (%s, %s).", args=(name, phone, email),
                               link="/admin/students/%d" % uid, dedupe="reg-u%d" % uid, admins_first=True)
            else:
                S.notify_staff(get_db(), "registered",
                               "New client registered: %s (%s), free placement test." if door == "test" else
                               "New client registered: %s (%s), free development plan.",
                               args=(name, phone),
                               link="/admin/students/%d" % uid, dedupe="reg-u%d" % uid, admins_first=True)
            audit(uid, "registered")
            # the visitor who was here a minute ago is this account now: his own session's visits are marked with it,
            # so "came in and left without an account" does not count him twice
            vid = request.cookies.get("zia_vid") or ""
            if vid:
                ex("UPDATE site_views SET user_id=? WHERE sid=?", (uid, vid))
                # his own mark: a new account is a different step in the funnel from a man signing back in
                ex("""INSERT INTO site_views(at,day,sid,path,kind,user_id,staff) VALUES(?,?,?,?,?,?,?)""",
                   (S.now().strftime("%Y-%m-%d %H:%M:%S"), S.today().isoformat(), vid, "/register", "signup", uid, 0))
            commit()
            start_session(q("SELECT * FROM users WHERE id=?", (uid,), one=True))
            return redirect(where)
        door = request.args.get("intent")
        return render_template("register.html", form={}, intent=door if door in doors else "test")

    @app.route("/setup", methods=["GET", "POST"])
    def setup():
        """First run only: creates the two owner accounts. Closed as soon as an owner exists."""
        if S.owners_exist(get_db()):
            abort(404)
        if request.method == "POST":
            f = request.form
            pw = f.get("password", "")
            names = [clean(f.get("name1"), 80), clean(f.get("name2"), 80)]
            emails = [clean(f.get("email1"), 120).lower(), clean(f.get("email2"), 120).lower()]
            if not all(names) or not all("@" in e for e in emails) or emails[0] == emails[1]:
                flash_(tr(g.lang, "Name and a valid email are required."), "err")
            elif len(pw) < 10 or pw != f.get("password2", ""):
                flash_(tr(g.lang, "Passwords must match and have at least 10 characters."), "err")
            else:
                for n, e in zip(names, emails):
                    seed.create_owner(get_db(), n, e, pw)
                audit(None, "owners_created")
                commit()
                flash_(tr(g.lang, "Owner accounts created. Each owner must change the password at first sign-in."))
                return redirect(url_for("login"))
        return render_template("setup.html")

    @app.route("/logout", methods=["POST"])
    def logout():
        session.clear()
        return redirect(url_for("index"))

    @app.route("/sign-out-everywhere", methods=["POST"])
    @need()
    def sign_out_everywhere():
        """Everything signed in as this account, on every device, stops working now. This browser stays."""
        ex("UPDATE users SET session_epoch=COALESCE(session_epoch,0)+1 WHERE id=?", (g.user["id"],))
        session["se"] = int((q("SELECT session_epoch FROM users WHERE id=?", (g.user["id"],), one=True)["session_epoch"]) or 0)
        audit(g.user["id"], "sessions_revoked")
        commit()
        flash_(tr(g.lang, "Signed out everywhere else."))
        return redirect(url_for("password"))

    @app.route("/password", methods=["GET", "POST"])
    @need()
    def password():
        if request.method == "POST" and request.form.get("action") == "email":
            em = clean(request.form.get("email"), 120).lower()
            em2 = clean(request.form.get("email2"), 120).lower()
            if em and ("@" not in em or "." not in em.split("@")[-1]):
                flash_(tr(g.lang, "Enter a valid email."), "err")
            elif em != em2:
                flash_(tr(g.lang, "The two emails do not match."), "err")
            elif em and q("SELECT 1 FROM users WHERE email=? AND id!=?", (em, g.user["id"]), one=True):
                flash_(tr(g.lang, "This email is already used."), "err")
            else:
                ex("UPDATE users SET email=? WHERE id=?", (em or None, g.user["id"]))
                audit(g.user["id"], "email_changed")
                commit()
                flash_(tr(g.lang, "Your email is saved."))
                return redirect(url_for("password"))
        elif request.method == "POST":
            if not check_password_hash(g.user["password_hash"], request.form.get("old", "")):
                flash_(tr(g.lang, "Current password is wrong."), "err")
            elif len(request.form.get("new", "")) < 8:
                flash_(tr(g.lang, "New password must be at least 8 characters."), "err")
            elif request.form.get("new") != request.form.get("new2"):
                flash_(tr(g.lang, "Passwords do not match."), "err")
            elif request.form.get("new") == request.form.get("old"):
                flash_(tr(g.lang, "Choose a different password."), "err")
            else:
                ex("""UPDATE users SET password_hash=?, must_change_password=0,
                          session_epoch=COALESCE(session_epoch,0)+1 WHERE id=?""",
                   (generate_password_hash(request.form["new"]), g.user["id"]))
                # every other open session of this account is dead now; this one carries the new stamp
                session["se"] = int((q("SELECT session_epoch FROM users WHERE id=?", (g.user["id"],), one=True)["session_epoch"]) or 0)
                audit(g.user["id"], "password_changed")
                commit()
                flash_(tr(g.lang, "Password changed. Every other open session of this account is signed out."))
                return redirect(url_for("index"))
        return render_template("password.html")

    # ---------- notifications ----------
    @app.route("/notifications")
    @need()
    def notifications():
        rows = q("SELECT * FROM messages WHERE student_id=? AND via!='whatsapp' ORDER BY id DESC LIMIT 100", (g.user["id"],))
        ex("UPDATE messages SET read_at=datetime('now'), status='read' WHERE student_id=? AND read_at IS NULL", (g.user["id"],))
        commit()
        return render_template("notifications.html", rows=rows)

    # ---------- placement test (for registered students) ----------
    def placement_items():
        sections = []
        for sec in ("grammar", "vocab", "reading", "listening"):
            qs = [dict(id=r["id"], step=r["step"], passage_id=r["passage_id"], text=r["text"], options=json.loads(r["options"]), audio=r["audio"])
                  for r in q("SELECT * FROM placement_questions WHERE active=1 AND section=? ORDER BY step, id", (sec,))]
            if sec in ("reading", "listening"):
                pas = []
                for p in q("SELECT * FROM placement_passages WHERE section=? ORDER BY step, id", (sec,)):
                    pq = [x for x in qs if x["passage_id"] == p["id"]]
                    if pq:
                        pas.append(dict(id=p["id"], title=p["title"], body=p["body"], step=p["step"], qs=pq))
                sections.append((sec, None, pas))
            else:
                sections.append((sec, qs, None))
        return sections

    PT_STEPS = ("grammar", "vocab", "reading", "listening", "writing")

    @app.route("/placement", methods=["GET", "POST"])
    def placement():
        if not g.user:
            return redirect(url_for("register_student", next=request.path))
        items = placement_items()
        if g.user["role"] != "student":
            step = max(0, min(4, to_int(request.args.get("s"))))
            return render_template("placement.html", sections=items, step=step, steps=PT_STEPS, prompt=C.ESSAY_PROMPT, preview=True)
        if g.user["must_change_password"]:
            return redirect(url_for("password"))
        from . import prices as PR
        fee = PR.current(get_db(), "placement") or 0
        if fee and not placement_paid(g.user["id"]):
            return render_template("placement_pay.html", fee=fee)
        prev = S.placement_attempt_for(get_db(), g.user["id"])
        if prev:
            lv = q("SELECT * FROM levels WHERE number=?", (prev["suggested_level"],), one=True)
            return render_template("placement_result.html", a=prev, lv=lv)
        saved = session.get("pt", {})
        if request.method == "POST":
            step = max(0, min(4, to_int(request.form.get("s"))))
            if step < 4:
                sec, flat, pas = items[step]
                for x in (flat if flat is not None else [x for p in pas for x in p["qs"]]):
                    v = to_int(request.form.get("q%d" % x["id"]), -1)
                    if v >= 0:
                        saved[str(x["id"])] = v
                session["pt"] = saved
            go = request.form.get("go", "next")
            if go == "back":
                return redirect(url_for("placement", s=max(0, step - 1)))
            if go == "next" and step < 4:
                return redirect(url_for("placement", s=step + 1))
            answers = {}
            for sec, flat, pas in items:
                for x in (flat if flat is not None else [x for p in pas for x in p["qs"]]):
                    answers[str(x["id"])] = saved.get(str(x["id"]), -1)
            essay = clean(request.form.get("essay"), 4000)
            S.save_placement(get_db(), g.user["id"], answers, essay)
            audit(g.user["id"], "placement_done")
            commit()
            session.pop("pt", None)
            return redirect(url_for("placement"))
        step = max(0, min(4, to_int(request.args.get("s"))))
        if step == 0 and not q("SELECT 1 FROM audit WHERE user_id=? AND action='placement_started'", (g.user["id"],), one=True):
            audit(g.user["id"], "placement_started")
            commit()
        return render_template("placement.html", sections=items, step=step, steps=PT_STEPS, prompt=C.ESSAY_PROMPT, preview=False, saved=saved)

    # ---------- files ----------
    @app.route("/files/material/<int:mid>")
    @need()
    def file_material(mid):
        m = q("SELECT * FROM materials WHERE id=?", (mid,), one=True)
        if not m:
            abort(404)
        gr = q("SELECT * FROM groups WHERE id=?", (m["group_id"],), one=True)
        role = g.user["role"]
        ok = role == "admin" or (role == "teacher" and gr["teacher_id"] == g.user["id"]) or (
            role == "student" and q("SELECT 1 FROM enrollments WHERE student_id=? AND group_id=? AND status IN ('active','completed')",
                                    (g.user["id"], m["group_id"]), one=True))
        if not ok:
            abort(403)
        if m["url"] and not m["filename"]:
            return redirect(m["url"])
        return send_from_directory(app.config["UPLOAD_DIR"], m["filename"], as_attachment=True)

    @app.route("/files/proof/<int:pid>")
    @need()
    def file_proof(pid):
        p = q("SELECT * FROM payments WHERE id=?", (pid,), one=True)
        if not p or not p["proof_file"]:
            abort(404)
        if not (g.user["role"] in ("admin", "management") or p["student_id"] == g.user["id"]):
            abort(403)
        return send_from_directory(app.config["UPLOAD_DIR"], p["proof_file"])

    def follow_note(note, lang):
        """The notes the system writes itself follow the interface language; a note a person typed stays as typed."""
        n = (note or "").strip()
        if lang != "ar" or not n:
            return note
        fixed = {"Level payment is not complete.": "دفع المستوى لسه مش كامل.",
                 "Placement test done. Book the instructor chat.": "اختبار تحديد المستوى خلص. احجز المحادثة مع المدرس.",
                 "Placement test done. Book the instructor chat on Zoom.": "اختبار تحديد المستوى خلص. احجز المحادثة مع المدرس على زوم."}
        if n in fixed:
            return fixed[n]
        m = re.match(r"^(\d+) absences in the current level\.$", n)
        if m:
            return "%s غياب في المستوى الحالي." % m.group(1)
        m = re.match(r"^(Absent|Late): (.+), lecture (\d+)\.$", n)
        if m:
            return ("غاب عن" if m.group(1) == "Absent" else "اتأخر في") + " %s، المحاضرة %s." % (m.group(2), m.group(3))
        m = re.match(r"^Finished level (\d+)\. Next: level (\d+)\.$", n)
        if m:
            return "خلص المستوى %s. اللي بعده: المستوى %s." % (m.group(1), m.group(2))
        return note

    # ======================= ADMIN (owners and admins) =======================
    def level_state_of(cur_num, seq, pkg, enr_num):
        """Where the student stands against the levels he booked, derived from the record and never picked by hand.
        His run is the booking's level sequence, or the subscription's levels when the booking predates that field.
        "last" means he is on the final level of what he bought, and a one-level booking is on its last level from
        the day it starts; "done" means he has gone past it and is due a renewal."""
        nums = [int(x) for x in (seq or "").split(",") if x.strip().isdigit()]
        if not nums and enr_num:
            nums = list(range(enr_num, enr_num + max(1, int(pkg or 1))))
        if not (cur_num and nums):
            return ""
        if cur_num > nums[-1]:
            return "done"
        if cur_num == nums[-1]:
            return "last"
        return ""

    def level_state_counts(year_id=None):
        """How many students sit on the last level of what they booked, and how many have gone past it."""
        out = {"last": 0, "done": 0}
        ycond, yargs = ("", [])
        if year_id:
            ycond = " AND EXISTS (SELECT 1 FROM enrollments e2 WHERE e2.student_id=s.user_id AND e2.year_id=?)"
            yargs = [year_id]
        for r in q("""SELECT l.number lnum,
                      (SELECT b.level_sequence FROM bookings b WHERE b.student_id=s.user_id ORDER BY b.id DESC LIMIT 1) bseq,
                      (SELECT e.package_levels FROM enrollments e WHERE e.student_id=s.user_id ORDER BY e.id DESC LIMIT 1) pkg,
                      (SELECT el.number FROM enrollments e JOIN levels el ON el.id=e.level_id WHERE e.student_id=s.user_id ORDER BY e.id DESC LIMIT 1) enrnum
                      FROM students s JOIN users u ON u.id=s.user_id LEFT JOIN levels l ON l.id=s.level_id
                      WHERE u.role='student'""" + ycond, yargs):
            st = level_state_of(r["lnum"], r["bseq"], r["pkg"], r["enrnum"])
            if st:
                out[st] += 1
        return out

    def student_rows(search="", level="", status="", ct="", mode="", stage="", course="", lstate="", year_id=None):
        sql = """SELECT u.*, s.level_id, s.status sstatus, s.hear_about, s.placement_score, s.course_type, s.mode, s.stage,
                 s.stage_tag, s.stage_tag_level, s.stage_tag_note, s.stage_tag_at, s.stage_tag_by, l.number lnum,
                 (SELECT e.status FROM enrollments e WHERE e.student_id=u.id ORDER BY e.id DESC LIMIT 1) estatus,
                 (SELECT e.id FROM enrollments e WHERE e.student_id=u.id ORDER BY e.id DESC LIMIT 1) eid,
                 (SELECT b.level_sequence FROM bookings b WHERE b.student_id=u.id ORDER BY b.id DESC LIMIT 1) bseq,
                 (SELECT e.package_levels FROM enrollments e WHERE e.student_id=u.id ORDER BY e.id DESC LIMIT 1) pkg,
                 (SELECT el.number FROM enrollments e JOIN levels el ON el.id=e.level_id WHERE e.student_id=u.id ORDER BY e.id DESC LIMIT 1) enrnum,
                 (SELECT g.name FROM enrollments e JOIN groups g ON g.id=e.group_id WHERE e.student_id=u.id AND e.status='active' LIMIT 1) gname,
                 (SELECT g.id FROM enrollments e JOIN groups g ON g.id=e.group_id WHERE e.student_id=u.id AND e.status='active' LIMIT 1) gid
                 FROM users u JOIN students s ON s.user_id=u.id LEFT JOIN levels l ON l.id=s.level_id WHERE u.role='student'"""
        args = []
        if search:
            sql += " AND (u.name LIKE ? OR u.phone LIKE ? OR u.email LIKE ?)"
            args += ["%" + search + "%"] * 3
        if level:
            sql += " AND l.number=?"
            args.append(to_int(level))
        if status:
            sql += " AND s.status=?"
            args.append(status)
        if ct:
            sql += " AND s.course_type=?"
            args.append(ct)
        if mode:
            sql += " AND s.mode=?"
            args.append(mode)
        if stage:
            sql += " AND s.stage=?"
            args.append(stage)
        if course:
            sql += " AND EXISTS (SELECT 1 FROM enrollments e JOIN groups g ON g.id=e.group_id WHERE e.student_id=u.id AND e.status='active' AND g.name LIKE ?)"
            args.append("%" + course + "%")
        if year_id:
            # the students list reads one year at a time: whoever has a registration in that year belongs to it
            sql += " AND EXISTS (SELECT 1 FROM enrollments e WHERE e.student_id=u.id AND e.year_id=?)"
            args.append(year_id)
        rows = [dict(r) for r in q(sql + " ORDER BY u.created_at DESC, u.name", args)]
        # the same money figures the stage list used: enrolment price less discount and credit, less approved payments
        net = {r["student_id"]: r["s"] for r in q("""SELECT student_id,
                    SUM(MAX(0, price-COALESCE(discount,0)-COALESCE(credit,0))) s FROM enrollments GROUP BY student_id""")}
        paid = {r["student_id"]: r["s"] for r in q("SELECT student_id, SUM(amount) s FROM payments WHERE status='approved' GROUP BY student_id")}
        # a cash refund is money handed back: the list shows what the student has actually paid, not what once came in
        back = {r["student_id"]: r["s"] for r in q("SELECT student_id, SUM(amount) s FROM refunds WHERE kind='cash' AND status='confirmed' GROUP BY student_id")}
        last = {r["student_id"]: r["d"] for r in q("SELECT student_id, MAX(paid_at) d FROM payments WHERE status='approved' GROUP BY student_id")}
        for r in rows:
            r["level_state"] = level_state_of(r.get("lnum"), r.get("bseq"), r.get("pkg"), r.get("enrnum"))
            r["paid"] = max(0, paid.get(r["id"], 0) - back.get(r["id"], 0))
            r["remain"] = max(0, net.get(r["id"], 0) - r["paid"])
            r["last_pay"] = last.get(r["id"]) or ""
        if lstate in ("last", "done"):
            rows = [r for r in rows if r.get("level_state") == lstate]
        return rows

    JOURNEY = ["Account only", "Viewed the details", "Started the test", "Finished the test", "Instructor chat done", "In a group"]

    def journey_rows(limit=60):
        rows = []
        for r in q("""SELECT u.id, u.name, u.created_at, s.stage, s.course_type, s.mode,
                      (SELECT MAX(at) FROM audit a WHERE a.user_id=u.id) last_at,
                      EXISTS(SELECT 1 FROM audit a WHERE a.user_id=u.id AND a.action='viewed_course') viewed,
                      EXISTS(SELECT 1 FROM audit a WHERE a.user_id=u.id AND a.action='placement_started') started
                      FROM users u JOIN students s ON s.user_id=u.id WHERE u.role='student'
                      ORDER BY COALESCE((SELECT MAX(at) FROM audit a WHERE a.user_id=u.id), u.created_at) DESC LIMIT ?""", (limit,)):
            d = dict(r)
            d["step"] = {"placed": 5, "interviewed": 4, "tested": 3}.get(r["stage"], 2 if r["started"] else (1 if r["viewed"] else 0))
            d["label"] = JOURNEY[d["step"]]
            rows.append(d)
        return rows

    def group_title(name):
        """The card title is the group's own name. The course type and the branch already sit in the chips above
        it, so a name built as "level · type · mode" drops those last two and keeps the level; a name the office
        typed differently is kept exactly as it is."""
        labels = set()
        for k, en, ar in C.COURSE_TYPES:
            labels.add(en)
            labels.add(ar)
        keep = []
        for part in (name or "").split("·"):
            part = part.strip()
            if not part:
                continue
            if part in labels or part.lower() in ("online", "offline") or part in ("أونلاين", "أوفلاين") \
                    or "فرع المنصورة" in part:
                continue
            keep.append(part)
        return " · ".join(keep) or (name or "")

    def instructor_rows():
        """How many groups each instructor runs, split the way the office reads them: offline at the branch and
        online. One query for the whole page, grouped by instructor and mode."""
        counts, splits = {}, {}
        for r in q("""SELECT teacher_id, mode, COUNT(*) c FROM groups
                      WHERE status IN ('forming','active') GROUP BY teacher_id, mode"""):
            tid_ = r["teacher_id"]
            counts[tid_] = counts.get(tid_, 0) + r["c"]
            sp = splits.setdefault(tid_, {"offline": 0, "online": 0})
            sp["online" if r["mode"] == "online" else "offline"] += r["c"]
        return [dict(id=t["id"], name=t["name"], active=t["active"], groups=counts.get(t["id"], 0),
                     off=splits.get(t["id"], {}).get("offline", 0), on=splits.get(t["id"], {}).get("online", 0))
                for t in q("""SELECT id, name, active FROM users WHERE role='teacher' AND COALESCE(deleted_at,'')=''
                              ORDER BY name""")]

    @app.route("/admin")
    @need("admin")
    def admin_home():
        from . import cadence as C
        try:
            C.daily(get_db())
        except Exception:
            pass
        one = lambda sql, a=(): q(sql, a, one=True)["c"]
        today = S.today().isoformat()
        tomorrow = (S.today() + timedelta(days=1)).isoformat()
        # the three journey counts in one indexed pass over audit instead of three scans with date() on the column
        # the three pipeline counts in one pass instead of three
        pipe = {r["stage"]: r["c"] for r in q("""SELECT stage, COUNT(*) c FROM students
                     WHERE status='active' AND stage IN ('registered','tested','interviewed') GROUP BY stage""")}
        jour = {r["action"]: r["c"] for r in q("""SELECT action, COUNT(DISTINCT user_id) c FROM audit
                     WHERE action IN ('viewed_course','placement_started','placement_done') AND at>=? AND at<?
                     GROUP BY action""", (today, tomorrow))}
        k = dict(
            students=one("SELECT COUNT(*) c FROM students"),
            groups=one("SELECT COUNT(*) c FROM groups WHERE status IN ('forming','active')"),
            instructors=one("SELECT COUNT(*) c FROM users WHERE role='teacher' AND COALESCE(deleted_at,'')=''"),
            in_groups=one("SELECT COUNT(DISTINCT student_id) c FROM enrollments WHERE status='active'"),
            to_test=pipe.get("registered", 0),
            to_chat=pipe.get("tested", 0),
            to_group=pipe.get("interviewed", 0),
            absences=one("SELECT COUNT(*) c FROM attendance WHERE status='absent' AND marked_at>=datetime('now','-1 day')"),
            meetings=one("SELECT COUNT(*) c FROM intro_requests WHERE status IN ('requested','assigned')"),
            trials=one("SELECT COUNT(*) c FROM trial_requests WHERE status='requested'"),
            pending_pay=one("SELECT COUNT(*) c FROM payments WHERE status='pending'"),
            paid_total=(q("SELECT COALESCE(SUM(amount),0) c FROM payments WHERE status='approved'", one=True)["c"]
                        - q("SELECT COALESCE(SUM(amount),0) c FROM refunds WHERE kind='cash' AND status='confirmed'", one=True)["c"]),
            t_registered=one("SELECT COUNT(*) c FROM users WHERE role='student' AND created_at>=?", (S.today().isoformat(),)),
            t_viewed=jour.get("viewed_course", 0),
            t_started=jour.get("placement_started", 0),
            t_finished=jour.get("placement_done", 0),
            t_booked=one("SELECT COUNT(*) c FROM enrollments WHERE created_at>=?", (today,)),
            bookings=one("SELECT COUNT(*) c FROM enrollments WHERE status IN ('active','pending_payment','waitlist')"))
        alerts = q("SELECT * FROM messages WHERE student_id=? AND via!='whatsapp' ORDER BY id DESC LIMIT 6", (g.user["id"],))
        a, b, b_next = overview_range()
        # the site's own numbers are the owner's: no other role sees them, in the page or in the menu
        visits = visits_report(get_db(), a, b_next) if g.user["role"] == "owner" else None
        # the copy that lives outside the hosting account: shown here so a silent failure is not silent
        from . import backup as B
        offsite = B.offsite_status(os.path.dirname(app.config["DATABASE"]))
        from . import errors as E
        last_bk = B.last_backup(os.path.join(os.path.dirname(app.config["DATABASE"]), "backups"))
        bk_age_h = None
        if last_bk:
            import datetime as _dt
            try:
                bk_age_h = round((_dt.datetime.now() - _dt.datetime.fromtimestamp(os.path.getmtime(last_bk["path"]))).total_seconds() / 3600.0, 1)
            except OSError:
                bk_age_h = None
        return render_template("admin/home.html", k=k, journey=journey_rows(), instructors=instructor_rows(), alerts=alerts,
                               a=a, b=b, rng=request.args.get("range", "custom"),
                               visits=visits, visit_cards=[(vk, VISIT_LABELS[vk]) for vk in VISIT_ACTIONS],
                               offsite=offsite, last_bk=last_bk, bk_age_h=bk_age_h,
                               err_new=E.unseen(get_db()) if g.user["role"] in ("owner", "admin") else 0,
                               leads_due=C.due_today(get_db()))

    OVERVIEW_KINDS = {
        # kind: (English label, Arabic label)
        "registered": ("Created an account", "عملوا حساب"),
        "viewed": ("Viewed the details", "شافوا التفاصيل"),
        "started": ("Started the placement test", "بدأوا اختيار تحديد المستوى"),
        "finished": ("Finished the placement test", "خلصوا اختيار تحديد المستوى"),
        "booked": ("Booked a group", "حجزوا مجموعة"),
        "to_test": ("Registered, not tested", "سجلوا ولسه ماعملوش الاختبار"),
        "to_chat": ("Tested, need instructor chat", "عملوا الاختبار ومحتاجين كلام مع المدرس"),
        "to_group": ("Ready for a group", "جاهزين لمجموعة"),
        "absent": ("Was absent", "غابوا"),
    }

    def overview_range():
        """The period the arrivals block counts over: today by default, or whatever two dates the admin picks."""
        today = S.today()
        preset = request.args.get("range", "")
        day = (request.args.get("day") or "")[:10]
        if day:
            a = b = day
        elif preset == "month":
            a, b = today.replace(day=1).isoformat(), today.isoformat()
        elif preset == "year":
            a, b = today.replace(month=1, day=1).isoformat(), today.isoformat()
        elif preset == "today":
            a, b = today.isoformat(), today.isoformat()
        else:
            a = clean(request.args.get("from"), 10) or today.isoformat()
            b = clean(request.args.get("to"), 10) or a
        try:
            da = datetime.strptime(a, "%Y-%m-%d").date()
            db_ = datetime.strptime(b, "%Y-%m-%d").date()
        except ValueError:
            da = db_ = today
            a, b = today.isoformat(), today.isoformat()
        if db_ < da:
            da, db_ = db_, da
            a, b = b, a
        return a, b, (db_ + timedelta(days=1)).isoformat()

    # the funnel, one counter per step: where he got to, and what he did there. "Reached the levels" is gone because
    # "took the placement test" is the same man one step later, and "signed in" and "made an account" are two
    # different steps, so they are counted apart.
    VISIT_ACTIONS = ("home", "courses", "prices", "articles", "stories", "register", "login", "new_account", "tested", "booked")
    VISIT_LABELS = {
        "home": "Opened the home page",
        "courses": "Reached the courses",
        "prices": "Saw the prices",
        "articles": "Read the articles",
        "stories": "Opened the free plan",
        "register": "Opened the registration",
        "login": "Signed in with an account",
        "new_account": "Created a new account",
        "tested": "Took the placement test",
        "booked": "Booked a group",
    }
    WHERE_NAMES = {"/": "The home page", "/register": "Registration", "/articles": "The articles",
                   "/login": "Sign-in", "/stories": "The free development plan",
                   "/#courses": "The courses", "/#levels": "The levels", "/#prices": "The prices"}

    def visits_report(db, a, b_next, act=""):
        """What the public site did in the period, from our own log, one row per session: the name and the number when
        the person signed up, what he did, and where he stopped. A visitor is a first-party session id, not a person:
        the same man on two devices is two rows, and one who never signed up has no name to call."""
        rows = q("""SELECT v.sid, COUNT(*) pages, MAX(v.at) last_at,
                      MAX(CASE WHEN v.user_id IS NOT NULL THEN v.user_id END) uid,
                      MAX(CASE WHEN v.kind='page' AND v.path='/' THEN 1 ELSE 0 END) home,
                      MAX(CASE WHEN v.kind='courses' OR v.path LIKE '/courses%' OR v.path LIKE '/course/%' THEN 1 ELSE 0 END) courses,
                      MAX(CASE WHEN v.kind='prices' OR v.path LIKE '/prices%' THEN 1 ELSE 0 END) prices,
                      MAX(CASE WHEN v.kind='signup' THEN 1 ELSE 0 END) signup,
                      MAX(CASE WHEN v.path LIKE '/articles%' THEN 1 ELSE 0 END) articles,
                      MAX(CASE WHEN v.path LIKE '/stories%' THEN 1 ELSE 0 END) stories,
                      MAX(CASE WHEN v.path LIKE '/register%' THEN 1 ELSE 0 END) register,
                      MAX(CASE WHEN v.path LIKE '/login%' THEN 1 ELSE 0 END) login
                    FROM site_views v WHERE COALESCE(v.staff,0)=0 AND v.day>=? AND v.day<?
                    GROUP BY v.sid ORDER BY last_at DESC""",
                 (a, b_next), db=db)
        sids = [r["sid"] for r in rows]
        last = {}
        if sids:
            marks = ",".join("?" * len(sids))
            for r in q("""SELECT sid, path FROM site_views WHERE id IN
                          (SELECT MAX(id) FROM site_views WHERE sid IN (%s) AND day>=? AND day<?
                            GROUP BY sid)""" % marks, sids + [a, b_next], db=db):
                last[r["sid"]] = r["path"]
        uids = sorted({r["uid"] for r in rows if r["uid"]})
        people, tested, booked = {}, set(), set()
        if uids:
            marks = ",".join("?" * len(uids))
            people = {r["id"]: r for r in q("SELECT id, name, phone FROM users WHERE id IN (%s)" % marks, uids, db=db)}
            tested = {r["user_id"] for r in q(
                "SELECT DISTINCT user_id FROM audit WHERE action='placement_done' AND user_id IN (%s)" % marks, uids, db=db)}
            booked = {r["student_id"] for r in q(
                "SELECT DISTINCT student_id FROM enrollments WHERE status!='dropped' AND student_id IN (%s)" % marks,
                uids, db=db)}
        out = []
        for r in rows:
            d = dict(r)
            tags = [k for k in ("home", "courses", "prices", "articles", "stories", "register", "login") if d.get(k)]
            if r["signup"]:
                tags.append("new_account")
            if r["uid"]:
                if r["uid"] in tested:
                    tags.append("tested")
                if r["uid"] in booked:
                    tags.append("booked")
            d["tags"] = tags
            d["last_path"] = last.get(r["sid"]) or ""
            d["where"] = WHERE_NAMES.get(d["last_path"], "")
            p = people.get(r["uid"]) or {}
            d["name"] = p["name"] if p else ""
            d["phone"] = (p["phone"] or "") if p else ""
            d["when"] = (r["last_at"] or "")[:16]
            out.append(d)
        counts = {k: len([r for r in out if k in r["tags"]]) for k in VISIT_ACTIONS}
        visits = q("""SELECT COUNT(*) c FROM site_views WHERE kind='page' AND path<>'/login'
                      AND COALESCE(staff,0)=0 AND day>=? AND day<?""", (a, b_next), one=True, db=db)["c"]
        # the team's own visits, kept in the log and left out of the numbers, so the page can say so
        hidden = q("""SELECT COUNT(*) c FROM site_views WHERE kind='page' AND path<>'/login'
                      AND COALESCE(staff,0)=1 AND day>=? AND day<?""", (a, b_next), one=True, db=db)["c"]
        shown = [r for r in out if act in r["tags"]] if act else out
        return dict(rows=shown, counts=counts, visits=visits, sessions=len(out), hidden=hidden,
                    left=len([r for r in out if not r["uid"]]))

    def overview_rows(kind, a, b, b_next, term="", status=""):
        """Who did the thing in this period: the name, the phone, when they registered, their level and state."""
        base = """SELECT u.id, u.name, u.phone, u.created_at, s.stage, s.status st,
                         l.name_en lvl, (SELECT MAX(at) FROM audit x WHERE x.user_id=u.id AND x.action=?) last_at
                  FROM users u LEFT JOIN students s ON s.user_id=u.id LEFT JOIN levels l ON l.id=s.level_id"""
        args = []
        where = []
        if kind == "registered":
            sql = base.replace("(SELECT MAX(at) FROM audit x WHERE x.user_id=u.id AND x.action=?)", "u.created_at")
            args = []
            where.append("u.role='student' AND u.created_at>=? AND u.created_at<?")
            args += [a, b_next]
        elif kind in ("viewed", "started", "finished"):
            act = {"viewed": "viewed_course", "started": "placement_started", "finished": "placement_done"}[kind]
            sql = base
            args = [act]
            where.append("""u.id IN (SELECT user_id FROM audit WHERE action=? AND at>=? AND at<?)""")
            args += [act, a, b_next]
        elif kind == "booked":
            sql = """SELECT u.id, u.name, u.phone, u.created_at, s.stage, s.status st, l.name_en lvl,
                            (SELECT MAX(e2.created_at) FROM enrollments e2 WHERE e2.student_id=u.id) last_at,
                            (SELECT g.name FROM enrollments e2 LEFT JOIN groups g ON g.id=e2.group_id
                              WHERE e2.student_id=u.id ORDER BY e2.id DESC LIMIT 1) grp
                     FROM users u LEFT JOIN students s ON s.user_id=u.id LEFT JOIN levels l ON l.id=s.level_id"""
            where.append("u.id IN (SELECT student_id FROM enrollments WHERE created_at>=? AND created_at<?)")
            args += [a, b_next]
        elif kind == "to_test":
            sql = base.replace("(SELECT MAX(at) FROM audit x WHERE x.user_id=u.id AND x.action=?)", "u.created_at")
            args = []
            where.append("s.stage='registered' AND u.created_at>=? AND u.created_at<?")
            args += [a, b_next]
        elif kind == "to_chat":
            sql = base
            args = ["placement_done"]
            where.append("""s.stage='tested' AND u.id IN (SELECT user_id FROM audit WHERE action='placement_done' AND at>=? AND at<?)""")
            args += [a, b_next]
        elif kind == "absent":
            sql = base.replace("(SELECT MAX(at) FROM audit x WHERE x.user_id=u.id AND x.action=?)",
                               """(SELECT MAX(ss.date) FROM attendance a JOIN sessions ss ON ss.id=a.session_id
                                    WHERE a.student_id=u.id AND a.status='absent')""")
            args = []
            where.append("""u.id IN (SELECT a.student_id FROM attendance a JOIN sessions ss ON ss.id=a.session_id
                                     WHERE a.status='absent' AND ss.date>=? AND ss.date<?)""")
            args += [a, b_next]
        elif kind == "to_group":
            sql = base
            args = ["interview_level"]
            where.append("""s.stage='interviewed' AND u.id IN (SELECT user_id FROM audit WHERE action IN ('interview_level','placement_done') AND at>=? AND at<?)""")
            args += [a, b_next]
        else:
            return []
        if term:
            digits = "".join(ch for ch in term if ch.isdigit())
            where.append("(u.name LIKE ? OR u.phone LIKE ?)")
            args += ["%" + term + "%", "%" + (digits or term) + "%"]
        if status:
            where.append("s.status=?")
            args.append(status)
        sql += " WHERE " + " AND ".join(where) + " ORDER BY u.name"
        return q(sql, tuple(args))

    DETAIL_KINDS = ("in-groups", "paid", "bookings")

    @app.route("/admin/visits")
    @need("owner")
    def admin_visits():
        """The visits of the period as rows: who came, what he did, and where he stopped. No day-by-day table: the
        owner reads it to see what the site is losing, not to audit the calendar."""
        a, b, b_next = overview_range()
        act = request.args.get("act", "")
        if act not in VISIT_ACTIONS:
            act = ""
        v = visits_report(get_db(), a, b_next, act)
        return render_template("admin/visits.html", v=v, a=a, b=b, act=act,
                               actions=[(k, VISIT_LABELS[k]) for k in VISIT_ACTIONS],
                               rng=request.args.get("range", "day" if request.args.get("day") else "custom"))

    @app.route("/admin/security")
    @need("owner")
    def admin_security():
        """What protects the platform, in plain words, including what it cannot do. His alone, by his own words
        («عايزها عندى انا بس»): no admin route, no admin menu entry."""
        return render_template("admin/security.html")

    @app.route("/admin/errors", methods=["GET", "POST"])
    @need("owner")
    def admin_errors():
        """The pages that broke, one row per fault with a count: what the audit asked for as alerting, on a host
        that cannot send mail. The red card on the overview stays until someone opens this page."""
        from . import errors as E
        db = get_db()
        if request.method == "POST":
            E.mark_seen(app.config["DATABASE"])
            audit(g.user["id"], "errors_seen", "")
            flash_(tr(g.lang, "Marked as seen."), "ok")
            return redirect(url_for("admin_errors"))
        return render_template("admin/errors.html", rows=E.recent(db, 100), unseen=E.unseen(db))

    @app.route("/admin/detail/<kind>")
    @need("admin", "owner", "management")
    def admin_detail(kind):
        """The rows behind a card on the overview: who is in the groups, where the money came from, and what was
        booked. Each page answers the number it was opened from, row by row."""
        if kind not in DETAIL_KINDS:
            abort(404)
        db = get_db()
        rows, total, title = [], None, ""
        if kind == "in-groups":
            title = "Students in groups"
            rows = [dict(r) for r in q("""SELECT u.id, u.name, u.phone, l.name_en lvl, g.name gname, g.id gid, e.status est,
                                                 e.package_levels pkg
                                          FROM enrollments e JOIN users u ON u.id=e.student_id
                                          LEFT JOIN levels l ON l.id=e.level_id
                                          LEFT JOIN groups g ON g.id=e.group_id
                                          WHERE e.status='active'
                                            AND e.id=(SELECT MAX(e2.id) FROM enrollments e2
                                                       WHERE e2.student_id=u.id AND e2.status='active')
                                          ORDER BY u.name""", db=db)]
        elif kind == "paid":
            title = "Total payments received (EGP)"
            money_in = [dict(r, sign=1) for r in q("""
                SELECT p.id, u.name, u.phone, p.amount, p.method, p.paid_at AS at, p.receipt_no,
                       (SELECT b2.offer_label FROM bookings b2 WHERE b2.enrollment_id=p.enrollment_id
                         ORDER BY b2.id DESC LIMIT 1) offer_label,
                       (SELECT b2.levels FROM bookings b2 WHERE b2.enrollment_id=p.enrollment_id
                         ORDER BY b2.id DESC LIMIT 1) bl,
                       (SELECT e2.package_levels FROM enrollments e2 WHERE e2.id=p.enrollment_id) pkg,
                       (SELECT l2.name_en FROM enrollments e2 JOIN levels l2 ON l2.id=e2.level_id
                         WHERE e2.id=p.enrollment_id) lvl
                FROM payments p JOIN users u ON u.id=p.student_id
                WHERE p.status='approved' ORDER BY p.paid_at DESC, p.id DESC""", db=db)]
            money_back = [dict(r, sign=-1) for r in q("""
                SELECT r.id, u.name, u.phone, r.amount, r.method, r.date AS at, r.reason AS offer_label
                FROM refunds r JOIN users u ON u.id=r.student_id
                WHERE r.kind='cash' AND r.status='confirmed' ORDER BY r.date DESC""", db=db)]
            rows = sorted(money_in + money_back, key=lambda x: x["at"] or "", reverse=True)
            total = sum(x["amount"] * x["sign"] for x in rows)
        else:
            title = "Bookings"
            # the same rows the card counts: every registration that is still live, whatever was paid on it
            rows = [dict(r) for r in q("""
                SELECT e.id, u.id sid, u.name, u.phone, e.package_levels pkg, l.name_en lvl, e.status est,
                       MAX(0, COALESCE(e.price,0) - COALESCE(e.discount,0) - COALESCE(e.credit,0)) amount,
                       e.created_at AS at,
                       (SELECT COALESCE(SUM(pp.amount),0) FROM payments pp
                         WHERE pp.enrollment_id=e.id AND pp.status='approved') paid,
                       g.name gname,
                       (SELECT b2.offer_label FROM bookings b2 WHERE b2.enrollment_id=e.id
                         ORDER BY b2.id DESC LIMIT 1) offer_label
                FROM enrollments e JOIN users u ON u.id=e.student_id
                LEFT JOIN levels l ON l.id=e.level_id LEFT JOIN groups g ON g.id=e.group_id
                WHERE e.status IN ('active','pending_payment','waitlist')
                ORDER BY e.created_at DESC, e.id DESC""", db=db)]
            total = sum(x["amount"] or 0 for x in rows)
        return render_template("admin/overview_detail.html", kind=kind, rows=rows, total=total,
                               title=title, count=len(rows))

    @app.route("/admin/overview/<kind>")
    @need("admin")
    def admin_overview_list(kind):
        if kind not in OVERVIEW_KINDS:
            abort(404)
        a, b, b_next = overview_range()
        term = clean(request.args.get("q"), 60)
        status = request.args.get("status", "")
        if status not in ("booking", "visitor", "refund", "invite", "deferred", "waiting"):
            status = ""
        rows = overview_rows(kind, a, b, b_next, term, status)
        if request.args.get("export") == "csv":
            if not throttle("export:%s" % g.user["id"], 30, 3600):
                return render_template("error.html", code=429,
                                       msg="You have exported a lot in the last hour. Try again later."), 429
            import csv as _csv
            import io as _io
            out = _io.StringIO()
            w = _csv.writer(out)
            w.writerow([tr(g.lang, "Name"), tr(g.lang, "Phone"), tr(g.lang, "Registered on"),
                        tr(g.lang, "Level"), tr(g.lang, "Status"), tr(g.lang, "Last activity")])
            words = {k: (ar if g.lang == "ar" else en) for k, en, ar in C.STATUSES}
            for r in rows:
                w.writerow([r["name"], r["phone"] or "", (r["created_at"] or "")[:10], r["lvl"] or "",
                            words.get(r["st"] or "", r["st"] or ""), (r["last_at"] or "")[:16]])
            fn = "zia-overview-%s-%s-%s.csv" % (kind, a, b)
            return Response(out.getvalue().encode("utf-8-sig"), mimetype="text/csv",
                            headers={"Content-Disposition": "attachment; filename=%s" % fn})
        return render_template("admin/overview_list.html", rows=rows, kind=kind,
                               title=OVERVIEW_KINDS[kind][0], a=a, b=b, term=term, status=status)

    @app.route("/admin/sessions", methods=["GET", "POST"])
    @need("admin", "ops", "owner", "supervisor")
    def admin_sessions():
        """Who taught each lecture. The payroll follows the instructor who gave it, not the name on the group: a
        lecture nobody confirmed is in nobody's pay, and it waits here until a person says who gave it."""
        db = get_db()
        if request.method == "POST":
            sid_ = to_int(request.form.get("sid"))
            who = to_int(request.form.get("taught_by")) or None
            s_ = q("SELECT id FROM sessions WHERE id=?", (sid_,), one=True, db=db)
            if s_ and (who is None or q("SELECT 1 FROM users WHERE id=? AND role='teacher'", (who,), one=True, db=db)):
                ex("UPDATE sessions SET taught_by=? WHERE id=?", (who, sid_), db=db)
                audit(g.user["id"], "session_taught_by", "%s:%s" % (sid_, who or 0))
                commit()
                flash_(tr(g.lang, "Saved."))
            back = {"from": request.form.get("from", ""), "to": request.form.get("to", "")}
            if request.form.get("all") == "1":
                back["all"] = "1"
            return redirect(url_for("admin_sessions", **back))
        today = S.today()
        since = clean(request.args.get("from"), 10) or (today - timedelta(days=30)).isoformat()
        until = clean(request.args.get("to"), 10) or today.isoformat()
        if until < since:
            since, until = until, since
        everything = request.args.get("all") == "1"
        sql = """SELECT s.id, s.number, s.date, s.start_time, s.status, s.taught_by,
                        g.id gid, g.name gname, g.teacher_id, t.name tname, u.name uname
                 FROM sessions s JOIN groups g ON g.id=s.group_id
                 LEFT JOIN users t ON t.id=g.teacher_id LEFT JOIN users u ON u.id=s.taught_by
                 WHERE s.date>=? AND s.date<=? AND s.status!='cancelled'"""
        if not everything:
            sql += " AND s.taught_by IS NULL AND s.status='held'"
        rows = q(sql + " ORDER BY s.date DESC, s.start_time", (since, until), db=db)
        n_pending = q("""SELECT COUNT(*) c FROM sessions WHERE taught_by IS NULL AND status='held' AND date<=?""",
                      (today.isoformat(),), one=True, db=db)["c"]
        teachers = q("SELECT id, name FROM users WHERE role='teacher' AND active=1 ORDER BY name", db=db)
        return render_template("admin/sessions.html", rows=rows, teachers=teachers, a=since, b=until,
                               everything=everything, n_pending=n_pending)

    @app.route("/admin/sessions/<int:sid>/teacher", methods=["POST"])
    @need("admin", "ops", "owner", "supervisor")
    def session_teacher(sid):
        """Who taught this lecture. A substitute named here takes the hours and the group's own instructor is not paid
        for them; the next lecture returns to him on its own, so nothing has to be undone afterwards."""
        db = get_db()
        s_ = q("SELECT * FROM sessions WHERE id=?", (sid,), one=True, db=db)
        if not s_:
            abort(404)
        who = to_int(request.form.get("taught_by")) or None
        if who and not q("SELECT 1 FROM users WHERE id=? AND role='teacher'", (who,), one=True, db=db):
            abort(400)
        cover = to_int(request.form.get("covered_for")) or None
        ex("UPDATE sessions SET taught_by=?, covered_for=? WHERE id=?", (who, cover if who else None, sid), db=db)
        audit(g.user["id"], "session_teacher", "%s:%s" % (sid, who or 0))
        commit()
        flash_(tr(g.lang, "Saved."))
        return redirect(url_for("admin_group", gid=s_["group_id"], session=sid))

    @app.route("/admin/instructors")
    @app.route("/admin/instructors/<int:tid>")
    @need("admin", "ops")
    def admin_instructors(tid=None):
        ins = instructor_rows()
        sel = next((i for i in ins if i["id"] == tid), None)
        gl = []
        hist = None
        if sel:
            # his whole history: every group he was given that actually ran (a cancelled group never did), which
            # levels he taught, how many groups per level, and the span from his first start date to his last session.
            lv = [dict(r) for r in q("""SELECT l.number lnum, COUNT(*) c FROM groups g JOIN levels l ON l.id=g.level_id
                                        WHERE g.teacher_id=? AND g.status!='cancelled'
                                        GROUP BY l.number ORDER BY l.number""", (tid,))]
            span = q("""SELECT COUNT(*) c, MIN(g.start_date) a,
                               MAX(COALESCE((SELECT MAX(s.date) FROM sessions s WHERE s.group_id=g.id), g.start_date)) b
                        FROM groups g WHERE g.teacher_id=? AND g.status!='cancelled'""", (tid,), one=True)
            hist = dict(total=span["c"], first=span["a"], last=span["b"], levels=lv)
            for r in q("""SELECT g.*, l.number lnum FROM groups g JOIN levels l ON l.id=g.level_id WHERE g.teacher_id=? AND g.status!='cancelled' ORDER BY g.status='completed', g.start_date""", (tid,)):
                held = S.held_count(get_db(), r["id"])
                last = q("SELECT MAX(date) d FROM sessions WHERE group_id=?", (r["id"],), one=True)["d"]
                gl.append(dict(r, held=held, cur=min(held + 1, 10) if r["status"] != "completed" else 10, end=last))
        return render_template("admin/instructors.html", ins=ins, sel=sel, groups=gl, hist=hist)

    @app.route("/admin/groups")
    @need("admin", "supervisor", "ops")
    def admin_groups():
        a = request.args
        f_level, f_mode, f_status, f_ct, f_course, f_fmt, f_teacher = (a.get(k, "") for k in ("level", "mode", "status", "ct", "course", "fmt", "teacher"))
        year, years = chosen_year()
        sql = """SELECT g.*, l.number lnum, t.name tname FROM groups g JOIN levels l ON l.id=g.level_id
                 LEFT JOIN users t ON t.id=g.teacher_id WHERE 1=1"""
        args = []
        if year:
            sql += " AND g.year_id=?"
            args.append(year["id"])
        for col, val in (("l.number", f_level), ("g.mode", f_mode), ("g.status", f_status), ("g.course_type", f_ct), ("g.format", f_fmt)):
            if val:
                sql += " AND %s=?" % col
                args.append(to_int(val) if col == "l.number" else val)
        if f_teacher == "none":
            sql += " AND g.teacher_id IS NULL"
        elif f_teacher:
            sql += " AND g.teacher_id=?"
            args.append(to_int(f_teacher))
        if f_course:
            # the group's name carries its instructor too, so one box finds either of them
            sql += " AND g.name LIKE ?"
            args.append("%" + f_course + "%")
        used = {r["group_id"]: r["c"] for r in q("SELECT group_id, COUNT(*) c FROM enrollments WHERE status='active' GROUP BY group_id")}
        held = {r["group_id"]: r["c"] for r in q("SELECT group_id, COUNT(*) c FROM sessions WHERE status='held' GROUP BY group_id")}
        # the end date is read from the sessions themselves, so a postponed or rescheduled group shows its new end
        ends = {r["group_id"]: r["d"] for r in q("SELECT group_id, MAX(date) d FROM sessions GROUP BY group_id")}
        rows = []
        for r in q(sql + " ORDER BY g.status='completed', g.start_date DESC", args):
            d = dict(r)
            d["used"] = used.get(r["id"], 0)
            d["held"] = held.get(r["id"], 0)
            d["end_date"] = ends.get(r["id"])
            d["title"] = group_title(r["name"])
            rows.append(d)
        wait = q("""SELECT e.id, u.name, l.number lnum, e.status FROM enrollments e JOIN users u ON u.id=e.student_id
                    JOIN levels l ON l.id=e.level_id WHERE e.status IN ('waitlist','pending_payment') ORDER BY e.created_at""")
        return render_template("admin/groups.html", groups=rows, wait=wait, levels=active_levels(),
                               teachers=q("SELECT id,name FROM users WHERE role='teacher' AND active=1 ORDER BY name"),
                               f=dict(level=f_level, mode=f_mode, status=f_status, ct=f_ct, course=f_course, fmt=f_fmt,
                                      teacher=f_teacher),
                               year=year, years=years)

    @app.route("/admin/groups/new", methods=["POST"])
    @need("admin")
    def admin_group_new():
        f = request.form
        try:
            check_start_day(f.get("start_date", ""), form_days(f))
            # the name is composed from the level, its number and the instructor once the group exists
            gid = S.create_group(get_db(), "", to_int(f.get("level_id")), to_int(f.get("teacher_id")) or None,
                                 f.get("mode", "offline"), form_days(f), f.get("start_time", ""), f.get("end_time", ""),
                                 to_int(f.get("capacity"), 10), f.get("start_date", ""), to_int(f.get("min_students"), 4),
                                 clean(f.get("location")), clean(f.get("online_link")), f.get("course_type", "general"), f.get("format", "group"),
                                 end_date=clean(f.get("end_date"), 10) or None)
        except (ValueError, TypeError) as e:
            get_db().rollback()
            flash_(tr(g.lang, str(e)), "err")
            return redirect(url_for("admin_groups"))
        audit(g.user["id"], "group_created", str(gid))
        commit()
        flash_(tr(g.lang, "Group created. 10 sessions were scheduled."))
        return redirect(url_for("admin_group", gid=gid))

    @app.route("/admin/groups/<int:gid>")
    @need("admin", "supervisor", "ops")
    def admin_group(gid):
        db = get_db()
        gr = q("SELECT g.*, l.number lnum, l.lectures, t.name tname FROM groups g JOIN levels l ON l.id=g.level_id LEFT JOIN users t ON t.id=g.teacher_id WHERE g.id=?", (gid,), one=True)
        if not gr:
            abort(404)
        cands = q("""SELECT e.id eid, u.name FROM enrollments e JOIN users u ON u.id=e.student_id WHERE e.level_id=?
                     AND e.status IN ('waitlist','pending_payment') ORDER BY u.name""", (gr["level_id"],))
        return group_workspace(gr, "admin/group.html", cands=cands, att=S.group_attendance_pct(db, gid), used=S.seats_used(db, gid),
                               teachers=q("SELECT id,name FROM users WHERE role='teacher' AND active=1 ORDER BY name"),
                               levels=q("SELECT * FROM levels ORDER BY number"),
                               msgs=q("""SELECT m.*, u.name FROM messages m JOIN users u ON u.id=m.student_id
                                         WHERE m.student_id IN (SELECT student_id FROM enrollments WHERE group_id=?) ORDER BY m.id DESC LIMIT 8""", (gid,)))

    @app.route("/admin/groups/<int:gid>/edit", methods=["POST"])
    @need("admin")
    def admin_group_edit(gid):
        f = request.form
        try:
            was = q("SELECT teacher_id FROM groups WHERE id=?", (gid,), one=True)
            new_t = to_int(f.get("teacher_id")) or None
            ex("UPDATE groups SET teacher_id=?, mode=?, course_type=?, capacity=?, min_students=?, location=?, online_link=? WHERE id=?",
               (new_t, f.get("mode", "offline") if f.get("mode") in ("online", "offline") else "offline",
                f.get("course_type") if f.get("course_type") in C.CT_KEYS else "general",
                max(1, to_int(f.get("capacity"), 10)), max(1, to_int(f.get("min_students"), 4)), clean(f.get("location")), clean(f.get("online_link")), gid))
            if f.get("days") or f.get("start_date"):
                check_start_day(f.get("start_date") or "", form_days(f))
                S.reschedule_group(get_db(), gid, f.get("start_date") or None, f.get("start_time") or None, f.get("end_time") or None,
                                   form_days(f) or None)
            late_note = None
            if new_t and not (was and was["teacher_id"]):
                # the day he took it over. Sessions held before it were not his work, and he is not paid for them
                today_ = S.today().isoformat()
                ex("UPDATE groups SET teacher_from=? WHERE id=?", (today_, gid))
                held_before = q("""SELECT COUNT(*) c FROM sessions WHERE group_id=? AND status='held' AND date<?""",
                                (gid, today_), one=True)["c"]
                if held_before:
                    late_note = tr(g.lang, "He takes the group over today. %s lectures were held before that and are not counted for him.") % held_before
            S.promote_waitlist(get_db(), q("SELECT level_id FROM groups WHERE id=?", (gid,), one=True)["level_id"])
            S.refresh_group_names(get_db())  # the name follows the instructor and the dates, never a typed label
            commit()
            flash_(late_note or tr(g.lang, "Saved."), "err" if late_note else "ok")
        except (ValueError, TypeError) as e:
            get_db().rollback()
            flash_(tr(g.lang, str(e)), "err")
        back = clean(f.get("next"), 200)
        if back.startswith("/admin/students/"):
            return redirect(back)
        return redirect(url_for("admin_group", gid=gid))

    @app.route("/admin/groups/<int:gid>/action", methods=["POST"])
    @need("admin")
    def admin_group_action(gid):
        a, db = request.form.get("action"), get_db()
        gr = q("SELECT * FROM groups WHERE id=?", (gid,), one=True)
        try:
            if a == "start":
                if S.seats_used(db, gid) < 1:
                    raise ValueError("A group needs at least one student to start.")
                if not gr["teacher_id"]:
                    raise ValueError("Pick the instructor first: a group does not start without one.")
                ex("UPDATE groups SET status='active' WHERE id=?", (gid,))
            elif a == "complete":
                S.complete_group(db, gid)
            elif a == "cancel":
                for e in q("SELECT id FROM enrollments WHERE group_id=? AND status='active'", (gid,)):
                    ex("UPDATE enrollments SET status='waitlist', group_id=NULL WHERE id=?", (e["id"],))
                ex("UPDATE groups SET status='cancelled' WHERE id=?", (gid,))
                S.promote_waitlist(db, gr["level_id"])
            elif a == "add_phone":
                found = S.find_student_by_phone(db, request.form.get("phone", ""))
                if not found:
                    raise ValueError("No student with this phone number.")
                if len(found) > 1:
                    raise ValueError("Several students match. Type the full phone number.")
                S.add_student_to_group(db, found[0]["id"], gid, force=bool(request.form.get("force")))
            elif a == "add":
                eid = to_int(request.form.get("eid"))
                e = q("SELECT * FROM enrollments WHERE id=?", (eid,), one=True)
                if not e:
                    raise ValueError("Student not found.")
                S.move_to_group(db, eid, gid)
            elif a == "remove":
                S.drop_enrollment(db, to_int(request.form.get("eid")))
            else:
                abort(400)
            audit(g.user["id"], "group_" + a, str(gid))
            commit()
            flash_(tr(g.lang, "Done."))
        except ValueError as e:
            db.rollback()
            flash_(tr(g.lang, str(e)), "err")
        return redirect(url_for("admin_group", gid=gid))

    @app.route("/admin/groups/<int:gid>/material", methods=["POST"])
    @need("admin", "teacher")
    def group_material(gid):
        gr = q("SELECT * FROM groups WHERE id=?", (gid,), one=True)
        if not gr or (g.user["role"] == "teacher" and gr["teacher_id"] != g.user["id"]):
            abort(403)
        f = request.form
        try:
            title = clean(f.get("title"), 120)
            if not title:
                raise ValueError("Title is required.")
            fname = save_upload(request.files.get("file"), ALLOWED_EXT, "m", max_mb=15)
            url = clean(f.get("url"), 300)
            if not fname and not url.startswith(("http://", "https://")):
                raise ValueError("Upload a file or paste a link starting with http.")
            mid = ex("INSERT INTO materials(group_id,session_number,title,kind,url,filename,uploaded_by) VALUES(?,?,?,?,?,?,?)",
                     (gid, to_int(f.get("session_number")) or None, title, f.get("kind", "pdf") if f.get("kind") in ("pdf", "audio", "video", "link", "other") else "other",
                      url if not fname else "", fname, g.user["id"]))
            if f.get("notify"):
                for m in S.members(get_db(), gid):
                    S.send_message(get_db(), m["id"], "material", "New material in %s: %s", dedupe="mat%d" % mid, args=(gr["name"], title), link="/student/materials")
            commit()
            flash_(tr(g.lang, "Material added."))
        except ValueError as e:
            get_db().rollback()
            flash_(tr(g.lang, str(e)), "err")
        return redirect(url_for("teacher_group" if g.user["role"] == "teacher" else "admin_group", gid=gid))

    @app.route("/admin/materials/<int:mid>/delete", methods=["POST"])
    @need("admin", "teacher")
    def material_delete(mid):
        m = q("SELECT m.*, g.teacher_id FROM materials m JOIN groups g ON g.id=m.group_id WHERE m.id=?", (mid,), one=True)
        if not m or (g.user["role"] == "teacher" and m["teacher_id"] != g.user["id"]):
            abort(403)
        ex("DELETE FROM materials WHERE id=?", (mid,))
        commit()
        if m["filename"]:
            path = os.path.join(app.config["UPLOAD_DIR"], m["filename"])
            try:
                if os.path.isfile(path):
                    os.remove(path)
            except OSError:
                pass
        audit(g.user["id"], "material_deleted", "%s %s" % (mid, m["title"]))
        flash_(tr(g.lang, "Material deleted."))
        return back("index")

    # student stages
    # students
    @app.route("/admin/students")
    @need("admin", "ops")
    def admin_students():
        a = request.args
        lstate = a.get("last", "")
        status = a.get("status", "")
        # the two level choices sit in the same list as the six statuses: one control, one value, so what the screen
        # shows and what the table holds can never disagree
        if status in ("last:last", "last:done"):
            lstate, status = status.split(":", 1)[1], ""
        f = dict(q=a.get("q", ""), level=a.get("level", ""), status=status, ct=a.get("ct", ""), mode=a.get("mode", ""),
                 stage=a.get("stage", ""), course=a.get("course", ""))
        # The chips and the table have to describe the same set: the rows are read once with every filter except the
        # two chip choices, then the chips are counted from those very rows and the table is that same list narrowed
        # to the chosen chip. So a level, a course type, online or offline, a stage or a search move every counter.
        year, years = chosen_year()
        yid = year["id"] if year else None
        pool = student_rows(f["q"], f["level"], "", f["ct"], f["mode"], f["stage"], f["course"], "", yid)
        counts = {"all": len(pool)}
        for k, _en, _ar in C.STATUSES:
            counts[k] = 0
        lvl_counts = {"last": 0, "done": 0}
        for r in pool:
            st_ = r.get("sstatus") or ""
            counts[st_] = counts.get(st_, 0) + 1
            if r.get("level_state"):
                lvl_counts[r["level_state"]] = lvl_counts.get(r["level_state"], 0) + 1
        rows = [r for r in pool
                if (not f["status"] or (r.get("sstatus") or "") == f["status"])
                and (not lstate or r.get("level_state") == lstate)]
        # a chip keeps every filter around it, so clicking one never widens the set it was counted over
        keep = {k: v for k, v in (("q", f["q"]), ("level", f["level"]), ("ct", f["ct"]), ("mode", f["mode"]),
                                  ("stage", f["stage"]), ("course", f["course"]), ("year", str(yid) if yid else "")) if v}

        pg = paginate(rows, request.args)
        pg_keep = dict(keep)
        if lstate:
            pg_keep["last"] = lstate
        return render_template("admin/students.html",
                               rows=pg["rows"], pg=pg, pg_keep=pg_keep, f=f, lstate=lstate,
                               lvl_counts=lvl_counts, counts=counts, keep=keep,
                               levels=active_levels(), statuses=C.STATUSES, year=year, years=years)

    @app.route("/admin/students/new", methods=["POST"])
    @need("admin", "owner")
    def admin_student_new():
        f = request.form
        name, email, phone = clean(f.get("name"), 80), clean(f.get("email")).lower(), S.norm_phone(f.get("phone"))
        ct, mode = f.get("course_type", "general"), f.get("mode", "online")
        lvl_id = to_int(f.get("level_id")) or q("SELECT id FROM levels WHERE number=1", one=True)["id"]
        if not name or (len(phone) < 10 and "@" not in email) or ct not in C.CT_KEYS or mode not in C.MODES:
            flash_(tr(g.lang, "Name, a phone or email, course type and mode are required."), "err")
            return redirect(url_for("admin_students"))
        if (email and q("SELECT 1 FROM users WHERE email=?", (email,), one=True)) or (phone and q("SELECT 1 FROM users WHERE phone=?", (phone,), one=True)):
            flash_(tr(g.lang, "This email or phone is already used."), "err")
            return redirect(url_for("admin_students"))
        pw = new_password()
        uid = ex("INSERT INTO users(name,email,phone,role,password_hash,must_change_password) VALUES(?,?,?,?,?,1)",
                 (name, email or None, phone, "student", generate_password_hash(pw)))
        ex("INSERT INTO students(user_id,level_id,course_type,mode,format,stage) VALUES(?,?,?,?,?,'interviewed')",
           (uid, lvl_id, ct, mode, "private" if f.get("format") == "private" else "group"))
        send_on = clean(f.get("docs_send_on"), 10)
        if send_on:
            ex("UPDATE users SET docs_send_on=? WHERE id=?", (send_on, uid))
        audit(g.user["id"], "student_created", str(uid))
        commit()
        flash("%s %s / %s" % (tr(g.lang, "Student created. Temporary password (shown once):"), email or phone, pw), "ok")
        return redirect(url_for("admin_student", sid=uid))

    @app.route("/admin/students/<int:sid>")
    @need("admin", "ops", "supervisor")
    def admin_student(sid):
        db = get_db()
        u = q("""SELECT u.*, s.level_id, s.notes, s.status sstatus, s.placement_score, s.course_type, s.mode, s.format, s.stage,
                 s.interview_when, s.interview_notes, s.interview_level_id, s.interview_teacher_id, s.stage_tag, s.stage_tag_level, s.stage_tag_note,
                 s.stage_tag_at, s.stage_tag_by, s.hear_about, s.status_prev, s.cs_agent, s.booked_at,
                 s.contract_signed, s.contract_at, s.contract_by, l.number lnum FROM users u JOIN students s ON s.user_id=u.id
                 LEFT JOIN levels l ON l.id=s.level_id WHERE u.id=?""", (sid,), one=True)
        if not u:
            abort(404)
        consent_row = q("SELECT * FROM consents WHERE user_id=? ORDER BY id DESC LIMIT 1", (sid,), one=True)
        fb_rows = q("""SELECT r.*, g.name gname, (SELECT AVG(a.score) FROM fb_answers a WHERE a.response_id=r.id) avg_score
                       FROM fb_responses r LEFT JOIN groups g ON g.id=r.group_id
                       WHERE r.student_id=? AND COALESCE(r.checkin,'')='' ORDER BY r.submitted_at DESC LIMIT 6""", (sid,), db=db)
        enr = []
        enr_rows = q("""SELECT e.*, l.number lnum, l.price, l.name_en lname, g.name gname, g.start_date gstart
                        FROM enrollments e JOIN levels l ON l.id=e.level_id LEFT JOIN groups g ON g.id=e.group_id
                        WHERE e.student_id=? ORDER BY e.id DESC""", (sid,))
        pay_states = S.payment_states(db, [r["id"] for r in enr_rows])
        # the money behind each account: the payments, the refunds and the booking row that opened it, kept to their
        # own enrollment so one booking's money never shows on another's card
        pays_rows = [dict(r) for r in q("""SELECT p.*, l.number lnum FROM payments p
                                           LEFT JOIN enrollments e ON e.id=p.enrollment_id
                                           LEFT JOIN levels l ON l.id=e.level_id
                                           WHERE p.student_id=? ORDER BY p.paid_at, p.id""", (sid,))]
        refs_rows = [dict(r) for r in q("""SELECT r.*, u2.name byname FROM refunds r
                                           LEFT JOIN users u2 ON u2.id=r.by_user
                                           WHERE r.student_id=? ORDER BY r.date DESC, r.id DESC""", (sid,))]
        bk_rows = {}
        for _b in q("""SELECT b.*, u.name cs_name FROM bookings b LEFT JOIN users u ON u.id=b.cs_agent
                       WHERE b.student_id=? ORDER BY b.id""", (sid,)):
            bk_rows[_b["enrollment_id"]] = dict(_b)
        for e in enr_rows:
            d = dict(e)
            d["pay"] = pay_states.get(e["id"], "unpaid")
            d["money"] = S.enrollment_money(db, e["id"])
            d["inst"] = S.installments_for(db, e["id"])
            d["att"] = S.attendance_stats(db, sid, e["group_id"]) if e["group_id"] else None
            d["pays"] = [p for p in pays_rows if p["enrollment_id"] == e["id"]]
            d["refs"] = [r for r in refs_rows if r["enrollment_id"] == e["id"]]
            d["bk"] = bk_rows.get(e["id"])
            d["overpaid"] = max(0, (d["money"]["paid"] or 0) - (d["money"]["net"] or 0))
            d["repeat_flag"] = bool(d["bk"] and (d["bk"].get("repeat_levels") or "").strip())
            # when he started: the first lecture he actually attends. A group that was already running does not
            # give him the group's first lecture; his start is the first session after he booked.
            _booked = (d["bk"]["booked_at"] if d["bk"] else None) or (e["created_at"] or "")[:10]
            _first = S.first_session_date(db, e["group_id"], _booked) if e["group_id"] else None
            d["start_date"] = _first or (e["gstart"] if "gstart" in e.keys() else None) or _booked
            enr.append(d)
        # one line for the whole file: how many bookings, and the money across them
        acct_tot = {"n": len(enr),
                    "net": sum((d["money"]["net"] or 0) for d in enr),
                    "paid": sum((d["money"]["paid"] or 0) for d in enr),
                    "balance": sum((d["money"]["balance"] or 0) for d in enr)}
        # the level list under «add to a group»: one line per level, however many times it was booked
        enr_levels, _seen = [], set()
        for d in enr:
            if d["lnum"] in _seen:
                continue
            _seen.add(d["lnum"])
            enr_levels.append(dict(d, times=sum(1 for x in enr if x["lnum"] == d["lnum"])))
        lvl_price = q("SELECT price FROM levels WHERE id=?", (u["level_id"],), one=True)
        lvl_price = (lvl_price["price"] if lvl_price else 0) or 0
        # what the booking form starts at: the price of the last booking, so the field is never blank beside a card
        # that shows a number, and the level list price when nothing has been booked yet
        prefill_price = (enr[0]["money"]["net"] if enr else 0) or lvl_price
        # the booking form opens empty once a booking is saved, comes back filled when a save was rejected, and
        # otherwise starts from the last booking's price and the student's own level
        draft = session.pop("book_draft", None)
        if draft:
            book_form = {"offer": draft.get("book_choice", ""), "level": draft.get("level_id", ""),
                         "total": draft.get("total_price", ""), "disc": draft.get("discount", "0") or "0",
                         "reason": draft.get("discount_reason", ""), "pay": draft.get("pay_mode", "cash") or "cash",
                         "parts": draft.get("parts", "1") or "1", "first_due": draft.get("first_due", ""),
                         "cs": draft.get("cs_agent", ""), "booked_at": draft.get("booked_at", ""),
                         "down": draft.get("down_payment", "0") or "0",
                         "inst": list(zip(draft.get("inst_date") or [], draft.get("inst_amount") or []))}
        elif request.args.get("booked"):
            book_form = {"offer": "", "level": "", "total": "", "disc": "0", "reason": "", "pay": "cash",
                         "parts": "1", "first_due": "", "cs": "", "booked_at": S.today().isoformat(),
                         "down": "0", "inst": []}
        else:
            book_form = {"offer": "", "level": u["level_id"], "total": prefill_price, "disc": 0, "reason": "",
                         "pay": "cash", "parts": "1", "first_due": "",
                         "cs": u["cs_agent"] or "", "booked_at": u["booked_at"] or S.today().isoformat(),
                         "down": "0", "inst": []}
        prepare_record(sid)
        rec = record_for(sid, g.user["role"])
        att = S.placement_attempt_for(db, sid)
        per = json.loads(att["per_step"]) if att else {}
        bk = q("""SELECT b.*, l.number lnum, u.name cs_name FROM bookings b
                  LEFT JOIN levels l ON l.id=b.level_id LEFT JOIN users u ON u.id=b.cs_agent
                  WHERE b.student_id=? ORDER BY b.id DESC LIMIT 1""", (sid,), one=True)
        repeats = []
        if g.user["role"] in ("admin", "ops", "owner", "management"):
            for r in q("""SELECT b.*, u.name cs_name FROM bookings b LEFT JOIN users u ON u.id=b.cs_agent
                          WHERE b.student_id=? AND b.repeat_levels<>'' ORDER BY b.booked_at DESC, b.id DESC""", (sid,)):
                d = dict(r)
                d["nums"] = [int(x) for x in (r["repeat_levels"] or "").split(",") if x.isdigit()]
                repeats.append(d)
        # the price list as the manual booking entry offers it: the packages he sells, and a private course
        price_presets = []
        for _pk, _plab in (("package:1", None), ("package:2", None), ("package:3", None), ("private", "Private session")):
            _pv = PR.current(get_db(), _pk)
            if _pv:
                price_presets.append({"key": _pk, "amount": _pv,
                                      "label": lvcount(int(_pk.split(":")[1])) if _pk.startswith("package:") else tr(g.lang, _plab)})
        open_groups = q("""SELECT g.*, l.number lnum, (SELECT COUNT(*) FROM enrollments e WHERE e.group_id=g.id AND e.status='active') used
                           FROM groups g JOIN levels l ON l.id=g.level_id WHERE g.status IN ('forming','active')
                           ORDER BY (g.level_id=?) DESC, (g.course_type=?) DESC, g.start_date""", (u["level_id"], u["course_type"]))
        # the group for his level that has not started yet: he goes into it by himself once the payment is confirmed.
        # When there is none, the card offers the two choices instead of putting him in a group that already runs.
        unstarted = q("""SELECT g.*, l.number lnum, (SELECT COUNT(*) FROM enrollments e WHERE e.group_id=g.id AND e.status='active') used
                         FROM groups g JOIN levels l ON l.id=g.level_id
                         WHERE g.level_id=? AND g.status='forming'
                         AND (SELECT COUNT(*) FROM sessions s WHERE s.group_id=g.id AND s.status='held')=0
                         ORDER BY g.start_date""", (u["level_id"],), one=True)
        if unstarted and unstarted["used"] >= unstarted["capacity"]:
            unstarted = None
        # where he actually sits now, and how he got there: auto when his payment seated him, manual when the office
        # picked the group, new_group when a group was opened for him on the spot
        mine = q("""SELECT e.id eid, e.created_at added_at, e.status est, e.source esource, e.group_id,
                           (SELECT COUNT(*) FROM enrollments e2 WHERE e2.group_id=g.id AND e2.status='active') used,
                           g.*, l.number lnum
                    FROM enrollments e JOIN groups g ON g.id=e.group_id JOIN levels l ON l.id=g.level_id
                    WHERE e.student_id=? AND e.status IN ('active','pending_payment') AND e.group_id IS NOT NULL
                    ORDER BY e.id DESC LIMIT 1""", (sid,), one=True)
        numbers = group_numbers()
        # the journey line: each step from the record that proves it, read as one sequence
        _raw = [True,
                att is not None,
                bool(u["interview_level_id"]),
                any(e.get("group_id") for e in enr)]
        journey_steps, _gap = [], False
        for _f in _raw:
            _done = _f and not _gap
            if not _done:
                _gap = True
            journey_steps.append(_done)
        journey_now = journey_steps.index(False) if False in journey_steps else -1
        journey_skipped = [i for i, f in enumerate(_raw) if f and not journey_steps[i]]
        journey_proven = sum(1 for f in journey_steps if f) - 1
        _order = ["registered", "tested", "interviewed", "placed"]
        journey_claim = _order.index(u["stage"]) if u["stage"] in _order else -1
        money_in = q("""SELECT COALESCE(SUM(amount),0) s FROM payments
                        WHERE student_id=? AND status='approved'""", (sid,), one=True)["s"]
        money_back = q("""SELECT COALESCE(SUM(amount),0) s FROM refunds
                          WHERE student_id=? AND kind='cash' AND status='confirmed'""", (sid,), one=True)["s"]
        from . import docs as _d
        doc_rows = _d.docs_of(db, sid)
        for k, v in doc_rows.items():
            v["title"] = (_d.texts(db).get(k) or {}).get("title", k)
        return render_template("admin/student.html", consent=consent_row, fb=fb_rows, docs=doc_rows, u=u, enr=enr, accounts=enr, enr_levels=enr_levels,
                               acct_tot=acct_tot, lvl_price=prefill_price, book_form=book_form,
                               refunds=refs_rows,
                               money_in=money_in, money_back=money_back, today=S.today().isoformat(), att=att, per=per, open_groups=open_groups, levels=active_levels(),
                               unstarted=unstarted, mine=mine, numbers=numbers,
                               pays=pays_rows,
                               fups=[dict(x, note=follow_note(x["note"], g.lang)) for x in q("SELECT * FROM followups WHERE student_id=? ORDER BY id DESC", (sid,))],
                               msgs=q("SELECT * FROM messages WHERE student_id=? AND via!='whatsapp' ORDER BY id DESC LIMIT 10", (sid,)),
                               notes=rec[0], o2o=rec[1], appointments=appointments_for(sid),
                               placement=placement_for(sid),
                               can_note=False, is_admin=True, next_url=request.path,
                               offers_by_course=offers_by_course(),
                               offers_loose=q("SELECT * FROM offers WHERE active=1 AND course_id IS NULL ORDER BY label"),
                               price_presets=price_presets,
                               booking=bk, repeats=repeats,
                               level_state=level_state_of(u["lnum"], bk["level_sequence"] if bk else "",
                                                          enr[0]["package_levels"] if enr else 1,
                                                          enr[0]["lnum"] if enr else None),
                               booking_seq=[int(x) for x in (bk["level_sequence"] or "").split(",") if x.isdigit()] if bk else [],
                               staff_list=q("""SELECT id, name, role FROM users WHERE active=1 AND role IN
                                               ('owner','admin','management','ops','supervisor','sales') ORDER BY name"""),
                               fee=PR.current(get_db(), "placement") or 0,
                               pfee=q("SELECT * FROM payments WHERE student_id=? AND channel='placement' ORDER BY id DESC",
                                      (sid,), one=True),
                               statuses=C.STATUSES, old_statuses=C.OLD_STATUSES,
                               journey=journey_steps, journey_now=journey_now,
                               journey_skipped=journey_skipped, journey_proven=journey_proven,
                               journey_claim=journey_claim,
                               admin_notes=q("""SELECT n.*, a.name aname FROM student_notes n LEFT JOIN users a ON a.id=n.author_id
                                                 WHERE n.student_id=? AND n.kind='admin' ORDER BY n.id DESC""", (sid,)),
                               teachers=q("SELECT id,name FROM users WHERE role='teacher' AND active=1 ORDER BY name"),
                               note_staff_roles=NOTE_STAFF_ROLES)

    @app.route("/admin/students/<int:sid>/edit", methods=["POST"])
    @need("admin")
    def admin_student_edit(sid):
        f = request.form
        a = f.get("action", "save")
        if not q("SELECT 1 FROM students WHERE user_id=?", (sid,), one=True):
            abort(404)
        if a == "note_add":
            if g.user["role"] not in NOTE_STAFF_ROLES:
                abort(403)
            body = clean(f.get("note"), 1000)
            if body:
                ex("""INSERT INTO student_notes(student_id,author_id,audience,audience_roles,kind,body)
                      VALUES(?,?,?,?,?,?)""", (sid, g.user["id"], "admin", ",".join(NOTE_STAFF_ROLES), "admin", body))
                audit(g.user["id"], "student_note", "%s" % sid)
                commit()
                flash_(tr(g.lang, "The note is added to the log."))
            return redirect(url_for("admin_student", sid=sid))
        if a == "reset":
            pw = new_password()
            ex("UPDATE users SET password_hash=?, must_change_password=1 WHERE id=?", (generate_password_hash(pw), sid))
            audit(g.user["id"], "password_reset", str(sid))
            commit()
            flash("%s %s" % (tr(g.lang, "New temporary password (shown once):"), pw), "ok")
        elif a == "interview":
            lv = q("SELECT * FROM levels WHERE id=?", (to_int(f.get("level_id")),), one=True)
            if not lv:
                flash_(tr(g.lang, "Choose the level the instructor reported."), "err")
            else:
                # the admin sets the day and the time as two fields; the block keeps them as one stored value
                day = clean(f.get("interview_date"), 10)
                clock = clean(f.get("interview_time"), 5)
                when = ("%s %s" % (day, clock)).strip() if (day or clock) else clean(f.get("interview_when"), 60)
                ex("""UPDATE students SET interview_when=?, interview_level_id=?, interview_teacher_id=?, level_id=?,
                      stage=CASE WHEN stage='placed' THEN 'placed' ELSE 'interviewed' END WHERE user_id=?""",
                   (when, lv["id"], to_int(f.get("interview_teacher_id")) or None, lv["id"], sid))
                S.resolve_followups(get_db(), sid, ("placement",))
                audit(g.user["id"], "interview_level", "%d:%d" % (sid, lv["number"]))
                commit()
                flash_(tr(g.lang, "Saved. The student's level is now the instructor's level."))
        elif a == "interview_send":
            th = q("SELECT * FROM users WHERE id=? AND role='teacher' AND active=1",
                   (to_int(f.get("interview_teacher_id")),), one=True)
            day = clean(f.get("interview_date"), 10)
            clock = clean(f.get("interview_time"), 5)
            if not (th and day and clock):
                flash_(tr(g.lang, "Choose the instructor, the day and the time first."), "err")
            else:
                when = "%s %s" % (day, clock)
                ex("UPDATE students SET interview_when=?, interview_teacher_id=? WHERE user_id=?", (when, th["id"], sid))
                # every appointment keeps its own row, so a new one never erases the one before it
                ex("""INSERT INTO student_appointments(student_id, at, teacher_id, created_by) VALUES(?,?,?,?)""",
                   (sid, when, th["id"], g.user["id"]))
                stu = q("SELECT id, name, lang FROM users WHERE id=?", (sid,), one=True)

                def nice(lang):
                    try:
                        d = datetime.strptime(day, "%Y-%m-%d")
                    except ValueError:
                        return day
                    return d.strftime("%d/%m/%Y" if (lang or "ar") == "ar" else "%m/%d/%Y")

                S.send_message(get_db(), sid, "interview", "Your placement chat with %s is on %s at %s.",
                               args=(th["name"], nice(stu["lang"]), clock))
                S.send_message(get_db(), th["id"], "interview", "Placement chat with %s is on %s at %s.",
                               args=(stu["name"], nice(th["lang"]), clock))
                audit(g.user["id"], "interview", "%s sent %s %s to %s" % (sid, day, clock, th["id"]))
                commit()
                flash_(tr(g.lang, "The appointment reached the student and the instructor."))
        elif a == "essay_note":
            ex("UPDATE placement_attempts SET essay_note=? WHERE id=?", (clean(f.get("essay_note"), 1000), to_int(f.get("aid"))))
            commit()
            flash_(tr(g.lang, "Saved."))
        elif a == "to_group":
            try:
                gid_ = to_int(f.get("gid"))
                # a manual choice cancels the automatic seat: he is not left in two groups
                for o in q("""SELECT e.id, g.status gs FROM enrollments e JOIN groups g ON g.id=e.group_id
                              WHERE e.student_id=? AND e.status='active' AND e.group_id IS NOT NULL AND e.group_id<>?
                                AND g.status='forming'
                                AND (SELECT COUNT(*) FROM sessions s WHERE s.group_id=g.id AND s.status='held')=0""",
                           (sid, gid_), db=get_db()):
                    ex("UPDATE enrollments SET status='dropped' WHERE id=?", (o["id"],), db=get_db())
                    audit(g.user["id"], "group_auto_cancelled", "%s %s" % (sid, o["id"]), db=get_db())
                S.add_student_to_group(get_db(), sid, gid_, force=bool(f.get("force")))
                commit()
                flash_(tr(g.lang, "Student added to the group."))
            except ValueError as e:
                get_db().rollback()
                flash_(tr(g.lang, str(e)), "err")
        elif a == "no_group":
            # «من غير مجموعة»: the office says out loud that he stays without a group until one opens for him
            audit(g.user["id"], "student_no_group", str(sid))
            commit()
            flash_(tr(g.lang, "Left without a group until you open one for him."))
            return redirect(url_for("admin_student", sid=sid))
        elif a == "new_group_for_level":
            # «أفتح مجموعة جديدة للمستوى ده»: the group is opened with the days and times he picked, and the
            # student goes straight into it, so he is never left between two screens
            stu = q("SELECT * FROM students WHERE user_id=?", (sid,), one=True)
            lv = q("SELECT * FROM levels WHERE id=?", (stu["level_id"],), one=True) if stu["level_id"] else None
            if not lv:
                flash_(tr(g.lang, "Pick the level the booking is for."), "err")
                return redirect(url_for("admin_student", sid=sid))
            try:
                check_start_day(f.get("start_date", ""), form_days(f))
                # the name is built from the group's own parts (level, its number, the instructor) when it is
                # drawn, so it can never freeze in the language of whoever opened it
                gname = clean(f.get("name"), 80)
                gid = S.create_group(get_db(), gname, lv["id"], to_int(f.get("teacher_id")) or None,
                                     stu["mode"] or "offline", form_days(f), f.get("start_time", ""), f.get("end_time", ""),
                                     to_int(f.get("capacity"), 10), f.get("start_date", ""), to_int(f.get("min_students"), 4),
                                     clean(f.get("location")), "", stu["course_type"] or "general", stu["format"] or "group")
                S.add_student_to_group(get_db(), sid, gid, force=True)
                ex("""UPDATE enrollments SET source='new_group' WHERE student_id=? AND group_id=?
                      AND status='active'""", (sid, gid), db=get_db())
                audit(g.user["id"], "group_created", str(gid))
                audit(g.user["id"], "to_group", "%s -> %s" % (sid, gid))
                commit()
                flash_(tr(g.lang, "The group is open and the student is in it."))
            except (ValueError, TypeError) as err:
                get_db().rollback()
                flash_(tr(g.lang, str(err)), "err")
            return redirect(url_for("admin_student", sid=sid))
        elif a == "booking_save":
            # what he typed is kept in the session until the booking is saved, so a rejected save comes back filled
            def keep_draft():
                d = {k: (f.get(k) or "") for k in
                     ("book_choice", "level_id", "total_price", "discount", "discount_reason",
                      "pay_mode", "parts", "first_due", "cs_agent", "booked_at", "down_payment")}
                d["inst_date"] = f.getlist("inst_date")
                d["inst_amount"] = f.getlist("inst_amount")
                session["book_draft"] = d
            # One form for the whole booking: what he bought (a package from the price list, or a price the desk types),
            # the price it was sold at, how he pays, and who took it. It writes the same records the two old cards wrote:
            # the student's level and booking date, the enrollment, the plan with its installments, and the booking row.
            choice = clean(f.get("book_choice"), 20)
            oid = to_int(choice[2:]) if choice.startswith("o:") else 0
            kind = choice[2:] if choice.startswith("k:") else ""
            offer = q("SELECT * FROM offers WHERE id=? AND active=1", (oid,), one=True) if oid else None
            if not choice or (oid and not offer) or (not oid and kind not in ("1", "2", "3", "private", "private_group")):
                keep_draft()
                flash_(tr(g.lang, "Pick what he booked."), "err")
                return redirect(url_for("admin_student", sid=sid))
            lv = to_int(f.get("level_id"))
            # the offer's start level is a suggestion: the level the employee picked always wins
            if not lv and offer and offer["level_number"]:
                lrow = q("SELECT id FROM levels WHERE number=?", (offer["level_number"],), one=True)
                lv = lrow["id"] if lrow else None
            if not lv or not q("SELECT 1 FROM levels WHERE id=?", (lv,), one=True):
                keep_draft()
                flash_(tr(g.lang, "Pick the level the booking is for."), "err")
                return redirect(url_for("admin_student", sid=sid))
            if offer:
                levels_n = max(1, min(12, offer["levels"] or 1))
                label = offer["label"]
                listed = offer["amount"] or 0
                # a row the course sells as private makes a private booking; the rest are group bookings
                ctype, fmt = None, ("private" if offer["kind"] == "private" else None)
            else:
                if kind == "private":
                    levels_n, ctype, fmt, label = 1, "general", "private", tr(g.lang, "Private session")
                elif kind == "private_group":
                    levels_n, ctype, fmt, label = 1, "general", "group", tr(g.lang, "Private group")
                else:
                    levels_n, ctype, fmt = int(kind), None, None
                    label = lvcount(levels_n)
                listed = 0
            # the total: what the employee typed wins, and the price list only fills an empty field
            total = to_int(f.get("total_price"), 0) or listed
            if total <= 0:
                keep_draft()
                flash_(tr(g.lang, "Enter the total price."), "err")
                return redirect(url_for("admin_student", sid=sid))
            disc = to_int(f.get("discount"), 0)
            if disc < 0 or disc > total:
                keep_draft()
                flash_(tr(g.lang, "The actual price cannot be more than the total."), "err")
                return redirect(url_for("admin_student", sid=sid))
            actual = total - disc
            reason = clean(f.get("discount_reason"), 200) if disc else ""
            if disc and not reason:
                keep_draft()
                flash_(tr(g.lang, "Write the reason for the discount."), "err")
                return redirect(url_for("admin_student", sid=sid))
            pay = f.get("pay_mode") or "cash"
            parts = max(1, min(5, to_int(f.get("parts"), 1))) if pay == "installments" else 1
            first_due = (clean(f.get("first_due"), 10) if pay == "installments" else "") or S.today().isoformat()
            # money taken at the desk now, and the schedule he wrote himself: each row has its own date and amount,
            # and the two together have to add up to what he pays
            down = max(0, to_int(f.get("down_payment"), 0)) if pay == "installments" else 0
            if down > actual:
                keep_draft()
                flash_(tr(g.lang, "The down payment cannot be more than what he pays."), "err")
                return redirect(url_for("admin_student", sid=sid))
            schedule = None
            if pay == "installments":
                rows_d = [clean(x, 10) for x in f.getlist("inst_date")]
                rows_a = [to_int(x, 0) for x in f.getlist("inst_amount")]
                if len(rows_d) != len(rows_a) or not rows_d:
                    keep_draft()
                    flash_(tr(g.lang, "Every installment needs its own date and its own amount."), "err")
                    return redirect(url_for("admin_student", sid=sid))
                for _d in rows_d:
                    try:
                        S.parse_date(_d)
                    except ValueError:
                        keep_draft()
                        flash_(tr(g.lang, "Write a date for every installment."), "err")
                        return redirect(url_for("admin_student", sid=sid))
                if any(_a < 0 for _a in rows_a):
                    keep_draft()
                    flash_(tr(g.lang, "An installment cannot be a minus number."), "err")
                    return redirect(url_for("admin_student", sid=sid))
                if sum(rows_a) + down != actual:
                    keep_draft()
                    flash_(tr(g.lang, "The down payment and the installments have to add up to what he pays (%(net)s). They add up to %(got)s now.")
                           % {"net": "{:,}".format(actual), "got": "{:,}".format(down + sum(rows_a))}, "err")
                    return redirect(url_for("admin_student", sid=sid))
                schedule = list(zip(rows_d, rows_a))
                parts = len(schedule)
            cs = to_int(f.get("cs_agent"))
            when = clean(f.get("booked_at"), 20) or S.today().isoformat()  # an empty date means today, never blank
            try:
                e = q("SELECT * FROM enrollments WHERE student_id=? ORDER BY id DESC LIMIT 1", (sid,), one=True)
                eid = e["id"] if e else None
                # what he is about to cover, and whether he already covered any of it: a level he did before makes this
                # booking a repeat, and the repeated level is the one he is on now.
                run = level_run(lv, levels_n)
                reps = repeats_in(sid, run, enrollment_id=eid)
                # an enrollment nobody has paid a piastre on yet is the same purchase: it is corrected, not duplicated.
                reuse = bool(e) and not q("""SELECT 1 FROM payments WHERE enrollment_id=? AND status='approved'""",
                                          (e["id"],), one=True)
                if reuse:
                    eid = e["id"]
                    ex("UPDATE enrollments SET level_id=? WHERE id=?", (lv, eid))
                else:
                    eid = ex("""INSERT INTO enrollments(student_id,level_id,status,package_levels,price,offer_id,created_by,year_id)
                                VALUES(?,?,'pending_payment',?,0,?,?,?)""",
                             (sid, lv, levels_n, oid or None, g.user["id"], S.year_id(get_db())))
                if oid:
                    ex("UPDATE enrollments SET offer_id=? WHERE id=?", (oid, eid))
                if ctype or fmt:
                    ex("""UPDATE students SET course_type=COALESCE(?,course_type), format=COALESCE(?,format)
                          WHERE user_id=?""", (ctype, fmt, sid))
                now_level = (level_id_of(reps[0]) if reps else None) or lv
                if now_level and q("SELECT 1 FROM levels WHERE id=?", (now_level,), one=True):
                    ex("""UPDATE students SET level_id=?, booked_at=?, cs_agent=COALESCE(?,cs_agent)
                          WHERE user_id=?""", (now_level, when, cs or None, sid))
                # the plan is the authority on price, discount and installments; the account block recalculates from it
                S.set_enrollment_plan(get_db(), eid, levels_n, price=total, discount=disc, parts=parts,
                                      first_due=first_due, reason=reason, user=dict(g.user),
                                      down=down, schedule=schedule)
                if down:
                    # the money he took now is a payment like any desk payment: it waits for review on the payments screen
                    S.add_payment(get_db(), sid, eid, down, "cash", status="pending", user_id=g.user["id"],
                                  paid_at=when, note=tr(g.lang, "Down payment"))
                ex("""INSERT INTO bookings(student_id,enrollment_id,offer_id,offer_label,amount,levels,level_id,cs_agent,
                                         booked_at,level_sequence,repeat_levels,created_by,year_id)
                      VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                   (sid, eid, oid or None, label, actual, levels_n, lv, cs or g.user["id"], when,
                    ",".join(str(x) for x in run), ",".join(str(x) for x in reps), g.user["id"], S.year_id(get_db())))
                recompute_repeats(sid)
                audit(g.user["id"], "booking_save",
                      "%s eid=%s choice=%s total=%s disc=%s actual=%s parts=%s level=%s cs=%s repeat=%s"
                      % (sid, eid, choice, total, disc, actual, parts, lv, cs, ",".join(str(x) for x in reps) or "-"))
                commit()
                session.pop("book_draft", None)
                flash_(tr(g.lang, "The booking is saved. The account above now shows it."))
                return redirect(url_for("admin_student", sid=sid, booked=1))
            except (ValueError, TypeError) as err:
                get_db().rollback()
                keep_draft()
                flash_(tr(g.lang, str(err)), "err")
        elif a == "booking_edit":
            if g.user["role"] not in ("admin", "owner"):
                abort(403)
            b = q("SELECT * FROM bookings WHERE id=? AND student_id=?", (to_int(f.get("bid")), sid), one=True)
            if not b:
                abort(404)
            lv = to_int(f.get("level_id")) or b["level_id"]
            levels = to_int(f.get("levels")) or b["levels"]
            levels = max(1, min(12, levels))
            if lv and not q("SELECT 1 FROM levels WHERE id=?", (lv,), one=True):
                lv = b["level_id"]
            run = level_run(lv, levels)
            reps = repeats_in(sid, run, booking_id=b["id"], enrollment_id=b["enrollment_id"])
            ex("UPDATE bookings SET level_id=?, levels=?, level_sequence=?, repeat_levels=? WHERE id=?",
               (lv, levels, ",".join(str(x) for x in run), ",".join(str(x) for x in reps), b["id"]))
            if b["enrollment_id"] and q("SELECT 1 FROM enrollments WHERE id=?", (b["enrollment_id"],), one=True):
                ex("UPDATE enrollments SET level_id=?, package_levels=? WHERE id=?", (lv, levels, b["enrollment_id"]))
            now_level = (level_id_of(reps[0]) if reps else None) or lv
            if now_level:
                ex("UPDATE students SET level_id=? WHERE user_id=?", (now_level, sid))
            recompute_repeats(sid)
            audit(g.user["id"], "booking_edit", "%s booking=%s level=%s levels=%s repeat=%s"
                  % (sid, b["id"], lv, levels, ",".join(str(x) for x in reps) or "-"))
            commit()
            flash_(tr(g.lang, "The booking was updated."))
        elif a == "contract":
            signed = 1 if f.get("signed") == "1" else 0
            ex("UPDATE students SET contract_signed=?, contract_at=?, contract_by=? WHERE user_id=?",
               (signed, clean(f.get("contract_at"), 20) if signed else "", g.user["id"] if signed else None, sid))
            audit(g.user["id"], "contract", "%s signed=%s" % (sid, signed))
            commit()
            flash_(tr(g.lang, "The contract was recorded."))
        elif a == "enroll":
            lv = to_int(f.get("level_id"))
            if q("SELECT 1 FROM levels WHERE id=?", (lv,), one=True):
                S.enroll(get_db(), sid, lv)
                ex("UPDATE students SET level_id=? WHERE user_id=?", (lv, sid))
                commit()
                flash_(tr(g.lang, "Enrollment created. It waits for payment."))
        else:
            name, phone = clean(f.get("name"), 80), S.norm_phone(f.get("phone"))
            email = clean(f.get("email")).lower()
            ct, mode = f.get("course_type"), f.get("mode")
            if not name or (not email and not phone) or (email and "@" not in email):
                flash_(tr(g.lang, "Name, a phone or email, course type and mode are required."), "err")
            elif (email and q("SELECT 1 FROM users WHERE email=? AND id!=?", (email, sid), one=True)) or (phone and q("SELECT 1 FROM users WHERE phone=? AND id!=?", (phone, sid), one=True)):
                flash_(tr(g.lang, "This email or phone is already used."), "err")
            else:
                ex("UPDATE users SET name=?, phone=?, email=? WHERE id=?", (name, phone, email or None, sid))
                st = f.get("status") if f.get("status") in C.STATUS_KEYS else "booking"
                # the note is an append-only log now (note_add); this save leaves the old single field alone
                # an empty course type or mode stays empty: a lead who came in through a free door has not chosen
                # either yet, and the office picks them here when he is ready
                ex("UPDATE students SET status=?, course_type=?, mode=? WHERE user_id=?",
                   (st, ct if ct in C.CT_KEYS else "", mode if mode in C.MODES else "", sid))
                commit()
                flash_(tr(g.lang, "Saved."))
        return redirect(url_for("admin_student", sid=sid))

    # the long lists show a page at a time
    PAGE_SIZE = 25          # rows per page: long enough to scan, short enough to scroll

    def paginate(rows, args, per=None):
        """One page of a long list. The counts a page shows are taken from the whole list before it is sliced, so a
        filter or a counter never describes only the rows that happen to be on screen."""
        per = max(5, min(100, to_int(args.get("per"), 0) or per or PAGE_SIZE))
        total = len(rows)
        pages = max(1, (total + per - 1) // per)
        page = min(pages, max(1, to_int(args.get("page"), 1)))
        start = (page - 1) * per
        return {"rows": rows[start:start + per], "total": total, "page": page, "pages": pages, "per": per,
                "first": (start + 1) if total else 0, "last": min(start + per, total)}

    # payments
    @app.route("/admin/payments")
    @need("admin", "accountant", "ops")
    def admin_payments():
        st, mt = request.args.get("status", ""), request.args.get("method", "")
        year, years = chosen_year()
        sql = """SELECT p.*, u.name, l.number lnum FROM payments p JOIN users u ON u.id=p.student_id
                 LEFT JOIN enrollments e ON e.id=p.enrollment_id LEFT JOIN levels l ON l.id=e.level_id WHERE 1=1"""
        args = []
        if year:
            sql += " AND p.year_id=?"
            args.append(year["id"])
        if st:
            sql += " AND p.status=?"
            args.append(st)
        if mt:
            sql += " AND p.method=?"
            args.append(mt)
        opts = q("""SELECT e.id eid, u.name, l.number lnum, l.price FROM enrollments e JOIN users u ON u.id=e.student_id JOIN levels l ON l.id=e.level_id
                    WHERE e.status IN ('pending_payment','waitlist','active') ORDER BY u.name""")
        total = q("SELECT COUNT(*) c FROM (" + sql + ")", args, one=True)["c"]
        per = max(5, min(100, to_int(request.args.get("per"), 0) or PAGE_SIZE))
        pages = max(1, (total + per - 1) // per)
        page = min(pages, max(1, to_int(request.args.get("page"), 1)))
        rows = q(sql + " ORDER BY p.paid_at DESC, p.id DESC LIMIT ? OFFSET ?",
                 args + [per, (page - 1) * per])
        pg = {"rows": rows, "total": total, "page": page, "pages": pages, "per": per,
              "first": ((page - 1) * per + 1) if total else 0, "last": min(page * per, total)}
        keep = {k: v for k, v in (("status", st), ("method", mt), ("year", str(year["id"]) if year else "")) if v}
        return render_template("admin/payments.html", rows=rows, pg=pg, keep=keep,
                               f=dict(status=st, method=mt), opts=opts, year=year, years=years)

    @app.route("/switch/<dept>")
    @need("owner", "admin", "management")
    def switch_dept(dept):
        """The owner flips between the departments' own menus and screens. Organisation, not permissions: the owner
        keeps every screen, the menu just changes to the department he is standing in."""
        session["dept"] = "" if dept in ("all", "") else dept
        return redirect(url_for({"supervisor": "supervisor_home", "accountant": "finance_home",
                                 "admin": "admin_home", "hr": "hr_home", "ops": "ops_home", "sales": "sales_home"}.get(dept, "admin_home")))

    @app.route("/admin/enrollments/<int:eid>/plan", methods=["POST"])
    @need("admin")
    def admin_enrollment_plan(eid):
        e = q("SELECT * FROM enrollments WHERE id=?", (eid,), one=True)
        if not e:
            abort(404)
        f = request.form
        try:
            S.set_enrollment_plan(get_db(), eid, to_int(f.get("levels"), 1), to_int(f.get("price")), to_int(f.get("discount"), 0),
                                  to_int(f.get("parts"), 1), f.get("first_due") or None,
                                  reason=clean(f.get("discount_reason"), 200), user=dict(g.user))
            audit(g.user["id"], "enrollment_plan", "%s levels=%s price=%s parts=%s" % (eid, f.get("levels"), f.get("price"), f.get("parts")))
            commit()
            flash_(tr(g.lang, "The plan is saved."))
        except (ValueError, TypeError) as ex_:
            get_db().rollback()
            flash_(tr(g.lang, str(ex_)), "err")
        return redirect(url_for("admin_student", sid=e["student_id"]))

    @app.route("/admin/enrollments/<int:eid>/approve-discount", methods=["POST"])
    @need("owner", "management")
    def admin_approve_discount(eid):
        e = q("SELECT * FROM enrollments WHERE id=?", (eid,), one=True)
        if not e:
            abort(404)
        try:
            S.approve_discount(get_db(), eid, g.user["id"])
            commit()
            flash_(tr(g.lang, "The discount is approved."))
        except ValueError as ex_:
            get_db().rollback()
            flash_(tr(g.lang, str(ex_)), "err")
        return redirect(url_for("admin_student", sid=e["student_id"]))

    @app.route("/admin/payments/new", methods=["POST"])
    @need("admin")
    def admin_payment_new():
        f = request.form
        if not claim_once(f.get("_once")):
            flash_(tr(g.lang, "This payment was already recorded."), "err")
            return redirect(url_for("admin_payments"))
        e = q("SELECT * FROM enrollments WHERE id=?", (to_int(f.get("eid")),), one=True)
        try:
            if not e:
                raise ValueError("Choose a student enrollment.")
            S.add_payment(get_db(), e["student_id"], e["id"], to_int(f.get("amount")), f.get("method", ""), "approved",
                          clean(f.get("reference"), 80), "", g.user["id"], f.get("paid_at") or None, clean(f.get("note"), 200),
                          receipt_no=clean(f.get("receipt_no"), 40), channel="desk")
            audit(g.user["id"], "payment_recorded", str(e["id"]))
            commit()
            flash_(tr(g.lang, "Payment recorded."))
        except ValueError as ex_:
            get_db().rollback()
            flash_(tr(g.lang, str(ex_)), "err")
        # a payment recorded from the student's own page comes back to that page, so he sees the row settled with its
        # receipt number; from the desk page it goes back to the desk list
        back = clean(f.get("next"), 200)
        if not back.startswith("/") or back.startswith("//"):
            back = url_for("admin_payments")
        return redirect(back)

    @app.route("/admin/refunds")
    @need("admin", "management", "ops", "accountant")
    def admin_refunds():
        """The refunds stand on their own page. A refund is a record of money handed back or kept as credit, and it
        is never erased: a cash refund comes off what the student has paid, so his remaining moves by it."""
        db = get_db()
        sid = to_int(request.args.get("sid"))
        kind = request.args.get("kind", "")
        st = request.args.get("status", "")
        sql = """SELECT r.*, u.name uname, u.phone uphone, au.name byname FROM refunds r
                 LEFT JOIN users u ON u.id=r.student_id LEFT JOIN users au ON au.id=r.by_user WHERE 1=1"""
        args = []
        if sid:
            sql += " AND r.student_id=?"
            args.append(sid)
        if kind in ("cash", "credit"):
            sql += " AND r.kind=?"
            args.append(kind)
        if st in ("pending", "confirmed", "rejected"):
            sql += " AND COALESCE(r.status,'pending')=?"
            args.append(st)
        rows = q(sql + " ORDER BY r.date DESC, r.id DESC", tuple(args))
        chosen = q("SELECT id, name, phone FROM users WHERE id=?", (sid,), one=True) if sid else None
        return render_template("admin/refunds.html", rows=rows, total=sum(r["amount"] for r in rows),
                               students=q("""SELECT u.id, u.name, u.phone FROM users u JOIN students s ON s.user_id=u.id
                                             WHERE u.role='student' ORDER BY u.name"""),
                               sid=sid, kind=kind, status=st, chosen=chosen,
                               credit=S.credit_balance(db, sid) if sid else None,
                               today=S.today().isoformat())

    @app.route("/admin/refunds/new", methods=["POST"])
    @need("admin", "management", "ops", "accountant")
    def admin_refund_new():
        f = request.form
        _sid = to_int(f.get("sid"))
        if not claim_once(f.get("_once")):
            flash_(tr(g.lang, "This refund was already recorded."), "err")
            return redirect(url_for("admin_refunds", sid=_sid) if _sid else url_for("admin_refunds"))
        sid = to_int(f.get("sid"))
        # a refund belongs to the student, not to a form on one page: his latest enrollment is the one it hangs on
        eid = to_int(f.get("eid")) or None
        if not eid and sid:
            row = q("SELECT id FROM enrollments WHERE student_id=? ORDER BY id DESC LIMIT 1", (sid,), one=True)
            eid = row["id"] if row else None
        try:
            if not sid:
                raise ValueError("Choose the student.")
            S.refund(get_db(), sid, eid, to_int(f.get("amount")), f.get("kind", "cash"),
                     f.get("method") if f.get("method") in ("cash", "bank", "wallet") else "cash",
                     clean(f.get("reason"), 200), g.user["id"], f.get("date") or None)
            commit()
            flash_(tr(g.lang, "The refund is recorded."))
        except ValueError as e:
            get_db().rollback()
            flash_(tr(g.lang, str(e)), "err")
        return redirect(url_for("admin_refunds", sid=sid) if sid else url_for("admin_refunds"))

    @app.route("/admin/refunds/<int:rid>/<act>", methods=["POST"])
    @need("owner", "accountant")
    def admin_refund_review(rid, act):
        """The accountant or the owner confirms a refund or rejects it. Until one of them does, it moves no figure."""
        if act not in ("confirm", "reject"):
            abort(404)
        try:
            S.review_refund(get_db(), rid, act == "confirm", g.user["id"])
            commit()
            flash_(tr(g.lang, "The refund is confirmed." if act == "confirm" else "The refund is rejected."))
        except ValueError as e:
            get_db().rollback()
            flash_(tr(g.lang, str(e)), "err")
        return redirect(request.form.get("next") or url_for("admin_refunds"))

    @app.route("/admin/payments/<int:pid>/<act>", methods=["POST"])
    @need("owner", "accountant")
    def admin_payment_review(pid, act):
        if act not in ("approve", "reject"):
            abort(404)
        try:
            S.review_payment(get_db(), pid, act == "approve", g.user["id"])
            commit()
            flash_(tr(g.lang, "Done."))
        except ValueError as e:
            get_db().rollback()
            flash_(tr(g.lang, str(e)), "err")
        return back("admin_payments")

    @app.route("/admin/export/<what>.csv")
    @need("admin", "management")
    def export_csv(what):
        # a full spreadsheet is the cheapest page to hammer and the most valuable one to scrape
        if not throttle("export:%s" % g.user["id"], 30, 3600):
            return render_template("error.html", code=429,
                                   msg="You have exported a lot in the last hour. Try again later."), 429
        out = io.StringIO()
        w = csv.writer(out)
        if what == "payments":
            w.writerow(["id", "student", "level", "amount", "method", "status", "date", "receipt_no", "reference"])
            for r in q("""SELECT p.*, u.name, l.number lnum FROM payments p JOIN users u ON u.id=p.student_id
                          LEFT JOIN enrollments e ON e.id=p.enrollment_id LEFT JOIN levels l ON l.id=e.level_id ORDER BY p.paid_at"""):
                w.writerow([r["id"], r["name"], r["lnum"], r["amount"], r["method"], r["status"], r["paid_at"],
                            r["receipt_no"] or "", r["reference"]])
        elif what == "students" and g.user["role"] in ("admin", "owner", "management"):
            w.writerow(["id", "name", "phone", "email", "level", "status"])
            for r in student_rows():
                st_ar = {k: ar for k, _en, ar in C.STATUSES}
                w.writerow([r["id"], r["name"], r["phone"], r["email"], r["lnum"], st_ar.get(r["sstatus"], r["sstatus"])])
        else:
            abort(404)
        return Response("\ufeff" + out.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": "attachment; filename=%s.csv" % what})

    # private sessions
    @app.route("/admin/private")
    @need("admin", "ops", "supervisor", "teacher")
    def admin_private():
        """One list of every make-up lecture, from the two records the platform keeps. A paid compensatory lecture is
        what the academy sells on its own; a group make-up is a student re-taking a lecture he missed, and that record
        is the only one that carries the group and the lecture it came from. Neither record has the other's fields, so
        a row says "not recorded" where its own source has nothing to show rather than inventing a value."""
        rows = []
        # an instructor reads his own items; the office seats read the whole list
        mine = g.user["role"] == "teacher"
        for p_ in q("""SELECT p.*, s.name sname, s.phone sphone, t.name tname FROM private_sessions p
                       JOIN users s ON s.id=p.student_id JOIN users t ON t.id=p.teacher_id"""
                    + (" WHERE p.teacher_id=?" if mine else ""), ((g.user["id"],) if mine else ())):
            d = dict(p_)
            d.update(src="paid", gname=None, gid=None, orig=None,
                     place=(p_["location"] or "") if p_["mode"] == "offline" else tr(g.lang, "Online"))
            rows.append(d)
        for m in q("""SELECT m.*, u.name sname, g.name gname, g.id gid, t.name tname, s.date sdate, s.number snum
                      FROM makeups m JOIN users u ON u.id=m.student_id JOIN groups g ON g.id=m.group_id
                      LEFT JOIN users t ON t.id=g.teacher_id LEFT JOIN sessions s ON s.id=m.session_id"""
                    + (" WHERE g.teacher_id=?" if mine else ""), ((g.user["id"],) if mine else ())):
            rows.append(dict(id=m["id"], sname=m["sname"], sphone="", tname=m["tname"], mode="", location="",
                             date=m["date"], start_time=m["start_time"] or "", end_time=m["end_time"] or "",
                             price=0, paid=0, note=m["note"] or "", status=m["status"], src="group",
                             gname=m["gname"], gid=m["gid"], place="",
                             orig=(("#%s · %s" % (m["snum"], m["sdate"])) if m["snum"] else None)))
        rows.sort(key=lambda r: ((r["date"] or ""), (r["start_time"] or "")), reverse=True)
        return render_template("admin/private.html", rows=rows,
                               students=q("SELECT u.id,u.name FROM users u JOIN students s ON s.user_id=u.id WHERE u.active=1 ORDER BY u.name"),
                               teachers=q("SELECT id,name FROM users WHERE role='teacher' AND active=1 ORDER BY name"), tab=request.args.get("tab", "list"))

    @app.route("/admin/private/new", methods=["POST"])
    @need("admin", "supervisor", "ops")
    def admin_private_new():
        f = request.form
        try:
            if f.get("start_time", "") >= f.get("end_time", "") or not f.get("date"):
                raise ValueError("Enter a date and a valid time range.")
            t = to_int(f.get("teacher_id"))
            clash = q("""SELECT 1 FROM private_sessions WHERE teacher_id=? AND date=? AND status='scheduled' AND start_time<? AND end_time>?""",
                      (t, f["date"], f["end_time"], f["start_time"]), one=True)
            dow = S.parse_date(f["date"]).weekday()
            clash2 = q("""SELECT 1 FROM sessions s JOIN groups g ON g.id=s.group_id WHERE g.teacher_id=? AND s.date=? AND s.status!='cancelled'
                          AND s.start_time<? AND s.end_time>?""", (t, f["date"], f["end_time"], f["start_time"]), one=True)
            if clash or clash2:
                raise ValueError("The teacher already has a session at that time.")
            # one lecture, one row per student picked, so the count on the list is the number of
            # students who actually have it
            picked = []
            for raw in f.getlist("student_ids"):
                v = to_int(raw)
                if v and v not in picked:
                    picked.append(v)
            one = to_int(f.get("student_id"))
            if one and one not in picked:
                picked.append(one)
            if not picked:
                raise ValueError("Choose a student.")
            mode = "online" if f.get("mode") == "online" else "offline"
            loc = clean(f.get("location"), 120) if mode == "offline" else ""
            # the supervisor schedules the lecture; the money on it stays with the seats that carry money
            price, paid = max(0, to_int(f.get("price"))), 1 if f.get("paid") else 0
            if g.user["role"] == "supervisor":
                price, paid = 0, 0
            note = clean(f.get("note"), 300)
            for st in picked:
                ex("INSERT INTO private_sessions(student_id,teacher_id,mode,location,date,start_time,end_time,price,paid,note) VALUES(?,?,?,?,?,?,?,?,?,?)",
                   (st, t, mode, loc, f["date"], f["start_time"], f["end_time"], price, paid, note))
            # a compensatory lecture carries a price and a paid flag, so it belongs in the movement log like any
            # other money action, with who recorded it and for whom
            audit(g.user["id"], "private_lecture_added",
                  "%s %s..%s teacher %s students %s price %s paid %s" %
                  (f["date"], f["start_time"], f["end_time"], t, ",".join(str(x) for x in picked), price, paid))
            commit()
            # the instructor gets the lecture once with everyone on it, and each student gets his own
            db_ = get_db()
            names = []
            for st in picked:
                row = q("SELECT name FROM users WHERE id=?", (st,), one=True)
                names.append(row["name"] if row else "")
            trow = q("SELECT name FROM users WHERE id=?", (t,), one=True)
            where = loc or tr(g.lang, "Offline") if mode == "offline" else tr(g.lang, "Online")
            S.send_message(db_, t, "compensatory",
                           "Compensatory lecture with %s on %s, %s–%s (%s). It counts in your lectures.",
                           args=(("، " if g.lang == "ar" else ", ").join(n for n in names if n), f["date"],
                                 f["start_time"], f["end_time"], where),
                           link="/teacher/schedule")
            for st in picked:
                S.send_message(db_, st, "compensatory",
                               "Your compensatory lecture is set: %s, %s–%s (%s) with %s.",
                               args=(f["date"], f["start_time"], f["end_time"], where, trow["name"] if trow else ""),
                               link="/student/schedule")
            commit()
            flash_(tr(g.lang, "Compensatory lecture added."))
        except ValueError as e:
            get_db().rollback()
            flash_(tr(g.lang, str(e)), "err")
        return redirect(url_for("admin_private"))

    @app.route("/admin/private/<int:pid>/<act>", methods=["POST"])
    @need("admin", "supervisor", "ops")
    def admin_private_act(pid, act):
        if act == "paid":
            ex("UPDATE private_sessions SET paid=1 WHERE id=?", (pid,))
            audit(g.user["id"], "private_lecture_paid", "private lecture %s" % pid)
        elif act == "cancel":
            ex("UPDATE private_sessions SET status='cancelled' WHERE id=?", (pid,))
            audit(g.user["id"], "private_lecture_cancelled", "private lecture %s" % pid)
        else:
            abort(404)
        commit()
        return redirect(url_for("admin_private"))

    # follow-ups
    @app.route("/admin/redirects", methods=["GET", "POST"])
    @need("admin")
    def admin_redirects():
        """The map from the old site's addresses to the pages that own them now, plus the catch-all the owner
        chooses. Built before the move, corrected after it, and never guessed."""
        from . import redirects as R
        db = get_db()
        bad = []
        if request.method == "POST":
            act = request.form.get("act", "")
            if act == "add":
                try:
                    R.add(db, request.form.get("from_path", ""), request.form.get("to_path", "/"),
                          clean(request.form.get("note"), 200))
                    flash("Saved.", "ok")
                except ValueError as ex_:
                    flash(str(ex_), "err")
            elif act == "import":
                added, bad = R.add_many(db, request.form.get("lines", ""))
                flash("%d saved." % added, "ok")
            elif act == "delete":
                ex("DELETE FROM redirects WHERE from_path=?", (R.normalise(request.form.get("from_path", "")),), db=db)
            elif act == "fallback":
                set_setting("old_site_fallback", clean(request.form.get("fallback"), 300))
            audit(g.user["id"], "redirects", act, db=db)
            if not bad:
                return redirect(url_for("admin_redirects"))
        return render_template("admin/redirects.html", rows=R.rows(db), bad=bad,
                               fallback=get_setting("old_site_fallback", ""))

    @app.route("/admin/followups")
    @need("admin", "ops")
    def admin_followups():
        st = request.args.get("status", "open")
        kind = request.args.get("kind", "")
        who = request.args.get("who", "all")
        grp = to_int(request.args.get("group"))
        term = clean(request.args.get("q"), 60)
        today = S.today().isoformat()
        sql = ("SELECT f.*, u.name, u.phone, c.name cname FROM followups f JOIN users u ON u.id=f.student_id "
               "LEFT JOIN users c ON c.id=f.created_by WHERE 1=1")
        args = []
        if st == "open":
            sql += " AND f.status!='resolved'"
        elif st in ("contacted", "resolved"):
            sql += " AND f.status=?"
            args.append(st)
        elif st == "due":
            # late on its own: still open, and the day it was meant to be done has come and gone
            sql += " AND f.status!='resolved' AND COALESCE(f.next_action_at,'')<>'' AND substr(f.next_action_at,1,10)<=?"
            args.append(today)
        # the period the follow-up was opened in, read the way the visits page reads a period
        rng = request.args.get("range", "")
        fa = clean(request.args.get("from"), 10)
        fb = clean(request.args.get("to"), 10)
        if rng == "today":
            fa = fb = today
        elif rng == "month":
            fa, fb = today[:8] + "01", today
        elif rng == "year":
            fa, fb = today[:4] + "-01-01", today
        elif rng == "all":
            fa = fb = ""
        elif not rng and not fa and not fb:
            # the daily calls live on the call sheet; this page is the record of every follow-up, so it opens on
            # every date instead of the empty day in front of him
            rng = "all"
            fa = fb = ""
        if fa and fb and fb < fa:
            fa, fb = fb, fa
        if fa:
            sql += " AND substr(f.created_at,1,10)>=?"
            args.append(fa)
        if fb:
            sql += " AND substr(f.created_at,1,10)<=?"
            args.append(fb)
        # one instructor's students: what he owes a call on, counted by reason
        tid_ = to_int(request.args.get("teacher"))
        if tid_:
            sql += """ AND f.student_id IN (SELECT e.student_id FROM enrollments e JOIN groups g ON g.id=e.group_id
                                            WHERE g.teacher_id=? AND e.status='active')"""
            args.append(tid_)
        if kind:
            sql += " AND f.kind=?"
            args.append(kind)
        if who == "mine":
            sql += " AND f.assigned_to=?"
            args.append(g.user["id"])
        elif who == "none":
            sql += " AND f.assigned_to IS NULL"
        if term:
            digits = "".join(ch for ch in term if ch.isdigit())
            if digits:
                sql += " AND (u.phone LIKE ? OR u.name LIKE ?)"
                args += ["%" + digits + "%", "%" + term + "%"]
            else:
                sql += " AND u.name LIKE ?"
                args.append("%" + term + "%")
        if grp:
            sql += " AND f.student_id IN (SELECT student_id FROM enrollments WHERE group_id=? AND status='active')"
            args.append(grp)
        staff = q("""SELECT id, name, role FROM users WHERE role IN ('owner','admin','ops','supervisor','teacher') AND active=1
                     ORDER BY name""")
        names = {x["id"]: x["name"] for x in staff}
        # the list runs to 153 rows and every row carries its log and a WhatsApp link, so the database hands over
        # one page and the count of the whole list, instead of every row being built in Python and then sliced
        per = max(5, min(100, to_int(request.args.get("per"), 0) or PAGE_SIZE))
        # one card per student while no reason is picked: the office wants "what is wrong with this boy", not a
        # wall of rows. Pick a reason and the card is one per reason, so a filter still answers its own question.
        grouped = not kind
        count_sql = sql.replace("SELECT f.*, u.name, u.phone, c.name cname",
                                "SELECT COUNT(DISTINCT f.student_id) c" if grouped else "SELECT COUNT(*) c")
        total = q(count_sql, args, one=True)["c"]
        pages = max(1, (total + per - 1) // per)
        page = min(pages, max(1, to_int(request.args.get("page"), 1)))
        start = (page - 1) * per
        order = (" ORDER BY f.status='resolved', "
                 "(COALESCE(f.next_action_at,'')!='' AND substr(f.next_action_at,1,10)<=?), f.created_at DESC")
        rows = []
        if grouped:
            ids = [r["student_id"] for r in q(
                sql.replace("SELECT f.*, u.name, u.phone, c.name cname",
                            "SELECT f.student_id, MAX(CASE WHEN f.status!='resolved' THEN 1 ELSE 0 END) open_,"
                            " MAX(f.created_at) last_")
                + " GROUP BY f.student_id ORDER BY open_ DESC, last_ DESC LIMIT ? OFFSET ?", args + [per, start])]
            if ids:
                marks = ",".join("?" * len(ids))
                rows = q(sql + " AND f.student_id IN (%s)" % marks + order, args + ids + [today])
        else:
            rows = q(sql + order + " LIMIT ? OFFSET ?", args + [today, per, start])
        built = []
        for r in rows:
            d = dict(r)
            d["note"] = follow_note(d.get("note"), g.lang)
            d["due"] = bool((d.get("next_action_at") or "")[:10] and d["next_action_at"][:10] <= today and d["status"] != "resolved")
            d["assignee"] = names.get(d.get("assigned_to") or 0, "")
            tmpl = {"absence": "Hi %s, we missed you in your last sessions. Is everything okay?",
                    "late": "Hi %s, we noticed you came late. Is there anything we can help with?",
                    "unpaid": "Hi %s, your level payment is still pending. Can we help?",
                    "renewal": "Hi %s, congratulations on finishing your level! Ready for the next one?"}.get(r["kind"], "Hi %s,")
            d["wa"] = S.wa_link(r["phone"], tr(g.lang, tmpl) % r["name"].split()[0])
            built.append(d)
        matches = []
        if term:
            digits = "".join(ch for ch in term if ch.isdigit())
            if digits:
                matches = q("SELECT id, name, phone FROM users WHERE role='student' AND (phone LIKE ? OR name LIKE ?) ORDER BY name LIMIT 8",
                            ("%" + digits + "%", "%" + term + "%"))
            else:
                matches = q("SELECT id, name, phone FROM users WHERE role='student' AND name LIKE ? ORDER BY name LIMIT 8",
                            ("%" + term + "%",))
        # the log is read for the rows on this page only
        pg = {"rows": built, "total": total, "page": page, "pages": pages, "per": per,
              "first": (start + 1) if total else 0, "last": min(start + per, total)}
        for d in pg["rows"]:
            d["log"] = q("""SELECT l.*, u.name uname FROM followup_log l LEFT JOIN users u ON u.id=l.user_id
                            WHERE followup_id=? ORDER BY l.id DESC""", (d["id"],))
        cards = []
        if grouped:
            by = {}
            for d in pg["rows"]:
                c_ = by.get(d["student_id"])
                if not c_:
                    c_ = by[d["student_id"]] = {"student_id": d["student_id"], "name": d["name"], "phone": d["phone"],
                                                "items": [], "kinds": [], "due": False, "wa": d["wa"]}
                c_["items"].append(d)
                if d["kind"] not in c_["kinds"]:
                    c_["kinds"].append(d["kind"])
                c_["due"] = c_["due"] or d["due"]
            cards = list(by.values())
        pg_keep = {k: v for k, v in (("status", st), ("kind", kind), ("who", who), ("q", term),
                                     ("group", str(grp) if grp else ""), ("from", fa), ("to", fb),
                                     ("teacher", str(tid_) if tid_ else "")) if v}
        return render_template("admin/followups.html", rows=pg["rows"], cards=cards, grouped=grouped, pg=pg, pg_keep=pg_keep, matches=matches, staff=staff,
                               kinds=list(_today.FOLLOWUP_KINDS.items()), kind_label=_today.kind_label,
                               groups=q("SELECT id, name FROM groups WHERE status IN ('forming','active') ORDER BY name"),
                               teachers=q("""SELECT id, name FROM users WHERE role='teacher' AND active=1 ORDER BY name"""),
                               f=dict(status=st, kind=kind, who=who, group=grp, q=term, a=fa, b=fb,
                                      teacher=str(tid_) if tid_ else "", rng=rng),
                               students=q("SELECT u.id,u.name FROM users u JOIN students s ON s.user_id=u.id ORDER BY u.name"))

    @app.route("/admin/followups/new", methods=["POST"])
    @need("admin", "ops")
    def admin_followup_new():
        sid = to_int(request.form.get("student_id"))
        if q("SELECT 1 FROM students WHERE user_id=?", (sid,), one=True):
            S.open_followup(get_db(), sid, "manual", clean(request.form.get("note"), 300), g.user["id"])
            commit()
        return redirect(url_for("admin_followups"))

    @app.route("/admin/followups/<int:fid>/assign", methods=["POST"])
    @need("admin", "ops")
    def admin_followup_assign(fid):
        if not q("SELECT 1 FROM followups WHERE id=?", (fid,), one=True):
            abort(404)
        to = to_int(request.form.get("assigned_to"))
        if to and not q("""SELECT 1 FROM users WHERE id=? AND active=1
                           AND role IN ('owner','admin','ops','supervisor','teacher')""", (to,), one=True):
            to = None
        ex("UPDATE followups SET assigned_to=? WHERE id=?", (to or None, fid))
        if to:
            row = q("SELECT u.name FROM followups f JOIN users u ON u.id=f.student_id WHERE f.id=?", (fid,), one=True)
            u = q("SELECT lang FROM users WHERE id=?", (to,), one=True)
            S.send_message(get_db(), to, "followup_assigned",
                           tr(u["lang"], "A follow-up was assigned to you: %s.") % (row["name"] if row else ""),
                           wa=False, link="/admin/followups")
        audit(g.user["id"], "followup_assign", "%d:%s" % (fid, to or 0))
        commit()
        return redirect(url_for("admin_followups", status=request.args.get("status", "open"),
                                kind=request.args.get("kind", ""), who=request.args.get("who", "all"),
                                group=request.args.get("group", ""), q=request.args.get("q", "")))

    @app.route("/admin/followups/bulk", methods=["POST"])
    @need("admin", "ops")
    def admin_followups_bulk():
        """The group actions. Nothing is sent outside the platform: a message lands in each student's bell."""
        db = get_db()
        grp = to_int(request.form.get("group"))
        act = request.form.get("act")
        back = dict(status=request.args.get("status", "open"), kind=request.args.get("kind", ""),
                    who=request.args.get("who", "all"), group=grp or "", q=request.args.get("q", ""))
        if not grp:
            flash_(tr(g.lang, "Pick a group first."))
            return redirect(url_for("admin_followups", **back))
        ids = [x["student_id"] for x in q("SELECT student_id FROM enrollments WHERE group_id=? AND status='active'", (grp,))]
        if act == "open":
            kind = request.form.get("kind") if request.form.get("kind") in ("absence", "unpaid", "renewal", "placement", "manual") else "manual"
            made = S.open_followups_for(db, ids, kind, clean(request.form.get("note"), 300), g.user["id"],
                                        to_int(request.form.get("assigned_to")) or None)
            commit()
            flash_(tr(g.lang, "Follow-ups opened: %d.") % made)
        elif act in ("log", "resolve"):
            if act == "resolve" and not clean(request.form.get("log_note"), 300):
                flash_(tr(g.lang, "Write a line about what happened before you close them."), "err")
                return redirect(url_for("admin_followups", **back))
            fids = [x["id"] for x in q("""SELECT f.id FROM followups f JOIN enrollments e ON e.student_id=f.student_id
                                          WHERE e.group_id=? AND e.status='active' AND f.status!='resolved'""", (grp,))]
            n = S.log_contact_for(db, fids, request.form.get("channel") if request.form.get("channel") in ("whatsapp", "call", "in_person") else "whatsapp",
                                  clean(request.form.get("log_note"), 300), g.user["id"],
                                  clean(request.form.get("next_action_at"), 10) or None, resolve=(act == "resolve"))
            commit()
            flash_(tr(g.lang, "Follow-ups updated: %d.") % n)
        elif act == "message":
            body = clean(request.form.get("body"), 500)
            if body:
                n = S.message_students_in_site(db, ids, body)
                commit()
                flash_(tr(g.lang, "Messages delivered inside the platform: %d.") % n)
            else:
                flash_(tr(g.lang, "Write the message first."))
        return redirect(url_for("admin_followups", **back))

    @app.route("/admin/followups/<int:fid>/log", methods=["POST"])
    @need("admin", "ops")
    def admin_followup_log(fid):
        f = request.form
        note = clean(f.get("note"), 300)
        if not q("SELECT 1 FROM followups WHERE id=?", (fid,), one=True):
            abort(404)
        if note:
            ex("INSERT INTO followup_log(followup_id,channel,note,user_id) VALUES(?,?,?,?)",
               (fid, f.get("channel") if f.get("channel") in ("whatsapp", "call", "in_person") else "whatsapp", note, g.user["id"]))
            ex("UPDATE followups SET status='contacted', last_contact_at=datetime('now'), next_action_at=? WHERE id=? AND status!='resolved'",
               (f.get("next_action_at") or None, fid))
        if f.get("resolve"):
            if not note:
                # a closed follow-up with nothing written is a hole in the record: it says a call happened and
                # cannot say what was said
                commit()
                flash_(tr(g.lang, "Write a line about what happened before you close it."), "err")
                return redirect(url_for("admin_followups", status=request.args.get("status", "open")))
            ex("UPDATE followups SET status='resolved', resolved_at=datetime('now') WHERE id=?", (fid,))
        commit()
        return redirect(url_for("admin_followups", status=request.args.get("status", "open")))

    # messages (in-site notifications to students)
    BULK_EXT = {"png", "jpg", "jpeg", "webp", "gif", "mp4", "mov", "webm"}
    BULK_MAX = 20 * 1024 * 1024          # 20 MB: a picture or a short video, nothing bigger

    @app.route("/admin/automation", methods=["GET", "POST"])
    @need("admin", "ops")
    def admin_automation():
        db = get_db()
        preview = None
        form = {"audience": "all", "student_id": "", "student_ids": [], "group_id": "", "group_ids": [], "channel": "platform",
                "body": "", "exclude": [], "attachment": "", "attachment_name": "", "attachment_mime": "",
                "attachment_size": 0}
        if request.method == "POST":
            a = request.form.get("action")
            if a == "run":
                r = S.run_checks(db)
                commit()
                # every count the run produced, so a click never leaves the question "did anything happen?" open
                done = [
                    "%s: %d" % (tr(g.lang, "reminders"), r.get("reminders", 0)),
                    "%s: %d" % (tr(g.lang, "absence follow-ups"), r.get("absences", 0)),
                    "%s: %d" % (tr(g.lang, "unpaid follow-ups"), r.get("unpaid", 0)),
                    "%s: %d" % (tr(g.lang, "due follow-up reminders"), r.get("followups_due", 0)),
                    "%s: %d" % (tr(g.lang, "exam links sent"), r.get("exams", 0)),
                    "%s: %d" % (tr(g.lang, "groups started"), r.get("activated", 0)),
                ]
                flash_(tr(g.lang, "Checks done:") + " " + " · ".join(done))
                return redirect(url_for("admin_automation"))
            if a in ("preview", "broadcast"):
                form["audience"] = request.form.get("audience", "all")
                if form["audience"] not in ("all", "pick", "group"):
                    form["audience"] = "all"
                form["student_ids"] = [to_int(x) for x in request.form.getlist("student_ids") if to_int(x)]
                form["group_ids"] = [to_int(x) for x in request.form.getlist("group_ids") if to_int(x)]
                form["group_id"] = form["group_ids"][0] if form["group_ids"] else ""
                form["channel"] = request.form.get("channel", "platform")
                if form["channel"] not in ("platform", "whatsapp", "both"):
                    form["channel"] = "platform"
                form["body"] = clean(request.form.get("body"), 500)
                form["exclude"] = [to_int(x) for x in request.form.getlist("exclude") if to_int(x)]
                up = request.files.get("file")
                if up and up.filename:
                    ext = up.filename.rsplit(".", 1)[-1].lower() if "." in up.filename else ""
                    data = up.read()
                    up.stream.seek(0)
                    if ext not in BULK_EXT:
                        flash_(tr(g.lang, "A picture or a video only: png, jpg, webp, gif, mp4, mov or webm."), "err")
                        return redirect(url_for("admin_automation"))
                    if len(data) > BULK_MAX:
                        flash_(tr(g.lang, "The file is bigger than 20 MB."), "err")
                        return redirect(url_for("admin_automation"))
                    if data:
                        # saved now, carried to the send by a hidden field, so the preview shows the real file
                        form["attachment"] = save_upload(up, BULK_EXT, "bulk", max_mb=15)
                        form["attachment_name"] = clean(up.filename, 120)
                        form["attachment_mime"] = up.mimetype or ""
                        form["attachment_size"] = len(data)
                else:
                    form["attachment"] = clean(request.form.get("attachment"), 80)
                    form["attachment_name"] = clean(request.form.get("attachment_name"), 120)
                    form["attachment_mime"] = clean(request.form.get("attachment_mime"), 60)
                    form["attachment_size"] = to_int(request.form.get("attachment_size"))
                people = broadcast_recipients(db, form)
                gone = set(form["exclude"])
                people = [u for u in people if u["id"] not in gone]
                ready = [u for u in people if S.wa_number(u["phone"])]
                missing = [u for u in people if not S.wa_number(u["phone"])]
                preview = {"people": people, "ready": ready, "missing": missing,
                           "wa_on": get_setting("whatsapp_enabled", "0", db=db) == "1",
                           "wa_ready": bool(get_setting("whatsapp_token", "", db=db) and get_setting("whatsapp_phone_id", "", db=db))}
                if a == "broadcast":
                    body = form["body"]
                    if not body and not form["attachment"]:
                        flash_(tr(g.lang, "Write a message, or attach a picture or a video."), "err")
                        return redirect(url_for("admin_automation"))
                    if not people:
                        flash_(tr(g.lang, "There is nobody in this audience."), "err")
                        return redirect(url_for("admin_automation"))
                    ch = form["channel"]
                    wa_ids = {u["id"] for u in ready} if ch in ("whatsapp", "both") else set()
                    sent_wa = sent_site = 0
                    statuses = {}
                    for u in people:
                        if ch == "whatsapp" and u["id"] not in wa_ids:
                            continue
                        m = S.send_message(db, u["id"], "broadcast", body or tr(u["lang"], "A new attachment from the academy."),
                                           link="/notifications", wa=u["id"] in wa_ids, inapp=(ch in ("platform", "both")))
                        if not m:
                            continue
                        if form["attachment"]:
                            ex("""UPDATE messages SET attachment=?, attachment_name=?, attachment_mime=?, attachment_size=?
                                  WHERE id=?""", (form["attachment"], form["attachment_name"], form["attachment_mime"],
                                                  form["attachment_size"], m))
                        if ch in ("platform", "both"):
                            sent_site += 1
                        if u["id"] in wa_ids:
                            st = q("SELECT wa_status FROM messages WHERE id=?", (m,), one=True, db=db)
                            st = (st["wa_status"] if st else "") or "none"
                            statuses[st] = statuses.get(st, 0) + 1
                            if st == "sent":
                                sent_wa += 1
                    audit(g.user["id"], "broadcast", "%s/%s: %d site, %d whatsapp, %d excluded, %d no number" % (
                        form["audience"], ch, sent_site, sent_wa, len(form["exclude"]), len(missing)))
                    commit()
                    msg = tr(g.lang, "Sent on the platform to %d and on WhatsApp to %d.") % (sent_site, sent_wa)
                    if form["exclude"]:
                        msg += " " + tr(g.lang, "Left out on purpose: %d.") % len(form["exclude"])
                    if ch in ("whatsapp", "both") and missing:
                        msg += " " + tr(g.lang, "%d had no usable WhatsApp number and got no WhatsApp message.") % len(missing)
                    if ch in ("whatsapp", "both") and not preview["wa_on"]:
                        msg += " " + tr(g.lang, "WhatsApp is switched off, so nothing left the site.")
                    elif statuses.get("no_gateway"):
                        msg += " " + tr(g.lang, "WhatsApp has no sender connected yet, so nothing left the site.")
                    elif statuses.get("failed"):
                        msg += " " + tr(g.lang, "%d WhatsApp messages failed.") % statuses["failed"]
                    flash_(msg, "err" if (ch != "platform" and not sent_wa and (missing or not preview["wa_on"] or statuses.get("no_gateway"))) else "")
                    return redirect(url_for("admin_automation"))
            if a != "preview":
                return redirect(url_for("admin_automation"))
        msgs = q("""SELECT m.*, u.name FROM messages m JOIN users u ON u.id=m.student_id
                    ORDER BY m.id DESC LIMIT 40""")
        # the cards count over the period he picks, not a fixed week
        p_start, p_end, p_mode = S.period_range(request.args, 7, S.today())
        span = (p_start.isoformat(), p_end.isoformat())
        stat = q("""SELECT COUNT(*) c, SUM(read_at IS NOT NULL) r, SUM(read_at IS NULL) u FROM messages
                    WHERE date(created_at) BETWEEN ? AND ?""", span, one=True)
        wa_stat = q("""SELECT SUM(wa_status='sent') sent, SUM(wa_status='failed') failed, SUM(wa_status='no_gateway') nogw,
                       SUM(wa_status='no_number') nonum FROM messages WHERE date(created_at) BETWEEN ? AND ?""", span, one=True)
        # what was recorded for WhatsApp at all, so a zero on the card never reads as "nothing happened"
        wa_try = q("""SELECT COUNT(*) c FROM messages WHERE date(created_at) BETWEEN ? AND ?
                      AND COALESCE(via,'') IN ('whatsapp','both')""", span, one=True)["c"]
        if p_mode == "today":
            period_word = tr(g.lang, "Today")
        elif p_mode == "month":
            period_word = tr(g.lang, "This month")
        elif p_mode == "year":
            period_word = tr(g.lang, "This year")
        else:
            period_word = ""
        return render_template("admin/automation.html", msgs=msgs, stat=stat, wa_stat=wa_stat, preview=preview, form=form,
                               wa_try=wa_try, p_start=p_start, p_end=p_end, period_word=period_word,
                               per=(request.args.get("per") or ""), frm=(request.args.get("frm") or ""),
                               to=(request.args.get("to") or ""),
                               wa_on=get_setting("whatsapp_enabled", "0", db=db) == "1",
                               wa_ready=bool(get_setting("whatsapp_token", "", db=db) and get_setting("whatsapp_phone_id", "", db=db)),
                               groups=q("SELECT id,name FROM groups WHERE status IN ('forming','active') ORDER BY name"),
                               students=q("SELECT id,name,phone FROM users WHERE role='student' AND active=1 ORDER BY name"))

    @app.route("/files/bulk/<path:name>")
    @need("admin")
    def bulk_file(name):
        """The file picked in the bulk form, shown before it is sent. Only files this form saved."""
        if not name.startswith("bulk-"):
            abort(404)
        return send_from_directory(app.config["UPLOAD_DIR"], name)

    @app.route("/files/message/<int:mid>")
    @need()
    def message_file(mid):
        """The picture or the video on a notification: the student who got it, or the staff who sent it."""
        m = q("SELECT * FROM messages WHERE id=?", (mid,), one=True)
        if not m or not m["attachment"]:
            abort(404)
        staff = ("owner", "admin", "ops", "supervisor", "teacher", "management", "accountant")
        if g.user["id"] != m["student_id"] and g.user["role"] not in staff:
            abort(403)
        return send_from_directory(app.config["UPLOAD_DIR"], m["attachment"],
                                   download_name=m["attachment_name"] or m["attachment"])

    def broadcast_recipients(db, form):
        """The people a bulk message goes to: everyone active, one student, or the members of one group."""
        if form["audience"] == "pick":
            ids = [to_int(x) for x in (form.get("student_ids") or []) if to_int(x)]
            if not ids:
                return []
            marks = ",".join("?" * len(ids))
            return q("SELECT * FROM users WHERE role='student' AND active=1 AND id IN (%s) ORDER BY name" % marks,
                     tuple(ids), db=db)
        if form["audience"] == "student":
            sid = to_int(form.get("student_id"), 0)
            return q("SELECT * FROM users WHERE id=? AND role='student'", (sid,), db=db)
        if form["audience"] == "group":
            # one group or several: the same person in two of them gets the message once
            gids = [to_int(x) for x in (form.get("group_ids") or [form.get("group_id")]) if to_int(x)]
            seen, out = set(), []
            for gid in gids:
                for u in S.members(db, gid):
                    if u["id"] not in seen:
                        seen.add(u["id"])
                        out.append(u)
            return out
        return q("""SELECT DISTINCT u.* FROM enrollments e JOIN users u ON u.id=e.student_id
                    WHERE e.status='active' AND u.active=1 ORDER BY u.name""", db=db)

    def placement_paid(uid, db=None):
        """A paid placement test is one approved fee payment with no enrollment behind it."""
        db = db or get_db()
        return q("""SELECT 1 FROM payments WHERE student_id=? AND enrollment_id IS NULL AND status='approved'
                    AND channel='placement'""", (uid,), one=True, db=db)

    # placement management
    PQ_SECTIONS = (("grammar", "Grammar", "القواعد"), ("vocab", "Vocabulary", "المفردات"),
                   ("reading", "Reading", "القراءة"), ("listening", "Listening", "الاستماع"))

    def save_question_files(qid, docs=(), audios=()):
        """Every file belongs to the one question it was uploaded under. Several of each are allowed, and they are
        never shared with another question."""
        saved = 0
        for kind, files, allowed in (("doc", docs, PQ_DOC_EXT), ("audio", audios, EXAM_AUDIO_EXT)):
            for f in files:
                if not f or not f.filename:
                    continue
                stored = save_upload(f, allowed, "pq", max_mb=10)
                if not stored:
                    continue
                ex("""INSERT INTO placement_question_files(question_id,kind,filename,stored,mime)
                      VALUES(?,?,?,?,?)""", (qid, kind, clean(f.filename, 160), stored, f.mimetype or ""))
                saved += 1
        return saved

    @app.route("/admin/placement/questions", methods=["GET", "POST"])
    @need("owner")
    def admin_placement_questions():
        """The placement question bank: one test for everybody, so there is no level to pick. Questions go in one
        by one with their answers, their own document and their own audio, or out of a file with a review page before
        anything saves. Each question keeps its own files: nothing is shared between questions."""
        if request.method == "POST":
            f = request.form
            act = f.get("action") or "new"
            if act == "files":
                qid = to_int(f.get("qid"))
                if not qid or not q("SELECT 1 FROM placement_questions WHERE id=?", (qid,), one=True):
                    abort(404)
                try:
                    n = save_question_files(qid, request.files.getlist("docs"), request.files.getlist("audios"))
                except ValueError as e:
                    flash_(tr(g.lang, str(e)), "err")
                    return redirect(url_for("admin_placement_questions"))
                commit()
                flash_(tr(g.lang, "The files are on this question.") if n else tr(g.lang, "Pick a file first."),
                       "ok" if n else "err")
                return redirect(url_for("admin_placement_questions"))
            sec = f.get("section") if f.get("section") in [k for k, _en, _ar in PQ_SECTIONS] else "grammar"
            opts = [clean(f.get("o%d" % i), 120) for i in range(4)]
            has_doc = any(x and x.filename for x in request.files.getlist("docs"))
            if (not clean(f.get("text"), 300) and not has_doc) or any(not o for o in opts):
                flash_(tr(g.lang, "Type the question, or attach a PDF or Word file for it, and fill the 4 options."), "err")
                return redirect(url_for("admin_placement_questions"))
            pid = to_int(f.get("passage_id")) or None
            if sec in ("reading", "listening") and not pid:
                flash_(tr(g.lang, "Reading and listening questions sit under a passage: pick the passage."), "err")
                return redirect(url_for("admin_placement_questions"))
            try:
                qid = ex("""INSERT INTO placement_questions(section,step,text,options,answer,passage_id)
                            VALUES(?,?,?,?,?,?)""",
                         (sec, min(5, max(0, to_int(f.get("step"), 1))), clean(f.get("text"), 300),
                          json.dumps(opts), min(3, max(0, to_int(f.get("answer")))), pid))
                n = save_question_files(qid, request.files.getlist("docs"), request.files.getlist("audios"))
            except ValueError as e:
                get_db().rollback()
                flash_(tr(g.lang, str(e)), "err")
                return redirect(url_for("admin_placement_questions"))
            commit()
            flash_(tr(g.lang, "Question added.") if not n else
                   tr(g.lang, "Question added with its files."), "ok")
            return redirect(url_for("admin_placement_questions"))
        files = {}
        for r in q("SELECT * FROM placement_question_files ORDER BY id"):
            files.setdefault(r["question_id"], []).append(dict(r))
        sections = []
        for key, en, ar in PQ_SECTIONS:
            rows = [dict(x, opts=json.loads(x["options"] or "[]"), files=files.get(x["id"], []))
                    for x in q("SELECT * FROM placement_questions WHERE section=? ORDER BY step, id", (key,))]
            if rows:
                sections.append(dict(key=key, en=en, ar=ar, rows=rows))
        return render_template("admin/placement_q.html", sections=sections, section_names=PQ_SECTIONS,
                               passages=q("SELECT id, section, title, step FROM placement_passages ORDER BY section, step, id"),
                               imports=q("SELECT * FROM q_imports WHERE kind='placement' ORDER BY id DESC LIMIT 6"))

    @app.route("/files/pqfile/<int:fid>")
    @need()
    def file_placement_question(fid):
        """One file of one question: a document opens in the browser, an audio plays in the player."""
        x = q("SELECT * FROM placement_question_files WHERE id=?", (fid,), one=True)
        if not x:
            abort(404)
        return send_from_directory(app.config["UPLOAD_DIR"], x["stored"],
                                   as_attachment=(x["kind"] == "doc" and not (x["mime"] or "").startswith("application/pdf")),
                                   download_name=x["filename"])

    @app.route("/files/placeaudio/<int:qid>")
    @need()
    def file_placement_audio(qid):
        x = q("SELECT * FROM placement_questions WHERE id=?", (qid,), one=True)
        if not x or not x["audio"]:
            abort(404)
        return send_from_directory(app.config["UPLOAD_DIR"], x["audio"])

    @app.route("/admin/placement", methods=["GET", "POST"])
    @need("admin", "ops")
    def admin_placement():
        attempts = q("""SELECT a.*, u.name, u.phone, l.number lnum FROM placement_attempts a JOIN users u ON u.id=a.student_id
                        JOIN levels l ON l.number=a.suggested_level ORDER BY a.id DESC LIMIT 100""")
        from . import prices as PR
        # what the test fee has actually brought in, so the block answers "paid or free, and how much" without a search
        fsum = q("""SELECT COALESCE(SUM(amount),0) s, COUNT(*) n, COUNT(DISTINCT student_id) d,
                           COALESCE(SUM(CASE WHEN credit_package=1 THEN amount ELSE 0 END),0) c
                    FROM payments WHERE channel='placement' AND status='approved'""", one=True)
        return render_template("admin/placement.html", attempts=attempts,
                               fee=PR.current(get_db(), "placement") or 0,
                               fee_sum=fsum["s"], fee_n=fsum["n"], fee_students=fsum["d"], fee_credit=fsum["c"],
                               fee_last=(q("""SELECT MAX(paid_at) d FROM payments
                                              WHERE channel='placement' AND status='approved'""", one=True)["d"] or ""),
                               credit_default=get_setting("placement_credit_default", "0"),
                               students=q("SELECT id, name FROM users WHERE role='student' AND active=1 ORDER BY name"),
                               fees=q("""SELECT p.*, u.name sname FROM payments p JOIN users u ON u.id=p.student_id
                                          WHERE p.channel='placement' ORDER BY p.id DESC LIMIT 40"""))

    @app.route("/placement/fee", methods=["POST"])
    @need("admin", "management", "ops")
    def placement_fee():
        """The test fee, with the switch that says whether it comes off the package when the student registers."""
        f = request.form
        uid = to_int(f.get("uid"))
        amount = to_int(f.get("amount"))
        if not uid or amount <= 0:
            flash_(tr(g.lang, "Choose the student and the amount."), "err")
            return redirect(url_for("admin_placement"))
        credited = 1 if f.get("credit") == "1" else 0
        pid = S.add_payment(get_db(), uid, None, amount,
                            f.get("method") if f.get("method") in ("cash", "bank", "wallet") else "cash",
                            "approved", clean(f.get("reference"), 80), "", g.user["id"], f.get("paid_at") or None,
                            "placement fee", receipt_no=clean(f.get("receipt_no"), 40), channel="placement")
        q("UPDATE payments SET credit_package=? WHERE id=?", (credited, pid))
        audit(g.user["id"], "placement_fee", "%s %s credited=%s" % (uid, amount, credited))
        commit()
        flash_(tr(g.lang, "The test fee is recorded."))
        return redirect(url_for("admin_placement"))

    @app.route("/admin/placement/q/<int:qid>/toggle", methods=["POST"])
    @need("admin")
    def admin_placement_toggle(qid):
        ex("UPDATE placement_questions SET active=1-active WHERE id=?", (qid,))
        commit()
        return redirect(url_for("admin_placement_questions"))

    # levels settings, prices, level exams
    @app.route("/admin/levels", methods=["GET", "POST"])
    @need("owner")
    def admin_levels():
        """The levels settings: every stage and every level, kept in one place. A level's name, price, weeks, lectures
        and the number of lectures a week are edited here and nowhere else, so an edit is made once and every screen
        that shows the level reads it from the same row. A price change is written to the price book with today's date,
        so it applies from now on and every group or student already booked keeps the price they were booked at."""
        if request.method == "POST":
            f = request.form
            act = f.get("act") or "save"
            if act == "course_add":
                name = clean(f.get("course_name"), 60)
                if not name:
                    flash_(tr(g.lang, "Type the course name."), "err")
                elif q("SELECT 1 FROM courses WHERE name=?", (name,), one=True):
                    flash_(tr(g.lang, "This course is already there."), "err")
                else:
                    pos = (q("SELECT MAX(position) p FROM courses", one=True)["p"] or 0) + 1
                    ex("INSERT INTO courses(name,position) VALUES(?,?)", (name, pos))
                    commit()
                    audit(g.user["id"], "course_added", name)
                    flash_(tr(g.lang, "Course added. Add its levels inside it."))
                return redirect(url_for("admin_levels"))
            if act == "level_remove":
                lv_del = q("SELECT * FROM levels WHERE id=?", (to_int(f.get("lid")),), one=True)
                if not lv_del:
                    abort(404)
                used = (q("SELECT COUNT(*) c FROM groups WHERE level_id=?", (lv_del["id"],), one=True)["c"]
                        + q("SELECT COUNT(*) c FROM enrollments WHERE level_id=?", (lv_del["id"],), one=True)["c"])
                if used:
                    flash_(tr(g.lang, "This level has groups or students on it, so it cannot be removed. Hide it instead."), "err")
                else:
                    ex("DELETE FROM levels WHERE id=?", (lv_del["id"],))
                    audit(g.user["id"], "level_removed", "%s (#%d)" % (lv_del["name_en"], lv_del["number"]))
                    commit()
                    flash_(tr(g.lang, "Level removed."))
                return redirect(url_for("admin_levels"))
            if act == "stage_add":
                name = clean(f.get("name"), 40)
                if not name:
                    flash_(tr(g.lang, "Type the stage name."), "err")
                elif q("SELECT 1 FROM level_stages WHERE name=?", (name,), one=True):
                    flash_(tr(g.lang, "This stage is already there."), "err")
                else:
                    pos = (q("SELECT MAX(position) p FROM level_stages", one=True)["p"] or 0) + 1
                    ex("INSERT INTO level_stages(name,position) VALUES(?,?)", (name, pos))
                    commit()
                    audit(g.user["id"], "level_stage_added", name)
                    flash_(tr(g.lang, "Stage added."))
                return redirect(url_for("admin_levels"))
            if act == "stage":
                sid = to_int(f.get("sid"))
                st = q("SELECT * FROM level_stages WHERE id=?", (sid,), one=True) if sid else None
                if not st:
                    abort(404)
                name = clean(f.get("name"), 40)
                if name and name != st["name"]:
                    if q("SELECT 1 FROM level_stages WHERE name=? AND id!=?", (name, sid), one=True):
                        flash_(tr(g.lang, "This stage is already there."), "err")
                        return redirect(url_for("admin_levels"))
                    ex("UPDATE level_stages SET name=? WHERE id=?", (name, sid))
                    commit()
                    audit(g.user["id"], "level_stage_renamed", "%s -> %s" % (st["name"], name))
                pos = to_int(f.get("position"), -1)
                if pos >= 0 and pos != st["position"]:
                    ex("UPDATE level_stages SET position=? WHERE id=?", (pos, sid))
                    commit()
                flash_(tr(g.lang, "Saved."))
                return redirect(url_for("admin_levels"))
            lid = to_int(f.get("lid"))
            lv = q("SELECT * FROM levels WHERE id=?", (lid,), one=True) if lid else None
            if act in ("save", "toggle", "delete") and not lv:
                abort(404)
            if act == "toggle":
                ex("UPDATE levels SET active=1-active WHERE id=?", (lid,))
                commit()
                audit(g.user["id"], "level_hidden" if lv["active"] else "level_shown", lv["name_en"])
                flash_(tr(g.lang, "The level is hidden: it left the public page and the pickers, and the groups and "
                                  "students already on it keep working.") if lv["active"] else
                       tr(g.lang, "The level is showing again."))
                return redirect(url_for("admin_levels"))
            if act == "delete":
                used = q("""SELECT (SELECT COUNT(*) FROM groups WHERE level_id=?)
                                 + (SELECT COUNT(*) FROM enrollments WHERE level_id=?)
                                 + (SELECT COUNT(*) FROM students WHERE level_id=? OR interview_level_id=?)
                                 + (SELECT COUNT(*) FROM bookings WHERE level_id=?)
                                 + (SELECT COUNT(*) FROM exams WHERE level_id=?) n""",
                         (lid, lid, lid, lid, lid, lid), one=True)["n"]
                if used:
                    flash_(tr(g.lang, "This level has groups, students or an exam on it, so it cannot be deleted. "
                                      "Hide it instead: it leaves the public page and keeps everyone on it."), "err")
                    return redirect(url_for("admin_levels"))
                ex("DELETE FROM levels WHERE id=?", (lid,))
                commit()
                audit(g.user["id"], "level_deleted", lv["name_en"])
                flash_(tr(g.lang, "The level is deleted."))
                return redirect(url_for("admin_levels"))
            if act == "add":
                name_en = clean(f.get("name_en"), 60)
                sid = to_int(f.get("stage_id")) or None
                st = q("SELECT * FROM level_stages WHERE id=?", (sid,), one=True) if sid else None
                course = q("SELECT * FROM courses WHERE id=?", (to_int(f.get("course_id")),), one=True)
                if not name_en:
                    flash_(tr(g.lang, "Type the level name."), "err")
                    return redirect(url_for("admin_levels"))
                if not course:
                    flash_(tr(g.lang, "Pick the course the level belongs to."), "err")
                    return redirect(url_for("admin_levels"))
                num = (q("SELECT MAX(number) n FROM levels", one=True)["n"] or 0) + 1
                price = max(0, to_int(f.get("price"), 0))
                ex("""INSERT INTO levels(number,name_en,name_ar,cefr,price,weeks,lectures,per_week,stage_id,active,course_id)
                      VALUES(?,?,?,?,?,?,?,?,?,1,?)""",
                   (num, name_en, name_en, st["name"] if st else "", price,
                    min(52, max(1, to_int(f.get("weeks"), 5))), min(40, max(1, to_int(f.get("lectures"), 10))),
                    min(7, max(1, to_int(f.get("per_week"), 2))), st["id"] if st else None, course["id"]))
                PR.set_price(get_db(), "level:%d" % num, name_en, price, S.today().isoformat(), g.user["id"])
                commit()
                audit(g.user["id"], "level_added", "%s (#%d, %s)" % (name_en, num, course["name"]))
                flash_(tr(g.lang, "Level added: it is in the roadmap and in the pickers now."))
                return redirect(url_for("admin_levels"))
            # save one level
            name_en = clean(f.get("name_en"), 60) or lv["name_en"]
            price = max(0, to_int(f.get("price"), lv["price"]))
            ex("""UPDATE levels SET name_en=?, name_ar=?, price=?, weeks=?, lectures=?, per_week=?, stage_id=? WHERE id=?""",
               (name_en, name_en, price,
                min(52, max(1, to_int(f.get("weeks"), lv["weeks"]))),
                min(40, max(1, to_int(f.get("lectures"), lv["lectures"]))),
                min(7, max(1, to_int(f.get("per_week"), lv["per_week"]))),
                to_int(f.get("stage_id")) or lv["stage_id"], lid))
            if price != lv["price"]:
                PR.set_price(get_db(), "level:%d" % lv["number"], name_en, price, S.today().isoformat(), g.user["id"])
                S.refresh_group_names(get_db())
                audit(g.user["id"], "level_price", "%s %s->%s" % (lv["name_en"], lv["price"], price))
            commit()
            flash_(tr(g.lang, "Saved."))
            return redirect(url_for("admin_levels"))
        counts = {r["level_id"]: r["c"] for r in q("SELECT e.level_id, COUNT(*) c FROM exam_questions x JOIN exams e ON e.id=x.exam_id GROUP BY e.level_id")}
        groups_n = {r["level_id"]: r["c"] for r in q("SELECT level_id, COUNT(*) c FROM groups GROUP BY level_id")}
        students_n = {r["level_id"]: r["c"] for r in q("SELECT level_id, COUNT(*) c FROM enrollments GROUP BY level_id")}
        courses = []
        offers_n = {r["course_id"]: r["c"] for r in q("SELECT course_id, COUNT(*) c FROM offers WHERE active=1 GROUP BY course_id")}
        for cr in q("SELECT * FROM courses ORDER BY position, id"):
            courses.append(dict(cr, offers_n=offers_n.get(cr["id"], 0), levels=[dict(x) for x in q(
                "SELECT * FROM levels WHERE course_id=? ORDER BY number", (cr["id"],))]))
        loose = [dict(x) for x in q("SELECT * FROM levels WHERE course_id IS NULL ORDER BY number")]
        return render_template("admin/levels.html", courses=courses, loose=loose, stages=level_stages(), counts=counts, groups_n=groups_n,
                               students_n=students_n, total=q("SELECT COUNT(*) c FROM levels", one=True)["c"],
                               packages=[(n, PR.current(get_db(), "package:%d" % n)) for n in (1, 2, 3)])

    @app.route("/admin/offers", methods=["GET", "POST"])
    @need("owner")
    def admin_offers():
        keys = ["price_group_1", "price_group_1_was", "price_group_2", "price_group_2_was", "price_group_3", "price_group_3_was",
                "price_private", "price_private_was", "offer_ends", "contact_phone"]
        if request.method == "POST":
            set_setting("show_prices", "1" if request.form.get("show_prices") == "1" else "0")
            for k in keys:
                v = clean(request.form.get(k), 40)
                if k.startswith("price") and v and not v.isdigit():
                    flash_(tr(g.lang, "Prices must be numbers."), "err")
                    return redirect(url_for("admin_offers"))
                if k == "offer_ends" and v:
                    try:
                        S.parse_date(v)
                    except ValueError:
                        flash_(tr(g.lang, "Enter a valid date."), "err")
                        return redirect(url_for("admin_offers"))
                set_setting(k, v)
            # The four group prices are the same numbers as the price book, so a change here is written into the book
            # too: it lands in the movement log, and the next price-book save can no longer reset it behind his back.
            db = get_db()
            book = {"price_group_1": ("package:1", "One level"), "price_group_2": ("package:2", "Two levels"),
                    "price_group_3": ("package:3", "Three levels"), "price_private": ("private", "Private session")}
            for setting_key, (pkey, label) in book.items():
                v = clean(request.form.get(setting_key), 40)
                if v and v.isdigit() and to_int(v) != PR.current(db, pkey):
                    PR.set_price(db, pkey, label, to_int(v), S.today().isoformat(), g.user["id"])
            audit(g.user["id"], "offers_saved")
            commit()
            flash_(tr(g.lang, "Saved."))
            return redirect(url_for("admin_offers"))
        return render_template("admin/offers.html", v={k: get_setting(k) for k in keys},
                               show_prices=get_setting("show_prices", "0") == "1", **PR.book_data(get_db()))

    @app.route("/admin/results/exams")
    @need("owner", "admin", "supervisor", "management", "ops", "teacher")
    def admin_results_exam():
        return redirect(url_for("admin_results", kind="exam", group=request.args.get("group", "")))

    @app.route("/admin/results/homework")
    @need("owner", "admin", "supervisor", "management", "ops", "teacher")
    def admin_results_quiz():
        return redirect(url_for("admin_results", kind="quiz", group=request.args.get("group", "")))

    @app.route("/student/results")
    @need("student")
    def student_results():
        """His own marks, from the answers he sent: the end-of-level exam, the home tracker and the placement test."""
        db = get_db()
        sid = g.user["id"]
        exams_ = [dict(x) for x in q("""SELECT a.score, a.max_score, a.manual_score, a.needs_review, a.submitted_at,
                                               g.name gname, l.number lnum
                                        FROM exam_attempts a JOIN sessions s ON s.id=a.session_id
                                        JOIN groups g ON g.id=s.group_id JOIN levels l ON l.id=g.level_id
                                        WHERE a.student_id=? ORDER BY a.submitted_at DESC""", (sid,), db=db)]
        for x in exams_:
            x["got"] = x["manual_score"] if x["manual_score"] is not None else x["score"]
        quiz = [dict(x) for x in q("""SELECT g.name gname, SUM(qa.points) pts, COUNT(*) n, MAX(qa.submitted_at) last
                                      FROM quiz_answers qa JOIN sessions s ON s.id=qa.session_id
                                      JOIN groups g ON g.id=s.group_id WHERE qa.student_id=?
                                      GROUP BY g.id ORDER BY last DESC""", (sid,), db=db)]
        for x in quiz:
            pts = float(x["pts"] or 0)
            x["got"] = int(pts) if pts.is_integer() else round(pts, 1)
        place = q("""SELECT * FROM placement_attempts WHERE student_id=? ORDER BY id DESC LIMIT 1""", (sid,), one=True, db=db)
        return render_template("student/results.html", exams=exams_, quiz=quiz, place=place)

    @app.route("/admin/years", methods=["GET", "POST"])
    @need("owner")
    def admin_years():
        """The years: one open year at a time, each with its own start and end. Closing a year freezes its figures;
        opening the next one starts from scratch and carries the groups that are still running."""
        db = get_db()
        if request.method == "POST":
            act = request.form.get("act", "add")
            if act == "add":
                name = clean(request.form.get("name"), 20)
                try:
                    if not name:
                        raise ValueError("Type the year.")
                    if q("SELECT 1 FROM years WHERE name=?", (name,), one=True, db=db):
                        raise ValueError("This year is already there.")
                    if q("SELECT 1 FROM years WHERE status='open'", one=True, db=db):
                        raise ValueError("Close the open year before you open a new one.")
                    y = to_int(name) or S.today().year
                    ex("INSERT INTO years(name,starts_on,ends_on,status) VALUES(?,?,?,'open')",
                       (name, "%d-01-01" % y, "%d-12-31" % y), db=db)
                    audit(g.user["id"], "year_opened", name, db=db)
                    commit()
                    flash_(tr(g.lang, "The year is open."))
                except ValueError as err:
                    db.rollback()
                    flash_(tr(g.lang, str(err)), "err")
            elif act in ("close", "reopen"):
                yid = to_int(request.form.get("yid"))
                yr = q("SELECT * FROM years WHERE id=?", (yid,), one=True, db=db)
                if not yr:
                    abort(404)
                ex("UPDATE years SET status=? WHERE id=?", ("closed" if act == "close" else "open", yid), db=db)
                audit(g.user["id"], "year_" + act, yr["name"], db=db)
                commit()
                flash_(tr(g.lang, "The year is closed." if act == "close" else "The year is open again."))
            return redirect(url_for("admin_years"))
        rows = []
        for y in q("SELECT * FROM years ORDER BY starts_on DESC", db=db):
            d = dict(y)
            d["groups"] = q("SELECT COUNT(*) c FROM groups WHERE year_id=?", (y["id"],), one=True, db=db)["c"]
            d["paid"] = q("""SELECT COALESCE(SUM(amount),0) s FROM payments
                             WHERE year_id=? AND status='approved'""", (y["id"],), one=True, db=db)["s"]
            d["students"] = q("""SELECT COUNT(DISTINCT student_id) c FROM enrollments WHERE year_id=?""",
                              (y["id"],), one=True, db=db)["c"]
            rows.append(d)
        return render_template("admin/years.html", years=rows)

    @app.route("/admin/years/<int:yid>")
    @need("owner")
    def admin_year_report(yid):
        """One year on its own: what came in, what went out, what was charged and what is still owed, month by month.
        Money is counted in the year it was actually paid, so a payment that settles an old balance sits here."""
        db = get_db()
        yr = q("SELECT * FROM years WHERE id=?", (yid,), one=True, db=db)
        if not yr:
            abort(404)
        paid = q("""SELECT COALESCE(SUM(amount),0) s, COUNT(*) c FROM payments
                    WHERE year_id=? AND status='approved'""", (yid,), one=True, db=db)
        back = q("""SELECT COALESCE(SUM(amount),0) s, COUNT(*) c FROM refunds
                    WHERE year_id=? AND status='confirmed'""", (yid,), one=True, db=db)
        out = q("""SELECT COALESCE(SUM(amount),0) s, COUNT(*) c FROM expenses WHERE year_id=?""", (yid,), one=True, db=db)
        enr = q("""SELECT COUNT(*) c, COALESCE(SUM(MAX(0, price-COALESCE(discount,0)-COALESCE(credit,0))),0) charged
                   FROM enrollments WHERE year_id=?""", (yid,), one=True, db=db)
        coll = q("""SELECT COALESCE(SUM(p.amount),0) s FROM payments p JOIN enrollments e ON e.id=p.enrollment_id
                    WHERE e.year_id=? AND p.status='approved'""", (yid,), one=True, db=db)
        grp = {r["status"]: r["c"] for r in q("SELECT status, COUNT(*) c FROM groups WHERE year_id=? GROUP BY status",
                                              (yid,), db=db)}
        studs = q("""SELECT COUNT(DISTINCT student_id) c FROM enrollments WHERE year_id=?""", (yid,), one=True, db=db)["c"]
        booked = q("SELECT COUNT(*) c FROM bookings WHERE year_id=?", (yid,), one=True, db=db)["c"]
        months = []
        for mth in range(1, 13):
            key = "%s-%02d" % (yr["starts_on"][:4], mth)
            row = dict(month=key)
            row["paid"] = q("""SELECT COALESCE(SUM(amount),0) s FROM payments
                               WHERE year_id=? AND status='approved' AND substr(paid_at,1,7)=?""", (yid, key), one=True, db=db)["s"]
            row["back"] = q("""SELECT COALESCE(SUM(amount),0) s FROM refunds
                               WHERE year_id=? AND status='confirmed' AND substr(date,1,7)=?""", (yid, key), one=True, db=db)["s"]
            row["out"] = q("""SELECT COALESCE(SUM(amount),0) s FROM expenses
                              WHERE year_id=? AND substr(date,1,7)=?""", (yid, key), one=True, db=db)["s"]
            months.append(row)
        fig = dict(paid=paid["s"], paid_n=paid["c"], back=back["s"], back_n=back["c"], out=out["s"], out_n=out["c"],
                   charged=enr["charged"], enr_n=enr["c"], collected=coll["s"], remain=enr["charged"] - coll["s"],
                   students=studs, booked=booked, groups=sum(grp.values()), grp=grp,
                   net=paid["s"] - back["s"] - out["s"])
        return render_template("admin/year_report.html", y=yr, f=fig, months=months)

    @app.route("/admin/results")
    @need("owner", "admin", "supervisor", "management", "ops", "teacher")
    def admin_results():
        """The three results in one place: the end-of-level exam, the home tracker and the placement test. Every
        student of the group is a row, so a student who did nothing still shows, marked as not done. The mark is the
        one the answers produced; nothing is typed by hand."""
        db = get_db()
        kind = request.args.get("kind", "exam")
        if kind not in ("exam", "quiz", "placement"):
            kind = "exam"
        mine = g.user["role"] == "teacher"
        groups = [dict(x) for x in q("""SELECT g.*, l.number lnum FROM groups g JOIN levels l ON l.id=g.level_id
                                        WHERE g.status IN ('forming','active','completed') %s
                                        ORDER BY g.status='completed', g.start_date DESC, g.id DESC"""
                                     % ("AND g.teacher_id=?" if mine else ""),
                                     ((g.user["id"],) if mine else ()), db=db)]
        gid = to_int(request.args.get("group")) or (groups[0]["id"] if groups else 0)
        grp = next((x for x in groups if x["id"] == gid), None)
        rows, totals = [], {}
        if grp:
            people = [dict(x) for x in q("""SELECT u.id, u.name FROM enrollments e JOIN users u ON u.id=e.student_id
                                            WHERE e.group_id=? AND e.status IN ('active','completed') ORDER BY u.name""",
                                         (gid,), db=db)]
            if kind == "exam":
                marks = {r["student_id"]: dict(r) for r in q("""
                    SELECT a.student_id, a.score, a.max_score, a.manual_score, a.needs_review, a.submitted_at
                    FROM exam_attempts a WHERE a.id IN (
                        SELECT MAX(id) FROM exam_attempts WHERE session_id IN
                            (SELECT id FROM sessions WHERE group_id=? AND kind='exam') GROUP BY student_id)""",
                    (gid,), db=db)}
                for p in people:
                    m = marks.get(p["id"])
                    p["done"] = bool(m)
                    if m:
                        p["got"] = m["manual_score"] if m["manual_score"] is not None else m["score"]
                        p["of"] = m["max_score"]
                        p["when"] = m["submitted_at"]
                        p["flag"] = bool(m["needs_review"]) and m["manual_score"] is None
            elif kind == "quiz":
                got = {r["student_id"]: dict(r) for r in q("""
                    SELECT qa.student_id, SUM(qa.points) pts, COUNT(*) n, MAX(qa.submitted_at) last
                    FROM quiz_answers qa JOIN sessions s ON s.id=qa.session_id
                    WHERE s.group_id=? GROUP BY qa.student_id""", (gid,), db=db)}
                # what was on offer: every question of the level, for the lectures the group has actually had
                lv = q("SELECT level_id FROM groups WHERE id=?", (gid,), one=True)["level_id"]
                held = [r["number"] for r in q("""SELECT number FROM sessions WHERE group_id=? AND kind='lecture'
                                                  AND status IN ('held','scheduled') ORDER BY number""", (gid,), db=db)]
                of = 0
                if held:
                    marks_q = ",".join("?" * len(held))
                    of = q("""SELECT COALESCE(SUM(points),0) s FROM quiz_questions
                              WHERE level_id=? AND session_number IN (%s)""" % marks_q, tuple([lv] + held), one=True)["s"]
                for p in people:
                    m = got.get(p["id"])
                    p["done"] = bool(m)
                    if m:
                        pts = float(m["pts"] or 0)
                        p["got"] = int(pts) if pts.is_integer() else round(pts, 1)
                        p["of"] = of
                        p["when"] = m["last"]
                        p["answered"] = m["n"]
            else:
                att = {r["student_id"]: dict(r) for r in q("""
                    SELECT * FROM placement_attempts WHERE id IN
                        (SELECT MAX(id) FROM placement_attempts GROUP BY student_id)""", db=db)}
                for p in people:
                    m = att.get(p["id"])
                    p["done"] = bool(m)
                    if m:
                        p["got"] = m["correct"]
                        p["of"] = m["total"]
                        p["when"] = m["created_at"]
                        p["suggested"] = m["suggested_level"]
            rows = people
            done = [x for x in rows if x["done"]]
            totals = {"n": len(rows), "done": len(done)}
        return render_template("admin/results.html", kind=kind, groups=groups, grp=grp, rows=rows, totals=totals)

    @app.route("/admin/exams")
    @need("owner")
    def admin_exams():
        """The menu entry for the final-exam questions: one exam per level, so it opens the first level's exam."""
        lid = to_int(request.args.get("level"), 0)
        levels = q("SELECT * FROM levels ORDER BY number")
        if not lid and levels:
            lid = levels[0]["id"]
        if not lid:
            return redirect(url_for("admin_levels"))
        return redirect(url_for("admin_exam", lid=lid))

    @app.route("/files/examaudio/<int:qid>")
    @need()
    def file_exam_audio(qid):
        x = q("SELECT * FROM exam_questions WHERE id=?", (qid,), one=True)
        if not x or not x["audio"]:
            abort(404)
        return send_from_directory(app.config["UPLOAD_DIR"], x["audio"])

    @app.route("/admin/levels/<int:cid>/offers", methods=["GET", "POST"])
    @need("owner")
    def admin_course_offers(cid):
        """A course's own offers and prices. Each row is a fixed number of levels at its own price with the old price
        beside it, a group row or a private one, and he adds as many rows as he sells. The booking form offers these
        rows to the student, and the homepage shows the course's own block."""
        db = get_db()
        cr = q("SELECT * FROM courses WHERE id=?", (cid,), one=True, db=db)
        if not cr:
            abort(404)
        if request.method == "POST":
            f = request.form
            act = f.get("act", "add")
            oid = to_int(f.get("oid"))
            if act in ("add", "save"):
                label = clean(f.get("label"), 80)
                kind = f.get("kind") if f.get("kind") in ("group", "private") else "group"
                levels_n = max(1, min(20, to_int(f.get("levels"), 1)))
                price = to_int(f.get("price"), 0)
                old_p = to_int(f.get("old_price"), 0) or None
                if not label or price <= 0:
                    flash_(tr(g.lang, "A name and a price are needed."), "err")
                elif old_p and old_p <= price:
                    flash_(tr(g.lang, "The old price must be higher than the price."), "err")
                elif act == "add":
                    pos = (q("SELECT COALESCE(MAX(position),0) p FROM offers WHERE course_id=?", (cid,), one=True, db=db)["p"] or 0) + 1
                    ex("""INSERT INTO offers(label,levels,amount,old_price,kind,position,course_id,effective_from,created_by)
                          VALUES(?,?,?,?,?,?,?,?,?)""",
                       (label, levels_n, price, old_p, kind, pos, cid, S.today().isoformat(), g.user["id"]), db=db)
                    audit(g.user["id"], "offer_added", "%s %s" % (label, price), db=db)
                    commit()
                    flash_(tr(g.lang, "The offer is added."))
                else:
                    row = q("SELECT * FROM offers WHERE id=? AND course_id=?", (oid, cid), one=True, db=db)
                    if not row:
                        abort(404)
                    ex("UPDATE offers SET label=?, levels=?, amount=?, old_price=?, kind=? WHERE id=?",
                       (label, levels_n, price, old_p, kind, oid), db=db)
                    audit(g.user["id"], "offer_saved", "%s %s" % (label, price), db=db)
                    commit()
                    flash_(tr(g.lang, "Saved."))
            elif act == "off":
                row = q("SELECT * FROM offers WHERE id=? AND course_id=?", (oid, cid), one=True, db=db)
                if not row:
                    abort(404)
                ex("UPDATE offers SET active=? WHERE id=?", (0 if row["active"] else 1, oid), db=db)
                audit(g.user["id"], "offer_toggled", "%s %s" % (row["label"], "off" if row["active"] else "on"), db=db)
                commit()
                flash_(tr(g.lang, "Saved."))
            elif act == "remove":
                row = q("SELECT * FROM offers WHERE id=? AND course_id=?", (oid, cid), one=True, db=db)
                if not row:
                    abort(404)
                used = q("SELECT COUNT(*) c FROM enrollments WHERE offer_id=?", (oid,), one=True, db=db)["c"]
                if used:
                    flash_(tr(g.lang, "This row is on a registration, so it cannot be removed. Hide it instead."), "err")
                else:
                    ex("DELETE FROM offers WHERE id=?", (oid,), db=db)
                    audit(g.user["id"], "offer_removed", row["label"], db=db)
                    commit()
                    flash_(tr(g.lang, "Removed."))
            return redirect(url_for("admin_course_offers", cid=cid))
        rows = q("SELECT * FROM offers WHERE course_id=? ORDER BY active DESC, kind, position, id", (cid,), db=db)
        return render_template("admin/course_offers.html", cr=cr, rows=rows)

    @app.route("/admin/levels/<int:lid>/exam", methods=["GET", "POST"])
    @need("owner")
    def admin_exam(lid):
        lv = q("SELECT * FROM levels WHERE id=?", (lid,), one=True)
        if not lv:
            abort(404)
        ex_ = S.exam_for_level(get_db(), lid)
        if request.method == "POST":
            f = request.form
            a = f.get("action")
            if not ex_:
                eid = ex("INSERT INTO exams(level_id,title) VALUES(?,?)", (lid, clean(f.get("title"), 120)))
            else:
                eid = ex_["id"]
            if a == "meta":
                ex("UPDATE exams SET title=?, instructions=? WHERE id=?", (clean(f.get("title"), 120), clean(f.get("instructions"), 600), eid))
            elif a == "add":
                want = f.get("kind")
                kind = "text" if want == "text" else "mcq"
                opts = [clean(f.get("o%d" % i), 200) for i in range(4)]
                try:
                    audio = save_upload(request.files.get("audio"), EXAM_AUDIO_EXT, "ea", max_mb=12)
                except ValueError as e:
                    flash_(tr(g.lang, str(e)), "err")
                    return redirect(url_for("admin_exam", lid=lid))
                if not clean(f.get("text"), 600) or (kind == "mcq" and sum(1 for o in opts if o) < 2):
                    flash_(tr(g.lang, "Write the question (and at least 2 options for a multiple-choice question)."), "err")
                    return redirect(url_for("admin_exam", lid=lid))
                if want == "listening" and not audio:
                    flash_(tr(g.lang, "A listening question needs its audio file. Upload it and add the question again."), "err")
                    return redirect(url_for("admin_exam", lid=lid))
                pos = q("SELECT COALESCE(MAX(position),0)+1 p FROM exam_questions WHERE exam_id=?", (eid,), one=True)["p"]
                ex("INSERT INTO exam_questions(exam_id,position,kind,text,options,answer,points,audio) VALUES(?,?,?,?,?,?,?,?)",
                   (eid, pos, kind, clean(f.get("text"), 600), json.dumps([o for o in opts if o]), min(3, max(0, to_int(f.get("answer")))), max(1, to_int(f.get("points"), 1)), audio))
            elif a == "audio":
                qid = to_int(f.get("qid"))
                try:
                    audio = save_upload(request.files.get("audio"), EXAM_AUDIO_EXT, "ea", max_mb=12)
                except ValueError as e:
                    flash_(tr(g.lang, str(e)), "err")
                    return redirect(url_for("admin_exam", lid=lid))
                if not audio:
                    flash_(tr(g.lang, "Pick the audio file first."), "err")
                    return redirect(url_for("admin_exam", lid=lid))
                ex("UPDATE exam_questions SET audio=? WHERE id=? AND exam_id=?", (audio, qid, eid))
            elif a == "delete":
                ex("DELETE FROM exam_questions WHERE id=? AND exam_id=?", (to_int(f.get("qid")), eid))
            commit()
            flash_(tr(g.lang, "Saved."))
            return redirect(url_for("admin_exam", lid=lid))
        qs = S.exam_questions(get_db(), ex_["id"]) if ex_ else []
        counts = {r["level_id"]: r["c"] for r in q("SELECT e.level_id, COUNT(*) c FROM exam_questions x JOIN exams e ON e.id=x.exam_id GROUP BY e.level_id")}
        return render_template("admin/exam.html", lv=lv, exam=ex_, qs=qs, counts=counts,
                               levels=q("SELECT * FROM levels ORDER BY number"),
                               imports=q("SELECT * FROM q_imports WHERE kind='exam' AND level_id=? ORDER BY id DESC LIMIT 6", (lv["id"],)))

    @app.route("/admin/integrations", methods=["GET", "POST"])
    @need("admin", "ops")
    def admin_integrations():
        if request.method == "POST":
            a = request.form.get("action")
            if a == "site":
                url = clean(request.form.get("public_base_url"), 200).rstrip("/")
                if url and not url.startswith("https://"):
                    flash_(tr(g.lang, "The address has to start with https://"), "err")
                    return redirect(url_for("admin_integrations"))
                set_setting("public_base_url", url)
                set_setting("indexing_enabled", "1" if request.form.get("indexing") else "0")
                set_setting("social_links", clean(request.form.get("social_links"), 500))
                audit(g.user["id"], "site_settings", url + (" index" if request.form.get("indexing") else " noindex"))
                commit()
                flash_(tr(g.lang, "Saved. The address, the canonical links, the structured data and the sitemap all follow this value."))
                return redirect(url_for("admin_integrations"))
            if a == "zoom":
                from .secrets import set_setting as set_secret
                for k in ("zoom_account_id", "zoom_client_id"):
                    set_secret(k, clean(request.form.get(k), 120))
                if request.form.get("zoom_client_secret"):  # blank = keep the saved secret
                    set_secret("zoom_client_secret", clean(request.form.get("zoom_client_secret"), 200))
                audit(g.user["id"], "zoom_settings")
            elif a == "zoom_clear":
                for k in ("zoom_account_id", "zoom_client_id", "zoom_client_secret"):
                    set_setting(k, "")
            elif a == "whatsapp":
                set_setting("whatsapp_enabled", "1" if request.form.get("whatsapp_enabled") else "0")
            commit()
            flash_(tr(g.lang, "Saved."))
            return redirect(url_for("admin_integrations"))
        from . import seo as _seo
        from .secrets import get_setting as get_secret
        return render_template("admin/integrations.html", zoom_ok=zoom.configured(get_db()), zoom_id=get_secret("zoom_account_id"),
                               zoom_client=get_secret("zoom_client_id"), wa_on=get_setting("whatsapp_enabled") == "1",
                               site_url=_seo.site(), indexing_on=_seo.indexing(),
                               social=get_setting("social_links"), social_list=_seo.social_links())

    ROLE_OPTIONS = ("admin", "teacher", "management", "owner", "supervisor", "accountant", "ops")
    # one name per role, in one place, so a role reads the same on every screen. The operations seat heads the admins:
    # team.py's HEAD_OF sends it to the admin team, so its name says manager rather than "operations".
    ROLE_LABELS = {"owner": "Owner", "admin": "Admin", "teacher": "Teacher", "student": "Student",
                   "supervisor": "Supervisor", "accountant": "Accountant",
                   "ops": "Operations Manager"}
    app.jinja_env.globals["role_name"] = lambda r: ROLE_LABELS.get(r or "", (r or "").replace("_", " ").title())

    @app.route("/admin/users", methods=["GET", "POST"])
    @need()
    def admin_users():
        # the owner and the HR seat write the accounts; the supervisor reads them and nothing else
        hr_ok = g.user["role"] == "owner" or int(g.user["hr_seat"] or 0) == 1
        if not (hr_ok or g.user["role"] == "supervisor"):
            abort(403)
        if request.method == "POST" and not hr_ok:
            abort(403)
        if request.method == "POST":
            f = request.form
            a = f.get("action")
            if a == "new":
                email = clean(f.get("email")).lower()
                phone = S.norm_phone(f.get("phone"))
                role = f.get("role")
                given = (f.get("password") or "").strip()
                if given and len(given) < 8:
                    flash_(tr(g.lang, "The password must be at least 8 characters."), "err")
                elif role not in ROLE_OPTIONS or not clean(f.get("name")) or "@" not in email:
                    flash_(tr(g.lang, "Name and a valid email are required."), "err")
                elif q("SELECT 1 FROM users WHERE email=?", (email,), one=True) or (phone and q("SELECT 1 FROM users WHERE phone=?", (phone,), one=True)):
                    flash_(tr(g.lang, "This email or phone is already used."), "err")
                else:
                    pw = given or new_password()
                    ex("INSERT INTO users(name,email,phone,role,password_hash,must_change_password,supervisor) VALUES(?,?,?,?,?,1,?)",
                       (clean(f.get("name"), 80), email, phone, role, generate_password_hash(pw), 1 if f.get("sv") else 0))
                    audit(g.user["id"], "user_created", "%s:%s" % (role, email))
                    commit()
                    flash("%s %s / %s" % (tr(g.lang, "User created. Temporary password (shown once):"), email, pw), "ok")
            elif a == "edit":
                uid = to_int(f.get("uid"))
                u = q("SELECT * FROM users WHERE id=? AND role!='student'", (uid,), one=True)
                name, email, phone = clean(f.get("name"), 80), clean(f.get("email")).lower(), S.norm_phone(f.get("phone"))
                role = f.get("role")
                if not u:
                    flash_(tr(g.lang, "Account not found."), "err")
                elif not name or "@" not in email or role not in ROLE_OPTIONS:
                    flash_(tr(g.lang, "Name and a valid email are required."), "err")
                elif q("SELECT 1 FROM users WHERE email=? AND id!=?", (email, uid), one=True) or (phone and q("SELECT 1 FROM users WHERE phone=? AND id!=?", (phone, uid), one=True)):
                    flash_(tr(g.lang, "This email or phone is already used."), "err")
                elif uid == g.user["id"] and role != u["role"]:
                    flash_(tr(g.lang, "You cannot change your own role."), "err")
                else:
                    mgr = to_int(f.get("manager_id")) or None
                    if mgr == uid:
                        mgr = None
                    ex("UPDATE users SET name=?, email=?, phone=?, role=?, supervisor=?, manager_id=? WHERE id=?",
                       (name, email, phone, role, 1 if f.get("sv") else 0, mgr, uid))
                    S.refresh_group_names(get_db())
                    audit(g.user["id"], "user_edited", "%s:%s" % (role, email))
                    commit()
                    flash_(tr(g.lang, "Saved."))
            elif a in ("reset", "toggle", "role", "delete", "restore"):
                uid = to_int(f.get("uid"))
                u = q("SELECT * FROM users WHERE id=? AND role!='student'", (uid,), one=True)
                if u and a == "reset":
                    pw = new_password()
                    ex("UPDATE users SET password_hash=?, must_change_password=1 WHERE id=?", (generate_password_hash(pw), uid))
                    commit()
                    flash("%s %s" % (tr(g.lang, "New temporary password (shown once):"), pw), "ok")
                elif u and a == "role":
                    if u["id"] == g.user["id"] or f.get("role") not in ROLE_OPTIONS:
                        flash_(tr(g.lang, "You cannot change your own role."), "err")
                    else:
                        ex("UPDATE users SET role=? WHERE id=?", (f.get("role"), uid))
                        commit()
                        flash_(tr(g.lang, "Saved."))
                elif u and a == "toggle":
                    if u["id"] == g.user["id"]:
                        flash_(tr(g.lang, "You cannot deactivate yourself."), "err")
                    else:
                        ex("UPDATE users SET active=1-active WHERE id=?", (uid,))
                        commit()
                elif u and a == "delete":
                    if u["id"] == g.user["id"]:
                        flash_(tr(g.lang, "You cannot delete your own account."), "err")
                    elif u["role"] == "owner":
                        flash_(tr(g.lang, "The owner's account is not deleted."), "err")
                    else:
                        # a running group without a teacher breaks the sessions under it: hand it over first
                        held = [r["name"] for r in q("""SELECT name FROM groups WHERE teacher_id=?
                                                        AND status IN ('forming','active') ORDER BY name""", (uid,))]
                        if held:
                            flash_(tr(g.lang, "He still runs these groups. Hand them to another instructor first:")
                                   + " " + "، ".join(held), "err")
                        else:
                            # gone from every list and from sign-in, but the row stays: the lectures, the payments
                            # and the payroll keep their man, and last month's report still adds up
                            ex("""UPDATE users SET deleted_at=datetime('now'), active=0, password_hash=?,
                                  totp_secret='', totp_enabled=0, totp_recovery='',
                                  session_epoch=COALESCE(session_epoch,0)+1 WHERE id=?""",
                               (generate_password_hash(secrets.token_urlsafe(24)), uid))
                            audit(g.user["id"], "user_deleted", "%s:%s" % (u["role"], u["email"]))
                            commit()
                            flash_(tr(g.lang, "The account is deleted. His records stay in the reports."))
                elif u and a == "restore":
                    ex("UPDATE users SET deleted_at='' WHERE id=?", (uid,))
                    audit(g.user["id"], "user_restored", "%s:%s" % (u["role"], u["email"]))
                    commit()
                    flash_(tr(g.lang, "The account is back. It stays deactivated until you activate it."))
            return redirect(url_for("admin_users"))
        return render_template("admin/users.html", can_edit=hr_ok,
                               rows=q("""SELECT u.*, m.name mname FROM users u LEFT JOIN users m ON m.id=u.manager_id
                                         WHERE u.role!='student' AND COALESCE(u.deleted_at,'')=''
                                         ORDER BY (u.role='owner') DESC, u.role, u.name"""),
                               gone=q("""SELECT * FROM users WHERE COALESCE(deleted_at,'')!=''
                                         ORDER BY deleted_at DESC"""),
                               managers=q("""SELECT id,name FROM users WHERE role IN ('ops','owner','management','admin')
                                             AND active=1 ORDER BY role, name"""))

    # ======================= STUDENT RECORD: evaluations, one-to-ones, notes =======================
    NOTE_VIDEO_TYPES = ("mp4", "webm", "mov", "m4v")
    # who a note can be handed to, in the order the record lists them. "owner" is management: the owner and whoever
    # runs the academy with him. Only management sets the list; everyone else reads by it.
    NOTE_ROLES = ("student", "teacher", "admin", "supervisor", "ops", "owner")
    # their own keys: the record names the roles the way the office says them, apart from other screens' wording
    NOTE_ROLE_LABEL = {"student": "Role: student", "teacher": "Role: teacher", "admin": "Role: admin",
                       "supervisor": "Role: supervisor", "ops": "Role: ops", "owner": "Role: management"}

    def note_role_set(n):
        """The roles a note is open to. A note written before this choice existed carries no list and keeps its old
        meaning: open to everyone, unless it was marked for admins and management only."""
        raw = (n["audience_roles"] or "") if "audience_roles" in n.keys() else ""
        got = set(r for r in raw.split(",") if r in NOTE_ROLES)
        if got:
            return got
        return {"admin", "owner"} if n["audience"] == "admin" else set(NOTE_ROLES)

    def note_visible(role, n):
        """A note reaches a role only when the note's list names it. A student never sees a note whose list leaves
        "student" out. Management sees every note, because management is what sets the list."""
        if role in ("owner", "management"):
            return True
        return role in note_role_set(n)

    @app.template_global()
    def note_roles():
        return NOTE_ROLES

    @app.template_global()
    def note_role_label(role):
        return tr(g.lang, NOTE_ROLE_LABEL.get(role, role))

    def note_audience_label(n):
        got = note_role_set(n)
        if got >= set(NOTE_ROLES):
            return tr(g.lang, "Everyone")
        sep = "، " if g.lang == "ar" else ", "
        return sep.join(tr(g.lang, NOTE_ROLE_LABEL[r]) for r in NOTE_ROLES if r in got)

    def appointment_state(when, now=None):
        """Where a recorded appointment stands, read from its own time: waiting until its minute, in progress from
        then on. Nothing marks it done yet, so no appointment shows as done."""
        now = now or S.now()
        try:
            dt = datetime.strptime((when or "").strip(), "%Y-%m-%d %H:%M")
        except ValueError:
            return "pending"
        return "progress" if dt <= now else "pending"

    def group_numbers():
        """A group's number inside its own level: A1 Low 1, A1 Low 2, so two groups of one level are told apart."""
        out, seen = {}, {}
        for r in q("SELECT id, level_id FROM groups ORDER BY level_id, COALESCE(start_date,''), id"):
            seen[r["level_id"]] = seen.get(r["level_id"], 0) + 1
            out[r["id"]] = seen[r["level_id"]]
        return out

    def placement_for(sid):
        """The placement test the student sat, with the essay he wrote and whatever the instructor wrote on it: the
        start of the instructor's record of him, so the record begins where the instructor began."""
        db = get_db()
        r = q("""SELECT * FROM placement_attempts WHERE student_id=? ORDER BY id DESC LIMIT 1""", (sid,), one=True, db=db)
        return dict(r) if r else None

    def appointments_for(sid):
        db = get_db()
        now = S.now()
        out = []
        for r in q("""SELECT a.*, t.name tname FROM student_appointments a LEFT JOIN users t ON t.id=a.teacher_id
                      WHERE a.student_id=? ORDER BY a.at DESC, a.id DESC""", (sid,), db=db):
            d = dict(r)
            d["state"] = appointment_state(r["at"], now)
            out.append(d)
        return out

    def record_for(sid, viewer_role):
        db = get_db()
        rows = []
        for n in q("""SELECT n.*, a.name aname, a.role arole FROM student_notes n LEFT JOIN users a ON a.id=n.author_id
                      WHERE n.student_id=? AND n.kind!='admin' ORDER BY n.id""", (sid,), db=db):
            if note_visible(viewer_role, n):
                d = dict(n)
                d["roles_label"] = note_audience_label(n)
                d["roles_open"] = "student" in note_role_set(n)
                rows.append(d)
        o2o = []
        for o in q("""SELECT o.*, t.name tname FROM one_to_ones o LEFT JOIN users t ON t.id=o.teacher_id
                      WHERE o.student_id=? ORDER BY o.date, o.slot""", (sid,), db=db):
            d = dict(o)
            # the video the instructor made for this meeting, when there is one: the meeting note carries it
            d["video_nid"] = None
            if d.get("note"):
                v = q("""SELECT id FROM student_notes WHERE student_id=? AND kind='meeting' AND body=?
                          ORDER BY id DESC LIMIT 1""", (sid, d["note"]), one=True, db=db)
                d["video_nid"] = v["id"] if v else None
            o2o.append(d)
        return rows, o2o

    def offers_by_course():
        """The rows a course sells, grouped under the course, so the desk picks what the student actually booked.
        A row keeps its own number of levels and price; the course is only the container."""
        out = []
        for c in q("SELECT * FROM courses WHERE active=1 ORDER BY position, id"):
            rows = [dict(o) for o in q("""SELECT * FROM offers WHERE active=1 AND course_id=?
                                          ORDER BY kind, levels, position, id""", (c["id"],))]
            if rows:
                out.append(dict(c, rows=rows))
        return out

    def level_run(level_id, count):
        """The ordered run of levels a booking covers: N levels starting at the one booked, e.g. three from Starter
        are Starter, A1 Low and A1 Intermediate."""
        if not level_id:
            return []
        row = q("SELECT number FROM levels WHERE id=?", (level_id,), one=True)
        if not row:
            return []
        return [r["number"] for r in q("SELECT number FROM levels WHERE number>=? ORDER BY number LIMIT ?",
                                       (row["number"], max(1, min(12, int(count or 1)))))]

    def level_id_of(number):
        row = q("SELECT id FROM levels WHERE number=?", (number,), one=True)
        return row["id"] if row else None

    def covered_levels(sid, before_id=None, exclude_enrollment=None):
        """Every level the student had already been given before a booking: the runs of the bookings made before it,
        and the levels of his subscriptions. A booking is a repeat when its run touches any of these."""
        nums = set()
        for b in q("SELECT id, level_sequence FROM bookings WHERE student_id=?", (sid,)):
            if before_id is not None and b["id"] >= before_id:
                continue
            nums |= set(int(x) for x in (b["level_sequence"] or "").split(",") if x.isdigit())
        for e in q("SELECT id, level_id, package_levels FROM enrollments WHERE student_id=?", (sid,)):
            if exclude_enrollment and e["id"] == exclude_enrollment:
                continue
            nums |= set(level_run(e["level_id"], e["package_levels"] or 1))
        return nums

    def repeats_in(sid, run, booking_id=None, enrollment_id=None):
        """Which levels of a run the student had already covered."""
        return [n for n in run if n in covered_levels(sid, before_id=booking_id, exclude_enrollment=enrollment_id)]

    def recompute_repeats(sid):
        """Rebuild every repeat flag in the order the bookings were made, so changing one booking cannot leave a
        later one flagged for a level that is no longer covered."""
        for b in q("""SELECT id, level_sequence, repeat_levels, enrollment_id FROM bookings
                      WHERE student_id=? ORDER BY id""", (sid,)):
            run = [int(x) for x in (b["level_sequence"] or "").split(",") if x.isdigit()]
            reps = repeats_in(sid, run, booking_id=b["id"], enrollment_id=b["enrollment_id"])
            if reps != [int(x) for x in (b["repeat_levels"] or "").split(",") if x.isdigit()]:
                ex("UPDATE bookings SET repeat_levels=? WHERE id=?", (",".join(str(x) for x in reps), b["id"]))

    def student_profile(sid):
        return q("""SELECT u.*, s.level_id, s.status sstatus, s.placement_score, s.course_type, s.mode, s.format, s.stage,
                    l.number lnum FROM users u JOIN students s ON s.user_id=u.id LEFT JOIN levels l ON l.id=s.level_id
                    WHERE u.id=?""", (sid,), one=True)

    def student_groups(sid):
        return q("""SELECT g.*, l.number lnum, e.id eid FROM enrollments e JOIN groups g ON g.id=e.group_id
                    JOIN levels l ON l.id=g.level_id WHERE e.student_id=? ORDER BY e.id DESC""", (sid,))

    def teacher_may_see(sid):
        return bool(q("""SELECT 1 FROM enrollments e JOIN groups g ON g.id=e.group_id
                         WHERE e.student_id=? AND g.teacher_id=? AND e.status='active' LIMIT 1""",
                      (sid, g.user["id"]), one=True))

    def prepare_record(sid):
        """Make sure both one-to-one meetings exist for every group the student is in."""
        for gr in student_groups(sid):
            S.ensure_one_to_ones(get_db(), sid, gr["id"])
        commit()

    def groups_with_attendance(sid):
        db = get_db()
        return [dict(gr, att=S.attendance_stats(db, sid, gr["id"])) for gr in student_groups(sid)]

    @app.route("/teacher/students/<int:sid>")
    @need("teacher")
    def teacher_student(sid):
        u = student_profile(sid)
        if not u or not teacher_may_see(sid):
            abort(404)
        u = {k: v for k, v in dict(u).items() if k not in ("phone", "email", "password_hash")}
        prepare_record(sid)
        notes, o2o = record_for(sid, "teacher")
        return render_template("teacher/student.html", u=u, notes=notes, o2o=o2o, groups=groups_with_attendance(sid),
                               can_note=False, is_admin=False, next_url=request.path,
                               placement=placement_for(sid))

    @app.route("/management/students")
    @need("management")
    def management_students():
        search = clean(request.args.get("q"), 60)
        rows = q("""SELECT u.id, u.name, u.phone, l.number lnum, s.stage FROM users u JOIN students s ON s.user_id=u.id
                    LEFT JOIN levels l ON l.id=s.level_id
                    WHERE (?='' OR u.name LIKE ? OR u.phone LIKE ?) ORDER BY u.name LIMIT 200""",
                 (search, "%" + search + "%", "%" + search + "%"))
        return render_template("management/students.html", rows=rows, search=search)

    @app.route("/management/students/<int:sid>")
    @need("management")
    def management_student(sid):
        u = student_profile(sid)
        if not u:
            abort(404)
        prepare_record(sid)
        notes, o2o = record_for(sid, "management")
        return render_template("management/student.html", u=u, notes=notes, o2o=o2o, groups=groups_with_attendance(sid),
                               can_note=True, is_admin=True, next_url=request.path)

    @app.route("/students/<int:sid>/note", methods=["POST"])
    @need("teacher")
    def student_note_add(sid):
        role = g.user["role"]
        if not student_profile(sid):
            abort(404)
        if role == "teacher" and not teacher_may_see(sid):
            abort(403)
        f = request.form
        body = clean(f.get("body"), 4000)
        back = f.get("next") or url_for("index")
        try:
            video = save_upload(request.files.get("video"), NOTE_VIDEO_TYPES, "note", max_mb=15)
        except ValueError as e:
            flash_(tr(g.lang, str(e)), "err")
            return redirect(back)
        if not body and not video:
            flash_(tr(g.lang, "Write the note or add a video first."), "err")
            return redirect(back)
        # who reads it: management picks the roles, everyone else writes a note the way the record has always opened
        # one, to all of them. A note nobody may read is refused rather than saved invisible.
        roles = list(NOTE_ROLES)
        if role == "owner":
            picked = [r for r in f.getlist("roles") if r in NOTE_ROLES]
            if not picked:
                flash_(tr(g.lang, "Pick who can read it."), "err")
                return redirect(back)
            roles = [r for r in NOTE_ROLES if r in picked]
        elif role == "management":
            roles = ["admin", "owner"]
        audience = "all" if "student" in roles else "admin"
        meeting = to_int(f.get("meeting_id"))
        nid = ex("""INSERT INTO student_notes(student_id,author_id,audience,audience_roles,kind,body,video)
                    VALUES(?,?,?,?,?,?,?)""",
                 (sid, g.user["id"], audience, ",".join(roles), "meeting" if meeting else "evaluation", body, video))
        if meeting:
            ex("UPDATE one_to_ones SET status='done', note=? WHERE id=? AND student_id=?", (body, meeting, sid))
        if "student" in roles:
            S.send_message(get_db(), sid, "evaluation", "Your instructor added a new evaluation to your record.",
                           dedupe="note%d" % nid, link="/student/evaluations")
        audit(g.user["id"], "student_note", "%d:%s" % (sid, ",".join(roles)))
        commit()
        flash_(tr(g.lang, "Saved."))
        return redirect(back)

    @app.route("/students/<int:sid>/meeting/<int:mid>", methods=["POST"])
    @need("teacher", "admin", "management")
    def one_to_one_update(sid, mid):
        if g.user["role"] == "teacher" and not teacher_may_see(sid):
            abort(403)
        action = request.form.get("action", "")
        if action in ("done", "missed", "scheduled"):
            ex("UPDATE one_to_ones SET status=? WHERE id=? AND student_id=?", (action, mid, sid))
            commit()
            flash_(tr(g.lang, "Saved."))
        return redirect(request.form.get("next") or url_for("index"))

    @app.route("/admin/students/<int:sid>/notes/<int:nid>/delete", methods=["POST"])
    @need("owner")
    def student_note_delete(sid, nid):
        """A note is a record: nobody edits or deletes one after it is written, and the owner alone may remove one.
        The permission is checked here on the server, not by hiding the button."""
        if not q("SELECT 1 FROM student_notes WHERE id=? AND student_id=?", (nid, sid), one=True):
            abort(404)
        ex("DELETE FROM student_notes WHERE id=?", (nid,))
        audit(g.user["id"], "note_delete", "%d:%d" % (sid, nid))
        commit()
        flash_(tr(g.lang, "The note was deleted."))
        return redirect(url_for("admin_student", sid=sid))

    @app.route("/students/<int:sid>/note/<int:nid>/video")
    @need("teacher", "admin", "management", "student")
    def student_note_video(sid, nid):
        n = q("SELECT * FROM student_notes WHERE id=? AND student_id=?", (nid, sid), one=True)
        if not n or not n["video"]:
            abort(404)
        role = g.user["role"]
        if not note_visible(role, n):
            abort(403)
        if role == "student" and g.user["id"] != sid:
            abort(403)
        if role == "teacher" and not teacher_may_see(sid):
            abort(403)
        return send_from_directory(app.config["UPLOAD_DIR"], n["video"])

    @app.route("/student/evaluations")
    @need("student")
    def student_evaluations():
        prepare_record(g.user["id"])
        notes, o2o = record_for(g.user["id"], "student")
        return render_template("student/evaluations.html", notes=notes, o2o=o2o)

    # ======================= MANAGEMENT =======================
    @app.route("/management")
    @need("management", "admin")
    def management_dashboard():
        one = lambda sql: q(sql, one=True)["c"]
        tot = dict(students=one("SELECT COUNT(*) c FROM students"),
                   instructors=one("SELECT COUNT(*) c FROM users WHERE role='teacher' AND COALESCE(deleted_at,'')=''"),
                   groups=one("SELECT COUNT(*) c FROM groups WHERE status IN ('forming','active')"))
        return render_template("management/dashboard.html", k=S.kpis(get_db()), tot=tot, instructors=instructor_rows())

    @app.route("/management/payments")
    @need("management", "admin")
    def management_payments():
        return render_template("management/payments.html", rows=q(
            """SELECT p.*, u.name, l.number lnum FROM payments p JOIN users u ON u.id=p.student_id
               LEFT JOIN enrollments e ON e.id=p.enrollment_id LEFT JOIN levels l ON l.id=e.level_id ORDER BY p.paid_at DESC, p.id DESC LIMIT 200"""))

    # ======================= TEACHER (instructor) =======================
    def my_group(gid):
        gr = q("SELECT g.*, l.number lnum FROM groups g JOIN levels l ON l.id=g.level_id WHERE g.id=?", (gid,), one=True)
        if not gr or gr["teacher_id"] != g.user["id"]:
            abort(403)
        return gr

    def my_session(sid):
        s = q("SELECT * FROM sessions WHERE id=?", (sid,), one=True)
        if not s:
            abort(404)
        gr = q("SELECT * FROM groups WHERE id=?", (s["group_id"],), one=True)
        if g.user["role"] == "teacher" and gr["teacher_id"] != g.user["id"]:
            abort(403)
        return s, gr

    @app.route("/teacher/groups")
    @need("teacher")
    def teacher_groups():
        rows = []
        for r in q("SELECT g.*, l.number lnum FROM groups g JOIN levels l ON l.id=g.level_id WHERE g.teacher_id=? ORDER BY g.status='completed', g.start_date", (g.user["id"],)):
            d = dict(r)
            d["used"] = S.seats_used(get_db(), r["id"])
            d["next"] = q("SELECT * FROM sessions WHERE group_id=? AND status='scheduled' AND date>=? ORDER BY date LIMIT 1", (r["id"], S.today().isoformat()), one=True)
            rows.append(d)
        return render_template("teacher/groups.html", rows=rows)

    @app.route("/teacher/groups/<int:gid>")
    @need("teacher")
    def teacher_group(gid):
        gr = my_group(gid)
        return group_workspace(gr, "teacher/group.html")

    # ======================= GROUP NOTES: a note on a student inside one group =======================
    # The office writes these. They are their own record: not the student-page note and not the instructor's note,
    # and the three never show in each other's place. Who reads them is decided here, on the server, for every
    # screen and every list that could show one.
    GROUP_NOTE_WRITERS = ("owner", "management", "admin", "ops")
    GROUP_NOTE_OFFICE = ("owner", "management", "admin", "ops")
    GROUP_NOTE_ROLE_LABEL = {"owner": "Owner", "management": "Management", "admin": "Admin", "ops": "Operations",
                             "teacher": "Instructor", "supervisor": "Supervisor", "accountant": "Accountant"}

    def group_note_visible(role, n, uid):
        """Management reads every group note. The office reads the ones the office wrote. An instructor reads only
        what he wrote himself, and he writes these nowhere, so he reads none. The supervisor and the student read
        none of them."""
        if role in ("owner", "management"):
            return True
        if role in ("admin", "ops"):
            return (n["author_role"] or "") in GROUP_NOTE_OFFICE
        return n["author_id"] == uid

    def group_note_rows(db, gid, sid, role, uid):
        sql = """SELECT n.*, a.name aname FROM group_notes n LEFT JOIN users a ON a.id=n.author_id
                 WHERE n.group_id=?"""
        args = [gid]
        if sid:
            sql += " AND n.student_id=?"
            args.append(sid)
        rows = []
        for n in q(sql + " ORDER BY n.id DESC", tuple(args), db=db):
            if group_note_visible(role, n, uid):
                d = dict(n)
                d["role_label"] = tr(g.lang, GROUP_NOTE_ROLE_LABEL.get(n["author_role"] or "", n["author_role"] or ""))
                rows.append(d)
        return rows

    @app.route("/admin/groups/<int:gid>/student/<int:sid>/notes", methods=["GET", "POST"])
    @need("admin", "ops", "management")
    def admin_group_notes(gid, sid):
        db = get_db()
        gr = q("""SELECT g.*, l.number lnum FROM groups g JOIN levels l ON l.id=g.level_id WHERE g.id=?""", (gid,), one=True)
        if not gr:
            abort(404)
        s_ = q("""SELECT u.*, e.id eid FROM enrollments e JOIN users u ON u.id=e.student_id
                  WHERE e.group_id=? AND e.student_id=? AND e.status='active'""", (gid, sid), one=True)
        if not s_:
            abort(404)
        if request.method == "POST":
            body = clean(request.form.get("body"), 2000)
            if not body:
                flash_(tr(g.lang, "Write the note first."), "err")
            else:
                nid = ex("""INSERT INTO group_notes(student_id,group_id,author_id,author_role,body)
                            VALUES(?,?,?,?,?)""", (sid, gid, g.user["id"], g.user["role"], body))
                audit(g.user["id"], "group_note", "%d:%d:%d" % (gid, sid, nid))
                commit()
                flash_(tr(g.lang, "Saved."))
            return redirect(url_for("admin_group_notes", gid=gid, sid=sid))
        return render_template("admin/group_notes.html", g_=gr, s=s_,
                               notes=group_note_rows(db, gid, sid, g.user["role"], g.user["id"]))

    @app.route("/admin/groups/<int:gid>/student/<int:sid>/notes/<int:nid>/delete", methods=["POST"])
    @need("owner")
    def admin_group_note_delete(gid, sid, nid):
        """A note is a record: nobody edits one, and the owner alone may remove one."""
        if not q("SELECT 1 FROM group_notes WHERE id=? AND group_id=? AND student_id=?", (nid, gid, sid), one=True):
            abort(404)
        ex("DELETE FROM group_notes WHERE id=?", (nid,))
        audit(g.user["id"], "group_note_delete", "%d:%d:%d" % (gid, sid, nid))
        commit()
        flash_(tr(g.lang, "The note was deleted."))
        return redirect(url_for("admin_group_notes", gid=gid, sid=sid))

    def group_workspace(gr, template, **extra):
        db = get_db()
        sessions = q("SELECT * FROM sessions WHERE group_id=? ORDER BY number", (gr["id"],))
        sel = to_int(request.args.get("session"))
        cur = next((s for s in sessions if s["id"] == sel), None)
        if not cur:
            t = S.today().isoformat()
            cur = next((s for s in sessions if s["date"] >= t and s["status"] != "cancelled"), sessions[-1] if sessions else None)
        rows_ = S.members(db, gr["id"])
        money_map = S.enrollment_money_map(db, [m["eid"] for m in rows_])
        latest_bk = {}
        if rows_:
            marks = ",".join("?" * len(rows_))
            # the last booking is what he was sold: its run says where he is and how many levels he took
            for b_ in q("""SELECT student_id, level_sequence, levels, level_id FROM bookings
                           WHERE student_id IN (%s) ORDER BY id""" % marks, tuple(m["id"] for m in rows_), db=db):
                latest_bk[b_["student_id"]] = b_
        fb_rows = q("""SELECT r.lecture_no, r.submitted_at, u.name sname,
                              (SELECT AVG(a.score) FROM fb_answers a WHERE a.response_id=r.id) avg_score
                       FROM fb_responses r LEFT JOIN users u ON u.id=r.student_id
                       WHERE r.group_id=? AND COALESCE(r.checkin,'')='' ORDER BY r.lecture_no, r.submitted_at""", (gr["id"],), db=db)
        can_note = g.user["role"] in GROUP_NOTE_WRITERS
        note_counts = {}
        if can_note and rows_:
            for r_ in group_note_rows(db, gr["id"], None, g.user["role"], g.user["id"]):
                note_counts[r_["student_id"]] = note_counts.get(r_["student_id"], 0) + 1
        from . import r3 as _r3
        mem = []
        for m in rows_:
            d = dict(m)
            d.update(S.attendance_stats(db, m["id"], gr["id"]))
            d["pay"] = S.payment_state(db, m["eid"])
            st_ = q("SELECT s.level_id, l.number lnum FROM students s LEFT JOIN levels l ON l.id=s.level_id WHERE s.user_id=?", (m["id"],), one=True)
            d["lnum"] = st_["lnum"] if st_ else None
            en_ = q("""SELECT e.package_levels, l.number lnum FROM enrollments e LEFT JOIN levels l ON l.id=e.level_id
                       WHERE e.id=?""", (m["eid"],), one=True)
            bk_ = latest_bk.get(m["id"])
            run_ = [int(x) for x in ((bk_["level_sequence"] if bk_ else "") or "").split(",") if x.isdigit()]
            # the last level of his run when he has one, otherwise the level of his subscription
            d["last_level"] = run_[-1] if run_ else ((en_["lnum"] if en_ else None) or d["lnum"])
            d["booked_levels"] = (bk_["levels"] if bk_ else 0) or ((en_["package_levels"] if en_ else 0) or 1)
            # money from the price the booking saved and the approved payments, never from today's offer price
            d["money"] = money_map.get(m["eid"]) or {"paid": 0, "balance": 0}
            if g.user["role"] == "teacher":
                for k_ in ("phone", "email", "pay", "money", "password_hash"):
                    d.pop(k_, None)
            d["notes_count"] = note_counts.get(m["id"], 0)
            a = q("SELECT status FROM attendance WHERE session_id=? AND student_id=?", (cur["id"], m["id"]), one=True) if cur else None
            d["mark"] = a["status"] if a else ""
            if cur and cur["kind"] == "exam":
                d["exam"] = q("SELECT * FROM exam_attempts WHERE session_id=? AND student_id=?", (cur["id"], m["id"]), one=True)
                d["sheet"] = _r3.sheet(db, m["id"], gr["id"])
            mem.append(d)
        exam = S.exam_for_level(db, gr["level_id"])
        smat = q("SELECT * FROM session_material WHERE session_id=?", (cur["id"],), one=True) if cur else None
        qsess = q("SELECT * FROM sessions WHERE group_id=? ORDER BY number", (gr["id"],))
        qcount = q("SELECT COUNT(*) c FROM quiz_questions WHERE level_id=? AND session_number=?", (gr["level_id"], cur["number"]), one=True)["c"] if cur else 0
        end_date = sessions[-1]["date"] if sessions else None
        return render_template(template, g_=gr, sessions=sessions, cur=cur, members=mem, can_note=can_note, fb=fb_rows, fmt_=_r3.fmt, zoom_ok=zoom.configured(db), smat=smat, qcount=qcount, qsess=qsess, end_date=end_date,
                               exam_ready=bool(exam and q("SELECT 1 FROM exam_questions WHERE exam_id=?", (exam["id"],), one=True)),
                               materials=q("SELECT * FROM materials WHERE group_id=? ORDER BY created_at DESC", (gr["id"],)),
                               cancels=S.group_cancellations(db, gr["id"]), makeups=S.group_makeups(db, gr["id"]), **extra)

    @app.route("/teacher/groups/<int:gid>/message", methods=["POST"])
    @need("teacher", "admin")
    def teacher_message(gid):
        gr = q("SELECT * FROM groups WHERE id=?", (gid,), one=True)
        if not gr or (g.user["role"] == "teacher" and gr["teacher_id"] != g.user["id"]):
            abort(403)
        body = clean(request.form.get("body"), 600)
        if body:
            sid_ = to_int(request.form.get("student"))
            for m_ in S.members(get_db(), gid):
                if not sid_ or sid_ == m_["id"]:
                    S.send_message(get_db(), m_["id"], "note", tr(m_["lang"], "Message from your instructor %s:") % g.user["name"] + " " + body)
            audit(g.user["id"], "teacher_message", str(gid))
            commit()
            flash_(tr(g.lang, "Message sent."))
        return redirect(url_for("teacher_group" if g.user["role"] == "teacher" else "admin_group", gid=gid))

    @app.route("/teacher/attendance/<int:sid>", methods=["POST"])
    @need("teacher", "admin")
    def save_att(sid):
        s, gr = my_session(sid)
        marks = {k[2:]: v for k, v in request.form.items() if k.startswith("m_")}
        S.save_attendance(get_db(), sid, marks, g.user["id"])
        audit(g.user["id"], "attendance_saved", str(sid))
        commit()
        flash_(tr(g.lang, "Attendance saved."))
        return redirect(url_for("teacher_group" if g.user["role"] == "teacher" else "admin_group", gid=s["group_id"], session=sid))

    @app.route("/teacher/session/<int:sid>/cancel", methods=["POST"])
    @need("admin", "supervisor", "ops")
    def session_cancel(sid):
        s_, gr = my_session(sid)
        try:
            r = S.cancel_group_session(get_db(), sid, request.form.get("reason", ""), g.user["id"])
            audit(g.user["id"], "session_cancelled", "%s %s->%s" % (sid, r["from"], r["to"]))
            commit()
            flash_(tr(g.lang, "Session %s moved from %s to %s, and %s lectures moved with it.") % (s_["number"], r["from"], r["to"], len(r["moved"])))
        except ValueError as e:
            get_db().rollback()
            flash_(tr(g.lang, str(e)), "err")
        return redirect(url_for("teacher_group" if g.user["role"] == "teacher" else "admin_group", gid=gr["id"], session=sid))

    @app.route("/teacher/session/<int:sid>/hold", methods=["POST"])
    @need("admin", "supervisor", "ops")
    def session_hold(sid):
        s_, gr = my_session(sid)
        try:
            S.hold_session(get_db(), sid, g.user["id"])
            audit(g.user["id"], "session_held", str(sid))
            commit()
            flash_(tr(g.lang, "The session is on hold: it is out of everyone's schedule until you defer it or compensate it."))
        except ValueError as e:
            get_db().rollback()
            flash_(tr(g.lang, str(e)), "err")
        return redirect(url_for("teacher_group" if g.user["role"] == "teacher" else "admin_group", gid=gr["id"], session=sid))

    @app.route("/teacher/session/<int:sid>/release", methods=["POST"])
    @need("admin", "supervisor", "ops")
    def session_release(sid):
        s_, gr = my_session(sid)
        try:
            S.release_session(get_db(), sid, g.user["id"])
            audit(g.user["id"], "session_released", str(sid))
            commit()
            flash_(tr(g.lang, "The session is back in its place."))
        except ValueError as e:
            get_db().rollback()
            flash_(tr(g.lang, str(e)), "err")
        return redirect(url_for("teacher_group" if g.user["role"] == "teacher" else "admin_group", gid=gr["id"], session=sid))

    @app.route("/teacher/session/<int:sid>/compensate", methods=["POST"])
    @need("admin", "supervisor", "ops")
    def session_compensate(sid):
        s_, gr = my_session(sid)
        f = request.form
        try:
            r = S.compensate_session(get_db(), sid, f.get("date", ""), f.get("start_time", ""), f.get("end_time", ""), g.user["id"])
            audit(g.user["id"], "session_compensated", "%s %s->%s" % (sid, r["from"], r["to"]))
            commit()
            flash_(tr(g.lang, "Compensated: this lecture only moved to %s. The rest of the schedule and the numbering stay as they are.") % r["to"])
        except ValueError as e:
            get_db().rollback()
            flash_(tr(g.lang, str(e)), "err")
        return redirect(url_for("teacher_group" if g.user["role"] == "teacher" else "admin_group", gid=gr["id"], session=sid))

    @app.route("/teacher/session/<int:sid>/student-off", methods=["POST"])
    @need("admin", "supervisor", "ops")
    def session_student_off(sid):
        s_, gr = my_session(sid)
        try:
            r = S.cancel_student_session(get_db(), sid, to_int(request.form.get("student_id")), request.form.get("reason", ""), g.user["id"])
            audit(g.user["id"], "session_student_off", "%s %s" % (sid, r["makeup_id"]))
            commit()
            flash_(tr(g.lang, "Saved. A make-up session is booked after the last lecture."))
        except (ValueError, TypeError) as e:
            get_db().rollback()
            flash_(tr(g.lang, str(e)), "err")
        return redirect(url_for("teacher_group" if g.user["role"] == "teacher" else "admin_group", gid=gr["id"], session=sid))

    @app.route("/teacher/cancel/<int:cid>/undo", methods=["POST"])
    @need("admin", "supervisor", "ops")
    def session_undo_cancel(cid):
        c = q("SELECT * FROM session_cancellations WHERE id=?", (cid,), one=True)
        if not c:
            abort(404)
        gr = q("SELECT * FROM groups WHERE id=?", (c["group_id"],), one=True)
        if g.user["role"] == "teacher" and gr["teacher_id"] != g.user["id"]:
            abort(403)
        try:
            S.undo_group_cancellation(get_db(), cid, g.user["id"])
            audit(g.user["id"], "session_cancel_undone", str(cid))
            commit()
            flash_(tr(g.lang, "Undone: the session is back on %s.") % c["from_date"])
        except ValueError as e:
            get_db().rollback()
            flash_(tr(g.lang, str(e)), "err")
        return redirect(url_for("teacher_group" if g.user["role"] == "teacher" else "admin_group", gid=gr["id"]))

    @app.route("/teacher/makeup/<int:mid>", methods=["POST"])
    @need("teacher", "admin")
    def makeup_action(mid):
        mk = q("SELECT * FROM makeups WHERE id=?", (mid,), one=True)
        if not mk:
            abort(404)
        gr = q("SELECT * FROM groups WHERE id=?", (mk["group_id"],), one=True)
        if g.user["role"] == "teacher" and gr["teacher_id"] != g.user["id"]:
            abort(403)
        try:
            S.set_makeup(get_db(), mid, request.form.get("action", ""), request.form.get("date") or None, g.user["id"])
            commit()
            flash_(tr(g.lang, "Saved."))
        except ValueError as e:
            get_db().rollback()
            flash_(tr(g.lang, str(e)), "err")
        return redirect(url_for("teacher_group" if g.user["role"] == "teacher" else "admin_group", gid=mk["group_id"]))

    @app.route("/teacher/session/<int:sid>/meeting", methods=["POST"])
    @need("teacher", "admin")
    def session_meeting(sid):
        s, gr = my_session(sid)
        try:
            join, start = S.start_session_meeting(get_db(), sid, g.user["id"], request.form.get("link", ""))
            commit()
            flash_(tr(g.lang, "The meeting link was sent to all students in the group."))
            return redirect(start) if request.form.get("open") else redirect(url_for("teacher_group" if g.user["role"] == "teacher" else "admin_group", gid=gr["id"], session=sid))
        except ValueError as e:
            get_db().rollback()
            flash_(tr(g.lang, str(e)), "err")
        return redirect(url_for("teacher_group" if g.user["role"] == "teacher" else "admin_group", gid=gr["id"], session=sid))

    @app.route("/teacher/session/<int:sid>/exam", methods=["POST"])
    @need("teacher", "admin")
    def session_exam_release(sid):
        s, gr = my_session(sid)
        try:
            if s["kind"] != "exam":
                raise ValueError("This session is not the level exam.")
            S.release_exam(get_db(), sid, g.user["id"])
            commit()
            flash_(tr(g.lang, "The exam link was sent to all students in the group."))
        except ValueError as e:
            get_db().rollback()
            flash_(tr(g.lang, str(e)), "err")
        return redirect(url_for("teacher_group" if g.user["role"] == "teacher" else "admin_group", gid=gr["id"], session=sid))

    @app.route("/teacher/session/<int:sid>/final", methods=["POST"])
    @need("teacher", "admin")
    def session_final_marks(sid):
        """The four parts the instructor types on the final exam. Absence and the written test are computed."""
        s_, gr = my_session(sid)
        from . import r3 as _r3
        _r3.save_score_sheet(get_db(), gr["id"], g.user["id"], request.form)
        audit(g.user["id"], "scores_saved", str(gr["id"]))
        commit()
        flash_(tr(g.lang, "Saved."))
        return redirect(url_for("teacher_group" if g.user["role"] == "teacher" else "admin_group", gid=gr["id"], session=sid))

    @app.route("/teacher/today")
    @need("teacher")
    def teacher_today():
        """The instructor's day: what he teaches, in order, and what is still on him."""
        db = get_db()
        day = S.today().isoformat()
        items = []
        for r in q("""SELECT s.id, s.start_time, s.end_time, s.number, g.id gid, g.name gname, g.mode, g.online_link
                      FROM sessions s JOIN groups g ON g.id=s.group_id
                      WHERE g.teacher_id=? AND s.date=? AND s.status!='cancelled' AND s.on_hold=0""",
                   (g.user["id"], day), db=db):
            items.append({"kind": "group", "start": r["start_time"], "end": r["end_time"], "title": r["gname"],
                          "mode": r["mode"], "gid": r["gid"], "sid": r["id"], "link": r["online_link"] or "",
                          "who": "", "number": r["number"]})
        for r in q("""SELECT * FROM trial_sessions WHERE teacher_id=? AND date=? AND status='scheduled'""",
                   (g.user["id"], day), db=db):
            items.append({"kind": "trial", "start": r["start_time"], "end": r["end_time"],
                          "title": r["note"] or "", "mode": r["mode"], "gid": None, "sid": r["id"],
                          "link": r["online_link"] or "", "who": "", "number": 0})
        for r in q("""SELECT p.*, u.name sname FROM private_sessions p JOIN users u ON u.id=p.student_id
                      WHERE p.teacher_id=? AND p.date=? AND p.status='scheduled'""",
                   (g.user["id"], day), db=db):
            items.append({"kind": "private", "start": r["start_time"], "end": r["end_time"], "title": r["sname"],
                          "mode": r["mode"], "gid": None, "sid": r["id"], "link": r["location"] or "",
                          "who": r["sname"], "number": 0})
        items.sort(key=lambda x: x["start"] or "")
        # what he taught in the last week and has not put a material on the group for yet
        due = q("""SELECT s.id, s.date, s.number, g.id gid, g.name gname FROM sessions s JOIN groups g ON g.id=s.group_id
                   WHERE g.teacher_id=? AND s.date<=? AND s.date>=? AND s.status='held'
                     AND NOT EXISTS (SELECT 1 FROM materials m WHERE m.group_id=g.id AND substr(m.created_at,1,10)>=s.date)
                   ORDER BY s.date DESC LIMIT 12""",
                (g.user["id"], day, (S.today() - timedelta(days=7)).isoformat()), db=db)
        return render_template("teacher/today.html", day=day, items=items, due=due)

    @app.route("/teacher/schedule")
    @need("teacher")
    def teacher_schedule():
        start = S.today() - timedelta(days=S.today().weekday())
        off = to_int(request.args.get("w"))
        start = start + timedelta(weeks=off)
        days = []
        for i in range(7):
            d = start + timedelta(days=i)
            items = [dict(kind="group", title=r["gname"], start=r["start_time"], end=r["end_time"], mode=r["mode"], gid=r["group_id"]) for r in
                     q("""SELECT s.*, g.name gname, g.mode FROM sessions s JOIN groups g ON g.id=s.group_id WHERE g.teacher_id=? AND s.date=? AND s.status!='cancelled' AND s.on_hold=0""", (g.user["id"], d.isoformat()))]
            items += [dict(kind="trial", oid=r["id"], link=r["online_link"] or "", title=r["note"] or "", start=r["start_time"], end=r["end_time"], mode=r["mode"], location=r["location"]) for r in
                      q("SELECT * FROM trial_sessions WHERE teacher_id=? AND date=? AND status='scheduled'", (g.user["id"], d.isoformat()))]
            items += [dict(kind="private", oid=r["id"], link=(r["location"] or "") if r["mode"] == "online" else "", title=r["sname"], start=r["start_time"], end=r["end_time"], mode=r["mode"], location=r["location"]) for r in
                      q("""SELECT p.*, u.name sname FROM private_sessions p JOIN users u ON u.id=p.student_id WHERE p.teacher_id=? AND p.date=? AND p.status='scheduled'""", (g.user["id"], d.isoformat()))]
            days.append((d, sorted(items, key=lambda x: x["start"])))
        return render_template("teacher/schedule.html", days=days, off=off)

    @app.route("/teacher/link/<kind>/<int:oid>", methods=["POST"])
    @need("teacher", "admin")
    def teacher_set_link(kind, oid):
        """The instructor gives the class, so the instructor puts the link on it. Saving it tells the students."""
        link = clean(request.form.get("link"), 300)
        if link and not link.startswith(("http://", "https://")):
            flash_(tr(g.lang, "Paste the link starting with http."), "err")
            return redirect(url_for("teacher_schedule"))
        db_ = get_db()
        note = (" " + tr(g.lang, "Join here:") + " " + link) if link else ""
        if kind == "trial":
            s_ = q("SELECT * FROM trial_sessions WHERE id=? AND teacher_id=?", (oid, g.user["id"]), one=True)
            if not s_ or s_["mode"] != "online":
                abort(404)
            ex("UPDATE trial_sessions SET online_link=? WHERE id=?", (link, oid))
            for r in q("SELECT student_id FROM trial_requests WHERE session_id=? AND status='scheduled'", (oid,)):
                S.send_message(db_, r["student_id"], "trial_link",
                               "Your free trial lecture is set: %s, %s–%s (%s).%s",
                               args=(s_["date"], s_["start_time"], s_["end_time"], tr(g.lang, "Online"), note),
                               link="/student/trial")
        elif kind == "private":
            p_ = q("SELECT * FROM private_sessions WHERE id=? AND teacher_id=?", (oid, g.user["id"]), one=True)
            if not p_ or p_["mode"] != "online":
                abort(404)
            ex("UPDATE private_sessions SET location=? WHERE id=?", (link, oid))
            if link:
                S.send_message(db_, p_["student_id"], "compensatory",
                               "Your compensatory lecture is set: %s, %s–%s (%s).%s",
                               args=(p_["date"], p_["start_time"], p_["end_time"], tr(g.lang, "Online"), note),
                               link="/student/schedule")
        else:
            abort(404)
        commit()
        audit(g.user["id"], "session_link_set", "%s %s" % (kind, oid))
        flash_(tr(g.lang, "Saved."))
        return redirect(url_for("teacher_schedule"))

    @app.route("/teacher/materials")
    @need("teacher")
    def teacher_materials():
        return render_template("teacher/materials.html", rows=q("""SELECT m.*, g.name gname FROM materials m JOIN groups g ON g.id=m.group_id
                                                                    WHERE g.teacher_id=? ORDER BY m.created_at DESC""", (g.user["id"],)))

    # ======================= STUDENT =======================
    def my_enrollment():
        return q("""SELECT e.*, l.number lnum, l.lectures, l.price, g.name gname, g.days, g.start_time, g.end_time, g.mode, g.location, g.online_link,
                    g.status gstatus, g.course_type, t.name tname FROM enrollments e JOIN levels l ON l.id=e.level_id LEFT JOIN groups g ON g.id=e.group_id
                    LEFT JOIN users t ON t.id=g.teacher_id WHERE e.student_id=? AND e.status IN ('active','waitlist','pending_payment')
                    ORDER BY e.status='active' DESC, e.id DESC LIMIT 1""", (g.user["id"],), one=True)

    @app.route("/student")
    @need("student")
    def student_course():
        audit(g.user["id"], "viewed_course")
        commit()
        e = my_enrollment()
        st = q("SELECT s.*, l.number lnum FROM students s LEFT JOIN levels l ON l.id=s.level_id WHERE user_id=?", (g.user["id"],), one=True)
        att = nxt = live = exam = None
        if e and e["group_id"]:
            att = S.attendance_stats(get_db(), g.user["id"], e["group_id"])
            nxt = q("SELECT * FROM sessions WHERE group_id=? AND status='scheduled' AND date>=? ORDER BY date, number LIMIT 1", (e["group_id"], S.today().isoformat()), one=True)
            live = q("SELECT * FROM sessions WHERE group_id=? AND join_url!='' AND date=? ORDER BY number DESC LIMIT 1", (e["group_id"], S.today().isoformat()), one=True)
            exam = q("""SELECT s.*, (SELECT 1 FROM exam_attempts a WHERE a.session_id=s.id AND a.student_id=?) done FROM sessions s
                        WHERE s.group_id=? AND s.exam_released_at IS NOT NULL ORDER BY s.number DESC LIMIT 1""", (g.user["id"], e["group_id"]), one=True)
        new_mat = q("""SELECT m.title FROM materials m JOIN enrollments en ON en.group_id=m.group_id AND en.student_id=? AND en.status='active'
                       WHERE m.created_at>=datetime('now','-3 days') ORDER BY m.created_at DESC LIMIT 3""", (g.user["id"],))
        from . import r3 as _r3
        sess = q("SELECT * FROM sessions WHERE group_id=? ORDER BY number DESC LIMIT 12", (e["group_id"],)) if e and e["group_id"] else []
        certs = []
        if e and e["group_id"]:
            _sh = _r3.sheet(get_db(), g.user["id"], e["group_id"])
            if _sh["passed"]:
                certs.append(dict(gid=e["group_id"], gname=e["gname"], letter=_sh["letter"], total=_sh["total"]))
        my_rating = q("SELECT * FROM instructor_ratings WHERE student_id=? AND group_id=?", (g.user["id"], e["group_id"]), one=True) if e and e["group_id"] else None
        money_ = None
        if e:
            _m = S.enrollment_money(get_db(), e["id"])
            _open = [i for i in S.installments_for(get_db(), e["id"]) if i["state"] in ("late", "due")]
            money_ = dict(_m, next_due=(_open[0]["due_date"] if _open else ""))
        consent_row = q("SELECT * FROM consents WHERE user_id=? ORDER BY id DESC LIMIT 1", (g.user["id"],), one=True)
        from . import feedback as _fb
        return render_template("student/course.html", e=e, st=st, att=att, nxt=nxt, live=live, exam=exam, new_mat=new_mat, sess=sess, certs=certs, my_rating=my_rating,
                               fb_pending=_fb.pending_for(get_db(), g.user["id"]),
                               makeups=S.student_makeups(get_db(), g.user["id"]) if e else [],
                               money=money_,
                               left=max(0, (e["lectures"] if e else 0) - ((att or {}).get("present") or 0)),
                               pay=S.payment_state(get_db(), e["id"]) if e else None,
                               attempt=S.placement_attempt_for(get_db(), g.user["id"]), result=_sh if e and e["group_id"] else None,
                               held=S.held_count(get_db(), e["group_id"]) if e and e["group_id"] else 0,
                               consent=consent_row)

    @app.route("/student/exam/<int:sid>", methods=["GET", "POST"])
    @need("student")
    def student_exam(sid):
        s = q("SELECT * FROM sessions WHERE id=?", (sid,), one=True)
        if not s or not q("SELECT 1 FROM enrollments WHERE student_id=? AND group_id=? AND status IN ('active','completed')", (g.user["id"], s["group_id"] if s else 0), one=True):
            abort(403)
        gr = q("SELECT g.*, l.number lnum FROM groups g JOIN levels l ON l.id=g.level_id WHERE g.id=?", (s["group_id"],), one=True)
        exam = S.exam_for_level(get_db(), gr["level_id"])
        done = q("SELECT * FROM exam_attempts WHERE session_id=? AND student_id=?", (sid, g.user["id"]), one=True)
        if not s["exam_released_at"] or not exam:
            return render_template("student/exam.html", g_=gr, s=s, exam=None, qs=[], done=None)
        qs = S.exam_questions(get_db(), exam["id"])
        if request.method == "POST" and not done:
            answers = {str(x["id"]): request.form.get("q%d" % x["id"], "")[:4000] for x in qs}
            try:
                S.submit_exam(get_db(), sid, g.user["id"], answers)
                commit()
                flash_(tr(g.lang, "Your exam was submitted. Your instructor will share the result."))
            except ValueError as e:
                get_db().rollback()
                flash_(tr(g.lang, str(e)), "err")
            return redirect(url_for("student_exam", sid=sid))
        return render_template("student/exam.html", g_=gr, s=s, exam=exam, qs=qs, done=done)

    @app.route("/student/schedule")
    @need("student")
    def student_schedule():
        sessions = q("""SELECT s.*, g.name gname, g.mode, g.location, t.name tname FROM sessions s JOIN groups g ON g.id=s.group_id
                        JOIN enrollments e ON e.group_id=g.id AND e.student_id=? AND e.status='active' LEFT JOIN users t ON t.id=g.teacher_id
                        WHERE s.status!='cancelled' AND s.on_hold=0 ORDER BY s.date""", (g.user["id"],))
        priv = q("SELECT p.*, t.name tname FROM private_sessions p JOIN users t ON t.id=p.teacher_id WHERE p.student_id=? AND p.status='scheduled' ORDER BY p.date", (g.user["id"],))
        return render_template("student/schedule.html", sessions=sessions, priv=priv)

    @app.route("/student/materials")
    @need("student")
    def student_materials():
        rows = q("""SELECT m.*, g.name gname FROM materials m JOIN groups g ON g.id=m.group_id JOIN enrollments e ON e.group_id=m.group_id AND e.student_id=? AND e.status IN ('active','completed')
                    ORDER BY m.created_at DESC""", (g.user["id"],))
        return render_template("student/materials.html", rows=rows)

    @app.route("/student/payments", methods=["GET", "POST"])
    @need("student")
    def student_payments():
        db = get_db()
        if request.method == "POST":
            # money claims are checked by a person later, so a flood of them is work for someone: ten an hour is
            # already more than a real student ever needs
            if not throttle("pay:%s" % g.user["id"], 10, 3600, db=db):
                flash_(tr(g.lang, "You sent a lot of payment notices in the last hour. Try again later."), "err")
                return redirect(url_for("student_payments"))
            f = request.form
            e = q("SELECT * FROM enrollments WHERE id=? AND student_id=?", (to_int(f.get("eid")), g.user["id"]), one=True)
            try:
                if not e:
                    raise ValueError("Choose a level.")
                proof = save_upload(request.files.get("proof"), PROOF_EXT, "p", max_mb=5)
                if not proof:
                    raise ValueError("Attach the transfer screenshot.")
                lvl = q("SELECT price FROM levels WHERE id=?", (e["level_id"],), one=True)
                S.add_payment(db, g.user["id"], e["id"], to_int(f.get("amount"), lvl["price"]), f.get("method", ""), "pending",
                              clean(f.get("reference"), 80), proof, channel="online")
                commit()
                flash_(tr(g.lang, "Sent. The academy will review your payment."))
            except ValueError as ex_:
                db.rollback()
                flash_(tr(g.lang, str(ex_)), "err")
            return redirect(url_for("student_payments"))
        enr = []
        for e in q("SELECT e.*, l.number lnum, l.price FROM enrollments e JOIN levels l ON l.id=e.level_id WHERE e.student_id=? AND e.status!='dropped' ORDER BY e.id DESC", (g.user["id"],)):
            d = dict(e)
            d["pay"] = S.payment_state(db, e["id"])
            enr.append(d)
        return render_template("student/payments.html", enr=enr,
                               refunds=q("""SELECT * FROM refunds WHERE student_id=? ORDER BY date DESC, id DESC""",
                                         (g.user["id"],)),
                               pays=q("SELECT p.*, l.number lnum FROM payments p LEFT JOIN enrollments e ON e.id=p.enrollment_id LEFT JOIN levels l ON l.id=e.level_id WHERE p.student_id=? ORDER BY p.id DESC", (g.user["id"],)))

    from . import r3
    r3.register_r3(app, SimpleNamespace(need=need, clean=clean, to_int=to_int, flash_=flash_, commit=commit, save_upload=save_upload))
    from . import supervisor
    supervisor.register_supervisor(app, SimpleNamespace(need=need, clean=clean, to_int=to_int, flash_=flash_,
                                                         commit=commit, note_visible=note_visible))
    from . import export
    export.register_export(app, SimpleNamespace(need=need, flash_=flash_, tr=tr))
    from . import finance
    finance.register_finance(app, SimpleNamespace(need=need, commit=commit, flash_=flash_, to_int=to_int, clean=clean,
                                                   chosen_year=chosen_year))
    from . import sales as _sales
    from . import audit as _audit
    from . import prices as _prices
    _sales.register_sales(app, SimpleNamespace(need=need, commit=commit, flash_=flash_, to_int=to_int, clean=clean, tr=tr))
    from . import hr as _hr
    _prices.register_prices(app, SimpleNamespace(need=need, commit=commit, flash_=flash_, to_int=to_int, clean=clean, tr=tr))
    _audit.register_audit(app, SimpleNamespace(need=need, commit=commit, flash_=flash_, to_int=to_int, clean=clean, tr=tr))
    _today.register_today(app, SimpleNamespace(need=need, get_db=get_db, flash_=flash_, tr=tr, clean=clean, to_int=to_int))
    _reset.register_reset(app, SimpleNamespace(need=need, get_db=get_db, flash_=flash_, tr=tr, clean=clean, to_int=to_int))
    _hr.register_hr(app, SimpleNamespace(need=need, commit=commit, flash_=flash_, to_int=to_int, clean=clean, tr=tr,
                                        save_upload=save_upload, new_password=new_password))
    from . import docs as _docs
    _docs.register_docs(app, SimpleNamespace(need=need, commit=commit, flash_=flash_, to_int=to_int, clean=clean, tr=tr))
    from . import feedback as _feedback
    _feedback.register_feedback(app, SimpleNamespace(need=need, commit=commit, flash_=flash_, to_int=to_int,
                                                     clean=clean, tr=tr))
    from . import team as _team
    _team.register_team(app, SimpleNamespace(need=need, commit=commit, flash_=flash_, to_int=to_int, clean=clean, tr=tr))
