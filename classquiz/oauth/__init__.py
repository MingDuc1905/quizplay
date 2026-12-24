#  This Source Code Form is subject to the terms of the Mozilla Public
#  License, v. 2.0. If a copy of the MPL was not distributed with this
#  file, You can obtain one at https://mozilla.org/MPL/2.0/.
from datetime import timedelta, datetime

from fastapi import APIRouter, Request, Response
from fastapi.security.utils import get_authorization_scheme_param
from jose import jws, jwt, JWTError, JWSError

from classquiz.auth import ACCESS_TOKEN_EXPIRE_MINUTES, create_access_token
from classquiz.db.models import UserSession
from classquiz.oauth import google, github, custom
from classquiz.config import settings

settings = settings()
_cookies_secure = settings.root_address.startswith("https://")

router = APIRouter()
router.include_router(google.router, prefix="/google")
router.include_router(github.router, prefix="/github")
router.include_router(custom.router, prefix="/custom")


def _rememberme_conditions_met(rememberme_cookie: str | None, bearer_token: str | None) -> bool:
    scheme, param = get_authorization_scheme_param(bearer_token)

    # if bearer token is none, we can just do the request, since you can't be signed in
    if scheme is None or param is None:
        return False
    # if rememberme token is none, we can just do the request, since you can't be signed in
    if rememberme_cookie is None:
        return False

    if scheme.lower() != "bearer":
        return False

    # Verifying the bearer
    try:
        jwt.decode(
            param, settings.secret_key, algorithms=["HS256"]
        )  # checking if the token is valid, throws error if not
        return False
    except JWTError:
        try:
            jws.verify(
                param, settings.secret_key, algorithms=["HS256"]
            )  # Verifying only the signature of the jwt, throws error if signature is invalid
        except JWSError:
            return False
    return True


class RememberMeMiddleware:
    """Pure ASGI middleware (not BaseHTTPMiddleware) that silently refreshes
    an expired access_token cookie from a valid rememberme_token.

    This was previously implemented with Starlette's @app.middleware("http")
    / BaseHTTPMiddleware, which wraps every request in an extra anyio task
    group. Under Starlette's TestClient that wrapping is known to race with
    other BaseHTTPMiddleware layers and randomly drop/duplicate requests
    (ormar.exceptions.NoMatch, anyio stream errors). A plain ASGI middleware
    has no such wrapping and does not have this issue."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope, receive=receive)
        rememberme_cookie = request.cookies.get("rememberme_token")
        bearer_token = request.cookies.get("access_token")

        if not _rememberme_conditions_met(rememberme_cookie, bearer_token):
            await self.app(scope, receive, send)
            return

        user_session: UserSession | None = (
            await UserSession.objects.filter(session_key=rememberme_cookie)
            .select_related(UserSession.user)
            .get_or_none()
        )
        if (user_session is None) or (user_session.user is None):
            await self.app(scope, receive, send)
            return

        access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        access_token = create_access_token(data={"sub": user_session.user.email}, expires_delta=access_token_expires)
        await user_session.update(last_seen=datetime.now())

        new_cookie = Response()
        new_cookie.set_cookie(
            key="access_token",
            value=f"Bearer {access_token}",
            httponly=True,
            samesite="lax",
            secure=_cookies_secure,
            max_age=60 * 60 * 24 * 365,
        )
        set_cookie_header = next(v for k, v in new_cookie.raw_headers if k == b"set-cookie")

        async def send_with_refreshed_cookie(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.append((b"set-cookie", set_cookie_header))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_refreshed_cookie)
