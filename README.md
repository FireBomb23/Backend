# LabCD Django API

Backend REST para a aplicação Flutter, com Django REST Framework e autenticação por token.

## Setup local

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Para desenvolvimento, defina DATABASE_URL=sqlite:///db.sqlite3 no .env
python manage.py makemigrations api
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

O cliente envia `Authorization: Token <token>`. `POST /api/auth/login/` aceita
`email` e `password`; `POST /api/auth/login-omd/` aceita `omd` e `pin`.
`POST /api/auth/logout/` invalida o token atual e `GET /api/auth/current-user/`
devolve a sessão compatível com `Session` do Flutter.

## Endpoints

- `GET /api/bootstrap/` devolve `clinicas`, `medicos`, `colaboradores`, `grupos`,
  `etapas`, `tipos`, `pedidosTrabalho`, `trabalhos`, `materiais`, `solicitacoes`,
  `notificacoes`, `notas`, `mensagens` e `ficheiros`.
- `GET /api/dashboard/` devolve contagens resumidas para o dashboard autenticado.
- Recursos CRUD estão disponíveis em `/api/clinicas/`, `/api/medicos/`,
  `/api/pedidos-trabalho/`, `/api/trabalhos/`, `/api/mensagens/`,
  `/api/notificacoes/`, `/api/ficheiros/` e restantes coleções.
- Ações adicionais: `POST /api/pedidos-trabalho/{id}/accept/`,
  `POST /api/pedidos-trabalho/{id}/reject/`, `POST /api/solicitacoes/{id}/decide/`,
  `POST /api/notificacoes/{id}/mark_read/` e `GET /api/ficheiros/{id}/download/`.

Os JSONs usam os nomes camelCase dos modelos Flutter. STL aceita apenas `.stl`,
com limite de 100 MB; os metadados incluem `tamanhoKb`, `criadoEm` e `downloadUrl`.

## PostgreSQL, CORS e produção

Preencha `POSTGRES_*` em `.env`; a configuração usa PostgreSQL por defeito.
Para desenvolvimento sem PostgreSQL, defina `DATABASE_URL=sqlite:///db.sqlite3`.
Defina `CORS_ALLOWED_ORIGINS` com origens explícitas (separadas por vírgula).
Em produção use uma chave secreta forte, `DJANGO_DEBUG=False`, hosts explícitos,
HTTPS, armazenamento de media privado/protegido e não use os PINs de demonstração
em texto simples. Tokens devem ser guardados no secure storage do Flutter.
