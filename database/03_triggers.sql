-- =============================================================================
-- LabCD · Triggers (gatilhos automáticos)
-- Ordem de execução: 3 de 7 (depois de 02_funcoes_procedimentos.sql)
-- =============================================================================
--
-- O QUE É ESTE FICHEIRO
--   Regras que a base de dados aplica sozinha, sem ninguém as chamar.
--
-- PARA A DEFESA (o que convém saber dizer)
--   * BEFORE altera ou rejeita a linha antes de gravar; AFTER reage depois de
--     gravar. Por isso a idade e as datas são tratadas em BEFORE e a auditoria
--     em AFTER.
--   * 1) A idade do paciente é sempre calculada a partir da data de nascimento,
--     nunca escrita à mão, para não ficar desatualizada.
--   * 2) A auditoria regista na tabela historico_alteracoes quem criou ou mudou
--     o estado de cada encomenda (usa CURRENT_USER). Dá rastreabilidade.
--   * 3) A entrega prevista não pode ser anterior à data da encomenda.
--   * 4) Encomendas concluídas não podem ser apagadas, para manter o histórico.
--   * DROP TRIGGER IF EXISTS antes de cada CREATE torna o script repetível.
-- =============================================================================

-- Trigger 1: Preencher/atualizar automaticamente a idade do paciente ao inserir ou alterar data_nascimento
CREATE OR REPLACE FUNCTION trg_atualizar_idade_paciente()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.idade := fn_calcular_idade(NEW.data_nascimento);
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_paciente_idade ON pacientes;
CREATE TRIGGER trg_paciente_idade
BEFORE INSERT OR UPDATE OF data_nascimento ON pacientes
FOR EACH ROW
EXECUTE FUNCTION trg_atualizar_idade_paciente();


-- Trigger 2: Auditoria automática na tabela historico_alteracoes quando uma encomenda é criada ou muda de estado
CREATE OR REPLACE FUNCTION trg_auditoria_encomenda()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF (TG_OP = 'INSERT') THEN
        INSERT INTO historico_alteracoes (tipo_alteracao, descricao, utilizador_responsavel, id_encomenda)
        VALUES ('CRIAÇÃO', 'Encomenda criada com estado: ' || NEW.estado, CURRENT_USER, NEW.id_encomenda);
        RETURN NEW;

    ELSIF (TG_OP = 'UPDATE') THEN
        IF OLD.estado IS DISTINCT FROM NEW.estado THEN
            INSERT INTO historico_alteracoes (tipo_alteracao, descricao, utilizador_responsavel, id_encomenda)
            VALUES (
                'ALTERAÇÃO DE ESTADO',
                'Estado alterado de "' || COALESCE(OLD.estado, 'N/A') || '" para "' || COALESCE(NEW.estado, 'N/A') || '"',
                CURRENT_USER,
                NEW.id_encomenda
            );
        END IF;
        RETURN NEW;
    END IF;
    RETURN NULL;
END;
$$;

DROP TRIGGER IF EXISTS trg_encomenda_historico ON encomendas;
CREATE TRIGGER trg_encomenda_historico
AFTER INSERT OR UPDATE ON encomendas
FOR EACH ROW
EXECUTE FUNCTION trg_auditoria_encomenda();


-- Trigger 3: Impedir data_prevista_entrega anterior à data_encomenda
CREATE OR REPLACE FUNCTION trg_validar_datas_encomenda()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_data_base DATE;
BEGIN
    v_data_base := COALESCE(NEW.data_encomenda, CURRENT_TIMESTAMP)::DATE;
    IF NEW.data_prevista_entrega IS NOT NULL AND NEW.data_prevista_entrega < v_data_base THEN
        RAISE EXCEPTION 'A data prevista de entrega (%) não pode ser anterior à data da encomenda (%).',
            NEW.data_prevista_entrega, v_data_base;
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_encomenda_datas ON encomendas;
CREATE TRIGGER trg_encomenda_datas
BEFORE INSERT OR UPDATE OF data_prevista_entrega, data_encomenda ON encomendas
FOR EACH ROW
EXECUTE FUNCTION trg_validar_datas_encomenda();


-- Trigger 4: Impedir apagar encomendas concluídas
CREATE OR REPLACE FUNCTION trg_impedir_apagar_concluida()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF OLD.estado = 'Concluída' THEN
        RAISE EXCEPTION 'Não é permitido eliminar a encomenda % porque já se encontra Concluída.', OLD.id_encomenda;
    END IF;
    RETURN OLD;
END;
$$;

DROP TRIGGER IF EXISTS trg_encomenda_no_delete ON encomendas;
CREATE TRIGGER trg_encomenda_no_delete
BEFORE DELETE ON encomendas
FOR EACH ROW
EXECUTE FUNCTION trg_impedir_apagar_concluida();
