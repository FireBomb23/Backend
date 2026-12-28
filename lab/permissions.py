"""
Verificação de perfis de utilizador a partir da tabela `perfil_utilizador` via `basededados.py`.
"""

from __future__ import annotations

from typing import Any

from . import basededados


def obter_perfil(user) -> dict[str, Any] | None:
    """Devolve o dicionário do perfil do utilizador autenticado ou None."""
    if not user or not getattr(user, "is_authenticated", False):
        return None
    return basededados.obter_perfil_utilizador(user.id)


def tipo_utilizador(user) -> str:
    if not user or not getattr(user, "is_authenticated", False):
        return ""
    if getattr(user, "is_superuser", False):
        return "ADMIN"
    perfil = obter_perfil(user)
    return (perfil or {}).get("tipo_utilizador", "")


def is_admin(user) -> bool:
    return tipo_utilizador(user) == "ADMIN"


def is_colaborador(user) -> bool:
    return tipo_utilizador(user) == "COLABORADOR"


def is_cliente(user) -> bool:
    return tipo_utilizador(user) == "CLIENTE"


def is_lab_user(user) -> bool:
    return tipo_utilizador(user) in {"ADMIN", "COLABORADOR"}


def clinica_do_utilizador(user) -> int | None:
    perfil = obter_perfil(user)
    if not perfil:
        return None
    return perfil.get("id_clinica")
