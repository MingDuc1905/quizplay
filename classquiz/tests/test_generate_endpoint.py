#  This Source Code Form is subject to the terms of the Mozilla Public
#  License, v. 2.0. If a copy of the MPL was not distributed with this
#  file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Integration tests for POST /api/v1/generate/from-document. Gemini and
Wikimedia Commons are mocked out, so these need a running Postgres/Redis
(the same ones classquiz/tests/test_server.py uses) but no network access
and no real API key."""
import io
from unittest.mock import AsyncMock, patch

import docx
import pytest

from classquiz.config import settings
from classquiz.tests import test_client  # noqa: F401

generate_user_email = "generate-test@byom.de"
generate_user_password = "test"


def _make_docx_bytes(text: str) -> bytes:
    document = docx.Document()
    document.add_paragraph(text)
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


FAKE_QUESTIONS = [
    {
        "question": "What gas do plants release during photosynthesis?",
        "time": "20",
        "type": "ABCD",
        "answers": [
            {"answer": "Oxygen", "right": True},
            {"answer": "Nitrogen", "right": False},
            {"answer": "Hydrogen", "right": False},
            {"answer": "Helium", "right": False},
        ],
    },
    {
        "question": "Unscramble this word",
        "time": "30",
        "type": "ANAGRAM",
        "answers": [{"answer": "LEAF", "case_sensitive": False}],
    },
]


class TestGenerateFromDocument:
    @pytest.fixture(autouse=True, scope="class")
    def _create_user(self, test_client):  # noqa: F811
        test_client.post(
            "/api/v1/users/create",
            json={
                "email": generate_user_email,
                "password": generate_user_password,
                "username": "generate_tester",
            },
        )
        user = test_client.get(
            f"/api/v1/internal/testing/user/{generate_user_email}?secret_key={settings().secret_key}"
        )
        test_client.get(f"/api/v1/users/verify/{user.json()['verify_key']}")
        yield
        # test_server.py's TestStats asserts an exact user/quiz count, so
        # this class's own test user and quizzes can't be left behind when
        # the whole classquiz/tests suite runs in one pytest session.
        resp = test_client.post(
            "/api/v1/users/token/cookie",
            data={"username": generate_user_email, "password": generate_user_password},
        )
        token = resp.cookies["access_token"]
        test_client.request(
            "DELETE", "/api/v1/users/me", cookies={"access_token": token}, json={"password": generate_user_password}
        )

    def _login(self, test_client):  # noqa: F811
        resp = test_client.post(
            "/api/v1/users/token/cookie",
            data={"username": generate_user_email, "password": generate_user_password},
        )
        return resp.cookies["access_token"]

    def test_requires_own_api_key_before_any_is_set(self, test_client):  # noqa: F811
        """Must run before any other test in this class sets up a key for
        this user - proves a plain account can't generate anything (so
        can't ride on anyone else's key) until it brings its own."""
        token = self._login(test_client)
        doc_bytes = _make_docx_bytes("Photosynthesis converts light into chemical energy.")
        resp = test_client.post(
            "/api/v1/generate/from-document",
            files={"files": ("notes.docx", doc_bytes, "application/octet-stream")},
            data={"title": "No key yet"},
            cookies={"access_token": token},
        )
        assert resp.status_code == 400
        assert "API key" in resp.json()["detail"]

    @patch("classquiz.routers.generate.generate_questions", new_callable=AsyncMock)
    def test_generate_quiz_success(self, mock_generate, test_client):  # noqa: F811
        mock_generate.return_value = FAKE_QUESTIONS
        token = self._login(test_client)
        # generate_questions is mocked above, so this fake key is never
        # actually used to call a real provider - it only needs to satisfy
        # the "has an AI key set up" precondition the route checks first.
        test_client.put(
            "/api/v1/generate/ai-settings",
            json={"provider": "gemini", "api_key": "fake-test-key"},
            cookies={"access_token": token},
        )
        doc_bytes = _make_docx_bytes("Photosynthesis converts light into chemical energy.")

        resp = test_client.post(
            "/api/v1/generate/from-document",
            files={"files": ("notes.docx", doc_bytes, "application/octet-stream")},
            data={"title": "Generated Quiz", "difficulty": "university", "question_count": "2"},
            cookies={"access_token": token},
        )

        assert resp.status_code == 200
        body = resp.json()
        assert body["question_count"] == 2
        assert "quiz_id" in body
        mock_generate.assert_awaited_once()

    @patch("classquiz.routers.generate.generate_questions", new_callable=AsyncMock)
    def test_generate_quiz_multiple_files(self, mock_generate, test_client):  # noqa: F811
        mock_generate.return_value = FAKE_QUESTIONS
        token = self._login(test_client)
        doc_bytes_1 = _make_docx_bytes("Photosynthesis converts light into chemical energy.")
        doc_bytes_2 = _make_docx_bytes("Mitochondria are the powerhouse of the cell.")

        resp = test_client.post(
            "/api/v1/generate/from-document",
            files=[
                ("files", ("notes1.docx", doc_bytes_1, "application/octet-stream")),
                ("files", ("notes2.docx", doc_bytes_2, "application/octet-stream")),
            ],
            data={"title": "Multi-file Quiz", "difficulty": "university", "question_count": "2"},
            cookies={"access_token": token},
        )

        assert resp.status_code == 200
        body = resp.json()
        assert body["question_count"] == 2
        prompt_text = mock_generate.await_args.args[0]
        assert "notes1.docx" in prompt_text and "notes2.docx" in prompt_text

    def test_rejects_unsupported_file_type(self, test_client):  # noqa: F811
        token = self._login(test_client)
        resp = test_client.post(
            "/api/v1/generate/from-document",
            files={"files": ("notes.txt", b"hello", "text/plain")},
            data={"title": "Bad file"},
            cookies={"access_token": token},
        )
        assert resp.status_code == 400

    def test_rejects_invalid_question_type(self, test_client):  # noqa: F811
        token = self._login(test_client)
        doc_bytes = _make_docx_bytes("Some study material.")
        resp = test_client.post(
            "/api/v1/generate/from-document",
            files={"files": ("notes.docx", doc_bytes, "application/octet-stream")},
            data={"title": "Bad type", "question_type": "NOT_A_TYPE"},
            cookies={"access_token": token},
        )
        assert resp.status_code == 400

    def test_requires_login(self, test_client):  # noqa: F811
        doc_bytes = _make_docx_bytes("Some study material.")
        resp = test_client.post(
            "/api/v1/generate/from-document",
            files={"files": ("notes.docx", doc_bytes, "application/octet-stream")},
            data={"title": "No auth"},
        )
        assert resp.status_code in (400, 401, 403)

    def test_rejects_no_files_and_no_links(self, test_client):  # noqa: F811
        token = self._login(test_client)
        resp = test_client.post(
            "/api/v1/generate/from-document",
            data={"title": "Nothing attached"},
            cookies={"access_token": token},
        )
        assert resp.status_code == 400
        assert "at least one" in resp.json()["detail"]

    @patch("classquiz.routers.generate.generate_questions", new_callable=AsyncMock)
    @patch("classquiz.routers.generate.fetch_drive_file", new_callable=AsyncMock)
    def test_generate_quiz_from_drive_link(self, mock_fetch_drive, mock_generate, test_client):  # noqa: F811
        mock_generate.return_value = FAKE_QUESTIONS
        mock_fetch_drive.return_value = (
            _make_docx_bytes("Photosynthesis converts light energy into chemical energy stored in glucose."),
            "drive-abc123.docx",
        )
        token = self._login(test_client)

        resp = test_client.post(
            "/api/v1/generate/from-document",
            data={
                "title": "From Drive",
                "drive_links": "https://drive.google.com/file/d/abc123/view?usp=sharing"
            },
            cookies={"access_token": token},
        )

        assert resp.status_code == 200
        mock_fetch_drive.assert_awaited_once()
        prompt_text = mock_generate.await_args.args[0]
        assert "drive-abc123.docx" in prompt_text

    def test_rejects_too_many_files(self, test_client):  # noqa: F811
        token = self._login(test_client)
        doc_bytes = _make_docx_bytes("x")
        files = [("files", (f"n{i}.docx", doc_bytes, "application/octet-stream")) for i in range(6)]
        resp = test_client.post(
            "/api/v1/generate/from-document",
            files=files,
            data={"title": "Too many"},
            cookies={"access_token": token},
        )
        assert resp.status_code == 400
        assert "At most" in resp.json()["detail"]

    def test_rejects_oversized_file(self, test_client, monkeypatch):  # noqa: F811
        import classquiz.routers.generate as generate_module

        monkeypatch.setattr(generate_module, "MAX_UPLOAD_BYTES", 100)
        token = self._login(test_client)
        resp = test_client.post(
            "/api/v1/generate/from-document",
            files={"files": ("big.docx", b"x" * 200, "application/octet-stream")},
            data={"title": "Too big"},
            cookies={"access_token": token},
        )
        assert resp.status_code == 400
        assert "too large" in resp.json()["detail"]

    def test_rejects_oversized_combined_total(self, test_client, monkeypatch):  # noqa: F811
        import classquiz.routers.generate as generate_module

        monkeypatch.setattr(generate_module, "MAX_UPLOAD_BYTES", 1000)
        monkeypatch.setattr(generate_module, "MAX_TOTAL_UPLOAD_BYTES", 150)
        token = self._login(test_client)
        files = [
            ("files", ("a.docx", b"x" * 100, "application/octet-stream")),
            ("files", ("b.docx", b"x" * 100, "application/octet-stream")),
        ]
        resp = test_client.post(
            "/api/v1/generate/from-document",
            files=files,
            data={"title": "Combined too big"},
            cookies={"access_token": token},
        )
        assert resp.status_code == 400
        assert "Combined" in resp.json()["detail"]

    @patch("classquiz.routers.generate.generate_questions", new_callable=AsyncMock)
    def test_shared_key_user_does_not_need_own_key(self, mock_generate, test_client):  # noqa: F811
        """The actual isolation guarantee: an account with uses_shared_ai_key
        can generate even with no API key of its own set - but only that
        account, which test_requires_own_api_key_before_any_is_set already
        confirmed is not the default for a plain account."""
        import classquiz.routers.generate as generate_module

        mock_generate.return_value = FAKE_QUESTIONS
        token = self._login(test_client)
        # Clear any key this user set up in earlier tests, to prove the
        # shared-key path really doesn't need one.
        test_client.put(
            "/api/v1/generate/ai-settings",
            json={"provider": "gemini", "api_key": ""},
            cookies={"access_token": token},
        )
        test_client.post(
            f"/api/v1/internal/testing/user/{generate_user_email}/set-shared-ai-key"
            f"?secret_key={settings().secret_key}&enabled=true"
        )
        generate_module.settings.freellmapi_base_url = "http://fake-freellmapi.test"
        generate_module.settings.freellmapi_client_key = "fake-client-key"
        try:
            doc_bytes = _make_docx_bytes("Photosynthesis converts light energy into chemical energy stored in glucose.")
            resp = test_client.post(
                "/api/v1/generate/from-document",
                files={"files": ("notes.docx", doc_bytes, "application/octet-stream")},
                data={"title": "Shared key quiz"},
                cookies={"access_token": token},
            )
            assert resp.status_code == 200
            assert mock_generate.await_args.kwargs["use_freellmapi"] is True
        finally:
            generate_module.settings.freellmapi_base_url = None
            generate_module.settings.freellmapi_client_key = None
            test_client.post(
                f"/api/v1/internal/testing/user/{generate_user_email}/set-shared-ai-key"
                f"?secret_key={settings().secret_key}&enabled=false"
            )

    @patch("classquiz.routers.generate.generate_questions", new_callable=AsyncMock)
    def test_claude_model_restricted_only_for_shared_key(self, mock_generate, test_client):  # noqa: F811
        import classquiz.routers.generate as generate_module

        mock_generate.return_value = FAKE_QUESTIONS
        token = self._login(test_client)
        doc_bytes = _make_docx_bytes("Photosynthesis converts light energy into chemical energy stored in glucose.")

        # Own key: restrict_claude_model must be False.
        test_client.put(
            "/api/v1/generate/ai-settings",
            json={"provider": "claude", "api_key": "fake-claude-key"},
            cookies={"access_token": token},
        )
        resp = test_client.post(
            "/api/v1/generate/from-document",
            files={"files": ("notes.docx", doc_bytes, "application/octet-stream")},
            data={"title": "Own claude key"},
            cookies={"access_token": token},
        )
        assert resp.status_code == 200
        assert mock_generate.await_args.kwargs["restrict_claude_model"] is False

        # Shared key: restrict_claude_model must be True.
        test_client.post(
            f"/api/v1/internal/testing/user/{generate_user_email}/set-shared-ai-key"
            f"?secret_key={settings().secret_key}&enabled=true"
        )
        generate_module.settings.freellmapi_base_url = "http://fake-freellmapi.test"
        generate_module.settings.freellmapi_client_key = "fake-client-key"
        try:
            resp = test_client.post(
                "/api/v1/generate/from-document",
                files={"files": ("notes.docx", doc_bytes, "application/octet-stream")},
                data={"title": "Shared claude key", "provider": "claude"},
                cookies={"access_token": token},
            )
            assert resp.status_code == 200
            assert mock_generate.await_args.kwargs["restrict_claude_model"] is True
        finally:
            generate_module.settings.freellmapi_base_url = None
            generate_module.settings.freellmapi_client_key = None
            test_client.post(
                f"/api/v1/internal/testing/user/{generate_user_email}/set-shared-ai-key"
                f"?secret_key={settings().secret_key}&enabled=false"
            )
