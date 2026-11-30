-- Script psql: instala o esquema completo (requer auth_user já criada pelo Django)
\set ON_ERROR_STOP on
\ir 01_tabelas.sql
\ir 02_funcoes_procedimentos.sql
\ir 03_triggers.sql
\ir 04_vistas.sql
\ir 05_insercoes.sql
\ir 06_tabelas_django_auth.sql
\ir 07_tabelas_portal.sql
