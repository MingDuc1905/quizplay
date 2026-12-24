#  This Source Code Form is subject to the terms of the Mozilla Public
#  License, v. 2.0. If a copy of the MPL was not distributed with this
#  file, You can obtain one at https://mozilla.org/MPL/2.0/.
import sys

from slowapi import Limiter
from starlette.requests import Request

from classquiz.config import settings

settings = settings()


def get_real_client_ip(request: Request) -> str:
    """Every request that reaches this app came through the frontend's
    reverse proxy (classquiz/__init__.py's InternalOnlyMiddleware rejects
    anything else), which sets X-Forwarded-For to the real visitor's IP via
    http-proxy's xfwd option - request.client.host here is always the proxy
    container's own IP, so keying the limiter on it would rate-limit every
    visitor as a single shared bucket."""
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.client.host if request.client else "unknown"

# A plain sync redis:// storage URI (no extra async-redis dependency needed)
# so request counts are shared across all app instances/workers instead of
# resetting whenever a single process restarts.
#
# Disabled under pytest: TestClient gives every request the same fake
# client address, and test_server.py logs the same test user in many times
# across many tests in quick succession - nothing like real traffic, but
# enough to trip these limits and fail unrelated tests. Checked via
# sys.modules (set as soon as the pytest process starts, well before any
# single test's PYTEST_CURRENT_TEST would be set) since this module loads
# at import time, before collection reaches the first test.
limiter = Limiter(
    key_func=get_real_client_ip,
    storage_uri=settings.redis,
    enabled="pytest" not in sys.modules,
)
