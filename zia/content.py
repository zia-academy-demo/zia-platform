"""Fixed content: levels, course types, placement test items."""

# (number, code, English name, Arabic name, CEFR step 0..5)
LEVELS = [
    (1, "starter", "Starter", "ستارتر", 0),
    (2, "a1-low", "A1 Low", "A1 لو", 1), (3, "a1-int", "A1 Intermediate", "A1 إنترميديت", 1), (4, "a1-high", "A1 High", "A1 هاي", 1),
    (5, "a2-low", "A2 Low", "A2 لو", 2), (6, "a2-int", "A2 Intermediate", "A2 إنترميديت", 2), (7, "a2-high", "A2 High", "A2 هاي", 2),
    (8, "b1-low", "B1 Low", "B1 لو", 3), (9, "b1-int", "B1 Intermediate", "B1 إنترميديت", 3), (10, "b1-high", "B1 High", "B1 هاي", 3),
    (11, "b2-low", "B2 Low", "B2 لو", 4), (12, "b2-int", "B2 Intermediate", "B2 إنترميديت", 4), (13, "b2-high", "B2 High", "B2 هاي", 4),
    (14, "c1", "C1", "C1", 5),
]
CEFR = ["Starter", "A1", "A2", "B1", "B2", "C1"]
LEVEL_PRICE = 1100

# The owner's own names for the courses, dictated 17 December: the Arabic carries the English name in brackets after
# it, except the last one, which he left bare. The keys are the stored values and never change, so a lead or a student
# saved as "intensive" keeps its meaning when the label does.
COURSE_TYPES = [
    ("general", "General English", "اللغة الإنجليزية العامة (General English)"),
    ("business", "Business English", "اللغة الإنجليزية المهنية (Business English)"),
    ("ielts", "IELTS", "استعداد لاختبار الآيلتس (IELTS)"),
    ("kids", "English course for kids", "دورة إنجليزية للأطفال (Kids)"),
    ("teens", "English course for teens", "دورة إنجليزية للمراهقين (Teens)"),
    ("conversation", "English conversation course", "دورة محادثة إنجليزية (Conversation)"),
    ("interview", "English interview preparation", "دورة تحضير مقابلات العمل بالإنجليزية (Interviews)"),
    ("intensive", "The intensive course", "دورة المضغوطين"),
]
CT_KEYS = [c[0] for c in COURSE_TYPES]


# The French name of each course, used on the French article pages. The site itself stays Arabic and English.
COURSE_TYPES_FR = {
    "general": "Cours d'anglais général",
    "business": "Anglais professionnel",
    "ielts": "Préparation à l'IELTS",
    "kids": "Cours d'anglais pour enfants",
    "teens": "Cours d'anglais pour adolescents",
    "conversation": "Cours de conversation en anglais",
    "interview": "Préparation aux entretiens d'embauche",
    "intensive": "Le cours intensif",
}


def course_label_fr(key):
    return COURSE_TYPES_FR.get(key, key)


def course_label(key, lang="ar"):
    """The one place a course name is spelled. Every list that offers a course reads it from here, so the menu, the
    register form, the contact form and the platform's own forms can never drift apart again."""
    for k, en, ar in COURSE_TYPES:
        if k == key:
            return ar if lang == "ar" else en
    return key
MODES = ("online", "offline")

# A group meets one or two days a week, any weekday (Monday=0 ... Sunday=6).
# These pairs are only one-click presets for the three usual schedules.
DAY_PAIRS = [(5, 1), (6, 2), (0, 3)]  # Sat+Tue, Sun+Wed, Mon+Thu
# the order a week is shown in everywhere: Saturday first, Friday last (Python weekday numbers, Monday=0)
DAY_ORDER = [5, 6, 0, 1, 2, 3, 4]
DAYS_MAX = 7

# Offer prices (EGP). Stored in settings so the owners can edit them.
DEFAULT_SETTINGS = {
    "price_group_1": "1100", "price_group_1_was": "",
    "price_group_2": "1600", "price_group_2_was": "2200",
    "price_group_3": "2100", "price_group_3_was": "3300",
    "price_private": "3500", "price_private_was": "4500",
    "offer_ends": "",
    "show_prices": "0",          # the owner's switch: 1 shows the prices on the public home page, 0 hides them
    "contact_phone": "01558082392",
    "zoom_account_id": "", "zoom_client_id": "", "zoom_client_secret": "",
    "whatsapp_enabled": "0", "whatsapp_token": "", "whatsapp_phone_id": "",
}

# Placement test. step: 0 Starter, 1 A1, 2 A2, 3 B1, 4 B2, 5 C1. Each item is (step, question, options, answer index).
GRAMMAR = [
    (0, "I ___ a student.", ["am", "is", "are", "be"], 0),
    (0, "This is ___ apple.", ["a", "an", "two", "any"], 1),
    (0, "I have two ___.", ["book", "books", "bookes", "a book"], 1),
    (1, "He ___ football every Friday.", ["play", "plays", "playing", "is play"], 1),
    (1, "There ___ three chairs in the room.", ["is", "are", "am", "be"], 1),
    (1, "I ___ breakfast at seven o'clock.", ["has", "have", "having", "haves"], 1),
    (2, "Yesterday I ___ my friends at the cafe.", ["meet", "met", "meeting", "meets"], 1),
    (2, "My sister is ___ than me.", ["tall", "taller", "tallest", "more tall"], 1),
    (2, "We ___ to the cinema tomorrow, I think.", ["are going", "went", "goes", "gone"], 0),
    (3, "If I ___ more money, I would buy a bigger flat.", ["have", "had", "will have", "would have"], 1),
    (3, "I have worked here ___ 2019.", ["for", "since", "from", "during"], 1),
    (3, "The email ___ by the manager before the meeting.", ["sent", "was sent", "is sending", "has send"], 1),
    (4, "By the time we arrived, the film ___.", ["already started", "had already started", "has already started", "was already starting"], 1),
    (4, "She asked me ___ I had finished the report.", ["that", "whether", "what", "which"], 1),
    (4, "I wish I ___ harder when I was at school.", ["studied", "had studied", "have studied", "would study"], 1),
    (5, "Hardly ___ the office when the fire alarm went off.", ["had we entered", "we had entered", "we entered", "did we enter"], 0),
    (5, "Had I known about the delay, I ___ earlier.", ["would leave", "would have left", "had left", "left"], 1),
    (5, "It is high time the government ___ action.", ["takes", "took", "will take", "has taken"], 1),
]
VOCAB = [
    (0, "Which word is a fruit?", ["apple", "chair", "door", "pen"], 0),
    (0, "What colour is the sky on a sunny day?", ["blue", "black", "brown", "pink"], 0),
    (1, "A person who teaches students is a ___.", ["doctor", "teacher", "driver", "farmer"], 1),
    (1, "The opposite of 'big' is ___.", ["small", "tall", "long", "old"], 0),
    (2, "If you are very tired, you need to ___.", ["rest", "rise", "rent", "rush"], 0),
    (2, "A ___ is a place where you can borrow books.", ["library", "bakery", "pharmacy", "garage"], 0),
    (3, "She decided to ___ for the job because the salary was good.", ["apply", "reply", "supply", "imply"], 0),
    (3, "The shop gave a 20% ___ on all shoes.", ["discount", "discover", "distance", "disease"], 0),
    (4, "The evidence was strong and the argument was very ___.", ["convincing", "convenient", "confident", "conscious"], 0),
    (4, "The company plans to ___ its business to three new countries.", ["expand", "expel", "expire", "explode"], 0),
    (5, "The minister's remarks were ___ and caused public outrage.", ["inflammatory", "ubiquitous", "ephemeral", "benevolent"], 0),
    (5, "Her ___ attention to detail meant no error went unnoticed.", ["meticulous", "mediocre", "momentary", "malleable"], 0),
]
# (step, title, text, [(question, options, answer)])
READING = [
    (0, "My cat", "My name is Omar. I am ten years old. I live in Mansoura. I have a cat. Its name is Lulu.",
     [("Where does Omar live?", ["Cairo", "Mansoura", "Alexandria", "London"], 1), ("What is Lulu?", ["a cat", "a dog", "his sister", "a teacher"], 0)]),
    (1, "Nour's day", "Nour works in a shop near her house. She starts at nine in the morning and finishes at five. On Fridays she does not work. She visits her grandmother and they cook lunch together.",
     [("When does Nour not work?", ["On Fridays", "On Sundays", "On Mondays", "On Saturdays"], 0), ("What does she do on that day?", ["goes to the shop", "visits her grandmother", "studies English", "travels to Cairo"], 1)]),
    (2, "Summer holiday", "Last summer, Hana went to Alexandria with her family. They stayed in a small hotel near the sea. The weather was hot, so they swam every morning. In the evenings they ate fish and walked along the corniche. Hana wants to go back next year.",
     [("Why did they swim every morning?", ["The weather was hot", "The hotel had a pool", "They were training", "It was cheap"], 0), ("What did they do in the evenings?", ["watched TV", "ate fish and walked", "went shopping", "studied"], 1)]),
    (3, "Working from home", "Remote work has changed how many companies operate. Employees save time because they do not travel to an office, and many say they are more productive at home. However, some workers feel lonely and find it hard to separate work from private life. As a result, a number of companies now ask staff to come to the office two or three days a week.",
     [("What problem do some remote workers have?", ["They earn less", "They feel lonely", "They work too little", "They dislike computers"], 1), ("What do some companies now ask staff to do?", ["work only at night", "come in a few days a week", "stop using email", "move abroad"], 1)]),
    (4, "Urban gardening", "Urban gardening is growing quickly in large cities. Residents turn rooftops and empty lots into small farms, which gives them fresh vegetables and a sense of community. Critics argue that the quantity of food produced is too small to make a real difference to food security. Supporters reply that the main benefit is not the harvest itself but the awareness it creates about where food comes from.",
     [("What do critics say about urban gardening?", ["It is too expensive", "It produces too little food", "It damages buildings", "It is illegal"], 1), ("According to supporters, the main benefit is ___.", ["bigger harvests", "lower prices", "greater awareness of food sources", "less pollution"], 2)]),
    (5, "Automation and work", "Economists have long debated whether automation destroys jobs or merely transforms them. Historical evidence suggests that technological shifts displace certain roles while creating others, yet the transition is rarely painless: those displaced are seldom the same people who benefit from new openings. Consequently, the central policy question concerns not whether work will vanish, but how societies cushion the disruption faced by workers during retraining.",
     [("What does the writer suggest about people who lose jobs to automation?", ["They quickly find better jobs", "They are often not the ones who gain from new jobs", "They refuse to retrain", "They are mostly economists"], 1), ("What is the 'central policy question'?", ["whether technology should be banned", "how to support workers through the transition", "how to increase automation", "why economists disagree"], 1)]),
]
LISTENING = [
    (0, "Hello", "Hello! My name is Sara. I am twenty. I like pizza and tea. I study English on Sunday.",
     [("What does Sara like?", ["pizza and tea", "coffee and cake", "fish and rice", "milk and eggs"], 0), ("When does she study English?", ["Monday", "Sunday", "Friday", "Tuesday"], 1)]),
    (1, "Directions", "Excuse me, where is the post office? It is next to the bank, on the left. Is it far? No, it is about five minutes on foot. Thank you!",
     [("Where is the post office?", ["next to the bank", "next to a school", "behind the park", "near the airport"], 0), ("How far is it?", ["five minutes on foot", "ten minutes by bus", "one hour", "five kilometres by car"], 0)]),
    (2, "A phone message", "Hi Mona, it is Ali. I am sorry, I cannot come to the meeting at four. My train is late, so I will arrive at five thirty. Could you start without me and send me the notes by email? Thanks, bye.",
     [("Why can't Ali come at four?", ["His train is late", "He is sick", "He is busy at work", "He lost his phone"], 0), ("What does Ali ask Mona to do?", ["call him back", "send the notes by email", "wait at the station", "cancel the meeting"], 1)]),
    (3, "An announcement", "Good morning, everyone. Before we start, a quick announcement. The training session planned for Thursday has been moved to next Monday because the trainer is travelling. Please check your calendar and let Heba know if you cannot attend. Lunch will be provided as usual.",
     [("Why was the session moved?", ["The room is unavailable", "The trainer is travelling", "Few people registered", "It is a holiday"], 1), ("What should people do if they cannot attend?", ["Tell Heba", "Email the trainer", "Come on Thursday", "Bring lunch"], 0)]),
    (4, "A call", "Thanks for calling. I am afraid Mr Karim is in meetings until three, but I can arrange a call-back. In the meantime, if your enquiry is about an invoice, you may find the answer in the billing section of our website, which was updated last week. Otherwise, please leave your number and I will make sure he phones you before the end of the day.",
     [("What does the speaker offer to do?", ["send an invoice", "arrange a call-back", "book a meeting", "update the website"], 1), ("Where might the caller find invoice answers?", ["in an email", "at reception", "in the billing section of the website", "in a brochure"], 2)]),
    (5, "A study", "What strikes me about the study is not its headline finding, which most of us anticipated, but its methodology. The researchers tracked participants over a decade rather than relying on a single survey, which lends the conclusions considerably more weight. That said, the sample was drawn largely from urban areas, so I would be cautious about generalising the results to rural communities.",
     [("What does the speaker find most striking?", ["the headline finding", "the study's methodology", "the number of participants", "the cost"], 1), ("What reservation does the speaker express?", ["The study was too short", "Results may not apply to rural communities", "The survey was inaccurate", "The researchers were biased"], 1)]),
]
ESSAY_PROMPT = "Write 5 to 8 sentences in English: tell us about yourself and why you want to learn English. If you can, also describe a place you like."

# The student's standing, in the owner's own six words. The status and the stage both offer these same six, because he
# wants both fields to carry them. The level he is on lives beside them and is never one of these words.
STATUSES = (("booking", "Booking", "حجز"), ("visitor", "Visitor", "زائر"), ("refund", "Refund", "استرد"),
            ("invite", "Invite", "دعوة"), ("deferred", "Deferred", "مؤجل"), ("waiting", "Waiting", "انتظار"))
STATUS_KEYS = tuple(k for k, _en, _ar in STATUSES)

# The stage offers the same six words. An empty stage means nobody recorded one, and the screen says so.
STAGE_TAGS = list(STATUSES)

# The three words the platform used before the owner's five. Kept only to show a migrated student where he came from.
OLD_STATUSES = (("active", "Active", "شغال"), ("paused", "Paused", "مؤقتاً"), ("left", "Left", "سابه"))

# Stages: levels are shown grouped under these (same 14 levels).
STAGES = [("Starter", [1]), ("A1", [2, 3, 4]), ("A2", [5, 6, 7]), ("B1", [8, 9, 10]), ("B2", [11, 12, 13]), ("C1", [14])]
