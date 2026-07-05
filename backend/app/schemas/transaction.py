"""
Transaction schemas.
"""

from datetime import datetime
from pydantic import BaseModel


class TransactionResponse(BaseModel):
    """Transaction data returned in API responses."""
    id: int
    customer_id: int
    amount: float
    direction: str
    raw_narration: str
    recipient_category: str | None = None
    recipient_type: str | None = None
    spend_theme: str | None = None
    txn_date: datetime

    model_config = {"from_attributes": True}


class TransactionSummary(BaseModel):
    """Summary for analytics."""
    total_debits: float
    total_credits: float
    transaction_count: int
    top_spend_themes: list[dict] = []
    top_recipient_categories: list[dict] = []
