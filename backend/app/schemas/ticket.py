"""
Ticket schemas.
"""

from datetime import datetime
from pydantic import BaseModel


class TicketResponse(BaseModel):
    """Ticket data returned in API responses."""
    id: int
    customer_id: int
    source_survey_id: int | None = None
    status: str
    suppress_promotions: bool
    description: str | None = None
    created_at: datetime
    resolved_at: datetime | None = None

    model_config = {"from_attributes": True}


class TicketUpdateRequest(BaseModel):
    """Request to update a ticket status."""
    status: str  # open, in_progress, resolved
    resolution_notes: str | None = None
