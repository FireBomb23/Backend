"""
O que é: Configuração da aplicação Django `lab` (núcleo do domínio LabCD e API v2).
Para a defesa: Define o nome interno da app e o tipo de chave primária automática usada nos modelos auxiliares.
"""

from django.apps import AppConfig


class LabConfig(AppConfig):
    default_auto_field = "django.db.models.AutoField"
    name = "lab"
    verbose_name = "Laboratório LabCD"
