#  This Source Code Form is subject to the terms of the Mozilla Public
#  License, v. 2.0. If a copy of the MPL was not distributed with this
#  file, You can obtain one at https://mozilla.org/MPL/2.0/.
import sys

from slowapi import Limiter
from slowapi.util import get_remote_address

from classquiz.config import settings

settings = settings()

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
    key_func=get_remote_address,
    storage_uri=settings.redis,
    enabled="pytest" not in sys.modules,
)
