-- =============================================================================
-- LabCD · Dados iniciais (seed idempotente)
-- Ordem de execução: 5 de 7
-- =============================================================================
--
-- PARA A DEFESA
--   * Carrega os catálogos que a aplicação precisa para funcionar: tipos de
--     trabalho, materiais, cores e dentes FDI.
--   * "Idempotente" quer dizer que pode ser corrido várias vezes sem duplicar
--     dados: cada INSERT só acrescenta o que ainda não existe.
-- =============================================================================

-- 1. Tipos de Trabalho
INSERT INTO tipos_trabalho (designacao, descricao)
SELECT v.designacao, v.descricao
FROM (
    VALUES
        ('Coroa Unitária', 'Coroa protética sobre dente natural ou implante'),
        ('Ponte Fixa', 'Prótese parcial fixa de múltiplos elementos'),
        ('Prótese Removível', 'Prótese acrílica ou esquelética')
) AS v(designacao, descricao)
WHERE NOT EXISTS (
    SELECT 1 FROM tipos_trabalho t WHERE t.designacao = v.designacao
);

-- 2. Cores
INSERT INTO cores (codigo, designacao, escala)
SELECT v.codigo, v.designacao, v.escala
FROM (
    VALUES
        ('A1', 'Branco natural claro', 'VITA Classical'),
        ('A2', 'Tom médio natural', 'VITA Classical'),
        ('B1', 'Extra claro', 'VITA Classical')
) AS v(codigo, designacao, escala)
WHERE NOT EXISTS (
    SELECT 1 FROM cores c WHERE c.codigo = v.codigo AND c.escala = v.escala
);

-- 3. Materiais
INSERT INTO materiais (designacao, unidade_medida, lote, descricao)
SELECT v.designacao, v.unidade_medida, v.lote, v.descricao
FROM (
    VALUES
        ('Zircónia Translúcida', 'gramas', 'LOTE-ZR-2026', 'Bloco de zircónia multicamada'),
        ('Dissilicato de Lítio', 'unidades', 'LOTE-DL-2026', 'Pastilha cerâmica prensada')
) AS v(designacao, unidade_medida, lote, descricao)
WHERE NOT EXISTS (
    SELECT 1 FROM materiais m WHERE m.designacao = v.designacao AND m.lote = v.lote
);

-- 4. Dentes - Notação FDI (32 dentes permanentes completos)
INSERT INTO dentes (numero_fdi, designacao) VALUES
    -- Incisivos iniciais originais
    (11, 'Incisivo Central Superior Direito'),
    (12, 'Incisivo Lateral Superior Direito'),
    (21, 'Incisivo Central Superior Esquerdo'),
    (22, 'Incisivo Lateral Superior Esquerdo'),
    -- Restante Quadrante 1 (Superior Direito)
    (13, 'Canino Superior Direito'),
    (14, 'Primeiro Pré-Molar Superior Direito'),
    (15, 'Segundo Pré-Molar Superior Direito'),
    (16, 'Primeiro Molar Superior Direito'),
    (17, 'Segundo Molar Superior Direito'),
    (18, 'Terceiro Molar Superior Direito (Siso)'),
    -- Restante Quadrante 2 (Superior Esquerdo)
    (23, 'Canino Superior Esquerdo'),
    (24, 'Primeiro Pré-Molar Superior Esquerdo'),
    (25, 'Segundo Pré-Molar Superior Esquerdo'),
    (26, 'Primeiro Molar Superior Esquerdo'),
    (27, 'Segundo Molar Superior Esquerdo'),
    (28, 'Terceiro Molar Superior Esquerdo (Siso)'),
    -- Quadrante 3 (Inferior Esquerdo)
    (31, 'Incisivo Central Inferior Esquerdo'),
    (32, 'Incisivo Lateral Inferior Esquerdo'),
    (33, 'Canino Inferior Esquerdo'),
    (34, 'Primeiro Pré-Molar Inferior Esquerdo'),
    (35, 'Segundo Pré-Molar Inferior Esquerdo'),
    (36, 'Primeiro Molar Inferior Esquerdo'),
    (37, 'Segundo Molar Inferior Esquerdo'),
    (38, 'Terceiro Molar Inferior Esquerdo (Siso)'),
    -- Quadrante 4 (Inferior Direito)
    (41, 'Incisivo Central Inferior Direito'),
    (42, 'Incisivo Lateral Inferior Direito'),
    (43, 'Canino Inferior Direito'),
    (44, 'Primeiro Pré-Molar Inferior Direito'),
    (45, 'Segundo Pré-Molar Inferior Direito'),
    (46, 'Primeiro Molar Inferior Direito'),
    (47, 'Segundo Molar Inferior Direito'),
    (48, 'Terceiro Molar Inferior Direito (Siso)')
ON CONFLICT (numero_fdi) DO NOTHING;
