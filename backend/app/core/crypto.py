"""Encrypt secrets (users' LeetCode cookies) before they touch the database.

Fernet = AES encryption + a tamper check. Without ENCRYPTION_KEY the stored values are
unreadable gibberish, so a leaked database alone doesn't leak anyone's LeetCode login.
"""

from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


class CryptoNotConfiguredError(RuntimeError):
    pass


@lru_cache
def _fernet() -> Fernet:
    key = get_settings().encryption_key
    if not key:
        raise CryptoNotConfiguredError(
            "ENCRYPTION_KEY is missing from backend/.env. Generate one with:\n"
            '  .venv\\Scripts\\python -c "from cryptography.fernet import Fernet; '
            'print(Fernet.generate_key().decode())"'
        )
    return Fernet(key.encode())


def encrypt(plain: str) -> str:
    return _fernet().encrypt(plain.encode()).decode()


def decrypt(token: str) -> str | None:
    """None if the value can't be decrypted (e.g. the key was changed)."""
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        return None
