from __future__ import annotations

import base64
import hashlib
import hmac
import secrets

# Seeded dev credentials still use SHA-256. Account passwords use scrypt.
_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1


def hash_secret(secret: str) -> str:
    """Legacy dev hash. Account passwords use hash_password."""
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=32,
    )
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${_b64(salt)}${_b64(derived)}"


def secrets_match(stored_hash: str, secret: str) -> bool:
    if stored_hash.startswith("scrypt$"):
        return _scrypt_match(stored_hash, secret)
    return hmac.compare_digest(stored_hash, hash_secret(secret))


def _scrypt_match(stored_hash: str, secret: str) -> bool:
    try:
        _, n_raw, r_raw, p_raw, salt_raw, digest_raw = stored_hash.split("$")
        derived = hashlib.scrypt(
            secret.encode("utf-8"),
            salt=_b64decode(salt_raw),
            n=int(n_raw),
            r=int(r_raw),
            p=int(p_raw),
            dklen=32,
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(_b64(derived), digest_raw)


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
