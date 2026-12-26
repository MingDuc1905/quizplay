"""grant shared ai key to buiminhduc915 account

Revision ID: 5f15dd1027d1
Revises: 90b2e7ed7a65
Create Date: 2026-12-26 12:56:24.527120

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '5f15dd1027d1'
down_revision = '90b2e7ed7a65'
branch_labels = None
depends_on = None

# The only two accounts allowed to use the shared FreeLLMApi key (see
# classquiz/routers/generate.py's _resolve_ai_credentials) - bunbohue9707 was
# already granted this in an earlier migration; this adds the owner's own
# second account. Anyone else keeps bringing their own API key.
SHARED_KEY_EMAIL = "buiminhduc915@gmail.com"


def upgrade() -> None:
    conn = op.get_bind()
    conn.execute(
        sa.text("UPDATE users SET uses_shared_ai_key = true WHERE email = :email"),
        {"email": SHARED_KEY_EMAIL},
    )


def downgrade() -> None:
    conn = op.get_bind()
    conn.execute(
        sa.text("UPDATE users SET uses_shared_ai_key = false WHERE email = :email"),
        {"email": SHARED_KEY_EMAIL},
    )
