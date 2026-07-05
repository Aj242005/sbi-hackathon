"""
Customer schemas — request/response models.
"""

from datetime import datetime, date
from pydantic import BaseModel, Field


class CustomerBase(BaseModel):
    """Base customer fields."""
    name: str
    email: str
    phone: str | None = None
    dob: date | None = None
    location: str | None = None
    income_band: str | None = None
    credit_score: int | None = Field(None, ge=300, le=900)
    role: str = "customer"


class CustomerResponse(CustomerBase):
    """Customer data returned in API responses."""
    id: int
    account_number: str | None = None
    account_balance: float = 0.0
    last_login: datetime | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class CustomerSummary(BaseModel):
    """Lightweight customer summary for lists/tables."""
    id: int
    name: str
    email: str
    location: str | None = None
    income_band: str | None = None
    credit_score: int | None = None
    last_login: datetime | None = None

    model_config = {"from_attributes": True}
