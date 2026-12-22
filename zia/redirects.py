"""Old addresses, and where each one lives now.

The site is moving onto a domain that has years of history. A move keeps that history only if every address the old
site answered keeps answering: a permanent redirect from the old path to the page that now owns it. Nothing here
invents a mapping — the map is read from the old site's own address list, and anything not in the map falls back to
one page the owner chooses rather than to a 404, because a 404 on an address Google knows is a lost ranking.
"""


def normalise(path):
    """One shape for every address: leading slash, no query, no trailing slash, lower case."""
    p = (path or "/").split("?")[0].split("#")[0].strip().lower()
    if not p.startswith("/"):
        p = "/" + p
    if len(p) > 1 and p.endswith("/"):
        p = p[:-1]
    return p


def lookup(db, path):
    """The new address for an old one, or None. Counts the hit so the owner can see which old addresses still matter."""
    from .db import q, ex
    key = normalise(path)
    row = q("SELECT to_path FROM redirects WHERE from_path=?", (key,), one=True, db=db)
    if not row:
        return None
    ex("UPDATE redirects SET hits=hits+1 WHERE from_path=?", (key,), db=db)
    return row["to_path"]


def add(db, from_path, to_path, note=""):
    from .db import ex
    key = normalise(from_path)
    if not key or key == "/":
        raise ValueError("An empty address cannot be mapped.")
    ex("""INSERT INTO redirects(from_path, to_path, note) VALUES(?,?,?)
          ON CONFLICT(from_path) DO UPDATE SET to_path=excluded.to_path, note=excluded.note""",
       (key, to_path or "/", (note or "")[:200]), db=db)
    return key


def add_many(db, text):
    """A pasted list, one address per line, as «old  new» or «old,new». Returns how many were added and which lines
    could not be read, so nothing is silently dropped."""
    added, bad = 0, []
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.replace(",", " ").replace("\t", " ").split()
        if len(parts) != 2:
            bad.append(raw)
            continue
        try:
            add(db, parts[0], parts[1])
            added += 1
        except ValueError:
            bad.append(raw)
    return added, bad


def rows(db):
    from .db import q
    return q("SELECT * FROM redirects ORDER BY hits DESC, from_path", db=db)
