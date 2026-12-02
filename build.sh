#!/usr/bin/env bash
# O que é: Script de build executado automaticamente no deploy (Render) antes de arrancar o servidor.
# Para a defesa: Garante que as dependências, migrações Django, procedimentos SQL (setup_db.py), dados demo e estáticos ficam prontos sem intervenção manual.
set -o errexit

pip install --upgrade pip
pip install -r requirements.txt
python manage.py migrate --noinput
python database/setup_db.py
python manage.py seed_demo
python manage.py collectstatic --noinput
