#  This Source Code Form is subject to the terms of the Mozilla Public
#  License, v. 2.0. If a copy of the MPL was not distributed with this
#  file, You can obtain one at https://mozilla.org/MPL/2.0/.
import os
import urllib.parse

import pyotp
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from classquiz.auth import get_current_user, verify_password_async
from classquiz.cache import clear_cache_for_account
from classquiz.config import redis
from classquiz.db.models import User

router = APIRouter()

PENDING_TOTP_EXPIRE_SECONDS = 600


class ReauthData(BaseModel):
    password: str | None = None
    totp_code: str | None = None


async def _require_reauth(user: User, data: ReauthData) -> None:
    """Re-check the user's identity before a security-weakening change
    (disabling 2FA, turning off the password requirement, or reissuing the
    backup code) - a stolen session cookie alone must not be enough."""
    if user.password is not None:
        if data.password is None or not await verify_password_async(data.password, user.password):
            raise HTTPException(status_code=401, detail="Incorrect password")
    elif user.totp_secret is not None:
        if data.totp_code is None or not pyotp.TOTP(user.totp_secret).verify(data.totp_code):
            raise HTTPException(status_code=401, detail="Incorrect TOTP code")
    # Neither a password nor TOTP is set - nothing to re-check against.


class GetBackupCodeResponse(BaseModel):
    code: str


@router.get("/backup_code", response_model=GetBackupCodeResponse)
async def get_backup_code(user: User = Depends(get_current_user)):
    return GetBackupCodeResponse(code=user.backup_code)


@router.post("/backup_code/regenerate", response_model=GetBackupCodeResponse)
async def regenerate_backup_code(data: ReauthData, user: User = Depends(get_current_user)):
    user = await User.objects.get(id=user.id)
    await _require_reauth(user, data)
    backup_code = os.urandom(32).hex()
    user.backup_code = backup_code
    await user.update()
    await clear_cache_for_account(user)
    return GetBackupCodeResponse(code=backup_code)


class SetRequirePassword(BaseModel):
    require_password: bool


class SetRequirePasswordRequest(SetRequirePassword, ReauthData):
    pass


@router.post("/require_password", response_model=SetRequirePassword)
async def set_require_password(data: SetRequirePasswordRequest, user: User = Depends(get_current_user)):
    user = await User.objects.get(id=user.id)
    if data.require_password is False:
        await _require_reauth(user, data)
    user.require_password = data.require_password
    await user.update()
    await clear_cache_for_account(user)
    return SetRequirePassword(require_password=data.require_password)


class SetTotpUpResponse(BaseModel):
    url: str
    secret: str


@router.post("/totp", response_model=SetTotpUpResponse)
async def set_totp_up(user: User = Depends(get_current_user)):
    # Not committed to the user yet - the secret only becomes active once
    # /totp/confirm proves the user actually scanned it, so closing the tab
    # before confirming can't lock them out of their own account.
    secret = pyotp.random_base32()
    await redis.set(f"pending_totp:{user.id}", secret, ex=PENDING_TOTP_EXPIRE_SECONDS)
    url = pyotp.totp.TOTP(secret).provisioning_uri(name=urllib.parse.quote(user.username), issuer_name="QuizPlay")
    return SetTotpUpResponse(url=url, secret=secret)


class ConfirmTotpRequest(BaseModel):
    totp_code: str


@router.post("/totp/confirm")
async def confirm_totp_up(data: ConfirmTotpRequest, user: User = Depends(get_current_user)):
    secret = await redis.get(f"pending_totp:{user.id}")
    if secret is None:
        raise HTTPException(status_code=400, detail="No pending 2FA setup, or it expired - start again")
    if not pyotp.TOTP(secret).verify(data.totp_code):
        raise HTTPException(status_code=401, detail="Incorrect TOTP code")
    user = await User.objects.get(id=user.id)
    user.totp_secret = secret
    await user.update()
    await redis.delete(f"pending_totp:{user.id}")
    await clear_cache_for_account(user)
    return {"activated": True}


class GetTotpStatusResponse(BaseModel):
    activated: bool


@router.get("/totp", response_model=GetTotpStatusResponse)
async def get_totp_status(user: User = Depends(get_current_user)):
    user = await User.objects.get(id=user.id)
    if user.totp_secret is None:
        return GetTotpStatusResponse(activated=False)
    else:
        return GetTotpStatusResponse(activated=True)


@router.delete("/totp")
async def disable_totp(data: ReauthData, user: User = Depends(get_current_user)):
    user = await User.objects.get(id=user.id)
    await _require_reauth(user, data)
    user.totp_secret = None
    await user.update()
    await clear_cache_for_account(user)
