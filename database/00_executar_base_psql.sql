-- =============================================================================
-- Meta-script psql: instala apenas o esquema base do LabCD (ficheiros 01 a 05).
-- Usar antes de correr as migrações do Django (não depende da tabela auth_user).
-- ON_ERROR_STOP garante que a execução pára imediatamente se algum script falhar.
-- =============================================================================
\set ON_ERROR_STOP on
\ir 01_tabelas.sql
\ir 02_funcoes_procedimentos.sql
\ir 03_triggers.sql
\ir 04_vistas.sql
\ir 05_insercoes.sql
