"""
Teste do script que copia o SQLite antigo para o PostgreSQL.
Só roda quando TEST_DATABASE_URL aponta para um PostgreSQL de testes.
"""

import pytest
from sqlalchemy import create_engine, text

from tests.conftest import TEST_DATABASE_URL

pytestmark = pytest.mark.skipif(
    not (TEST_DATABASE_URL or "").startswith("postgresql"),
    reason="defina TEST_DATABASE_URL com um PostgreSQL de testes",
)


def test_copia_sqlite_para_postgres(tmp_path):
    from app.database.init_db import init_db
    from scripts.migrar_sqlite_para_postgres import migrate

    source = create_engine(f"sqlite:///{(tmp_path / 'antigo.db').as_posix()}")
    init_db(source)
    with source.begin() as conn:
        conn.execute(text(
            "INSERT INTO users (id, name, email, password_hash, created_at) "
            "VALUES (7, 'Ana', 'a@a.com', 'x', '2026-08-10 23:33:07')"
        ))
        conn.execute(text(
            "INSERT INTO sensor_readings (id, humidity, created_at) "
            "VALUES (3, 41.5, '2026-08-10 22:00:00')"
        ))

    target = create_engine(TEST_DATABASE_URL)
    with target.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))

    copied = migrate(source, target)
    assert copied["users"] == 1 and copied["sensor_readings"] == 1

    with target.begin() as conn:
        assert conn.execute(text("SELECT email FROM users WHERE id = 7")).scalar() == "a@a.com"
        # horário salvo como UTC
        hour = conn.execute(text(
            "SELECT EXTRACT(HOUR FROM created_at AT TIME ZONE 'UTC') FROM users"
        )).scalar()
        assert int(hour) == 23
        # próximo id continua depois do maior id copiado
        new_id = conn.execute(text(
            "INSERT INTO users (name, email, password_hash) "
            "VALUES ('Bia', 'b@b.com', 'x') RETURNING id"
        )).scalar()
        assert new_id == 8

    # Rodar de novo sem --substituir não mistura dados
    with pytest.raises(SystemExit):
        migrate(source, target)
    migrate(source, target, replace=True)

    source.dispose()
    target.dispose()
