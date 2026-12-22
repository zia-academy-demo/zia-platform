# Zia Academy platform

The academy's own system: English courses (Mansoura, Egypt), 4 roles (owner, admin, teacher, student), 14 levels, placement test, groups and schedule, attendance, payments, materials and quizzes, follow-up, private lectures, score sheets and certificates. Arabic (RTL) and English, phone-first. Python + Flask + SQLite, no paid services and no external keys.

This copy is for design work: no database, no student records, no passwords or API keys. The only real content in it is the academy's own marketing material: the landing page copy in `zia/landing.py`, the student reviews in `zia/reviews.py` (public Google reviews, shown with the names their authors posted under) and the academy's public contact number in `zia/content.py`. The sample accounts the demo command creates are invented.

## Run it

Needs Python 3.9+.

```
python -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
./run.sh                      # Windows: run.bat
```

Then open http://127.0.0.1:8000

`run.sh` installs the requirements, loads a small set of sample data, and starts the server. The first run prints a password for the sample accounts:

- `owner@test.local` (owner), `sara@test.local` (teacher), `ahmed@test.local` and `mona@test.local` (students)

Everything in that data is invented. `python manage.py wipe-demo` removes it.

### Start empty instead

```
python manage.py init
python manage.py run
```

Open `/setup` once to create the owner account, then build levels, instructors, groups and students from the admin pages. The database is created automatically on first run.

### Where the data lives

Everything writable sits in `data/` (database `zia.db`, `secret.key`, `uploads/`). Set `ZIA_DATA=/some/folder` to keep it elsewhere, and `ZIA_SECRET="long random text"` to supply the signing key from the environment instead of the generated file. Delete `data/` to start over.

## Layout

```
manage.py              command line: init | demo | run | wipe-demo
run.sh / run.bat       one-command start
requirements.txt       Flask, waitress, Pillow
zia/app.py             routes and views (the whole app)
zia/db.py              schema and SQLite helpers
zia/seed.py            base data: levels, courses, settings
zia/demo.py            removes the sample data
zia/content.py         courses, level stages, course types, days
zia/landing.py         marketing page copy, Arabic and English
zia/ar.py              Arabic UI strings (English text is the key)
zia/i18n.py            translation lookup
zia/wording.py         house wording applied to every string
zia/reviews.py         student reviews shown on the landing page
zia/services.py        business logic: scheduling, payments, waitlist, follow-up
zia/r3.py              quizzes, score sheets, certificates
zia/zoom.py            meeting links
zia/templates/         Jinja templates: public/, admin/, teacher/, student/, management/
zia/static/            style.css, app.js, logo, fonts
zia/assets/            certificate artwork and font
tests/                 pytest suite plus the sample data used by manage.py demo
```

## Design notes

- Brand colours and type live at the top of `zia/static/style.css` as CSS variables; the fonts are in `zia/static/` (Century Gothic) and `zia/static/cairo.woff2` (Arabic).
- Every page renders in Arabic (RTL) or English from the same template. Text goes through `_('English text')`, which looks up `zia/ar.py`; anything missing there shows the English text.
- The public landing page copy is data, not markup: edit `zia/landing.py`. Student reviews are in `zia/reviews.py`.
- Level names are shown in English in both languages on purpose.
- Phone layouts are handled by the media queries at the bottom of `style.css`.

## Tests

```
pip install pytest
python -m pytest tests
```

The suite covers roles, CSRF, payments, the waitlist, attendance, translation and every page in both languages. It uses a throwaway database and never touches `data/`.
