"""
Project SANJOG — Authentication Router
Handles login, token refresh, and logout.
"""

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.customer import Customer
from app.auth.jwt_handler import (
    verify_password,
    create_token_pair,
    rotate_tokens,
    logout,
)
from app.auth.dependencies import get_current_user
from app.schemas.auth import (
    LoginRequest,
    TokenResponse,
    RefreshRequest,
    TokenPayload,
)

logger = logging.getLogger("sanjog.auth")

router = APIRouter()


@router.post("/login", response_model=TokenResponse)
async def login(
    request: LoginRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Authenticate a user and return JWT access + refresh token pair.
    """
    # Look up customer by email
    result = await db.execute(
        select(Customer).where(Customer.email == request.email)
    )
    customer = result.scalar_one_or_none()

    if not customer or not verify_password(request.password, customer.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    # Update last_login
    customer.last_login = datetime.utcnow()
    await db.flush()

    # Generate token pair
    token_pair = await create_token_pair(customer.id, customer.role)

    logger.info(f"User logged in: {customer.email} (role: {customer.role})")

    return TokenResponse(**token_pair)


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(request: RefreshRequest):
    """
    Rotate tokens — exchange a valid refresh token for a new token pair.
    Each refresh token can only be used once (rotation).
    """
    try:
        token_pair = await rotate_tokens(request.refresh_token)
        return TokenResponse(**token_pair)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e),
        )
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        )


@router.post("/logout")
async def logout_user(
    current_user: TokenPayload = Depends(get_current_user),
):
    """
    Logout — blacklist the current access token and revoke all refresh tokens.
    """
    # We need the raw token to blacklist it, but we can revoke via user ID
    from app.redis_client import revoke_all_tokens
    await revoke_all_tokens(current_user.sub)

    logger.info(f"User logged out: customer_id={current_user.sub}")

    return {"message": "Successfully logged out"}


@router.get("/me")
async def get_me(
    current_user: TokenPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Get the current authenticated user's profile.
    """
    result = await db.execute(
        select(Customer).where(Customer.id == current_user.sub)
    )
    customer = result.scalar_one_or_none()

    if not customer:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    return {
        "id": customer.id,
        "name": customer.name,
        "email": customer.email,
        "role": customer.role,
        "phone": customer.phone,
        "location": customer.location,
        "account_number": customer.account_number,
        "last_login": customer.last_login,
    }
