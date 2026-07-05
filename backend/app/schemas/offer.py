"""
Offer schemas.
"""

from datetime import datetime
from pydantic import BaseModel, Field


class OfferResponse(BaseModel):
    """Offer data returned in API responses."""
    id: int
    customer_id: int
    product_name: str
    offer_text: str
    conversion_probability: float
    source_agent: str
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class GenerateCampaignRequest(BaseModel):
    """Request to generate offers for a customer segment."""
    segment_filter: dict | str = Field(
        default=None,
        description="Filter criteria: income_band, credit_score_min, location, or natural language query"
    )
    product_focus: str | None = Field(
        None,
        description="Optional product to focus offers on: credit_card, personal_loan, fd, etc."
    )
    max_customers: int = Field(default=10, ge=1, le=50)


class CampaignResponse(BaseModel):
    """Response after generating a campaign."""
    offers_generated: int
    customer_ids: list[int]
    summary: str
