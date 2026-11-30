"""Encryption for bank tokens at rest.

Tokens are encrypted with a key from TOKEN_KEY (a Fernet key) if set,
otherwise one derived from the app's secret key. Losing that key only means
re-connecting the banks; nothing else depends on it.
"""

import base64
import json
import os

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


def _fernet():
    env_key = os.environ.get("TOKEN_KEY")
    if env_key:
        return Fernet(env_key.encode())
    from backend.auth import _secret_key

    raw = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"family-accounts-tokens").derive(
        _secret_key().encode()
    )
    return Fernet(base64.urlsafe_b64encode(raw))


def seal(data):
    if data is None:
        return None
    return _fernet().encrypt(json.dumps(data).encode()).decode()


def unseal(blob):
    if not blob:
        return {}
    try:
        return json.loads(_fernet().decrypt(blob.encode()))
    except InvalidToken:
        # Key changed since the token was stored: treat as disconnected.
        return {}
