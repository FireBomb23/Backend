"""
Reexporta os procedimentos armazenados e consultas de `lab.basededados`.
Mantido para compatibilidade com scripts e testes existentes.
"""

from .basededados import (
    ALLOWED_VIEWS,
    adicionar_trabalho,
    associar_dentes,
    atualizar_progresso_trabalho,
    avancar_etapa_trabalho,
    cancelar_encomenda,
    criar_encomenda_completa,
    extract_pg_error,
    listar_dentes_trabalho,
    listar_vista,
    normalize_media_path,
)

__all__ = [
    "ALLOWED_VIEWS",
    "adicionar_trabalho",
    "associar_dentes",
    "atualizar_progresso_trabalho",
    "avancar_etapa_trabalho",
    "cancelar_encomenda",
    "criar_encomenda_completa",
    "extract_pg_error",
    "listar_dentes_trabalho",
    "listar_vista",
    "normalize_media_path",
]
