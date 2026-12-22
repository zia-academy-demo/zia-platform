# -*- coding: utf-8 -*-
"""Reading questions out of a file the owner uploads.

A PDF is read by pdftext (digital text only, no libraries). A Word file is read from its own XML, which keeps Arabic
exactly as it was typed. Anything the reader is not sure about comes back on the row as a flag, never dropped and
never guessed.
"""
import re
import zipfile

from . import pdftext

AR_DIGITS = {ord(c): str(i) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩")}
AR_DIGITS.update({ord(c): str(i) for i, c in enumerate("۰۱۲۳۴۵۶۷۸۹")})

OPT_LATIN = "abcdefgh"
OPT_ARABIC = "أبجدهوزحط"
ANSWERS_HEAD = re.compile(
    r"^\s*(answers?|answer\s*key|key|correct\s*answers?|الإجابات|الاجابات|الإجابة|الاجابة|مفتاح\s*الإجابات|"
    r"مفتاح\s*الاجابات|الحل|حل\s*الأسئلة|حل\s*الاسئلة|الإجابات\s*الصحيحة|الاجابات\s*الصحيحة)\s*[:.\-]?\s*$",
    re.I)
Q_HEAD = re.compile(
    r"^\s*(?:q(?:uestion)?\s*[\(\[]?\s*(\d{1,3})|(\d{1,3})\s*[\)\].\-:]|(?:س|سؤال|السؤال)\s*[\(\[]?\s*(\d{1,3})?)\s*",
    re.I)
META_LINE = re.compile(r"^\s*(?:k|kind|type|نوع)\s*[:.\-]\s*(.+)$", re.I)
ANSWER_LINE = re.compile(r"^\s*(?:a|ans|answer|correct|الإجابة|الاجابة|الجواب|الصح)\s*[:.\-]\s*(.+)$", re.I)
POINTS_LINE = re.compile(r"^\s*(?:p|pts|points|mark|marks|درجة|درجات|نقطة|نقاط)\s*[:.\-]\s*(\d{1,3})\s*$", re.I)
POINTS_INLINE = re.compile(r"\(?\s*(\d{1,3})\s*(?:marks?|points?|pts?|درجة|درجات|نقطة|نقاط)\s*\)?", re.I)


def _norm(text):
    text = text.replace("\u00a0", " ").replace("\u200f", "").replace("\u200e", "").replace("\u200b", "")
    return text.translate(AR_DIGITS)


def docx_text(path):
    """The text of a .docx, paragraph by paragraph, straight out of the document XML."""
    out = []
    try:
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode("utf-8", "ignore")
    except Exception:
        return ""
    xml = re.sub(r"<w:tab[^>]*/>", "\t", xml)
    xml = re.sub(r"<w:br[^>]*/>", "\n", xml)
    for para in re.findall(r"<w:p[ >].*?</w:p>", xml, re.S):
        chunks = []
        for node in re.findall(r"<w:t[^>]*>(.*?)</w:t>|(\t)|(\n)", para, re.S):
            if node[0]:
                chunks.append(node[0])
            elif node[1]:
                chunks.append("\t")
            elif node[2]:
                chunks.append("\n")
        line = "".join(chunks)
        line = (line.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
                .replace("&quot;", '"').replace("&apos;", "'"))
        out.append(line)
    return "\n".join(out)


def read_text(path, filename="", answers=False):
    """(text, how) - how is pdf, docx or txt; empty text means nothing readable was found. answers=True is for a file
    that is only the answer key: mostly numbers and single letters, so the "is this prose" test is skipped."""
    name = (filename or path or "").lower()
    if name.endswith(".docx"):
        return docx_text(path), "docx"
    if name.endswith((".txt", ".text", ".md")):
        try:
            with open(path, "rb") as f:
                raw = f.read()
        except Exception:
            return "", "txt"
        for enc in ("utf-8-sig", "utf-16", "cp1256"):
            try:
                return raw.decode(enc), "txt"
            except Exception:
                continue
        return raw.decode("utf-8", "ignore"), "txt"
    return pdftext.extract(path, strict=not answers), "pdf"


def _opt_of(line):
    """(index, text) when the line is one choice of a multiple-choice question, else None."""
    t = line.strip()
    if not t or len(t) < 2:
        return None
    low = t[:3].lower()
    for i, ch in enumerate(OPT_LATIN):
        for sep in (")", ".", "-", ":", " "):
            if low.startswith(ch + sep):
                rest = t[2:].strip() if t[1] in ").-:" else t[1:].strip()
                if len(rest) >= 1:
                    return i, rest
    for i, ch in enumerate(OPT_ARABIC):
        m = re.match(r"^\(?\s*" + ch + r"\s*[\)\.\-:\(]\s*(.+)$", t)
        if m and not m.group(1)[:1].isdigit():
            return i, m.group(1).strip()
    m = re.match(r"^\(([a-fA-F])\)\s*(.+)$", t)
    if m:
        return OPT_LATIN.index(m.group(1).lower()), m.group(2).strip()
    m = re.match(r"^\(?(\d{1,2})[\).\-:]\s*(.+)$", t)
    if m and 1 <= int(m.group(1)) <= 6:
        return int(m.group(1)) - 1, m.group(2).strip()
    return None


def _inline_options(line):
    """'a) go  b) goes  c) going' on one line -> list of choices."""
    parts = re.split(r"\s+(?=(?:[a-dA-D]|[أ-د]|\d{1,2})[\).\-:]\s)", line.strip())
    if len(parts) >= 3:
        got = []
        for p in parts:
            o = _opt_of(p)
            if not o:
                return []
            got.append(o[1])
        return got
    return []


def _answer_value(raw, n_options):
    """Turn 'b', '2', 'ب' or 'option c' into a 0-based index; -1 when it cannot be read."""
    t = _norm(str(raw or "")).strip().lower()
    t = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", t)          # "(1 mark)" is not the answer
    t = t.strip(" .,:;-")
    if not t:
        return -1
    m = re.search(r"[a-f]", t)
    if m and t.startswith(("option", "choice", "خيار")):
        return OPT_LATIN.index(m.group(0))
    if t in OPT_LATIN:
        return OPT_LATIN.index(t)
    if t in OPT_ARABIC:
        return OPT_ARABIC.index(t)
    if t.isdigit():
        v = int(t) - 1
        return v if 0 <= v < max(n_options, 1) else -1
    m = re.search(r"(\d{1,2})", t)
    if m:
        v = int(m.group(1)) - 1
        return v if 0 <= v < max(n_options, 1) else -1
    return -1


def _kind_of(raw, text, n_options):
    t = (raw or "").strip().lower()
    if t:
        if t.startswith(("mcq", "multiple", "choice", "اختيار")):
            return "mcq"
        if t.startswith(("listen", "audio", "استماع", "سمع")):
            return "listening"
        if t.startswith(("writ", "essay", "كتاب", "اكتب")):
            return "writing"
        if t.startswith(("speak", "record", "تحدث", "كلام")):
            return "speaking"
    low = text.lower()
    if re.search(r"(listen to|audio|the recording|اسمع|الاستماع|المقطع الصوتي)", low) and n_options:
        return "listening"
    if n_options >= 2:
        return "mcq"
    return "writing"


def _blocks(raw):
    """One block per question, walked line by line so a numbered line is a question only where a question starts."""
    lines = [l.rstrip() for l in raw.replace("\r", "").split("\n")]
    blocks, cur = [], None
    opts, last_opt_num, q_num = 0, None, None

    def num_of(line):
        m = re.match(r"^\s*(?:q(?:uestion)?\s*[\(\[]?\s*(\d{1,3})|(\d{1,3})\s*[\)\].\-:]|(?:س|سؤال|السؤال)\s*[\(\[]?\s*(\d{1,3}))", line, re.I)
        if m:
            for g in m.groups():
                if g:
                    return int(g)
        if re.match(r"^\s*\d{1,3}\s*$", line):        # a number alone on its line still marks a question
            return int(line.strip())
        return None

    for line in lines:
        n = num_of(line)
        starts = False
        if n is not None:
            if cur is None:
                starts = True
            elif opts >= 2 and n != (last_opt_num or -99) + 1:
                starts = True
            elif q_num is None:
                starts = True
            elif opts == 0 and n != q_num and len(cur) > 1:
                starts = True
                starts = True
        if starts:
            if cur:
                blocks.append(cur)
            cur = [line]
            opts, last_opt_num, q_num = 0, None, n
            continue
        if cur is None:
            cur = [line]
            continue
        cur.append(line)
        o = _opt_of(line.strip())
        if o:
            opts += 1
            if re.match(r"^\s*\(?\d", line.strip()):
                last_opt_num = o[0] + 1
        elif _inline_options(line.strip()):
            opts += len(_inline_options(line.strip()))
    if cur:
        blocks.append(cur)
    return blocks


def _answer_key(lines):
    """Everything after an 'Answers' heading, as {question number: answer}."""
    key = {}
    hit = None
    for i, l in enumerate(lines):
        if ANSWERS_HEAD.match(l):
            hit = i
            break
    if hit is None:
        return {}, lines
    for l in lines[hit + 1:]:
        for num, ans in re.findall(r"(\d{1,3})\s*[\-–.):]\s*([a-fA-F]|[أ-د]|\d{1,2})(?![0-9])", _norm(l)):
            try:
                key[int(num)] = ans
            except ValueError:
                continue
    return key, lines[:hit]


def parse_questions(raw):
    """A list of rows: kind, text, options, answer (-1 when the file does not say), points, flag."""
    raw = _norm(raw or "")
    if not raw.strip():
        return []
    all_lines = raw.split("\n")
    key, body = _answer_key(all_lines)
    rows = []
    for n, block in enumerate(_blocks("\n".join(body)), 1):
        flag = []
        row = dict(kind="", text="", options=[], answer=-1, points=1, flag="")
        head = []
        kind_raw = ""
        for line in block:
            t = line.strip()
            if not t:
                continue
            m = META_LINE.match(t)
            if m:
                kind_raw = m.group(1)
                continue
            m = POINTS_LINE.match(t)
            if m:
                row["points"] = max(1, int(m.group(1)))
                continue
            m = ANSWER_LINE.match(t)
            if m and not row["options"]:
                row["answer"] = _answer_value(m.group(1), 6)
                continue
            o = _opt_of(t)
            if o and head:
                if o[0] != len(row["options"]):        # choices out of order: restart the list at this index
                    while len(row["options"]) < o[0]:
                        row["options"].append("")
                row["options"].append(o[1])
                continue
            inline = _inline_options(t) if head else []
            if inline:
                row["options"].extend(inline)
                continue
            if row["options"]:
                if row["answer"] < 0:
                    am = ANSWER_LINE.match(t)
                    a = _answer_value(am.group(1), len(row["options"])) if am else -1
                    if a >= 0:
                        row["answer"] = a
                        continue
                row["options"][-1] += " " + t
            else:
                head.append(t)
        text = " ".join(head)
        text = re.sub(r"^\s*(?:q(?:uestion)?|س|سؤال|السؤال)?\s*[\(\[]?\s*\d{1,3}\s*[\)\].\-:]?\s*", "", text,
                      flags=re.I).strip()
        m = POINTS_INLINE.search(text)
        if m and not POINTS_LINE.search(" ".join(block)):
            row["points"] = max(1, int(m.group(1)))
            text = POINTS_INLINE.sub("", text).strip()
        row["text"] = text
        row["options"] = [o.strip() for o in row["options"] if o.strip()][:6]
        if row["answer"] < 0:
            for cand in (len(rows) + 1, n):
                if cand in key:
                    row["answer"] = _answer_value(key[cand], len(row["options"]))
                    break
        row["kind"] = _kind_of(kind_raw, text, len(row["options"]))
        if 0 <= row["answer"] < len(row["options"]):
            flag = [f for f in flag if f != "no-answer"]
        if row["kind"] in ("mcq", "listening"):
            if not row["options"]:
                row["kind"] = "writing"
                flag.append("no-options")
            elif len(row["options"]) < 2:
                flag.append("one-option")
            if row["answer"] >= len(row["options"]) or row["answer"] < 0:
                row["answer"] = -1
                flag.append("no-answer")
        else:
            row["answer"] = -1
        if not text:
            flag.append("no-text")
        elif len(text) > 1500:
            row["text"] = text[:1500]
            flag.append("cut")
        if len(row["options"]) == 6 and block_text_has_more(block):
            flag.append("six-kept")
        row["flag"] = ",".join(flag)
        if not text and not row["options"]:
            continue
        if not row["options"] and len(text) < 4:
            continue
        if not rows and not row["options"] and row["kind"] == "writing" and len(text) < 90:
            continue                       # the paper's own title, not a question
        rows.append(row)
    return rows


def block_text_has_more(block):
    """True when a block carried more than six choices and the extra ones were left out."""
    count = 0
    for line in block:
        if _opt_of(line.strip()):
            count += 1
    return count > 6


# ---------- the answers on their own page ----------
KEY_HIT = re.compile(r"(\d{1,3})\s*[\|\)\]\.\-–:=]*\s*([a-fA-F]|[أ-د]|\d{1,2})(?![0-9])")


def _flags(*parts):
    """The row's flags as one comma string, no repeats and no empty pieces."""
    out = []
    for part in parts:
        for f in str(part or "").split(","):
            f = f.strip()
            if f and f not in out:
                out.append(f)
    return ",".join(out)


def parse_answer_key(raw):
    """An answer key on its own: {question number: what the file says it is}. Reads the shapes a key comes in — one
    per line (1-b, 1. B, 1) ب, 1 b) or several in a row on one line (1 | b | 2 | c). Anything it cannot read comes
    back as a leftover line, so the owner sees it on the review page instead of it disappearing."""
    raw = _norm(raw or "")
    key, odd = {}, []
    for line in raw.split("\n"):
        t = line.strip()
        if not t:
            continue
        hits = KEY_HIT.findall(t)
        if not hits:
            if re.search(r"\d", t) and re.search(r"[A-Za-zأ-ي]", t):
                odd.append(t[:80])
            continue
        for num, ans in hits:
            try:
                n = int(num)
            except ValueError:
                continue
            if 1 <= n <= 500 and n not in key:
                key[n] = ans
    return key, odd


def apply_answer_key(rows, key):
    """Put the key onto the rows by question number, and say what happened. A question the key does not cover keeps
    no answer and is flagged; a number in the key that no question matches is reported back. Nothing is guessed."""
    used = set()
    for i, row in enumerate(rows, 1):
        raw = key.get(i)
        if raw is None:
            if row.get("kind") in ("mcq", "listening") and (row["answer"] if row.get("answer") is not None else -1) < 0:
                row["flag"] = _flags(row.get("flag"), "no-answer")
            continue
        v = _answer_value(raw, len(row.get("options") or []))
        if 0 <= v < len(row.get("options") or []):
            row["answer"] = v
            used.add(i)
            row["flag"] = ",".join(f for f in _flags(row.get("flag")).split(",") if f and f != "no-answer")
        else:
            row["flag"] = _flags(row.get("flag"), "answer-unmatched")
    missing = sum(1 for r in rows
                  if r.get("kind") in ("mcq", "listening") and (r["answer"] if r.get("answer") is not None else -1) < 0)
    extra = sorted(n for n in key if n not in used and n > len(rows))
    return dict(matched=len(used), missing=missing, extra=extra, key_size=len(key))
