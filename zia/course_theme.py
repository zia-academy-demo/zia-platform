"""One visual identity per course page, inside the brand.

The kids page already had a treatment of its own. This generalises that so every course page carries a mark that
belongs to its audience and its subject, and a composition of its own, without introducing a second palette: the
maroon, the burgundy, the gold and the cream stay the base everywhere, and the difference is the drawing, the
layout and the tone of the brand colours. The copy is untouched.
"""

def _svg(cls, box, body, extra=""):
    return '<svg class="%s" viewBox="%s" focusable="false"%s>%s</svg>' % (cls, box, extra, body)


MAROON = "#7e1337"
BURG = "#5c0e29"
GOLD = "#f2cb05"
PALE = "#f1d7e1"
CREAM = "#fdf6ec"

MOTIFS = {
    # an open book: general English
    "general": _svg("cm cm1", "0 0 64 52",
                    '<path d="M4 12c10-5 20-5 28 0 8-5 18-5 28 0v32c-10-5-20-5-28 0-8-5-18-5-28 0z" fill="' + CREAM + '" stroke="' + MAROON + '" stroke-width="3" stroke-linejoin="round"/>'
                    '<path d="M32 12v32" stroke="' + MAROON + '" stroke-width="3"/>'
                    '<path d="M10 22c6-2 12-2 17 1M10 32c6-2 12-2 17 1" stroke="' + PALE + '" stroke-width="3" stroke-linecap="round"/>'),
    # a rising chart and an envelope: the language a job uses
    "business": "".join([
        _svg("cm cm1", "0 0 64 56",
             '<g fill="' + GOLD + '"><rect x="6" y="34" width="10" height="18" rx="3" opacity=".55"/>'
             '<rect x="21" y="24" width="10" height="28" rx="3" opacity=".75"/>'
             '<rect x="36" y="14" width="10" height="38" rx="3"/></g>'
             '<path d="M50 12l8-6" stroke="' + CREAM + '" stroke-width="3" stroke-linecap="round"/>'),
        _svg("cm cm2", "0 0 56 40",
             '<rect x="3" y="6" width="50" height="30" rx="5" fill="none" stroke="' + CREAM + '" stroke-width="3"/>'
             '<path d="M5 9l23 16L51 9" fill="none" stroke="' + CREAM + '" stroke-width="3" stroke-linecap="round"/>'),
    ]),
    # an answer sheet and a clock: the exam
    "ielts": "".join([
        _svg("cm cm1", "0 0 56 64",
             '<rect x="6" y="4" width="44" height="56" rx="6" fill="' + CREAM + '" stroke="' + MAROON + '" stroke-width="3"/>'
             '<g stroke="' + PALE + '" stroke-width="4" stroke-linecap="round"><path d="M15 18h26M15 28h26M15 38h16"/></g>'
             '<circle cx="34" cy="46" r="6" fill="none" stroke="' + MAROON + '" stroke-width="3"/>'),
        _svg("cm cm2", "0 0 40 40",
             '<circle cx="20" cy="20" r="15" fill="none" stroke="' + GOLD + '" stroke-width="3"/>'
             '<path d="M20 11v9l7 4" fill="none" stroke="' + GOLD + '" stroke-width="3" stroke-linecap="round"/>'),
    ]),
    # headphones and a bolt: a teenager's page
    "teens": "".join([
        _svg("cm cm1", "0 0 64 56",
             '<path d="M8 34V30a24 24 0 0148 0v4" fill="none" stroke="' + MAROON + '" stroke-width="4" stroke-linecap="round"/>'
             '<rect x="2" y="32" width="14" height="20" rx="7" fill="' + MAROON + '"/>'
             '<rect x="48" y="32" width="14" height="20" rx="7" fill="' + MAROON + '"/>'),
        _svg("cm cm2", "0 0 40 40",
             '<path d="M22 4L8 24h10l-4 12 16-20H20z" fill="' + GOLD + '" stroke="' + BURG + '" stroke-width="2" stroke-linejoin="round"/>'),
    ]),
    # two speech bubbles facing each other: conversation
    "conversation": "".join([
        _svg("cm cm1", "0 0 60 44",
             '<path d="M4 6h40a6 6 0 016 6v14a6 6 0 01-6 6H20l-10 8v-8H4a6 6 0 01-6-6V12a6 6 0 016-6z" fill="' + MAROON + '"/>'),
        _svg("cm cm2", "0 0 60 44",
             '<path d="M56 6H26a6 6 0 00-6 6v12a6 6 0 006 6h14l10 8v-8h6a6 6 0 006-6V12a6 6 0 00-6-6z" fill="' + GOLD + '"/>'),
    ]),
    # a briefcase and a question mark: the interview
    "interview": "".join([
        _svg("cm cm1", "0 0 60 50",
             '<rect x="3" y="14" width="54" height="32" rx="6" fill="' + CREAM + '" stroke="' + MAROON + '" stroke-width="3"/>'
             '<path d="M20 14v-4a5 5 0 015-5h10a5 5 0 015 5v4" fill="none" stroke="' + MAROON + '" stroke-width="3"/>'
             '<path d="M3 28h54" stroke="' + MAROON + '" stroke-width="3"/>'),
        _svg("cm cm2", "0 0 40 48",
             '<text x="8" y="34" font-family="Cairo,sans-serif" font-weight="900" font-size="30" fill="' + GOLD + '">?</text>'),
    ]),
    # a speedometer and a calendar: the intensive course
    "intensive": "".join([
        _svg("cm cm1", "0 0 64 40",
             '<path d="M6 34a26 26 0 0152 0" fill="none" stroke="' + MAROON + '" stroke-width="4" stroke-linecap="round"/>'
             '<path d="M32 34l14-14" stroke="' + MAROON + '" stroke-width="4" stroke-linecap="round"/>'
             '<circle cx="32" cy="34" r="4" fill="' + MAROON + '"/>'),
        _svg("cm cm2", "0 0 44 44",
             '<rect x="4" y="8" width="36" height="32" rx="6" fill="' + CREAM + '" stroke="' + MAROON + '" stroke-width="3"/>'
             '<path d="M4 18h36" stroke="' + MAROON + '" stroke-width="3"/>'),
    ]),
}

# layout is the composition of the hero: the mark and the text sit differently on each page, and the tone
# is which brand colour carries the background.
THEMES = {
    "general-english": {"key": "general", "layout": "center", "tone": "soft"},
    "business-english": {"key": "business", "layout": "split", "tone": "plain"},
    "ielts": {"key": "ielts", "layout": "band", "tone": "pl"},
    "teens": {"key": "teens", "layout": "card", "tone": "soft"},
    "conversation": {"key": "conversation", "layout": "bubbles", "tone": "gold"},
    "interview-preparation": {"key": "interview", "layout": "rule", "tone": "plain"},
    "intensive": {"key": "intensive", "layout": "stripe", "tone": "gold"},
}


def get(slug):
    """The treatment for one course page, or None for a page that keeps the plain one (kids has its own)."""
    t = THEMES.get(slug)
    if not t:
        return None
    return dict(t, svg=MOTIFS[t["key"]])
