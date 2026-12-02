-- =============================================================================
-- LabCD · Vistas (views)
-- Ordem de execução: 4 de 7
-- =============================================================================
--
-- O QUE É ESTE FICHEIRO
--   Consultas prontas que juntam várias tabelas, para a API e os ecrãs não
--   terem de repetir JOINs complicados.
--
-- PARA A DEFESA (o que convém saber dizer)
--   * Uma vista não guarda dados: é uma consulta com nome, sempre atualizada.
--   * vw_encomendas_detalhe     → encomenda com paciente, médico e clínica.
--   * vw_trabalhos_producao     → painel de produção (tipo, cor, progresso).
--   * vw_encomendas_atrasadas   → só o que passou da data prevista e ainda
--                                 está aberto; calcula os dias de atraso.
--   * vw_encomendas_resumo      → total de trabalhos e progresso médio, com a
--                                 flag em_atraso usada nos dashboards.
--   * vw_materiais_por_trabalho → consumo de material por trabalho.
--   * vw_producao_por_clinica   → volume por clínica; usa LEFT JOIN para
--                                 mostrar também clínicas sem encomendas.
-- =============================================================================

-- Vista 1: Resumo completo das Encomendas (com Médico, Clínica e Paciente)
CREATE OR REPLACE VIEW vw_encomendas_detalhe AS
SELECT
    e.id_encomenda,
    e.data_encomenda,
    e.data_prevista_entrega,
    e.data_entrega,
    e.estado,
    p.nome AS nome_paciente,
    m.nome AS nome_medico,
    c.nome AS nome_clinica
FROM encomendas e
JOIN pacientes p ON e.id_paciente = p.id_paciente
JOIN medicos m ON e.id_medico = m.id_medico
JOIN clinicas c ON m.id_clinica = c.id_clinica;

-- Vista 2: Painel de Trabalhos em Curso (com Tipo de Trabalho e Cor)
CREATE OR REPLACE VIEW vw_trabalhos_producao AS
SELECT
    t.id_trabalho,
    t.id_encomenda,
    tt.designacao AS tipo_trabalho,
    t.estado,
    t.percentagem_conclusao,
    co.codigo AS codigo_cor,
    co.escala AS escala_cor,
    t.data_inicio,
    t.data_conclusao
FROM trabalhos t
JOIN tipos_trabalho tt ON t.id_tipo_trabalho = tt.id_tipo_trabalho
LEFT JOIN cores co ON t.id_cor = co.id_cor;

-- Vista 3: Encomendas atrasadas em aberto
CREATE OR REPLACE VIEW vw_encomendas_atrasadas AS
SELECT
    e.id_encomenda,
    e.data_encomenda,
    e.data_prevista_entrega,
    e.estado,
    (CURRENT_DATE - e.data_prevista_entrega) AS dias_atraso,
    p.nome AS paciente,
    m.nome AS medico
FROM encomendas e
JOIN pacientes p ON e.id_paciente = p.id_paciente
JOIN medicos m ON e.id_medico = m.id_medico
WHERE e.data_prevista_entrega < CURRENT_DATE
  AND e.estado NOT IN ('Concluída', 'Cancelada');

-- Vista 4: Resumo de trabalhos e progresso médio por encomenda
CREATE OR REPLACE VIEW vw_encomendas_resumo AS
SELECT
    e.id_encomenda,
    e.estado,
    COUNT(t.id_trabalho) AS total_trabalhos,
    COALESCE(ROUND(AVG(t.percentagem_conclusao)), 0) AS progresso_medio,
    e.data_encomenda,
    e.data_prevista_entrega,
    p.nome AS paciente,
    m.nome AS medico,
    c.nome AS clinica,
    COALESCE(ROUND(AVG(t.percentagem_conclusao)), 0) AS percentagem_conclusao,
    (e.data_prevista_entrega < CURRENT_DATE AND e.estado NOT IN ('Concluída', 'Cancelada')) AS em_atraso
FROM encomendas e
JOIN pacientes p ON e.id_paciente = p.id_paciente
JOIN medicos m ON e.id_medico = m.id_medico
JOIN clinicas c ON m.id_clinica = c.id_clinica
LEFT JOIN trabalhos t ON e.id_encomenda = t.id_encomenda
GROUP BY e.id_encomenda, e.estado, e.data_encomenda, e.data_prevista_entrega, p.nome, m.nome, c.nome;

-- Vista 5: Materiais consumidos por trabalho
CREATE OR REPLACE VIEW vw_materiais_por_trabalho AS
SELECT
    tm.id_trabalho,
    m.designacao AS material,
    tm.quantidade,
    m.unidade_medida
FROM trabalhos_materiais tm
JOIN materiais m ON tm.id_material = m.id_material;

-- Vista 6: Volume de produção agregado por clínica
CREATE OR REPLACE VIEW vw_producao_por_clinica AS
SELECT
    c.nome AS clinica,
    COUNT(DISTINCT e.id_encomenda) AS total_encomendas,
    COUNT(t.id_trabalho) AS total_trabalhos,
    COUNT(t.id_trabalho) FILTER (WHERE t.estado IN ('Concluído', 'Entregue')) AS trabalhos_concluidos
FROM clinicas c
LEFT JOIN medicos m ON c.id_clinica = m.id_clinica
LEFT JOIN encomendas e ON m.id_medico = e.id_medico
LEFT JOIN trabalhos t ON e.id_encomenda = t.id_encomenda
GROUP BY c.nome;
