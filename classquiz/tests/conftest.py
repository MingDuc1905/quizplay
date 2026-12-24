#  This Source Code Form is subject to the terms of the Mozilla Public
#  License, v. 2.0. If a copy of the MPL was not distributed with this
#  file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Shared pytest fixtures for the whole classquiz test suite.

The test environment has no real SMTP server, so outgoing mail is stubbed
out here. Tests that need the verification/reset key read it from the
`/api/v1/internal/testing/user/{email}` endpoint instead of parsing an
actual email, so stubbing the sender does not weaken what they check."""
import os

# test_server.py exercises the real verify-email flow (first login attempt
# must be rejected until verified), so it needs this off regardless of what
# the developer's own .env has it set to for manual testing.
os.environ.setdefault("SKIP_EMAIL_VERIFICATION", "false")

import pytest

import classquiz.emails as emails_module


@pytest.fixture(autouse=True)
def _stub_outgoing_email(monkeypatch):
    def _noop_send_mail(template: str, to: str, subject: str):
        return None

    monkeypatch.setattr(emails_module, "_sendMail", _noop_send_mail)
