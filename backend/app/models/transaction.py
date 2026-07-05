"""
Transaction model — customer transactions with narration classification fields.
"""

from datetime import datetime
from sqlalchemy import String, Integer, Float, Enum, DateTime, Text, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    direction: Mapped[str] = mapped_column(
        Enum("debit", "credit", name="direction_enum"),
        nullable=False,
    )
    raw_narration: Mapped[str] = mapped_column(Text, nullable=False)

    # NLP-classified fields (populated by Acquisition Agent or seed script)
    recipient_category: Mapped[str | None] = mapped_column(
        String(100), nullable=True,
        comment="merchant, peer-to-peer, rent, utility, education, insurance, investment, EMI, etc."
    )
    recipient_type: Mapped[str | None] = mapped_column(
        Enum("business", "individual", name="recipient_type_enum"),
        nullable=True,
    )
    spend_theme: Mapped[str | None] = mapped_column(
        String(100), nullable=True,
        comment="lifestyle, essentials, savings-oriented, investment-oriented"
    )
    txn_date: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)

    # Relationships
    customer = relationship("Customer", back_populates="transactions")

    def __repr__(self) -> str:
        return f"<Transaction(id={self.id}, amount={self.amount}, direction='{self.direction}')>"
