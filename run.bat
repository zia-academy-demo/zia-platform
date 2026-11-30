@echo off
cd /d %~dp0
if not exist .venv python -m venv .venv
call .venv\Scripts\activate
pip install -q -r requirements.txt
if "%ZIA_DATA%"=="" set ZIA_DATA=.\data
python manage.py demo
python manage.py run
