"""The eight settings screens belong to the owner alone.

His order, 30 Dec: the supervisor seat and the admin seat carry no levels settings, no offers and prices,
no home tracker questions, no final exam questions, no placement exam questions, no copy of the movement
log, no error log and no permissions matrix, in any menu. The owner keeps all eight.
"""
import os
import re
import sys

import pytest
from werkzeug.security import generate_password_hash

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import demo_data  # noqa: F401  (sets the copy of the data the app runs on)
from zia.app import create_app, HOME
from zia.db import connect, ex

EIGHT = {
    "/admin/levels", "/admin/offers", "/admin/quiz", "/admin/exams",
    "/admin/placement/questions", "/admin/export", "/admin/errors", "/team/permissions",
}


def sign_in(role, tmp_path, monkeypatch):
    monkeypatch.setenv("ZIA_DATA", str(tmp_path))
    app = create_app({"TESTING": True, "SCHEDULER": False})
    db = connect(app.config["DATABASE"])
    ex("INSERT INTO users(name,email,role,password_hash) VALUES(?,?,?,?)",
       ("Seat Test", "%s@example.com" % role, role, generate_password_hash("Passw0rd123")), db=db)
    db.commit()
    db.close()
    c = app.test_client()
    tok = re.search(r'name="_csrf" value="([^"]+)"', c.get("/login").get_data(as_text=True)).group(1)
    c.post("/login", data={"email": "%s@example.com" % role, "password": "Passw0rd123", "_csrf": tok},
           follow_redirects=True)
    return c


def menu(c):
    from flask import url_for
    html = c.get("/" + "", follow_redirects=True).get_data(as_text=True)
    m = re.search(r"<nav>(.*?)</nav>", html, re.S)
    assert m, "the page carries no menu"
    return {re.sub(r"\?.*$", "", href) for href in re.findall(r'<a href="([^"]+)"', m.group(1))}


@pytest.mark.parametrize("role", ["supervisor", "admin"])
def test_staff_seat_menu_carries_none_of_the_eight(tmp_path, monkeypatch, role):
    app = create_app({"TESTING": True, "SCHEDULER": False})
    with app.test_request_context():
        from flask import url_for
        eight = {url_for(e) for e in (
            "admin_levels", "admin_offers", "admin_quiz", "admin_exams", "admin_placement_questions",
            "admin_export", "admin_errors", "team_permissions")}
    c = sign_in(role, tmp_path, monkeypatch)
    hrefs = menu(c)
    assert not (hrefs & eight), "the %s menu still carries %s" % (role, sorted(hrefs & eight))


@pytest.mark.parametrize("role", ["supervisor", "admin"])
def test_staff_seat_is_refused_the_pages_themselves(tmp_path, monkeypatch, role):
    c = sign_in(role, tmp_path, monkeypatch)
    for url in sorted(EIGHT):
        r = c.get(url)
        assert r.status_code == 403, "%s reached %s (%s)" % (role, url, r.status_code)


def test_the_owner_keeps_all_eight(tmp_path, monkeypatch):
    c = sign_in("owner", tmp_path, monkeypatch)
    for url in sorted(EIGHT):
        r = c.get(url)
        assert r.status_code in (200, 302), "the owner lost %s (%s)" % (url, r.status_code)


def test_the_operations_dashboard_is_the_owners_alone(tmp_path, monkeypatch):
    """His order, 30 Dec: the operations dashboard leaves every seat but the owner's."""
    for role in ("ops", "admin", "supervisor", "accountant", "teacher", "student"):
        c = sign_in(role, tmp_path, monkeypatch)
        r = c.get("/ops/dashboard")
        assert r.status_code == 403, "%s reached the operations dashboard (%s)" % (role, r.status_code)
        hrefs = menu(c)
        assert "/ops/dashboard" not in hrefs, "the %s menu still carries the operations dashboard" % role
    owner = sign_in("owner", tmp_path, monkeypatch)
    assert owner.get("/ops/dashboard").status_code == 200


def test_the_operations_seat_lands_on_a_page_it_may_open(tmp_path, monkeypatch):
    """Taking the dashboard away must not leave the operations seat landing on a refusal."""
    c = sign_in("ops", tmp_path, monkeypatch)
    r = c.get("/", follow_redirects=True)
    assert r.status_code == 200
    assert "/ops/dashboard" not in r.request.path


DEPARTMENTS = ["admin", "supervisor", "ops", "accountant"]


@pytest.mark.parametrize("dept", DEPARTMENTS)
def test_a_department_preview_shows_that_departments_own_menu(tmp_path, monkeypatch, dept):
    """His order, 30 Dec: choosing a department shows that department's menu, not the owner's."""
    owner = sign_in("owner", tmp_path, monkeypatch)
    owner.get("/switch/" + dept)
    preview = menu(owner)
    assert preview, "the preview of %s is empty" % dept
    assert not (preview & EIGHT), "the %s preview still carries %s" % (dept, sorted(preview & EIGHT))
    assert "/ops/dashboard" not in preview, "the %s preview still carries the operations dashboard" % dept
    seat = menu(sign_in(dept, tmp_path, monkeypatch))
    assert preview == seat, "%s preview differs from the %s seat: %s" % (dept, dept, sorted(preview ^ seat))


def test_everything_still_shows_the_owner_everything(tmp_path, monkeypatch):
    """His order, 30 Dec: the owner's own view keeps all eight and the dashboard."""
    owner = sign_in("owner", tmp_path, monkeypatch)
    owner.get("/switch/all")
    hrefs = menu(owner)
    missing = EIGHT - hrefs
    assert not missing, "the owner lost %s in Everything" % sorted(missing)
    assert "/ops/dashboard" in hrefs
