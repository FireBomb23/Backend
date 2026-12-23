"""
Este módulo não define modelos ORM (`models.Model`).

Alinhamento ABD (Aulas 6, 7 e 12):
Toda a definição de tabelas, restrições, sequências, procedimentos armazenados,
funções, triggers e vistas reside em PostgreSQL (`database/01a`..`06c`).
O acesso a dados em Python é feito exclusivamente em `lab/basededados.py`
através de `CALL sp_*`, `SELECT fn_*`, `SELECT * FROM vw_*` e SQL parametrizado.
"""
