"""The free story library: every story the academy has recorded, read from one JSON file.

Data lives in zia/content/stories.json, keyed by a stable id (a1-d02, b1-d177 ...) and ordered by
day, so a new batch is a drop-in: add its stories to the JSON, drop its mp3s in
zia/static/stories/audio/, and nothing in the code changes. The audio field on a story or a word is
just the filename inside that folder.

Key words are marked in the passage with single asterisks at the form used in the sentence
(*waters*), and each vocab item carries the dictionary form (water) that the word clip says.
"""
import json
import os
import re

from markupsafe import Markup, escape

AUDIO_DIR = "stories/audio/"
_JSON = os.path.join(os.path.dirname(__file__), "content", "stories.json")

MARK = re.compile(r"\*([^*]+)\*")
LEVEL_ORDER = ("A1", "A2", "B1", "B2", "C1")
LEVEL_AR = {"A1": "مبتدئ", "A2": "ما قبل المتوسط", "B1": "متوسط", "B2": "فوق المتوسط", "C1": "متقدم"}
LEVEL_EN = {"A1": "Beginner", "A2": "Pre-Intermediate", "B1": "Intermediate", "B2": "Upper-Intermediate", "C1": "Advanced"}


def _load():
    with open(_JSON, encoding="utf-8") as f:
        return json.load(f)


def render(passage, vocab):
    """One paragraph of the passage as HTML, with each starred word a button that opens its meaning."""
    by_mark = {}
    for v in vocab:
        by_mark.setdefault(v["mark"].lower(), v)
        by_mark.setdefault(v["word"].lower(), v)
    out, pos = [], 0
    for m in MARK.finditer(passage):
        out.append(escape(passage[pos:m.start()]))
        shown = m.group(1)
        v = by_mark.get(shown.lower())
        word = v["word"] if v else shown
        clip = "/static/" + AUDIO_DIR + v["audio"] if v else ""
        out.append(Markup('<button type="button" class="st-kw" data-w="%s" data-clip="%s">%s</button>')
                   % (escape(word), escape(clip), escape(shown)))
        pos = m.end()
    out.append(escape(passage[pos:]))
    return Markup("").join(out)


def _build(s):
    s = dict(s)
    s["paras_html"] = [render(p, s["vocab"]) for p in s["passage"].split("\n\n") if p.strip()]
    s["audio_src"] = AUDIO_DIR + s["audio"]
    for v in s["vocab"]:
        v["clip"] = AUDIO_DIR + v["audio"]
    s["minutes"] = max(1, int(round(s.get("words", 120) / 150.0)))
    return s


DATA = _load()
UI = DATA.get("ui", {})
STORIES = sorted((_build(s) for s in DATA["stories"]), key=lambda s: (LEVEL_ORDER.index(s["level"]) if s["level"] in LEVEL_ORDER else 9, s["day"]))

LEVELS = []
for code in LEVEL_ORDER:
    items = [s for s in STORIES if s["level"] == code]
    LEVELS.append({"code": code, "ar": LEVEL_AR[code], "en": LEVEL_EN[code], "stories": items, "count": len(items)})

BY_ID = {s["id"]: s for s in STORIES}


def level_of(code):
    for lv in LEVELS:
        if lv["code"] == code:
            return lv
    return LEVELS[0] if LEVELS else None


def pick(level_code, story_id):
    """The level to show, and the story inside it: the asked-for one, else the first of that level.

    A level with no stories yet still comes back, with story None, so the page can show its empty state.
    """
    lv = level_of(level_code)
    if not lv:
        return None, None
    if not lv["stories"]:
        return lv, None
    story = BY_ID.get(story_id or "")
    if not story or story["level"] != lv["code"]:
        story = lv["stories"][0]
    return lv, story
