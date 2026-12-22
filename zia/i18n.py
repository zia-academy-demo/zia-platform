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
    "The course that covers this is our": "Le cours qui correspond : notre",
    "Start from the course itself": "Commencez par le cours lui-même",
    "The course page has the levels, the lectures in each level, and how to start.":
        "La page du cours donne les niveaux, les séances de chaque niveau, et comment commencer.",
    "Ready to find your level?": "Prêt à trouver votre niveau ?",
    "Registering and the placement test are free.": "L'inscription et le test de niveau sont gratuits.",
    "Free placement test": "Test de niveau gratuit",
}


def tr(lang, text):
    if lang == "ar":
        return fix("ar", AR.get(text, text))
    if lang == "fr":
        return FR.get(text, text)
    return fix("en", text)
