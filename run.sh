#!/bin/sh
# One command: ./run.sh   (needs Python 3.9+)
set -e
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
. .venv/bin/activate
pip install -q -r requirements.txt
export ZIA_DATA="${ZIA_DATA:-./data}"
python manage.py demo
python manage.py run
