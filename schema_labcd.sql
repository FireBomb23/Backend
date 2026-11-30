-- =============================================================================
-- PROJETO PRÁTICO ABD (2026/2027) - FICHA 8
-- SGBD: PostgreSQL (PL/pgSQL)
-- Caso de Estudo: Laboratório Catarina Domingos (LabCD)
-- Ficheiro: schema_labcd.sql
-- Conteúdo: DDL de Tabelas, Procedimentos, Funções, Vistas e Triggers
-- =============================================================================

-- Limpeza prévia (ordem reversa de dependências)
DROP VIEW IF EXISTS vista_trabalhos_detalhada CASCADE;
DROP VIEW IF EXISTS vista_resumo_clinicas CASCADE;
DROP VIEW IF EXISTS listarclientes CASCADE;

DROP TRIGGER IF EXISTS trg_proteger_remocao_clinica ON api_clinic CASCADE;
DROP TRIGGER IF EXISTS trg_proteger_remocao_medico ON api_doctor CASCADE;
DROP TRIGGER IF EXISTS trg_auditoria_work ON api_work CASCADE;
DROP TRIGGER IF EXISTS trg_validar_datas_workrequest ON api_workrequest CASCADE;

DROP FUNCTION IF EXISTS fn_proteger_remocao_clinica() CASCADE;
DROP FUNCTION IF EXISTS fn_proteger_remocao_medico() CASCADE;
DROP FUNCTION IF EXISTS fn_auditoria_work() CASCADE;
DROP FUNCTION IF EXISTS fn_validar_datas_workrequest() CASCADE;
DROP FUNCTION IF EXISTS total_trabalhos_clinica(varchar) CASCADE;
DROP FUNCTION IF EXISTS verificar_stock_material(varchar, int) CASCADE;

DROP PROCEDURE IF EXISTS inserir_cliente(varchar, varchar, varchar, varchar, varchar) CASCADE;
DROP PROCEDURE IF EXISTS apagar_cliente(varchar) CASCADE;
DROP PROCEDURE IF EXISTS registar_work_request(varchar, varchar, varchar, varchar, timestamp) CASCADE;

DROP TABLE IF EXISTS audit_log CASCADE;
DROP TABLE IF EXISTS api_stlfile CASCADE;
DROP TABLE IF EXISTS api_message CASCADE;
DROP TABLE IF EXISTS api_note CASCADE;
DROP TABLE IF EXISTS api_notification CASCADE;
DROP TABLE IF EXISTS api_request CASCADE;
DROP TABLE IF EXISTS api_work CASCADE;
DROP TABLE IF EXISTS api_workrequest CASCADE;
DROP TABLE IF EXISTS api_worktype CASCADE;
DROP TABLE IF EXISTS api_stage CASCADE;
DROP TABLE IF EXISTS api_material CASCADE;
DROP TABLE IF EXISTS api_group CASCADE;
DROP TABLE IF EXISTS api_doctor CASCADE;
DROP TABLE IF EXISTS api_clinic CASCADE;
DROP TABLE IF EXISTS api_employee CASCADE;

-- =============================================================================
-- 1. TABELAS (DDL)
-- =============================================================================

CREATE TABLE api_clinic (
    id VARCHAR(64) PRIMARY KEY,
    name VARCHAR(160) NOT NULL,
    email VARCHAR(254) NOT NULL,
    address VARCHAR(240) NOT NULL,
    nif VARCHAR(32) NOT NULL UNIQUE,
    billing VARCHAR(80) NOT NULL,
    active BOOLEAN DEFAULT TRUE NOT NULL,
    validated BOOLEAN DEFAULT FALSE NOT NULL,
    notifications_enabled BOOLEAN DEFAULT TRUE NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL
);

CREATE TABLE api_doctor (
    id VARCHAR(64) PRIMARY KEY,
    name VARCHAR(160) NOT NULL,
    order_number VARCHAR(40) NOT NULL UNIQUE,
    active BOOLEAN DEFAULT TRUE NOT NULL,
    pin VARCHAR(128) NOT NULL,
    specialty VARCHAR(160) DEFAULT '' NOT NULL,
    email VARCHAR(254) NOT NULL,
    phone VARCHAR(40) DEFAULT '' NOT NULL,
    clinic_id VARCHAR(64) NOT NULL REFERENCES api_clinic(id) ON DELETE CASCADE
);

CREATE TABLE api_employee (
    id VARCHAR(64) PRIMARY KEY,
    name VARCHAR(160) NOT NULL,
    email VARCHAR(254) NOT NULL,
    role VARCHAR(40) NOT NULL,
    permissions JSONB DEFAULT '[]'::jsonb NOT NULL,
    notifications_enabled BOOLEAN DEFAULT TRUE NOT NULL
);

CREATE TABLE api_group (
    id VARCHAR(64) PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    "order" INTEGER DEFAULT 0 NOT NULL CHECK ("order" >= 0),
    active BOOLEAN DEFAULT TRUE NOT NULL
);

CREATE TABLE api_worktype (
    id VARCHAR(64) PRIMARY KEY,
    name VARCHAR(160) NOT NULL,
    description TEXT DEFAULT '' NOT NULL,
    stage_ids JSONB DEFAULT '[]'::jsonb NOT NULL,
    active BOOLEAN DEFAULT TRUE NOT NULL,
    group_id VARCHAR(64) NOT NULL REFERENCES api_group(id) ON DELETE RESTRICT
);

CREATE TABLE api_stage (
    id VARCHAR(64) PRIMARY KEY,
    name VARCHAR(160) NOT NULL,
    color VARCHAR(16) NOT NULL,
    "order" INTEGER DEFAULT 0 NOT NULL CHECK ("order" >= 0),
    active BOOLEAN DEFAULT TRUE NOT NULL
);

CREATE TABLE api_material (
    id VARCHAR(64) PRIMARY KEY,
    name VARCHAR(160) NOT NULL,
    unit VARCHAR(40) NOT NULL,
    stock INTEGER DEFAULT 0 NOT NULL CHECK (stock >= 0),
    minimum_stock INTEGER DEFAULT 0 NOT NULL CHECK (minimum_stock >= 0),
    batch VARCHAR(80) NOT NULL
);

CREATE TABLE api_workrequest (
    id VARCHAR(64) PRIMARY KEY,
    reference VARCHAR(80) NOT NULL UNIQUE,
    patient VARCHAR(160) NOT NULL,
    status VARCHAR(40) DEFAULT 'em_avaliacao' NOT NULL,
    deadline TIMESTAMP WITH TIME ZONE NOT NULL,
    next_appointment TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
    accepted_at TIMESTAMP WITH TIME ZONE,
    accepted_by VARCHAR(64),
    clinic_id VARCHAR(64) NOT NULL REFERENCES api_clinic(id) ON DELETE RESTRICT,
    doctor_id VARCHAR(64) NOT NULL REFERENCES api_doctor(id) ON DELETE RESTRICT
);

CREATE TABLE api_work (
    id VARCHAR(64) PRIMARY KEY,
    reference VARCHAR(80) NOT NULL,
    status VARCHAR(40) DEFAULT 'por_iniciar' NOT NULL,
    current_stage_id VARCHAR(64) NOT NULL,
    stage_records JSONB DEFAULT '[]'::jsonb NOT NULL,
    teeth JSONB DEFAULT '[]'::jsonb NOT NULL,
    clinic_material BOOLEAN DEFAULT FALSE NOT NULL,
    material_ids JSONB DEFAULT '[]'::jsonb NOT NULL,
    material VARCHAR(160) DEFAULT '' NOT NULL,
    assigned_to VARCHAR(64),
    waiting_reason TEXT,
    status_before_waiting VARCHAR(40),
    waits JSONB DEFAULT '[]'::jsonb NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
    completed_at TIMESTAMP WITH TIME ZONE,
    work_request_id VARCHAR(64) NOT NULL REFERENCES api_workrequest(id) ON DELETE CASCADE,
    work_type_id VARCHAR(64) NOT NULL REFERENCES api_worktype(id) ON DELETE RESTRICT
);

CREATE TABLE api_request (
    id VARCHAR(64) PRIMARY KEY,
    type VARCHAR(40) NOT NULL,
    status VARCHAR(40) DEFAULT 'pendente' NOT NULL,
    reason TEXT NOT NULL,
    consent_at TIMESTAMP WITH TIME ZONE NOT NULL,
    consent_version VARCHAR(40) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
    decided_by VARCHAR(64),
    doctor_id VARCHAR(64) NOT NULL REFERENCES api_doctor(id) ON DELETE RESTRICT,
    work_id VARCHAR(64) NOT NULL REFERENCES api_work(id) ON DELETE CASCADE
);

CREATE TABLE api_notification (
    id VARCHAR(64) PRIMARY KEY,
    recipient_id VARCHAR(64) NOT NULL,
    title VARCHAR(160) NOT NULL,
    message TEXT NOT NULL,
    read BOOLEAN DEFAULT FALSE NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
    work_id VARCHAR(64) REFERENCES api_work(id) ON DELETE SET NULL,
    work_request_id VARCHAR(64) REFERENCES api_workrequest(id) ON DELETE SET NULL
);

CREATE TABLE api_note (
    id VARCHAR(64) PRIMARY KEY,
    author_id VARCHAR(64) NOT NULL,
    content TEXT NOT NULL,
    visible_to_clinic BOOLEAN DEFAULT TRUE NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
    work_id VARCHAR(64) NOT NULL REFERENCES api_work(id) ON DELETE CASCADE
);

CREATE TABLE api_message (
    id VARCHAR(64) PRIMARY KEY,
    author_id VARCHAR(64) NOT NULL,
    author_name VARCHAR(160) NOT NULL,
    text TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
    work_id VARCHAR(64) REFERENCES api_work(id) ON DELETE SET NULL
);

CREATE TABLE api_stlfile (
    id VARCHAR(64) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    file VARCHAR(255) NOT NULL,
    size_kb INTEGER DEFAULT 0 NOT NULL CHECK (size_kb >= 0),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
    work_id VARCHAR(64) NOT NULL REFERENCES api_work(id) ON DELETE CASCADE
);

CREATE TABLE audit_log (
    id SERIAL PRIMARY KEY,
    tabela VARCHAR(64) NOT NULL,
    operacao VARCHAR(10) NOT NULL,
    registo_id VARCHAR(64) NOT NULL,
    dados_antigos JSONB,
    dados_novos JSONB,
    utilizador VARCHAR(64) DEFAULT CURRENT_USER,
    data_hora TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL
);

-- =============================================================================
-- 2. PROCEDIMENTOS ARMAZENADOS (PL/pgSQL)
-- =============================================================================

-- Procedimento para inserir nova clínica/cliente
CREATE OR REPLACE PROCEDURE inserir_cliente(
    p_id VARCHAR(64),
    p_nome VARCHAR(160),
    p_nif VARCHAR(32),
    p_email VARCHAR(254),
    p_endereco VARCHAR(240)
)
LANGUAGE plpgsql
AS $$
BEGIN
    IF LENGTH(p_nif) < 9 THEN
        RAISE EXCEPTION 'NIF inválido: deve conter no mínimo 9 caracteres.';
    END IF;

    INSERT INTO api_clinic (id, name, nif, email, address, billing, active, validated, notifications_enabled)
    VALUES (p_id, p_nome, p_nif, p_email, p_endereco, 'mensal', TRUE, TRUE, TRUE);
END;
$$;

-- Procedimento para apagar cliente com validação
CREATE OR REPLACE PROCEDURE apagar_cliente(p_id VARCHAR(64))
LANGUAGE plpgsql
AS $$
DECLARE
    v_total_pedidos INT;
BEGIN
    SELECT COUNT(*) INTO v_total_pedidos FROM api_workrequest WHERE clinic_id = p_id;
    IF v_total_pedidos > 0 THEN
        RAISE EXCEPTION 'Impossível apagar clínica %: existem % pedidos associados.', p_id, v_total_pedidos;
    END IF;

    DELETE FROM api_clinic WHERE id = p_id;
END;
$$;

-- Procedimento para registar WorkRequest atómico
CREATE OR REPLACE PROCEDURE registar_work_request(
    p_id VARCHAR(64),
    p_ref VARCHAR(80),
    p_clinic_id VARCHAR(64),
    p_doctor_id VARCHAR(64),
    p_patient VARCHAR(160),
    p_deadline TIMESTAMP WITH TIME ZONE
)
LANGUAGE plpgsql
AS $$
BEGIN
    IF p_deadline <= CURRENT_TIMESTAMP THEN
        RAISE EXCEPTION 'O prazo de entrega (deadline) tem de ser superior à data atual.';
    END IF;

    INSERT INTO api_workrequest (id, reference, clinic_id, doctor_id, patient, status, deadline)
    VALUES (p_id, p_ref, p_clinic_id, p_doctor_id, p_patient, 'em_avaliacao', p_deadline);
END;
$$;

-- =============================================================================
-- 3. FUNÇÕES (PL/pgSQL)
-- =============================================================================

-- Função escalar: calcula total de trabalhos associados a uma clínica
CREATE OR REPLACE FUNCTION total_trabalhos_clinica(p_clinic_id VARCHAR(64))
RETURNS INTEGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_total INTEGER;
BEGIN
    SELECT COUNT(w.id) INTO v_total
    FROM api_work w
    INNER JOIN api_workrequest wr ON w.work_request_id = wr.id
    WHERE wr.clinic_id = p_clinic_id;

    RETURN COALESCE(v_total, 0);
END;
$$;

-- Função escalar: valida se há stock suficiente de material
CREATE OR REPLACE FUNCTION verificar_stock_material(p_material_id VARCHAR(64), p_qtd INT)
RETURNS BOOLEAN
LANGUAGE plpgsql
AS $$
DECLARE
    v_stock INT;
BEGIN
    SELECT stock INTO v_stock FROM api_material WHERE id = p_material_id;
    IF NOT FOUND THEN
        RETURN FALSE;
    END IF;
    RETURN v_stock >= p_qtd;
END;
$$;

-- =============================================================================
-- 4. VISTAS (VIEWS)
-- =============================================================================

-- Vista compatível com a interface de listagem da UC (listarclientes)
CREATE OR REPLACE VIEW listarclientes AS
SELECT 
    id,
    name AS nome,
    nif,
    email,
    address AS morada,
    billing AS faturacao,
    active AS ativo
FROM api_clinic;

-- Vista detalhada de trabalhos com rastreabilidade completa
CREATE OR REPLACE VIEW vista_trabalhos_detalhada AS
SELECT 
    w.id AS work_id,
    w.reference AS work_ref,
    w.status AS work_status,
    wr.reference AS pedido_ref,
    wr.patient AS paciente,
    c.name AS clinica_nome,
    d.name AS medico_nome,
    wt.name AS tipo_trabalho,
    w.created_at AS data_criacao,
    wr.deadline AS prazo_entrega
FROM api_work w
JOIN api_workrequest wr ON w.work_request_id = wr.id
JOIN api_clinic c ON wr.clinic_id = c.id
JOIN api_doctor d ON wr.doctor_id = d.id
JOIN api_worktype wt ON w.work_type_id = wt.id;

-- Vista agregada analítica de clientes e volume
CREATE OR REPLACE VIEW vista_resumo_clinicas AS
SELECT 
    c.id AS clinica_id,
    c.name AS clinica_nome,
    c.nif,
    COUNT(DISTINCT d.id) AS total_medicos,
    COUNT(DISTINCT wr.id) AS total_pedidos,
    COUNT(w.id) AS total_trabalhos_pecas
FROM api_clinic c
LEFT JOIN api_doctor d ON c.id = d.clinic_id
LEFT JOIN api_workrequest wr ON c.id = wr.clinic_id
LEFT JOIN api_work w ON wr.id = w.work_request_id
GROUP BY c.id, c.name, c.nif;

-- =============================================================================
-- 5. TRIGGERS E FUNÇÕES DE GATILHO (PL/pgSQL)
-- =============================================================================

-- Trigger 1: Proteção contra eliminação de Clínica com histórico clínico
CREATE OR REPLACE FUNCTION fn_proteger_remocao_clinica()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_count INT;
BEGIN
    SELECT COUNT(*) INTO v_count FROM api_workrequest WHERE clinic_id = OLD.id;
    IF v_count > 0 THEN
        RAISE EXCEPTION 'Remoção rejeitada: Clínica % possui % requisição(ões) de trabalho em histórico.', OLD.name, v_count;
    END IF;
    RETURN OLD;
END;
$$;

CREATE TRIGGER trg_proteger_remocao_clinica
BEFORE DELETE ON api_clinic
FOR EACH ROW
EXECUTE FUNCTION fn_proteger_remocao_clinica();

-- Trigger 2: Proteção contra eliminação de Médico com prescrições
CREATE OR REPLACE FUNCTION fn_proteger_remocao_medico()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_count INT;
BEGIN
    SELECT COUNT(*) INTO v_count FROM api_workrequest WHERE doctor_id = OLD.id;
    IF v_count > 0 THEN
        RAISE EXCEPTION 'Remoção rejeitada: Médico % possui % prescrição(ões) associadas.', OLD.name, v_count;
    END IF;
    RETURN OLD;
END;
$$;

CREATE TRIGGER trg_proteger_remocao_medico
BEFORE DELETE ON api_doctor
FOR EACH ROW
EXECUTE FUNCTION fn_proteger_remocao_medico();

-- Trigger 3: Validação de consistência temporal em pedidos
CREATE OR REPLACE FUNCTION fn_validar_datas_workrequest()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.deadline < NEW.created_at THEN
        RAISE EXCEPTION 'Data de entrega (%) não pode ser anterior à data de criação (%).', NEW.deadline, NEW.created_at;
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_validar_datas_workrequest
BEFORE INSERT OR UPDATE ON api_workrequest
FOR EACH ROW
EXECUTE FUNCTION fn_validar_datas_workrequest();

-- Trigger 4: Auditoria de alterações de estado de trabalhos
CREATE OR REPLACE FUNCTION fn_auditoria_work()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF (TG_OP = 'UPDATE') THEN
        IF OLD.status IS DISTINCT FROM NEW.status OR OLD.current_stage_id IS DISTINCT FROM NEW.current_stage_id THEN
            INSERT INTO audit_log (tabela, operacao, registo_id, dados_antigos, dados_novos)
            VALUES (
                'api_work',
                TG_OP,
                NEW.id,
                jsonb_build_object('status', OLD.status, 'stage', OLD.current_stage_id),
                jsonb_build_object('status', NEW.status, 'stage', NEW.current_stage_id)
            );
        END IF;
        NEW.updated_at = CURRENT_TIMESTAMP;
        RETURN NEW;
    ELSIF (TG_OP = 'DELETE') THEN
        INSERT INTO audit_log (tabela, operacao, registo_id, dados_antigos, dados_novos)
        VALUES (
            'api_work',
            TG_OP,
            OLD.id,
            jsonb_build_object('reference', OLD.reference, 'status', OLD.status),
            NULL
        );
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_auditoria_work
AFTER UPDATE OR DELETE ON api_work
FOR EACH ROW
EXECUTE FUNCTION fn_auditoria_work();
