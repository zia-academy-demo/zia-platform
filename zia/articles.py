"""Articles for the public site, Arabic and English side by side.

Shape matches landing.py: one dict per language, body as a list of paragraphs.
Arabic is simple, plain MSA (the voice of the landing pages); English is plain and honest.
The academy reviews the text; nothing is published without its go-ahead.
"""

ARTICLES = [
    {
        "slug": "learn-english-as-an-adult",
        "ar": {
            "title": "كيف تتعلم الإنجليزية وأنت كبير — من الصفر",
            "excerpt": "فاتك الإنجليزي في المدرسة وحاسس إنك بدأت متأخر؟ إنت مش متأخر. دي طريقة عملية تبدأ بيها من الصفر وإنت كبير، من غير وعود كبيرة ومن غير جمل تحفظها ومتستخدمهاش.",
            "body": [
                "«أنا كبير على هذا». هذه الجملة هي العقبة الأولى، وليست السن. الطفل يتعلم لأنه يخطئ دون أن يخجل، وأنت تستطيع أن تفعل المثل. ما لديك أكثر مما لدى الطفل هو أنك تعرف ماذا تريد ولماذا، وهذا ما يجعل الأمر يستمر.",
                "ابدأ بهدف صغير وواضح. ليس «أتحدث مثل أهل اللغة»، بل «أستطيع أن أجري مقابلة عمل بالإنجليزية»، أو «أتعامل مع عميل أجنبي في العمل»، أو «أتدبر أمري في المطار والمطعم أثناء السفر». الهدف الواضح يخبرك بما تدرسه وما تتركه.",
                "الكلام قبل إتقان القواعد. من الأسبوع الأول حاول أن تقول جملًا كاملة، ولو كانت خاطئة. القاعدة التي لا تستخدمها تُنسى، والجملة التي نطقتها بصوتك تبقى معك.",
                "خمس وعشرون دقيقة كل يوم أفضل من ثلاث ساعات يوم الجمعة. الوقت القليل المتكرر هو الذي يبني، والجلسة الطويلة تتركك متعبًا وأقل استعدادًا للعودة.",
                "استمع كثيرًا، لكن اجعل ما تسمعه قصيرًا ومفهومًا. فيديو من ثلاث إلى خمس دقائق عن موضوع تحبه، مرة بترجمة ومرة بدونها. الهدف أن تتابع الفكرة، لا أن تلتقط كل كلمة.",
                "القواعد بجرعات صغيرة. قاعدة واحدة في الأسبوع، ثم استخدمها في كلامك فورًا. لا تحتاج إلى جدول الأفعال كله في يوم واحد.",
                "كلمات جديدة قليلة كل يوم. خمس كلمات تكفي، بشرط أن تكتب كل واحدة في جملة من عندك، لا جملة من الكتاب. الكلمة التي استخدمتها مرة لا تختفي كما تختفي الكلمة التي نسختها عشر مرات.",
                "اقرأ على مستواك. قصص قصيرة أو أخبار مبسطة، لا رواية إنجليزية وأنت في البداية. القراءة السهلة تجعلك تكمل، والقراءة الصعبة تجعلك تتوقف.",
                "سجّل صوتك مرة كل شهر واستمع إليه. لن تلاحظ الفرق يومًا بيوم، لكن شهرًا كاملًا سيفاجئك، وسيريك الخطأ الذي يتكرر عندك.",
                "الخطأ ليس المشكلة، الصمت هو المشكلة. من يتكلم يخطئ ويتعلم، ومن ينتظر أن يصبح جاهزًا يظل ينتظر.",
                "إذا أردت من يسير معك، ابدأ باختبار تحديد المستوى المجاني لتعرف من أين تبدأ، ثم المحاضرات في مجموعات صغيرة، حيث تتكلم من أول محاضرة لا بعد سنة.",
                "وأخيرًا: لن تتحدث بطلاقة في شهر، ولا أحد يفعل. من يستمر على عشرين أو ثلاثين دقيقة يوميًا سيجد نفسه بعد فترة يفعل أشياء لم يكن يفعلها: يتابع فيديو بدون ترجمة، يرد على بريد إلكتروني، يتكلم في مقابلة. هذه هي النتيجة الحقيقية، لا الإنجليزية المثالية.",
            ],
        },
        "en": {
            "title": "How to Learn English as an Adult, From Zero",
            "excerpt": "If school English passed you by and you feel you started too late, you didn't. This is a practical way to start from zero as an adult, without big promises and without memorising sentences you never use.",
            "body": [
                "\"I'm too old for this.\" That sentence is the biggest obstacle, not your age. Children learn because they make mistakes without embarrassment, and you can do the same. What you have that a child does not is a reason: you know what you want and why, and that is what keeps it going.",
                "Start with a small, clear goal. Not \"speak like a native\", but \"handle a job interview in English\", \"deal with a foreign client at work\", or \"get through an airport and a restaurant when I travel\". A clear goal tells you what to study and what to leave alone.",
                "Speak before you perfect the grammar. From the first week, try to say whole sentences, even wrong ones. A rule you never use gets forgotten; a sentence you said out loud stays with you.",
                "Twenty-five minutes every day beats three hours on Friday. Small and repeated is what builds. One long session leaves you tired and unlikely to come back.",
                "Listen a lot, but keep it short and understandable. A three to five minute video on something you actually like, once with subtitles and once without. The aim is to follow the idea, not to catch every word.",
                "Take grammar in small doses. One rule a week, then use it in your own speech straight away. You do not need the whole verb table in one day.",
                "A few new words a day. Five is enough, as long as you write each one in a sentence of your own, not a sentence from a book. The word you used once does not disappear the way the word you copied ten times does.",
                "Read at your level. Short stories or simplified news, not an English novel while you are still at the start. Easy reading keeps you reading; hard reading makes you stop.",
                "Record yourself once a month and listen back. You will not notice change from day to day, but a month of it will surprise you, and it shows you the mistake you keep repeating.",
                "Mistakes are not the problem. Silence is. The person who speaks makes mistakes and learns; the person waiting to be ready keeps waiting.",
                "If you want company on the way, start with the free placement test so you know where you stand, then the small-group lectures, where you speak from the first lecture rather than after a year.",
                "One last thing: you will not be fluent in a month, and nobody is. Whoever keeps going at twenty or thirty minutes a day will find themselves doing things they could not do before: following a video without subtitles, answering an email, speaking in an interview. That is the real result, not perfect English.",
            ],
        },
    },

    {
        "slug": "raise-a-child-who-loves-english",
        "ar": {
            "title": "كيف تجعل طفلك يحب الإنجليزية",
            "excerpt": "الطفل مش بيحب مادة، بيحب تجربة. عشر دقايق كل يوم، من غير امتحانات ولا مقارنات، بتخلي الإنجليزي حاجة بيستناها مش حاجة بيخاف منها.",
            "body": [
                "الطفل لا يحب الإنجليزية أو يكرهها؛ هو يحب التجربة التي يمر بها فيها أو يخافها. من يضحك معه وهو يتعلم كلمة جديدة سيجد نفسه يعود إليها، ومن يجعله يشعر أنه متأخر سيبعد عن اللغة قبل أن يعرفها.",
                "ابدأ مما يحبه هو، لا مما تحبه أنت. إن كان يحب كرة القدم فالمباراة بتعليق إنجليزي، وإن كان يحب الحيوانات فمقطع عن الحيوانات، وإن كان يحب الرسم فالألوان بالإنجليزية. المحتوى الذي يحبه يجعل اللغة وسيلة لا مادة.",
                "عشر دقائق كل يوم أنفع من محاضرة واحدة طويلة في الأسبوع. عقل الطفل يبني اللغة بالتكرار، والتكرار يحتاج أيامًا لا ساعات.",
                "لا تحوّل البيت إلى فصل دراسي. إذا جلس معك ليسمع ويجرب فأنت في الطريق الصحيح، وإذا صار كل حديث معك درسًا فسيهرب من الدرس ومنك.",
                "في السن الصغيرة، الأهم أن يسمع ويجرب، لا أن يعرف أسماء الأزمنة. القواعد تأتي لاحقًا وبسهولة عند من اعتاد أن يسمع الجملة كاملة.",
                "لا تصحح كل خطأ في منتصف الجملة. انتظر حتى ينتهي، ثم أعد الجملة الصحيحة بهدوء دون أن تقول إنه أخطأ. هو يسمع الفرق، وأحيانًا يكفيه ذلك.",
                "امدح الجهد لا الذكاء. «حاولت كثيرًا في هذه الجملة» أفضل من «أنت شاطر». الطفل الذي يُمدح جهده يعيد المحاولة، والذي يُمدح ذكاؤه يخاف أن يخطئ.",
                "لا تقارنه بابن عمه ولا بابنة الجيران. المقارنة تجعل اللغة ساحة خصام، والطفل الذي يخاف المقارنة يكره الشيء الذي يُقارَن فيه.",
                "دعه يعلّمك. اطلب منه أن يشرح لك كلمة تعلمها أو أغنية سمعها. الشرح يثبت الكلمة في رأسه أكثر من أي مراجعة.",
                "الأصدقاء يصنعون فرقًا كبيرًا. مجموعة صغيرة في مثل سنه تجعله يكتشف أن الإنجليزية لغة يتكلمها أطفال آخرون، لا واجب يخصه وحده.",
                "إذا صار الإنجليزي سببًا للبكاء أو الخوف، توقف وأعد ترتيب الطريقة. لا توجد لغة تستحق أن يكره الطفل نفسه بسببها، والبداية الهادئة أفضل من البداية السريعة.",
                "وإذا أردت أن يبدأ من مكانه الصحيح، اختبار تحديد المستوى المجاني يخبرك بمستواه الحقيقي، ثم مجموعة صغيرة في مثل سنه يتكلم فيها من أول محاضرة.",
            ],
        },
        "en": {
            "title": "How to Get Your Child to Love English",
            "excerpt": "A child does not love a subject, they love an experience. Ten minutes a day, with no exams and no comparisons, turns English into something they look forward to instead of something they fear.",
            "body": [
                "A child does not love or hate English. They love or fear the experience they have in it. Whoever laughs with them while they learn a new word will find them coming back to it; whoever makes them feel behind will push them away from the language before they even know it.",
                "Start from what they already like, not from what you like. If it is football, then a match with English commentary. If it is animals, a clip about animals. If it is drawing, then the colours in English. Content they enjoy makes the language a way of doing something, not a subject.",
                "Ten minutes every day does more than one long lecture a week. A child's mind builds language by repetition, and repetition needs days, not hours.",
                "Do not turn the house into a classroom. If they sit with you to listen and try, you are on the right road. If every conversation with you becomes a lesson, they will run from the lesson and from you.",
                "At a young age the important thing is to hear and to try, not to know the names of the tenses. Grammar comes later, and comes easily to a child who is used to hearing whole sentences.",
                "Do not correct every mistake in the middle of a sentence. Wait until they finish, then say the correct sentence calmly without telling them they got it wrong. They hear the difference, and often that is enough.",
                "Praise the effort, not the cleverness. \"You really tried with that sentence\" works better than \"you are so smart\". A child praised for effort tries again; a child praised for being clever is afraid to make a mistake.",
                "Do not compare them with a cousin or the neighbour's daughter. Comparison turns the language into a fight, and a child who fears comparison ends up hating the thing they are compared in.",
                "Let them teach you. Ask them to explain a word they learned or a song they heard. Explaining fixes the word in their head better than any revision.",
                "Friends make a big difference. A small group of children their own age shows them that English is something other children speak, not homework that belongs to them alone.",
                "If English starts causing tears or fear, stop and rearrange the method. No language is worth a child disliking themselves over, and a calm start beats a fast one.",
                "And if you want them to start in the right place, the free placement test tells you their real level, then a small group of their own age, where they speak from the first lecture.",
            ],
        },
    },
    {
        "slug": "job-interview-questions",
        "ar": {
            "title": "أسئلة مقابلات العمل الشائعة وكيف تجيب عنها",
            "excerpt": "المقابلة مش امتحان لغة، بس دي المكان اللي بتخسر فيه شغل بسبب جملة واحدة. دي أشهر الأسئلة اللي بتتكرر، وإيه اللي بيدور عليه اللي بيسأل، وإزاي تبني إجابتك.",
            "body": [
                "أكثر ما يقلق الناس في المقابلة بالإنجليزية ليس السؤال الصعب، بل السؤال الأول. «حدثني عن نفسك» يبدو بسيطًا، وهو في الحقيقة أول انطباع، ولا يتكرر.",
                "«حدثني عن نفسك»: ما يريده السائل أن يعرف من أنت الآن، وماذا فعلت قبل ذلك، ولماذا أنت هنا. رتب إجابتك في دقيقة إلى دقيقة ونصف: عملك الحالي، ثم خبرتك التي لها صلة بهذه الوظيفة، ثم سبب اهتمامك بها. لا تحكِ سيرتك من الطفولة.",
                "«لماذا تريد هذه الوظيفة؟»: الإجابة الضعيفة «لأنني أحتاج عملًا». القوية تربط شيئًا فيك بما تحتاجه الشركة: «أعمل في خدمة العملاء منذ أربع سنوات، وأبحث عن فريق أكبر أتعلم فيه أكثر». اقرأ عن الشركة قبل المقابلة ولو عشر دقائق.",
                "«ما نقاط قوتك؟»: اختر نقطتين لهما صلة بالوظيفة، واذكر مع كل واحدة مثالًا حقيقيًا. «منظم» بلا مثال كلمة فارغة، ومع مثال تصبح دليلًا.",
                "«وما نقاط ضعفك؟»: لا تقل «لا شيء»، ولا تقل شيئًا يهدم الوظيفة. اختر عادة حقيقية تعمل عليها: «كنت أتأخر في الرد على البريد، فصرت أخصص له وقتًا ثابتًا كل صباح».",
                "«لماذا تركت عملك السابق؟»: الإجابة الآمنة تنظر إلى الأمام ولا تشتم أحدًا. «تعلمت كثيرًا، وأبحث الآن عن مسؤولية أكبر» أفضل من أي تفصيل عن مدير سيئ.",
                "«أين ترى نفسك بعد خمس سنوات؟»: كن واقعيًا ومتصلًا بالوظيفة. لا تحلم بمنصب المدير العام في سنتين، ولا تقل إنك لا تعرف.",
                "«حدثني عن موقف صعب وكيف تعاملت معه»: استخدم ترتيبًا بسيطًا: الموقف، ثم المهمة التي كانت عليك، ثم ما فعلته أنت تحديدًا، ثم النتيجة. أربع جمل تكفي.",
                "«هل لديك أسئلة لنا؟»: لا تقل لا. جهّز سؤالين عن الفريق أو عن أول ثلاثة أشهر في الوظيفة. السؤال الجيد يقول إنك تفكر في العمل لا في المقابلة فقط.",
                "قبل المقابلة، تدرّب بصوت عالٍ، وسجّل نفسك مرة واحدة على الأقل. ستسمع «أممم» و«يعني» أكثر مما تتوقع، وهذا وحده يحسّن إجابتك.",
                "لا تحفظ الإجابة كلمة بكلمة. المحفوظ ينهار عند أول سؤال مختلف، ويبدو كأنك تقرأ. اعرف أفكارك الثلاث عن كل سؤال، ودع الجملة تأتي.",
                "وأخيرًا: لن تصبح متحدثًا بطلاقة قبل المقابلة بأسبوع، لكنك تستطيع أن تصبح مستعدًا. عندنا نوع كورس مخصص لمقابلات العمل، والبداية اختبار تحديد المستوى المجاني لتعرف من أين تبدأ.",
            ],
        },
        "en": {
            "title": "Common Job Interview Questions and How to Answer Them",
            "excerpt": "An interview is not a language exam, but it is where people lose a job over one sentence. These are the questions that keep coming back, what the interviewer is really asking, and how to build your answer.",
            "body": [
                "What worries people most in an English interview is not the hard question. It is the first one. \"Tell me about yourself\" sounds simple, and it is the first impression you do not get twice.",
                "\"Tell me about yourself\": the interviewer wants to know who you are now, what you did before, and why you are here. Build it in a minute to ninety seconds: your current work, then the experience that matters for this role, then why it interests you. Do not start from childhood.",
                "\"Why do you want this job?\" The weak answer is \"because I need work\". The strong one connects something in you to something they need: \"I have worked in customer service for four years, and I am looking for a bigger team where I can learn more.\" Spend ten minutes reading about the company before you go in.",
                "\"What are your strengths?\" Pick two that matter for the job, and give each a real example. \"Organised\" with no example is an empty word; with an example it becomes evidence.",
                "\"And your weaknesses?\" Do not say \"none\", and do not name something that ruins the job. Pick a real habit you are working on: \"I used to be slow to answer email, so now I give it a fixed slot every morning.\"",
                "\"Why did you leave your last job?\" The safe answer looks forward and insults nobody. \"I learned a lot there, and now I am looking for more responsibility\" beats any detail about a bad manager.",
                "\"Where do you see yourself in five years?\" Be realistic and tied to the role. Do not promise to be running the company in two years, and do not say you have no idea.",
                "\"Tell me about a difficult situation and how you handled it.\" Use a simple order: the situation, the task you had, what you personally did, then the result. Four sentences are enough.",
                "\"Do you have any questions for us?\" Do not say no. Prepare two, about the team or about the first three months in the role. A good question says you are thinking about the work, not only about the interview.",
                "Before the interview, practise out loud, and record yourself at least once. You will hear more \"um\" and \"you know\" than you expect, and hearing it is most of the fix.",
                "Do not memorise your answers word for word. A memorised answer collapses at the first unexpected question and sounds like reading. Know your three ideas for each question and let the sentence come.",
                "And finally: you will not become a fluent speaker in the week before an interview, but you can become a prepared one. We run a course built for job interviews, and it starts with the free placement test, so you know where you are starting from.",
            ],
        },
    },
    {
        "slug": "ielts-academic-vs-general",
        "ar": {
            "title": "آيلتس أكاديمي أم جنرال: من يحتاج أيًّا منهما",
            "excerpt": "الاختبارين بيقيسوا نفس المهارات الأربع، بس واحد للدراسة والتاني للهجرة والشغل. الفرق الحقيقي في القراءة والكتابة، واختيار الاختبار الغلط بيكلفك وقت وفلوس.",
            "body": [
                "أول سؤال يسأله معظم الناس قبل التسجيل هو: أكاديمي أم جنرال؟ والجواب لا يأتي من مستوى لغتك، بل من الجهة التي تطلب منك الشهادة.",
                "الاختباران يقيسان المهارات الأربع نفسها: الاستماع، والقراءة، والكتابة، والتحدث. الاستماع والتحدث متطابقان في الاختبارين، والفرق الحقيقي في القراءة والكتابة.",
                "الأكاديمي مطلوب للدراسة: القبول الجامعي في البكالوريوس أو الدراسات العليا، والتسجيل المهني في بعض المهن. إذا كانت جامعتك تطلب آيلتس، فالسؤال الأول لها: أكاديمي أم جنرال؟",
                "الجنرال مطلوب للهجرة والعمل والخبرة العملية، وفي بعض الدول لاستكمال التعليم قبل الجامعي. كل جهة هجرة تحدد نوع الاختبار والدرجة المطلوبة، وهي المرجع، لا كلام الأصدقاء.",
                "في القراءة، الأكاديمي نصوص أطول وأكثر أكاديمية من مقالات ومجلات وكتب، والجنرال نصوص من الحياة اليومية: إعلانات، ولوحات إرشادات، وصفحات من دليل عمل.",
                "في الكتابة، المهمة الأولى هي الفرق الأكبر: في الأكاديمي تصف رسمًا بيانيًا أو جدولًا أو عملية، وفي الجنرال تكتب رسالة. المهمة الثانية مقال في الاختبارين، والأكاديمي أميل إلى الأسلوب الرسمي.",
                "الدرجة من 1 إلى 9 في كل مهارة، والنتيجة النهائية متوسطها. والدرجة المطلوبة تختلف: جامعة تقبل 6، وأخرى تطلب 6.5 أو 7، وجهة هجرة قد تطلب حدًّا أدنى في كل مهارة على حدة.",
                "الشهادة صلاحيتها سنتان في العادة، فاختبر في وقت تحتاج فيه النتيجة فعلًا، لا قبلها بثلاث سنوات.",
                "لا تختر الأكاديمي لأنه «أقوى». اختر ما تطلبه جهتك، ثم استعد للاختبار الذي ستؤديه. الاستعداد لاختبار لا تحتاجه وقت ضائع.",
                "الاستعداد الجيد ثلاث خطوات: اعرف شكل الاختبار، ثم تدرّب بوقت محدد، ثم احصل على تصحيح لكتابتك. الكتابة بلا تصحيح تعيد الخطأ نفسه عشر مرات.",
                "أما التحدث فيحتاج شخصًا أمامك، ولو مرة في الأسبوع. الحديث مع نفسك مفيد، لكنه لا يعوّض موقفًا حقيقيًا فيه سؤال ومقاطعة.",
                "إذا كنت لا تعرف من أين تبدأ، اختبار تحديد المستوى المجاني يخبرك بمستواك الحالي، ثم محاضرات في مجموعات صغيرة، وعندنا مسار مخصص للآيلتس.",
            ],
        },
        "en": {
            "title": "IELTS Academic vs General: Who Needs Which",
            "excerpt": "Both tests measure the same four skills, but one is for study and the other for migration and work. The real difference is in reading and writing, and picking the wrong one costs you time and money.",
            "body": [
                "The first question most people ask before booking is: Academic or General? The answer does not come from your level of English. It comes from the body that asks you for the certificate.",
                "Both tests measure the same four skills: listening, reading, writing and speaking. Listening and speaking are identical in the two versions. The real difference is in reading and writing.",
                "Academic is the one for study: university admission at undergraduate or postgraduate level, and professional registration in some fields. If your university asks for IELTS, the first question goes to them: which version?",
                "General Training is the one for migration, work experience and, in some countries, finishing secondary education. Every immigration authority sets its own version and its own score, and that authority is the reference, not what a friend did.",
                "In reading, Academic gives you longer, more academic texts from articles, journals and books. General gives you everyday material: adverts, notices and pages from a workplace handbook.",
                "In writing, the first task is the biggest difference. Academic asks you to describe a chart, a table or a process. General asks for a letter. The second task is an essay in both, and Academic leans more formal.",
                "Scores run from 1 to 9 on each skill, and the overall band is the average. What you need varies: one university accepts 6, another asks for 6.5 or 7, and an immigration route may set a minimum in each skill separately.",
                "A result is usually valid for two years, so take the test when you actually need the score, not three years early.",
                "Do not choose Academic because it sounds stronger. Choose what your institution or authority asks for, then prepare for that test. Preparing for a test you do not need is wasted time.",
                "Good preparation is three steps: know the format, practise under a timer, and get your writing corrected. Writing without correction repeats the same mistake ten times.",
                "Speaking needs a person in front of you, at least once a week. Talking to yourself helps, but it does not replace a real exchange with a question and an interruption.",
                "If you do not know where to start, the free placement test tells you your level now, then small-group lectures take you forward, and we run a track built for IELTS.",
            ],
        },
    },
    {
        "slug": "30-day-speaking-plan",
        "ar": {
            "title": "خطة 30 يومًا للتحدث بالإنجليزية",
            "excerpt": "مش محتاج شهرين قبل ما تبدأ تتكلم، محتاج تلاتين يوم تتكلم فيهم كل يوم. خطة واضحة، عشرين دقيقة في اليوم، ولكل أسبوع هدف واحد.",
            "body": [
                "المشكلة ليست أنك لا تعرف الإنجليزية، بل أنك لا تتكلمها. تعرف القواعد وتفهم كثيرًا، وحين يأتي وقت الكلام تتوقف. الخطة الآتية تعالج التوقف لا المعرفة.",
                "القاعدة الأولى: تكلم قبل أن تقرأ. كل يوم ابدأ بعشرين دقيقة كلام قبل أي قراءة أو مراجعة، ولو كنت تتكلم مع نفسك.",
                "الأسبوع الأول: صف ما تراه. كل يوم خمس جمل كاملة بصوت عالٍ عن شيء أمامك: الغرفة، الطريق، ما فعلته اليوم. لا تكتب أولًا، تكلم ثم اكتب ما قلته لتراه.",
                "في أول يوم سجّل دقيقة واحدة من كلامك واحفظ التسجيل. ستحتاجه في اليوم الثلاثين.",
                "الأسبوع الثاني: الأسئلة. تعلّم عشر صيغ سؤال واستخدمها: ماذا، أين، متى، لماذا، كيف، هل، من. اسأل نفسك واسأل هاتفك، وأجب بجملة كاملة لا بكلمة واحدة.",
                "الأسبوع الثالث: الرأي. كل يوم موضوع تعرفه جيدًا، وتكلم عنه دقيقة واحدة بالترتيب: رأيي، ثم السبب، ثم مثال. استخدم «لأن» و«لكن» و«في رأيي».",
                "في الأسبوع الثالث أضف التظليل الصوتي: خذ مقطعًا قصيرًا، واستمع إلى جملة، ثم أعدها بالإيقاع نفسه. الهدف أن تتعلم موسيقى الجملة لا الكلمات وحدها.",
                "الأسبوع الرابع: شخص حقيقي. اطلب من صديق أو زميل عشر دقائق كل أسبوع، أو احجز محاضرة أو موعدًا للمحادثة. الحديث مع إنسان مختلف تمامًا عن الحديث مع المرآة.",
                "كل يوم اكتب خطأً واحدًا يتكرر عندك في قائمة صغيرة. لا تصحح كل شيء، خطأ واحد في اليوم يكفي ليختفي بعد شهر.",
                "لا تترجم في منتصف الجملة. إذا نسيت كلمة، قل «كيف أقول…؟» أو أكمل بوصف بسيط. التوقف للترجمة هو الذي يقطع الكلام، لا الكلمات الناقصة.",
                "بعد ثلاثين يومًا أعد التسجيل نفسه وقارنه بتسجيل اليوم الأول. لن تصبح متحدثًا بطلاقة في شهر، ولا أحد يصبح، لكنك ستسمع فرقًا واضحًا: توقفات أقل، وجمل أطول، وخوف أقل.",
                "وإذا أردت أن تتكلم مع آخرين من الأسبوع الأول، المحاضرات في مجموعات صغيرة تجعلك تتكلم من أول محاضرة لا بعد سنة، والبداية اختبار تحديد المستوى المجاني.",
            ],
        },
        "en": {
            "title": "A 30-Day Plan for Speaking English",
            "excerpt": "You do not need two months before you start speaking, you need thirty days of speaking every day. A clear plan, twenty minutes a day, one goal per week.",
            "body": [
                "The problem is not that you do not know English. It is that you do not speak it. You know the grammar and you understand a lot, and when the moment to talk arrives you stop. This plan is about the stopping, not the knowing.",
                "Rule one: speak before you read. Every day, start with twenty minutes of speaking before any reading or revision, even if you are speaking to yourself.",
                "Week one: describe what you see. Five full sentences out loud every day about something in front of you: the room, the street, what you did today. Do not write first. Speak, then write down what you said so you can see it.",
                "On day one, record one minute of yourself speaking and keep the file. You will need it on day thirty.",
                "Week two: questions. Learn ten question forms and use them: what, where, when, why, how, do, who. Ask yourself and ask your phone, and answer in a full sentence, not a single word.",
                "Week three: opinions. One topic you know well each day, one minute of speech in order: my view, then the reason, then an example. Use \"because\", \"but\" and \"in my opinion\".",
                "In week three, add shadowing: take a short clip, listen to one sentence, then repeat it with the same rhythm. The aim is the music of the sentence, not only the words.",
                "Week four: a real person. Ask a friend or a colleague for ten minutes a week, or book a lecture or a conversation slot. Talking to a human is a different exercise from talking to the mirror.",
                "Every day, write down one mistake that keeps coming back, in a short list. Do not fix everything. One mistake a day is enough for it to be gone in a month.",
                "Do not translate mid-sentence. If a word is missing, say \"how do I say...?\" or carry on with a simple description. Stopping to translate is what breaks the speech, not the missing word.",
                "After thirty days, record the same minute again and compare it with day one. You will not be fluent in a month, and neither is anyone, but you will hear a clear difference: fewer stops, longer sentences, less fear.",
                "And if you want to speak with other people from week one, small-group lectures put you in conversation from the first lecture rather than after a year. Start with the free placement test.",
            ],
        },
    },

    {
        "slug": "pronunciation-mistakes",
        "ar": {
            "title": "أشهر أخطاء النطق عند غير الناطقين بالإنجليزي",
            "excerpt": "أخطاء النطق قليلة وبتتكرر، وأغلبها عادات نقلتها من لغتك الأم. دي أشهرها، وإزاي تصلح كل واحد منها.",
            "body": [
                "أخطاء النطق في الإنجليزية أقل مما تتوقع، لكنها متكررة عند معظم من يتعلمها كلغة ثانية، وأكثرها لا علاقة له بالإنجليزية نفسها بل بعادة نقلتها من لغتك الأم.",
                "أشهر خطأ هو وضع النبر في المقطع الخطأ. الإنجليزية لا تنطق المقاطع بالتساوي، وفي كل كلمة مقطع واحد أقوى من غيره. الكلمة التي تنطقها بمقاطع متساوية تبدو غريبة حتى لو كان كل حرف منها صحيحًا.",
                "النبر يتحرك داخل عائلة الكلمة: PHO-to-graph، لكن pho-TO-gra-pher. من يعرف أين يقع النبر يُفهم أسرع ممن يعرف كل الأصوات ولا يعرف أين يضعها.",
                "الخطأ الثاني: إضافة حركة بين الحروف الساكنة. street تصبح «إستريت»، وspeak تصبح «إسبيك». الحل أن تبدأ بالحرف الساكن الأول وحده ثم تضيف الباقي: س-س-ستريت.",
                "الخطأ الثالث: أصوات لا توجد في لغتك. p وb، وv وf، وth في think وthis. المشكلة أن لغتك لا تحتاج هذا الفرق، فتسمعه ولا تفرّقه. الحل تدريب على أزواج الكلمات: ship وsheep، وfan وvan، وthink وsink.",
                "الخطأ الرابع: نهاية ed. لها ثلاث طرق: t بعد الأصوات المهموسة مثل worked، وd بعد المجهورة مثل played، وid بعد t أو d مثل wanted. من ينطقها id دائمًا يضيف مقطعًا زائدًا في كل فعل ماضٍ.",
                "الخطأ الخامس: نهاية الجمع وفعل الفاعل المفرد: s أو z أو iz. القاعدة قريبة من السابقة، وتجاهلها يجعل الكلام غير دقيق في المعنى لا في الصوت فقط.",
                "الخطأ السادس: نطق الحروف الصامتة. knife وknow وhour وisland وreceipt. القاعدة هنا بسيطة: تعلّم الكلمة بصوتها لا بحروفها.",
                "الخطأ السابع: نطق الكلمة كما تُكتب. comfortable ليست «كوم-فور-تا-بل»، وvegetable ليست «فيج-تا-بل»، وWednesday ليست «ويد-نيس-داي».",
                "الخطأ الثامن: تسطيح الإيقاع. في الجملة الإنجليزية كلمات مهمة تُنطق أوضح وأطول، وكلمات صغيرة مثل to وof وthe تُمرّ بسرعة. من ينطق كل كلمة بالقوة نفسها يجعل المستمع يتعب.",
                "كيف تصلح هذا كله: قاموس فيه صوت لكل كلمة، وتسجيل لصوتك مرة كل أسبوعين، ومقارنة، وخطأ واحد في كل مرة. النطق يتغير بالتكرار المسموع لا بالقراءة عن القواعد.",
                "وإذا أردت أن يسمعك أحد ويصحح لك، المحاضرات في مجموعات صغيرة تعطيك من يسمعك من أول محاضرة، والبداية اختبار تحديد المستوى المجاني.",
            ],
        },
        "en": {
            "title": "The Most Common Pronunciation Mistakes of Non-Native Speakers",
            "excerpt": "Pronunciation mistakes are few and repeated, and most of them are habits carried over from your first language. Here are the common ones, and how to fix each.",
            "body": [
                "English pronunciation mistakes are fewer than you expect, but they repeat across almost everyone who learns it as a second language. Most of them are not about English at all: they are a habit carried over from your first language.",
                "The most common one is stress in the wrong place. English does not pronounce every syllable equally: each word has one stronger syllable. A word said with flat, even syllables sounds strange even when every sound in it is correct.",
                "Stress moves inside a word family: PHO-to-graph, but pho-TO-gra-pher. Someone who knows where the stress falls is understood faster than someone who knows every sound and does not know where to put them.",
                "Second: adding a vowel between consonants. \"Street\" turns into \"istreet\" and \"speak\" into \"ispeak\". The fix is to start on the first consonant alone, then add the rest: s-s-street.",
                "Third: sounds your first language does not have. p and b, v and f, and th in think and this. Your language does not need the difference, so you hear it and cannot separate it. Word pairs are the training: ship and sheep, fan and van, think and sink.",
                "Fourth: the -ed ending. It has three sounds: t after a voiceless sound as in worked, d after a voiced sound as in played, and id after t or d as in wanted. Anyone who always says id adds an extra syllable to every past tense.",
                "Fifth: the ending on plurals and third-person verbs: s, z or iz. It is close to the same rule, and ignoring it makes your meaning imprecise, not only your accent.",
                "Sixth: pronouncing silent letters. knife, know, hour, island, receipt. The rule is simple: learn the word by its sound, not by its spelling.",
                "Seventh: saying the word as it is written. Comfortable is not \"com-for-ta-ble\", vegetable is not \"ve-ge-ta-ble\", and Wednesday is not \"wed-nes-day\".",
                "Eighth: flat rhythm. In an English sentence the important words are said more clearly and held longer, and small words like to, of and the are passed over quickly. Saying every word with the same force tires the listener out.",
                "How to fix all of it: a dictionary with audio for every word, a recording of yourself every two weeks, a comparison, and one mistake at a time. Pronunciation changes by listening and repeating, not by reading about rules.",
                "And if you want someone to hear you and correct you, small-group lectures put a listener in front of you from the first lecture. Start with the free placement test.",
            ],
        },
    },
    {
        "slug": "remember-vocabulary",
        "ar": {
            "title": "كيف تحفظ الكلمات الإنجليزية وتحتفظ بها",
            "excerpt": "المشكلة مش في الحفظ، المشكلة في النسيان. الكلمة بتختفي لأنك قابلتها مرة واحدة، وطريقة الحفظ أهم من عدد الكلمات.",
            "body": [
                "معظم الناس لا يعانون من صعوبة الحفظ، بل من النسيان. تحفظ عشرين كلمة في المساء، وفي الأسبوع التالي لا تجد منها خمسًا. هذا طبيعي، وللنسيان علاج.",
                "الكلمة التي تقابلها مرة واحدة تُنسى، والكلمة التي تعود إليها في اليوم التالي ثم بعد ثلاثة أيام ثم بعد أسبوع تبقى. المراجعة الموزعة أهم من عدد الساعات.",
                "احفظ الكلمة داخل جملة لا وحدها. «commitment» وحدها كلمة، و«I made a commitment to practise every day» صورة تبقى في الذاكرة.",
                "اكتب كل كلمة جديدة في جملة من عندك، عن حياتك أنت. الجملة التي كتبها الكتاب تُنسى، والجملة التي كتبتها عن نفسك تبقى.",
                "تعلّم الكلمة مع ما تصاحبه لا وحدها. نقول make a decision لا do a decision، ونقول heavy rain لا strong rain. هذه المصاحبات هي ما يجعل الكلام طبيعيًا.",
                "تعلّم عائلة الكلمة مرة واحدة: decide وdecision وdecisive. أربع كلمات بجهد كلمة واحدة.",
                "قل الكلمة بصوت عالٍ، واكتبها بيدك، واستخدمها في رسالة أو تعليق في اليوم نفسه. الكلمة التي استخدمتها مرة لا تختفي كما تختفي الكلمة التي نسختها عشر مرات.",
                "اختبر نفسك بالسؤال لا بالقراءة. أغلق الورقة واسأل: ما الكلمة التي تعني كذا؟ القراءة المتكررة تعطي شعورًا بالمعرفة لا المعرفة نفسها.",
                "لا تحفظ خمسين كلمة في اليوم. خمس إلى عشر كلمات في اليوم، مع مراجعة ما قبلها، تعطي في الشهر أكثر من مئة كلمة ثابتة.",
                "ابدأ بالكلمات التي تحتاجها فعلًا: كلمات مجالك، وكلمات البريد الإلكتروني، وكلمات الحديث اليومي. القاموس كله ليس هدفًا.",
                "احتفظ بمكان واحد للكلمات: دفتر صغير أو تطبيق واحد. الكلمات الموزعة في ثلاثة دفاتر وملاحظتين لا تُراجع أبدًا.",
                "وإذا أردت أن تختبر ما حفظته في كلام حقيقي، المحاضرات في مجموعات صغيرة تضعك في موقف تستخدم فيه الكلمات، والبداية اختبار تحديد المستوى المجاني.",
            ],
        },
        "en": {
            "title": "How to Memorise English Vocabulary and Keep It",
            "excerpt": "The problem is not memorising, it is forgetting. Words disappear because you met them once. How you learn them matters more than how many you learn.",
            "body": [
                "Most people do not struggle to memorise. They struggle to keep. You learn twenty words in the evening and a week later five of them are gone. That is normal, and it has a fix.",
                "A word you meet once is forgotten. A word you come back to the next day, then after three days, then after a week, stays. Spacing the reviews matters more than the number of hours.",
                "Learn the word inside a sentence, not alone. \"Commitment\" on its own is a word; \"I made a commitment to practise every day\" is a picture that stays.",
                "Write every new word in a sentence of your own, about your own life. The sentence from the book is forgotten; the sentence you wrote about yourself stays.",
                "Learn the word with what it travels with. We say make a decision, not do a decision, and heavy rain, not strong rain. These pairings are what make speech sound natural.",
                "Learn the whole word family at once: decide, decision, decisive. Four words for the effort of one.",
                "Say the word out loud, write it by hand, and use it in a message or a comment the same day. The word you used once does not vanish the way the word you copied ten times does.",
                "Test yourself by recall, not by reading. Close the page and ask: what is the word that means this? Re-reading gives you the feeling of knowing, not the knowledge.",
                "Do not learn fifty words a day. Five to ten a day, with reviews of the ones before, gives you more than a hundred words that stay in a month.",
                "Start with the words you actually need: the vocabulary of your field, of email, of everyday conversation. The whole dictionary is not the goal.",
                "Keep the words in one place: one notebook or one app. Words spread across three notebooks and two notes apps never get reviewed.",
                "And if you want to test what you have kept in real speech, small-group lectures put you in a situation where you have to use the words. Start with the free placement test.",
            ],
        },
    },
    {
        "slug": "english-at-work",
        "ar": {
            "title": "الإنجليزية في العمل: الإيميلات والمكالمات",
            "excerpt": "إنجليزي الشغل مش إنجليزي الامتحان. محتاج جمل قليلة وواضحة، وترتيب الطرف التاني عارفه، وجرأة إنك تسأل لو مفهمتش.",
            "body": [
                "الإنجليزية في العمل ليست هي الإنجليزية التي درستها للامتحان. لا أحد يطلب منك جملة معقدة في بريد إلكتروني، بل يطلب أن يفهم ما تريده من أول قراءة.",
                "في البريد الإلكتروني، ابدأ بموضوع واضح. «طلب موعد اجتماع الخميس» أفضل من «سؤال». الموضوع الواضح يجعل الرسالة تصل إلى من يهمه الأمر وتُجاب أسرع.",
                "رسالة واحدة لهدف واحد. إن كان لديك طلب وسؤال آخر، فالأفضل رسالتان، أو رسالة واحدة بفقرتين واضحتين. الرسالة التي فيها ثلاثة مواضيع لا يُجاب منها شيء.",
                "افتتاحية قصيرة ومباشرة: I'm writing to ask about… أو Just following up on… ثم الطلب في سطر واحد. لا تبدأ بقصة قبل الطلب.",
                "استخدم جملًا قصيرة. الجملة الطويلة المترجمة من العربية كلمة بكلمة تصبح غامضة في الإنجليزية، والجملة القصيرة تصل.",
                "كن مؤدبًا بلا مبالغة. Please وCould you تجعل الطلب مؤدبًا، أما تكديس عبارات التأدب فيجعل الطلب ضعيفًا وغامضًا.",
                "أغلق الرسالة بوضوح: ما تحتاجه، ومتى تحتاجه. «Could you confirm by Thursday?» أوضح من «I hope to hear from you soon».",
                "في المكالمات، حضّر ثلاثة أسطر قبل الاتصال: من أنت، ولماذا تتصل، وما تحتاجه. الثلاثة أسطر تكفي لتبدأ بثقة.",
                "إذا لم تفهم، اسأل. Sorry, could you say that again? أو Could you speak a little more slowly? هذا ليس ضعفًا في اللغة، بل سلوك طبيعي في كل المكالمات.",
                "أعد ما فهمته في نهاية المكالمة: So, just to confirm… هذه الجملة تنقذ من أخطاء كثيرة، وتُظهر أنك تتابع.",
                "اكتب أثناء الاستماع، ولو كلمات متفرقة. الكتابة تعطيك ما تعود إليه بعد المكالمة، وتخفف التوتر أثناءها.",
                "أفضل تدريب هو العمل نفسه: اكتب رسالة واحدة بالإنجليزية كل يوم، وسجّل دقيقة تحاكي فيها مكالمة. عندنا كورس إنجليزي للأعمال، والبداية اختبار تحديد المستوى المجاني.",
            ],
        },
        "en": {
            "title": "English at Work: Emails and Calls",
            "excerpt": "Work English is not exam English. It needs a few clear sentences, a structure the other side recognises, and the nerve to ask when you have not understood.",
            "body": [
                "English at work is not the English you studied for an exam. Nobody wants a complicated sentence in an email. They want to understand what you need on the first read.",
                "In email, start with a clear subject line. \"Request: meeting Thursday\" beats \"Question\". A clear subject reaches the person it concerns and gets answered faster.",
                "One email, one purpose. If you have a request and a separate question, send two emails, or one email with two clear paragraphs. An email with three topics inside it gets none of them answered.",
                "Open short and direct: I'm writing to ask about..., or Just following up on..., then the request in one line. Do not tell a story before the request.",
                "Use short sentences. A long sentence translated word for word from Arabic becomes vague in English. A short sentence arrives.",
                "Be polite without overdoing it. Please and Could you make a request polite. Stacking politeness phrases makes the request weak and unclear.",
                "Close clearly: what you need, and by when. \"Could you confirm by Thursday?\" is clearer than \"I hope to hear from you soon\".",
                "On calls, prepare three lines before you dial: who you are, why you are calling, and what you need. Three lines are enough to start with confidence.",
                "If you do not understand, ask. \"Sorry, could you say that again?\" or \"Could you speak a little more slowly?\" This is not a weakness in your English; it is normal behaviour on every call.",
                "Repeat back what you understood at the end: \"So, just to confirm...\" That sentence prevents a lot of mistakes, and it shows you are following.",
                "Write while you listen, even scattered words. Notes give you something to go back to after the call, and they lower the tension during it.",
                "The best training is the work itself: write one email in English every day, and record a minute where you act out a call. We run a Business English course, and it starts with the free placement test.",
            ],
        },
    },

    {
        "slug": "start-english-from-zero",
        "ar": {
            "title": "تعلم الإنجليزية من الصفر: خطة أول 30 يوم",
            "excerpt": "تبدأ منين لو مش عارف حاجة؟ خطة عملية لأول شهر: الأصوات، وأول 300 كلمة، وجملة كل يوم.",
            "body": [
                "البداية من الصفر ليست عيباً، وهي أيضاً ليست حالة نادرة: كثير من الناس يبدأون بعد الثلاثين وبعد الأربعين، وبعضهم بعد أن جربوا ولم يكملوا. الفرق بين من يصل ومن يتوقف ليس الموهبة، بل أن الأول عرف من أين يبدأ.",
                "أول قرار في الشهر الأول: ابدأ بالصوت لا بالحرف. من يبدأ بالحروف المكتوبة يقرأ الإنجليزية كما يقرأ العربية، فيثبت نطقاً خاطئاً يصعب تغييره بعد ذلك. ابدأ بالأصوات: كل حرف له صوت، وبعض الحروف لها أكثر من صوت. عشر دقائق يومياً على الأصوات تكفي.",
                "بعد الأصوات، أول 300 كلمة. مش أي 300 كلمة، بل الكلمات التي تتكرر في كل حوار: الضمائر، والأفعال الأساسية، وأسماء الأشياء اليومية، وأدوات السؤال. من يعرف هذه القائمة يستطيع أن يقول شيئاً مفيداً في أول أسبوعين.",
                "ثم جملة واحدة كل يوم، مكتوبة ومنطوقة. جملة تفيدك فعلاً: «أنا أعمل في...»، «أريد أن أحجز...»، «لم أفهم، ممكن تعيد؟». جملة واحدة تحفظها وتستخدمها أفضل من عشرين كلمة تعرفها ولا تستخدمها.",
                "الاستماع يأتي قبل الكلام. الأذن تحتاج وقتاً قبل أن ينتج اللسان. استمع إلى ما تفهم معظمه، لا إلى ما لا تفهم منه شيئاً: محادثة بطيئة، أو قصة قصيرة، أو مقطع خمس دقائق تعيده مرتين. التكرار أهم من التنويع في هذه المرحلة.",
                "القراءة بصوت عالٍ عادة صغيرة بنتيجة كبيرة. اقرأ نصاً قصيراً بصوت مسموع كل يوم، ولو صفحة واحدة. القراءة بصوت عالٍ تربط شكل الكلمة بصوتها، وتكشف الكلمات التي تتجاوزها عينك ولا تنطقها.",
                "لا تبدأ بالقواعد منفصلة عن الكلام. القاعدة التي تحفظها وحدها تُنسى؛ القاعدة التي تقابلها في جملة استخدمتها تبقى. تعلم الفعل الماضي عندما تحتاج أن تحكي ما فعلته أمس، لا قبل ذلك بأشهر.",
                "أشهر خطأ في الشهر الأول: الانتظار حتى «أجهز» قبل الكلام. لا يوجد يوم تجهز فيه. الكلام هو التدريب نفسه، والخطأ جزء من الطريق لا عيب فيه. من ينتظر الأسابيع الأولى بلا كلام يصل إلى الشهر الثالث وهو يقرأ ولا يتكلم.",
                "قياس التقدم في أول 30 يوماً لا يكون بعدد الكلمات، بل بثلاثة أسئلة: هل أفهم أكثر مما كنت أفهم قبل شهر؟ هل أستطيع أن أقول جملة لم أكن أقولها؟ هل أخطائي أقل؟ إن كانت الإجابات نعم، فأنت تتقدم حتى لو شعرت بالعكس.",
                "أما السؤال الذي يتكرر: منهج منظم أم تطبيق؟ التطبيق مفيد للكلمات والتدريب اليومي، لكنه لا يعطيك ترتيباً ولا تصحيحاً لما تنطقه. المنظم يعطيك الاثنين. الأفضل أن يكون لك مسار واضح، وأن تستخدم التطبيق أداة داخله لا بديلاً عنه.",
                "وأخيراً، الشهر الأول لا يجعلك تتحدث بطلاقة، ولا ينبغي أن يعدك بذلك. الذي يفعله الشهر الأول أنه يضع الأساس: أصوات صحيحة، وكلمات مستخدمة، وجملة تُقال كل يوم. من يبني هذا الأساس في شهر يمشي بعدها أسرع ممن يبدأ بالقواعد ثم يتوقف.",
            ],
        },
        "en": {
            "title": "Learning English from zero: a plan for the first 30 days",
            "excerpt": "Where do you start if you know nothing? A practical plan for the first month: sounds, the first 300 words, and one sentence a day.",
            "body": [
                "Starting from zero is not a shame, and it is not rare: plenty of people start after thirty or forty, some of them after trying before and stopping. What separates the ones who get there is not talent, it is knowing where to begin.",
                "The first decision of the month: start with sound, not with letters. Someone who starts with written letters reads English the way he reads his own language, and fixes a wrong pronunciation that is hard to undo later. Start with sounds: every letter has a sound, and some letters have more than one. Ten minutes a day on sounds is enough.",
                "After sounds, the first 300 words. Not any 300: the words that come back in every conversation, the pronouns, the basic verbs, the names of everyday things, and the question words. Someone who knows this list can say something useful in the first two weeks.",
                "Then one sentence a day, written and spoken. A sentence that actually helps you: «I work in...», «I want to book...», «I did not understand, can you repeat?». One sentence you keep and use beats twenty words you know and never say.",
                "Listening comes before speaking. The ear needs time before the tongue produces anything. Listen to what you mostly understand, not to what you understand nothing of: a slow conversation, a short story, or a five-minute clip you replay twice. Repetition matters more than variety at this stage.",
                "Reading aloud is a small habit with a large result. Read a short text out loud every day, even one page. Reading aloud ties the shape of a word to its sound, and exposes the words your eye skips and you never pronounce.",
                "Do not start with grammar separated from speech. A rule you memorise alone is forgotten; a rule you meet inside a sentence you used stays. Learn the past tense when you need to say what you did yesterday, not months before.",
                "The commonest mistake in the first month: waiting until you are «ready» before speaking. There is no day you become ready. Speaking is the practice itself, and a mistake is part of the road, not a fault. Someone who waits through the first weeks without speaking reaches the third month reading and still not speaking.",
                "Progress in the first 30 days is not counted in words but in three questions: do I understand more than I did a month ago? Can I say a sentence I could not say before? Are my mistakes fewer? If the answers are yes, you are moving even when it does not feel like it.",
                "And the question that keeps coming back: a structured course or an app? An app is useful for words and daily practice, but it gives you no order and no correction of what you pronounce. A structured course gives you both. Best is a clear path, with the app as a tool inside it, not a replacement for it.",
                "Finally, the first month does not make you fluent, and nothing should promise you that. What the first month does is lay the base: correct sounds, words you use, and a sentence you say every day. Someone who builds that base in a month moves faster afterwards than someone who starts with grammar and stops.",
            ],
        },
    },

    {
        "slug": "ielts-band-scores",
        "ar": {
            "title": "درجات الآيلتس: المقياس من 0 لـ 9 وإزاي بتتحسب",
            "excerpt": "الآيلتس مش درجة واحدة: أربع مهارات، ومتوسط، وتقريب لنص درجة. وإيه اللي بتقدر تعمله بكل درجة.",
            "body": [
                "الآيلتس مقياس من صفر لتسعة، وليس نجاحاً أو رسوباً. لا توجد درجة «ناجح» عامة: كل جهة تطلب الدرجة التي تحتاجها، وأنت تقارن درجتك بها. فهم المقياس قبل الامتحان يوفّر شهوراً من التحضير في الاتجاه الخطأ.",
                "الدرجة تسعة تعني تحكماً كاملاً في اللغة: دقيق وطليق وفاهم كل حاجة. ثمانية تحكم كامل مع أخطاء قليلة غير منتظمة. سبعة تحكم جيد مع بعض الأخطاء وسوء الفهم في مواقف معينة، لكنه يتعامل مع اللغة المعقدة جيداً.",
                "ستة تعني تحكماً فعّالاً رغم الأخطاء: تفهم وتستخدم لغة معقدة إلى حد ما، خصوصاً في المواقف المألوفة. خمسة تحكم جزئي: تتعامل مع المعنى العام في أغلب المواقف لكن بأخطاء كثيرة. أربعة قدرة محدودة في المواقف المألوفة، وثلاثة فهم عام فقط مع انقطاعات كثيرة في التواصل.",
                "الدرجة الكلية ليست مجموعاً، بل متوسط الأربع مهارات: الاستماع والقراءة والكتابة والكلام. ولو المتوسط انتهى بـ 0.25 يُقرَّب لأعلى إلى نصف الدرجة التالية، ولو انتهى بـ 0.75 يُقرَّب لأعلى إلى الدرجة الكاملة التالية. يعني متوسط 6.25 يصبح 6.5، ومتوسط 6.75 يصبح 7.0.",
                "وهذا مهم عملياً: مهارة واحدة ضعيفة تسحب المتوسط كله. من يحصل على 7 و7 و7 و5.5 يكون متوسطه 6.625، أي 6.5، وليس 7. لو هدفك 7، فالكتابة أو الكلام الضعيف هما أول ما يجب أن تعمل عليه، لا المهارة التي تتقنها بالفعل.",
                "فيه نوعان للامتحان: الأكاديمي والجنرال. الأكاديمي مطلوب للدراسة الجامعية وللتسجيل في نقابات مهنية، والجنرال للهجرة وللعمل في بعض المسارات. الاختلاف الحقيقي في القراءة والكتابة: الأكاديمي فيه نصوص أطول وأكثر أكاديمية وكتابة تقرير، والجنرال فيه نصوص من الحياة اليومية وكتابة رسالة.",
                "أما السؤال «كام درجة محتاج؟» فجوابه ليس عندنا ولا عند أي مركز: الجهة نفسها هي التي تحدد. الجامعة تحدد للقبول، وجهة الهجرة تحدد لنوع التأشيرة، وكل مسار له رقمه. الرقم يتغير بالقواعد، فتحقق من الجهة مباشرة قبل أن تحجز الامتحان، ولا تعتمد على رقم سمعته من صديق.",
                "مدة صلاحية النتيجة: الجهة الرسمية توصي باعتبار النتيجة صالحة لمدة سنتين من تاريخ الامتحان، وبعض الجهات تقبل أطول من ذلك. تحقق من الجهة التي ستقدم لها، لأنها صاحبة القرار.",
                "خطة عملية قبل أن تحجز: حدد الدرجة التي تطلبها الجهة، ثم اعمل امتحاناً تجريبياً كاملاً بوقته، ثم قارن الأربع مهارات بالدرجة المطلوبة. الفرق بين درجتك والدرجة المطلوبة هو منهجك، وليس كتاباً عاماً للتحضير.",
                "وأخيراً: التحضير للآيلتس مهارة مستقلة عن الإنجليزي نفسه. واحد مستواه جيد قد يحصل على درجة أقل لأنه لا يعرف شكل الأسئلة ووقتها. لهذا يفيد التدريب على نمط الامتحان نفسه، لا على اللغة وحدها.",
            ],
        },
        "en": {
            "title": "IELTS band scores: the 0 to 9 scale and how it is worked out",
            "excerpt": "IELTS is not one score: four skills, an average, and rounding to the nearest half band. And what each band actually means.",
            "body": [
                "IELTS is a scale from zero to nine, not a pass or a fail. There is no general passing score: each organisation asks for the score it needs, and you compare yours to it. Understanding the scale before the test saves months of preparing in the wrong direction.",
                "A nine means full command of the language: accurate, fluent and complete understanding. An eight is full command with only occasional unsystematic inaccuracies. A seven is good command with some inaccuracies and misunderstandings in some situations, but a solid handling of complex language.",
                "A six is effective command despite inaccuracies: you use and understand reasonably complex language, particularly in familiar situations. A five is partial command: you cope with the overall meaning in most situations but make many mistakes. Four is limited to familiar situations, and three is general meaning only, with frequent breakdowns.",
                "The overall band is not a total, it is the average of the four sections: listening, reading, writing and speaking. If the average ends in .25 it rounds up to the next half band, and if it ends in .75 it rounds up to the next whole band. So an average of 6.25 becomes 6.5, and 6.75 becomes 7.0.",
                "That matters in practice: one weak skill drags the whole average. Someone with 7, 7, 7 and 5.5 has an average of 6.625, which is 6.5, not 7. If your target is 7, writing or speaking is the first thing to work on, not the skill you already do well.",
                "There are two tests: Academic and General Training. Academic is asked for by universities and by professional registration bodies, General Training by immigration routes and some work routes. The real difference is in reading and writing: Academic has longer academic texts and a report to write, General Training has everyday texts and a letter.",
                "As for «what score do I need?», the answer is not ours to give and not any centre's: the organisation sets it. A university sets it for admission, an immigration authority sets it for a visa route, and each route has its own number. Rules change, so check with the organisation itself before you book the test, and do not rely on a number you heard from a friend.",
                "How long a result lasts: the official guidance is that results are considered valid for two years from the test date, and some organisations accept them for longer. Check with the organisation you are applying to, because that is who decides.",
                "A practical plan before booking: find the score the organisation asks for, sit one full practice test under real timing, then compare your four sections with the target. The gap between your score and the target is your syllabus, not a general preparation book.",
                "And finally: preparing for IELTS is a skill of its own, separate from English itself. Someone with good English can score lower because he does not know the shape of the questions or the timing. That is why practising the test format matters, not only the language.",
            ],
        },
    },
]

# The four articles from the content plan: appended here so they live with the rest of the article data. A draft carries
# a "draft" flag and stays out of the articles page, the sitemap, the "read next" boxes and the index while it renders
# for a preview link. None of them is flagged now.
from .articles_drafts import DRAFTS as _DRAFTS  # noqa: E402

ARTICLES.extend(_DRAFTS)

# The articles written for the Gulf and for Arabs in Europe: their own module so they stay easy to review.
from .articles_geo import GEO as _GEO  # noqa: E402

ARTICLES.extend(_GEO)

# The articles grouped by what the reader needs, written for the whole Arabic-speaking market.
from .articles_more import MORE as _MORE  # noqa: E402

ARTICLES.extend(_MORE)

# The French article for the Maghreb: the only place French exists on the site.
from .articles_fr import FRENCH as _FRENCH  # noqa: E402

ARTICLES.extend(_FRENCH)
