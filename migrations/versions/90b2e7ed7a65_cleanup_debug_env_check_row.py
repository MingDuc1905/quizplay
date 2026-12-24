"""cleanup debug env-check row

Revision ID: 90b2e7ed7a65
Revises: 89c0bb7bc88f
Create Date: 2026-12-25 02:22:34.627878

"""
import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = '90b2e7ed7a65'
down_revision = '89c0bb7bc88f'
branch_labels = None
depends_on = None

DEBUG_EMAIL = "debug-env-check@local.invalid"


def upgrade() -> None:
    conn = op.get_bind()
    conn.execute(sa.text("DELETE FROM users WHERE email = :email"), {"email": DEBUG_EMAIL})


def downgrade() -> None:
    pass
