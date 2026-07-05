"""
Authentication schemas — login, token response, token payload.
"""

from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    """Login request body."""
    email: str = Field(..., description="User email address")
    password: str = Field(..., min_length=1, description="User password")


class TokenResponse(BaseModel):
    """JWT token pair response."""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = Field(..., description="Access token expiry in seconds")
    role: str = Field(..., description="User role: admin or customer")
    customer_id: int


class RefreshRequest(BaseModel):
    """Token refresh request."""
    refresh_token: str


class TokenPayload(BaseModel):
    """Decoded JWT payload."""
    sub: int = Field(..., description="Customer ID")
    role: str
    jti: str = Field(..., description="Unique token ID for rotation/blacklist")
    exp: int
    iat: int
    token_type: str = Field(default="access", description="access or refresh")
