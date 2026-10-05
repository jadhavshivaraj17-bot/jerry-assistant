from __future__ import annotations

import hashlib
import hmac


def hash_secret(secret: str) -> str:
    """Dev-only hash. Production password storage is an open product decision."""
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def secrets_match(stored_hash: str, secret: str) -> bool:
    return hmac.compare_digest(stored_hash, hash_secret(secret))


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
