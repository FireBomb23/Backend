from django import template
from django.conf import settings

register = template.Library()


@register.filter
def attr(obj, name):
    """{{ objeto|attr:"campo" }} - acesso dinâmico a um atributo."""
    return getattr(obj, name, "")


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
