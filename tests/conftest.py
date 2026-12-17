"""
Configuração dos testes.

Por padrão cada teste usa um banco SQLite temporário (rápido, sem Docker).

Para rodar os mesmos testes no PostgreSQL, defina TEST_DATABASE_URL apontando
para um banco SÓ DE TESTES (ele é apagado a cada teste):

    TEST_DATABASE_URL=postgresql+psycopg://irriva:irriva@localhost:5432/irriva_test

Nunca aponte TEST_DATABASE_URL para o banco de desenvolvimento.
"""

import os
import tempfile
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("SIMULATOR_TICK_SECONDS", "0")

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")

if TEST_DATABASE_URL:
    # PostgreSQL: a API e os testes usam o mesmo banco de testes.
    os.environ["DATABASE_URL"] = TEST_DATABASE_URL
else:
    # SQLite: o banco "global" da API (usado na inicialização) vai para uma
    # pasta temporária, para os testes nunca tocarem no irrigacao.db.
    _TMP_DIR = tempfile.mkdtemp(prefix="irriva-tests-")
    os.environ["DATABASE_URL"] = f"sqlite:///{(Path(_TMP_DIR) / 'app.db').as_posix()}"


def _reset_postgres(engine) -> None:
    """Apaga tudo e recria o banco de testes pelas migrações do Alembic."""
    from alembic import command
    from sqlalchemy import text

    from app.database.init_db import alembic_config

    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    cfg = alembic_config(engine)
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")


@pytest.fixture()
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.database.base import Base
    from app.database.deps import get_db
    from app.main import app

    if TEST_DATABASE_URL:
        from app.database.database import engine

        _reset_postgres(engine)
    else:
        engine = create_engine(
            f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
            connect_args={"check_same_thread": False},
        )
        Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    if not TEST_DATABASE_URL:
        engine.dispose()


def register(client, email="ana@teste.com", name="Ana"):
    r = client.post(
        "/auth/register",
        json={"name": name, "email": email, "password": "segredo123"},
    )
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    me = client.get("/auth/me", headers=headers).json()
    return me["id"], headers
