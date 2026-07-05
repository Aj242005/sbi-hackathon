"""
Project SANJOG — JWT Token Handler
Handles creation, verification, and rotation of JWT access + refresh tokens.
Uses Redis for token blacklisting and rotation tracking.
"""

import uuid
from datetime import datetime, timedelta, timezone

import jwt
import bcrypt

from app.config import get_settings
from app.redis_client import (
    blacklist_token,
    is_token_blacklisted,
    store_refresh_token,
    get_active_refresh_token,
    revoke_all_tokens,
)
from app.schemas.auth import TokenPayload

settings = get_settings()

# JWT algorithm
ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    """Hash a plaintext password."""
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a hash."""
    try:
        return bcrypt.checkpw(plain_password.encode('utf-8'), hashed_password.encode('utf-8'))
    except Exception:
        return False


def create_access_token(customer_id: int, role: str) -> tuple[str, str, int]:
    """
    Create a JWT access token.

    Returns:
        (token_string, jti, expires_in_seconds)
    """
    jti = str(uuid.uuid4())
    expires_delta = timedelta(minutes=settings.jwt_access_token_expiry_minutes)
    now = datetime.now(timezone.utc)

    payload = {
        "sub": str(customer_id),
        "role": role,
        "jti": jti,
        "token_type": "access",
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }

    token = jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM)
    return token, jti, int(expires_delta.total_seconds())


async def create_refresh_token(customer_id: int, role: str) -> tuple[str, str]:
    """
    Create a JWT refresh token and store it in Redis for rotation tracking.

    Returns:
        (token_string, jti)
    """
    jti = str(uuid.uuid4())
    expires_delta = timedelta(days=settings.jwt_refresh_token_expiry_days)
    now = datetime.now(timezone.utc)

    payload = {
        "sub": str(customer_id),
        "role": role,
        "jti": jti,
        "token_type": "refresh",
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }

    token = jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM)

    # Store as the active refresh token for this user (enables rotation)
    await store_refresh_token(
        user_id=customer_id,
        jti=jti,
        ttl=int(expires_delta.total_seconds()),
    )

    return token, jti


async def create_token_pair(customer_id: int, role: str) -> dict:
    """
    Create both access and refresh tokens.

    Returns:
        {access_token, refresh_token, token_type, expires_in, role, customer_id}
    """
    access_token, access_jti, expires_in = create_access_token(customer_id, role)
    refresh_token, refresh_jti = await create_refresh_token(customer_id, role)

    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "expires_in": expires_in,
        "role": role,
        "customer_id": customer_id,
    }


def decode_token(token: str) -> TokenPayload:
    """
    Decode and validate a JWT token.

    Raises:
        jwt.ExpiredSignatureError: If token has expired
        jwt.InvalidTokenError: If token is invalid
    """
    payload = jwt.decode(token, settings.jwt_secret, algorithms=[ALGORITHM])
    # sub is stored as string per RFC 7519, convert back to int
    payload["sub"] = int(payload["sub"])
    return TokenPayload(**payload)


async def verify_access_token(token: str) -> TokenPayload:
    """
    Verify an access token — decode + check blacklist.

    Raises:
        ValueError: If token is blacklisted or not an access token
        jwt.ExpiredSignatureError: If expired
        jwt.InvalidTokenError: If invalid
    """
    payload = decode_token(token)

    if payload.token_type != "access":
        raise ValueError("Not an access token")

    if await is_token_blacklisted(payload.jti):
        raise ValueError("Token has been revoked")

    return payload


async def verify_refresh_token(token: str) -> TokenPayload:
    """
    Verify a refresh token — decode + check it's the active one for this user.

    Raises:
        ValueError: If token is not the active refresh token (rotation violation)
        jwt.ExpiredSignatureError: If expired
        jwt.InvalidTokenError: If invalid
    """
    payload = decode_token(token)

    if payload.token_type != "refresh":
        raise ValueError("Not a refresh token")

    # Check this is still the active refresh token (rotation check)
    active_jti = await get_active_refresh_token(payload.sub)
    if active_jti != payload.jti:
        # Possible token theft — revoke all tokens for this user
        await revoke_all_tokens(payload.sub)
        raise ValueError("Refresh token has been rotated — all sessions revoked")

    return payload


async def rotate_tokens(refresh_token: str) -> dict:
    """
    Rotate tokens: verify the refresh token, blacklist the old access token,
    and issue a new token pair.

    This implements refresh token rotation — each refresh token can only be used once.

    Returns:
        New token pair dict
    """
    payload = await verify_refresh_token(refresh_token)

    # Blacklist the old refresh token's JTI
    remaining_ttl = payload.exp - int(datetime.now(timezone.utc).timestamp())
    if remaining_ttl > 0:
        await blacklist_token(payload.jti, remaining_ttl)

    # Issue new token pair
    return await create_token_pair(payload.sub, payload.role)


async def logout(access_token: str) -> None:
    """
    Logout: blacklist the access token and revoke all refresh tokens.
    """
    try:
        payload = decode_token(access_token)
        remaining_ttl = payload.exp - int(datetime.now(timezone.utc).timestamp())
        if remaining_ttl > 0:
            await blacklist_token(payload.jti, remaining_ttl)
        await revoke_all_tokens(payload.sub)
    except Exception:
        pass  # Best-effort logout
