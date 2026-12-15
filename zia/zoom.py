"""Zoom Server-to-Server OAuth app (works with a Zoom Pro/Premium account). Credentials are entered by the owners in
Admin > Integrations; nothing is stored in the code. Until they are entered, instructors paste a meeting link instead."""
import base64
import json
import urllib.parse
import urllib.request

from .secrets import get_setting


def configured(db):
    return all(get_setting(k, "", db=db) for k in ("zoom_account_id", "zoom_client_id", "zoom_client_secret"))


def _http(req):
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode())


HTTP = _http  # tests replace this


def token(db):
    acc, cid, sec = (get_setting(k, "", db=db) for k in ("zoom_account_id", "zoom_client_id", "zoom_client_secret"))
    basic = base64.b64encode(("%s:%s" % (cid, sec)).encode()).decode()
    url = "https://zoom.us/oauth/token?" + urllib.parse.urlencode({"grant_type": "account_credentials", "account_id": acc})
    return HTTP(urllib.request.Request(url, data=b"", method="POST", headers={"Authorization": "Basic " + basic}))["access_token"]


def create_meeting(db, topic, start_iso, minutes=120):
    body = json.dumps({"topic": topic, "type": 2, "start_time": start_iso, "duration": minutes, "timezone": "Africa/Cairo",
                       "settings": {"join_before_host": False, "waiting_room": False}}).encode()
    req = urllib.request.Request("https://api.zoom.us/v2/users/me/meetings", data=body, method="POST",
                                 headers={"Authorization": "Bearer " + token(db), "Content-Type": "application/json"})
    d = HTTP(req)
    return d["join_url"], d["start_url"], str(d.get("id", ""))
