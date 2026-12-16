"""
Copia os dados do SQLite antigo (irrigacao.db) para o PostgreSQL.

Uso (na pasta IrrigacaoBackend, com o Postgres do Docker rodando):
    python -m scripts.migrar_sqlite_para_postgres
    python -m scripts.migrar_sqlite_para_postgres --sqlite caminho/outro.db
    python -m scripts.migrar_sqlite_para_postgres --substituir

O destino é o DATABASE_URL do .env (precisa ser PostgreSQL).

O que faz:
1. Aplica as migrações do Alembic no Postgres (cria as tabelas)
2. Confere se o Postgres está sem usuários (para não misturar dados).
   Com --substituir, apaga o que existir no Postgres antes de copiar.
3. Copia todas as tabelas mantendo os mesmos ids
4. Acerta as sequências de id do Postgres (próximo id = maior id + 1)
5. Confere se a quantidade de linhas bate em todas as tabelas

O SQLite não é alterado.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import DateTime, create_engine, func, inspect, select, text
from sqlalchemy.engine import Engine

import app.models  # noqa: F401  (registra todas as tabelas)
from app.core.config import BASE_DIR, settings
from app.database.base import Base
from app.database.init_db import init_db

BATCH_SIZE = 1000


def _fix_value(column, value):
    # O SQLite guarda datas sem fuso; o backend sempre gravou em UTC.
    if (
        isinstance(value, datetime)
        and value.tzinfo is None
        and isinstance(column.type, DateTime)
        and column.type.timezone
    ):
        return value.replace(tzinfo=timezone.utc)
    return value


def _count(engine: Engine, table) -> int:
    with engine.connect() as conn:
        return conn.execute(select(func.count()).select_from(table)).scalar_one()


def migrate(source: Engine, target: Engine, replace: bool = False) -> dict[str, int]:
    if target.dialect.name != "postgresql":
        raise SystemExit(
            f"O destino precisa ser PostgreSQL (DATABASE_URL atual: {target.dialect.name})."
        )

    print("1) Aplicando migrações no PostgreSQL...")
    init_db(target)

    tables = Base.metadata.sorted_tables  # pais antes dos filhos (chaves estrangeiras)
    source_tables = set(inspect(source).get_table_names())

    users = Base.metadata.tables["users"]
    if _count(target, users) > 0 and not replace:
        raise SystemExit(
            "O PostgreSQL já tem usuários cadastrados. Para apagar tudo no Postgres "
            "e copiar de novo do SQLite, rode com --substituir."
        )

    print("2) Limpando tabelas do PostgreSQL...")
    with target.begin() as conn:
        names = ", ".join(f'"{t.name}"' for t in tables)
        conn.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))

    print("3) Copiando dados...")
    copied: dict[str, int] = {}
    with source.connect() as src, target.begin() as dst:
        for table in tables:
            if table.name not in source_tables:
                print(f"   - {table.name}: não existe no SQLite, pulando")
                copied[table.name] = 0
                continue

            source_cols = {c["name"] for c in inspect(source).get_columns(table.name)}
            columns = [c for c in table.columns if c.name in source_cols]
            missing = [c.name for c in table.columns if c.name not in source_cols]
            if missing:
                print(f"   - {table.name}: colunas novas sem dado no SQLite: {missing}")

            result = src.execute(select(*columns).order_by(table.c.id))
            total = 0
            while True:
                rows = result.fetchmany(BATCH_SIZE)
                if not rows:
                    break
                payload = [
                    {c.name: _fix_value(c, row[i]) for i, c in enumerate(columns)}
                    for row in rows
                ]
                dst.execute(table.insert(), payload)
                total += len(payload)
            copied[table.name] = total
            print(f"   - {table.name}: {total} linhas")

        print("4) Ajustando sequências de id...")
        for table in tables:
            if "id" not in table.c:
                continue
            dst.execute(
                text(
                    "SELECT setval(pg_get_serial_sequence(:t, 'id'), "
                    f'COALESCE((SELECT MAX(id) FROM "{table.name}"), 0) + 1, false)'
                ),
                {"t": table.name},
            )

    print("5) Conferindo...")
    problems = []
    for table in tables:
        expected = _count(source, table) if table.name in source_tables else 0
        got = _count(target, table)
        if expected != got:
            problems.append(f"{table.name}: SQLite={expected} Postgres={got}")
    if problems:
        raise SystemExit("Contagem diferente:\n  " + "\n  ".join(problems))

    print("Pronto! Todos os dados foram copiados para o PostgreSQL.")
    return copied


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument(
        "--sqlite",
        default=str(BASE_DIR / "irrigacao.db"),
        help="arquivo SQLite de origem (padrão: irrigacao.db)",
    )
    parser.add_argument(
        "--substituir",
        action="store_true",
        help="apaga os dados que já existem no PostgreSQL antes de copiar",
    )
    args = parser.parse_args(argv)

    sqlite_path = Path(args.sqlite)
    if not sqlite_path.exists():
        print(f"Arquivo não encontrado: {sqlite_path}")
        return 1

    source = create_engine(f"sqlite:///{sqlite_path.resolve().as_posix()}")
    target = create_engine(settings.DATABASE_URL)
    print(f"Origem:  {sqlite_path}")
    print(f"Destino: {target.url.render_as_string(hide_password=True)}")
    try:
        migrate(source, target, replace=args.substituir)
    finally:
        source.dispose()
        target.dispose()
    return 0


if __name__ == "__main__":
    sys.exit(main())
