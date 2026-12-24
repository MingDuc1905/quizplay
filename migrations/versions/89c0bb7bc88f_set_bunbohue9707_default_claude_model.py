"""set bunbohue9707 default claude model

Revision ID: 89c0bb7bc88f
Revises: a9c2517b27f9
Create Date: 2026-12-25 01:28:32.293843

"""
import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = '89c0bb7bc88f'
down_revision = 'a9c2517b27f9'
branch_labels = None
depends_on = None

USER_EMAIL = "bunbohue9707@gmail.com"


def upgrade() -> None:
    conn = op.get_bind()
    conn.execute(
        sa.text("UPDATE users SET ai_provider = 'claude', ai_model = 'claude-haiku-5-5' WHERE email = :email"),
        {"email": USER_EMAIL},
    )


def downgrade() -> None:
    conn = op.get_bind()
    conn.execute(
        sa.text("UPDATE users SET ai_provider = 'gemini', ai_model = NULL WHERE email = :email"),
        {"email": USER_EMAIL},
    )
