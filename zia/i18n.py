"""Tiny translation layer: English text is the key, Arabic lives in AR. Missing keys fall back to English."""
from .ar import AR
from .wording import fix

DAY_AR = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
LANGS = ("ar", "en")


FR = {
    "Article by": "Article par",
    "Questions people ask": "Questions fréquentes",
    "Read next": "À lire ensuite",
    "All articles": "Tous les articles",
    "Articles": "Articles",
    "min read": "min de lecture",
    "Also in": "Aussi en",
}


def tr(lang, text):
    if lang == "ar":
        return fix("ar", AR.get(text, text))
    if lang == "fr":
        return FR.get(text, text)
    return fix("en", text)
