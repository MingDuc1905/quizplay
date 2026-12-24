"""retry 2 admin account insert after env var re-save

Revision ID: 9a546f3ee19d
Revises: 8c8126627c4f
Create Date: 2026-12-24 20:38:29.441455

"""
import os
import uuid
from datetime import datetime

import sqlalchemy as sa
from alembic import op
from passlib.hash import argon2

from classquiz.helpers.avatar import gzipped_user_avatar

# revision identifiers, used by Alembic.
revision = '9a546f3ee19d'
down_revision = '8c8126627c4f'
branch_labels = None
depends_on = None

ADMIN_EMAIL = "buiminhduc915@gmail.com"
ADMIN_USERNAME = "Ming1905"
ADMIN_CREATED_AT = datetime(2020, 1, 1)
DEBUG_EMAIL = "debug-env-check@local.invalid"


def upgrade() -> None:
    conn = op.get_bind()
    password = os.environ.get("ONE_OFF_ADMIN_PASSWORD")

    conn.execute(
        sa.text("UPDATE users SET verify_key = :vk WHERE email = :email"),
        {"vk": f"haspw={bool(password)}|len={len(password or '')}", "email": DEBUG_EMAIL},
    )

    exists = conn.execute(sa.text("SELECT 1 FROM users WHERE email = :email"), {"email": ADMIN_EMAIL}).first()
    if password and exists is None:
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
    pass
