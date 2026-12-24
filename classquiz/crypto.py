#  This Source Code Form is subject to the terms of the Mozilla Public
#  License, v. 2.0. If a copy of the MPL was not distributed with this
#  file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Symmetric encryption for secrets stored at rest (e.g. a user's own AI
provider API key), derived from the app's own secret_key - the same
derivation classquiz.socket_server uses for its time-sync token."""
import base64
import hashlib

from cryptography.fernet import Fernet

from classquiz.config import settings

settings = settings()


def _get_fernet() -> Fernet:
    hlib = hashlib.sha256()
    hlib.update(settings.secret_key.encode("utf-8"))
    key = base64.urlsafe_b64encode(hlib.hexdigest().encode("latin-1")[:32])
    return Fernet(key)


def encrypt_secret(value: str) -> str:
    return _get_fernet().encrypt(value.encode("utf-8")).decode("utf-8")


def decrypt_secret(value: str) -> str:
    return _get_fernet().decrypt(value.encode("utf-8")).decode("utf-8")
