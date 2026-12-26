"""
O que é: Filtros personalizados para templates Django da app `laboratorio`.
Para a defesa: Permitem aceder a atributos dinâmicos e normalizar caminhos de ficheiros/imagens nos templates HTML sem duplicar lógica nas views.
"""

from django import template
from django.conf import settings

register = template.Library()


# Permite ler `objeto|attr:"campo"` nos templates quando o nome do campo vem de uma lista ou configuração.
@register.filter
def attr(obj, name):
    """{{ objeto|attr:"campo" }} - acesso dinâmico a dicionário ou atributo."""
    if isinstance(obj, dict):
        return obj.get(name, "")
    return getattr(obj, name, "")


# Garante que caminhos relativos guardados na BD são prefixados com MEDIA_URL, mantendo URLs absolutos intactos.
@register.filter
def media_href(caminho):
    """Normaliza URLs/caminhos relativos para acesso direto via MEDIA_URL."""
    if not caminho:
        return ""
    text = str(caminho).strip()
    if text.startswith(("http://", "https://", "/")):
        return text
    media_url = (settings.MEDIA_URL or "/media/").rstrip("/") + "/"
    return f"{media_url}{text.lstrip('/')}"
