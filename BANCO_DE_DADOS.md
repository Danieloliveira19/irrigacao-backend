# Banco de dados: PostgreSQL no Docker

A API usa PostgreSQL rodando em um container Docker no seu computador.
O SQLite (`irrigacao.db`) não é mais usado pela API, mas o arquivo continua
na pasta como cópia de segurança.

## Primeira vez

Todos os comandos são no PowerShell, dentro da pasta `IrrigacaoBackend`.

1. Instale o [Docker Desktop](https://www.docker.com/products/docker-desktop/)
   e deixe ele aberto (ícone da baleia "Running").
2. Ative o ambiente virtual e instale o driver do Postgres:
   ```powershell
   .\venv\Scripts\activate
   pip install -r requirements-dev.txt
   ```
3. Confira se o `.env` tem o bloco do banco (copie de `.env.example`):
   `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_PORT` e
   `DATABASE_URL`.
4. Suba o banco e espere ficar `healthy`:
   ```powershell
   docker compose up -d
   docker compose ps
   ```
5. Copie os dados do SQLite antigo para o Postgres (só uma vez):
   ```powershell
   python -m scripts.migrar_sqlite_para_postgres
   ```
   O script cria as tabelas, copia tudo mantendo os mesmos ids e confere as
   contagens. O `irrigacao.db` não é alterado. Se precisar copiar de novo por
   cima, use `--substituir` (apaga o que estiver no Postgres).
6. Rode a API normalmente:
   ```powershell
   uvicorn app.main:app --reload
   ```

## Dia a dia

- Ligar o banco: `docker compose up -d` (com `restart: unless-stopped` ele
  volta sozinho quando o Docker Desktop abre).
- Desligar: `docker compose down`. Os dados ficam salvos no volume
  `irriva-pgdata`.
- Apagar o banco inteiro: `docker compose down -v` (cuidado, perde tudo).

## Migrações (Alembic)

A API aplica as migrações pendentes sozinha ao iniciar. Depois de mudar um
model:

```powershell
alembic revision --autogenerate -m "descreva a mudança"
alembic upgrade head
```

Revise o arquivo gerado em `migrations/versions/` antes de commitar.

## Testes

```powershell
pytest                                   # rápido, usa SQLite temporário
$env:TEST_DATABASE_URL="postgresql+psycopg://irriva:irriva@localhost:5432/irriva_test"
pytest                                   # mesmos testes no PostgreSQL
Remove-Item Env:TEST_DATABASE_URL
```

O banco `irriva_test` é criado junto com o container e é apagado a cada
teste. Nunca aponte `TEST_DATABASE_URL` para o banco `irriva`.

## Ver os dados

- Terminal: `docker exec -it irriva-postgres psql -U irriva -d irriva`
  (`\dt` lista as tabelas, `\q` sai).
- Programa visual: DBeaver ou pgAdmin, conectando em `localhost`, porta
  `5432`, usuário/senha/banco do `.env`.

## Problemas comuns

- **Porta 5432 ocupada** (já existe um PostgreSQL instalado no Windows):
  troque `POSTGRES_PORT=5433` no `.env` e a porta no `DATABASE_URL`
  (`...@localhost:5433/irriva`), depois `docker compose up -d`.
- **Mudei usuário/senha no `.env` e não conecta**: o Postgres só lê esses
  valores na primeira subida. Rode `docker compose down -v` (apaga os dados)
  e suba de novo, ou mantenha os valores antigos.
- **`connection refused`**: o Docker Desktop está fechado ou o container
  não subiu (`docker compose ps`, `docker compose logs db`).
