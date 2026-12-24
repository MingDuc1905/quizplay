#  This Source Code Form is subject to the terms of the Mozilla Public
#  License, v. 2.0. If a copy of the MPL was not distributed with this
#  file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Symmetric encryption for secrets stored at rest (e.g. a user's own AI
provider API key), derived from the app's own secret_key - the same
derivation classquiz.socket_server uses for its time-sync token."""
import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from classquiz.config import settings

settings = settings()


def _get_fernet() -> Fernet:
    hlib = hashlib.sha256()
    hlib.update(settings.secret_key.encode("utf-8"))
    # .digest() is the full 32 raw bytes (256 bits) sha256 actually produces.
    # hexdigest()[:32] (the pattern this was copied from, in
    # socket_server/__init__.py's time-sync token) hex-encodes those same
    # bytes first and then takes only the first half of the resulting
    # string - i.e. only the first 128 bits of the hash, discarding the
    # rest, which is weaker than it looks.
    key = base64.urlsafe_b64encode(hlib.digest())
    return Fernet(key)


def encrypt_secret(value: str) -> str:
    return _get_fernet().encrypt(value.encode("utf-8")).decode("utf-8")


def decrypt_secret(value: str) -> str:
    try:
        return _get_fernet().decrypt(value.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        # Most likely SECRET_KEY was rotated after this value was encrypted
        # - the old key is gone, so the value genuinely can't be recovered.
        raise ValueError("Stored value can't be decrypted (was the secret key rotated?)")
