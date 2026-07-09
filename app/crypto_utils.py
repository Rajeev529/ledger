"""
Symmetric encryption for sensitive fields we store (e.g. an owner's Gmail
App Password for their own outgoing SMTP). We NEVER store this as plain
text — it's encrypted at rest using a key derived from Django's SECRET_KEY,
so even direct DB access doesn't expose it in readable form.
"""
import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


def _get_fernet():
    # Derive a stable 32-byte key from SECRET_KEY (never store the key itself in the DB).
    digest = hashlib.sha256(settings.SECRET_KEY.encode()).digest()
    key = base64.urlsafe_b64encode(digest)
    return Fernet(key)


def encrypt_value(raw_value: str) -> str:
    if not raw_value:
        return ''
    return _get_fernet().encrypt(raw_value.encode()).decode()


def decrypt_value(encrypted_value: str) -> str:
    if not encrypted_value:
        return ''
    try:
        return _get_fernet().decrypt(encrypted_value.encode()).decode()
    except InvalidToken:
        return ''
