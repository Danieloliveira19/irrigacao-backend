"""
Adiciona colunas novas em tabelas que já existem (somente SQLite).

O create_all do SQLAlchemy cria tabelas novas, mas não altera tabelas
existentes. Enquanto o projeto não tem Alembic, este helper faz
ALTER TABLE ... ADD COLUMN para colunas nulas que ainda não existem no banco
de desenvolvimento (irrigacao.db). Quando o Alembic entrar, ele substitui isto.
"""

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine


def add_missing_columns(engine: Engine, metadata) -> list[str]:
    if engine.dialect.name != "sqlite":
        return []

    added: list[str] = []
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())

    with engine.begin() as conn:
        for table in metadata.sorted_tables:
            if table.name not in existing_tables:
                continue

            existing = {col["name"] for col in inspector.get_columns(table.name)}

            for column in table.columns:
                if column.name in existing:
                    continue
                if not column.nullable:
                    # Coluna obrigatória nova precisa de migração de verdade.
                    continue
                col_type = column.type.compile(dialect=engine.dialect)
                conn.execute(
                    text(
                        f'ALTER TABLE "{table.name}" '
                        f'ADD COLUMN "{column.name}" {col_type}'
                    )
                )
                added.append(f"{table.name}.{column.name}")

    return added
