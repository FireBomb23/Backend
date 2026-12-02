"""Ferramenta CLI para inicializar e validar a base de dados PostgreSQL LabCD."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import psycopg
from psycopg import sql


BASE_DIR = Path(__file__).resolve().parent
BASE_SCRIPTS = (
    "01_tabelas.sql",
    "02_funcoes_procedimentos.sql",
    "03_triggers.sql",
    "04_vistas.sql",
    "05_insercoes.sql",
)
DJANGO_AUTH_SCRIPTS = (
    "06_tabelas_django_auth.sql",
    "07_tabelas_portal.sql",
)
TEST_SCRIPT = BASE_DIR / "tests" / "test_database.sql"


def load_env_file(path: Path) -> dict[str, str]:
    """Lê pares KEY=VALUE simples de um ficheiro .env."""
    if not path.is_file():
        raise FileNotFoundError(f"Ficheiro .env não encontrado: {path}")

    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key:
            values[key] = val
    return values


def parse_database_url(db_url: str) -> dict[str, str]:
    """Extrai parâmetros PostgreSQL a partir de DATABASE_URL (postgres:// ou postgresql://)."""
    if not db_url:
        return {}
    parsed = urlparse(db_url)
    if parsed.scheme not in {"postgres", "postgresql"}:
        return {}
    qs = parse_qs(parsed.query)
    result: dict[str, str] = {}
    if parsed.hostname:
        result["POSTGRES_HOST"] = parsed.hostname
    if parsed.port:
        result["POSTGRES_PORT"] = str(parsed.port)
    if parsed.username is not None:
        result["POSTGRES_USER"] = unquote(parsed.username)
    if parsed.password is not None:
        result["POSTGRES_PASSWORD"] = unquote(parsed.password)
    dbname = parsed.path.lstrip("/")
    if dbname:
        result["POSTGRES_DB"] = unquote(dbname)
    if "sslmode" in qs and qs["sslmode"]:
        result["PGSSLMODE"] = qs["sslmode"][0]
    return result


def resolve_setting(
    cli_value: str | None,
    env_file_vals: dict[str, str],
    env_key: str,
    default: str,
    url_defaults: dict[str, str] | None = None,
) -> str:
    """Resolve uma opção dando prioridade à CLI, depois env-file, os.environ e DATABASE_URL."""
    if cli_value is not None:
        return cli_value
    if env_key in env_file_vals:
        return env_file_vals[env_key]
    if env_key in os.environ and os.environ[env_key] != "":
        return os.environ[env_key]
    if url_defaults and env_key in url_defaults:
        return url_defaults[env_key]
    return default


def connect_pg(
    host: str,
    port: int,
    user: str,
    password: str,
    dbname: str,
    sslmode: str | None = None,
) -> psycopg.Connection:
    """Abre ligação PostgreSQL em autocommit=True para suportar scripts e transações."""
    kwargs: dict[str, object] = {
        "host": host,
        "port": port,
        "user": user,
        "dbname": dbname,
        "autocommit": True,
    }
    if password:
        kwargs["password"] = password
    if sslmode:
        kwargs["sslmode"] = sslmode
    return psycopg.connect(**kwargs)


def ensure_database(
    host: str,
    port: int,
    user: str,
    password: str,
    dbname: str,
    sslmode: str | None = None,
) -> None:
    """Cria a base de dados alvo em UTF8 caso ainda não exista."""
    with connect_pg(host, port, user, password, "postgres", sslmode=sslmode) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s;", (dbname,))
            exists = cur.fetchone() is not None
            if exists:
                print(f"[INFO] Base de dados '{dbname}' já existe.")
                return
            cur.execute(
                sql.SQL("CREATE DATABASE {} ENCODING 'UTF8'").format(sql.Identifier(dbname))
            )
            print(f"[OK] Base de dados '{dbname}' criada em UTF8.")


def execute_script_in_tx(conn: psycopg.Connection, script_path: Path) -> None:
    """Executa um ficheiro SQL UTF-8 dentro de uma transação explícita."""
    content = script_path.read_text(encoding="utf-8")
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(content)
    print(f"[OK] Executado: {script_path.name}")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Define e interpreta os argumentos da linha de comandos."""
    parser = argparse.ArgumentParser(
        description="Aplica o esquema PostgreSQL do LabCD e executa verificação opcional."
    )
    parser.add_argument("--host", default=None, help="Host PostgreSQL (default: POSTGRES_HOST ou localhost)")
    parser.add_argument("--port", type=int, default=None, help="Porta PostgreSQL (default: POSTGRES_PORT ou 5432)")
    parser.add_argument("--user", default=None, help="Utilizador PostgreSQL (default: POSTGRES_USER ou postgres)")
    parser.add_argument("--password", default=None, help="Password PostgreSQL (default: POSTGRES_PASSWORD)")
    parser.add_argument("--db", default=None, help="Nome da BD (default: POSTGRES_DB ou labcd)")
    parser.add_argument("--env-file", type=Path, default=None, help="Ficheiro .env com variáveis POSTGRES_*")
    parser.add_argument("--create-db", action="store_true", help="Cria a BD alvo se não existir")
    parser.add_argument(
        "--skip-django-auth",
        action="store_true",
        help="Não executa 06_tabelas_django_auth.sql mesmo que auth_user exista",
    )
    parser.add_argument("--verify", action="store_true", help="Executa tests/test_database.sql (com ROLLBACK)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Ponto de entrada: lê configuração, aplica os scripts SQL e corre a verificação opcional."""
    args = parse_args(argv)
    env_vals = load_env_file(args.env_file) if args.env_file else {}
    db_url = env_vals.get("DATABASE_URL") or os.getenv("DATABASE_URL", "")
    url_defaults = parse_database_url(db_url)

    host = resolve_setting(args.host, env_vals, "POSTGRES_HOST", "localhost", url_defaults)
    port_str = resolve_setting(
        str(args.port) if args.port is not None else None,
        env_vals,
        "POSTGRES_PORT",
        "5432",
        url_defaults,
    )
    port = int(port_str)
    user = resolve_setting(args.user, env_vals, "POSTGRES_USER", "postgres", url_defaults)
    password = resolve_setting(args.password, env_vals, "POSTGRES_PASSWORD", "", url_defaults)
    dbname = resolve_setting(args.db, env_vals, "POSTGRES_DB", "labcd", url_defaults)
    sslmode = env_vals.get("PGSSLMODE") or os.getenv("PGSSLMODE") or url_defaults.get("PGSSLMODE") or None

    if args.create_db:
        ensure_database(host, port, user, password, dbname, sslmode=sslmode)

    with connect_pg(host, port, user, password, dbname, sslmode=sslmode) as conn:
        conn.add_notice_handler(lambda diag: print(f"[PG] {diag.message_primary}"))

        # Aplica primeiro os scripts base (tabelas, funções, triggers, vistas e dados iniciais)
        for filename in BASE_SCRIPTS:
            execute_script_in_tx(conn, BASE_DIR / filename)

        # Só aplica os scripts 06 e 07 se a tabela auth_user do Django já tiver sido criada
        with conn.cursor() as cur:
            cur.execute("SELECT to_regclass('public.auth_user');")
            has_auth_user = cur.fetchone()[0] is not None

        if args.skip_django_auth:
            print(f"[INFO] {', '.join(DJANGO_AUTH_SCRIPTS)} ignorados por --skip-django-auth.")
        elif has_auth_user:
            for filename in DJANGO_AUTH_SCRIPTS:
                execute_script_in_tx(conn, BASE_DIR / filename)
        else:
            print(
                f"[AVISO] Tabela 'auth_user' ainda não existe: '{', '.join(DJANGO_AUTH_SCRIPTS)}' "
                "ficaram pendentes até correr `python manage.py migrate` no Django."
            )

        if args.verify:
            test_sql = TEST_SCRIPT.read_text(encoding="utf-8")
            with conn.cursor() as cur:
                cur.execute(test_sql)
            print("[OK] Suite de testes executada com sucesso (dados revertidos com ROLLBACK).")

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"[ERRO] {exc}", file=sys.stderr)
        raise SystemExit(1)
