"""add ai provider settings to users

Revision ID: 8652db6931fe
Revises: a312232b8b3f
Create Date: 2026-12-24 19:38:04.928639

"""
from alembic import op
import sqlalchemy as sa
import ormar


# revision identifiers, used by Alembic.
revision = '8652db6931fe'
down_revision = 'a312232b8b3f'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Autogenerate also wanted to drop ix_quiz_user_id - that's a comparison
    # artifact against a DB that hadn't run a312232b8b3f yet, not a real
    # change this migration should make; left out.
    op.add_column('users', sa.Column('ai_provider', sa.String(length=20), nullable=True))
    op.add_column('users', sa.Column('ai_model', sa.String(length=50), nullable=True))
    op.add_column('users', sa.Column('ai_api_key', sa.String(length=500), nullable=True))
    op.add_column(
        'users', sa.Column('uses_shared_ai_key', sa.Boolean(), nullable=False, server_default=sa.false())
    )


def downgrade() -> None:
    op.drop_column('users', 'uses_shared_ai_key')
    op.drop_column('users', 'ai_api_key')
    op.drop_column('users', 'ai_model')
    op.drop_column('users', 'ai_provider')
