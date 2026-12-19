"""Presentation facts for the articles: category, reading time and section headings.

Nothing here changes an article's wording. A heading is placed above the paragraph at that index,
so the body keeps every sentence it had; the headings are section titles, written to match the
paragraph that follows them.
"""

CATEGORIES = {
    "local": ("In Mansoura", "في المنصورة"),
    "parents": ("For parents", "للأهل"),
    "work": ("Work", "العمل"),
    "exams": ("Exams", "الامتحانات"),
    "skills": ("Skills", "المهارات"),
}

# The course page each article sends its reader to: the article and the course answer the same question.
COURSE = {
    "30-day-speaking-plan": "conversation",
    "english-at-work": "business-english",
    "english-course-kids-first-level": "kids",
    "english-course-mansoura": "mansoura",
    "english-course-online-egypt": "general-english",
    "english-course-online-gulf": "general-english",
    "english-for-arabic-speakers-in-europe": "general-english",
    "english-course-prices": "general-english",
    "placement-test-what-it-measures": "general-english",
    "online-english-for-kids": "kids",
    "conversation-with-nobody-to-practise-with": "conversation",
    "call-centre-english-egypt": "interview-preparation",
    "english-you-forgot": "general-english",
    "child-between-three-languages": "kids",
    "cours-anglais-en-ligne-maghreb": "general-english",
    "accredited-english-certificate": "general-english",
    "ielts-academic-vs-general": "ielts",
    "ielts-band-scores": "ielts",
    "job-interview-questions": "interview-preparation",
    "learn-english-as-an-adult": "general-english",
    "pronunciation-mistakes": "general-english",
    "raise-a-child-who-loves-english": "kids",
    "remember-vocabulary": "general-english",
    "start-english-from-zero": "general-english",
}

# The cover photo for each article: the key names the files img/cover-<key>.jpg and .webp.
# Same map for the article page and the list cards, so a swap happens in one place.
COVER = {
    "learn-english-as-an-adult": "adult",
    "raise-a-child-who-loves-english": "child",
    "job-interview-questions": "interview",
    "ielts-academic-vs-general": "ielts",
    "30-day-speaking-plan": "speaking",
    "pronunciation-mistakes": "pronunciation",
    "remember-vocabulary": "vocab",
    "english-at-work": "work",
    "start-english-from-zero": "startzero",
    "ielts-band-scores": "bands",
    "english-course-mansoura": "class",
    "english-course-online-egypt": "online",
    "english-course-online-gulf": "gulf",
    "english-for-arabic-speakers-in-europe": "europe",
    "english-course-kids-first-level": "kidslevel",
    "english-course-prices": "prices",
    "placement-test-what-it-measures": "placement",
    "online-english-for-kids": "onlinekids",
    "conversation-with-nobody-to-practise-with": "alone",
    "call-centre-english-egypt": "callcentre",
    "english-you-forgot": "forgot",
    "child-between-three-languages": "threelangs",
    "cours-anglais-en-ligne-maghreb": "maghreb",
    "accredited-english-certificate": "certificate",
}

CATEGORY = {
    "english-course-prices": "skills",
    "english-course-mansoura": "local",
    "english-course-online-egypt": "skills",
    "english-course-online-gulf": "skills",
    "english-for-arabic-speakers-in-europe": "skills",
    "english-course-kids-first-level": "parents",
    "placement-test-what-it-measures": "skills",
    "online-english-for-kids": "parents",
    "conversation-with-nobody-to-practise-with": "skills",
    "call-centre-english-egypt": "work",
    "english-you-forgot": "skills",
    "child-between-three-languages": "parents",
    "cours-anglais-en-ligne-maghreb": "skills",
    "accredited-english-certificate": "exams",
    "learn-english-as-an-adult": "skills",
    "raise-a-child-who-loves-english": "parents",
    "job-interview-questions": "work",
    "ielts-academic-vs-general": "exams",
    "30-day-speaking-plan": "skills",
    "pronunciation-mistakes": "skills",
    "remember-vocabulary": "skills",
    "english-at-work": "work",
    "start-english-from-zero": "skills",
    "ielts-band-scores": "exams",
}

SECTIONS = {
    "english-course-online-gulf": {
        "ar": {0: "الإجابة المختصرة", 2: "ليه المحاضرة المباشرة بتفرق", 4: "المواعيد والالتزام", 8: "أسئلة تسألها قبل الحجز"},
        "en": {0: "The short answer", 2: "Why a live lecture is different", 4: "The times, and keeping them", 8: "Questions before you book"},
    },
    "english-for-arabic-speakers-in-europe": {
        "ar": {0: "الإجابة المختصرة", 1: "السمع لوحده مش كفاية", 4: "ساعة ثابتة في الأسبوع", 9: "أسئلة قبل ما تدفع"},
        "en": {0: "The short answer", 1: "Input is not enough", 4: "One fixed hour a week", 9: "Questions before you pay"},
    },
    "placement-test-what-it-measures": {
        "ar": {0: "الإجابة المختصرة", 1: "بيقيس إيه بالظبط", 3: "إزاي بتتعمل", 5: "أشهر غلطة", 8: "بتعمل إيه بالنتيجة"},
        "en": {0: "The short answer", 1: "What it measures", 3: "How it works", 5: "The commonest mistake", 8: "What you do with the result"},
    },
    "online-english-for-kids": {
        "ar": {0: "من سن كام؟", 1: "إيه اللي بيحصل في المحاضرة", 3: "المجموعة الصغيرة", 5: "ولي الأمر بيعرف إيه", 7: "الواجب في البيت"},
        "en": {0: "What age?", 1: "What happens in the lesson", 3: "The small group", 5: "What the parent hears", 7: "Homework at home"},
    },
    "conversation-with-nobody-to-practise-with": {
        "ar": {0: "الإجابة المختصرة", 1: "الكلام مع نفسك", 2: "سجّل نفسك", 4: "اللي مبيشتغلش", 7: "لو النت مش مضمون", 8: "الروتين الأسبوعي"},
        "en": {0: "The short answer", 1: "Talking to yourself", 2: "Record yourself", 4: "What does not work", 7: "When the connection is weak", 8: "The weekly routine"},
    },
    "call-centre-english-egypt": {
        "ar": {0: "الإجابة المختصرة", 1: "المقابلة بتقيس إيه", 3: "سؤال العميل الغضبان", 5: "أول شيفت", 7: "التدريب اللي بيفرق"},
        "en": {0: "The short answer", 1: "What the interview measures", 3: "The angry-customer question", 5: "The first shift", 7: "The practice that changes things"},
    },
    "english-you-forgot": {
        "ar": {0: "الإجابة المختصرة", 1: "الفرق بين الناسي والمبتدئ", 3: "اتكلم من أول أسبوع", 4: "تلات حاجات يومية", 6: "اللي مش هيرجع لوحده", 8: "المواعيد"},
        "en": {0: "The short answer", 1: "Forgotten is not beginner", 3: "Speak in the first week", 4: "Three daily things", 6: "What does not come back on its own", 8: "The schedule"},
    },
    "child-between-three-languages": {
        "ar": {0: "الإجابة المختصرة", 1: "اللي بيحصل فعلاً", 2: "وقت ومكان ثابتين", 3: "القراءة أسرع طريق", 7: "المحاضرة بتدي إيه"},
        "en": {0: "The short answer", 1: "What actually happens", 2: "A fixed time and place", 3: "Reading is the fastest route", 7: "What a lecture adds"},
    },
    "cours-anglais-en-ligne-maghreb": {
        "ar": {0: "الإجابة المختصرة", 1: "المستوى قبل أي حاجة", 2: "اللي بيحدد نجاح الدورة", 4: "المواعيد", 8: "الشهادة"},
        "en": {0: "The short answer", 1: "The level comes first", 2: "What decides whether it works", 4: "The times", 8: "The certificate"},
        "fr": {0: "La réponse courte", 1: "Le niveau d'abord", 2: "Ce qui décide de la réussite", 4: "Les horaires", 8: "Le certificat"},
    },
    "accredited-english-certificate": {
        "ar": {0: "الإجابة المختصرة", 1: "تلات أنواع من الشهادات", 4: "سؤال قبل ما تدفع", 6: "إمتى الشهادة بتفرق", 7: "عندنا إيه"},
        "en": {0: "The short answer", 1: "Three kinds of certificate", 4: "A question before you pay", 6: "When a certificate matters", 7: "What we issue"},
    },
    "english-course-prices": {
        "ar": {0: "الإجابة المختصرة", 2: "المستوى", 6: "إزاي تقارن عرضين", 8: "قبل ما تدفع"},
        "en": {0: "The short answer", 2: "The level", 6: "How to compare two offers", 8: "Before you pay"},
    },
    "english-course-mansoura": {
        "ar": {0: "الإجابة المختصرة", 3: "المحاضرة هي اللي تحكم", 5: "بعد كل محاضرة", 8: "اسأل عن الشهادة"},
        "en": {0: "The short answer", 3: "The lecture is what tells you", 5: "After every lecture", 8: "Ask about the certificate"},
    },
    "english-course-online-egypt": {
        "ar": {0: "الإجابة المختصرة", 2: "تلات أنواع من الدورات الأونلاين", 6: "القياس: امتحان كل مستوى", 8: "الشهادة"},
        "en": {0: "The short answer", 2: "Three kinds of online course", 6: "Measurement: a test every level", 8: "The certificate"},
    },
    "english-course-kids-first-level": {
        "ar": {0: "الإجابة المختصرة", 2: "أول مستوى بيمشي إزاي", 7: "الأهل بيعرفوا إيه؟", 9: "قبل ما تحجز"},
        "en": {0: "The short answer", 2: "How the first level runs", 7: "What parents get", 9: "Before you book"},
    },
    "learn-english-as-an-adult": {
        "ar": {0: "السن ليس العقبة", 4: "استمع إلى ما تفهمه", 8: "سجّل صوتك واستمع إليه"},
        "en": {0: "Your age is not the obstacle", 4: "Listen to what you understand", 8: "Record yourself and listen back"},
    },
    "raise-a-child-who-loves-english": {
        "ar": {0: "الطفل يحب التجربة", 4: "في السن الصغيرة: يسمع ويجرب", 8: "دعه يعلّمك"},
        "en": {0: "A child loves the experience", 4: "At a young age: hear it, try it", 8: "Let them teach you"},
    },
    "job-interview-questions": {
        "ar": {0: "حدثني عن نفسك", 4: "نقاط الضعف", 8: "هل لديك أسئلة لنا؟"},
        "en": {0: "Tell me about yourself", 4: "Your weaknesses", 8: "Do you have any questions for us?"},
    },
    "ielts-academic-vs-general": {
        "ar": {0: "من يحتاج أي اختبار؟", 4: "الفرق بين الاختبارين", 8: "اختر ما تطلبه جهتك"},
        "en": {0: "Who needs which test?", 4: "How the two tests differ", 8: "Choose what your institution asks for"},
    },
    "30-day-speaking-plan": {
        "ar": {0: "المشكلة أنك لا تتكلم", 4: "الأسبوع الثاني: الأسئلة", 8: "خطأ واحد في اليوم"},
        "en": {0: "The problem is that you do not speak", 4: "Week two: questions", 8: "One mistake a day"},
    },
    "pronunciation-mistakes": {
        "ar": {0: "الأخطاء ليست في الإنجليزية", 4: "أصوات لا توجد في لغتك", 8: "لا تنطق الكلمة كما تُكتب"},
        "en": {0: "The mistakes are not about English", 4: "Sounds your language does not have", 8: "Do not say it as it is written"},
    },
    "remember-vocabulary": {
        "ar": {0: "المشكلة هي النسيان", 4: "تعلّم الكلمة مع ما تصاحبه", 8: "خمس كلمات في اليوم"},
        "en": {0: "The problem is forgetting", 4: "Learn the word with its pairings", 8: "Five words a day"},
    },
    "english-at-work": {
        "ar": {0: "إنجليزية العمل ليست إنجليزية الامتحان", 4: "جمل قصيرة", 8: "إذا لم تفهم، اسأل"},
        "en": {0: "Work English is not exam English", 4: "Short sentences", 8: "If you do not understand, ask"},
    },
}


CATEGORIES_FR = {
    "local": "À Mansoura",
    "parents": "Pour les parents",
    "work": "Travail",
    "exams": "Examens",
    "skills": "Compétences",
}


def label(slug, lang):
    if lang == "fr":
        return CATEGORIES_FR.get(CATEGORY[slug], CATEGORIES[CATEGORY[slug]][0])
    """The category name in the reader's language."""
    en, ar = CATEGORIES[CATEGORY[slug]]
    return ar if lang == "ar" else en


def view(a, lang):
    """The block to render for one article: its own language, or English when it is not written in that one."""
    return a.get(lang) or a.get("en") or a.get("ar")


def reading_minutes(a, lang):
    """Words at a reading pace of 200 a minute, never less than one minute."""
    words = sum(len(p.split()) for p in view(a, lang)["body"])
    return max(1, round(words / 200))


def reading_label(n, lang):
    """The words after the number: Arabic takes a singular for one minute."""
    if lang == "ar":
        return "دقيقة قراءة" if n == 1 else "دقائق قراءة"
    if lang == "fr":
        return "min de lecture" if n == 1 else "min de lecture"
    return "min read"


def related(slug, articles, n=3):
    """Other articles, the ones in the same category first, then the rest in their own order."""
    cat = CATEGORY[slug]
    same = [a for a in articles if a["slug"] != slug and CATEGORY[a["slug"]] == cat]
    other = [a for a in articles if a["slug"] != slug and CATEGORY[a["slug"]] != cat]
    return (same + other)[:n]

SECTIONS["start-english-from-zero"] = {
    "ar": {1: "ابدأ بالصوت، لا بالحرف", 3: "أول 300 كلمة", 4: "جملة واحدة كل يوم",
           5: "الاستماع قبل الكلام", 6: "القراءة بصوت عالٍ", 7: "القواعد ليست نقطة البداية",
           8: "أشهر خطأ في الشهر الأول", 9: "كيف تقيس تقدمك", 10: "منهج أم تطبيق؟"},
    "en": {1: "Start with sound, not letters", 3: "The first 300 words", 4: "One sentence a day",
           5: "Listening before speaking", 6: "Reading aloud", 7: "Grammar is not the starting point",
           8: "The commonest mistake of month one", 9: "How to measure progress", 10: "A course or an app?"},
}

SECTIONS["ielts-band-scores"] = {
    "ar": {1: "الدرجات من 9 لـ 0", 3: "إزاي الدرجة الكلية بتتحسب", 5: "الأكاديمي والجنرال",
           6: "الدرجة المطلوبة بتحددها الجهة", 7: "مدة الصلاحية", 8: "خطة قبل ما تحجز"},
    "en": {1: "The bands, from 9 to 0", 3: "How the overall band is worked out", 5: "Academic and General Training",
           6: "The score is set by the organisation", 7: "How long a result lasts", 8: "A plan before you book"},
}


# The day each article was written and last changed, and the line under the title that says so.
# An article without an entry prints no date line, so the older articles are untouched.
DATES = {
    "english-course-online-gulf": ("2026-12-17", "2026-12-17"),
    "english-for-arabic-speakers-in-europe": ("2026-12-17", "2026-12-17"),
    "placement-test-what-it-measures": ("2026-12-17", "2026-12-17"),
    "online-english-for-kids": ("2026-12-17", "2026-12-17"),
    "conversation-with-nobody-to-practise-with": ("2026-12-17", "2026-12-17"),
    "call-centre-english-egypt": ("2026-12-17", "2026-12-17"),
    "english-you-forgot": ("2026-12-17", "2026-12-17"),
    "child-between-three-languages": ("2026-12-17", "2026-12-17"),
    "cours-anglais-en-ligne-maghreb": ("2026-12-17", "2026-12-17"),
    "accredited-english-certificate": ("2026-12-17", "2026-12-17"),
}

_MONTHS = {1: "يناير", 2: "فبراير", 3: "مارس", 4: "أبريل", 5: "مايو", 6: "يونيو",
           7: "يوليو", 8: "أغسطس", 9: "سبتمبر", 10: "أكتوبر", 11: "نوفمبر", 12: "ديسمبر"}
_FR_MONTHS = {1: "janvier", 2: "février", 3: "mars", 4: "avril", 5: "mai", 6: "juin",
              7: "juillet", 8: "août", 9: "septembre", 10: "octobre", 11: "novembre", 12: "décembre"}

_EN_MONTHS = {1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr", 5: "May", 6: "Jun",
              7: "Jul", 8: "Aug", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Dec"}


def _day(iso, lang):
    """A date as the page writes it: Latin digits in both languages, the month in words."""
    y, m, d = (int(x) for x in iso.split("-"))
    months = _MONTHS if lang == "ar" else (_FR_MONTHS if lang == "fr" else _EN_MONTHS)
    return "%d %s %d" % (d, months[m], y)


def date_line(slug, lang):
    """Published and last updated, for the line under the title. Empty when the article has no entry."""
    got = DATES.get(slug)
    if not got:
        return ""
    pub, upd = got
    if lang == "ar":
        return "نُشر %s · آخر تحديث %s" % (_day(pub, "ar"), _day(upd, "ar"))
    if lang == "fr":
        return "Publié le %s · Mis à jour le %s" % (_day(pub, "fr"), _day(upd, "fr"))
    return "Published %s · Updated %s" % (_day(pub, "en"), _day(upd, "en"))
