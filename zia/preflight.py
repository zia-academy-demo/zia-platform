"""The launch check.

Run once after the domain points at the real host, and read it line by line: every line is a measurement against the
live site, not a code review. It answers the questions that only the real address can answer — is the canonical link
on the new host, is indexing switched on, does robots list the sitemap, does every sitemap URL answer, is the
structured data on one host, is the share image reachable, does plain http move to https, is HSTS there, and do the
error pages answer in Arabic.
"""
import json
import re
import urllib.error
import urllib.parse
import urllib.request


def _get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "ZiaPreflight/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode("utf-8", "replace")


def _host(url):
    try:
        return urllib.parse.urlparse(url).netloc.lower()
    except Exception:
        return ""


def run(base):
    """Returns a list of {name, ok, detail}. Nothing here writes anything: it only reads the public site."""
    base = (base or "").rstrip("/")
    host = _host(base)
    out = []

    def add(name, ok, detail=""):
        out.append({"name": name, "ok": bool(ok), "detail": detail})

    try:
        status, headers, body = _get(base + "/")
    except Exception as exc:
        add("the site answers", False, str(exc)[:200])
        return out
    add("the site answers", status == 200, "%s on %s" % (status, base))

    m = re.search(r'<link rel="canonical" href="([^"]+)"', body)
    add("canonical link is on this host", bool(m) and _host(m.group(1)) == host,
        m.group(1) if m else "no canonical link on the home page")

    alts = re.findall(r'<link rel="alternate" hreflang="([^"]+)" href="([^"]+)"', body)
    add("hreflang pair is on this host", len(alts) >= 2 and all(_host(h) == host for _a, h in alts),
        ", ".join(a for a, _h in alts) or "no hreflang links")

    robots = re.search(r'<meta name="robots" content="([^"]+)"', body)
    val = (robots.group(1) if robots else "")
    add("pages may be indexed", val.startswith("index"), val or "no robots meta tag")

    try:
        _s, _h, txt = _get(base + "/robots.txt")
        line = [l for l in txt.splitlines() if l.lower().startswith("sitemap:")]
        add("robots.txt lists the sitemap", bool(line) and _host(line[0].split(":", 1)[1].strip()) == host,
            line[0] if line else "no Sitemap line in robots.txt")
    except Exception as exc:
        add("robots.txt lists the sitemap", False, str(exc)[:160])

    urls = []
    try:
        _s, _h, xml = _get(base + "/sitemap.xml")
        urls = re.findall(r"<loc>([^<]+)</loc>", xml)
        bad = []
        for u in urls[:40]:
            st, _hh, _b = _get(u)
            if st != 200:
                bad.append("%s -> %s" % (u, st))
        add("every sitemap URL answers 200", bool(urls) and not bad,
            "%d URLs%s" % (len(urls), ("; " + "; ".join(bad[:3])) if bad else ""))
    except Exception as exc:
        add("every sitemap URL answers 200", False, str(exc)[:160])

    hosts = set(re.findall(r'"(?:@id|url|logo|image)":\s*"(https?://[^"]+)"', body))
    off = sorted({_host(h) for h in hosts if _host(h) and _host(h) != host})
    add("structured data names one host", not off, ", ".join(off) or "%d absolute URLs, all on %s" % (len(hosts), host))

    og = re.search(r'<meta property="og:image" content="([^"]+)"', body)
    if og and og.group(1).startswith("http"):
        st, _h2, _b2 = _get(og.group(1))
        add("the share image is reachable", st == 200 and _host(og.group(1)) == host, "%s -> %s" % (og.group(1), st))
    else:
        add("the share image is reachable", False, "og:image is missing or not absolute")

    try:
        plain = base.replace("https://", "http://", 1)
        req = urllib.request.Request(plain + "/", headers={"User-Agent": "ZiaPreflight/1.0"})
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        opener = urllib.request.build_opener(NoRedirect)
        try:
            r = opener.open(req, timeout=20)
            code, loc = r.status, r.headers.get("Location", "")
        except urllib.error.HTTPError as e:
            code, loc = e.code, e.headers.get("Location", "")
        add("plain http moves to https", code in (301, 302, 307, 308) and loc.startswith("https://"),
            "%s -> %s" % (code, loc or "no location"))
    except Exception as exc:
        add("plain http moves to https", False, str(exc)[:160])

    add("HSTS is sent", bool(headers.get("Strict-Transport-Security")), headers.get("Strict-Transport-Security") or "missing")

    st, _h3, body404 = _get(base + "/definitely-not-a-page")
    add("the 404 page answers in Arabic", st == 404 and "الصفحة مش موجودة" in body404, "%s" % st)

    return out


if __name__ == "__main__":
    import sys
    target = sys.argv[1] if len(sys.argv) > 1 else "https://ziaacademy-eg.com"
    rows = run(target)
    width = max(len(r["name"]) for r in rows) if rows else 10
    for r in rows:
        print("%-4s %-*s %s" % ("PASS" if r["ok"] else "FAIL", width, r["name"], r["detail"]))
    print("\n%d of %d passed" % (sum(1 for r in rows if r["ok"]), len(rows)))
