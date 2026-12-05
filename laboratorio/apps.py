"""
O que é: Configuração da aplicação Django `laboratorio` (interface web clássica em templates HTML).
Para a defesa: Regista a app responsável pelas páginas servidor-renderizadas de gestão interna e painel do cliente.
"""

from django.apps import AppConfig


class LaboratorioConfig(AppConfig):
    default_auto_field = "django.db.models.AutoField"
    name = "laboratorio"
    verbose_name = "Laboratório de Prótese Dentária"
