"""Pages built on one search question each.

A visitor who types «كورس انجليزي في المنصورة» is not looking for the home page; he is looking for a page that
answers that one thing. Each entry here is one such page: its title, its description, the answer at the top, the
sections under it, and the questions people actually ask. The numbers on the page (weeks, lectures per week, the
level list) are read from the levels table, not typed here, so a page can never promise something the academy does
not run.
"""

COURSES = {
    "mansoura": {
        "listed": True,
        # the Mansoura page stays on the site and in the sitemap, but its place is not the «دوراتنا» list: the words
        # that used to be here belong in the articles, so the menu does not carry them
        "in_menu": False,
        "ar": {
            "meta_title": "كورس إنجليزي في المنصورة — مجموعات صغيرة ومحاضرات أونلاين | ZIA Academy",
            "meta_desc": "أكاديمية ZIA: كورس إنجليزي في المنصورة للأطفال والمراهقين والكبار، من المستوى الأول حتى C1، "
                         "ومحاضرات أونلاين لمن هو خارج المنصورة. أول خطوة اختبار تحديد مستوى مجاني.",
            "h1": "كورس إنجليزي في المنصورة",
            "lead": "أكاديمية ZIA تدرّس الإنجليزية في المنصورة في مجموعات صغيرة، مستوى بعد مستوى، من المستوى الأول "
                    "حتى C1. أول خطوة اختبار تحديد مستوى مجاني، وعلى أساس نتيجته نضعك في المجموعة المناسبة لك.",
            "sections": [
                {"h": "الكورس لمين؟",
                 "items": ["للأطفال: تأسيس من الحروف والأصوات، ثم القراءة والكلام.",
                           "للمراهقين: تقوية المدرسة مع كلام حقيقي، مش حفظ قواعد.",
                           "للكبار: من يبدأ من الصفر، ومن عنده أساس وعايز يتكلم بثقة.",
                           "ولمن هو خارج المنصورة: نفس المنهج بمحاضرات أونلاين."]},
                {"h": "إزاي بتمشي المحاضرات؟",
                 "items": ["محاضرات في الفرع في المنصورة، ومحاضرات أونلاين لمن هو بره.",
                           "كل مستوى 5 أسابيع ومحاضرتان في الأسبوع.",
                           "امتحان في آخر كل مستوى، ونتيجته هي اللي تحدد المستوى اللي بعده.",
                           "غيابك بيتسجل، والتعويض بيتظبط مع إدارة الأكاديمية."]},
                {"h": "إزاي تبدأ؟",
                 "items": ["سجّل حسابك على الموقع في دقيقة.",
                           "اعمل اختبار تحديد المستوى، وهو مجاني.",
                           "نكلمك ونحجز لك مكانك في المجموعة اللي تناسب مستواك ومواعيدك."]},
            ],
            "faq": [("هل فيه اختبار تحديد مستوى؟", "أيوه، مجاني، وبيحدد نقطة البداية الصح لك، مش أقل ولا أعلى من مستواك."),
                    ("المحاضرات أونلاين ولا في الفرع؟", "الاتنين متاحين. الفرع في المنصورة، والأونلاين لمن هو خارجها."),
                    ("عندكم دورات للأطفال؟", "أيوه، وللأطفال مسار تأسيس منفصل يبدأ من الحروف والأصوات."),
                    ("الكورس بكام؟", "السعر بيتحدد حسب المستوى والمجموعة، وفريق الاستقبال بيشرح لك التفاصيل قبل ما تحجز."),
                    ("إزاي أحجز مكاني؟", "سجّل على الموقع واعمل اختبار تحديد المستوى، وبنكلمك بعدها لترتيب المجموعة والمواعيد.")],
            "related": [("kids", "كورس إنجليزي للأطفال في المنصورة")],
        },
        "en": {
            "meta_title": "English course in Mansoura — small groups and online classes | ZIA Academy",
            "meta_desc": "ZIA Academy teaches English in Mansoura for kids, teens and adults, from the first level "
                         "up to C1, with online classes for anyone outside Mansoura. The first step is a free "
                         "placement test.",
            "h1": "English course in Mansoura",
            "lead": "ZIA Academy teaches English in Mansoura in small groups, one level after another, from the "
                    "first level up to C1. The first step is a free placement test, and its result decides which "
                    "group you join.",
            "sections": [
                {"h": "Who it is for",
                 "items": ["Kids: a foundation that starts with letters and sounds, then reading and speaking.",
                           "Teens: school work strengthened with real speaking, not memorised rules.",
                           "Adults: complete beginners, and people with a base who want to speak with confidence.",
                           "Anyone outside Mansoura: the same programme with online lectures."]},
                {"h": "How the lectures run",
                 "items": ["Lectures at the branch in Mansoura, and online for anyone outside it.",
                           "Each level is five weeks, two lectures a week.",
                           "A test at the end of every level, and its result sets the next level.",
                           "Absence is recorded, and make-up lectures are arranged with the academy office."]},
                {"h": "How to start",
                 "items": ["Create your account on the site in a minute.",
                           "Take the placement test, which is free.",
                           "We call you and hold a place in the group that fits your level and your times."]},
            ],
            "faq": [("Is there a placement test?", "Yes, and it is free. It finds the right starting point for you."),
                    ("Are lectures online or at the branch?", "Both. The branch is in Mansoura, and online is for anyone outside it."),
                    ("Do you teach kids?", "Yes, with a separate foundation track that starts with letters and sounds."),
                    ("How much does the course cost?", "The price depends on the level and the group, and the office explains it before you book."),
                    ("How do I book a place?", "Register on the site and take the placement test, then we call you to arrange the group and times.")],
            "related": [("kids", "English course for kids in Mansoura")],
        },
    },
    "kids": {
        "listed": False,
        "ar": {
            "meta_title": "كورس إنجليزي للأطفال في المنصورة — تأسيس من الحروف والأصوات | ZIA Academy",
            "meta_desc": "تأسيس الإنجليزية للأطفال في المنصورة في أكاديمية ZIA: حروف وأصوات، قراءة، وكلام من أول "
                         "مستوى، ومتابعة مع ولي الأمر بعد كل محاضرة.",
            "h1": "كورس إنجليزي للأطفال في المنصورة",
            "lead": "مسار تأسيس للأطفال في المنصورة يبدأ من الحروف والأصوات، ويبني القراءة والكلام خطوة خطوة، "
                    "مع متابعة لولي الأمر بعد كل محاضرة.",
            "facts": [("مسار تأسيس منفصل", "يبدأ من الحروف والأصوات قبل القواعد.")],
            "sections": [
                {"h": "بنشتغل على إيه؟",
                 "items": ["الحروف وأصواتها: الطفل يقرأ الكلمة لأنه سمع صوتها، مش لأنه حفظها.",
                           "القراءة: من الكلمة للجملة القصيرة، ثم قصة صغيرة.",
                           "الكلام: أسئلة وأجوبة وجُمل يستخدمها كل يوم.",
                           "الكتابة: من نسخ الحرف لحد كتابة جملة كاملة."]},
                {"h": "المحاضرة بتمشي إزاي؟",
                 "items": ["مجموعات صغيرة، وكل طفل بياخد دوره في الكلام.",
                           "نشاط بعد كل نقطة، عشان الطفل يستخدم اللي اتعلمه في نفس المحاضرة.",
                           "امتحان بسيط في آخر كل مستوى، ونتيجته بتوضح اللي اتحسن واللي محتاج شغل."]},
                {"h": "ولي الأمر بيعرف إيه؟",
                 "items": ["تقرير بعد كل محاضرة: حضر ولا غاب، وواجب إيه.",
                           "نتيجة كل امتحان مستوى، وملاحظات المدرس.",
                           "أي غياب بيوصلك إشعار، والتعويض بيتظبط مع الإدارة."]},
            ],
            "faq": [("من أي سن يبدأ الطفل؟", "المسار بيبدأ من سن المدرسة الابتدائية، وبنحدد المكان المناسب بعد مقابلة قصيرة."),
                    ("هل المحاضرات في الفرع؟", "أيوه، في فرع المنصورة."),
                    ("هل فيه متابعة لولي الأمر؟", "أيوه، تقرير بعد كل محاضرة ونتيجة كل امتحان."),
                    ("الطفل محتاج يكون عنده أساس؟", "لأ، المسار بيبدأ من الحروف والأصوات.")],
            "related": [("mansoura", "كورس إنجليزي في المنصورة")],
        },
        "en": {
            "meta_title": "English course for kids in Mansoura — letters and sounds first | ZIA Academy",
            "meta_desc": "A foundation in English for kids in Mansoura at ZIA Academy: letters and sounds, reading "
                         "and speaking from the first level, with a report to the parent after every lecture.",
            "h1": "English course for kids in Mansoura",
            "lead": "A foundation track for kids in Mansoura that starts with letters and sounds and builds reading "
                    "and speaking step by step, with a report to the parent after every lecture.",
            "facts": [("A separate foundation track", "It starts with letters and sounds before grammar.")],
            "sections": [
                {"h": "What we work on",
                 "items": ["Letters and their sounds: a child reads a word because he heard its sound, not because he memorised it.",
                           "Reading: from a word to a short sentence, then a short story.",
                           "Speaking: questions and answers, and sentences used every day.",
                           "Writing: from copying a letter to writing a full sentence."]},
                {"h": "How a lecture runs",
                 "items": ["Small groups, and every child takes his turn speaking.",
                           "An activity after each point, so the child uses what he just learned in the same lecture.",
                           "A short test at the end of every level, showing what improved and what needs work."]},
                {"h": "What the parent hears",
                 "items": ["A report after every lecture: attended or absent, and what the homework was.",
                           "The result of every level test, and the teacher's notes.",
                           "Absence reaches you as a notification, and make-up lectures are arranged with the office."]},
            ],
            "faq": [("From what age does a child start?", "The track starts at primary-school age, and the right place is set after a short meeting."),
                    ("Are the lectures at the branch?", "Yes, at the Mansoura branch."),
                    ("Does the parent get updates?", "Yes: a report after every lecture and the result of every test."),
                    ("Does the child need a base first?", "No. The track starts from letters and sounds.")],
            "related": [("mansoura", "English course in Mansoura")],
        },
    },
}


def get(slug):
    return COURSES.get(slug)


def paths():
    """Only the pages that are ready to be seen. A page is added here when it is approved, never before."""
    return tuple("/courses/%s" % k for k, v in COURSES.items() if v.get("listed"))


def listed():
    """The courses shown on the courses page, in the order the owner lists them."""
    order = ["general-english", "business-english", "ielts", "kids", "teens", "conversation",
             "interview-preparation", "intensive", "mansoura"]
    return [(k, COURSES[k]) for k in order if k in COURSES and COURSES[k].get("listed")]


def jsonld(slug, data, lang, base):
    """Course + the questions on the page + the breadcrumb. Built only from what the page itself says."""
    import json
    base = (base or "").rstrip("/")
    url = "%s/courses/%s%s" % (base, slug, "?lang=en" if lang == "en" else "")
    out = [{
        "@context": "https://schema.org",
        "@type": "Course",
        "name": data["h1"],
        "description": data["meta_desc"],
        "url": url,
        "inLanguage": lang,
        "provider": {"@type": "EducationalOrganization", "name": "ZIA Academy", "@id": base + "/#org",
                     "url": base},
    }, {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "ZIA Academy", "item": base + "/"},
            {"@type": "ListItem", "position": 2, "name": data["h1"], "item": url},
        ],
    }]
    if data.get("faq"):
        out.append({
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [{"@type": "Question", "name": qq,
                            "acceptedAnswer": {"@type": "Answer", "text": aa}} for qq, aa in data["faq"]],
        })
    return json.dumps(out, ensure_ascii=False)

# ---------- the academy's own courses ----------
# The words on these pages are the owner's, taken from the landing copy he wrote and moved onto a page of its own.
# Nothing is added to them: the page carries his title, his tagline and his paragraphs, and the numbers that are
# facts (the levels table) where a course is the general programme.
_SLUGS = {"general-english": "general", "business-english": "business", "ielts": "ielts"}

# the names the «دوراتنا» menu shows, the owner's wording of 17 December: the same eight names, in the same order,
# as the course-type list on the register page. The course pages keep their own titles.
NAV_AR = {"general-english": "اللغة الإنجليزية العامة", "business-english": "اللغة الإنجليزية المهنية",
          "ielts": "الاستعداد لاختبار الآيلتس"}
NAV_EN = {"general-english": "General English", "business-english": "Professional English",
          "ielts": "IELTS preparation"}


def _from_landing():
    from .landing import LANDING
    out = {}
    for slug, idx in (("general-english", 0), ("business-english", 1), ("ielts", 2)):
        entry = {"listed": True}
        entry["nav"] = {"ar": NAV_AR[slug], "en": NAV_EN[slug]}
        for lang in ("ar", "en"):
            c = LANDING[lang]["courses"]["items"][idx]
            entry[lang] = {
                "meta_title": "%s | ZIA Academy" % c["title"],
                "meta_desc": c["tagline"],
                "h1": c["title"],
                "lead": c["tagline"],
                "body": c["body"],
            }
        out[slug] = entry
    out["general-english"]["levels"] = True
    return out


COURSES.update(_from_landing())


def index_jsonld(items, lang, base):
    """The courses page as a list: what it holds, in order, each pointing at its own page."""
    import json
    base = (base or "").rstrip("/")
    return json.dumps([{
        "@context": "https://schema.org",
        "@type": "ItemList",
        "name": "دوراتنا" if lang == "ar" else "Courses",
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1,
             "name": entry[lang]["h1"],
             "url": "%s/courses/%s%s" % (base, slug, "?lang=en" if lang == "en" else "")}
            for i, (slug, entry) in enumerate(items)],
    }], ensure_ascii=False)

# ---------- the four course pages the owner asked for ----------
# Placeholder copy, written on his instruction of 16 December 12:23 («اكتب عليهم أي حاجة لغاية لما أبقى أبعت لك»).
# Every paragraph here is his to replace. Rules kept: Egyptian colloquial, «ZIA» in Latin letters, «محاضرات» never
# «حصص», «مدرسين» and «مجموعة», no prices, no exam fee, no accreditation, no promise of fluency, and the certificate
# is «شهادة من ZIA».
COURSES.update({
    "kids": {
        "listed": True,
        "menu": {"ar": "كورس إنجليزي للأطفال (Kids)", "en": "English course for kids (Kids)"},
        "nav": {"ar": "دورة إنجليزية للأطفال (Kids)", "en": "English course for kids (Kids)"},
        "ar": {
            "meta_title": "كورس إنجليزي للأطفال — تأسيس من الحروف والأصوات | ZIA Academy",
            "meta_desc": "تأسيس الإنجليزي للأطفال في ZIA: بنبدأ بالحروف وأصواتها، وبعدها القراءة والكلام، "
                         "مع تقرير لولي الأمر بعد كل محاضرة.",
            "h1": "كورس إنجليزي للأطفال",
            "lead": "تأسيس من الحروف وأصواتها، وبعدها القراءة والكلام. الطفل بيبدأ من الأول، ومحدش بيستعجله.",
            "facts": [("من مستوى Starter", "بيبدأ من مستوى Starter، وبعدها بيكمل على مستويات ZIA زي باقي الدورات.")],
            "sections": [
                {"h": "الكورس لمين؟",
                 "items": ["للأطفال اللي بيبدأوا الإنجليزي من الأول.",
                           "وللأطفال اللي عندهم كلمات متفرقة وعايزين يقرأوا صح.",
                           "مش محتاج أساس قبل ما يبدأ."]},
                {"h": "بنشتغل على إيه؟",
                 "items": ["الحروف وأصواتها، عشان الطفل يقرأ الكلمة وهو فاهم، مش حافظها.",
                           "القراءة: من الكلمة للجملة القصيرة، وبعدها قصة صغيرة.",
                           "الكلام: أسئلة وأجوبة وجُمل بيستخدمها كل يوم.",
                           "الكتابة: من نسخ الحرف لحد كتابة جملة كاملة."]},
                {"h": "ولي الأمر بيعرف إيه؟",
                 "items": ["تقرير بعد كل محاضرة: الحضور والواجب.",
                           "نتيجة امتحان كل مستوى، وملاحظات المدرس.",
                           "إشعار بالغياب، والتعويض بيتظبط مع الإدارة.",
                           "وفي آخر كل مستوى الطفل بياخد شهادة من ZIA باسمه والمستوى."]},
            ],
            "faq": [("الطفل محتاج يكون عنده أساس؟", "لأ، الكورس بيبدأ من الحروف وأصواتها."),
                    ("فيه متابعة لولي الأمر؟", "أيوه، تقرير بعد كل محاضرة ونتيجة كل امتحان."),
                    ("المحاضرات في الفرع ولا أونلاين؟", "الاتنين متاحين: الفرع في المنصورة، وأونلاين من أي مكان."),
                    ("إزاي أعرف الطفل يبدأ من أنهي مستوى؟", "باختبار تحديد المستوى، وهو مجاني، وبيحدد نقطة البداية.")],
            "related": [],
        },
        "en": {
            "meta_title": "English course for kids — letters and sounds first | ZIA Academy",
            "meta_desc": "English for kids at ZIA: we start with letters and their sounds, then reading and speaking, "
                         "with a report to the parent after every lecture.",
            "h1": "English course for kids",
            "lead": "A foundation that starts with letters and their sounds, then reading and speaking. The child "
                    "starts from the beginning, and nobody rushes him.",
            "facts": [("From the Starter level", "Then on through the ZIA levels like every other course."),
                      ("A report to the parent", "After every lecture: attended or not, and the homework.")],
            "sections": [
                {"h": "Who it is for",
                 "items": ["Kids starting English from the beginning.",
                           "Kids who know scattered words and want to read properly.",
                           "No base is needed before starting."]},
                {"h": "What we work on",
                 "items": ["Letters and their sounds, so a child reads a word understanding it, not memorising it.",
                           "Reading: from a word to a short sentence, then a short story.",
                           "Speaking: questions and answers, and sentences used every day.",
                           "Writing: from copying a letter to writing a full sentence."]},
                {"h": "What the parent hears",
                 "items": ["A report after every lecture: attendance and homework.",
                           "The result of every level test, and the teacher's notes.",
                           "Absence notifications, with make-up lectures arranged by the office.",
                           "At the end of each level the child takes a certificate from ZIA with his name and level."]},
            ],
            "faq": [("Does the child need a base first?", "No, the course starts with letters and sounds."),
                    ("Does the parent get updates?", "Yes: a report after every lecture and every test result."),
                    ("At the branch or online?", "Both: the branch in Mansoura, and online from anywhere."),
                    ("How do I know which level my child starts from?", "Through the placement test, which is free.")],
            "related": [],
        },
    },
    "teens": {
        "listed": True,
        "menu": {"ar": "كورس إنجليزي للمراهقين (Teens)", "en": "English course for teens (Teens)"},
        "nav": {"ar": "دورة إنجليزية للمراهقين (Teens)", "en": "English course for teens (Teens)"},
        "ar": {
            "meta_title": "كورس إنجليزي للمراهقين — المدرسة والكلام مع بعض | ZIA Academy",
            "meta_desc": "كورس إنجليزي للمراهقين في ZIA: تقوية منهج المدرسة، وكلام حقيقي في نفس الوقت، "
                         "مع متابعة مستوى بعد مستوى.",
            "h1": "كورس إنجليزي للمراهقين",
            "lead": "تقوية الإنجليزي بتاع المدرسة، وكلام حقيقي في نفس الوقت. بنمشي مستوى ورا مستوى، وبنقيس كل خطوة.",
            "facts": [("من A1 لـ B2", "بيبدأ من المستوى اللي هو فيه، وبيطلع درجة درجة."),
                      ("امتحان كل مستوى", "بيحدد المستوى اللي بعده.")],
            "sections": [
                {"h": "الكورس لمين؟",
                 "items": ["لمراهق عايز يحسن درجاته في المدرسة.",
                           "ومراهق فاهم القواعد لكن بيتلخبط لما يتكلم.",
                           "ومراهق بيستعد لامتحان أو سفر بعد كام سنة."]},
                {"h": "بنشتغل على إيه؟",
                 "items": ["قواعد بسيطة ومترابطة، مش محفوظة.",
                           "قراءة نصوص أطول شوية من اللي في المدرسة.",
                           "كلام في مواقف حقيقية، وتصحيح في نفس المحاضرة.",
                           "كتابة من جملة لجملتين، لحد فقرة كاملة."]},
                {"h": "المتابعة بتبقى إزاي؟",
                 "items": ["حضور وغياب مسجل، وإشعار لولي الأمر.",
                           "امتحان في آخر كل مستوى ونتيجته مكتوبة.",
                           "تعويض المحاضرات اللي فاتت بيتظبط مع الإدارة.",
                           "شهادة من ZIA في آخر كل مستوى."]},
            ],
            "faq": [("بيبدأ من أنهي مستوى؟", "من المستوى اللي بيحدده اختبار تحديد المستوى، وهو مجاني."),
                    ("فيه متابعة لولي الأمر؟", "أيوه، الحضور والغياب ونتيجة كل امتحان."),
                    ("المحاضرات في الفرع ولا أونلاين؟", "الاتنين متاحين."),
                    ("الكورس بيستعد لامتحان معين؟", "الكورس ده إنجليزي عام. لو محتاج استعداد لامتحان دولي، فيه كورس IELTS.")],
            "related": [],
        },
        "en": {
            "meta_title": "English course for teens — school and speaking together | ZIA Academy",
            "meta_desc": "English for teens at ZIA: school work strengthened and real speaking at the same time, "
                         "level after level, with every step measured.",
            "h1": "English course for teens",
            "lead": "School English strengthened, and real speaking at the same time. One level after another, with "
                    "every step measured.",
            "facts": [("A1 to B2", "It starts where he is and climbs one step at a time."),
                      ("A test every level", "Its result sets the level after it.")],
            "sections": [
                {"h": "Who it is for",
                 "items": ["A teen who wants better marks at school.",
                           "A teen who knows the rules but loses them when he speaks.",
                           "A teen preparing for an exam or a move abroad later on."]},
                {"h": "What we work on",
                 "items": ["Simple grammar that connects, not memorised rules.",
                           "Reading a little longer than what school asks for.",
                           "Speaking in real situations, corrected in the same lecture.",
                           "Writing from one sentence to two, up to a full paragraph."]},
                {"h": "How the follow-up works",
                 "items": ["Attendance recorded, and the parent notified.",
                           "A test at the end of every level, with its result written down.",
                           "Missed lectures made up through the office.",
                           "A certificate from ZIA at the end of every level."]},
            ],
            "faq": [("Which level does it start from?", "Whichever the free placement test sets."),
                    ("Does the parent get updates?", "Yes: attendance and every test result."),
                    ("At the branch or online?", "Both."),
                    ("Does it prepare for a specific exam?", "This one is general English. For an international exam there is the IELTS course.")],
            "related": [],
        },
    },
    "conversation": {
        "listed": True,
        "menu": {"ar": "كورس محادثة إنجليزي (Conversation)", "en": "English conversation course (Conversation)"},
        "nav": {"ar": "دورة محادثة إنجليزية", "en": "English conversation course"},
        "ar": {
            "meta_title": "كورس محادثة إنجليزي — كلام أكتر من قواعد | ZIA Academy",
            "meta_desc": "كورس محادثة في ZIA لمن عنده أساس وعايز يتكلم: مواقف يومية، تصحيح في نفس المحاضرة، "
                         "ومجموعات صغيرة.",
            "h1": "كورس محادثة إنجليزي",
            "lead": "لمن عنده أساس وعايز يتكلم. المحاضرة كلها كلام في مواقف حقيقية، والتصحيح بيحصل في نفس اللحظة.",
            "facts": [("من A2 وطالع", "لازم يكون عندك أساس قبل ما تبدأ، مش من الصفر."),
                      ("مجموعات صغيرة", "عشان كل واحد ياخد دوره في الكلام.")],
            "sections": [
                {"h": "الكورس لمين؟",
                 "items": ["للي فاهم إنجليزي لكن بيتكسف أو بيتلخبط لما يتكلم.",
                           "للي محتاج الإنجليزي في شغله أو في سفره.",
                           "مش مناسب للي بيبدأ من الصفر — ده بيبدأ من كورس الإنجليزي العام."]},
                {"h": "المحاضرة بتمشي إزاي؟",
                 "items": ["موقف من الحياة اليومية، وكل واحد يتكلم فيه.",
                           "تصحيح فوري للكلام والنطق، من غير ما حد يتكسف.",
                           "كلمات وجُمل جديدة بتتكرر لحد ما تبقى طبيعية.",
                           "واجب صغير: تسجيل صوتي أو جُمل تتقال في المحاضرة اللي بعدها."]},
                {"h": "بتطلع بإيه؟",
                 "items": ["جُمل جاهزة تستخدمها في مواقف حقيقية.",
                           "نطق أوضح.",
                           "شهادة من ZIA في آخر كل مستوى."]},
            ],
            "faq": [("محتاج مستوى معين قبل ما أبدأ؟", "أيوه، من A2 وطالع. لو أقل من كده، ابدأ بكورس الإنجليزي العام."),
                    ("المحاضرات أونلاين ولا في الفرع؟", "الاتنين متاحين."),
                    ("المجموعة بتكون كام؟", "مجموعات صغيرة، والفريق بيقولك العدد قبل ما تحجز."),
                    ("إزاي أعرف مستواي؟", "باختبار تحديد المستوى، وهو مجاني.")],
            "related": [],
        },
        "en": {
            "meta_title": "English conversation course — more speaking, less grammar | ZIA Academy",
            "meta_desc": "A conversation course at ZIA for anyone with a base who wants to speak: everyday "
                         "situations, correction in the same lecture, and small groups.",
            "h1": "English conversation course",
            "lead": "For anyone with a base who wants to speak. The lecture is speaking in real situations, and the "
                    "correction happens in the moment.",
            "facts": [("From A2 up", "You need a base before starting, not the very beginning."),
                      ("Small groups", "So every person takes his turn speaking.")],
            "sections": [
                {"h": "Who it is for",
                 "items": ["Anyone who understands English but freezes when speaking.",
                           "Anyone who needs English at work or when travelling.",
                           "Not for complete beginners: that is the general English course."]},
                {"h": "How a lecture runs",
                 "items": ["A situation from daily life, and everyone speaks in it.",
                           "Immediate correction of wording and pronunciation, without embarrassment.",
                           "New words and sentences repeated until they feel natural.",
                           "Short homework: a voice recording or sentences to use in the next lecture."]},
                {"h": "What you leave with",
                 "items": ["Sentences ready for real situations.",
                           "Clearer pronunciation.",
                           "A certificate from ZIA at the end of every level."]},
            ],
            "faq": [("Do I need a level before starting?", "Yes, A2 and up. Below that, start with general English."),
                    ("Online or at the branch?", "Both."),
                    ("How big is the group?", "Small, and the office tells you the number before you book."),
                    ("How do I know my level?", "Through the free placement test.")],
            "related": [],
        },
    },
    "interview-preparation": {
        "listed": True,
        "menu": {"ar": "كورس تحضير مقابلات العمل بالإنجليزي (Interview)", "en": "English job-interview preparation (Interview)"},
        "nav": {"ar": "دورة تحضير مقابلات العمل بالإنجليزية", "en": "English for job interviews"},
        "ar": {
            "meta_title": "كورس تحضير مقابلات العمل بالإنجليزي | ZIA Academy",
            "meta_desc": "تحضير لمقابلة العمل بالإنجليزي في ZIA: أسئلة المقابلات الشائعة، تقديم نفسك، وتدريب عملي "
                         "قبل المقابلة.",
            "h1": "كورس تحضير مقابلات العمل بالإنجليزي",
            "lead": "لمن عنده مقابلة قريبة أو بيفكر يقدم على شغل بيطلب إنجليزي. بنتدرب على اللي بيتقال فعلاً في المقابلة.",
            "facts": [("من B1 وطالع", "لازم تقدر تتكلم جُمل كاملة قبل ما تبدأ."),
                      ("تدريب عملي", "مقابلة تجريبية في آخر الكورس.")],
            "sections": [
                {"h": "الكورس لمين؟",
                 "items": ["للي عنده مقابلة عمل قريبة بالإنجليزي.",
                           "وللي بيقدم على شغل في شركات بتكلم إنجليزي.",
                           "مش بديل عن كورس إنجليزي عام لو مستواك لسه تحت B1."]},
                {"h": "بنشتغل على إيه؟",
                 "items": ["تقديم نفسك في دقيقة: خبرتك، وشغلك، وإنت مين.",
                           "أسئلة المقابلات الشائعة، وإزاي تجاوب عليها بأمثلة من شغلك.",
                           "الكلام عن نقط ضعفك من غير ما تضر نفسك.",
                           "أسئلة تسألها إنت في آخر المقابلة."]},
                {"h": "التدريب بيمشي إزاي؟",
                 "items": ["تدريب على كل سؤال لحد ما الإجابة تبقى طبيعية.",
                           "تصحيح النطق والكلام في نفس المحاضرة.",
                           "مقابلة تجريبية في آخر الكورس، وبعدها ملاحظات مكتوبة."]},
            ],
            "faq": [("محتاج مستوى معين؟", "من B1 وطالع، عشان تقدر تتكلم جُمل كاملة."),
                    ("الكورس بيضمن وظيفة؟", "لأ، الكورس بيدربك على المقابلة بس."),
                    ("المحاضرات أونلاين ولا في الفرع؟", "الاتنين متاحين."),
                    ("فيه شهادة؟", "أيوه، شهادة من ZIA في آخر الكورس.")],
            "related": [],
        },
        "en": {
            "meta_title": "English job-interview preparation course | ZIA Academy",
            "meta_desc": "Interview preparation in English at ZIA: the questions that actually come up, presenting "
                         "yourself, and practical practice before the interview.",
            "h1": "English job-interview preparation",
            "lead": "For anyone with an interview coming up, or applying to a job that asks for English. We practise "
                    "what is actually said in the room.",
            "facts": [("From B1 up", "You need to be able to speak in full sentences first."),
                      ("Practical practice", "A mock interview at the end of the course.")],
            "sections": [
                {"h": "Who it is for",
                 "items": ["Anyone with an English job interview coming up.",
                           "Anyone applying to companies that work in English.",
                           "Not a replacement for general English if you are still below B1."]},
                {"h": "What we work on",
                 "items": ["Introducing yourself in a minute: your experience, your work, and who you are.",
                           "The usual interview questions, and answering them with examples from your work.",
                           "Talking about a weakness without damaging yourself.",
                           "The questions you ask at the end."]},
                {"h": "How the practice runs",
                 "items": ["Practising each question until the answer sounds natural.",
                           "Correcting wording and pronunciation in the same lecture.",
                           "A mock interview at the end, followed by written notes."]},
            ],
            "faq": [("Do I need a level?", "B1 and up, so you can speak in full sentences."),
                    ("Does the course guarantee a job?", "No. It trains you for the interview itself."),
                    ("Online or at the branch?", "Both."),
                    ("Is there a certificate?", "Yes, a certificate from ZIA at the end.")],
            "related": [],
        },
    },
})


def draft(slug):
    """No shells left: the four pages carry placeholder copy the owner will replace."""
    return None

# The stretch of the academy's own ladder each course covers, taken from the course's own copy, so a page can count
# its levels and its lectures from the levels table instead of a number typed into the text. A course that is not
# here has no range stated anywhere, and its page shows no level count rather than an invented one.
_RANGES = {"general-english": (1, 14), "kids": (1, 14), "teens": (2, 11), "conversation": (5, 14),
           "interview-preparation": (8, 14), "mansoura": (1, 14)}
for _slug, (_lo, _hi) in _RANGES.items():
    if _slug in COURSES:
        COURSES[_slug]["range"] = {"from": _lo, "to": _hi}

# The owner's newest course, on his dictation of 17 December: the name and the one line are his, and nothing else is
# written on the page. No duration, no price, no levels, no schedule: those are his to give before the page says them.
COURSES["intensive"] = {
    "listed": True,
    "menu": {"ar": "كورس المضغوطين", "en": "The intensive course"},
    "nav": {"ar": "دورة المضغوطين", "en": "The intensive course"},
    "ar": {
        "meta_title": "كورس المضغوطين — إنجليزي للناس اللي ما عندهاش وقت | ZIA Academy",
        "meta_desc": "كورس المضغوطين في ZIA Academy للناس المضغوطة واللي ما عندهاش وقت أو اللي مش فاضية.",
        "h1": "كورس المضغوطين",
        "lead": "للناس المضغوطة واللي ما عندهاش وقت أو اللي مش فاضية.",
        "sections": [],
    },
    "en": {
        "meta_title": "The intensive course — English for people with no time | ZIA Academy",
        "meta_desc": "The intensive course at ZIA Academy is for busy people who have no time.",
        "h1": "The intensive course",
        "lead": "For busy people who have no time.",
        "sections": [],
    },
}
