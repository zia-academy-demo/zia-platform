"""Tiny translation layer: English text is the key, Arabic lives in AR. Missing keys fall back to English."""
from .ar import AR
from .wording import fix

DAY_AR = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
LANGS = ("ar", "en")


def tr(lang, text):
    if lang == "ar":
        return fix("ar", AR.get(text, text))
    return fix("en", text)
