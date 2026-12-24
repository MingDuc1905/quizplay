"""retry one-off admin account insert

Revision ID: 667e8dc87f03
Revises: ef9d408ae2d4
Create Date: 2026-12-24 20:23:11.432870

"""
import os
import uuid
from datetime import datetime

import sqlalchemy as sa
from alembic import op
from passlib.hash import argon2

from classquiz.helpers.avatar import gzipped_user_avatar

# revision identifiers, used by Alembic.
revision = '667e8dc87f03'
down_revision = 'ef9d408ae2d4'
branch_labels = None
depends_on = None

ADMIN_EMAIL = "buiminhduc915@gmail.com"
ADMIN_USERNAME = "Ming1905"
ADMIN_CREATED_AT = datetime(2020, 1, 1)


def upgrade() -> None:
    conn = op.get_bind()
    # ef9d408ae2d4's insert didn't produce a row (ONE_OFF_ADMIN_PASSWORD
    # read as unset at that migration's actual runtime, for reasons this
    # print should reveal if it happens again) - retrying with the same
    # env var, now with visible diagnostics in the deploy's app logs.
    password = os.environ.get("ONE_OFF_ADMIN_PASSWORD")
    print(f"[one-off migration retry] ONE_OFF_ADMIN_PASSWORD is set: {bool(password)}")
    exists = conn.execute(
        sa.text("SELECT 1 FROM users WHERE email = :email"), {"email": ADMIN_EMAIL}
    ).first()
    print(f"[one-off migration retry] admin row already exists: {exists is not None}")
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
        print("[one-off migration retry] inserted admin row")


def downgrade() -> None:
    conn = op.get_bind()
    conn.execute(sa.text("DELETE FROM users WHERE email = :email"), {"email": ADMIN_EMAIL})
