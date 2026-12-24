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
