"""one-off: create admin account and grant shared gemini key

Revision ID: ef9d408ae2d4
Revises: 8652db6931fe
Create Date: 2026-12-24 20:13:21.514945

"""
import os
import uuid
from datetime import datetime

import sqlalchemy as sa
from alembic import op
from passlib.hash import argon2

from classquiz.helpers.avatar import gzipped_user_avatar

# revision identifiers, used by Alembic.
revision = 'ef9d408ae2d4'
down_revision = '8652db6931fe'
branch_labels = None
depends_on = None

SHARED_KEY_USER_EMAIL = "bunbohue9707@gmail.com"
ADMIN_EMAIL = "buiminhduc915@gmail.com"
ADMIN_USERNAME = "Ming1905"
# get_admin_user treats the earliest-created user as admin - earlier than
# any account that already exists, so this one becomes it regardless of
# when the migration actually runs.
ADMIN_CREATED_AT = datetime(2020, 1, 1)


def upgrade() -> None:
    conn = op.get_bind()

    conn.execute(
        sa.text("UPDATE users SET ai_provider = 'gemini', uses_shared_ai_key = true WHERE email = :email"),
        {"email": SHARED_KEY_USER_EMAIL},
    )

    # The plaintext password is read from an env var set only for this one
    # deploy (never committed to git, never logged) - set
    # ONE_OFF_ADMIN_PASSWORD on the backend service before pushing this,
    # and remove it again once the deploy that ran this migration is live.
    password = os.environ.get("ONE_OFF_ADMIN_PASSWORD")
    if password:
        conn.execute(
            sa.text(
                """
                INSERT INTO users
                    (id, email, username, password, verified, verify_key, created_at,
                     auth_type, avatar, require_password, backup_code, ai_provider, uses_shared_ai_key)
                VALUES
                    (:id, :email, :username, :password, true, :verify_key, :created_at,
                     'LOCAL', :avatar, true, :backup_code, 'gemini', true)
                ON CONFLICT (email) DO NOTHING
                """
            ),
            {
                "id": uuid.uuid4().hex,
                "email": ADMIN_EMAIL,
                "username": ADMIN_USERNAME,
                "password": argon2.hash(password),
                "verify_key": uuid.uuid4().hex,
                "created_at": ADMIN_CREATED_AT,
                "avatar": gzipped_user_avatar(),
                "backup_code": os.urandom(32).hex(),
            },
        )


def downgrade() -> None:
    conn = op.get_bind()
    conn.execute(sa.text("DELETE FROM users WHERE email = :email"), {"email": ADMIN_EMAIL})
    conn.execute(
        sa.text("UPDATE users SET uses_shared_ai_key = false WHERE email = :email"),
        {"email": SHARED_KEY_USER_EMAIL},
    )
