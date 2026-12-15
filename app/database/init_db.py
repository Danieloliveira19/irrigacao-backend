"""
Prepara o banco de dados na inicialização da API.

- Banco novo (vazio): aplica todas as migrações do Alembic.
- Banco já controlado pelo Alembic: aplica as migrações pendentes.
- Banco antigo, criado antes do Alembic (create_all): cria as tabelas e
  colunas que faltam, libera colunas que passaram a aceitar nulo e marca
  o banco como atualizado (stamp). Os dados existentes são mantidos.
"""

from __future__ import annotations

from pathlib import Path

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import inspect
from sqlalchemy.engine import Engine

import app.models  # noqa: F401
from app.database.base import Base
from app.database.schema_sync import add_missing_columns

BACKEND_DIR = Path(__file__).resolve().parents[2]

# Colunas que eram NOT NULL antes do Alembic e hoje aceitam nulo.
_NOW_NULLABLE = {
    "sensor_readings": [("user_plant_id", sa.Integer()), ("humidity", sa.Float())],
}


def alembic_config(engine: Engine) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.set_main_option(
        "sqlalchemy.url", engine.url.render_as_string(hide_password=False)
    )
    cfg.attributes["configure_logger"] = False
    return cfg


def _relax_not_null(engine: Engine) -> None:
    inspector = inspect(engine)
    with engine.begin() as conn:
        op = Operations(MigrationContext.configure(conn))
        for table, columns in _NOW_NULLABLE.items():
            if table not in inspector.get_table_names():
                continue
            current = {c["name"]: c for c in inspector.get_columns(table)}
            pending = [
                (name, type_)
                for name, type_ in columns
                if name in current and not current[name]["nullable"]
            ]
            if not pending:
                continue
            with op.batch_alter_table(table) as batch:
                for name, type_ in pending:
                    batch.alter_column(name, existing_type=type_, nullable=True)


def _add_missing_indexes_and_fks(engine: Engine) -> None:
    """
    Colunas adicionadas por ALTER TABLE não ganham índice nem chave
    estrangeira. Compara o banco com os models e cria o que faltar.
    """
    from collections import defaultdict

    from alembic.autogenerate import compare_metadata

    with engine.begin() as conn:
        ctx = MigrationContext.configure(conn, opts={"render_as_batch": True})
        diffs = compare_metadata(ctx, Base.metadata)
        op = Operations(ctx)

        fks = defaultdict(list)
        for diff in diffs:
            if not isinstance(diff, tuple):
                continue
            kind = diff[0]
            if kind == "add_index":
                index = diff[1]
                op.create_index(
                    index.name,
                    index.table.name,
                    [c.name for c in index.columns],
                    unique=index.unique,
                )
            elif kind == "add_fk":
                fks[diff[1].table.name].append(diff[1])

        for table, constraints in fks.items():
            with op.batch_alter_table(table) as batch:
                for fk in constraints:
                    batch.create_foreign_key(
                        f"fk_{table}_{fk.column_keys[0]}",
                        fk.referred_table.name,
                        fk.column_keys,
                        [e.column.name for e in fk.elements],
                    )


def init_db(engine: Engine) -> str:
    """Retorna o que foi feito: 'upgraded' ou 'legacy-stamped'."""
    cfg = alembic_config(engine)
    tables = set(inspect(engine).get_table_names())

    if "alembic_version" not in tables and "users" in tables:
        Base.metadata.create_all(bind=engine)
        add_missing_columns(engine, Base.metadata)
        _relax_not_null(engine)
        _add_missing_indexes_and_fks(engine)
        with engine.begin() as conn:
            cfg.attributes["connection"] = conn
            command.stamp(cfg, "head")
        return "legacy-stamped"

    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
    return "upgraded"
