#!/usr/bin/env bash
# O que é: Script de build executado automaticamente no deploy (Render) antes de arrancar o servidor.
# Para a defesa: Garante que as dependências, migrações Django, procedimentos SQL (setup_db.py + 06d), dados demo e estáticos ficam prontos sem intervenção manual.
set -o errexit

pip install --upgrade pip
pip install -r requirements.txt
python manage.py migrate --noinput
if [ -f ../database/setup_db.py ]; then
  python ../database/setup_db.py
elif [ -f database/setup_db.py ]; then
  python database/setup_db.py
fi
if [ -f database/06d_requisitos_cliente_etapas_estados.sql ]; then
  python -c "import os, django; os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings'); django.setup(); from pathlib import Path; from django.db import connection; cur = connection.cursor(); cur.execute(Path('database/06d_requisitos_cliente_etapas_estados.sql').read_text(encoding='utf-8')); print('[OK] 06d aplicado')"
fi
python manage.py seed_demo
python manage.py collectstatic --noinput