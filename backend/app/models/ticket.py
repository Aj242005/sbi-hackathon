"""
Ticket model — support tickets auto-created from negative surveys.
"""

from datetime import datetime
from sqlalchemy import String, Integer, Boolean, Enum, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class Ticket(Base):
    __tablename__ = "tickets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_survey_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("surveys.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(
        Enum("open", "in_progress", "resolved", name="ticket_status_enum"),
        nullable=False,
        default="open",
    )
    suppress_promotions: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False,
        comment="When True, Acquisition Agent skips this customer for offers"
    )
    description: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Relationships
    customer = relationship("Customer", back_populates="tickets")
    source_survey = relationship("Survey", back_populates="ticket")

    def __repr__(self) -> str:
        return f"<Ticket(id={self.id}, status='{self.status}', suppress={self.suppress_promotions})>"
