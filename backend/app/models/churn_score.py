"""
ChurnScore model — churn risk predictions from the Retention Agent.
"""

from datetime import datetime
from sqlalchemy import String, Integer, Float, Enum, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class ChurnScore(Base):
    __tablename__ = "churn_scores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    score: Mapped[float] = mapped_column(
        Float, nullable=False,
        comment="Churn probability 0.0 to 1.0"
    )
    risk_level: Mapped[str] = mapped_column(
        Enum("low", "medium", "high", "critical", name="risk_level_enum"),
        nullable=False,
    )
    triggered_action: Mapped[str | None] = mapped_column(
        String(500), nullable=True,
        comment="What action was triggered: win_back_offer, proactive_outreach, rm_escalation"
    )
    re_engagement_tracked: Mapped[bool | None] = mapped_column(
        default=None, nullable=True,
        comment="True if customer re-engaged after the triggered action"
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    customer = relationship("Customer", back_populates="churn_scores")

    def __repr__(self) -> str:
        return f"<ChurnScore(id={self.id}, score={self.score}, risk='{self.risk_level}')>"
