"""
Insights schemas — sentiment summaries, churn risk, engagement events.
"""

from datetime import datetime
from pydantic import BaseModel, Field


class SentimentSummary(BaseModel):
    """Aggregated sentiment data for the admin dashboard."""
    total_surveys: int
    average_rating: float
    sentiment_breakdown: dict = Field(
        default_factory=dict,
        description="{'positive': count, 'neutral': count, 'negative': count}"
    )
    recent_negative_surveys: list[dict] = []
    trend: list[dict] = Field(
        default_factory=list,
        description="Time-series data: [{date, avg_rating, count}, ...]"
    )


class ChurnRiskItem(BaseModel):
    """A single customer's churn risk entry."""
    customer_id: int
    customer_name: str
    score: float
    risk_level: str
    days_since_login: int
    triggered_action: str | None = None
    re_engagement_tracked: bool | None = None
    last_scored_at: datetime

    model_config = {"from_attributes": True}


class ChurnRiskSummary(BaseModel):
    """Churn risk overview for the admin dashboard."""
    total_at_risk: int
    critical_count: int
    high_count: int
    medium_count: int
    customers: list[ChurnRiskItem] = []


class EngagementEventResponse(BaseModel):
    """Engagement event for the audit trail view."""
    id: int
    customer_id: int
    agent_source: str
    event_type: str
    payload_json: dict | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class LeadItem(BaseModel):
    """Scored lead for the acquisition dashboard."""
    customer_id: int
    customer_name: str
    email: str
    location: str | None = None
    income_band: str | None = None
    credit_score: int | None = None
    lead_score: float = Field(..., description="Computed lead quality score 0-1")
    top_spend_theme: str | None = None
    recommended_product: str | None = None
    existing_offers: int = 0
    has_active_ticket: bool = False


class LeadListResponse(BaseModel):
    """List of scored leads."""
    total: int
    leads: list[LeadItem] = []
