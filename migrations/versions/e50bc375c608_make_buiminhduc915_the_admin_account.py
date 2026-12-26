"""make buiminhduc915 the admin account

Revision ID: e50bc375c608
Revises: 5f15dd1027d1
Create Date: 2026-12-26 13:20:09.644583

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'e50bc375c608'
down_revision = '5f15dd1027d1'
branch_labels = None
depends_on = None

# get_admin_user (classquiz/auth.py) picks the single oldest-created row in
# `users` as the admin - no explicit is_admin column exists. Backdating this
# account to just before the current oldest row makes it the new admin
# without the "Joined on <date>" on its public profile (frontend/src/routes/
# user/[user_id]/+page.svelte) jumping to some arbitrary-looking past date.
ADMIN_EMAIL = "buiminhduc915@gmail.com"


def upgrade() -> None:
    conn = op.get_bind()
    conn.execute(
        sa.text(
            """
            UPDATE users
            SET created_at = (SELECT MIN(created_at) FROM users) - INTERVAL '1 second'
            WHERE email = :email
            """
        ),
        {"email": ADMIN_EMAIL},
    )


def downgrade() -> None:
    # The account's real registration date isn't recoverable here - this
    # only undoes the admin handoff itself, by moving it back after every
    # other account rather than restoring the exact original timestamp.
    conn = op.get_bind()
    conn.execute(
        sa.text(
            "UPDATE users SET created_at = now() WHERE email = :email"
        ),
        {"email": ADMIN_EMAIL},
    )
