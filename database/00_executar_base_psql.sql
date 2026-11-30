-- Script psql: instala o esquema base (sem dependências de auth_user do Django)
\set ON_ERROR_STOP on
\ir 01_tabelas.sql
\ir 02_funcoes_procedimentos.sql
\ir 03_triggers.sql
\ir 04_vistas.sql
\ir 05_insercoes.sql
