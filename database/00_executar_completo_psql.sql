-- =============================================================================
-- Meta-script psql: instala o esquema completo do LabCD (ficheiros 01 a 07).
-- Requer que a tabela auth_user já exista (criada com `python manage.py migrate`).
-- ON_ERROR_STOP garante que a execução pára imediatamente se algum script falhar.
-- =============================================================================
\set ON_ERROR_STOP on
\ir 01_tabelas.sql
\ir 02_funcoes_procedimentos.sql
\ir 03_triggers.sql
\ir 04_vistas.sql
\ir 05_insercoes.sql
\ir 06_tabelas_django_auth.sql
\ir 07_tabelas_portal.sql
