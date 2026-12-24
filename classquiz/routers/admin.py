#  This Source Code Form is subject to the terms of the Mozilla Public
#  License, v. 2.0. If a copy of the MPL was not distributed with this
#  file, You can obtain one at https://mozilla.org/MPL/2.0/.
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from classquiz.auth import get_admin_user
from classquiz.cache import clear_cache_for_account
from classquiz.db.models import User

router = APIRouter()


@router.delete("/user/id")
async def delete_user_by_id(user_id: UUID, user: User = Depends(get_admin_user)):
    return {"deleted": await User.objects.delete(id=user_id)}


@router.delete("/user/username")
async def delete_user_by_username(username: str, user: User = Depends(get_admin_user)):
    return {"deleted": await User.objects.delete(username=username)}


@router.delete("/user/email")
async def delete_user_by_email(email: str, user: User = Depends(get_admin_user)):
    return {"deleted": await User.objects.delete(email=email)}


@router.put("/user/shared-ai-key")
async def set_shared_ai_key_access(email: str, enabled: bool, admin: User = Depends(get_admin_user)):
    """Grants (or revokes) one specific account use of the server's own AI
    provider key, instead of needing to bring their own - meant for a
    single person the admin names by email, never turned on broadly."""
    target = await User.objects.get_or_none(email=email)
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    target.uses_shared_ai_key = enabled
    await target.update()
    await clear_cache_for_account(target)
    return {"email": target.email, "uses_shared_ai_key": target.uses_shared_ai_key}
