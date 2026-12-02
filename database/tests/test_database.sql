-- =============================================================================
-- LabCD - Suite de Testes Funcionais em PostgreSQL (T1 a T15)
-- Executada dentro de uma transação (BEGIN ... ROLLBACK) para validar triggers,
-- funções, procedimentos e vistas sem deixar dados de teste na base de dados.
-- =============================================================================

BEGIN;

CREATE TEMP TABLE _test_ctx (
    k TEXT PRIMARY KEY,
    v_int INTEGER
) ON COMMIT DROP;

-- =============================================================================
-- T1: Cálculo de idade automático via trigger (INSERT e UPDATE) e fn_calcular_idade
-- =============================================================================
DO $$
DECLARE
    v_clinica_id INTEGER;
    v_medico_id INTEGER;
    v_paciente_id INTEGER;
    v_idade_db INTEGER;
    v_idade_esperada INTEGER;
BEGIN
    INSERT INTO clinicas (nome, nif, morada, telefone, email)
    VALUES ('Clínica Teste T1', '999999901', 'Rua Teste 1', '232000001', 't1@clinica.pt')
    RETURNING id_clinica INTO v_clinica_id;

    INSERT INTO medicos (nome, especialidade, contato, id_clinica)
    VALUES ('Dr. Teste T1', 'Prótese Fixa', '910000001', v_clinica_id)
    RETURNING id_medico INTO v_medico_id;

    INSERT INTO pacientes (nome, data_nascimento, genero, contato)
    VALUES ('Paciente T1', DATE '1990-05-15', 'Feminino', '920000001')
    RETURNING id_paciente, idade INTO v_paciente_id, v_idade_db;

    v_idade_esperada := fn_calcular_idade(DATE '1990-05-15');
    IF v_idade_db IS DISTINCT FROM v_idade_esperada THEN
        RAISE EXCEPTION 'T1 falhou no INSERT: esperado %, obtido %', v_idade_esperada, v_idade_db;
    END IF;

    IF fn_calcular_idade(NULL) IS NOT NULL THEN
        RAISE EXCEPTION 'T1 falhou: fn_calcular_idade(NULL) devia retornar NULL';
    END IF;

    UPDATE pacientes
    SET data_nascimento = DATE '2000-01-10'
    WHERE id_paciente = v_paciente_id
    RETURNING idade INTO v_idade_db;

    v_idade_esperada := fn_calcular_idade(DATE '2000-01-10');
    IF v_idade_db IS DISTINCT FROM v_idade_esperada THEN
        RAISE EXCEPTION 'T1 falhou no UPDATE: esperado %, obtido %', v_idade_esperada, v_idade_db;
    END IF;

    INSERT INTO _test_ctx (k, v_int) VALUES
        ('clinica_id', v_clinica_id),
        ('medico_id', v_medico_id),
        ('paciente_id', v_paciente_id);

    RAISE NOTICE 'PASS T1: Trigger de idade e fn_calcular_idade validados.';
END $$;

-- =============================================================================
-- T2: Auditoria automática em historico_alteracoes (INSERT e UPDATE de estado)
-- =============================================================================
DO $$
DECLARE
    v_medico_id INTEGER := (SELECT v_int FROM _test_ctx WHERE k = 'medico_id');
    v_paciente_id INTEGER := (SELECT v_int FROM _test_ctx WHERE k = 'paciente_id');
    v_enc_t2 INTEGER;
    v_cnt_criacao INTEGER;
    v_cnt_estado INTEGER;
BEGIN
    INSERT INTO encomendas (data_prevista_entrega, estado, observacoes, id_medico, id_paciente)
    VALUES (CURRENT_DATE + 5, 'Pendente', 'Encomenda T2', v_medico_id, v_paciente_id)
    RETURNING id_encomenda INTO v_enc_t2;

    SELECT COUNT(*) INTO v_cnt_criacao
    FROM historico_alteracoes
    WHERE id_encomenda = v_enc_t2 AND tipo_alteracao = 'CRIAÇÃO';

    IF v_cnt_criacao <> 1 THEN
        RAISE EXCEPTION 'T2 falhou: esperado 1 registo CRIAÇÃO, obtido %', v_cnt_criacao;
    END IF;

    UPDATE encomendas SET estado = 'Em Produção' WHERE id_encomenda = v_enc_t2;

    SELECT COUNT(*) INTO v_cnt_estado
    FROM historico_alteracoes
    WHERE id_encomenda = v_enc_t2 AND tipo_alteracao = 'ALTERAÇÃO DE ESTADO';

    IF v_cnt_estado <> 1 THEN
        RAISE EXCEPTION 'T2 falhou: esperado 1 registo ALTERAÇÃO DE ESTADO, obtido %', v_cnt_estado;
    END IF;

    INSERT INTO _test_ctx (k, v_int) VALUES ('enc_t2', v_enc_t2);
    RAISE NOTICE 'PASS T2: Auditoria de criação e mudança de estado validada.';
END $$;

-- =============================================================================
-- T3: sp_criar_encomenda_completa (encomenda + 3 etapas enc + trabalho + 4 etapas trab)
-- =============================================================================
DO $$
DECLARE
    v_medico_id INTEGER := (SELECT v_int FROM _test_ctx WHERE k = 'medico_id');
    v_paciente_id INTEGER := (SELECT v_int FROM _test_ctx WHERE k = 'paciente_id');
    v_tipo_id INTEGER;
    v_cor_id INTEGER;
    v_enc_id INTEGER;
    v_trab_id INTEGER;
    v_etapas_enc INTEGER;
    v_etapas_trab INTEGER;
    v_total_trabs INTEGER;
BEGIN
    SELECT id_tipo_trabalho INTO v_tipo_id FROM tipos_trabalho WHERE designacao = 'Coroa Unitária' LIMIT 1;
    SELECT id_cor INTO v_cor_id FROM cores WHERE codigo = 'A1' LIMIT 1;

    IF v_tipo_id IS NULL OR v_cor_id IS NULL THEN
        RAISE EXCEPTION 'T3 falhou: dados seed tipos_trabalho/cores em falta.';
    END IF;

    CALL sp_criar_encomenda_completa(
        v_medico_id,
        v_paciente_id,
        CURRENT_DATE + 7,
        'Obs T3',
        'Info clínica T3',
        v_tipo_id,
        v_cor_id,
        'Coroa zircónia T3'
    );

    SELECT id_encomenda INTO v_enc_id FROM encomendas ORDER BY id_encomenda DESC LIMIT 1;
    SELECT id_trabalho INTO v_trab_id FROM trabalhos WHERE id_encomenda = v_enc_id ORDER BY id_trabalho DESC LIMIT 1;

    SELECT COUNT(*) INTO v_etapas_enc FROM etapas_encomendas WHERE id_encomenda = v_enc_id;
    SELECT COUNT(*) INTO v_etapas_trab FROM etapas_trabalho WHERE id_trabalho = v_trab_id;
    v_total_trabs := fn_total_trabalhos_encomenda(v_enc_id);

    IF v_etapas_enc <> 3 THEN
        RAISE EXCEPTION 'T3 falhou: esperadas 3 etapas_encomendas, obtidas %', v_etapas_enc;
    END IF;
    IF v_etapas_trab <> 4 THEN
        RAISE EXCEPTION 'T3 falhou: esperadas 4 etapas_trabalho, obtidas %', v_etapas_trab;
    END IF;
    IF v_total_trabs <> 1 THEN
        RAISE EXCEPTION 'T3 falhou: esperado fn_total_trabalhos_encomenda = 1, obtido %', v_total_trabs;
    END IF;

    INSERT INTO _test_ctx (k, v_int) VALUES
        ('tipo_id', v_tipo_id),
        ('cor_id', v_cor_id),
        ('enc_t3', v_enc_id),
        ('trab_t3', v_trab_id);

    RAISE NOTICE 'PASS T3: sp_criar_encomenda_completa e fn_total_trabalhos_encomenda validados.';
END $$;

-- =============================================================================
-- T4: Associar dentes FDI, fn_dentes_do_trabalho e consumo de materiais
-- =============================================================================
DO $$
DECLARE
    v_trab_id INTEGER := (SELECT v_int FROM _test_ctx WHERE k = 'trab_t3');
    v_mat_id INTEGER;
    v_grupo1_id INTEGER;
    v_dentes_txt TEXT;
    v_mat_view_cnt INTEGER;
BEGIN
    IF fn_dentes_do_trabalho(v_trab_id) <> 'Sem dentes associados' THEN
        RAISE EXCEPTION 'T4 falhou: trabalho sem dentes devia retornar "Sem dentes associados"';
    END IF;

    SELECT id_material INTO v_mat_id FROM materiais WHERE designacao = 'Zircónia Translúcida' LIMIT 1;

    INSERT INTO grupos_dentes (designacao, id_trabalho, id_material)
    VALUES ('Grupo Superior T4', v_trab_id, v_mat_id)
    RETURNING id_grupo INTO v_grupo1_id;

    CALL sp_associar_dentes(v_grupo1_id, ARRAY[11, 12]);
    v_dentes_txt := fn_dentes_do_trabalho(v_trab_id);
    IF v_dentes_txt <> '11, 12' THEN
        RAISE EXCEPTION 'T4 falhou: esperado "11, 12", obtido "%"', v_dentes_txt;
    END IF;

    INSERT INTO trabalhos_materiais (quantidade, observacoes, id_trabalho, id_material)
    VALUES (12.50, 'Fresagem T4', v_trab_id, v_mat_id);

    SELECT COUNT(*) INTO v_mat_view_cnt
    FROM vw_materiais_por_trabalho
    WHERE id_trabalho = v_trab_id AND material = 'Zircónia Translúcida' AND quantidade = 12.50;

    IF v_mat_view_cnt <> 1 THEN
        RAISE EXCEPTION 'T4 falhou: registo não encontrado em vw_materiais_por_trabalho';
    END IF;

    RAISE NOTICE 'PASS T4: sp_associar_dentes, fn_dentes_do_trabalho e vw_materiais_por_trabalho validados.';
END $$;

-- =============================================================================
-- T5: Impedir dente duplicado no mesmo trabalho, FDI inexistente e grupo inválido
-- =============================================================================
DO $$
DECLARE
    v_trab_id INTEGER := (SELECT v_int FROM _test_ctx WHERE k = 'trab_t3');
    v_grupo2_id INTEGER;
    v_falhou BOOLEAN;
BEGIN
    INSERT INTO grupos_dentes (designacao, id_trabalho)
    VALUES ('Grupo Duplicado T5', v_trab_id)
    RETURNING id_grupo INTO v_grupo2_id;

    v_falhou := FALSE;
    BEGIN
        CALL sp_associar_dentes(v_grupo2_id, ARRAY[11]);
    EXCEPTION WHEN raise_exception THEN
        v_falhou := TRUE;
    END;
    IF NOT v_falhou THEN
        RAISE EXCEPTION 'T5 falhou: dente duplicado 11 não lançou exceção';
    END IF;

    v_falhou := FALSE;
    BEGIN
        CALL sp_associar_dentes(v_grupo2_id, ARRAY[99]);
    EXCEPTION WHEN raise_exception THEN
        v_falhou := TRUE;
    END;
    IF NOT v_falhou THEN
        RAISE EXCEPTION 'T5 falhou: dente FDI inexistente 99 não lançou exceção';
    END IF;

    v_falhou := FALSE;
    BEGIN
        CALL sp_associar_dentes(-999, ARRAY[21]);
    EXCEPTION WHEN raise_exception THEN
        v_falhou := TRUE;
    END;
    IF NOT v_falhou THEN
        RAISE EXCEPTION 'T5 falhou: grupo inexistente -999 não lançou exceção';
    END IF;

    RAISE NOTICE 'PASS T5: Validações negativas de sp_associar_dentes confirmadas.';
END $$;

-- =============================================================================
-- T6: Impedir data_prevista_entrega anterior à data_encomenda
-- =============================================================================
DO $$
DECLARE
    v_medico_id INTEGER := (SELECT v_int FROM _test_ctx WHERE k = 'medico_id');
    v_paciente_id INTEGER := (SELECT v_int FROM _test_ctx WHERE k = 'paciente_id');
    v_falhou BOOLEAN := FALSE;
BEGIN
    BEGIN
        INSERT INTO encomendas (data_prevista_entrega, id_medico, id_paciente)
        VALUES (CURRENT_DATE - 1, v_medico_id, v_paciente_id);
    EXCEPTION WHEN raise_exception THEN
        v_falhou := TRUE;
    END;

    IF NOT v_falhou THEN
        RAISE EXCEPTION 'T6 falhou: data_prevista_entrega no passado não foi bloqueada por trg_encomenda_datas';
    END IF;

    RAISE NOTICE 'PASS T6: trg_encomenda_datas bloqueou data_prevista_entrega inválida.';
END $$;

-- =============================================================================
-- T7 & T8: Avançar etapas (25/50/75/100) e conclusão automática da encomenda
-- =============================================================================
DO $$
DECLARE
    v_enc_id INTEGER := (SELECT v_int FROM _test_ctx WHERE k = 'enc_t3');
    v_trab_id INTEGER := (SELECT v_int FROM _test_ctx WHERE k = 'trab_t3');
    v_perc INTEGER;
    v_estado_trab VARCHAR(50);
    v_data_conc DATE;
    v_estado_enc VARCHAR(50);
    v_data_ent DATE;
    v_expected INTEGER[] := ARRAY[25, 50, 75, 100];
    v_step INTEGER;
BEGIN
    FOREACH v_step IN ARRAY v_expected LOOP
        CALL sp_avancar_etapa_trabalho(v_trab_id);

        SELECT percentagem_conclusao, estado, data_conclusao
        INTO v_perc, v_estado_trab, v_data_conc
        FROM trabalhos WHERE id_trabalho = v_trab_id;

        IF v_perc <> v_step THEN
            RAISE EXCEPTION 'T7 falhou: esperado %%%, obtido %%%', v_step, v_perc;
        END IF;

        IF v_step < 100 AND v_estado_trab <> 'Em Curso' THEN
            RAISE EXCEPTION 'T7 falhou: aos %%% devia estar Em Curso, obtido %', v_step, v_estado_trab;
        END IF;
    END LOOP;

    IF v_estado_trab <> 'Concluído' OR v_data_conc IS NULL THEN
        RAISE EXCEPTION 'T8 falhou: trabalho a 100%% devia estar Concluído com data_conclusao preenchida';
    END IF;

    SELECT estado, data_entrega INTO v_estado_enc, v_data_ent
    FROM encomendas WHERE id_encomenda = v_enc_id;

    IF v_estado_enc <> 'Concluída' OR v_data_ent IS NULL THEN
        RAISE EXCEPTION 'T8 falhou: encomenda devia estar Concluída com data_entrega (estado=%)', v_estado_enc;
    END IF;

    RAISE NOTICE 'PASS T7/T8: Avanço progressivo e fecho automático da encomenda validados.';
END $$;

-- =============================================================================
-- T9: sp_atualizar_progresso_trabalho (50% -> Em Curso; 100% -> Concluído)
-- =============================================================================
DO $$
DECLARE
    v_enc_t2 INTEGER := (SELECT v_int FROM _test_ctx WHERE k = 'enc_t2');
    v_tipo_id INTEGER := (SELECT v_int FROM _test_ctx WHERE k = 'tipo_id');
    v_cor_id INTEGER := (SELECT v_int FROM _test_ctx WHERE k = 'cor_id');
    v_trab_t9 INTEGER;
    v_estado VARCHAR(50);
    v_data_conc DATE;
    v_perc INTEGER;
BEGIN
    INSERT INTO trabalhos (descricao, data_inicio, id_encomenda, id_tipo_trabalho, id_cor)
    VALUES ('Trabalho T9', CURRENT_DATE, v_enc_t2, v_tipo_id, v_cor_id)
    RETURNING id_trabalho INTO v_trab_t9;

    CALL sp_atualizar_progresso_trabalho(v_trab_t9, 50);
    SELECT percentagem_conclusao, estado, data_conclusao
    INTO v_perc, v_estado, v_data_conc
    FROM trabalhos WHERE id_trabalho = v_trab_t9;

    IF v_perc <> 50 OR v_estado <> 'Em Curso' OR v_data_conc IS NOT NULL THEN
        RAISE EXCEPTION 'T9 falhou aos 50%% (perc=%, estado=%, data=%)', v_perc, v_estado, v_data_conc;
    END IF;

    CALL sp_atualizar_progresso_trabalho(v_trab_t9, 100);
    SELECT percentagem_conclusao, estado, data_conclusao
    INTO v_perc, v_estado, v_data_conc
    FROM trabalhos WHERE id_trabalho = v_trab_t9;

    IF v_perc <> 100 OR v_estado <> 'Concluído' OR v_data_conc <> CURRENT_DATE THEN
        RAISE EXCEPTION 'T9 falhou aos 100%% (perc=%, estado=%, data=%)', v_perc, v_estado, v_data_conc;
    END IF;

    RAISE NOTICE 'PASS T9: sp_atualizar_progresso_trabalho validado.';
END $$;

-- =============================================================================
-- T10: Impedir DELETE em encomenda Concluída e permitir em Pendente
-- =============================================================================
DO $$
DECLARE
    v_enc_concluida INTEGER := (SELECT v_int FROM _test_ctx WHERE k = 'enc_t3');
    v_medico_id INTEGER := (SELECT v_int FROM _test_ctx WHERE k = 'medico_id');
    v_paciente_id INTEGER := (SELECT v_int FROM _test_ctx WHERE k = 'paciente_id');
    v_enc_pend INTEGER;
    v_falhou BOOLEAN := FALSE;
    v_restantes INTEGER;
BEGIN
    BEGIN
        DELETE FROM encomendas WHERE id_encomenda = v_enc_concluida;
    EXCEPTION WHEN raise_exception THEN
        v_falhou := TRUE;
    END;

    IF NOT v_falhou THEN
        RAISE EXCEPTION 'T10 falhou: eliminação de encomenda Concluída não foi bloqueada';
    END IF;

    INSERT INTO encomendas (data_prevista_entrega, estado, id_medico, id_paciente)
    VALUES (CURRENT_DATE + 3, 'Pendente', v_medico_id, v_paciente_id)
    RETURNING id_encomenda INTO v_enc_pend;

    DELETE FROM encomendas WHERE id_encomenda = v_enc_pend;
    SELECT COUNT(*) INTO v_restantes FROM encomendas WHERE id_encomenda = v_enc_pend;
    IF v_restantes <> 0 THEN
        RAISE EXCEPTION 'T10 falhou: encomenda Pendente não foi eliminada';
    END IF;

    RAISE NOTICE 'PASS T10: trg_encomenda_no_delete validado.';
END $$;

-- =============================================================================
-- T11: Vistas vw_encomendas_detalhe e vw_trabalhos_producao
-- =============================================================================
DO $$
DECLARE
    v_enc_id INTEGER := (SELECT v_int FROM _test_ctx WHERE k = 'enc_t3');
    v_trab_id INTEGER := (SELECT v_int FROM _test_ctx WHERE k = 'trab_t3');
    v_cnt_det INTEGER;
    v_cnt_prod INTEGER;
BEGIN
    SELECT COUNT(*) INTO v_cnt_det
    FROM vw_encomendas_detalhe
    WHERE id_encomenda = v_enc_id
      AND nome_paciente = 'Paciente T1'
      AND nome_medico = 'Dr. Teste T1'
      AND nome_clinica = 'Clínica Teste T1';

    IF v_cnt_det <> 1 THEN
        RAISE EXCEPTION 'T11 falhou: vw_encomendas_detalhe não devolveu o registo esperado';
    END IF;

    SELECT COUNT(*) INTO v_cnt_prod
    FROM vw_trabalhos_producao
    WHERE id_trabalho = v_trab_id
      AND tipo_trabalho = 'Coroa Unitária'
      AND codigo_cor = 'A1';

    IF v_cnt_prod <> 1 THEN
        RAISE EXCEPTION 'T11 falhou: vw_trabalhos_producao não devolveu o registo esperado';
    END IF;

    RAISE NOTICE 'PASS T11: vw_encomendas_detalhe e vw_trabalhos_producao validadas.';
END $$;

-- =============================================================================
-- T12: vw_encomendas_atrasadas e sp_cancelar_encomenda
-- =============================================================================
DO $$
DECLARE
    v_medico_id INTEGER := (SELECT v_int FROM _test_ctx WHERE k = 'medico_id');
    v_paciente_id INTEGER := (SELECT v_int FROM _test_ctx WHERE k = 'paciente_id');
    v_tipo_id INTEGER := (SELECT v_int FROM _test_ctx WHERE k = 'tipo_id');
    v_enc_atrasada INTEGER;
    v_trab_atrasado INTEGER;
    v_dias INTEGER;
    v_estado_enc VARCHAR(50);
    v_obs_enc TEXT;
    v_estado_trab VARCHAR(50);
    v_cnt_atraso INTEGER;
BEGIN
    INSERT INTO encomendas (data_encomenda, data_prevista_entrega, estado, id_medico, id_paciente)
    VALUES (CURRENT_TIMESTAMP - INTERVAL '5 days', CURRENT_DATE - 2, 'Em Produção', v_medico_id, v_paciente_id)
    RETURNING id_encomenda INTO v_enc_atrasada;

    INSERT INTO trabalhos (descricao, data_inicio, id_encomenda, id_tipo_trabalho)
    VALUES ('Trabalho atrasado T12', CURRENT_DATE - 5, v_enc_atrasada, v_tipo_id)
    RETURNING id_trabalho INTO v_trab_atrasado;

    SELECT dias_atraso INTO v_dias
    FROM vw_encomendas_atrasadas
    WHERE id_encomenda = v_enc_atrasada;

    IF v_dias IS DISTINCT FROM 2 THEN
        RAISE EXCEPTION 'T12 falhou: esperado dias_atraso = 2, obtido %', v_dias;
    END IF;

    CALL sp_cancelar_encomenda(v_enc_atrasada, 'Paciente desistiu');

    SELECT estado, observacoes INTO v_estado_enc, v_obs_enc
    FROM encomendas WHERE id_encomenda = v_enc_atrasada;
    SELECT estado INTO v_estado_trab
    FROM trabalhos WHERE id_trabalho = v_trab_atrasado;
    SELECT COUNT(*) INTO v_cnt_atraso
    FROM vw_encomendas_atrasadas WHERE id_encomenda = v_enc_atrasada;

    IF v_estado_enc <> 'Cancelada' OR v_obs_enc NOT LIKE '%Cancelada: Paciente desistiu%' THEN
        RAISE EXCEPTION 'T12 falhou na encomenda cancelada (estado=%, obs=%)', v_estado_enc, v_obs_enc;
    END IF;
    IF v_estado_trab <> 'Cancelado' THEN
        RAISE EXCEPTION 'T12 falhou: trabalho devia estar Cancelado, obtido %', v_estado_trab;
    END IF;
    IF v_cnt_atraso <> 0 THEN
        RAISE EXCEPTION 'T12 falhou: encomenda cancelada não deve aparecer em vw_encomendas_atrasadas';
    END IF;

    RAISE NOTICE 'PASS T12: vw_encomendas_atrasadas e sp_cancelar_encomenda validados.';
END $$;

-- =============================================================================
-- T13: Vistas analíticas vw_encomendas_resumo e vw_producao_por_clinica
-- =============================================================================
DO $$
DECLARE
    v_enc_id INTEGER := (SELECT v_int FROM _test_ctx WHERE k = 'enc_t3');
    v_total_trabs INTEGER;
    v_prog NUMERIC;
    v_clin_enc INTEGER;
    v_clin_trab INTEGER;
BEGIN
    SELECT total_trabalhos, progresso_medio
    INTO v_total_trabs, v_prog
    FROM vw_encomendas_resumo
    WHERE id_encomenda = v_enc_id;

    IF v_total_trabs <> 1 OR v_prog <> 100 THEN
        RAISE EXCEPTION 'T13 falhou em vw_encomendas_resumo (trabs=%, prog=%)', v_total_trabs, v_prog;
    END IF;

    SELECT total_encomendas, total_trabalhos
    INTO v_clin_enc, v_clin_trab
    FROM vw_producao_por_clinica
    WHERE clinica = 'Clínica Teste T1';

    IF v_clin_enc < 3 OR v_clin_trab < 3 THEN
        RAISE EXCEPTION 'T13 falhou em vw_producao_por_clinica (encs=%, trabs=%)', v_clin_enc, v_clin_trab;
    END IF;

    RAISE NOTICE 'PASS T13: vw_encomendas_resumo e vw_producao_por_clinica validadas.';
END $$;

-- =============================================================================
-- T14 (condicional): Tabelas e colunas ligadas ao auth_user do Django
-- =============================================================================
DO $$
DECLARE
    v_clinica_id INTEGER := (SELECT v_int FROM _test_ctx WHERE k = 'clinica_id');
    v_medico_id INTEGER := (SELECT v_int FROM _test_ctx WHERE k = 'medico_id');
    v_trab_id INTEGER := (SELECT v_int FROM _test_ctx WHERE k = 'trab_t3');
    v_user_id INTEGER;
    v_falhou BOOLEAN := FALSE;
    v_cnt INTEGER;
BEGIN
    IF to_regclass('public.auth_user') IS NULL OR to_regclass('public.perfil_utilizador') IS NULL THEN
        RAISE NOTICE 'SKIP T14: auth_user/perfil_utilizador ainda não existem.';
        RETURN;
    END IF;

    INSERT INTO auth_user (password, is_superuser, username, first_name, last_name, email, is_staff, is_active, date_joined)
    VALUES ('pbkdf2_teste', FALSE, 'teste_colab_t14', 'Teste', 'T14', 't14@labcd.pt', FALSE, TRUE, NOW())
    RETURNING id INTO v_user_id;

    BEGIN
        INSERT INTO perfil_utilizador (user_id, tipo_utilizador)
        VALUES (v_user_id, 'INVALIDO');
    EXCEPTION WHEN check_violation THEN
        v_falhou := TRUE;
    END;

    IF NOT v_falhou THEN
        RAISE EXCEPTION 'T14 falhou: CHECK de tipo_utilizador não rejeitou valor INVALIDO';
    END IF;

    INSERT INTO perfil_utilizador (user_id, tipo_utilizador, is_rececionista, id_clinica, id_medico)
    VALUES (v_user_id, 'COLABORADOR', FALSE, v_clinica_id, v_medico_id);

    UPDATE trabalhos
    SET aceite = TRUE,
        data_limite = CURRENT_DATE + 10,
        motivo_standby = 'Aguardar validação',
        colaborador_atual_id = v_user_id
    WHERE id_trabalho = v_trab_id;

    UPDATE etapas_trabalho
    SET colaborador_id = v_user_id
    WHERE id_trabalho = v_trab_id;

    INSERT INTO notas_trabalho (id_trabalho, autor_id, conteudo, visivel_cliente)
    VALUES (v_trab_id, v_user_id, 'Nota técnica T14', TRUE);

    INSERT INTO notificacoes (user_id, id_trabalho, mensagem)
    VALUES (v_user_id, v_trab_id, 'Trabalho atualizado T14');

    SELECT COUNT(*) INTO v_cnt
    FROM notas_trabalho n
    JOIN notificacoes nf ON nf.id_trabalho = n.id_trabalho
    WHERE n.id_trabalho = v_trab_id AND nf.user_id = v_user_id;

    IF v_cnt <> 1 THEN
        RAISE EXCEPTION 'T14 falhou: notas_trabalho/notificacoes não associadas corretamente';
    END IF;

    RAISE NOTICE 'PASS T14: Integração com auth_user (perfil, notas, notificações e colunas extras) validada.';
END $$;

-- =============================================================================
-- T15: sp_adicionar_trabalho e colunas extra nas vistas (compatível com laboratorio)
-- =============================================================================
DO $$
DECLARE
    v_enc_t2 INTEGER := (SELECT v_int FROM _test_ctx WHERE k = 'enc_t2');
    v_tipo_id INTEGER := (SELECT v_int FROM _test_ctx WHERE k = 'tipo_id');
    v_cor_id INTEGER := (SELECT v_int FROM _test_ctx WHERE k = 'cor_id');
    v_novo_trab INTEGER;
    v_etapas INTEGER;
    v_resumo RECORD;
    v_clin_concl INTEGER;
BEGIN
    CALL sp_adicionar_trabalho(v_enc_t2, v_tipo_id, v_cor_id, 'Zircónia', 'Trabalho adicional T15', v_novo_trab);
    IF v_novo_trab IS NULL THEN
        RAISE EXCEPTION 'T15 falhou: sp_adicionar_trabalho não retornou id_trabalho';
    END IF;

    SELECT COUNT(*) INTO v_etapas FROM etapas_trabalho WHERE id_trabalho = v_novo_trab;
    IF v_etapas <> 4 THEN
        RAISE EXCEPTION 'T15 falhou: esperadas 4 etapas_trabalho, obtidas %', v_etapas;
    END IF;

    SELECT paciente, medico, clinica, percentagem_conclusao, em_atraso
    INTO v_resumo
    FROM vw_encomendas_resumo
    WHERE id_encomenda = v_enc_t2;

    IF v_resumo.paciente <> 'Paciente T1' OR v_resumo.clinica <> 'Clínica Teste T1' THEN
        RAISE EXCEPTION 'T15 falhou em vw_encomendas_resumo (paciente=%, clinica=%)', v_resumo.paciente, v_resumo.clinica;
    END IF;

    SELECT trabalhos_concluidos INTO v_clin_concl
    FROM vw_producao_por_clinica
    WHERE clinica = 'Clínica Teste T1';

    IF v_clin_concl < 2 THEN
        RAISE EXCEPTION 'T15 falhou em vw_producao_por_clinica (trabalhos_concluidos=%)', v_clin_concl;
    END IF;

    RAISE NOTICE 'PASS T15: sp_adicionar_trabalho e colunas extra das vistas validados.';
END $$;

ROLLBACK;
