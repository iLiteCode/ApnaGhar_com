"""JWT for end users (HS256). Phase 5 is LOG-ONLY: tokens are issued and validated/logged, nothing is ever rejected because of them.
Disabled (inert) unless JWT_SIGNING_KEY is set to a strong value (>= 32 chars). The key never appears in logs or responses."""
import logging
import os
import time
import uuid

import jwt  # PyJWT (already a dependency of firebase-admin in the backend image)

log = logging.getLogger("apnaghar.jwt")
ISSUER = "apnaghar-auth-user"
ALGORITHM = "HS256"
MIN_KEY_CHARS = 32


def _key():
    return (os.environ.get("JWT_SIGNING_KEY") or "").strip()


def enabled():
    return len(_key()) >= MIN_KEY_CHARS


def ttl_seconds():
    try:
        return max(60, int(os.environ.get("JWT_TTL_SECONDS", "43200")))
    except ValueError:
        return 43200


def issue(subject, role, ttl=None):
    """Returns a signed token, or None when JWT is not enabled."""
    if not enabled():
        return None
    now = int(time.time())
    payload = {"iss": ISSUER, "sub": str(subject), "role": str(role), "iat": now, "exp": now + (ttl or ttl_seconds()), "jti": uuid.uuid4().hex}
    token = jwt.encode(payload, _key(), algorithm=ALGORITHM)
    return token.decode() if isinstance(token, bytes) else token


def verify(token):
    """(True, claims) or (False, reason) where reason is one of: disabled, expired, invalid."""
    if not enabled():
        return False, "disabled"
    try:
        claims = jwt.decode(token, _key(), algorithms=[ALGORITHM], issuer=ISSUER, options={"require": ["exp", "sub", "iss"]})
        return True, claims
    except jwt.ExpiredSignatureError:
        return False, "expired"
    except jwt.InvalidTokenError:
        return False, "invalid"
