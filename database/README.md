# Base de Dados PostgreSQL — LabCD

Pacote SQL consolidado, idempotente e validado em PostgreSQL 18 para o sistema LabCD.

## Estrutura dos ficheiros

| Ordem | Ficheiro | Conteúdo |
|---|---|---|
| 1 | `01_tabelas.sql` | 17 tabelas base, `grupos_dentes.id_trabalho` e 14 índices |
| 2 | `02_funcoes_procedimentos.sql` | Funções (`fn_*`) e procedimentos (`sp_*`) PL/pgSQL |
| 3 | `03_triggers.sql` | 4 triggers (idade, auditoria, validação de datas, proteção de eliminação) |
| 4 | `04_vistas.sql` | 6 vistas (`vw_*`) |
| 5 | `05_insercoes.sql` | Dados iniciais idempotentes (tipos, cores, materiais, 32 dentes FDI) |
| 6 | `06_tabelas_django_auth.sql` | `perfil_utilizador`, `notas_trabalho`, `notificacoes` e colunas extra (`auth_user`) |
| 7 | `07_tabelas_portal.sql` | Tabelas auxiliares do portal Web e Mobile (`solicitacoes_trabalho`, `mensagens_portal`, OMD, contactos, newsletter, recuperação) |
| — | `00_executar_base_psql.sql` | Meta-script `psql` para instalar os ficheiros `01` a `05` |
| — | `00_executar_completo_psql.sql` | Meta-script `psql` para instalar os ficheiros `01` a `07` |
| — | `setup_db.py` | CLI Python (`psycopg`) para criar BD, aplicar SQLs e correr testes |
| — | `tests/test_database.sql` | Suite de testes `T1`–`T14` dentro de `BEGIN ... ROLLBACK` |

## Opção 1: Executar com Python (`setup_db.py`)

Requer `psycopg` (incluído em `backend/requirements.txt`).

```powershell
# Apenas esquema base (antes de ligar o Django) + testes T1-T13
python database/setup_db.py --host localhost --port 5432 --user postgres --password SUA_PASSWORD --db labcd --create-db --verify
```

Também pode ler credenciais de um `.env` com `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST` e `POSTGRES_PORT`:

```powershell
python database/setup_db.py --env-file backend/.env --create-db --verify
```

Quando a tabela `auth_user` ainda não existir, o script aplica `01`–`05` e avisa que `06_tabelas_django_auth.sql` ficou pendente.

## Opção 2: Executar com `psql` ou pgAdmin

### Via `psql`

```powershell
# Sem Django auth (fase inicial):
psql -U postgres -h localhost -p 5432 -d labcd -f database/00_executar_base_psql.sql

# Completo (depois de correr migrate no Django):
psql -U postgres -h localhost -p 5432 -d labcd -f database/00_executar_completo_psql.sql

# Testes (opcional, faz ROLLBACK no fim):
psql -U postgres -h localhost -p 5432 -d labcd -f database/tests/test_database.sql
```

### Via pgAdmin Query Tool

Abra e execute os ficheiros na ordem exata de `01_tabelas.sql` até `05_insercoes.sql` (e `06_tabelas_django_auth.sql` apenas após `python manage.py migrate`).

## Ligar quando o projeto Django estiver pronto

1. Configure o `.env` do Django para PostgreSQL (`POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`).
2. Crie a tabela `auth_user` com as migrações do Django:
   ```powershell
   python manage.py migrate
   ```
3. Reexecute o `setup_db.py` para aplicar `06_tabelas_django_auth.sql` e validar tudo (`T1`–`T14`):
   ```powershell
   python database/setup_db.py --host localhost --port 5432 --user postgres --password SUA_PASSWORD --db labcd --verify
   ```
