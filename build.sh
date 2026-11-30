#!/usr/bin/env bash
set -o errexit

pip install --upgrade pip
pip install -r requirements.txt
python manage.py migrate --noinput
python database/setup_db.py
python manage.py seed_demo
python manage.py collectstatic --noinput
