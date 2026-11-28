"""
Fernet-based symmetric encryption.
The key is derived from the machine ID so ciphertext is machine-bound.
"""
import base64

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from .machine_id import get_machine_id

_SALT = b"kodata_lab_saas_v1"


def _get_key() -> bytes:
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=_SALT,
        iterations=100_000,
    )
    return base64.urlsafe_b64encode(kdf.derive(get_machine_id().encode()))


def encrypt(value: str) -> str:
    return Fernet(_get_key()).encrypt(value.encode()).decode()


def decrypt(token: str) -> str:
    return Fernet(_get_key()).decrypt(token.encode()).decode()
