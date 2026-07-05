"""
Survey model — customer feedback surveys with sentiment analysis.
"""

from datetime import datetime
from sqlalchemy import String, Integer, DateTime, Text, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class Survey(Base):
    __tablename__ = "surveys"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rating: Mapped[int] = mapped_column(Integer, nullable=False, comment="1-5 star rating")
    feedback_text: Mapped[str | None] = mapped_column(Text, nullable=True)

    # AI-analyzed fields (populated by Insight Agent)
    sentiment: Mapped[str | None] = mapped_column(
        String(50), nullable=True,
        comment="positive, neutral, negative — classified by Insight Agent"
    )
    reason_extracted: Mapped[str | None] = mapped_column(
        Text, nullable=True,
        comment="Key reason extracted from feedback text by AI"
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    customer = relationship("Customer", back_populates="surveys")
    ticket = relationship("Ticket", back_populates="source_survey", uselist=False)

    def __repr__(self) -> str:
        return f"<Survey(id={self.id}, rating={self.rating}, sentiment='{self.sentiment}')>"
