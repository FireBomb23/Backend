"""
Camada de acesso direto à base de dados PostgreSQL (ABD — Aulas 6, 7 e 12).

Todas as operações de negócio invocam procedimentos armazenados (`CALL sp_*`),
funções PL/pgSQL (`SELECT fn_*`), vistas (`SELECT * FROM vw_*`) ou SQL
parametrizado diretamente via cursor PostgreSQL, sem recorrer a modelos ORM.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from django.conf import settings
from django.db import DatabaseError, connection, transaction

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


def normalize_media_path(raw_path: str) -> str:
    """Remove o prefixo MEDIA_URL caso o caminho tenha sido guardado como URL."""
    if not raw_path:
        return ""
    text = str(raw_path).strip()
    media_url = (settings.MEDIA_URL or "/media/").rstrip("/") + "/"
    if text.startswith(media_url):
        return text[len(media_url) :].lstrip("/")
    return text


def extract_pg_error(exc: DatabaseError) -> str:
    """Extrai mensagem legível de RAISE EXCEPTION ou constraint do PostgreSQL."""
    cause = getattr(exc, "__cause__", None)
    diag = getattr(cause, "diag", None)
    if diag and getattr(diag, "message_primary", None):
        return str(diag.message_primary)
    return str(exc).splitlines()[0]


def _rows_to_dicts(cursor) -> list[dict[str, Any]]:
    cols = [c[0] for c in cursor.description]
    return [dict(zip(cols, row)) for row in cursor.fetchall()]


def executar_select(sql: str, params: list[Any] | tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    """Executa uma consulta SELECT parametrizada e devolve lista de dicionários."""
    with connection.cursor() as cur:
        cur.execute(sql, params)
        return _rows_to_dicts(cur)


def executar_select_um(sql: str, params: list[Any] | tuple[Any, ...] = ()) -> dict[str, Any] | None:
    """Executa uma consulta SELECT parametrizada e devolve o primeiro registo ou None."""
    linhas = executar_select(sql, params)
    return linhas[0] if linhas else None


def executar_comando(sql: str, params: list[Any] | tuple[Any, ...] = ()) -> dict[str, Any] | None:
    """Executa INSERT/UPDATE/DELETE parametrizado (com RETURNING opcional)."""
    with transaction.atomic():
        with connection.cursor() as cur:
            cur.execute(sql, params)
            if cur.description:
                cols = [c[0] for c in cur.description]
                row = cur.fetchone()
                return dict(zip(cols, row)) if row else None
    return None


# ---------------------------------------------------------------------------
# Vistas SQL (ABD Aula 3 & 6)
# ---------------------------------------------------------------------------

def listar_vista(nome_vista: str, filtro_sql: str = "", params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    """Consulta uma vista PostgreSQL validada por lista branca."""
    if nome_vista not in ALLOWED_VIEWS:
        raise ValueError(f"Vista não permitida: {nome_vista}")
    sql = f"SELECT * FROM {nome_vista}"
    if filtro_sql:
        sql += f" WHERE {filtro_sql}"
    return executar_select(sql, params)


# ---------------------------------------------------------------------------
# Procedimentos Armazenados e Funções PL/pgSQL (ABD Aulas 1–5)
# ---------------------------------------------------------------------------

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
    """Invoca CALL sp_criar_encomenda_completa e devolve (id_encomenda, id_trabalho)."""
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


def adicionar_trabalho(
    *,
    id_encomenda: int,
    id_tipo_trabalho: int,
    id_cor: int | None,
    desc_trabalho: str | None,
    material: str | None = None,
) -> int:
    """Invoca CALL sp_adicionar_trabalho e devolve id_trabalho (INOUT)."""
    with transaction.atomic():
        with connection.cursor() as cur:
            cur.execute(
                "CALL sp_adicionar_trabalho(%s, %s, %s, %s, %s, NULL);",
                [id_encomenda, id_tipo_trabalho, id_cor, material or "", desc_trabalho or ""],
            )
            row = cur.fetchone()
    return int(row[0])


def atualizar_progresso_trabalho(id_trabalho: int, percentagem: int) -> None:
    """Invoca CALL sp_atualizar_progresso_trabalho."""
    with transaction.atomic():
        with connection.cursor() as cur:
            cur.execute("CALL sp_atualizar_progresso_trabalho(%s, %s);", [id_trabalho, percentagem])


def associar_dentes(id_grupo: int, numeros_fdi: list[int]) -> None:
    """Invoca CALL sp_associar_dentes."""
    with transaction.atomic():
        with connection.cursor() as cur:
            cur.execute("CALL sp_associar_dentes(%s, %s::INTEGER[]);", [id_grupo, numeros_fdi])


def avancar_etapa_trabalho(id_trabalho: int) -> None:
    """Invoca CALL sp_avancar_etapa_trabalho."""
    with transaction.atomic():
        with connection.cursor() as cur:
            cur.execute("CALL sp_avancar_etapa_trabalho(%s);", [id_trabalho])


def cancelar_encomenda(id_encomenda: int, motivo: str) -> None:
    """Invoca CALL sp_cancelar_encomenda."""
    with transaction.atomic():
        with connection.cursor() as cur:
            cur.execute("CALL sp_cancelar_encomenda(%s, %s);", [id_encomenda, motivo])


def listar_dentes_trabalho(id_trabalho: int) -> list[dict[str, Any]]:
    """Invoca SELECT fn_dentes_do_trabalho(%s) e devolve lista de {numero_fdi}."""
    row = executar_select_um("SELECT fn_dentes_do_trabalho(%s) AS dentes;", [id_trabalho])
    texto = (row or {}).get("dentes") or ""
    dentes: list[dict[str, Any]] = []
    for parte in texto.split(","):
        tok = parte.strip()
        if tok.isdigit():
            dentes.append({"numero_fdi": int(tok)})
    return dentes


def gerar_etapas_por_tipo(id_trabalho: int) -> None:
    """Invoca CALL sp_gerar_etapas_por_tipo para gerar as etapas exatas do tipo."""
    with transaction.atomic():
        with connection.cursor() as cur:
            cur.execute("CALL sp_gerar_etapas_por_tipo(%s);", [id_trabalho])


def aceitar_trabalho(id_trabalho: int, data_limite: date | str) -> None:
    """Invoca CALL sp_aceitar_trabalho (exige data_limite e muda para 'Por iniciar')."""
    with transaction.atomic():
        with connection.cursor() as cur:
            cur.execute("CALL sp_aceitar_trabalho(%s, %s);", [id_trabalho, data_limite])


def assumir_etapa(id_trabalho: int, id_etapa: int, colaborador_id: int) -> None:
    """Invoca CALL sp_assumir_etapa com validação das regras de estado."""
    with transaction.atomic():
        with connection.cursor() as cur:
            cur.execute("CALL sp_assumir_etapa(%s, %s, %s);", [id_trabalho, id_etapa, colaborador_id])


def finalizar_etapa_transicao(
    id_etapa: int,
    acao: str,
    proximo_colaborador_id: int | None = None,
    proxima_etapa_id: int | None = None,
    motivo_standby: str | None = None,
) -> None:
    """Invoca CALL sp_finalizar_etapa_transicao (encaminhar / standby / finalizar)."""
    with transaction.atomic():
        with connection.cursor() as cur:
            cur.execute(
                "CALL sp_finalizar_etapa_transicao(%s, %s, %s, %s, %s);",
                [id_etapa, acao, proximo_colaborador_id, proxima_etapa_id, motivo_standby],
            )


def listar_colaboradores() -> list[dict[str, Any]]:
    """Lista administradores e colaboradores disponíveis para atribuição de etapas."""
    return executar_select(
        """
        SELECT u.id AS user_id, u.username,
               TRIM(COALESCE(u.first_name, '') || ' ' || COALESCE(u.last_name, '')) AS nome,
               p.tipo_utilizador, COALESCE(p.is_rececionista, FALSE) AS is_rececionista
        FROM perfil_utilizador p
        JOIN auth_user u ON u.id = p.user_id
        WHERE p.tipo_utilizador IN ('ADMIN', 'COLABORADOR') AND u.is_active = TRUE
        ORDER BY u.first_name, u.username;
        """
    )


# ---------------------------------------------------------------------------
# Perfis e Utilizadores
# ---------------------------------------------------------------------------

def obter_perfil_utilizador(user_id: int) -> dict[str, Any] | None:
    return executar_select_um(
        """
        SELECT p.id_perfil, p.user_id, p.tipo_utilizador, p.is_rececionista,
               p.id_clinica, p.id_medico,
               u.username, u.email, u.first_name, u.last_name, u.is_superuser
        FROM perfil_utilizador p
        JOIN auth_user u ON u.id = p.user_id
        WHERE p.user_id = %s;
        """,
        [user_id],
    )


def criar_ou_atualizar_perfil(
    user_id: int,
    tipo_utilizador: str,
    is_rececionista: bool = False,
    id_clinica: int | None = None,
    id_medico: int | None = None,
) -> dict[str, Any] | None:
    existente = executar_select_um("SELECT id_perfil FROM perfil_utilizador WHERE user_id = %s;", [user_id])
    if existente:
        return executar_comando(
            """
            UPDATE perfil_utilizador
            SET tipo_utilizador = %s, is_rececionista = %s, id_clinica = %s, id_medico = %s
            WHERE user_id = %s
            RETURNING *;
            """,
            [tipo_utilizador, is_rececionista, id_clinica, id_medico, user_id],
        )
    return executar_comando(
        """
        INSERT INTO perfil_utilizador (user_id, tipo_utilizador, is_rececionista, id_clinica, id_medico)
        VALUES (%s, %s, %s, %s, %s)
        RETURNING *;
        """,
        [user_id, tipo_utilizador, is_rececionista, id_clinica, id_medico],
    )


def listar_perfis() -> list[dict[str, Any]]:
    return executar_select(
        """
        SELECT p.id_perfil, p.user_id, p.tipo_utilizador, p.is_rececionista,
               p.id_clinica, p.id_medico,
               u.username, u.email, u.first_name, u.last_name, u.is_active,
               c.nome AS clinica_nome, m.nome AS medico_nome
        FROM perfil_utilizador p
        JOIN auth_user u ON u.id = p.user_id
        LEFT JOIN clinicas c ON c.id_clinica = p.id_clinica
        LEFT JOIN medicos m ON m.id_medico = p.id_medico
        ORDER BY u.username;
        """
    )


# ---------------------------------------------------------------------------
# Clínicas, Médicos e Pacientes
# ---------------------------------------------------------------------------

def listar_clinicas(id_clinica: int | None = None) -> list[dict[str, Any]]:
    sql = """
        SELECT c.id_clinica, c.nome, c.nif, c.morada, c.telefone, c.email,
               COALESCE(cfg.ativa, TRUE) AS ativa,
               COALESCE(cfg.validada, TRUE) AS validada,
               COALESCE(cfg.faturacao, 'Mensal') AS faturacao
        FROM clinicas c
        LEFT JOIN clinicas_config_portal cfg ON cfg.id_clinica = c.id_clinica
    """
    params: list[Any] = []
    if id_clinica is not None:
        sql += " WHERE c.id_clinica = %s"
        params.append(id_clinica)
    sql += " ORDER BY c.id_clinica;"
    return executar_select(sql, params)


def obter_clinica(id_clinica: int) -> dict[str, Any] | None:
    linhas = listar_clinicas(id_clinica=id_clinica)
    return linhas[0] if linhas else None


def inserir_clinica(nome: str, nif: str, morada: str = "", telefone: str = "", email: str = "") -> dict[str, Any] | None:
    row = executar_comando(
        """
        INSERT INTO clinicas (nome, nif, morada, telefone, email)
        VALUES (%s, %s, %s, %s, %s)
        RETURNING *;
        """,
        [nome, nif, morada or None, telefone or None, email or None],
    )
    if row:
        executar_comando(
            """
            INSERT INTO clinicas_config_portal (id_clinica, ativa, validada, faturacao)
            VALUES (%s, TRUE, TRUE, 'Mensal')
            ON CONFLICT (id_clinica) DO NOTHING;
            """,
            [row["id_clinica"]],
        )
    return row


def atualizar_clinica(id_clinica: int, dados: dict[str, Any]) -> dict[str, Any] | None:
    campos = []
    valores: list[Any] = []
    for k in ("nome", "nif", "morada", "telefone", "email"):
        if k in dados:
            campos.append(f"{k} = %s")
            valores.append(dados[k])
    if campos:
        valores.append(id_clinica)
        executar_comando(f"UPDATE clinicas SET {', '.join(campos)} WHERE id_clinica = %s;", valores)
    if any(k in dados for k in ("ativa", "validada", "faturacao")):
        executar_comando(
            """
            INSERT INTO clinicas_config_portal (id_clinica, ativa, validada, faturacao)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (id_clinica) DO UPDATE
            SET ativa = EXCLUDED.ativa, validada = EXCLUDED.validada, faturacao = EXCLUDED.faturacao;
            """,
            [
                id_clinica,
                bool(dados.get("ativa", True)),
                bool(dados.get("validada", True)),
                dados.get("faturacao", "Mensal"),
            ],
        )
    return obter_clinica(id_clinica)


def apagar_clinica(id_clinica: int) -> None:
    executar_comando("DELETE FROM clinicas WHERE id_clinica = %s;", [id_clinica])


def listar_medicos(id_clinica: int | None = None) -> list[dict[str, Any]]:
    sql = """
        SELECT m.id_medico, m.nome, m.especialidade, m.contato, m.id_clinica,
               c.nome AS clinica_nome,
               o.numero_ordem, o.pin, COALESCE(o.ativo, TRUE) AS omd_ativo
        FROM medicos m
        JOIN clinicas c ON c.id_clinica = m.id_clinica
        LEFT JOIN medicos_acesso_omd o ON o.id_medico = m.id_medico
    """
    params: list[Any] = []
    if id_clinica is not None:
        sql += " WHERE m.id_clinica = %s"
        params.append(id_clinica)
    sql += " ORDER BY m.id_medico;"
    return executar_select(sql, params)


def obter_medico(id_medico: int) -> dict[str, Any] | None:
    return executar_select_um(
        """
        SELECT m.id_medico, m.nome, m.especialidade, m.contato, m.id_clinica,
               c.nome AS clinica_nome, o.numero_ordem, o.pin
        FROM medicos m
        JOIN clinicas c ON c.id_clinica = m.id_clinica
        LEFT JOIN medicos_acesso_omd o ON o.id_medico = m.id_medico
        WHERE m.id_medico = %s;
        """,
        [id_medico],
    )


def obter_medico_por_omd(numero_ordem: str) -> dict[str, Any] | None:
    return executar_select_um(
        """
        SELECT o.id_acesso, o.id_medico, o.numero_ordem, o.pin, o.ativo,
               m.nome, m.especialidade, m.id_clinica, c.nome AS clinica_nome
        FROM medicos_acesso_omd o
        JOIN medicos m ON m.id_medico = o.id_medico
        JOIN clinicas c ON c.id_clinica = m.id_clinica
        WHERE UPPER(TRIM(o.numero_ordem)) = UPPER(TRIM(%s)) AND o.ativo = TRUE;
        """,
        [numero_ordem],
    )


def inserir_medico(nome: str, id_clinica: int, especialidade: str = "", contato: str = "") -> dict[str, Any] | None:
    return executar_comando(
        """
        INSERT INTO medicos (nome, especialidade, contato, id_clinica)
        VALUES (%s, %s, %s, %s)
        RETURNING *;
        """,
        [nome, especialidade or None, contato or None, id_clinica],
    )


def listar_pacientes(id_clinica: int | None = None) -> list[dict[str, Any]]:
    if id_clinica is not None:
        return executar_select(
            """
            SELECT DISTINCT p.id_paciente, p.nome, p.data_nascimento, p.idade, p.genero, p.contato
            FROM pacientes p
            JOIN encomendas e ON e.id_paciente = p.id_paciente
            JOIN medicos m ON m.id_medico = e.id_medico
            WHERE m.id_clinica = %s
            ORDER BY p.id_paciente;
            """,
            [id_clinica],
        )
    return executar_select(
        "SELECT id_paciente, nome, data_nascimento, idade, genero, contato FROM pacientes ORDER BY id_paciente;"
    )


def obter_paciente(id_paciente: int) -> dict[str, Any] | None:
    return executar_select_um(
        "SELECT id_paciente, nome, data_nascimento, idade, genero, contato FROM pacientes WHERE id_paciente = %s;",
        [id_paciente],
    )


def inserir_paciente(
    nome: str,
    data_nascimento: date | str | None = None,
    genero: str = "",
    contato: str = "",
    idade: int | None = None,
) -> dict[str, Any] | None:
    row = executar_comando(
        """
        INSERT INTO pacientes (nome, data_nascimento, genero, contato)
        VALUES (%s, %s, %s, %s)
        RETURNING *;
        """,
        [nome, data_nascimento or None, genero or None, contato or None],
    )
    if row and idade is not None and data_nascimento is None:
        row = executar_comando(
            "UPDATE pacientes SET idade = %s WHERE id_paciente = %s RETURNING *;",
            [idade, row["id_paciente"]],
        )
    return row


# ---------------------------------------------------------------------------
# Catálogos (Tipos de Trabalho, Materiais, Cores, Dentes)
# ---------------------------------------------------------------------------

def listar_tipos_trabalho() -> list[dict[str, Any]]:
    return executar_select("SELECT id_tipo_trabalho, designacao, descricao FROM tipos_trabalho ORDER BY id_tipo_trabalho;")


def listar_materiais() -> list[dict[str, Any]]:
    return executar_select(
        "SELECT id_material, designacao, unidade_medida, lote, descricao FROM materiais ORDER BY id_material;"
    )


def inserir_material(
    designacao: str,
    unidade_medida: str = "",
    lote: str = "",
    descricao: str = "",
) -> dict[str, Any] | None:
    return executar_comando(
        """
        INSERT INTO materiais (designacao, unidade_medida, lote, descricao)
        VALUES (%s, %s, %s, %s)
        RETURNING *;
        """,
        [designacao, unidade_medida or None, lote or None, descricao or None],
    )


def listar_cores() -> list[dict[str, Any]]:
    return executar_select("SELECT id_cor, codigo, designacao, escala FROM cores ORDER BY id_cor;")


def listar_dentes() -> list[dict[str, Any]]:
    return executar_select("SELECT id_dente, numero_fdi, designacao FROM dentes ORDER BY numero_fdi;")


# ---------------------------------------------------------------------------
# Encomendas, Trabalhos, Etapas, Grupos de Dentes e Materiais de Trabalho
# ---------------------------------------------------------------------------

def listar_encomendas(id_clinica: int | None = None, estado: str | None = None, q: str | None = None) -> list[dict[str, Any]]:
    sql = """
        SELECT e.id_encomenda, e.id_encomenda AS pk, e.data_encomenda, e.data_entrega, e.data_prevista_entrega,
               e.estado, e.observacoes, e.informacoes_clinicas, e.id_medico, e.id_paciente,
               m.nome AS medico_nome, m.id_clinica, c.nome AS clinica_nome, p.nome AS paciente_nome
        FROM encomendas e
        JOIN medicos m ON m.id_medico = e.id_medico
        JOIN clinicas c ON c.id_clinica = m.id_clinica
        JOIN pacientes p ON p.id_paciente = e.id_paciente
        WHERE 1=1
    """
    params: list[Any] = []
    if id_clinica is not None:
        sql += " AND m.id_clinica = %s"
        params.append(id_clinica)
    if estado:
        sql += " AND e.estado = %s"
        params.append(estado)
    if q:
        sql += " AND (p.nome ILIKE %s OR m.nome ILIKE %s OR c.nome ILIKE %s OR CAST(e.id_encomenda AS TEXT) ILIKE %s)"
        like = f"%{q}%"
        params.extend([like, like, like, like])
    sql += " ORDER BY e.id_encomenda DESC;"
    return executar_select(sql, params)


def obter_encomenda(id_encomenda: int) -> dict[str, Any] | None:
    return executar_select_um(
        """
        SELECT e.id_encomenda, e.data_encomenda, e.data_entrega, e.data_prevista_entrega,
               e.estado, e.observacoes, e.informacoes_clinicas, e.id_medico, e.id_paciente,
               m.nome AS medico_nome, m.id_clinica, c.nome AS clinica_nome, p.nome AS paciente_nome
        FROM encomendas e
        JOIN medicos m ON m.id_medico = e.id_medico
        JOIN clinicas c ON c.id_clinica = m.id_clinica
        JOIN pacientes p ON p.id_paciente = e.id_paciente
        WHERE e.id_encomenda = %s;
        """,
        [id_encomenda],
    )


def atualizar_encomenda(id_encomenda: int, dados: dict[str, Any]) -> dict[str, Any] | None:
    campos = []
    valores: list[Any] = []
    for k in ("data_prevista_entrega", "data_entrega", "estado", "observacoes", "informacoes_clinicas", "id_medico", "id_paciente"):
        if k in dados:
            campos.append(f"{k} = %s")
            valores.append(dados[k])
    if campos:
        valores.append(id_encomenda)
        executar_comando(f"UPDATE encomendas SET {', '.join(campos)} WHERE id_encomenda = %s;", valores)
    return obter_encomenda(id_encomenda)


def apagar_encomenda(id_encomenda: int) -> None:
    """Dispara trg_encomenda_no_delete quando protegida no SGBD."""
    executar_comando("DELETE FROM encomendas WHERE id_encomenda = %s;", [id_encomenda])


def listar_trabalhos(
    id_clinica: int | None = None,
    id_encomenda: int | None = None,
    estado: str | None = None,
    desde: datetime | None = None,
) -> list[dict[str, Any]]:
    sql = """
        SELECT t.id_trabalho, t.id_trabalho AS pk, t.descricao, t.material, t.estado, t.percentagem_conclusao,
               t.data_inicio, t.data_conclusao, t.notas_adicionais, t.id_encomenda,
               t.id_tipo_trabalho, t.id_cor, t.aceite, t.data_limite, t.motivo_standby,
               t.colaborador_atual_id, t.natureza, t.material_fisico_enviado,
               t.data_proxima_consulta, t.data_aceitacao,
               tt.designacao AS tipo_trabalho,
               cor.codigo AS cor_codigo, cor.designacao AS cor_designacao,
               e.estado AS estado_encomenda, e.data_encomenda, e.data_prevista_entrega,
               e.id_medico, e.id_paciente,
               m.nome AS medico_nome, m.id_clinica,
               c.nome AS clinica_nome,
               p.nome AS paciente_nome, p.genero AS paciente_genero, p.idade AS paciente_idade,
               u.username AS colaborador_username
        FROM trabalhos t
        JOIN encomendas e ON e.id_encomenda = t.id_encomenda
        JOIN medicos m ON m.id_medico = e.id_medico
        JOIN clinicas c ON c.id_clinica = m.id_clinica
        JOIN pacientes p ON p.id_paciente = e.id_paciente
        JOIN tipos_trabalho tt ON tt.id_tipo_trabalho = t.id_tipo_trabalho
        LEFT JOIN cores cor ON cor.id_cor = t.id_cor
        LEFT JOIN auth_user u ON u.id = t.colaborador_atual_id
        WHERE 1=1
    """
    params: list[Any] = []
    if id_clinica is not None:
        sql += " AND m.id_clinica = %s"
        params.append(id_clinica)
    if id_encomenda is not None:
        sql += " AND t.id_encomenda = %s"
        params.append(id_encomenda)
    if estado:
        sql += " AND t.estado = %s"
        params.append(estado)
    if desde is not None:
        sql += """ AND (
            e.data_encomenda >= %s
            OR t.data_inicio >= %s::date
            OR t.data_conclusao >= %s::date
            OR EXISTS (
                SELECT 1 FROM etapas_trabalho et
                WHERE et.id_trabalho = t.id_trabalho
                  AND (et.data_inicio >= %s OR et.data_fim >= %s)
            )
        )"""
        params.extend([desde, desde, desde, desde, desde])
    sql += " ORDER BY t.data_limite ASC NULLS LAST, t.id_trabalho DESC;"
    return executar_select(sql, params)


def obter_trabalho(id_trabalho: int) -> dict[str, Any] | None:
    return executar_select_um(
        """
        SELECT t.id_trabalho, t.descricao, t.material, t.estado, t.percentagem_conclusao,
               t.data_inicio, t.data_conclusao, t.notas_adicionais, t.id_encomenda,
               t.id_tipo_trabalho, t.id_cor, t.aceite, t.data_limite, t.motivo_standby,
               t.colaborador_atual_id, t.natureza, t.material_fisico_enviado,
               t.data_proxima_consulta, t.data_aceitacao,
               tt.designacao AS tipo_trabalho,
               cor.codigo AS cor_codigo, cor.designacao AS cor_designacao,
               e.estado AS estado_encomenda, e.data_encomenda, e.data_prevista_entrega,
               e.id_medico, e.id_paciente,
               m.nome AS medico_nome, m.id_clinica,
               c.nome AS clinica_nome,
               p.nome AS paciente_nome, p.genero AS paciente_genero, p.idade AS paciente_idade,
               u.username AS colaborador_username
        FROM trabalhos t
        JOIN encomendas e ON e.id_encomenda = t.id_encomenda
        JOIN medicos m ON m.id_medico = e.id_medico
        JOIN clinicas c ON c.id_clinica = m.id_clinica
        JOIN pacientes p ON p.id_paciente = e.id_paciente
        JOIN tipos_trabalho tt ON tt.id_tipo_trabalho = t.id_tipo_trabalho
        LEFT JOIN cores cor ON cor.id_cor = t.id_cor
        LEFT JOIN auth_user u ON u.id = t.colaborador_atual_id
        WHERE t.id_trabalho = %s;
        """,
        [id_trabalho],
    )


def atualizar_trabalho(id_trabalho: int, dados: dict[str, Any]) -> dict[str, Any] | None:
    campos = []
    valores: list[Any] = []
    for k in (
        "descricao",
        "material",
        "estado",
        "percentagem_conclusao",
        "data_inicio",
        "data_conclusao",
        "notas_adicionais",
        "aceite",
        "data_limite",
        "motivo_standby",
        "colaborador_atual_id",
        "id_cor",
        "id_tipo_trabalho",
        "natureza",
        "material_fisico_enviado",
        "data_proxima_consulta",
        "data_aceitacao",
    ):
        if k in dados:
            campos.append(f"{k} = %s")
            valores.append(dados[k])
    if campos:
        valores.append(id_trabalho)
        executar_comando(f"UPDATE trabalhos SET {', '.join(campos)} WHERE id_trabalho = %s;", valores)
    return obter_trabalho(id_trabalho)


def listar_etapas_trabalho(
    id_trabalho: int | None = None,
    id_clinica: int | None = None,
    desde: datetime | None = None,
) -> list[dict[str, Any]]:
    sql = """
        SELECT et.id_etapa, et.designacao, et.ordem, et.estado, et.data_inicio, et.data_fim,
               et.id_trabalho, et.colaborador_id, t.descricao AS trabalho_descricao,
               u.username AS colaborador_username
        FROM etapas_trabalho et
        JOIN trabalhos t ON t.id_trabalho = et.id_trabalho
        JOIN encomendas e ON e.id_encomenda = t.id_encomenda
        JOIN medicos m ON m.id_medico = e.id_medico
        LEFT JOIN auth_user u ON u.id = et.colaborador_id
        WHERE 1=1
    """
    params: list[Any] = []
    if id_trabalho is not None:
        sql += " AND et.id_trabalho = %s"
        params.append(id_trabalho)
    if id_clinica is not None:
        sql += " AND m.id_clinica = %s"
        params.append(id_clinica)
    if desde is not None:
        sql += " AND (et.data_inicio >= %s OR et.data_fim >= %s OR e.data_encomenda >= %s)"
        params.extend([desde, desde, desde])
    sql += " ORDER BY et.id_trabalho, et.ordem, et.id_etapa;"
    return executar_select(sql, params)


def inserir_etapa_trabalho(
    id_trabalho: int,
    designacao: str,
    ordem: int,
    estado: str = "Pendente",
    colaborador_id: int | None = None,
) -> dict[str, Any] | None:
    return executar_comando(
        """
        INSERT INTO etapas_trabalho (designacao, ordem, estado, id_trabalho, colaborador_id)
        VALUES (%s, %s, %s, %s, %s)
        RETURNING *;
        """,
        [designacao, ordem, estado, id_trabalho, colaborador_id],
    )


def atualizar_etapa_trabalho(
    id_etapa: int,
    estado: str | None = None,
    colaborador_id: int | None = None,
) -> dict[str, Any] | None:
    """Atualiza etapa (inclui suporte ao padrão Outbox da Aula 10 de ADM)."""
    campos = []
    valores: list[Any] = []
    if estado is not None:
        # Normaliza estado vindo do mobile ("concluida" -> "Concluída", "em_curso" -> "Em Execução")
        mapa = {
            "concluida": "Concluída",
            "concluída": "Concluída",
            "em_curso": "Em Execução",
            "em execucao": "Em Execução",
            "pendente": "Pendente",
        }
        estado_norm = mapa.get(estado.strip().lower(), estado)
        campos.append("estado = %s")
        valores.append(estado_norm)
        if estado_norm == "Concluída":
            campos.append("data_fim = COALESCE(data_fim, NOW())")
        elif estado_norm == "Em Execução":
            campos.append("data_inicio = COALESCE(data_inicio, NOW())")
    if colaborador_id is not None:
        campos.append("colaborador_id = %s")
        valores.append(colaborador_id)
    if not campos:
        return executar_select_um("SELECT * FROM etapas_trabalho WHERE id_etapa = %s;", [id_etapa])
    valores.append(id_etapa)
    return executar_comando(
        f"UPDATE etapas_trabalho SET {', '.join(campos)} WHERE id_etapa = %s RETURNING *;",
        valores,
    )


def criar_grupo_dentes(
    id_trabalho: int,
    designacao: str,
    observacoes: str = "",
    id_material: int | None = None,
    id_cor: int | None = None,
) -> dict[str, Any] | None:
    return executar_comando(
        """
        INSERT INTO grupos_dentes (designacao, observacoes, id_material, id_cor, id_trabalho)
        VALUES (%s, %s, %s, %s, %s)
        RETURNING *;
        """,
        [designacao, observacoes or None, id_material, id_cor, id_trabalho],
    )


def listar_grupos_dentes(id_trabalho: int | None = None) -> list[dict[str, Any]]:
    sql = """
        SELECT g.id_grupo, g.designacao, g.observacoes, g.id_material, g.id_cor, g.id_trabalho,
               m.designacao AS material_nome, c.codigo AS cor_codigo
        FROM grupos_dentes g
        LEFT JOIN materiais m ON m.id_material = g.id_material
        LEFT JOIN cores c ON c.id_cor = g.id_cor
    """
    params: list[Any] = []
    if id_trabalho is not None:
        sql += " WHERE g.id_trabalho = %s"
        params.append(id_trabalho)
    sql += " ORDER BY g.id_grupo;"
    return executar_select(sql, params)


def adicionar_material_trabalho(id_trabalho: int, id_material: int, quantidade: float = 1, observacoes: str = "") -> dict[str, Any] | None:
    return executar_comando(
        """
        INSERT INTO trabalhos_materiais (quantidade, observacoes, id_trabalho, id_material)
        VALUES (%s, %s, %s, %s)
        RETURNING *;
        """,
        [quantidade, observacoes or None, id_trabalho, id_material],
    )


def listar_materiais_trabalho(id_trabalho: int) -> list[dict[str, Any]]:
    return executar_select(
        """
        SELECT tm.id_trabalho_material, tm.quantidade, tm.observacoes, tm.id_trabalho, tm.id_material,
               m.designacao AS material_nome, m.unidade_medida
        FROM trabalhos_materiais tm
        JOIN materiais m ON m.id_material = tm.id_material
        WHERE tm.id_trabalho = %s
        ORDER BY tm.id_trabalho_material;
        """,
        [id_trabalho],
    )


# ---------------------------------------------------------------------------
# Ficheiros (STL) e Fotografias Clínicas (ADM Aulas 11 e 12)
# ---------------------------------------------------------------------------

def listar_ficheiros(
    id_trabalho: int | None = None,
    id_clinica: int | None = None,
    apenas_visiveis_cliente: bool = False,
) -> list[dict[str, Any]]:
    sql = """
        SELECT f.id_ficheiro, f.nome, f.formato, f.caminho, f.id_trabalho, f.visivel_cliente, m.id_clinica
        FROM ficheiros f
        JOIN trabalhos t ON t.id_trabalho = f.id_trabalho
        JOIN encomendas e ON e.id_encomenda = t.id_encomenda
        JOIN medicos m ON m.id_medico = e.id_medico
        WHERE 1=1
    """
    params: list[Any] = []
    if id_trabalho is not None:
        sql += " AND f.id_trabalho = %s"
        params.append(id_trabalho)
    if id_clinica is not None:
        sql += " AND m.id_clinica = %s"
        params.append(id_clinica)
    if apenas_visiveis_cliente:
        sql += " AND f.visivel_cliente = TRUE"
    sql += " ORDER BY f.id_ficheiro DESC;"
    return executar_select(sql, params)


def obter_ficheiro(id_ficheiro: int) -> dict[str, Any] | None:
    return executar_select_um(
        """
        SELECT f.id_ficheiro, f.nome, f.formato, f.caminho, f.id_trabalho, f.visivel_cliente, f.conteudo, m.id_clinica
        FROM ficheiros f
        JOIN trabalhos t ON t.id_trabalho = f.id_trabalho
        JOIN encomendas e ON e.id_encomenda = t.id_encomenda
        JOIN medicos m ON m.id_medico = e.id_medico
        WHERE f.id_ficheiro = %s;
        """,
        [id_ficheiro],
    )


def inserir_ficheiro(
    id_trabalho: int,
    nome: str,
    formato: str,
    caminho: str,
    visivel_cliente: bool = True,
    conteudo: bytes | None = None,
) -> dict[str, Any] | None:
    return executar_comando(
        """
        INSERT INTO ficheiros (nome, formato, caminho, id_trabalho, visivel_cliente, conteudo)
        VALUES (%s, %s, %s, %s, %s, %s)
        RETURNING id_ficheiro, nome, formato, caminho, id_trabalho, visivel_cliente;
        """,
        [nome, formato, normalize_media_path(caminho), id_trabalho, visivel_cliente, conteudo],
    )


def listar_fotografias(
    id_trabalho: int | None = None,
    id_clinica: int | None = None,
    desde: datetime | None = None,
    apenas_visiveis_cliente: bool = False,
) -> list[dict[str, Any]]:
    sql = """
        SELECT f.id_fotografia, f.caminho, f.data_upload, f.id_trabalho, f.visivel_cliente, m.id_clinica
        FROM fotografias f
        JOIN trabalhos t ON t.id_trabalho = f.id_trabalho
        JOIN encomendas e ON e.id_encomenda = t.id_encomenda
        JOIN medicos m ON m.id_medico = e.id_medico
        WHERE 1=1
    """
    params: list[Any] = []
    if id_trabalho is not None:
        sql += " AND f.id_trabalho = %s"
        params.append(id_trabalho)
    if id_clinica is not None:
        sql += " AND m.id_clinica = %s"
        params.append(id_clinica)
    if desde is not None:
        sql += " AND f.data_upload >= %s"
        params.append(desde)
    if apenas_visiveis_cliente:
        sql += " AND f.visivel_cliente = TRUE"
    sql += " ORDER BY f.id_fotografia DESC;"
    return executar_select(sql, params)


def obter_fotografia(id_fotografia: int) -> dict[str, Any] | None:
    return executar_select_um(
        """
        SELECT f.id_fotografia, f.caminho, f.data_upload, f.id_trabalho, f.visivel_cliente, m.id_clinica
        FROM fotografias f
        JOIN trabalhos t ON t.id_trabalho = f.id_trabalho
        JOIN encomendas e ON e.id_encomenda = t.id_encomenda
        JOIN medicos m ON m.id_medico = e.id_medico
        WHERE f.id_fotografia = %s;
        """,
        [id_fotografia],
    )


def inserir_fotografia(
    id_trabalho: int,
    caminho: str,
    visivel_cliente: bool = True,
) -> dict[str, Any] | None:
    return executar_comando(
        """
        INSERT INTO fotografias (caminho, id_trabalho, visivel_cliente)
        VALUES (%s, %s, %s)
        RETURNING *;
        """,
        [normalize_media_path(caminho), id_trabalho, visivel_cliente],
    )


# ---------------------------------------------------------------------------
# Notas, Notificações, Solicitações, Mensagens e Histórico
# ---------------------------------------------------------------------------

def listar_historico(id_encomenda: int | None = None) -> list[dict[str, Any]]:
    if id_encomenda is not None:
        return executar_select(
            "SELECT * FROM historico_alteracoes WHERE id_encomenda = %s ORDER BY id_alteracao DESC;",
            [id_encomenda],
        )
    return executar_select("SELECT * FROM historico_alteracoes ORDER BY id_alteracao DESC LIMIT 100;")


def listar_notas(id_trabalho: int | None = None, apenas_visiveis_cliente: bool = False) -> list[dict[str, Any]]:
    sql = """
        SELECT n.id_nota, n.id_trabalho, n.autor_id, n.conteudo, n.visivel_cliente, n.data_criacao,
               u.username AS autor_username
        FROM notas_trabalho n
        JOIN auth_user u ON u.id = n.autor_id
        WHERE 1=1
    """
    params: list[Any] = []
    if id_trabalho is not None:
        sql += " AND n.id_trabalho = %s"
        params.append(id_trabalho)
    if apenas_visiveis_cliente:
        sql += " AND n.visivel_cliente = TRUE"
    sql += " ORDER BY n.data_criacao DESC;"
    return executar_select(sql, params)


def inserir_nota(id_trabalho: int, autor_id: int, conteudo: str, visivel_cliente: bool = False) -> dict[str, Any] | None:
    return executar_comando(
        """
        INSERT INTO notas_trabalho (id_trabalho, autor_id, conteudo, visivel_cliente)
        VALUES (%s, %s, %s, %s)
        RETURNING *;
        """,
        [id_trabalho, autor_id, conteudo, visivel_cliente],
    )


def apagar_nota(id_nota: int) -> None:
    executar_comando("DELETE FROM notas_trabalho WHERE id_nota = %s;", [id_nota])


def listar_notificacoes(user_id: int | None = None, desde: datetime | None = None) -> list[dict[str, Any]]:
    sql = "SELECT * FROM notificacoes WHERE 1=1"
    params: list[Any] = []
    if user_id is not None:
        sql += " AND user_id = %s"
        params.append(user_id)
    if desde is not None:
        sql += " AND data_criacao >= %s"
        params.append(desde)
    sql += " ORDER BY data_criacao DESC"
    if user_id is None:
        sql += " LIMIT 100"
    sql += ";"
    return executar_select(sql, params)


def inserir_notificacao(user_id: int, mensagem: str, id_trabalho: int | None = None) -> dict[str, Any] | None:
    return executar_comando(
        """
        INSERT INTO notificacoes (user_id, id_trabalho, mensagem, lida)
        VALUES (%s, %s, %s, FALSE)
        RETURNING *;
        """,
        [user_id, id_trabalho, mensagem],
    )


def marcar_notificacao_lida(id_notificacao: int, user_id: int | None = None) -> dict[str, Any] | None:
    if user_id is not None:
        return executar_comando(
            "UPDATE notificacoes SET lida = TRUE WHERE id_notificacao = %s AND user_id = %s RETURNING *;",
            [id_notificacao, user_id],
        )
    return executar_comando(
        "UPDATE notificacoes SET lida = TRUE WHERE id_notificacao = %s RETURNING *;",
        [id_notificacao],
    )


def listar_solicitacoes(id_clinica: int | None = None) -> list[dict[str, Any]]:
    sql = """
        SELECT s.id_solicitacao, s.id_trabalho, s.id_medico, s.tipo, s.estado, s.motivo,
               s.termo_aceite_em, s.termo_versao, s.decidido_por_id, s.data_criacao,
               m.nome AS medico_nome, m.id_clinica, t.descricao AS trabalho_descricao
        FROM solicitacoes_trabalho s
        JOIN trabalhos t ON t.id_trabalho = s.id_trabalho
        JOIN encomendas e ON e.id_encomenda = t.id_encomenda
        JOIN medicos m ON m.id_medico = e.id_medico
        WHERE 1=1
    """
    params: list[Any] = []
    if id_clinica is not None:
        sql += " AND m.id_clinica = %s"
        params.append(id_clinica)
    sql += " ORDER BY s.data_criacao DESC;"
    return executar_select(sql, params)


def inserir_solicitacao(
    id_trabalho: int,
    tipo: str,
    motivo: str,
    id_medico: int | None = None,
    termo_versao: str = "1.0",
) -> dict[str, Any] | None:
    return executar_comando(
        """
        INSERT INTO solicitacoes_trabalho (id_trabalho, id_medico, tipo, estado, motivo, termo_aceite_em, termo_versao)
        VALUES (%s, %s, %s, 'pendente', %s, NOW(), %s)
        RETURNING *;
        """,
        [id_trabalho, id_medico, tipo, motivo, termo_versao],
    )


def decidir_solicitacao(id_solicitacao: int, estado: str, decidido_por_id: int) -> dict[str, Any] | None:
    return executar_comando(
        """
        UPDATE solicitacoes_trabalho
        SET estado = %s, decidido_por_id = %s
        WHERE id_solicitacao = %s
        RETURNING *;
        """,
        [estado, decidido_por_id, id_solicitacao],
    )


def listar_mensagens(id_clinica: int | None = None, id_trabalho: int | None = None) -> list[dict[str, Any]]:
    sql = """
        SELECT m.id_mensagem, m.autor_id, m.autor_nome, m.texto, m.id_trabalho, m.id_clinica, m.data_criacao
        FROM mensagens_portal m
        WHERE 1=1
    """
    params: list[Any] = []
    if id_clinica is not None:
        sql += " AND m.id_clinica = %s"
        params.append(id_clinica)
    if id_trabalho is not None:
        sql += " AND m.id_trabalho = %s"
        params.append(id_trabalho)
    sql += " ORDER BY m.data_criacao ASC;"
    return executar_select(sql, params)


def inserir_mensagem(
    autor_nome: str,
    texto: str,
    autor_id: int | None = None,
    id_trabalho: int | None = None,
    id_clinica: int | None = None,
) -> dict[str, Any] | None:
    return executar_comando(
        """
        INSERT INTO mensagens_portal (autor_id, autor_nome, texto, id_trabalho, id_clinica)
        VALUES (%s, %s, %s, %s, %s)
        RETURNING *;
        """,
        [autor_id, autor_nome, texto, id_trabalho, id_clinica],
    )


# ---------------------------------------------------------------------------
# Endpoints Públicos e Recuperação de Palavra-Passe
# ---------------------------------------------------------------------------

def inserir_contacto_publico(nome: str, email: str, assunto: str, mensagem: str) -> dict[str, Any] | None:
    return executar_comando(
        """
        INSERT INTO contactos_publicos (nome, email, assunto, mensagem)
        VALUES (%s, %s, %s, %s)
        RETURNING *;
        """,
        [nome, email, assunto, mensagem],
    )


def inserir_newsletter(email: str, consentimento: bool = True) -> dict[str, Any] | None:
    return executar_comando(
        """
        INSERT INTO newsletter_subscricoes (email, consentimento)
        VALUES (%s, %s)
        ON CONFLICT (email) DO UPDATE SET consentimento = EXCLUDED.consentimento
        RETURNING *;
        """,
        [email, consentimento],
    )


def criar_codigo_recuperacao(user_id: int, code_hash: str, expira_em: datetime) -> dict[str, Any] | None:
    return executar_comando(
        """
        INSERT INTO codigos_recuperacao_password (user_id, code_hash, expira_em, usado)
        VALUES (%s, %s, %s, FALSE)
        RETURNING *;
        """,
        [user_id, code_hash, expira_em],
    )


def obter_codigo_recuperacao_valido(user_id: int, code_hash: str) -> dict[str, Any] | None:
    return executar_select_um(
        """
        SELECT * FROM codigos_recuperacao_password
        WHERE user_id = %s AND code_hash = %s AND usado = FALSE AND expira_em > NOW()
        ORDER BY id_codigo DESC LIMIT 1;
        """,
        [user_id, code_hash],
    )


def marcar_codigo_recuperacao_usado(id_codigo: int) -> None:
    executar_comando("UPDATE codigos_recuperacao_password SET usado = TRUE WHERE id_codigo = %s;", [id_codigo])
