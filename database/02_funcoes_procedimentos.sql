-- =============================================================================
-- LabCD · Funções e procedimentos armazenados (PL/pgSQL)
-- Ordem de execução: 2 de 7
-- =============================================================================
--
-- O QUE É ESTE FICHEIRO
--   Guarda na base de dados a lógica de negócio mais importante, para que
--   funcione igual venha o pedido do Django, da app Flutter ou do psql.
--
-- PARA A DEFESA (o que convém saber dizer)
--   * Função (fn_*) devolve um valor e pode ser usada dentro de um SELECT.
--     Procedimento (sp_*) executa ações (INSERT/UPDATE) e é chamado com CALL.
--   * sp_criar_encomenda_completa e sp_adicionar_trabalho criam sempre as mesmas
--     etapas padrão: Digitalização → Desenho CAD → Fresagem → Acabamento.
--     Isto espelha o fluxo CAD/CAM real do laboratório.
--   * sp_avancar_etapa_trabalho é o coração do acompanhamento: conclui a
--     próxima etapa pendente, recalcula a percentagem (etapas concluídas ÷
--     total) e, quando todos os trabalhos acabam, fecha a encomenda.
--   * Todos os procedimentos que recebem um id fazem RAISE EXCEPTION se o
--     registo não existir, em vez de falharem em silêncio.
--   * sp_associar_dentes impede o mesmo dente em dois grupos do mesmo trabalho.
-- =============================================================================

-- Função 1: Calcular automaticamente a idade do paciente com base na data de nascimento
CREATE OR REPLACE FUNCTION fn_calcular_idade(p_data_nasc DATE)
RETURNS INTEGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF p_data_nasc IS NULL THEN
        RETURN NULL;
    END IF;
    RETURN EXTRACT(YEAR FROM AGE(CURRENT_DATE, p_data_nasc))::INTEGER;
END;
$$;

-- Função 2: Contar o número total de trabalhos associados a uma encomenda
CREATE OR REPLACE FUNCTION fn_total_trabalhos_encomenda(p_id_encomenda INTEGER)
RETURNS INTEGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_total INTEGER;
BEGIN
    SELECT COUNT(*) INTO v_total
    FROM trabalhos
    WHERE id_encomenda = p_id_encomenda;

    RETURN v_total;
END;
$$;

-- Função 3: Listar dentes associados a um trabalho (notação FDI)
CREATE OR REPLACE FUNCTION fn_dentes_do_trabalho(p_id_trabalho INTEGER)
RETURNS TEXT
LANGUAGE plpgsql
AS $$
DECLARE
    v_lista TEXT;
BEGIN
    SELECT STRING_AGG(d.numero_fdi::TEXT, ', ' ORDER BY d.numero_fdi) INTO v_lista
    FROM grupos_dentes_dentes gdd
    JOIN grupos_dentes gd ON gdd.id_grupo = gd.id_grupo
    JOIN dentes d ON gdd.id_dente = d.id_dente
    WHERE gd.id_trabalho = p_id_trabalho;

    RETURN COALESCE(v_lista, 'Sem dentes associados');
END;
$$;

-- Procedimento 1: Criar uma nova encomenda completa com etapas iniciais e trabalho inicial
CREATE OR REPLACE PROCEDURE sp_criar_encomenda_completa(
    p_id_medico INTEGER,
    p_id_paciente INTEGER,
    p_data_prevista DATE,
    p_obs TEXT,
    p_info_clinica TEXT,
    p_id_tipo_trabalho INTEGER,
    p_id_cor INTEGER,
    p_desc_trabalho TEXT
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_enc_id INTEGER;
    v_trab_id INTEGER;
BEGIN
    INSERT INTO encomendas (data_prevista_entrega, observacoes, informacoes_clinicas, id_medico, id_paciente)
    VALUES (p_data_prevista, p_obs, p_info_clinica, p_id_medico, p_id_paciente)
    RETURNING id_encomenda INTO v_enc_id;

    INSERT INTO etapas_encomendas (designacao, ordem, estado, id_encomenda) VALUES
    ('Receção e Triagem', 1, 'Concluída', v_enc_id),
    ('Produção Laboratorial', 2, 'Em Curso', v_enc_id),
    ('Controlo de Qualidade e Expedição', 3, 'Pendente', v_enc_id);

    INSERT INTO trabalhos (descricao, data_inicio, id_encomenda, id_tipo_trabalho, id_cor)
    VALUES (p_desc_trabalho, CURRENT_DATE, v_enc_id, p_id_tipo_trabalho, p_id_cor)
    RETURNING id_trabalho INTO v_trab_id;

    INSERT INTO etapas_trabalho (designacao, ordem, estado, id_trabalho) VALUES
    ('Digitalização / Modelo', 1, 'Pendente', v_trab_id),
    ('Desenho CAD', 2, 'Pendente', v_trab_id),
    ('Fresagem / Sinterização', 3, 'Pendente', v_trab_id),
    ('Acabamento e Glaze', 4, 'Pendente', v_trab_id);
END;
$$;

-- Procedimento 2: Atualizar o progresso de um trabalho e concluir se atingir 100%
CREATE OR REPLACE PROCEDURE sp_atualizar_progresso_trabalho(
    p_id_trabalho INTEGER,
    p_percentagem INTEGER
)
LANGUAGE plpgsql
AS $$
BEGIN
    UPDATE trabalhos
    SET percentagem_conclusao = p_percentagem,
        estado = CASE WHEN p_percentagem = 100 THEN 'Concluído' ELSE 'Em Curso' END,
        data_conclusao = CASE WHEN p_percentagem = 100 THEN CURRENT_DATE ELSE NULL END
    WHERE id_trabalho = p_id_trabalho;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Trabalho % não encontrado.', p_id_trabalho;
    END IF;
END;
$$;

-- Procedimento 3: Associar array de dentes (números FDI) impedindo repetição no mesmo trabalho/grupo
CREATE OR REPLACE PROCEDURE sp_associar_dentes(
    p_id_grupo INTEGER,
    p_numeros_fdi INTEGER[]
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_fdi INTEGER;
    v_id_dente INTEGER;
    v_id_trabalho INTEGER;
BEGIN
    SELECT id_trabalho INTO v_id_trabalho
    FROM grupos_dentes
    WHERE id_grupo = p_id_grupo;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Grupo de dentes % não encontrado.', p_id_grupo;
    END IF;

    FOREACH v_fdi IN ARRAY p_numeros_fdi LOOP
        SELECT id_dente INTO v_id_dente FROM dentes WHERE numero_fdi = v_fdi;
        IF v_id_dente IS NULL THEN
            RAISE EXCEPTION 'Dente FDI % não encontrado.', v_fdi;
        END IF;

        IF v_id_trabalho IS NOT NULL THEN
            IF EXISTS (
                SELECT 1 FROM grupos_dentes_dentes gdd
                JOIN grupos_dentes gd ON gdd.id_grupo = gd.id_grupo
                WHERE gd.id_trabalho = v_id_trabalho AND gdd.id_dente = v_id_dente
            ) THEN
                RAISE EXCEPTION 'O dente % já está associado a outro grupo neste trabalho.', v_fdi;
            END IF;
        ELSE
            IF EXISTS (
                SELECT 1 FROM grupos_dentes_dentes gdd
                WHERE gdd.id_grupo = p_id_grupo AND gdd.id_dente = v_id_dente
            ) THEN
                RAISE EXCEPTION 'O dente % já está associado a este grupo.', v_fdi;
            END IF;
        END IF;

        INSERT INTO grupos_dentes_dentes (id_grupo, id_dente) VALUES (p_id_grupo, v_id_dente);
    END LOOP;
END;
$$;

-- Procedimento 4: Avançar próxima etapa pendente e recalcular % e estado do trabalho/encomenda
CREATE OR REPLACE PROCEDURE sp_avancar_etapa_trabalho(p_id_trabalho INTEGER)
LANGUAGE plpgsql
AS $$
DECLARE
    v_id_etapa INTEGER;
    v_total INTEGER;
    v_concluidas INTEGER;
    v_perc INTEGER;
    v_id_enc INTEGER;
BEGIN
    SELECT id_etapa INTO v_id_etapa FROM etapas_trabalho
    WHERE id_trabalho = p_id_trabalho AND estado <> 'Concluída'
    ORDER BY ordem ASC LIMIT 1;

    IF v_id_etapa IS NOT NULL THEN
        UPDATE etapas_trabalho
        SET estado = 'Concluída', data_inicio = COALESCE(data_inicio, NOW()), data_fim = NOW()
        WHERE id_etapa = v_id_etapa;
    END IF;

    SELECT COUNT(*), COUNT(*) FILTER (WHERE estado = 'Concluída')
    INTO v_total, v_concluidas
    FROM etapas_trabalho WHERE id_trabalho = p_id_trabalho;

    v_perc := CASE WHEN v_total > 0 THEN ROUND((v_concluidas::NUMERIC / v_total) * 100) ELSE 0 END;

    UPDATE trabalhos
    SET percentagem_conclusao = v_perc,
        estado = CASE WHEN v_perc = 100 THEN 'Concluído' ELSE 'Em Curso' END,
        data_conclusao = CASE WHEN v_perc = 100 THEN CURRENT_DATE ELSE NULL END
    WHERE id_trabalho = p_id_trabalho
    RETURNING id_encomenda INTO v_id_enc;

    IF v_id_enc IS NULL THEN
        RAISE EXCEPTION 'Trabalho % não encontrado.', p_id_trabalho;
    END IF;

    -- Se todos os trabalhos da encomenda estiverem concluídos, concluir a encomenda
    IF NOT EXISTS (SELECT 1 FROM trabalhos WHERE id_encomenda = v_id_enc AND estado <> 'Concluído') THEN
        UPDATE encomendas SET estado = 'Concluída', data_entrega = CURRENT_DATE WHERE id_encomenda = v_id_enc;
    END IF;
END;
$$;

-- Procedimento 5: Cancelar encomenda e respetivos trabalhos
CREATE OR REPLACE PROCEDURE sp_cancelar_encomenda(p_id_encomenda INTEGER, p_motivo TEXT)
LANGUAGE plpgsql
AS $$
BEGIN
    UPDATE encomendas
    SET estado = 'Cancelada',
        observacoes = COALESCE(observacoes || ' | ', '') || 'Cancelada: ' || p_motivo
    WHERE id_encomenda = p_id_encomenda;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Encomenda % não encontrada.', p_id_encomenda;
    END IF;

    UPDATE trabalhos SET estado = 'Cancelado' WHERE id_encomenda = p_id_encomenda;
END;
$$;

-- Procedimento 6: Adicionar um novo trabalho a uma encomenda existente com as 4 etapas iniciais
CREATE OR REPLACE PROCEDURE sp_adicionar_trabalho(
    p_id_encomenda INTEGER,
    p_id_tipo_trabalho INTEGER,
    p_id_cor INTEGER,
    p_material VARCHAR(100),
    p_descricao TEXT,
    INOUT p_id_trabalho INTEGER DEFAULT NULL
)
LANGUAGE plpgsql
AS $$
BEGIN
    INSERT INTO trabalhos (descricao, material, data_inicio, id_encomenda, id_tipo_trabalho, id_cor)
    VALUES (p_descricao, NULLIF(p_material, ''), CURRENT_DATE, p_id_encomenda, p_id_tipo_trabalho, p_id_cor)
    RETURNING id_trabalho INTO p_id_trabalho;

    INSERT INTO etapas_trabalho (designacao, ordem, estado, id_trabalho) VALUES
    ('Digitalização / Modelo', 1, 'Pendente', p_id_trabalho),
    ('Desenho CAD', 2, 'Pendente', p_id_trabalho),
    ('Fresagem / Sinterização', 3, 'Pendente', p_id_trabalho),
    ('Acabamento e Glaze', 4, 'Pendente', p_id_trabalho);
END;
$$;
