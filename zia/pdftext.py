# -*- coding: utf-8 -*-
"""Pure-Python text extraction for digital PDFs, no external libraries."""
import base64
import re
import zlib


def _decode_stream(dic, body):
    filters = re.findall(rb"/(ASCII85Decode|FlateDecode|ASCIIHexDecode|LZWDecode|RunLengthDecode|DCTDecode)", dic)
    for f in filters:
        try:
            if f == b"ASCII85Decode":
                b85 = body.strip()
                if b85.startswith(b"<~"):
                    b85 = b85[2:]
                if b85.endswith(b"~>"):
                    b85 = b85[:-2]
                body = base64.a85decode(b85, adobe=False, ignorechars=b" \t\r\n")
            elif f == b"FlateDecode":
                body = zlib.decompress(body)
            elif f == b"ASCIIHexDecode":
                h = re.sub(rb"[^0-9A-Fa-f]", b"", body)
                if len(h) % 2:
                    h += b"0"
                body = bytes.fromhex(h.decode())
            else:
                return b""
        except Exception:
            return b""
    return body


def _streams(raw):
    out = []
    for m in re.finditer(rb"stream\r?\n", raw):
        head = raw[:m.start()]
        i = head.rfind(b"<<")
        dic = head[i:] if i >= 0 else b""
        start = m.end()
        end = raw.find(b"endstream", start)
        if end < 0:
            continue
        body = raw[start:end]
        body = _decode_stream(dic, body)
        if body:
            out.append(body)
    return out


def _cmap(raw):
    """Every font keeps its own code->text map; merging them corrupts text, so keep them apart."""
    tables = []
    for s in _streams(raw):
        if b"beginbfchar" not in s and b"beginbfrange" not in s:
            continue
        table = {}
        for blk in re.findall(rb"beginbfchar(.*?)endbfchar", s, re.S):
            for src, dst in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", blk):
                try:
                    table[int(src, 16)] = bytes.fromhex(dst.decode()).decode("utf-16-be", "ignore")
                except Exception:
                    pass
        for blk in re.findall(rb"beginbfrange(.*?)endbfrange", s, re.S):
            # the array form: <lo> <hi> [<d1> <d2> ...] - one destination per code, in order
            for lo, hi, arr in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*\[(.*?)\]", blk, re.S):
                try:
                    a = int(lo, 16)
                    for i, dst in enumerate(re.findall(rb"<([0-9A-Fa-f]+)>", arr)):
                        table[a + i] = bytes.fromhex(dst.decode()).decode("utf-16-be", "ignore")
                except Exception:
                    pass
            for lo, hi, dst in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", blk):
                try:
                    a, b = int(lo, 16), int(hi, 16)
                    base = bytes.fromhex(dst.decode()).decode("utf-16-be", "ignore")
                    for k in range(a, min(b, a + 65535) + 1):
                        if base:
                            table[k] = base[:-1] + chr(ord(base[-1]) + (k - a))
                except Exception:
                    pass
        if table:
            tables.append(table)
    return tables


def _score(txt):
    """How much this looks like real text rather than a misread glyph stream."""
    good = bad = 0
    for ch in txt:
        o = ord(ch)
        if ch.isalpha() or ch.isdigit() or ch in _KEEP:
            good += 1
        elif o < 32 or 0xE000 <= o <= 0xF8FF or ch == "\ufffd":
            bad += 1
    return good - 3 * bad


def _unescape(s):
    out = bytearray()
    i = 0
    while i < len(s):
        c = s[i:i + 1]
        if c == b"\\" and i + 1 < len(s):
            n = s[i + 1:i + 2]
            i += 2
            if n in b"nrtbf":
                out += {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f"}[n]
            elif n.isdigit():
                d = n
                while i < len(s) and len(d) < 3 and s[i:i + 1].isdigit():
                    d += s[i:i + 1]
                    i += 1
                try:
                    out.append(int(d, 8) & 0xFF)
                except Exception:
                    pass
            else:
                out += n
        else:
            out += c
            i += 1
    return bytes(out)


def _best(b, tables):
    best, best_s = "", None
    for table in tables or ():
        if not table:
            continue
        for step in (2, 1):
            if step == 1 and max(table) >= 256:
                continue
            out = []
            for k in range(0, len(b) - step + 1, step):
                code = (b[k] << 8) | b[k + 1] if step == 2 else b[k]
                out.append(table.get(code, ""))
            got = "".join(out)
            if not got.strip():
                continue
            sc = _score(got)
            if best_s is None or sc > best_s:
                best, best_s = got, sc
    return best


def _hex_text(h, cmap):
    try:
        b = bytes.fromhex(re.sub(r"[^0-9A-Fa-f]", "", h))
    except Exception:
        return ""
    if cmap:
        got = _best(b, cmap if isinstance(cmap, list) else [cmap])
        if got.strip():
            return got
    if b.startswith(b"\xfe\xff"):
        return b[2:].decode("utf-16-be", "ignore")
    try:
        return b.decode("utf-8")
    except Exception:
        return b.decode("cp1256", "ignore")


def _lit_text(lit, cmap):
    b = _unescape(lit)
    if cmap and all(32 <= x < 127 or x in (10, 13) for x in b) is False:
        got = _best(b, cmap if isinstance(cmap, list) else [cmap])
        if got.strip():
            return got
    try:
        return b.decode("utf-8")
    except Exception:
        return b.decode("cp1256", "ignore")


def _text_from_stream(body, cmap):
    chunks = []
    for m in re.finditer(rb"\[(.*?)\]\s*TJ|\((?:[^()\\]|\\.)*\)\s*(?:Tj|')|<([0-9A-Fa-f\s]+)>\s*Tj|(-?[\d.]+\s+-?[\d.]+\s+(?:Td|TD))|(T\*|ET|BT)", body, re.S):
        seg = m.group(0)
        if m.group(3):
            # a move that changes the vertical position starts a new line; a sideways move does not
            nums = [float(x) for x in re.findall(rb"-?[\d.]+", m.group(3))]
            if len(nums) >= 2 and abs(nums[1]) > 0.5:
                chunks.append("\n")
            continue
        if m.group(4):
            chunks.append("\n")
            continue
        if seg.startswith(b"["):
            line = []
            for lit, hx, num in re.findall(rb"(\((?:[^()\\]|\\.)*\))|<([0-9A-Fa-f\s]+)>|(-?\d+\.?\d*)", m.group(1)):
                if num:
                    continue
                if hx:
                    line.append(_hex_text(hx.decode(), cmap))
                else:
                    line.append(_lit_text(lit[1:-1], cmap))
            chunks.append("".join(line))
        elif seg.startswith(b"<"):
            if m.group(2):
                chunks.append(_hex_text(m.group(2).decode(), cmap))
        else:
            lit = re.match(rb"\((.*)\)\s*(?:Tj|')", seg, re.S)
            if lit:
                chunks.append(_lit_text(lit.group(1), cmap))
    txt = "".join(chunks)
    txt = re.sub(r"[ \t]+", " ", txt)
    txt = re.sub(r"\n\s*\n+", "\n", txt)
    return txt.strip()


_KEEP = set(" \t.,;:!?()[]{}<>-_/\\'\"\u2018\u2019\u201c\u201d%+*=#&@$\u00a3\u20ac\u2026\u060c\u061b\u061f\u00ab\u00bb\u2013\u2014\u2022")


def _is_rtl(ch):
    o = ord(ch)
    return (0x0590 <= o <= 0x05FF) or (0x0600 <= o <= 0x06FF) or (0x0750 <= o <= 0x077F) or (0xFB50 <= o <= 0xFDFF) or (0xFE70 <= o <= 0xFEFF)


def _rtl_fix(line):
    """PDF text is drawn in visual order. Reverse the runs back into reading order, leaving Latin and digits alone."""
    if not any(_is_rtl(c) for c in line):
        return line
    runs = []
    for ch in line:
        rtl = _is_rtl(ch)
        if runs and runs[-1][0] == rtl:
            runs[-1][1].append(ch)
        else:
            runs.append([rtl, [ch]])
    out = []
    for rtl, chars in reversed(runs):
        out.append("".join(reversed(chars)) if rtl else "".join(chars))
    return "".join(out)


def _tidy(txt):
    """Drop junk that came out of a stream that was not text, fold Arabic presentation forms, and fix direction."""
    import unicodedata
    lines = []
    for raw_line in txt.replace("\r", "").split("\n"):
        line = "".join(ch for ch in raw_line if ch.isprintable() and (ch.isalnum() or ch in _KEEP))
        line = re.sub(r"\s+", " ", line).strip()
        if not line:
            continue
        letters = sum(1 for ch in line if ch.isalnum())
        if len(line) > 12 and letters < len(line) * 0.45:      # mostly symbols: a font or image stream, not text
            continue
        odd = sum(1 for ch in line if not (ch.isascii() or 0x0600 <= ord(ch) <= 0x06FF or ch in _KEEP))
        if len(line) > 8 and odd > len(line) * 0.2:            # letters from no real alphabet: stream debris
            continue
        line = unicodedata.normalize("NFKC", line)
        lines.append(_rtl_fix(line))
    return "\n".join(lines)


def extract(path, strict=True):
    """Return the plain text found in the PDF at path ('' when nothing is readable). strict=False skips the
    "is this a page of prose" test: an answer key is digits and single letters, and it is still worth reading."""
    try:
        raw = open(path, "rb").read()
    except Exception:
        return ""
    cmap = _cmap(raw)
    try:
        parts = [_text_from_stream(s, cmap) for s in _streams(raw)]
    except Exception:
        return ""
    txt = _tidy("\n".join(p for p in parts if p))
    if not strict:
        return txt
    letters = sum(1 for ch in txt if ch.isalpha())
    if letters < 20 or letters < len(txt) * 0.35:
        return ""
    return txt
