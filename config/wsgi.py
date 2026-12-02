"""
O que é: Ponto de entrada WSGI usado por servidores de produção (como o Gunicorn) para servir a aplicação Django.
Para a defesa: O Render arranca o servidor com `gunicorn config.wsgi:application`, que carrega as definições em `config.settings`.
"""

import os
from django.core.wsgi import get_wsgi_application

# Aponta para o módulo de configuração principal caso não venha definido no ambiente.
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
application = get_wsgi_application()
