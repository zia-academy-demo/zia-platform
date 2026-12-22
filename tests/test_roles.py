"""Every role the users table allows must have a home page, and signing in must land on it."""
import os, re, sys
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import demo_data
from zia.app import create_app, HOME
from zia.db import connect, SCHEMA, ex
from werkzeug.security import generate_password_hash


def roles_from_schema():
    m = re.search(r"role TEXT NOT NULL CHECK\(role IN \(([^)]*)\)\)", SCHEMA)
    return re.findall(r"'([a-z_]+)'", m.group(1))


def test_every_schema_role_has_a_home():
    missing = [r for r in roles_from_schema() if r not in HOME]
    assert not missing, "roles with no home page: %s" % missing


def test_every_home_route_exists():
    app = create_app({"TESTING": True, "SCHEDULER": False})
    with app.test_request_context():
        from flask import url_for
        for role, ep in HOME.items():
            assert url_for(ep), role


@pytest.mark.parametrize("role", roles_from_schema())
def test_sign_in_lands_on_a_page(tmp_path, monkeypatch, role):
    monkeypatch.setenv("ZIA_DATA", str(tmp_path))
    app = create_app({"TESTING": True, "SCHEDULER": False})
    db = connect(app.config["DATABASE"])
    ex("INSERT INTO users(name,email,role,password_hash) VALUES(?,?,?,?)",
       ("Role Test", "%s@example.com" % role, role, generate_password_hash("Passw0rd123")), db=db)
    db.commit()
    db.close()
    c = app.test_client()
    tok = re.search(r'name="_csrf" value="([^"]+)"', c.get("/login").get_data(as_text=True)).group(1)
    r = c.post("/login", data={"email": "%s@example.com" % role, "password": "Passw0rd123", "_csrf": tok},
               follow_redirects=True)
    assert r.status_code == 200, (role, r.status_code)
