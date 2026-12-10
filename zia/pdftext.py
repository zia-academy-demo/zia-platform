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
    """Build a code->text map from every ToUnicode CMap in the file."""
    table = {}
    for s in _streams(raw):
        if b"beginbfchar" not in s and b"beginbfrange" not in s:
            continue
        for blk in re.findall(rb"beginbfchar(.*?)endbfchar", s, re.S):
            for src, dst in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", blk):
                try:
                    table[int(src, 16)] = bytes.fromhex(dst.decode()).decode("utf-16-be", "ignore")
                except Exception:
                    pass
        for blk in re.findall(rb"beginbfrange(.*?)endbfrange", s, re.S):
            for lo, hi, dst in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", blk):
                try:
                    a, b = int(lo, 16), int(hi, 16)
                    base = bytes.fromhex(dst.decode()).decode("utf-16-be", "ignore")
                    for k in range(a, min(b, a + 65535) + 1):
                        if base:
                            table[k] = base[:-1] + chr(ord(base[-1]) + (k - a))
                except Exception:
                    pass
    return table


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


def _hex_text(h, cmap):
    try:
        b = bytes.fromhex(re.sub(r"[^0-9A-Fa-f]", "", h))
    except Exception:
        return ""
    if cmap:
        for step in (2, 1):
            if step == 1 and max(cmap) >= 256:
                continue
            out = []
            for k in range(0, len(b) - step + 1, step):
                code = (b[k] << 8) | b[k + 1] if step == 2 else b[k]
                out.append(cmap.get(code, ""))
            got = "".join(out)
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
        out = []
        for k in range(0, len(b) - 1, 2):
            out.append(cmap.get((b[k] << 8) | b[k + 1], ""))
        got = "".join(out)
        if got.strip():
            return got
    try:
        return b.decode("utf-8")
    except Exception:
        return b.decode("cp1256", "ignore")


def _text_from_stream(body, cmap):
    chunks = []
    for m in re.finditer(rb"\[(.*?)\]\s*TJ|\((?:[^()\\]|\\.)*\)\s*(?:Tj|')|<([0-9A-Fa-f\s]+)>\s*Tj|(T\*|Td|TD|ET|BT)", body, re.S):
        seg = m.group(0)
        if m.group(3):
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


def extract(path):
    """Return the plain text found in the PDF at path ('' when nothing is readable)."""
    try:
        raw = open(path, "rb").read()
    except Exception:
        return ""
    cmap = _cmap(raw)
    try:
        parts = [_text_from_stream(s, cmap) for s in _streams(raw)]
    except Exception:
        return ""
    txt = "\n".join(p for p in parts if p).strip()
    letters = sum(1 for ch in txt if ch.isalpha())
    if letters < 20 or letters < len(txt) * 0.35:
        return ""
    return txt
