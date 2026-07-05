"""
Project SANJOG — Auth Dependencies
FastAPI dependencies for JWT authentication and RBAC enforcement.
"""

from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import jwt

from app.auth.jwt_handler import verify_access_token
from app.schemas.auth import TokenPayload

# Bearer token extractor
security = HTTPBearer()


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(security)],
) -> TokenPayload:
    """
    FastAPI dependency — extracts and verifies the JWT access token
    from the Authorization: Bearer header.

    Returns the decoded token payload with user ID and role.
    """
    token = credentials.credentials

    try:
        payload = await verify_access_token(token)
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token has expired",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.InvalidTokenError as e:
        import logging
        logging.getLogger("sanjog.auth").error(f"JWT InvalidTokenError: {type(e).__name__}: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid access token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e),
            headers={"WWW-Authenticate": "Bearer"},
        )
    except Exception as e:
        import logging
        logging.getLogger("sanjog.auth").error(f"Unexpected auth error: {type(e).__name__}: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Auth error: {type(e).__name__}",
            headers={"WWW-Authenticate": "Bearer"},
        )


def require_role(*allowed_roles: str):
    """
    Returns a FastAPI dependency that checks if the authenticated user
    has one of the allowed roles.

    Usage:
        @router.get("/admin/leads", dependencies=[Depends(require_role("admin"))])
        async def get_leads(...):

    Or inject the user:
        async def get_leads(user: TokenPayload = Depends(require_role("admin"))):
    """

    async def role_checker(
        current_user: Annotated[TokenPayload, Depends(get_current_user)],
    ) -> TokenPayload:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required role: {', '.join(allowed_roles)}",
            )
        return current_user

    return role_checker


# Convenience dependencies
require_admin = require_role("admin")
require_customer = require_role("customer")
require_any_role = require_role("admin", "customer")
