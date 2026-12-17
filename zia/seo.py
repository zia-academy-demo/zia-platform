"""Search and answer-engine metadata.

Titles, descriptions, canonical and hreflang links, structured data, robots.txt and sitemap.xml.
Nothing here changes what a visitor reads on a page: it tells search engines and AI answer engines
what the page is, which language it is in, and which pages must stay out of the index.

The site serves Arabic and English from the same address (the choice lives in a cookie), so the
English version of a page is its address with ?lang=en. The canonical link and the hreflang pair
below use exactly that, which is what lets the two languages be indexed separately.
"""
import json
import os
import re
from xml.sax.saxutils import escape

# The address the site will live on. Everything search engines read (canonical, hreflang, sitemap,
# structured data) names this, so launch day is a DNS change rather than a rewrite. Until then the
# app is served from the staging hostname and ZIA_INDEXING stays off.
# The address the site answers on, and whether search engines may read it, are both settings in the database, so the
# move to the real domain is a value typed in the platform and not a code change. The environment variables stay as a
# fallback for a build that has not been through the setup screen yet.
DEFAULT_SITE = os.environ.get("ZIA_PUBLIC_URL", "https://ziaacademy-eg.com").rstrip("/")
BRAND = "ZIA Academy"


def _setting(key, default=""):
    try:
        from .db import get_setting
        return get_setting(key, default)
    except Exception:
        return default


def site():
    """The one host everything search engines read is built from: canonical, hreflang, JSON-LD @id, the logo and the
    share image, the sitemap and the robots line. One value, so nothing can disagree with anything else."""
    v = (_setting("public_base_url", "") or DEFAULT_SITE or "").strip().rstrip("/")
    return v or DEFAULT_SITE


def indexing():
    """Off = every page is noindex and robots.txt does not list the sitemap. On launch day this is one switch."""
    v = _setting("indexing_enabled", "")
    if v == "":
        return os.environ.get("ZIA_INDEXING", "0") == "1"
    return str(v) == "1"


def social_links():
    """The academy's own profiles, for sameAs. Never invented: an invented profile is worse than none, because it
    points the entity at somebody else's page. Facebook (verified 16 Dec as «ZIA Academy | Mansoura») and Instagram
    (verified as «ZIA Academy», @_zia_academy_) are set; YouTube stays empty until he sends it."""
    raw = _setting("social_links", "") or ""
    return [x.strip() for x in raw.replace("\n", ",").split(",") if x.strip().startswith("http")]


def logo():
    return site() + "/static/logo.png"


def og_image():
    return site() + "/static/og-image.png"
PHONE_E164 = "+201558082392"          # fallback: the number published in the site footer, in international form

# The academy's address, as the owner gave it, then corrected on 2026-12-09 to add الزعفران. Kept in Arabic for both languages: it is the
# address the map listing will match, and Egypt addresses are written that way.
ADDRESS = {
    "@type": "PostalAddress",
    "streetAddress": "1 شارع المستشارين - خلف مطعم ماكدونالدز - الزعفران - حى الجامعة - المنصورة - الدقهلية",
    "addressLocality": "المنصورة",
    "addressRegion": "الدقهلية",
    "postalCode": "35516",
    "addressCountry": "EG",
}

# The map pin, read off the academy's own Google listing on 2026-12-07 (place id
# 0x14f79d990ab18c15:0xe568c47e3a038124). The listing carries its own generated code 7650013;
# 35516 is the Egypt Post code for the university district the pin sits in.
GEO = {"@type": "GeoCoordinates", "latitude": 31.0346793, "longitude": 31.357644}
MAP_URL = ("https://www.google.com/maps/place/ZIA+Academy/data="
           "!4m2!3m1!1s0x14f79d990ab18c15:0xe568c47e3a038124")

# The owner's hours, given on 2026-12-07: every day 10:00-22:00, closed Friday. Friday is left out
# on purpose: a day with no spec is a closed day. (The Google listing still shows Tuesday to 22:30;
# the owner's word is used here until that is settled.)
OPENING_HOURS = [
    {"@type": "OpeningHoursSpecification",
     "dayOfWeek": ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Saturday"],
     "opens": "10:00", "closes": "22:00"},
]
LANGS = ("ar", "en")

# Endpoints a search engine may index. Everything else (the signed-in platform, uploads, the health
# check, the language switch) is private: those responses carry X-Robots-Tag: noindex and are
# disallowed in robots.txt.
INDEXABLE = ("index", "register_student", "login", "articles", "article", "course_index", "course_page",
             "why_page", "how_page", "faq_page", "reviews_page", "quick_test", "robots_txt", "sitemap_xml")

PUBLISHED = "2026-12-07"          # the day the articles section went live

PAGES = {
    "index": {
        # The owner's own words, given on 2026-12-09. Do not reword: the two languages mirror each other.
        "ar": ("دورات إنجليزي أوفلاين في المنصورة وأونلاين من أي مكان | ZIA Academy",
               "أكاديمية ZIA: دورات إنجليزي أوفلاين في المنصورة، وأونلاين من أي مكان — للأطفال والمراهقين "
               "والكبار، مجموعات صغيرة، واختبار تحديد مستوى مجاني."),
        "en": ("English courses offline in Mansoura and online from anywhere",
               "ZIA Academy: English courses offline in Mansoura and online from anywhere, for kids, teens "
               "and adults, small groups, and a free placement test."),
    },
    "register_student": {
        "ar": ("سجّل وابدأ اختبار تحديد المستوى المجاني | ZIA Academy",
               "أنشئ حسابك في دقيقة، ثم اختبار قصير يحدد مستواك ويضعك في المجموعة المناسبة. "
               "التسجيل واختبار تحديد المستوى مجانيان."),
        "en": ("Register and take the free placement test | ZIA Academy",
               "Create your account in a minute, then a short test that finds your level and puts you in "
               "the right group. Registration and the placement test are free."),
    },
    "login": {
        "ar": ("تسجيل الدخول | ZIA Academy",
               "سجّل دخولك إلى حسابك في ZIA Academy لمتابعة مستواك ومجموعتك ومحاضراتك."),
        "en": ("Sign in | ZIA Academy",
               "Sign in to your ZIA Academy account to follow your level, your group and your lectures."),
    },
    "terms": {
        "ar": ("الشروط والأحكام | ZIA Academy",
               "شروط الاشتراك في محاضرات ZIA Academy: المجموعات والمحاضرات الخاصة، المواعيد، "
               "الغياب والتعويض، والدفع."),
        # The page itself is the Arabic contract, so the English slot carries the same Arabic text:
        # a title has to say what the page actually shows.
        "en": ("الشروط والأحكام | ZIA Academy",
               "شروط الاشتراك في محاضرات ZIA Academy: المجموعات والمحاضرات الخاصة، المواعيد، "
               "الغياب والتعويض، والدفع."),
    },
    "why_page": {
        "ar": ("ليه ZIA — طريقتنا في تعليم الإنجليزي | ZIA Academy",
               "رؤيتنا ورسالتنا، وليه بنعلّم الإنجليزي بالطريقة دي، وإزاي المتعلم بيمشي خطوة خطوة من أول مستوى لحد C1."),
        "en": ("Why ZIA — how we teach English | ZIA Academy",
               "Our vision and mission, why we teach English this way, and how a learner moves step by step from the "
               "first level up to C1."),
    },
    "quick_test": {
        "ar": ("اختبار تحديد المستوى المجاني — اعرف مستواك التقريبي | ZIA Academy",
               "اختبار قصير لتحديد مستواك. التسجيل مجاني وباخد دقيقة، وبعدها تبدأ الاختبار فورًا وتشوف مستواك "
               "التقريبي، والنتيجة بتتحفظ في حسابك وبنكلمك عليها."),
        "en": ("Free placement test — find your approximate level | ZIA Academy",
               "A short placement test. Registration is free and takes a minute, then the test opens straight "
               "away, your result stays in your account and we call you about it."),
    },
    "how_page": {
        "ar": ("إزاي تبدأ مع ZIA — الخطوات ونظام المتابعة | ZIA Academy",
               "الطريق من أول تسجيل لحد ما تتكلم: خمس خطوات واضحة، ونظام متابعة بعد كل محاضرة."),
        "en": ("How ZIA works — the steps and the follow-up | ZIA Academy",
               "The road from signing up to speaking: five clear steps, and a follow-up system after every lecture."),
    },
    "reviews_page": {
        "ar": ("تقييمات طلبة ZIA — 4.9 من 5 على جوجل | ZIA Academy",
               "تقييمات طلبة أكاديمية ZIA على جوجل بكلامهم: 4.9 من 5. الكلام منقول زي ما هو، من غير إعادة صياغة."),
        "en": ("ZIA student reviews — 4.9 out of 5 on Google | ZIA Academy",
               "What ZIA Academy students wrote on Google: 4.9 out of 5, in their own words, nothing rewritten."),
    },
    "faq_page": {
        "ar": ("أسئلة بتتكرر عن الدورات | ZIA Academy",
               "إجابات عن أسئلة الناس بتسألها قبل ما تحجز: المستويات، المواعيد، الغياب والتعويض، الأونلاين، وإزاي تبدأ."),
        "en": ("Questions people ask about the courses | ZIA Academy",
               "Answers to what people ask before booking: levels, times, absence and make-up lectures, online, and "
               "how to start."),
    },
    "articles": {
        "ar": ("مقالات عن تعلم الإنجليزية | ZIA Academy",
               "مقالات عملية عن تعلم الإنجليزية للكبار وللآباء والأمهات: خطة واضحة، وأخطاء شائعة، "
               "وطرق تحفظ بها ما تتعلمه."),
        "en": ("Articles on learning English | ZIA Academy",
               "Practical articles on learning English, for adults and for parents: clear plans, common "
               "mistakes, and ways to keep what you learn."),
    },
}

DEFAULT = {
    "ar": ("ZIA Academy", "أكاديمية ZIA لتعليم اللغة الإنجليزية في المنصورة وأونلاين."),
    "en": ("ZIA Academy", "ZIA Academy teaches English in Mansoura and online."),
}


def _lang(lang):
    return lang if lang in LANGS else "ar"


def to_e164(raw):
    """01558082392 -> +201558082392. Anything that does not look like an Egyptian number is returned as given."""
    digits = "".join(ch for ch in str(raw or "") if ch.isdigit())
    if not digits:
        return PHONE_E164
    if digits.startswith("00"):
        return "+" + digits[2:]
    if digits.startswith("20"):
        return "+" + digits
    if digits.startswith("0"):
        return "+20" + digits[1:]
    return "+" + digits


def meta(endpoint, lang):
    """Title and meta description for one page in one language."""
    lang = _lang(lang)
    title, desc = PAGES.get(endpoint or "", DEFAULT).get(lang, DEFAULT[lang])
    return {"title": title, "description": desc}


def canonical(path, lang):
    path = path or "/"
    return site() + path + ("?lang=en" if _lang(lang) == "en" else "")


def alternates(path):
    """The Arabic page, the English page and the default, as hreflang wants them."""
    path = path or "/"
    return [
        {"hreflang": "ar", "href": site() + path},
        {"hreflang": "en", "href": site() + path + "?lang=en"},
        {"hreflang": "x-default", "href": site() + path},
    ]


def robots_meta():
    """Value for the robots meta tag and the X-Robots-Tag header."""
    if not indexing():
        return "noindex, nofollow"
    return "index, follow, max-image-preview:large, max-snippet:-1"


def robots_txt():
    if not indexing():
        # Crawling stays open on purpose: a page Google can fetch is a page it can read the noindex
        # from and then drop. No Sitemap line while this is staging.
        return "\n".join([
            "# Staging build of ziaacademy-eg.com. Not for search engines until launch.",
            "# Every page is served with noindex, and the sitemap is deliberately not listed here.",
            "User-agent: *",
            "Allow: /",
            "",
        ])
    private = ["/admin", "/student", "/teacher", "/management", "/files/", "/password", "/setup", "/logout",
               "/notifications", "/healthz", "/lang/"]
    lines = [
        "# AI assistants are welcome on the same public pages as everyone else: naming them means an answer",
        "# engine does not have to guess, and the platform behind the sign-in stays closed to all of them.",
        "User-agent: GPTBot",
        "User-agent: OAI-SearchBot",
        "User-agent: ChatGPT-User",
        "User-agent: PerplexityBot",
        "User-agent: Perplexity-User",
        "User-agent: ClaudeBot",
        "User-agent: Claude-Web",
        "User-agent: Google-Extended",
        "User-agent: Applebot-Extended",
        "User-agent: Bingbot",
        "User-agent: CCBot",
        "Allow: /",
    ] + ["Disallow: " + x for x in private] + [
        "",
        "User-agent: *",
        "Allow: /",
        # the platform behind the sign-in: nothing there is a public page
        "Disallow: /admin",
        "Disallow: /student",
        "Disallow: /teacher",
        "Disallow: /management",
        "Disallow: /files/",
        "Disallow: /password",
        "Disallow: /setup",
        "Disallow: /logout",
        "Disallow: /notifications",
        "Disallow: /healthz",
        "Disallow: /lang/",
        "",
        "Sitemap: " + site() + "/sitemap.xml",
        "",
    ]
    return "\n".join(lines)


def llms_txt():
    """A short map of the site for an answer engine: what ZIA Academy is, the courses, the questions it answers and
    the articles it publishes. Built from the same copy the pages show, so the file cannot drift from the site."""
    from .landing import LANDING
    from .courses import COURSES
    from .articles import ARTICLES
    from .article_meta import COURSE as ART_COURSE
    base = site()
    en = LANDING["en"]
    ar = LANDING["ar"]
    org = home_jsonld("en", en, None, None, include_faq=False, include_courses=False)
    addr = ADDRESS
    out = []
    out.append("# ZIA Academy")
    out.append("")
    out.append("> " + _clean(en["more"]["body"][0] + " " + en["more"]["body"][1], 400))
    out.append("")
    out.append("ZIA Academy (أكاديمية ZIA) teaches English in Mansoura, Egypt, and online. "
               "Arabic and English are both served: the Arabic page is the default and `?lang=en` gives the English one.")
    out.append("")
    out.append("## Courses")
    for slug in ("general-english", "business-english", "ielts", "kids", "teens", "conversation", "interview-preparation", "mansoura"):
        c = COURSES.get(slug)
        if not c or not c.get("listed"):
            continue
        name = c["en"]["h1"]
        line = c["en"].get("lead") or ""
        out.append("- [%s](%s/courses/%s): %s" % (name, base, slug, _clean(line, 220)))
    out.append("")
    out.append("## Questions the site answers")
    for f in en["faq"]["items"]:
        out.append("- %s — %s" % (_clean(f["q"], 160), _clean(f["a"], 1200)))
    out.append("")
    out.append("## Articles")
    for a in ARTICLES:
        if a.get("draft"):
            continue
        out.append("- [%s](%s/articles/%s): %s" % (_clean(a["en"]["title"], 160), base, a["slug"],
                                                   _clean(a["en"]["excerpt"], 220)))
    out.append("")
    out.append("## Contact")
    out.append("- Address: %s" % ", ".join(x for x in [addr.get("streetAddress"), addr.get("addressLocality"),
                                                       addr.get("addressRegion"), addr.get("addressCountry")] if x))
    out.append("- Phone and WhatsApp: %s" % (_setting("contact_phone", "") or ""))
    out.append("- Hours: every day 10:00-22:00, closed Friday")
    out.append("- Pages: %s/ · %s/courses · %s/why · %s/how-it-works · %s/faq · %s/articles · %s/reviews"
               % (base, base, base, base, base, base, base))
    out.append("")
    return "\n".join(out)


def sitemap_paths():
    """Public pages worth listing. The articles section adds its pages here when it goes live."""
    from . import courses as C
    return ("/", "/register", "/courses", "/why", "/how-it-works", "/faq", "/reviews", "/test") + C.paths()


def sitemap_xml(extra_paths=()):
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
           'xmlns:xhtml="http://www.w3.org/1999/xhtml">']
    for path in tuple(sitemap_paths()) + tuple(extra_paths):
        for lang in LANGS:
            out.append("  <url>")
            out.append("    <loc>%s</loc>" % escape(canonical(path, lang)))
            for alt in alternates(path):
                out.append('    <xhtml:link rel="alternate" hreflang="%s" href="%s"/>'
                           % (alt["hreflang"], escape(alt["href"])))
            out.append("    <changefreq>weekly</changefreq>")
            out.append("  </url>")
    out.append("</urlset>")
    out.append("")
    return "\n".join(out)


def _desc(text, limit=158):
    """A meta description cut to what a search result shows: whole sentences while they fit, then
    whole words. It never breaks a word and never stops on a comma."""
    text = " ".join(str(text or "").split())
    if len(text) <= limit:
        return text
    parts = [p.strip() for p in re.findall(r"[^.!?\u061f]+[.!?\u061f]*", text) if p.strip()]
    out = ""
    for part in parts:
        cand = (out + " " + part).strip()
        if len(cand) <= limit:
            out = cand
        else:
            break
    if len(out) < 110:
        rest = text[len(out):].strip()
        room = limit - len(out) - 2
        if room > 25:
            add = rest[:room].rsplit(" ", 1)[0].rstrip(",.;:\u060c")
            out = (out + " " + add).strip()
    return out


def article_meta(a, lang):
    """Title and description for one article, taken from the article itself."""
    lang = _lang(lang)
    t = a[lang]
    return {"title": "%s | %s" % (t["title"], BRAND), "description": _desc(t["excerpt"])}


def article_url(a, lang):
    return canonical("/articles/" + a["slug"], lang)


def article_jsonld(a, lang):
    lang = _lang(lang)
    t = a[lang]
    url = article_url(a, lang)
    org = {"@id": site() + "/#organization"}
    graph = [
        {"@type": "Article", "@id": url + "#article", "headline": t["title"],
         "description": _clean(t["excerpt"], 200), "inLanguage": lang,
         "mainEntityOfPage": {"@type": "WebPage", "@id": url},
         "author": {"@type": "Person", "name": "عبير سعيد" if lang == "ar" else "Abeer Saeed"}, "publisher": org,
         "datePublished": PUBLISHED, "dateModified": PUBLISHED,
         "articleSection": "Learning English" if lang == "en" else "تعلم الإنجليزية",
         "isPartOf": {"@id": site() + "/#website"}},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": BRAND, "item": site() + "/"},
            {"@type": "ListItem", "position": 2, "name": "Articles" if lang == "en" else "مقالات",
             "item": site() + "/articles"},
            {"@type": "ListItem", "position": 3, "name": t["title"], "item": url}]},
    ]
    if t.get("faq"):
        # the questions the article answers, in the shape an answer engine reads
        graph.append({"@type": "FAQPage", "@id": url + "#faq", "inLanguage": lang,
                      "mainEntity": [{"@type": "Question", "name": q,
                                      "acceptedAnswer": {"@type": "Answer", "text": ans}}
                                     for q, ans in t["faq"]]})
    return _script({"@context": "https://schema.org", "@graph": graph})


def article_list_jsonld(lang, articles):
    lang = _lang(lang)
    items = [{"@type": "ListItem", "position": i + 1, "name": a[lang]["title"],
              "url": article_url(a, lang)} for i, a in enumerate(articles)]
    return _script({"@context": "https://schema.org", "@graph": [
        {"@type": "CollectionPage", "@id": site() + "/articles",
         "name": meta("articles", lang)["title"], "inLanguage": lang,
         "isPartOf": {"@id": site() + "/#website"}},
        {"@type": "ItemList", "itemListElement": items},
    ]})


def _clean(text, limit=320):
    text = " ".join(str(text or "").split())
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0].rstrip(",.;:") + "…"
    return text


def home_jsonld(lang, landing, phone=None, asset_base=None, include_faq=True, include_courses=True):
    """Structured data for the home page, built only from facts the page itself states.

    No reviews, ratings or prices: the site publishes none of those, and inventing them is exactly
    what gets a site penalised. The courses and the FAQ come from the copy already on the page; the
    address, pin and hours are the owner's own, as published on his Google listing.
    """
    lang = _lang(lang)
    ar = lang == "ar"
    asset_base = (asset_base or site()).rstrip("/")
    org = {
        # LocalBusiness as a second type is what makes the address eligible for local results;
        # EducationalOrganization alone is not one of the types Google lists for those.
        "@type": ["EducationalOrganization", "LocalBusiness"],
        "@id": site() + "/#organization",
        "name": BRAND,
        "url": site(),
        "logo": asset_base + "/static/logo.png",
        "image": asset_base + "/static/og-image.png",
        "telephone": to_e164(phone),
        "description": meta("index", lang)["description"],
        "address": ADDRESS,
        "geo": GEO,
        "hasMap": MAP_URL,
        "openingHoursSpecification": OPENING_HOURS,
        "areaServed": [
            {"@type": "City", "name": "المنصورة" if ar else "Mansoura"},
            {"@type": "Country", "name": "مصر" if ar else "Egypt"},
        ],
        "knowsLanguage": ["ar", "en"],
    }
    same = social_links()
    if same:
        org["sameAs"] = same
    website = {
        "@type": "WebSite",
        "@id": site() + "/#website",
        "url": site(),
        "name": BRAND,
        "inLanguage": lang,
        "publisher": {"@id": site() + "/#organization"},
    }
    graph = [org, website]
    for c in (((landing.get("courses", {}) or {}).get("items", []) or []) if include_courses else []):
        body = c.get("body") or []
        if isinstance(body, str):
            body = [body]
        desc = _clean(" ".join([c.get("tagline", "")] + list(body)))
        if not c.get("title"):
            continue
        graph.append({
            "@type": "Course",
            "name": c["title"],
            "description": desc,
            "inLanguage": lang,
            "provider": {"@id": site() + "/#organization"},
            "url": canonical("/", lang),
        })
    faq = (landing.get("faq", {}) or {}).get("items", []) or []
    qa = [{"@type": "Question", "name": _clean(f.get("q"), 200),
           "acceptedAnswer": {"@type": "Answer", "text": _clean(f.get("a"), 1200)}}
          for f in faq if f.get("q") and f.get("a")]
    if include_faq and qa:
        graph.append({"@type": "FAQPage", "@id": site() + "/#faq", "inLanguage": lang, "mainEntity": qa})
    return _script({"@context": "https://schema.org", "@graph": graph})


def _script(obj):
    """JSON-LD body, safe to drop inside a script element."""
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def faq_jsonld(lang, landing, base):
    """The questions as structured data, on the page that actually shows them."""
    import json
    faq = (landing.get("faq", {}) or {}).get("items", []) or []
    qa = [{"@type": "Question", "name": f["q"], "acceptedAnswer": {"@type": "Answer", "text": f["a"]}}
          for f in faq if f.get("q") and f.get("a")]
    return json.dumps([{"@context": "https://schema.org", "@type": "FAQPage", "inLanguage": lang,
                        "mainEntity": qa}], ensure_ascii=False)


def reviews_jsonld(lang, reviews, rating, count, base):
    """The reviews as data: the rating the academy actually has on its Google listing, and each review as a review.

    The words are the reviewers' own and are not edited here. Nothing is invented: the rating and the count are the
    two numbers the site already shows, read off the listing, and the reviews are the ones on the page.
    """
    import json
    base = (base or "").rstrip("/")
    items = []
    for r in reviews:
        item = {"@type": "Review",
                "author": {"@type": "Person", "name": r["n"]},
                "reviewRating": {"@type": "Rating", "ratingValue": r["s"], "bestRating": 5},
                "reviewBody": r["t"],
                "itemReviewed": {"@id": base + "/#org"}}
        items.append(item)
    return json.dumps([{
        "@context": "https://schema.org",
        "@type": "LocalBusiness",
        "@id": base + "/#org",
        "name": "ZIA Academy",
        "url": base,
        "telephone": PHONE_E164,
        "address": {"@type": "PostalAddress", **ADDRESS},
        "aggregateRating": {"@type": "AggregateRating", "ratingValue": rating, "reviewCount": count,
                            "bestRating": 5, "worstRating": 1},
        "review": items,
    }], ensure_ascii=False)
