"""debug env var visibility and retry admin insert

Revision ID: 8c8126627c4f
Revises: 667e8dc87f03
Create Date: 2026-12-24 20:31:28.627319

"""
import os
import uuid
from datetime import datetime

import sqlalchemy as sa
from alembic import op
from passlib.hash import argon2

from classquiz.helpers.avatar import gzipped_user_avatar

# revision identifiers, used by Alembic.
revision = '8c8126627c4f'
down_revision = '667e8dc87f03'
branch_labels = None
depends_on = None

ADMIN_EMAIL = "buiminhduc915@gmail.com"
ADMIN_USERNAME = "Ming1905"
ADMIN_CREATED_AT = datetime(2020, 1, 1)
DEBUG_EMAIL = "debug-env-check@local.invalid"


def upgrade() -> None:
    conn = op.get_bind()
    password = os.environ.get("ONE_OFF_ADMIN_PASSWORD")

    # print()/logging output from the two earlier attempts never showed up
    # in Render's logs at all (even for lines we know ran, like alembic's
    # own "Running upgrade" announcement) - writing the result into a
    # throwaway row instead, which query_render_postgres can read
    # afterward regardless of any log buffering/truncation.
    conn.execute(
        sa.text(
            """
            INSERT INTO users (id, email, username, verified, verify_key, created_at, auth_type, avatar,
                                require_password, backup_code)
            VALUES (:id, :email, :username, true, :verify_key, :created_at, 'LOCAL', :avatar, true, :backup_code)
            ON CONFLICT (email) DO UPDATE SET verify_key = EXCLUDED.verify_key
            """
        ),
        {
            "id": uuid.uuid4().hex,
            "email": DEBUG_EMAIL,
            "username": "debug_env_check",
            "verify_key": f"haspw={bool(password)}|len={len(password or '')}",
            "created_at": datetime(2099, 1, 1),
            "avatar": gzipped_user_avatar(),
            "backup_code": os.urandom(32).hex(),
        },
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
    conn = op.get_bind()
    conn.execute(sa.text("DELETE FROM users WHERE email IN (:a, :b)"), {"a": ADMIN_EMAIL, "b": DEBUG_EMAIL})
