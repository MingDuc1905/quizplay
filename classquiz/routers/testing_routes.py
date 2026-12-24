#  This Source Code Form is subject to the terms of the Mozilla Public
#  License, v. 2.0. If a copy of the MPL was not distributed with this
#  file, You can obtain one at https://mozilla.org/MPL/2.0/.

from fastapi import APIRouter, HTTPException
from classquiz.cache import clear_cache_for_account
from classquiz.db.models import User
from classquiz.config import settings

settings = settings()

router = APIRouter()


@router.get("/user/{email}")
async def get_user_by_email(email: str, secret_key: str) -> User:
    if secret_key == settings.secret_key:
        return await User.objects.filter(email=email).get()


@router.post("/user/{email}/set-totp")
async def set_user_totp_secret(email: str, secret_key: str, totp_secret: str, require_password: bool = True):
    """Test-only: gives a test user a TOTP secret without going through the
    real 2FA setup flow, so login.py's step-2 TOTP handling can be
    exercised directly. Gated the same way as get_user_by_email."""
    if secret_key != settings.secret_key:
        raise HTTPException(status_code=404)
    user = await User.objects.filter(email=email).get()
    user.totp_secret = totp_secret
    user.require_password = require_password
    await user.update()
    await clear_cache_for_account(user)
    return {"ok": True}


@router.post("/user/{email}/set-shared-ai-key")
async def set_user_shared_ai_key(email: str, secret_key: str, enabled: bool):
    """Test-only: flips uses_shared_ai_key without needing to actually be
    the real admin account, so the shared-key code path in
    routers/generate.py can be exercised in isolation. Gated the same way
    as get_user_by_email."""
    if secret_key != settings.secret_key:
        raise HTTPException(status_code=404)
    user = await User.objects.filter(email=email).get()
    user.uses_shared_ai_key = enabled
    await user.update()
    await clear_cache_for_account(user)
    return {"ok": True}
