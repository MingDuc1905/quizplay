#  This Source Code Form is subject to the terms of the Mozilla Public
#  License, v. 2.0. If a copy of the MPL was not distributed with this
#  file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Regression tests for the login.py 2FA-bypass fix: step 2 (TOTP) must not
succeed unless step 1 (password) actually did, and a login session must not
be reusable after it has already completed a login."""
import pyotp
import pytest

from classquiz.config import settings
from classquiz.tests import test_client  # noqa: F401

totp_user_email = "totp-security-test@byom.de"
totp_user_password = "test"
totp_secret = pyotp.random_base32()


class TestTotpSecurity:
    @pytest.fixture(autouse=True, scope="class")
    def _create_user(self, test_client):  # noqa: F811
        test_client.post(
            "/api/v1/users/create",
            json={"email": totp_user_email, "password": totp_user_password, "username": "totp_tester"},
        )
        user = test_client.get(
            f"/api/v1/internal/testing/user/{totp_user_email}?secret_key={settings().secret_key}"
        )
        test_client.get(f"/api/v1/users/verify/{user.json()['verify_key']}")
        test_client.post(
            f"/api/v1/internal/testing/user/{totp_user_email}/set-totp"
            f"?secret_key={settings().secret_key}&totp_secret={totp_secret}&require_password=true"
        )
        yield
        # test_server.py's TestStats asserts an exact user count, so this
        # class's test user can't be left behind when the whole suite runs.
        start = test_client.post("/api/v1/login/start", json={"email": totp_user_email})
        session_id = start.json()["session_id"]
        test_client.post(
            f"/api/v1/login/step/1?session_id={session_id}",
            json={"auth_type": "PASSWORD", "data": totp_user_password},
        )
        final = test_client.post(
            f"/api/v1/login/step/2?session_id={session_id}",
            json={"auth_type": "TOTP", "data": pyotp.TOTP(totp_secret).now()},
        )
        token = final.cookies["access_token"]
        test_client.request(
            "DELETE", "/api/v1/users/me", cookies={"access_token": token}, json={"password": totp_user_password}
        )

    def _start(self, test_client):  # noqa: F811
        resp = test_client.post("/api/v1/login/start", json={"email": totp_user_email})
        assert resp.status_code == 200
        body = resp.json()
        assert "TOTP" in body["step_2"]
        assert "PASSWORD" in body["step_1"]
        return body["session_id"]

    def test_totp_alone_cannot_log_in_without_password_first(self, test_client):  # noqa: F811
        """The actual bug: calling step 2 with a *correct* TOTP code, having
        never submitted the password, used to log the user in anyway."""
        session_id = self._start(test_client)
        code = pyotp.TOTP(totp_secret).now()
        resp = test_client.post(
            f"/api/v1/login/step/2?session_id={session_id}",
            json={"auth_type": "TOTP", "data": code},
        )
        assert resp.status_code == 401
        assert "access_token" not in resp.cookies

    def test_password_then_totp_logs_in(self, test_client):  # noqa: F811
        session_id = self._start(test_client)
        step1 = test_client.post(
            f"/api/v1/login/step/1?session_id={session_id}",
            json={"auth_type": "PASSWORD", "data": totp_user_password},
        )
        assert step1.status_code == 202

        code = pyotp.TOTP(totp_secret).now()
        step2 = test_client.post(
            f"/api/v1/login/step/2?session_id={session_id}",
            json={"auth_type": "TOTP", "data": code},
        )
        assert step2.status_code == 200
        assert "access_token" in step2.cookies

    def test_login_session_not_reusable_after_success(self, test_client):  # noqa: F811
        session_id = self._start(test_client)
        step1 = test_client.post(
            f"/api/v1/login/step/1?session_id={session_id}",
            json={"auth_type": "PASSWORD", "data": totp_user_password},
        )
        assert step1.status_code == 202
        code = pyotp.TOTP(totp_secret).now()
        step2 = test_client.post(
            f"/api/v1/login/step/2?session_id={session_id}",
            json={"auth_type": "TOTP", "data": code},
        )
        assert step2.status_code == 200

        # Same session_id, used again: must be gone now.
        replay = test_client.post(
            f"/api/v1/login/step/2?session_id={session_id}",
            json={"auth_type": "TOTP", "data": pyotp.TOTP(totp_secret).now()},
        )
        assert replay.status_code == 401
