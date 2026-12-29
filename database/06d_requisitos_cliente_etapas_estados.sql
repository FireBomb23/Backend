-- =============================================================================
-- LabCD · Requisitos do Enunciado PI4 (Anexo A) e Reunião com a Cliente
-- 12 tipos de trabalho + etapas próprias, 7 estados com regras de transição,
-- natureza físico/digital, visibilidade de ficheiros/fotos, médicos N:M
-- clínicas e trigger de notificação automática de notas ao cliente.
-- =============================================================================

-- 1. Relação N:M entre médicos e clínicas (um médico pode trabalhar em várias clínicas)
CREATE TABLE IF NOT EXISTS medicos_clinicas (
    id_medico INTEGER NOT NULL REFERENCES medicos(id_medico) ON DELETE CASCADE,
    id_clinica INTEGER NOT NULL REFERENCES clinicas(id_clinica) ON DELETE CASCADE,
    PRIMARY KEY (id_medico, id_clinica)
);

INSERT INTO medicos_clinicas (id_medico, id_clinica)
SELECT id_medico, id_clinica FROM medicos
ON CONFLICT (id_medico, id_clinica) DO NOTHING;

-- 2. Campos adicionais em trabalhos (natureza, material físico, próxima consulta, aceitação)
ALTER TABLE trabalhos ADD COLUMN IF NOT EXISTS natureza VARCHAR(20) NOT NULL DEFAULT 'digital'
    CHECK (natureza IN ('fisico', 'digital'));
ALTER TABLE trabalhos ADD COLUMN IF NOT EXISTS material_fisico_enviado TEXT;
ALTER TABLE trabalhos ADD COLUMN IF NOT EXISTS data_proxima_consulta DATE;
ALTER TABLE trabalhos ADD COLUMN IF NOT EXISTS data_aceitacao TIMESTAMP;

-- 3. Controlo de visibilidade para o cliente em ficheiros e fotografias (Anexo A pág. 5)
ALTER TABLE ficheiros ADD COLUMN IF NOT EXISTS visivel_cliente BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE ficheiros ADD COLUMN IF NOT EXISTS conteudo BYTEA;
ALTER TABLE fotografias ADD COLUMN IF NOT EXISTS visivel_cliente BOOLEAN NOT NULL DEFAULT TRUE;

-- 4. Os 12 tipos de trabalho definidos pela cliente (notas manuscritas págs. 2-3)
INSERT INTO tipos_trabalho (designacao, descricao)
SELECT v.designacao, v.descricao
FROM (
    VALUES
        ('Coroa Zr.', 'Coroa em zircónia com prova clínica e sinterização'),
        ('Prótese híbrida', 'Prótese fixa híbrida sobre implantes'),
        ('Goteira branqueamento', 'Goteira termoformada para branqueamento'),
        ('Goteira contenção', 'Goteira de contenção ortodôntica'),
        ('Goteira desporto', 'Goteira protetora desportiva'),
        ('Goteira bruxismo', 'Placa oclusal rígida acrilizada para bruxismo'),
        ('Aparelho ortodôntico', 'Aparelho ortodôntico removível ou fixo'),
        ('Prótese total Zr.', 'Prótese total em zircónia com prova clínica'),
        ('Prótese acrílica', 'Prótese removível acrílica'),
        ('Prótese esquelética', 'Prótese removível esquelética'),
        ('Coroa dissilicato', 'Coroa em dissilicato de lítio com cristalização'),
        ('Coroa feldspato', 'Coroa em cerâmica feldspática')
) AS v(designacao, descricao)
WHERE NOT EXISTS (
    SELECT 1 FROM tipos_trabalho t WHERE t.designacao = v.designacao
);

-- 5. Tabela de etapas-modelo por tipo de trabalho
CREATE TABLE IF NOT EXISTS etapas_modelo_tipo (
    id_modelo SERIAL PRIMARY KEY,
    id_tipo_trabalho INTEGER NOT NULL REFERENCES tipos_trabalho(id_tipo_trabalho) ON DELETE CASCADE,
    ordem INTEGER NOT NULL,
    designacao VARCHAR(100) NOT NULL,
    UNIQUE (id_tipo_trabalho, ordem)
);

-- Inserção idempotente das etapas exatas de cada um dos 12 tipos
INSERT INTO etapas_modelo_tipo (id_tipo_trabalho, ordem, designacao)
SELECT tt.id_tipo_trabalho, v.ordem, v.designacao
FROM tipos_trabalho tt
JOIN (
    VALUES
        -- Coroa Zr. (13 etapas)
        ('Coroa Zr.', 1, 'Gesso'),
        ('Coroa Zr.', 2, 'Impressão 3D'),
        ('Coroa Zr.', 3, 'Articulação'),
        ('Coroa Zr.', 4, 'CAD CAM'),
        ('Coroa Zr.', 5, 'Fresagem prova'),
        ('Coroa Zr.', 6, 'Preparação prova'),
        ('Coroa Zr.', 7, 'Embalamento e envio p/ prova'),
        ('Coroa Zr.', 8, 'Fresagem Zr.'),
        ('Coroa Zr.', 9, 'Preparação e sinterização Zr.'),
        ('Coroa Zr.', 10, 'Glaze'),
        ('Coroa Zr.', 11, 'Cimentação'),
        ('Coroa Zr.', 12, 'Faturação'),
        ('Coroa Zr.', 13, 'Embalamento e envio final'),
        -- Prótese híbrida (11 etapas)
        ('Prótese híbrida', 1, 'Gesso'),
        ('Prótese híbrida', 2, 'Cera e passividade'),
        ('Prótese híbrida', 3, 'Articulação'),
        ('Prótese híbrida', 4, 'Montagem de dentes'),
        ('Prótese híbrida', 5, 'Embalamento e envio p/ prova'),
        ('Prótese híbrida', 6, 'CAD CAM'),
        ('Prótese híbrida', 7, 'Preparação barra'),
        ('Prótese híbrida', 8, 'Acrilização'),
        ('Prótese híbrida', 9, 'Polimento'),
        ('Prótese híbrida', 10, 'Faturação'),
        ('Prótese híbrida', 11, 'Embalamento e envio final'),
        -- Goteira branqueamento (5 etapas)
        ('Goteira branqueamento', 1, 'Gesso'),
        ('Goteira branqueamento', 2, 'Impressão 3D'),
        ('Goteira branqueamento', 3, 'Confeção'),
        ('Goteira branqueamento', 4, 'Faturação'),
        ('Goteira branqueamento', 5, 'Embalamento e envio final'),
        -- Goteira contenção (5 etapas = igual a branqueamento)
        ('Goteira contenção', 1, 'Gesso'),
        ('Goteira contenção', 2, 'Impressão 3D'),
        ('Goteira contenção', 3, 'Confeção'),
        ('Goteira contenção', 4, 'Faturação'),
        ('Goteira contenção', 5, 'Embalamento e envio final'),
        -- Goteira desporto (5 etapas = igual a branqueamento)
        ('Goteira desporto', 1, 'Gesso'),
        ('Goteira desporto', 2, 'Impressão 3D'),
        ('Goteira desporto', 3, 'Confeção'),
        ('Goteira desporto', 4, 'Faturação'),
        ('Goteira desporto', 5, 'Embalamento e envio final'),
        -- Goteira bruxismo (7 etapas)
        ('Goteira bruxismo', 1, 'Gesso'),
        ('Goteira bruxismo', 2, 'Impressão 3D'),
        ('Goteira bruxismo', 3, 'Articulação'),
        ('Goteira bruxismo', 4, 'Confeção'),
        ('Goteira bruxismo', 5, 'Acrilização'),
        ('Goteira bruxismo', 6, 'Faturação'),
        ('Goteira bruxismo', 7, 'Embalamento e envio final'),
        -- Aparelho ortodôntico (5 etapas)
        ('Aparelho ortodôntico', 1, 'Gesso'),
        ('Aparelho ortodôntico', 2, 'Impressão 3D'),
        ('Aparelho ortodôntico', 3, 'Execução'),
        ('Aparelho ortodôntico', 4, 'Faturação'),
        ('Aparelho ortodôntico', 5, 'Embalamento e envio final'),
        -- Prótese total Zr. (14 etapas)
        ('Prótese total Zr.', 1, 'Gesso'),
        ('Prótese total Zr.', 2, 'Cera e passividade'),
        ('Prótese total Zr.', 3, 'Articulação'),
        ('Prótese total Zr.', 4, 'CAD CAM'),
        ('Prótese total Zr.', 5, 'Montagem de dentes'),
        ('Prótese total Zr.', 6, 'Fresagem prova'),
        ('Prótese total Zr.', 7, 'Preparação prova'),
        ('Prótese total Zr.', 8, 'Embalamento e envio p/ prova'),
        ('Prótese total Zr.', 9, 'Fresagem Zr.'),
        ('Prótese total Zr.', 10, 'Preparação e sinterização Zr.'),
        ('Prótese total Zr.', 11, 'Glaze'),
        ('Prótese total Zr.', 12, 'Cimentação'),
        ('Prótese total Zr.', 13, 'Faturação'),
        ('Prótese total Zr.', 14, 'Embalamento e envio final'),
        -- Prótese acrílica (10 etapas)
        ('Prótese acrílica', 1, 'Gesso'),
        ('Prótese acrílica', 2, 'Impressão 3D'),
        ('Prótese acrílica', 3, 'Cera'),
        ('Prótese acrílica', 4, 'Articulação'),
        ('Prótese acrílica', 5, 'Montagem de dentes'),
        ('Prótese acrílica', 6, 'Embalamento e envio p/ prova'),
        ('Prótese acrílica', 7, 'Acrilização'),
        ('Prótese acrílica', 8, 'Polimento'),
        ('Prótese acrílica', 9, 'Faturação'),
        ('Prótese acrílica', 10, 'Embalamento e envio final'),
        -- Prótese esquelética (11 etapas)
        ('Prótese esquelética', 1, 'Gesso'),
        ('Prótese esquelética', 2, 'Impressão 3D'),
        ('Prótese esquelética', 3, 'Cera'),
        ('Prótese esquelética', 4, 'Articulação'),
        ('Prótese esquelética', 5, 'Esqueleto'),
        ('Prótese esquelética', 6, 'Montagem de dentes'),
        ('Prótese esquelética', 7, 'Embalamento e envio p/ prova'),
        ('Prótese esquelética', 8, 'Acrilização'),
        ('Prótese esquelética', 9, 'Polimento'),
        ('Prótese esquelética', 10, 'Faturação'),
        ('Prótese esquelética', 11, 'Embalamento e envio final'),
        -- Coroa dissilicato (12 etapas)
        ('Coroa dissilicato', 1, 'Gesso'),
        ('Coroa dissilicato', 2, 'Impressão 3D'),
        ('Coroa dissilicato', 3, 'Articulação'),
        ('Coroa dissilicato', 4, 'CAD CAM'),
        ('Coroa dissilicato', 5, 'Fresagem prova'),
        ('Coroa dissilicato', 6, 'Preparação prova'),
        ('Coroa dissilicato', 7, 'Embalamento e envio p/ prova'),
        ('Coroa dissilicato', 8, 'Fresagem dissilicato'),
        ('Coroa dissilicato', 9, 'Preparação e cristalização'),
        ('Coroa dissilicato', 10, 'Glaze'),
        ('Coroa dissilicato', 11, 'Faturação'),
        ('Coroa dissilicato', 12, 'Embalamento e envio final'),
        -- Coroa feldspato (12 etapas)
        ('Coroa feldspato', 1, 'Gesso'),
        ('Coroa feldspato', 2, 'Impressão 3D'),
        ('Coroa feldspato', 3, 'Articulação'),
        ('Coroa feldspato', 4, 'CAD CAM'),
        ('Coroa feldspato', 5, 'Fresagem prova'),
        ('Coroa feldspato', 6, 'Preparação prova'),
        ('Coroa feldspato', 7, 'Embalamento e envio p/ prova'),
        ('Coroa feldspato', 8, 'Fresagem feldspato'),
        ('Coroa feldspato', 9, 'Preparação feldspato'),
        ('Coroa feldspato', 10, 'Glaze'),
        ('Coroa feldspato', 11, 'Faturação'),
        ('Coroa feldspato', 12, 'Embalamento e envio final')
) AS v(tipo_nome, ordem, designacao) ON tt.designacao = v.tipo_nome
ON CONFLICT (id_tipo_trabalho, ordem) DO NOTHING;

-- 6. Procedimento: gerar etapas específicas do tipo de trabalho
CREATE OR REPLACE PROCEDURE sp_gerar_etapas_por_tipo(p_id_trabalho INTEGER)
LANGUAGE plpgsql
AS $$
DECLARE
    v_id_tipo INTEGER;
    v_tem_modelo INTEGER;
BEGIN
    SELECT id_tipo_trabalho INTO v_id_tipo FROM trabalhos WHERE id_trabalho = p_id_trabalho;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Trabalho % não encontrado.', p_id_trabalho;
    END IF;

    SELECT COUNT(*) INTO v_tem_modelo FROM etapas_modelo_tipo WHERE id_tipo_trabalho = v_id_tipo;
    IF v_tem_modelo > 0 THEN
        DELETE FROM etapas_trabalho WHERE id_trabalho = p_id_trabalho;
        INSERT INTO etapas_trabalho (designacao, ordem, estado, id_trabalho)
        SELECT designacao, ordem, 'Pendente', p_id_trabalho
        FROM etapas_modelo_tipo
        WHERE id_tipo_trabalho = v_id_tipo
        ORDER BY ordem;
    END IF;
END;
$$;

-- 7. Procedimento: aceitar trabalho (obriga data_limite e muda estado para 'Por iniciar')
CREATE OR REPLACE PROCEDURE sp_aceitar_trabalho(
    p_id_trabalho INTEGER,
    p_data_limite DATE
)
LANGUAGE plpgsql
AS $$
BEGIN
    IF p_data_limite IS NULL THEN
        RAISE EXCEPTION 'A data limite é obrigatória ao aceitar o trabalho.';
    END IF;

    UPDATE trabalhos
    SET aceite = TRUE,
        data_aceitacao = NOW(),
        data_limite = p_data_limite,
        estado = 'Por iniciar'
    WHERE id_trabalho = p_id_trabalho;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Trabalho % não encontrado.', p_id_trabalho;
    END IF;
END;
$$;

-- 8. Procedimento: assumir trabalho e iniciar etapa (com validação das 7 regras de estado)
CREATE OR REPLACE PROCEDURE sp_assumir_etapa(
    p_id_trabalho INTEGER,
    p_id_etapa INTEGER,
    p_colaborador_id INTEGER
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_estado_trab VARCHAR(50);
    v_aceite BOOLEAN;
    v_nome_etapa VARCHAR(100);
    v_faturacao_concluida BOOLEAN;
    v_novo_estado VARCHAR(50);
BEGIN
    SELECT estado, aceite INTO v_estado_trab, v_aceite
    FROM trabalhos WHERE id_trabalho = p_id_trabalho;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Trabalho % não encontrado.', p_id_trabalho;
    END IF;

    IF COALESCE(v_aceite, FALSE) = FALSE AND v_estado_trab = 'Em Avaliação' THEN
        RAISE EXCEPTION 'O trabalho tem de ser aceite antes de ser assumido.';
    END IF;

    SELECT designacao INTO v_nome_etapa
    FROM etapas_trabalho
    WHERE id_etapa = p_id_etapa AND id_trabalho = p_id_trabalho;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Etapa % não pertence ao trabalho %.', p_id_etapa, p_id_trabalho;
    END IF;

    -- Regra 6: só pode ir para Faturação depois de estar no estado Concluído
    IF LOWER(v_nome_etapa) = 'faturação' AND v_estado_trab <> 'Concluído' THEN
        RAISE EXCEPTION 'Só é possível avançar para Faturação após o trabalho estar Concluído.';
    END IF;

    -- Regra 6b: depois de faturado a única etapa permitida é Embalamento e envio final
    SELECT EXISTS (
        SELECT 1 FROM etapas_trabalho
        WHERE id_trabalho = p_id_trabalho
          AND LOWER(designacao) = 'faturação'
          AND estado = 'Concluída'
    ) INTO v_faturacao_concluida;

    IF v_faturacao_concluida AND LOWER(v_nome_etapa) <> 'embalamento e envio final' THEN
        RAISE EXCEPTION 'Após Faturação, a única etapa permitida é Embalamento e envio final.';
    END IF;

    UPDATE etapas_trabalho
    SET estado = 'Em Execução',
        data_inicio = COALESCE(data_inicio, NOW()),
        colaborador_id = p_colaborador_id
    WHERE id_etapa = p_id_etapa;

    -- Regra 3 e 5: Embalamento e envio p/ prova -> Em Prova; caso contrário Em Processamento (mantém Concluído em Faturação/Envio final)
    IF LOWER(v_nome_etapa) = 'embalamento e envio p/ prova' THEN
        v_novo_estado := 'Em Prova';
    ELSIF LOWER(v_nome_etapa) IN ('faturação', 'embalamento e envio final') THEN
        v_novo_estado := v_estado_trab;
    ELSE
        v_novo_estado := 'Em Processamento';
    END IF;

    UPDATE trabalhos
    SET estado = v_novo_estado,
        colaborador_atual_id = p_colaborador_id,
        motivo_standby = NULL
    WHERE id_trabalho = p_id_trabalho;
END;
$$;

-- 9. Procedimento: finalizar etapa com decisão obrigatória (encaminhar / standby / finalizar)
CREATE OR REPLACE PROCEDURE sp_finalizar_etapa_transicao(
    p_id_etapa INTEGER,
    p_acao VARCHAR(30),
    p_proximo_colaborador_id INTEGER DEFAULT NULL,
    p_proxima_etapa_id INTEGER DEFAULT NULL,
    p_motivo_standby TEXT DEFAULT NULL
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_id_trabalho INTEGER;
    v_nome_etapa VARCHAR(100);
    v_total INTEGER;
    v_concluidas INTEGER;
    v_perc INTEGER;
BEGIN
    SELECT id_trabalho, designacao INTO v_id_trabalho, v_nome_etapa
    FROM etapas_trabalho WHERE id_etapa = p_id_etapa;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Etapa % não encontrada.', p_id_etapa;
    END IF;

    UPDATE etapas_trabalho
    SET estado = 'Concluída',
        data_inicio = COALESCE(data_inicio, NOW()),
        data_fim = NOW()
    WHERE id_etapa = p_id_etapa;

    SELECT COUNT(*), COUNT(*) FILTER (WHERE estado = 'Concluída')
    INTO v_total, v_concluidas
    FROM etapas_trabalho WHERE id_trabalho = v_id_trabalho;

    v_perc := CASE WHEN v_total > 0 THEN ROUND((v_concluidas::NUMERIC / v_total) * 100) ELSE 0 END;

    -- Regra 7: Embalamento e envio final conclui e passa automaticamente para Entregue
    IF LOWER(v_nome_etapa) = 'embalamento e envio final' THEN
        UPDATE trabalhos
        SET estado = 'Entregue',
            percentagem_conclusao = 100,
            data_conclusao = COALESCE(data_conclusao, CURRENT_DATE)
        WHERE id_trabalho = v_id_trabalho;
        RETURN;
    END IF;

    IF p_acao = 'standby' THEN
        IF p_motivo_standby IS NULL OR TRIM(p_motivo_standby) = '' THEN
            RAISE EXCEPTION 'É obrigatório indicar uma justificação para colocar em standby.';
        END IF;
        UPDATE trabalhos
        SET estado = 'Standby',
            motivo_standby = TRIM(p_motivo_standby),
            percentagem_conclusao = v_perc
        WHERE id_trabalho = v_id_trabalho;

    ELSIF p_acao = 'finalizar' THEN
        UPDATE trabalhos
        SET estado = 'Concluído',
            data_conclusao = CURRENT_DATE,
            percentagem_conclusao = 100,
            motivo_standby = NULL
        WHERE id_trabalho = v_id_trabalho;

    ELSIF p_acao = 'encaminhar' THEN
        UPDATE trabalhos
        SET colaborador_atual_id = p_proximo_colaborador_id,
            percentagem_conclusao = v_perc
        WHERE id_trabalho = v_id_trabalho;

        IF p_proxima_etapa_id IS NOT NULL THEN
            CALL sp_assumir_etapa(v_id_trabalho, p_proxima_etapa_id, p_proximo_colaborador_id);
        END IF;
    ELSE
        RAISE EXCEPTION 'Ação de transição inválida: % (use encaminhar, standby ou finalizar).', p_acao;
    END IF;
END;
$$;

-- 10. Trigger AFTER INSERT em notas_trabalho: notifica automaticamente clientes da clínica
CREATE OR REPLACE FUNCTION trg_notificar_cliente_nova_nota()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_id_clinica INTEGER;
    v_autor_tipo VARCHAR(20);
BEGIN
    IF NEW.visivel_cliente IS TRUE THEN
        SELECT tipo_utilizador INTO v_autor_tipo
        FROM perfil_utilizador WHERE user_id = NEW.autor_id;

        IF COALESCE(v_autor_tipo, 'ADMIN') <> 'CLIENTE' THEN
            SELECT m.id_clinica INTO v_id_clinica
            FROM trabalhos t
            JOIN encomendas e ON e.id_encomenda = t.id_encomenda
            JOIN medicos m ON m.id_medico = e.id_medico
            WHERE t.id_trabalho = NEW.id_trabalho;

            IF v_id_clinica IS NOT NULL THEN
                INSERT INTO notificacoes (user_id, id_trabalho, mensagem, lida)
                SELECT p.user_id,
                       NEW.id_trabalho,
                       'Nova nota do laboratório no trabalho #' || NEW.id_trabalho || ': ' || LEFT(NEW.conteudo, 120),
                       FALSE
                FROM perfil_utilizador p
                WHERE p.tipo_utilizador = 'CLIENTE'
                  AND p.id_clinica = v_id_clinica;
            END IF;
        END IF;
    END IF;
    RETURN NULL;
END;
$$;

DROP TRIGGER IF EXISTS trg_nota_notifica_cliente ON notas_trabalho;
CREATE TRIGGER trg_nota_notifica_cliente
AFTER INSERT ON notas_trabalho
FOR EACH ROW
EXECUTE FUNCTION trg_notificar_cliente_nova_nota();
