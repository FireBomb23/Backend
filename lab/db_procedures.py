"""Ponte entre o Django e os procedimentos/vistas do PostgreSQL.

PARA A DEFESA
- A lógica de negócio (criar encomenda, avançar etapa, associar dentes...) está
  na base de dados (database/02_funcoes_procedimentos.sql). Aqui só a chamamos
  com `CALL`, dentro de `transaction.atomic()`, para ficar tudo ou nada.
- ALLOWED_VIEWS é uma lista fechada das vistas que se podem consultar; evita
  que um pedido leia tabelas ou vistas arbitrárias.
- `extract_pg_error` devolve só a mensagem do RAISE EXCEPTION do PostgreSQL, para
  mostrar um erro legível ao utilizador em vez de um traceback.
- `normalize_media_path` corrige caminhos guardados como URL (/media/...).
"""

from __future__ import annotations

from datetime import date
from typing import Any

from django.conf import settings
from django.db import DatabaseError, connection, transaction


def normalize_media_path(raw_path: str) -> str:
    """Remove o prefixo MEDIA_URL caso o caminho tenha sido guardado como URL (/media/...)."""
    if not raw_path:
        return ""
    text = str(raw_path).strip()
    media_url = (settings.MEDIA_URL or "/media/").rstrip("/") + "/"
    if text.startswith(media_url):
        return text[len(media_url):].lstrip("/")
    return text


ALLOWED_VIEWS = frozenset(
    {
        "vw_encomendas_detalhe",
        "vw_trabalhos_producao",
        "vw_encomendas_atrasadas",
        "vw_encomendas_resumo",
        "vw_materiais_por_trabalho",
        "vw_producao_por_clinica",
    }
)


def extract_pg_error(exc: DatabaseError) -> str:
    """Extrai mensagem limpa de RAISE EXCEPTION ou constraint do PostgreSQL."""
    cause = getattr(exc, "__cause__", None)
    diag = getattr(cause, "diag", None)
    if diag and getattr(diag, "message_primary", None):
        return str(diag.message_primary)
    return str(exc).splitlines()[0]


def criar_encomenda_completa(
    *,
    id_medico: int,
    id_paciente: int,
    data_prevista: date | None,
    obs: str | None,
    info_clinica: str | None,
    id_tipo_trabalho: int,
    id_cor: int | None,
    desc_trabalho: str | None,
) -> tuple[int, int]:
    """Chama sp_criar_encomenda_completa e devolve (id_encomenda, id_trabalho)."""
    with transaction.atomic():
        with connection.cursor() as cur:
            cur.execute(
                "CALL sp_criar_encomenda_completa(%s, %s, %s, %s, %s, %s, %s, %s);",
                [
                    id_medico,
                    id_paciente,
                    data_prevista,
                    obs,
                    info_clinica,
                    id_tipo_trabalho,
                    id_cor,
                    desc_trabalho,
                ],
            )
            cur.execute(
                """
                SELECT
                    currval(pg_get_serial_sequence('encomendas', 'id_encomenda')),
                    currval(pg_get_serial_sequence('trabalhos', 'id_trabalho'));
                """
            )
            row = cur.fetchone()
    return int(row[0]), int(row[1])


def atualizar_progresso_trabalho(id_trabalho: int, percentagem: int) -> None:
    """Chama sp_atualizar_progresso_trabalho(id_trabalho, percentagem)."""
    with transaction.atomic():
        with connection.cursor() as cur:
            cur.execute("CALL sp_atualizar_progresso_trabalho(%s, %s);", [id_trabalho, percentagem])


def associar_dentes(id_grupo: int, numeros_fdi: list[int]) -> None:
    """Chama sp_associar_dentes(id_grupo, numeros_fdi)."""
    with transaction.atomic():
        with connection.cursor() as cur:
            cur.execute("CALL sp_associar_dentes(%s, %s::INTEGER[]);", [id_grupo, numeros_fdi])


def avancar_etapa_trabalho(id_trabalho: int) -> None:
    """Chama sp_avancar_etapa_trabalho(id_trabalho)."""
    with transaction.atomic():
        with connection.cursor() as cur:
            cur.execute("CALL sp_avancar_etapa_trabalho(%s);", [id_trabalho])


def cancelar_encomenda(id_encomenda: int, motivo: str) -> None:
    """Chama sp_cancelar_encomenda(id_encomenda, motivo)."""
    with transaction.atomic():
        with connection.cursor() as cur:
            cur.execute("CALL sp_cancelar_encomenda(%s, %s);", [id_encomenda, motivo])


def calcular_idade(data_nasc: date | None) -> int | None:
    """Executa fn_calcular_idade(data_nasc)."""
    with connection.cursor() as cur:
        cur.execute("SELECT fn_calcular_idade(%s);", [data_nasc])
        row = cur.fetchone()
    return row[0] if row else None


def total_trabalhos_encomenda(id_encomenda: int) -> int:
    """Executa fn_total_trabalhos_encomenda(id_encomenda)."""
    with connection.cursor() as cur:
        cur.execute("SELECT fn_total_trabalhos_encomenda(%s);", [id_encomenda])
        row = cur.fetchone()
    return int(row[0]) if row and row[0] is not None else 0


def dentes_do_trabalho(id_trabalho: int) -> str:
    """Executa fn_dentes_do_trabalho(id_trabalho)."""
    with connection.cursor() as cur:
        cur.execute("SELECT fn_dentes_do_trabalho(%s);", [id_trabalho])
        row = cur.fetchone()
    return str(row[0]) if row and row[0] is not None else "Sem dentes associados"


def fetch_view(view_name: str, where_sql: str = "", params: list[Any] | None = None) -> list[dict[str, Any]]:
    """Consulta uma vista PostgreSQL validada por whitelist e devolve dicts."""
    if view_name not in ALLOWED_VIEWS:
        raise ValueError(f"Vista não permitida: {view_name}")

    query = f"SELECT * FROM {view_name}"
    if where_sql:
        query += f" WHERE {where_sql}"

    with connection.cursor() as cur:
        cur.execute(query, params or [])
        columns = [col[0] for col in cur.description]
        return [dict(zip(columns, row)) for row in cur.fetchall()]
