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
# The files stay under static/ on disk, but they are never served from /static: the route below
# checks the session first, so the recordings are only for accounts.
AUDIO_URL = "/media/story-audio/"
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
        clip = AUDIO_URL + v["audio"] if v else ""
        out.append(Markup('<button type="button" class="st-kw" data-w="%s" data-clip="%s">%s</button>')
                   % (escape(word), escape(clip), escape(shown)))
        pos = m.end()
    out.append(escape(passage[pos:]))
    return Markup("").join(out)


THEME_EN = {
    "routine": "Daily routine",
    "travel": "Travel",
    "settling": "Moving to a new place",
    "business": "Work and business",
    "economics": "Money",
    "home": "Home and neighbors",
    "offices": "Offices and paperwork",
}

# The Arabic label is owned by the app, not by the story data: one string per key,
# so the pill reads the same on every story that shares a theme.
THEME_AR = {
    "routine": "الروتين",
    "travel": "السفر",
    "settling": "مكان جديد",
    "business": "الشغل",
    "economics": "الفلوس",
    "home": "السكن والجيران",
    "offices": "الحكومة والورق",
}


def _build(s):
    s = dict(s)
    s["themeEn"] = THEME_EN.get(s.get("theme_key"), "")
    s["themeAr"] = THEME_AR.get(s.get("theme_key"), s.get("theme") or "")
    s["paras_html"] = [render(p, s["vocab"]) for p in s["passage"].split("\n\n") if p.strip()]
    s["audio_src"] = s["audio"]
    for v in s["vocab"]:
        v["clip"] = v["audio"]
    s["minutes"] = max(1, int(round(s.get("words", 120) / 150.0)))
    return s


DATA = _load()
UI = DATA.get("ui", {})
# A story carrying "hidden": true stays in the JSON but is left out of the library, so it can be
# restored later by removing the flag. Nothing is deleted.
VISIBLE = [s for s in DATA["stories"] if not s.get("hidden")]
STORIES = sorted((_build(s) for s in VISIBLE), key=lambda s: (LEVEL_ORDER.index(s["level"]) if s["level"] in LEVEL_ORDER else 9, s["day"]))

LEVELS = []
for code in LEVEL_ORDER:
    items = [s for s in STORIES if s["level"] == code]
    for _i, _s in enumerate(items, 1):
        _s["pos"] = _i
    LEVELS.append({"code": code, "ar": LEVEL_AR[code], "en": LEVEL_EN[code], "stories": items, "count": len(items)})

TXT = {
    "ar": {
        "eyebrow": "خطة تطوير مجانية",
        "title": "قصص إنجليزي مجانية",
        "blurb": "قصص إنجليزي مجانية بمستويات مختلفة، مع تسجيل صوتي وكلمات مهمة مع شرحها. قصة جديدة كل يوم.",
        "pill": "قصص جديدة كل يوم · {n} قصة من 365",
        "story_of": "القصة {a} من {b}",
        "day": "يوم {n}",
        "meta": "{w} كلمة · {m} دقيقة قراية",
        "cando": "بعد القصة دي تقدر: ",
        "words_head": "كلمات مهمة",
        "listen": "اسمع القصة",
        "say_word": "اسمع الكلمة",
        "hint": "دوس على أي كلمة في القصة توصل لمعناها",
        "quiz": "تدريب على القصة",
        "retry": "حاول تاني",
        "correct": "الإجابة الصح:",
        "empty_title": "قصص المستوى ده جاية قريب",
        "empty_line": "اختار مستوى تاني من التابات فوق، وهتلاقي قصصه جاهزة.",
        "gate": "القصص مجانية، بس محتاج تعمل حساب. والحساب مجاني — بعد كده تدخل تلاقي كل القصص والتسجيل الصوتي والأسئلة مفتوحة ليك.",
        "gate_reg": "اعمل أكونت مجاني",
        "gate_login": "ادخل بحسابك",
    },
    "en": {
        "eyebrow": "Free development plan",
        "title": "Free English stories",
        "blurb": "Free English stories at different levels, with audio and important words explained. A new story every day.",
        "pill": "{n} stories of 365",
        "story_of": "Story {a} of {b}",
        "day": "Day {n}",
        "meta": "{w} words \u00b7 {m} min read",
        "cando": "After this story you can: ",
        "words_head": "Important words",
        "listen": "Listen to the story",
        "say_word": "Hear the word",
        "hint": "Tap any word in the story to hear it",
        "quiz": "Practice on the story",
        "retry": "Try again",
        "correct": "Correct answer:",
        "empty_title": "Stories for this level are coming soon",
        "empty_line": "Pick another level above and you will find its stories ready.",
        "gate": "Stories are free, but you need an account. The account is free too: sign in and you will find all the stories, the audio and the questions open for you.",
        "gate_reg": "Create a free account",
        "gate_login": "Sign in",
    },
}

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
