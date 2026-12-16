"""
Prepara o banco de dados na inicialização da API.

Aplica as migrações pendentes do Alembic (alembic upgrade head). Em um banco
novo e vazio isso cria todas as tabelas; em um banco existente, só aplica o
que falta. Os dados existentes são mantidos.
"""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy.engine import Engine

BACKEND_DIR = Path(__file__).resolve().parents[2]


def alembic_config(engine: Engine) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    # "%" precisa ser escapado no ConfigParser (senhas com % na URL)
    cfg.set_main_option(
        "sqlalchemy.url",
        engine.url.render_as_string(hide_password=False).replace("%", "%%"),
    )
    cfg.attributes["configure_logger"] = False
    return cfg


def init_db(engine: Engine) -> None:
    cfg = alembic_config(engine)
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
