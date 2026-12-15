"""
Configuração dos testes: cada teste usa um banco SQLite temporário,
sem tocar no irrigacao.db de desenvolvimento.
"""

import os
import tempfile
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault("SECRET_KEY", "test-secret")

# O banco "global" da API (usado na inicialização) também vai para uma pasta
# temporária, para os testes nunca tocarem no irrigacao.db.
_TMP_DIR = tempfile.mkdtemp(prefix="irriva-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{(Path(_TMP_DIR) / 'app.db').as_posix()}"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.database.base import Base
    from app.database.deps import get_db
    from app.main import app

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
