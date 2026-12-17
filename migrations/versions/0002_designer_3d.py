"""projetos do Irriva Designer 3D

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-17 03:30:00

Tabelas novas, nada existente é alterado:
- designer_projects: projeto do editor 3D (JSON) com controle de revisão
- designer_links: objeto do projeto 3D -> registro publicado no Irriva
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0002'
down_revision: Union[str, Sequence[str], None] = '0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'designer_projects',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('schema_version', sa.Integer(), nullable=False),
        sa.Column('data', sa.JSON(), nullable=False),
        sa.Column('revision', sa.Integer(), nullable=False),
        sa.Column('property_id', sa.Integer(), nullable=True),
        sa.Column('published_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('published_revision', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.ForeignKeyConstraint(['property_id'], ['properties.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('designer_projects', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_designer_projects_id'), ['id'], unique=False)
        batch_op.create_index(batch_op.f('ix_designer_projects_user_id'), ['user_id'], unique=False)

    op.create_table(
        'designer_links',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('project_id', sa.Integer(), nullable=False),
        sa.Column('entity_key', sa.String(), nullable=False),
        sa.Column('target_type', sa.String(), nullable=False),
        sa.Column('target_id', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=True),
        sa.ForeignKeyConstraint(['project_id'], ['designer_projects.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project_id', 'entity_key', 'target_type', name='uq_designer_link'),
    )
    with op.batch_alter_table('designer_links', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_designer_links_id'), ['id'], unique=False)
        batch_op.create_index(batch_op.f('ix_designer_links_project_id'), ['project_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('designer_links', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_designer_links_project_id'))
        batch_op.drop_index(batch_op.f('ix_designer_links_id'))
    op.drop_table('designer_links')
    with op.batch_alter_table('designer_projects', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_designer_projects_user_id'))
        batch_op.drop_index(batch_op.f('ix_designer_projects_id'))
    op.drop_table('designer_projects')
