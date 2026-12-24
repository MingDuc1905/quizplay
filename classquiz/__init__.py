#  This Source Code Form is subject to the terms of the Mozilla Public
#  License, v. 2.0. If a copy of the MPL was not distributed with this
#  file, You can obtain one at https://mozilla.org/MPL/2.0/.
import asyncio
import hmac
import os
import sys

import sentry_sdk
from fastapi import FastAPI
from sentry_sdk.integrations.redis import RedisIntegration
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from socketio import ASGIApp
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.sessions import SessionMiddleware

from classquiz.config import settings, redis
from classquiz.db import database
from classquiz.limiter import limiter
from datetime import timedelta

from classquiz.oauth import RememberMeMiddleware
from classquiz.routers import (
    users,
    quiz,
    utils,
    stats,
    storage,
    search,
    testing_routes,
    editor,
    live,
    eximport,
    login,
    sitemap,
    remote,
    community,
    avatar,
    results,
    admin,
    box_controller,
    generate,
)
from classquiz.socket_server import sio
from classquiz.helpers import meilisearch_init, telemetry_ping, bg_tasks
from scheduler.asyncio import Scheduler

settings = settings()
if settings.sentry_dsn:
    sentry_sdk.init(dsn=settings.sentry_dsn, integrations=[RedisIntegration()])
app = FastAPI(redoc_url="", docs_url="/api/docs")
app.state.database = database
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


class SentryExceptionMiddleware:
    """Pure ASGI middleware, not BaseHTTPMiddleware (see RememberMeMiddleware
    for why): reports unhandled exceptions to Sentry, then re-raises."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        try:
            await self.app(scope, receive, send)
        except Exception as e:
            with sentry_sdk.push_scope() as scope_:
                scope_.set_context("request", {"path": scope.get("path")})
                sentry_sdk.capture_exception(e)
            raise e


class SecurityHeadersMiddleware:
    """Pure ASGI middleware adding response headers browsers otherwise have
    no default for: clickjacking, MIME-sniffing and referrer leakage."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_security_headers(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.append((b"x-content-type-options", b"nosniff"))
                headers.append((b"x-frame-options", b"DENY"))
                headers.append((b"referrer-policy", b"strict-origin-when-cross-origin"))
                headers.append((b"permissions-policy", b"geolocation=(), microphone=(), camera=()"))
                if settings.root_address.startswith("https://"):
                    headers.append((b"strict-transport-security", b"max-age=63072000; includeSubDomains"))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_security_headers)


class InternalOnlyMiddleware:
    """Pure ASGI middleware rejecting any request that didn't come through the
    frontend's reverse proxy, so the backend's own public URL can't be used
    directly. The proxy (frontend/custom-server.js) attaches a shared secret
    header on every request it forwards; anything else gets 403.

    A few paths must stay reachable without that header: "/" (Render's own
    health check hits the backend's URL directly) and the OAuth login/auth
    routes (Google/GitHub/custom redirect the browser straight to the
    backend's registered callback URL, bypassing the proxy entirely).

    If INTERNAL_PROXY_SECRET isn't set (local dev, tests), this is a no-op.
    """

    EXEMPT_PREFIXES = ("/api/v1/users/oauth/",)

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not settings.internal_proxy_secret:
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        if path == "/" or path.startswith(self.EXEMPT_PREFIXES):
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers", []))
        secret = headers.get(b"x-internal-secret", b"").decode()
        if not hmac.compare_digest(secret, settings.internal_proxy_secret):
            await send({"type": "http.response.start", "status": 403, "headers": [(b"content-type", b"text/plain")]})
            await send({"type": "http.response.body", "body": b"Forbidden"})
            return
        await self.app(scope, receive, send)


app.add_middleware(RememberMeMiddleware)
app.add_middleware(SentryExceptionMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(InternalOnlyMiddleware)
app.add_middleware(GZipMiddleware, minimum_size=1000)


async def background_tasks():
    schedule = Scheduler()
    schedule.cyclic(timedelta(hours=6), bg_tasks.clean_editor_images_up)
    while True:
        await asyncio.sleep(1)


@app.on_event("startup")
async def startup() -> None:
    database_ = app.state.database
    if not database_.is_connected:
        await database_.connect()
    # The shared redis client lazily binds its connection pool to whatever
    # event loop issues its first command. In tests, each test module runs
    # the app on its own TestClient (its own anyio portal/thread, its own
    # loop), so a pool left over from a previous module's now-closed loop
    # would otherwise crash the first real command here with "Event loop is
    # closed" instead of transparently opening a fresh one on this loop.
    try:
        await redis.connection_pool.disconnect()
    except Exception:
        pass
    try:
        await meilisearch_init()
    except Exception as e:
        print(f"MeiliSearch not available, skipping search indexing: {e}")
    if settings.telemetry_enabled:
        await telemetry_ping()
    if "PYTEST_CURRENT_TEST" not in os.environ:
        # The cleanup loop runs forever on its own task, sharing the redis
        # client with every request. Under pytest's TestClient, many short
        # test-module lifetimes start and stop in quick succession, and an
        # orphaned loop still ticking from a previous module's (now-closing)
        # portal thread raced actual requests for that same connection,
        # causing rare, hard-to-reproduce wrong reads. It has nothing to do
        # during a test run anyway.
        asyncio.create_task(background_tasks())


@app.on_event("shutdown")
async def shutdown() -> None:
    database_ = app.state.database
    if database_.is_connected:
        await database_.disconnect()
    # The shared redis client lazily opens its connection pool on whatever
    # event loop issues its first command. In tests, each module's own
    # TestClient runs the app on its own anyio portal/thread (its own loop),
    # so without closing here, the next module's startup would reuse a pool
    # still bound to this now-closing loop and fail with "Event loop is
    # closed" instead of transparently opening a fresh one.
    await redis.close()


app.include_router(
    box_controller.router, tags=["boxcontroller"], prefix="/api/v1/box-controller", include_in_schema=True
)
app.include_router(results.router, tags=["results"], prefix="/api/v1/results", include_in_schema=True)
app.include_router(remote.router, tags=["remote"], prefix="/api/v1/remote", include_in_schema=True)
app.include_router(login.router, tags=["auth"], prefix="/api/v1/login", include_in_schema=True)

app.add_middleware(SessionMiddleware, secret_key=settings.secret_key)
app.include_router(users.router, tags=["users"], prefix="/api/v1/users", include_in_schema=True)
app.include_router(quiz.router, tags=["quiz"], prefix="/api/v1/quiz", include_in_schema=True)
app.include_router(utils.router, tags=["utils"], prefix="/api/v1/utils", include_in_schema=True)
app.include_router(stats.router, tags=["stats"], prefix="/api/v1/stats", include_in_schema=True)
app.include_router(storage.router, tags=["storage"], prefix="/api/v1/storage", include_in_schema=True)
app.include_router(search.router, tags=["search"], prefix="/api/v1/search", include_in_schema=True),
app.include_router(live.router, tags=["live"], prefix="/api/v1/live", include_in_schema=True)
if "pytest" in sys.modules:
    # These endpoints can set any user's TOTP secret or grant the shared AI
    # key, gated only by settings.secret_key - fine for the test suite to
    # reach for its own fixtures, but not something to leave reachable on
    # the live site at all. Mounted only under pytest, same check
    # classquiz/limiter.py already uses to detect a test run.
    app.include_router(
        testing_routes.router,
        tags=["internal", "testing"],
        prefix="/api/v1/internal/testing",
        include_in_schema=False,
    )
app.include_router(editor.router, tags=["editor"], prefix="/api/v1/editor", include_in_schema=True)
app.include_router(eximport.router, tags=["export", "import"], prefix="/api/v1/eximport", include_in_schema=True)
app.include_router(sitemap.router, tags=["sitemap"], prefix="/api/v1/sitemap", include_in_schema=True)
app.include_router(community.router, tags=["community"], prefix="/api/v1/community", include_in_schema=True)
app.include_router(avatar.router, tags=["avatar"], prefix="/api/v1/avatar", include_in_schema=True)
app.include_router(admin.router, tags=["admin"], prefix="/api/v1/admin", include_in_schema=True)
app.include_router(generate.router, tags=["generate"], prefix="/api/v1/generate", include_in_schema=True)
app.mount("/", ASGIApp(sio))
