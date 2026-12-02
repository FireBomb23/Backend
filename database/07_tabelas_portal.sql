-- =============================================================================
-- LabCD · Tabelas de apoio ao portal web e à app móvel
-- Ordem de execução: 7 de 7 (depois do migrate e dos scripts 01 a 06)
-- Não altera as tabelas base criadas em 01 e 06.
-- =============================================================================
--
-- PARA A DEFESA
--   * São as tabelas que só existem por causa do portal: configuração da
--     clínica, login rápido do médico, pedidos pós-entrega, mensagens,
--     contactos do site, newsletter e recuperação de palavra-passe.
--   * Login do médico: usa o número da Ordem dos Médicos Dentistas (OMD) + PIN.
--   * Solicitações (conserto, reabertura, cancelamento) guardam o aceite dos
--     termos e a versão dos mesmos, o que serve de prova legal.
--   * Na recuperação de palavra-passe guardamos só o hash do código, nunca o
--     código em claro, e ele expira (expira_em) e só vale uma vez (usado).
-- =============================================================================

-- 1. Estado e configurações de portal das clínicas
CREATE TABLE IF NOT EXISTS clinicas_config_portal (
    id_clinica INTEGER PRIMARY KEY REFERENCES clinicas(id_clinica) ON DELETE CASCADE,
    ativa BOOLEAN DEFAULT TRUE NOT NULL,
    validada BOOLEAN DEFAULT TRUE NOT NULL,
    faturacao VARCHAR(80) DEFAULT 'Mensal' NOT NULL
);

-- 2. Credenciais OMD + PIN dos médicos para login rápido
CREATE TABLE IF NOT EXISTS medicos_acesso_omd (
    id_acesso SERIAL PRIMARY KEY,
    id_medico INTEGER UNIQUE NOT NULL REFERENCES medicos(id_medico) ON DELETE CASCADE,
    numero_ordem VARCHAR(40) UNIQUE NOT NULL,
    pin VARCHAR(128) NOT NULL,
    ativo BOOLEAN DEFAULT TRUE NOT NULL
);

-- 3. Solicitações pós-entrega / cancelamento de trabalhos
CREATE TABLE IF NOT EXISTS solicitacoes_trabalho (
    id_solicitacao SERIAL PRIMARY KEY,
    id_trabalho INTEGER NOT NULL REFERENCES trabalhos(id_trabalho) ON DELETE CASCADE,
    id_medico INTEGER NOT NULL REFERENCES medicos(id_medico) ON DELETE RESTRICT,
    tipo VARCHAR(40) NOT NULL CHECK (tipo IN ('conserto', 'reabertura', 'cancelamento')),
    estado VARCHAR(40) DEFAULT 'pendente' NOT NULL CHECK (estado IN ('pendente', 'aceite', 'recusada')),
    motivo TEXT NOT NULL,
    termo_aceite_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL,
    termo_versao VARCHAR(40) DEFAULT '2026.1' NOT NULL,
    decidido_por_id INTEGER REFERENCES auth_user(id) ON DELETE SET NULL,
    data_criacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL
);

-- 4. Mensagens entre clínica e laboratório
CREATE TABLE IF NOT EXISTS mensagens_portal (
    id_mensagem SERIAL PRIMARY KEY,
    autor_id INTEGER NOT NULL REFERENCES auth_user(id) ON DELETE CASCADE,
    autor_nome VARCHAR(160) NOT NULL,
    texto TEXT NOT NULL,
    id_trabalho INTEGER REFERENCES trabalhos(id_trabalho) ON DELETE SET NULL,
    id_clinica INTEGER REFERENCES clinicas(id_clinica) ON DELETE SET NULL,
    data_criacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL
);

-- 5. Formulário de contacto público
CREATE TABLE IF NOT EXISTS contactos_publicos (
    id_contacto SERIAL PRIMARY KEY,
    nome VARCHAR(160) NOT NULL,
    email VARCHAR(254) NOT NULL,
    assunto VARCHAR(120) DEFAULT 'Outro' NOT NULL,
    mensagem TEXT NOT NULL,
    data_criacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL
);

-- 6. Subscrições de newsletter
CREATE TABLE IF NOT EXISTS newsletter_subscricoes (
    id_subscricao SERIAL PRIMARY KEY,
    email VARCHAR(254) UNIQUE NOT NULL,
    consentimento BOOLEAN DEFAULT TRUE NOT NULL,
    data_criacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL
);

-- 7. Códigos de recuperação de palavra-passe
CREATE TABLE IF NOT EXISTS codigos_recuperacao_password (
    id_codigo SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES auth_user(id) ON DELETE CASCADE,
    code_hash VARCHAR(64) NOT NULL,
    expira_em TIMESTAMP WITH TIME ZONE NOT NULL,
    usado BOOLEAN DEFAULT FALSE NOT NULL,
    data_criacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL
);

-- 8. Índices
CREATE INDEX IF NOT EXISTS idx_solicitacoes_trabalho ON solicitacoes_trabalho(id_trabalho);
CREATE INDEX IF NOT EXISTS idx_mensagens_portal_clinica ON mensagens_portal(id_clinica);
CREATE INDEX IF NOT EXISTS idx_mensagens_portal_trabalho ON mensagens_portal(id_trabalho);
CREATE INDEX IF NOT EXISTS idx_codigos_recuperacao_user ON codigos_recuperacao_password(user_id);
