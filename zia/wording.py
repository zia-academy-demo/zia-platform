"""House wording: the academy calls a session a lecture (محاضرة).

Applied to every piece of UI text in both languages so the rename holds everywhere
(landing, platform, groups, schedules, forms, messages) from one place.
"""

_AR = [
    ("الحصص", "المحاضرات"),
    ("الحصة", "المحاضرة"),
    ("حصص", "محاضرات"),
    ("حصة", "محاضرة"),
    ("حصه", "محاضره"),
    # English words the owner's colloquial Arabic copy mixes in
    ("sessions", "lectures"),
    ("session", "lecture"),
]

_EN = [
    ("Sessions", "Lectures"),
    ("Session", "Lecture"),
    ("sessions", "lectures"),
    ("session", "lecture"),
]


def fix(lang, text):
    if not isinstance(text, str) or not text:
        return text
    for a, b in (_AR if lang == "ar" else _EN):
        text = text.replace(a, b)
    return text


def fix_tree(node, lang):
    """Normalize every string inside nested dicts/lists (used for the landing copy)."""
    if isinstance(node, str):
        return fix(lang, node)
    if isinstance(node, list):
        return [fix_tree(x, lang) for x in node]
    if isinstance(node, dict):
        return {k: fix_tree(v, lang) for k, v in node.items()}
    return node
