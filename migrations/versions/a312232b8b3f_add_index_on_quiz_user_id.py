"""add index on quiz.user_id

Revision ID: a312232b8b3f
Revises: 7afe98d04169
Create Date: 2026-12-24 17:42:53.611514

"""
from alembic import op
import sqlalchemy as sa
import ormar


# revision identifiers, used by Alembic.
revision = 'a312232b8b3f'
down_revision = '7afe98d04169'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(op.f("ix_quiz_user_id"), "quiz", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_quiz_user_id"), table_name="quiz")
