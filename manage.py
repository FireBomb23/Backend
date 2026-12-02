#!/usr/bin/env python
"""
O que é: Utilitário de linha de comandos do Django para gerir o projeto (runserver, migrate, check, seed_demo, etc.).
Para a defesa: É o ponto de entrada padrão em desenvolvimento e nos scripts de build para executar comandos administrativos.
"""

import os
import sys


# Configura o settings padrão do projeto e delega o comando ao núcleo do Django.
def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    from django.core.management import execute_from_command_line
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
