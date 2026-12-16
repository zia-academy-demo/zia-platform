"""Two-factor sign-in: a six-digit code from an app on the phone, on top of the password.

Off by default and off for everyone until the owner turns it on. An account that has not enrolled is never asked
for a code, and the switch alone never locks anybody out. The secret is stored encrypted with the same host key the
Zoom credentials use, and the recovery codes are stored hashed, each usable once.

No third-party library: a TOTP code is an HMAC over the half-minute counter, which the standard library does.
"""
import base64
import hashlib
import hmac
import secrets
import struct
import time
import urllib.parse

DIGITS = 6
STEP = 30
WINDOW = 1  # one step either side, so a slow phone still works
RECOVERY_COUNT = 8


def new_secret():
    """A fresh base32 secret, the form authenticator apps expect."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _code(secret, counter):
    key = base64.b32decode(secret + "=" * ((8 - len(secret) % 8) % 8))
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    off = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[off:off + 4])[0] & 0x7FFFFFFF
    return str(value % (10 ** DIGITS)).zfill(DIGITS)


def code_now(secret, at=None):
    return _code(secret, int((at or time.time()) // STEP))


def verify(secret, given, at=None):
    """True when the code matches the current half-minute or the one either side of it."""
    given = "".join(ch for ch in str(given or "") if ch.isdigit())
    if len(given) != DIGITS or not secret:
        return False
    now = int((at or time.time()) // STEP)
    for drift in range(-WINDOW, WINDOW + 1):
        if hmac.compare_digest(_code(secret, now + drift), given):
            return True
    return False


def otpauth_uri(secret, account, issuer="Zia Academy"):
    label = urllib.parse.quote("%s:%s" % (issuer, account))
    q = urllib.parse.urlencode({"secret": secret, "issuer": issuer, "algorithm": "SHA1",
                                "digits": DIGITS, "period": STEP})
    return "otpauth://totp/%s?%s" % (label, q)


def new_recovery_codes():
    return ["-".join(secrets.token_hex(2) for _ in range(2)) for _ in range(RECOVERY_COUNT)]


def hash_code(code):
    return hashlib.sha256(("zia-2fa:" + str(code).strip().lower().replace(" ", "")).encode()).hexdigest()


def take_recovery(stored, code):
    """Returns (remaining, used) where remaining is the stored list minus the code if it matched."""
    import json
    try:
        codes = json.loads(stored or "[]")
    except ValueError:
        codes = []
    h = hash_code(code)
    if h in codes:
        codes.remove(h)
        return json.dumps(codes), True
    return stored, False
