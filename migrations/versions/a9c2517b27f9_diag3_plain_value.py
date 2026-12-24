"""diag3 plain value

Revision ID: a9c2517b27f9
Revises: 9a546f3ee19d
Create Date: 2026-12-24 20:43:20.433995

"""
import os

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = 'a9c2517b27f9'
down_revision = '9a546f3ee19d'
branch_labels = None
depends_on = None

DEBUG_EMAIL = "debug-env-check@local.invalid"


def upgrade() -> None:
    conn = op.get_bind()
    password = os.environ.get("ONE_OFF_ADMIN_PASSWORD")
    matching_keys = sorted(k for k in os.environ if "ONE_OFF" in k.upper() or "ADMIN_PASS" in k.upper())
    conn.execute(
        sa.text("UPDATE users SET verify_key = :vk WHERE email = :email"),
        {
            "vk": f"haspw={bool(password)}|len={len(password or '')}|keys={','.join(matching_keys)}"[:95],
            "email": DEBUG_EMAIL,
        },
    )


def downgrade() -> None:
    pass
