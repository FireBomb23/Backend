-- =============================================================================
-- LabCD · Esquema base PostgreSQL (tabelas e índices)
-- Ordem de execução: 1 de 7
-- =============================================================================
--
-- O QUE É ESTE FICHEIRO
--   Cria todas as tabelas do laboratório de prótese dentária, da clínica que
--   encomenda até ao dente que vai ser trabalhado.
--
-- PARA A DEFESA (o que convém saber dizer)
--   * A cadeia principal é: clínica → médico → encomenda → trabalho.
--     Uma encomenda é de um médico e de um paciente, e pode ter vários trabalhos
--     (ex.: uma coroa e uma ponte no mesmo pedido).
--   * Os dentes seguem a notação FDI (11–48), que é a norma internacional.
--     Um "grupo de dentes" liga vários dentes ao mesmo material e cor.
--   * Escolhas de ON DELETE:
--       - CASCADE   → apagar uma encomenda leva consigo trabalhos, etapas e
--                     ficheiros, porque não fazem sentido sozinhos.
--       - RESTRICT  → não se pode apagar uma clínica com médicos, nem um
--                     material que já foi usado num trabalho.
--   * O CHECK em trabalhos.percentagem_conclusao garante valores entre 0 e 100
--     logo na base de dados, mesmo que a aplicação falhe a validar.
--   * Os índices estão nas chaves estrangeiras e no campo "estado", que são as
--     colunas mais usadas em JOINs e filtros.
-- =============================================================================

-- 1. Tabelas Base (sem dependências diretas)
CREATE TABLE IF NOT EXISTS clinicas (
    id_clinica SERIAL PRIMARY KEY,
    nome VARCHAR(100) NOT NULL,
    nif VARCHAR(20) UNIQUE NOT NULL,
    morada VARCHAR(200),
    telefone VARCHAR(20),
    email VARCHAR(100)
);

CREATE TABLE IF NOT EXISTS pacientes (
    id_paciente SERIAL PRIMARY KEY,
    nome VARCHAR(100) NOT NULL,
    data_nascimento DATE,
    idade INTEGER,
    genero VARCHAR(20),
    contato VARCHAR(50)
);

CREATE TABLE IF NOT EXISTS tipos_trabalho (
    id_tipo_trabalho SERIAL PRIMARY KEY,
    designacao VARCHAR(100) NOT NULL,
    descricao TEXT
);

CREATE TABLE IF NOT EXISTS materiais (
    id_material SERIAL PRIMARY KEY,
    designacao VARCHAR(100) NOT NULL,
    unidade_medida VARCHAR(20),
    lote VARCHAR(50),
    descricao TEXT
);

CREATE TABLE IF NOT EXISTS cores (
    id_cor SERIAL PRIMARY KEY,
    codigo VARCHAR(20) NOT NULL,
    designacao VARCHAR(100),
    escala VARCHAR(50)
);

CREATE TABLE IF NOT EXISTS dentes (
    id_dente SERIAL PRIMARY KEY,
    numero_fdi INTEGER UNIQUE NOT NULL,
    designacao VARCHAR(100)
);

-- 2. Tabelas Dependentes (Nível 1)
CREATE TABLE IF NOT EXISTS medicos (
    id_medico SERIAL PRIMARY KEY,
    nome VARCHAR(100) NOT NULL,
    especialidade VARCHAR(100),
    contato VARCHAR(50),
    id_clinica INTEGER NOT NULL REFERENCES clinicas(id_clinica) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS grupos_dentes (
    id_grupo SERIAL PRIMARY KEY,
    designacao VARCHAR(100) NOT NULL,
    observacoes TEXT,
    id_material INTEGER REFERENCES materiais(id_material),
    id_cor INTEGER REFERENCES cores(id_cor)
);

-- 3. Tabelas Nucleares (Encomendas e Trabalhos)
CREATE TABLE IF NOT EXISTS encomendas (
    id_encomenda SERIAL PRIMARY KEY,
    data_encomenda TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    data_entrega DATE,
    data_prevista_entrega DATE,
    estado VARCHAR(50) DEFAULT 'Pendente',
    observacoes TEXT,
    informacoes_clinicas TEXT,
    id_medico INTEGER NOT NULL REFERENCES medicos(id_medico),
    id_paciente INTEGER NOT NULL REFERENCES pacientes(id_paciente)
);

CREATE TABLE IF NOT EXISTS trabalhos (
    id_trabalho SERIAL PRIMARY KEY,
    descricao TEXT,
    material VARCHAR(100),
    estado VARCHAR(50) DEFAULT 'Em Curso',
    percentagem_conclusao INTEGER DEFAULT 0 CHECK (percentagem_conclusao BETWEEN 0 AND 100),
    data_inicio DATE,
    data_conclusao DATE,
    notas_adicionais TEXT,
    id_encomenda INTEGER NOT NULL REFERENCES encomendas(id_encomenda) ON DELETE CASCADE,
    id_tipo_trabalho INTEGER NOT NULL REFERENCES tipos_trabalho(id_tipo_trabalho),
    id_cor INTEGER REFERENCES cores(id_cor)
);

-- Associação direta de grupos de dentes ao trabalho (necessária para sp_associar_dentes / fn_dentes_do_trabalho)
ALTER TABLE grupos_dentes
    ADD COLUMN IF NOT EXISTS id_trabalho INTEGER REFERENCES trabalhos(id_trabalho) ON DELETE CASCADE;

-- 4. Tabelas Associativas e de Suporte (Nível 2)
CREATE TABLE IF NOT EXISTS grupos_dentes_dentes (
    id_grupo_dente SERIAL PRIMARY KEY,
    id_grupo INTEGER NOT NULL REFERENCES grupos_dentes(id_grupo) ON DELETE CASCADE,
    id_dente INTEGER NOT NULL REFERENCES dentes(id_dente) ON DELETE CASCADE,
    UNIQUE (id_grupo, id_dente)
);

CREATE TABLE IF NOT EXISTS trabalhos_materiais (
    id_trabalho_material SERIAL PRIMARY KEY,
    quantidade NUMERIC(10,2) NOT NULL,
    observacoes TEXT,
    id_trabalho INTEGER NOT NULL REFERENCES trabalhos(id_trabalho) ON DELETE CASCADE,
    id_material INTEGER NOT NULL REFERENCES materiais(id_material) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS etapas_encomendas (
    id_etapa SERIAL PRIMARY KEY,
    designacao VARCHAR(100) NOT NULL,
    ordem INTEGER NOT NULL,
    estado VARCHAR(50) DEFAULT 'Pendente',
    data_inicio TIMESTAMP,
    data_fim TIMESTAMP,
    id_encomenda INTEGER NOT NULL REFERENCES encomendas(id_encomenda) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS etapas_trabalho (
    id_etapa SERIAL PRIMARY KEY,
    designacao VARCHAR(100) NOT NULL,
    ordem INTEGER NOT NULL,
    estado VARCHAR(50) DEFAULT 'Pendente',
    data_inicio TIMESTAMP,
    data_fim TIMESTAMP,
    id_trabalho INTEGER NOT NULL REFERENCES trabalhos(id_trabalho) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS ficheiros (
    id_ficheiro SERIAL PRIMARY KEY,
    nome VARCHAR(150) NOT NULL,
    formato VARCHAR(20),
    caminho TEXT NOT NULL,
    id_trabalho INTEGER NOT NULL REFERENCES trabalhos(id_trabalho) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS fotografias (
    id_fotografia SERIAL PRIMARY KEY,
    caminho TEXT NOT NULL,
    data_upload TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    id_trabalho INTEGER NOT NULL REFERENCES trabalhos(id_trabalho) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS historico_alteracoes (
    id_alteracao SERIAL PRIMARY KEY,
    data_alteracao TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    tipo_alteracao VARCHAR(50) NOT NULL,
    descricao TEXT,
    utilizador_responsavel VARCHAR(100),
    id_encomenda INTEGER NOT NULL REFERENCES encomendas(id_encomenda) ON DELETE CASCADE
);

-- 5. Índices de Desempenho
CREATE INDEX IF NOT EXISTS idx_medicos_clinica ON medicos(id_clinica);
CREATE INDEX IF NOT EXISTS idx_encomendas_medico ON encomendas(id_medico);
CREATE INDEX IF NOT EXISTS idx_encomendas_paciente ON encomendas(id_paciente);
CREATE INDEX IF NOT EXISTS idx_encomendas_estado ON encomendas(estado);
CREATE INDEX IF NOT EXISTS idx_trabalhos_encomenda ON trabalhos(id_encomenda);
CREATE INDEX IF NOT EXISTS idx_trabalhos_tipo ON trabalhos(id_tipo_trabalho);
CREATE INDEX IF NOT EXISTS idx_trabalhos_estado ON trabalhos(estado);
CREATE INDEX IF NOT EXISTS idx_grupos_dentes_trabalho ON grupos_dentes(id_trabalho);
CREATE INDEX IF NOT EXISTS idx_trabalhos_materiais_trabalho ON trabalhos_materiais(id_trabalho);
CREATE INDEX IF NOT EXISTS idx_etapas_encomendas_encomenda ON etapas_encomendas(id_encomenda);
CREATE INDEX IF NOT EXISTS idx_etapas_trabalho_trabalho ON etapas_trabalho(id_trabalho);
CREATE INDEX IF NOT EXISTS idx_ficheiros_trabalho ON ficheiros(id_trabalho);
CREATE INDEX IF NOT EXISTS idx_fotografias_trabalho ON fotografias(id_trabalho);
CREATE INDEX IF NOT EXISTS idx_historico_alteracoes_encomenda ON historico_alteracoes(id_encomenda);
