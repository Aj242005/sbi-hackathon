"""
Survey schemas.
"""

from datetime import datetime
from pydantic import BaseModel, Field


class SurveySubmitRequest(BaseModel):
    """Request to submit a customer survey."""
    customer_id: int
    rating: int = Field(..., ge=1, le=5, description="1-5 star rating")
    feedback_text: str | None = Field(None, description="Free-text feedback")


class SurveyResponse(BaseModel):
    """Survey data returned in API responses."""
    id: int
    customer_id: int
    rating: int
    feedback_text: str | None = None
    sentiment: str | None = None
    reason_extracted: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class SurveyAnalysisResult(BaseModel):
    """Result of AI analysis on a survey."""
    survey_id: int
    sentiment: str
    reason_extracted: str
    ticket_created: bool = False
    ticket_id: int | None = None
    promotions_suppressed: bool = False
