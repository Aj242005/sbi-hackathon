"""
EngagementEvent model — audit trail of all agent-to-agent handoffs.
This is the key demo artifact proving the system is truly "agentic."
"""

from datetime import datetime
from sqlalchemy import String, Integer, DateTime, Text, ForeignKey, JSON
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class EngagementEvent(Base):
    __tablename__ = "engagement_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_source: Mapped[str] = mapped_column(
        String(50), nullable=False,
        comment="Which agent published this event"
    )
    event_type: Mapped[str] = mapped_column(
        String(100), nullable=False, index=True,
        comment="e.g. customer_preferences, usage_patterns, churn_risk_detected, upsell_signal"
    )
    payload_json: Mapped[dict | None] = mapped_column(
        JSON, nullable=True,
        comment="Structured event payload — the context handed off between agents"
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    def __repr__(self) -> str:
        return f"<EngagementEvent(id={self.id}, agent='{self.agent_source}', type='{self.event_type}')>"
