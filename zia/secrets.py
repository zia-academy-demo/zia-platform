"""Secrets at rest.

The Zoom and WhatsApp credentials sit in the settings table, which is a file on the host's disk. Encrypting them does
not make the disk safe, it makes a copy of the database useless on its own: the key is not in the database, it is in
the host's environment (ZIA_ENC_KEY) or in a key file outside the repository. So a database that leaks, or a backup
someone downloads, carries no usable credential.

Only the standard library is used, so nothing has to be installed on the server. The construction is HMAC-SHA256 in
counter mode over a random nonce, plus an HMAC tag over the ciphertext: the same key encrypts, decrypts and proves the
value was not edited.
"""
import base64
import hashlib
import hmac
import os

PREFIX = "enc:v1:"
KEY_FILE = os.environ.get("ZIA_ENC_KEY_FILE", "/home/ziaacademy/.zia-enc-key")


def _key():
    """32 bytes from the environment, or from a key file the host keeps outside the repository."""
    raw = os.environ.get("ZIA_ENC_KEY", "")
    if raw:
        try:
            b = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
            if len(b) >= 32:
                return b[:32]
        except Exception:
            pass
        return hashlib.sha256(raw.encode("utf-8")).digest()
    try:
        with open(KEY_FILE, "rb") as fh:
            b = fh.read().strip()
        if len(b) >= 32:
            return b[:32]
    except OSError:
        pass
    # last resort: the app's own secret key, which already lives outside the repository and outside the database
    for path in (os.path.join(os.environ.get("ZIA_DATA", "/home/ziaacademy/zia-data"), "secret.key"),):
        try:
            with open(path, "rb") as fh:
                seed = fh.read().strip()
            if seed:
                return hmac.new(seed, b"zia-secrets-v1", hashlib.sha256).digest()
        except OSError:
            pass
    return b""


def available():
    """True when there is a key. Without one, secrets are stored as they were: the app never breaks over this."""
    return bool(_key())


def _stream(key, nonce, n):
    out, counter = b"", 0
    while len(out) < n:
        out += hmac.new(key, nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest()
        counter += 1
    return out[:n]


def encrypt(plain):
    """A value with its own nonce and tag. Anything unreadable stays as it was, so a key change never locks the app."""
    if not plain or str(plain).startswith(PREFIX):
        return plain
    key = _key()
    if not key:
        return plain
    data = str(plain).encode("utf-8")
    nonce = os.urandom(16)
    ct = bytes(a ^ b for a, b in zip(data, _stream(key, nonce, len(data))))
    tag = hmac.new(key, nonce + ct, hashlib.sha256).digest()[:16]
    return PREFIX + base64.urlsafe_b64encode(nonce + ct + tag).decode("ascii")


def decrypt(value):
    """The plain value, or the stored value untouched when it was never encrypted or the key cannot read it."""
    if not value or not str(value).startswith(PREFIX):
        return value
    key = _key()
    if not key:
        return ""
    try:
        raw = base64.urlsafe_b64decode(str(value)[len(PREFIX):].encode("ascii"))
        nonce, ct, tag = raw[:16], raw[16:-16], raw[-16:]
        if not hmac.compare_digest(tag, hmac.new(key, nonce + ct, hashlib.sha256).digest()[:16]):
            return ""
        return bytes(a ^ b for a, b in zip(ct, _stream(key, nonce, len(ct)))).decode("utf-8")
    except Exception:
        return ""


# the settings that hold a credential rather than a preference
SECRET_KEYS = ("zoom_client_secret", "zoom_account_id", "zoom_client_id", "whatsapp_token")


def get_setting(key, default="", db=None):
    from .db import get_setting as _get
    v = _get(key, default, db=db)
    return decrypt(v) if key in SECRET_KEYS else v


def set_setting(key, value, db=None):
    from .db import set_setting as _set
    _set(key, encrypt(value) if key in SECRET_KEYS else value, db=db)
