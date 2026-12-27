from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError

MIN_ADMIN_PASSWORD = 6
_hasher = PasswordHasher(type=Type.ID)


def credential_error(username: str, password: str) -> str | None:
    if not username.strip() or ":" in username:
        return "Enter a nonblank username without a colon."
    if "${" in username:
        return "Avoid variable expansion in the username."
    if len(password) < MIN_ADMIN_PASSWORD:
        return f"Use at least {MIN_ADMIN_PASSWORD} password characters."
    if any(not value.isascii() or not value.isprintable() for value in (username, password)):
        return "Use printable ASCII for this HTTP Basic login."
    return None


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(encoded: str, password: str) -> bool:
    if len(password) < MIN_ADMIN_PASSWORD or not encoded.startswith("$argon2id$"):
        return False
    try:
        return _hasher.verify(encoded, password)
    except (InvalidHashError, VerificationError):
        return False
