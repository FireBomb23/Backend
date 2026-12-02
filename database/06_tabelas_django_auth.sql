-- =============================================================================
-- LabCD · Ligação ao sistema de utilizadores do Django (auth_user)
-- Ordem de execução: 6 de 7 (só depois de `python manage.py migrate`)
-- =============================================================================
--
-- PARA A DEFESA
--   * O Django já traz a tabela auth_user (login e palavra-passe). Aqui só
--     acrescentamos o perfil, para saber o que cada utilizador pode fazer.
--   * Há três tipos: ADMIN, COLABORADOR (laboratório) e CLIENTE (clínica).
--     O CHECK na coluna tipo_utilizador impede qualquer outro valor.
--   * Por isso este script tem de correr depois do migrate: a chave
--     estrangeira aponta para uma tabela que o Django é que cria.
-- =============================================================================

-- 1. Perfil de utilizador associado à tabela auth_user do Django
CREATE TABLE IF NOT EXISTS perfil_utilizador (
    id_perfil SERIAL PRIMARY KEY,
    user_id INTEGER UNIQUE NOT NULL REFERENCES auth_user(id) ON DELETE CASCADE,
    tipo_utilizador VARCHAR(20) NOT NULL CHECK (tipo_utilizador IN ('ADMIN', 'COLABORADOR', 'CLIENTE')),
    is_rececionista BOOLEAN DEFAULT FALSE,
    id_clinica INTEGER REFERENCES clinicas(id_clinica) ON DELETE SET NULL,
    id_medico INTEGER REFERENCES medicos(id_medico) ON DELETE SET NULL
);

-- 2. Campos adicionais em trabalhos e etapas para fluxo de trabalho
ALTER TABLE trabalhos ADD COLUMN IF NOT EXISTS aceite BOOLEAN DEFAULT FALSE;
ALTER TABLE trabalhos ADD COLUMN IF NOT EXISTS data_limite DATE;
ALTER TABLE trabalhos ADD COLUMN IF NOT EXISTS motivo_standby TEXT;
ALTER TABLE trabalhos ADD COLUMN IF NOT EXISTS colaborador_atual_id INTEGER REFERENCES auth_user(id);

ALTER TABLE etapas_trabalho ADD COLUMN IF NOT EXISTS colaborador_id INTEGER REFERENCES auth_user(id);

-- 3. Tabela de Notas (Internas vs Destinadas ao Cliente)
CREATE TABLE IF NOT EXISTS notas_trabalho (
    id_nota SERIAL PRIMARY KEY,
    id_trabalho INTEGER NOT NULL REFERENCES trabalhos(id_trabalho) ON DELETE CASCADE,
    autor_id INTEGER NOT NULL REFERENCES auth_user(id),
    conteudo TEXT NOT NULL,
    visivel_cliente BOOLEAN DEFAULT FALSE,
    data_criacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 4. Tabela de Notificações para o Cliente
CREATE TABLE IF NOT EXISTS notificacoes (
    id_notificacao SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES auth_user(id) ON DELETE CASCADE,
    id_trabalho INTEGER REFERENCES trabalhos(id_trabalho) ON DELETE CASCADE,
    mensagem TEXT NOT NULL,
    lida BOOLEAN DEFAULT FALSE,
    data_criacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 5. Índices para as associações Django
CREATE INDEX IF NOT EXISTS idx_perfil_utilizador_clinica ON perfil_utilizador(id_clinica);
CREATE INDEX IF NOT EXISTS idx_perfil_utilizador_medico ON perfil_utilizador(id_medico);
CREATE INDEX IF NOT EXISTS idx_trabalhos_colaborador_atual ON trabalhos(colaborador_atual_id);
CREATE INDEX IF NOT EXISTS idx_etapas_trabalho_colaborador ON etapas_trabalho(colaborador_id);
CREATE INDEX IF NOT EXISTS idx_notas_trabalho_trabalho ON notas_trabalho(id_trabalho);
CREATE INDEX IF NOT EXISTS idx_notificacoes_user ON notificacoes(user_id);
CREATE INDEX IF NOT EXISTS idx_notificacoes_trabalho ON notificacoes(id_trabalho);
