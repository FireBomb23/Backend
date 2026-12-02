"""Rotas principais do projeto.

PARA A DEFESA
- /admin/     → administração do Django.
- /api/       → API REST da app `lab` (usada pela app Flutter e pelo frontend).
- /api-auth/  → login da interface navegável do DRF.
- /           → portal web server-side da app `laboratorio` (templates HTML).
- /media/     → ficheiros enviados (ex.: STL e fotografias).
- A app `api` existe no repositório, mas as suas rotas NÃO estão ligadas aqui.
  Confirmar com o grupo se é código antigo antes da defesa.
"""

from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("lab.urls")),
    path("api-auth/", include("rest_framework.urls")),
    path("", include("laboratorio.urls")),
    re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
]
