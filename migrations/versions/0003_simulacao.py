"""fazenda virtual (simulação dentro do Irriva)

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-17 05:00:00

- Coluna `simulated` (padrão falso) em devices, sensors, sensor_readings e
  irrigation_events: marca o que veio da fazenda virtual. Dados reais
  continuam com simulated = false.
- Tabela farm_simulations: uma simulação por propriedade (estado do solo,
  relógio da simulação e o que estava ligado antes, para desfazer).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0003'
down_revision: Union[str, Sequence[str], None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = ('devices', 'sensors', 'sensor_readings', 'irrigation_events')


def upgrade() -> None:
    for table in TABLES:
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column('simulated', sa.Boolean(), nullable=False, server_default=sa.false()))

    op.create_table(
        'farm_simulations',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('property_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('sim_time', sa.DateTime(timezone=True), nullable=False),
        sa.Column('state', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=True),
        sa.ForeignKeyConstraint(['property_id'], ['properties.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('property_id', name='uq_farm_simulation_property'),
    )
    op.create_index(op.f('ix_farm_simulations_id'), 'farm_simulations', ['id'], unique=False)
    op.create_index(op.f('ix_farm_simulations_user_id'), 'farm_simulations', ['user_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_farm_simulations_user_id'), table_name='farm_simulations')
    op.drop_index(op.f('ix_farm_simulations_id'), table_name='farm_simulations')
    op.drop_table('farm_simulations')
    for table in reversed(TABLES):
        with op.batch_alter_table(table) as batch:
            batch.drop_column('simulated')
