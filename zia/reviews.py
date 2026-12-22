"""Student reviews from the academy's Google page. Names, star ratings and wording are the reviewers' own.
Long reviews are trimmed at a sentence boundary; obvious typos were tidied. Nothing was rewritten."""

import datetime

# The rating on the academy's own Google listing, read from it on the date in "checked".
# Change the rating, the count and that date together, and only after looking at the listing itself.
GOOGLE = {"rating": "4.9", "count": 65, "checked": "2026-12-17", "cid": "16530678478681637156"}

_MONTHS_AR = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
              "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]


def checked_note(lang="ar"):
    """When the figures were last read from Google, in the reader's language and in Latin digits."""
    d = datetime.date.fromisoformat(GOOGLE["checked"])
    if lang == "ar":
        return "الأرقام من جوجل · آخر تحديث %d %s %d" % (d.day, _MONTHS_AR[d.month - 1], d.year)
    return "From Google · last checked %d %s %d" % (d.day, d.strftime("%B"), d.year)

REVIEWS = [
    {"n": "Heba Kamel", "s": 5, "t": "A very special place that gives you the ability to increase your confidence in talking English and start your own learning journey. Also it helps you in all the 4 main English skills. Teachers are very helpful and supportive."},
    {"n": "هانم خالد", "s": 5, "t": "جميلة جدًا وممتعة جدًا، معاهم ZIA الله يبارك، تجربتي مع جربت إني أتكلم لأول مرة وأعبّر بالإنجليزي عن أي حاجة وأغلط براحتي من غير خوف ولا إحراج ولا توتر ولا قلق، والمحادثة دي كانت بالنسبة لي أكبر عائق في تعلم اللغة، فالحمد لله تخطيت معاهم العقبة دي. مستوى المعلمات رائع جدًا ومتعاونين جدًا، السيشن كلها تفاعل ما شاء الله ومشاركة، بنمارس فيها محادثة واستماع وكتابة وقراءة وبناخد كيفية النطق الصحيح وجرامر كل سيشن."},
    {"n": "Ayten Almoghazy", "s": 5, "t": "كنت شايفه مستوايا مش حلو وبتوتر جدا قبل انضمامي لـ ZIA، ولما أحاول أتكلم انجلش مستوايا تطور في الـ speaking. وأكتر حاجه جميله الانستراکتور بيتعاملوا معانا براحه جدا واي سؤال بيجاوبوا عليه بأبسط طريقه، والمشاركه والاسئله الجماعيه وتفكير الانستراکتور في حل اي مشكله بتواجهنا هيوصلوا لافضل حاجه. أكيد أنصح اي صديقه تنضم لهم، تقييمي لهم فوق الممتاز بصراحه، مليون من 10 ❤️"},
    {"n": "Amro Ibrahim", "s": 5, "t": "Dear [zai] Team, I wanted to reach out and send my warmest congratulations on your continued success and great accomplishments. Looking back at my time as a student with you, I am truly grateful for the incredible guidance and support I received. Your dedication to your students' growth makes a real difference, and it is wonderful to see the academy thriving."},
    {"n": "Yousef Fawzy", "s": 5, "t": "مكان كويس جدا ويقدموا خدمة ممتازة جدا، وعندهم اهتمام بكل حاجه خاصه بالكورسات والمتابعات بتاعتهم ما شاء الله كويسه جدا، والماتيريال اللي بيقدموها كويسه جدا وطرق الشرح والانستراکتورز اللي في الاكاديمي ما شاء الله كويسين جدا ❤️❤️"},
    {"n": "Malak Khaled", "s": 5, "t": "جزء التمرين على المحادثة قوى جدا وممتع وملئ بالمعلومات. I was on level b1 and this course helped me alot in increasing my fluency and comprehension. And i'm planning to complete all level in 2 years duration. Thank you so much. And i like to send all luck and love to ms alaa. Malak"},
    {"n": "khloud saeed", "s": 5, "t": "بجد افضل مكان اتعلمت فيه انجليزي وحسيت بتحسن كبير في النطق والكتابه، وبشكر الإدارة أنها مهتمة جدا جدا بأي شكوى تتقدم أو اي حاجه مضايقة الطلاب، كانت تهتم بجد. انصح اي حد بالمكان."},
    {"n": "عبدو عبدو", "s": 5, "t": "بجد افضل مكان لتعلم اللغة الانجليزية، عن نفسي في ZIA أكاديمية حرفيا ماكنتش اعرف كلمتين على بعض والان بفضل الله ومن تم هما مستواي كل يوم في الأحسن، بارك الله فيهم ونتمنى لهم التوفيق والنجاح دايما 🌷🌸"},
    {"n": "اعتدال سليمان", "s": 5, "t": "This course has been an incredible and enjoyable experience. I gained valuable knowledge, grew more confident in myself, and truly enjoyed every moment of learning. My deepest gratitude to Z Academy for making it both inspiring and memorable ❤️❤️❤️"},
    {"n": "Amal Hala", "s": 5, "t": "The instructors are very helpful. They teach us new phrases and idioms and how to use them in real speech. The sessions is enjoyable and the topics discussed are interesting."},
    {"n": "Menna Mohammed", "s": 5, "t": "I loved this place. The way they treat people and the teaching there are absolutely wonderful."},
    {"n": "Nada Aboelmagd", "s": 5, "t": "حابه أشكر الأكاديمية على حسن التعامل والاهتمام المستمر. فعلا تجربة مميزة ومحترمة جدا، استفدت بشكل كبير من الكورس سواء من المحتوى أو طريقة الشرح."},
    {"n": "Shahd Ahmed", "s": 5, "t": "شكراً للإدارة على المتابعة والتنظيم، بجد حاسين باهتمامكم، وبخصوص الميس خلود بجد هي عسولة جداً وشرحها حلو وبتساعدنا على قد ما تقدر وبتنوع في الأنشطة والتاسكات بشكل ممتع."},
    {"n": "Ekramy Ahmed", "s": 5, "t": "تجربة ممتازة جدًا، الكورس مفيد والشرح واضح وبسيط، والمدربين متعاونين جدًا. استفدت منه بشكل كبير، وأنصح أي حد حابب يطور نفسه إنه يجرب الكورس ده."},
    {"n": "Mostafa Mohamady", "s": 4, "t": "ما شاء الله الكورس جميل وأهم ميزه موجوده انه عدد الجروب بيكون قليل فبيكون عندك فرصه انه تتكلم وتشارك فتره اكبر، وكمان المس أو المستر اللي مسئول عن الليفل بيكون متعاون معاك الي اعلي درجه. واتمني انهم يستمرو علي كدا ان شاء الله."},
    {"n": "Ahmed Elmenawy", "s": 5, "t": "أكاديمية كويسه جدا صراحه وعندهم إدارة ما شاء الله، والانستراکتورز ما شاء الله ممتازين جدا ومعاملتهم كويسه جدا صراحه ❤️"},
    {"n": "Badr Ahmed", "s": 5, "t": "بصراحه تجربه اكثر من رائعه ومفيده ومعلومات ممتازه ومنسقه للمرحله المطلوبة."},
    {"n": "Nagah Zanoon", "s": 5, "t": "ناس محترمين والتعامل لطيف جداً والشرح جميل، الدكتور خلود شرحها جميل جداً ❤️❤️"},
    {"n": "Rania Yaaser", "s": 5, "t": "حقيقي بعترف إني هيا أجمل أكاديمية بتهتم بمستواك، واهم حاجه عندهم إنك تبقي فاهم ❤️"},
    {"n": "menna fawzy", "s": 4, "t": "My experience with ZIA Academy has been amazing. Everyone is friendly, the courses are excellent, and the management is always available to help. Thank you for your hard work!"},
    {"n": "Mona Hamdi", "s": 4, "t": "Learning English at this place was a unique and different experience. The sessions were very helpful, and both the place and the management were well organized."},
    {"n": "Mo Omar Ibrahim", "s": 5, "t": "Good Quality, Good attention to students, perfect experience."},
    {"n": "Hanan Ismail", "s": 5, "t": "مكان رائع وتعاملهم راقي."},
    {"n": "hossam", "s": 5, "t": "احسن مكان بيدي كورسات فى المنصورة، مكان هيفرق معاك."},
    {"n": "Mariam Mohamed", "s": 5, "t": "احلى مكان فالدينا بيعلم اللغة بشكل مظبوط و professional."},
    {"n": "Abd Alazez", "s": 5, "t": "السيشن كان مميز جدا والمحاضره كان ممتعه جدا، انا بنصح انو العالم بتيجي بتسجل عشان تستفيد من السيشن وبتتعلم تتكلم انكليزي."},
    {"n": "Hasnaa Said", "s": 4, "t": "ما شاء الله اكاديميه جميله، مش بيتاخرو عن حد ف اي حاجه، شاطرين واسلوبهم بسيط جدا ف الشرح وممتع، وبيعملولك بلان عشان اي ديفيكت عندك تفضل ماشي عليها حتي بعد انتهاء الكورس."},
    {"n": "Omar Fawzy", "s": 5, "t": "مكان جميل وستاف ذوق جداً واستفدت جداً منهم."},
    {"n": "ahmed sherif", "s": 5, "t": "مكان جميل وعجبني جدا والتنظيم تحفة والمحاضر موجود وانصح بشدة."},
    {"n": "Salma Samy", "s": 5, "t": "كانت أحلى من اللي instructor معاكم، وحقيقى خدت 3 levels قبلها وكلهم شاطرين وذوق جدا واستفدت منهم جدا."},
    {"n": "عطر الحياة", "s": 5, "t": "كانت تجربة للف الأول ممتعه والشرح مفيد واستفدت كامل الاستفادة."},
    {"n": "Alaa Elsayad", "s": 5, "t": "A perfect place to start your English learning journey ❤️"},
    {"n": "nor fatahy", "s": 5, "t": "المكان جميل اوي وكل اللى فيه ناس لطيفة بجد والمتريال كمان كويسة جدا."},
    {"n": "yomna ahmed", "s": 5, "t": "أكاديمية كويسه جدا والتعامل معاهم حلو جدا ما شاء الله."},
    {"n": "عبدالرحمن سمير", "s": 5, "t": "بصراحه معامله ممتازه وفيه زوق ف الكلام وتجربه ممتازه."},
    {"n": "DARSHOO", "s": 5, "t": "I wouldn't have become this good at English without your help 🌟"},
    {"n": "Qusai", "s": 5, "t": "كلو تمام والله."},
    {"n": "Raneem Khaled", "s": 5, "t": "Very good academy."},
    {"n": "morning happiness", "s": 5, "t": "The best English academy and workspace."},
    {"n": "Omar Jubarah", "s": 5, "t": "Best place for English classes 😍"},
    {"n": "Mansour Algazar", "s": 5, "t": "مكان كويس جدا جزاهم الله خيرا."},
    {"n": "Adam ahmed", "s": 5, "t": "اكاديميه جميله وتعامل محترم ❤️"},
    {"n": "Alzahraa Haridy", "s": 5, "t": "A perfect academy for enhancing your English 🤍"},
    {"n": "Noura Gomaa", "s": 5, "t": "Best place ever & best people ❤️"},
    {"n": "3lia Mohammed", "s": 5, "t": "The best place ever 🌷"},
]
