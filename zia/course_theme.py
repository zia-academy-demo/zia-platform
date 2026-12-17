"""One visual identity per course page.

The kids page was given a childlike treatment of its own; this module generalises that idea so every course
page carries something that belongs to its audience and its subject: an accent colour, a tint for the hero,
and a small motif drawn in the corner. The copy does not change; only the presentation does.

A theme is a key (used as a body class), an accent colour, a soft tint, and the motif markup.
"""

def _svg(cls, box, body, extra=""):
    return '<svg class="%s" viewBox="%s" focusable="false"%s>%s</svg>' % (cls, box, extra, body)


MOTIFS = {
    # a book opening, with letters coming off the page
    "general": "".join([
        _svg("cm cm1", "0 0 64 52",
             '<path d="M4 12c10-5 20-5 28 0 8-5 18-5 28 0v32c-10-5-20-5-28 0-8-5-18-5-28 0z" fill="#dcefff" stroke="#1c6ea4" stroke-width="3" stroke-linejoin="round"/>'
             '<path d="M32 12v32" stroke="#1c6ea4" stroke-width="3"/>'),
    ]),
    # a rising bar chart and an envelope: the language a job actually uses
    "business": "".join([
        _svg("cm cm1", "0 0 64 56",
             '<g fill="#24506b"><rect x="6" y="34" width="10" height="18" rx="3" opacity=".45"/>'
             '<rect x="21" y="24" width="10" height="28" rx="3" opacity=".7"/>'
             '<rect x="36" y="14" width="10" height="38" rx="3"/></g>'
             '<path d="M50 10l6-4 4 6" fill="none" stroke="#24506b" stroke-width="3" stroke-linecap="round"/>'),
        _svg("cm cm2", "0 0 56 40",
             '<rect x="3" y="6" width="50" height="30" rx="5" fill="#eef3f7" stroke="#24506b" stroke-width="3"/>'
             '<path d="M5 9l23 16L51 9" fill="none" stroke="#24506b" stroke-width="3" stroke-linecap="round"/>'),
    ]),
    # an answer sheet with a clock: the exam
    "ielts": "".join([
        _svg("cm cm1", "0 0 56 64",
             '<rect x="6" y="4" width="44" height="56" rx="6" fill="#f4f5fd" stroke="#2b3a8f" stroke-width="3"/>'
             '<g stroke="#2b3a8f" stroke-width="3" stroke-linecap="round" opacity=".55"><path d="M15 18h26M15 28h26M15 38h16"/></g>'
             '<circle cx="34" cy="46" r="6" fill="none" stroke="#2b3a8f" stroke-width="3"/>'),
        _svg("cm cm2", "0 0 40 40",
             '<circle cx="20" cy="20" r="15" fill="none" stroke="#2b3a8f" stroke-width="3"/>'
             '<path d="M20 11v9l7 4" fill="none" stroke="#2b3a8f" stroke-width="3" stroke-linecap="round"/>'),
    ]),
    # headphones and a lightning bolt: a teenager's page
    "teens": "".join([
        _svg("cm cm1", "0 0 64 56",
             '<path d="M8 34V30a24 24 0 0148 0v4" fill="none" stroke="#7a3fa8" stroke-width="4" stroke-linecap="round"/>'
             '<rect x="2" y="32" width="14" height="20" rx="7" fill="#7a3fa8"/>'
             '<rect x="48" y="32" width="14" height="20" rx="7" fill="#7a3fa8"/>'),
        _svg("cm cm2", "0 0 40 40",
             '<path d="M22 4L8 24h10l-4 12 16-20H20z" fill="#ffb703" stroke="#d99400" stroke-width="2" stroke-linejoin="round"/>'),
    ]),
    # two speech bubbles facing each other: conversation
    "conversation": "".join([
        _svg("cm cm1", "0 0 60 44",
             '<path d="M4 6h40a6 6 0 016 6v14a6 6 0 01-6 6H20l-10 8v-8H4a6 6 0 01-6-6V12a6 6 0 016-6z" fill="#0f7a72"/>'),
        _svg("cm cm2", "0 0 60 44",
             '<path d="M56 6H26a6 6 0 00-6 6v12a6 6 0 006 6h14l10 8v-8h6a6 6 0 006-6V12a6 6 0 00-6-6z" fill="#7fd6cc"/>'),
    ]),
    # a briefcase and a question mark: the interview
    "interview": "".join([
        _svg("cm cm1", "0 0 60 50",
             '<rect x="3" y="14" width="54" height="32" rx="6" fill="#f2f2f5" stroke="#3c3c46" stroke-width="3"/>'
             '<path d="M20 14v-4a5 5 0 015-5h10a5 5 0 015 5v4" fill="none" stroke="#3c3c46" stroke-width="3"/>'
             '<path d="M3 28h54" stroke="#3c3c46" stroke-width="3"/>'),
        _svg("cm cm2", "0 0 40 48",
             '<text x="8" y="34" font-family="Cairo,sans-serif" font-weight="900" font-size="30" fill="#b08d2b">?</text>'),
    ]),
    # a speedometer: the intensive course
    "intensive": "".join([
        _svg("cm cm1", "0 0 64 40",
             '<path d="M6 34a26 26 0 0152 0" fill="none" stroke="#b3450f" stroke-width="4" stroke-linecap="round"/>'
             '<path d="M32 34l14-14" stroke="#b3450f" stroke-width="4" stroke-linecap="round"/>'
             '<circle cx="32" cy="34" r="4" fill="#b3450f"/>'),
        _svg("cm cm2", "0 0 44 44",
             '<rect x="4" y="8" width="36" height="32" rx="6" fill="#fdf0e8" stroke="#b3450f" stroke-width="3"/>'
             '<path d="M4 18h36" stroke="#b3450f" stroke-width="3"/>'),
    ]),
}

THEMES = {
    "general-english": {"key": "general", "accent": "#1c6ea4", "tint": "#eef6ff"},
    "business-english": {"key": "business", "accent": "#24506b", "tint": "#eef3f7"},
    "ielts": {"key": "ielts", "accent": "#2b3a8f", "tint": "#eef0fb"},
    "teens": {"key": "teens", "accent": "#7a3fa8", "tint": "#f4eefb"},
    "conversation": {"key": "conversation", "accent": "#0f7a72", "tint": "#e9f7f5"},
    "interview-preparation": {"key": "interview", "accent": "#3c3c46", "tint": "#f2f2f5"},
    "intensive": {"key": "intensive", "accent": "#b3450f", "tint": "#fdf0e8"},
}


def get(slug):
    """The theme for one course page, or None for a page that keeps the plain treatment (kids has its own)."""
    t = THEMES.get(slug)
    if not t:
        return None
    return dict(t, svg=MOTIFS[t["key"]])
