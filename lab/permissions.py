"""Regras de acesso da API.

PARA A DEFESA
- Três perfis: ADMIN (ou superuser), COLABORADOR (laboratório) e CLIENTE
  (clínica, só se tiver clínica associada).
- `is_staff_lab` junta admin e colaborador: é quem trabalha no laboratório.
- Um cliente só deve ver o que pertence à sua própria clínica.
"""

from django.core.exceptions import ObjectDoesNotExist
from rest_framework.permissions import SAFE_METHODS, BasePermission


def get_perfil(user):
    if not user or not user.is_authenticated:
        return None
    try:
        return user.perfil
    except ObjectDoesNotExist:
        return None


def is_admin(user) -> bool:
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    perfil = get_perfil(user)
    return perfil is not None and perfil.tipo_utilizador == "ADMIN"


def is_colaborador(user) -> bool:
    perfil = get_perfil(user)
    return perfil is not None and perfil.tipo_utilizador == "COLABORADOR"


def is_staff_lab(user) -> bool:
    return is_admin(user) or is_colaborador(user)


def is_cliente(user) -> bool:
    perfil = get_perfil(user)
    return perfil is not None and perfil.tipo_utilizador == "CLIENTE" and perfil.clinica_id is not None


class IsAdminLab(BasePermission):
    def has_permission(self, request, view):
        return is_admin(request.user)


class IsStaffLab(BasePermission):
    def has_permission(self, request, view):
        return is_staff_lab(request.user)


class IsStaffLabOrReadOnly(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return is_staff_lab(request.user) or is_cliente(request.user)
        return is_staff_lab(request.user)
