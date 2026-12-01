# Zia Academy platform

Own-code system for Zia Academy (English courses, Mansoura): 4 roles (admin, teacher, student, management), 14 levels x 5 weeks x 10 lectures (2 per week), placement test, groups and schedule, attendance, payments (cash / InstaPay / wallet records with proof upload), waitlist, materials, follow-up tracker, reminders, private sessions, CSV export, a one-to-one intro meeting journey (free recorded lectures, 3 slots, instructor link, feedback form), a per-session material box with quizzes (auto-graded MCQ and listening, manual writing and speaking), a score sheet out of 100, letter grades and an automatic printable certificate (front and back). Arabic (RTL) and English, works on phones. Python + Flask + SQLite. Everything is free and open source. No paid keys.

## Run it (demo, one command)
Linux / Mac: `./run.sh`    Windows: double-click `run.bat`
Then open http://127.0.0.1:8000

Demo logins (password for all: `ZiaDemo#2026`):
admin@zia-demo.test, teacher1@zia-demo.test, student1@zia-demo.test, management@zia-demo.test
(also teacher2, teacher3, student2..student24)

Docker (optional, NOT tested here, Docker was not available): `docker compose up --build`

## Real use (no demo data)
```
python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
export ZIA_DATA=/path/to/safe/folder ZIA_SECRET="long random text"
python manage.py init     # prints the first admin email + password (must change at first login)
python manage.py run --host 0.0.0.0 --port 8000
```
- Put it behind HTTPS (Caddy or nginx) before real students use it. Back up the folder in ZIA_DATA (zia.db + uploads) daily.
- Do not use the demo password anywhere real. Create users from Admin > Staff, students from Admin > Students.
- Level names and prices (2850 EGP + 150 per level) are placeholders: edit them in Admin > Levels.

## Reminders and Telegram / WhatsApp (optional)
- A background job makes reminders 24h and 1h before each session (no duplicates). They show inside the app.
- Telegram: create a free bot with @BotFather, paste the token in Admin > Automation. Students link from "Link Telegram" with a code. Only unit-tested with a fake API.
- WhatsApp: free wa.me links with a ready message (no API, no cost). No automatic WhatsApp sending.

## Rules built in
- A group meets exactly 2 days a week and gets 10 sessions.
- A student gets a seat only when payments reach the level price; otherwise waiting list (first in, first out, promoted automatically).
- Finish level: students move up, next level enrollment and a renewal follow-up are created.
- Placement scoring is a simple documented heuristic (score ranges to levels). Review it.

- Score sheet per student per level out of 100: attendance 20, commitment 10, interaction 10, home tracker 8, written test 37, presentation 15.
- Letter grade: 95+ A+, 93+ A, 90+ A-, 85+ B+, 80+ B, 75+ B-, below 75 C (a fail, no certificate).
- The certificate is a two-page PDF built from the two card images; it needs Pillow and the two fonts/images in zia/assets.

## Hosting note (PythonAnywhere)
The WSGI file appends the host's system site-packages (`/usr/local/lib/python3.10/dist-packages`) so Pillow is available to the certificate builder without pip in the virtualenv.

## Tests
`pip install pytest && python -m pytest tests` (roles, CSRF, payments, waitlist, attendance, i18n, every round-3 page in both languages)
