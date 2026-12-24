#  This Source Code Form is subject to the terms of the Mozilla Public
#  License, v. 2.0. If a copy of the MPL was not distributed with this
#  file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Shared pytest fixtures for the whole classquiz test suite.

The test environment has no real SMTP server, so outgoing mail is stubbed
out here. Tests that need the verification/reset key read it from the
`/api/v1/internal/testing/user/{email}` endpoint instead of parsing an
actual email, so stubbing the sender does not weaken what they check."""
from redis import asyncio as redis_lib
import pytest

import classquiz.emails as emails_module
import classquiz.routers.users as users_module
from classquiz.config import settings

# test_server.py exercises the real verify-email flow (first login attempt
# must be rejected until verified), so it needs this off regardless of what
# the developer's own .env has it set to for manual dev testing. pydantic's
# BaseSettings here resolves the .env file's value ahead of an os.environ
# override, so the flag is patched directly on the already-built settings
# object instead.
users_module.settings.skip_email_verification = False

# Some test files create a user via a class-scoped fixture, which runs
# before any function-scoped `monkeypatch` autouse fixture would apply. A
# plain module-level reassignment here has no such ordering issue: it is
# in effect for the whole test session, which is fine since nothing here
# un-stubs it between tests.
emails_module._sendMail = lambda template, to, subject: None


@pytest.fixture(scope="module", autouse=True)
def _flush_user_cache(request):
    """auth.get_user_from_mail() caches User rows in Redis. A user created
    by an earlier (now-reset) test DB can otherwise still be served from
    cache, pointing at a row id that no longer exists and crashing the
    next query with ormar.exceptions.NoMatch instead of a clean 401.

    Only test_server.py uses the `test_client` fixture (other test modules
    call app functions directly, with no cache staleness risk across DB
    resets). TestClient runs the app on its own anyio portal/thread,
    separate from pytest-asyncio's loop that `async def test_*` functions
    run on, so the flush has to go through that same portal rather than a
    bare `await`. A fresh connection (instead of the app's shared `redis`
    client) avoids racing whatever the app itself is doing with that
    client's connection pool on the portal's loop at the same time."""
    try:
        test_client = request.getfixturevalue("test_client")
    except pytest.FixtureLookupError:
        return

    async def _flush():
        client = redis_lib.Redis().from_url(settings().redis)
        await client.flushdb()
        await client.close()

    test_client.portal.call(_flush)
