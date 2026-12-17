"""The 4-year anniversary offer: the lines the owner approved, and the day it stops showing.

The end date is a setting ("anniv_ends"), and the same date is printed inside the block, so the words cannot
outlive the switch: once the day has passed the block is gone from every page without anyone editing a template.
"""

import datetime

_LINES = {
    "ar": {"title": "عرض 4 سنين على ZIA",
           "lines": ["مستوى 700 بدل 1200",
                     "برايفت 3000 بدل 5000",
                     "خصم 40% بمناسبة 4 سنين على ZIA"]},
    "en": {"title": "The 4-year ZIA offer",
           "lines": ["A level: 700 instead of 1,200",
                     "Private: 3,000 instead of 5,000",
                     "40% off to mark 4 years of ZIA"]},
}

_MONTHS = {
    "ar": ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
           "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"],
    "en": ["January", "February", "March", "April", "May", "June",
           "July", "August", "September", "October", "November", "December"],
}

DEFAULT_END = "2026-12-31"


def view(lang, end, today):
    """The block's words in this language with its own end date, or None once the offer is over."""
    if isinstance(end, str):
        try:
            end = datetime.date.fromisoformat(end.strip())
        except ValueError:
            return None
    if not isinstance(end, datetime.date) or end < today:
        return None
    words = _LINES.get(lang) or _LINES["ar"]
    if lang == "ar":
        note = "العرض لحد %d %s %d" % (end.day, _MONTHS["ar"][end.month - 1], end.year)
    else:
        note = "The offer runs until %d %s %d" % (end.day, _MONTHS["en"][end.month - 1], end.year)
    return {"title": words["title"], "lines": words["lines"], "ends": note}
