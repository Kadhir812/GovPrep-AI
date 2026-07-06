from cryptography.fernet import Fernet, InvalidToken

from core.config.settings import Settings


class TokenEncryptionError(Exception):
    """Raised when a stored token can't be decrypted - a wrong/rotated
    TOKEN_ENCRYPTION_KEY, or ciphertext that was tampered with or truncated."""


def encrypt_token(plaintext: str, settings: Settings) -> str:
    """Fernet (AES-128-CBC + HMAC, authenticated) encryption for third-party
    OAuth tokens at rest - e.g. Google Calendar's access/refresh tokens
    (see google-calendar-auth.md). Not used for this app's own JWTs: those
    are never persisted verbatim (only a refresh token's jti is stored, see
    authentication.md), so there is nothing here for them to encrypt.
    Symmetric, not a one-way hash like password hashing - the plaintext
    token must be recoverable to call the third-party API it belongs to."""
    return Fernet(settings.token_encryption_key.encode()).encrypt(plaintext.encode()).decode()


def decrypt_token(ciphertext: str, settings: Settings) -> str:
    try:
        return Fernet(settings.token_encryption_key.encode()).decrypt(ciphertext.encode()).decode()
    except InvalidToken as exc:
        raise TokenEncryptionError("Stored token could not be decrypted") from exc
