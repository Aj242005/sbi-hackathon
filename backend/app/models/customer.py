"""
Customer model — core user entity with RBAC role.
"""

from datetime import datetime, date
from sqlalchemy import String, Integer, Enum, DateTime, Date, Float, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    dob: Mapped[date | None] = mapped_column(Date, nullable=True)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    income_band: Mapped[str | None] = mapped_column(
        Enum("low", "medium", "high", "very_high", name="income_band_enum"),
        nullable=True,
    )
    credit_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    role: Mapped[str] = mapped_column(
        Enum("customer", "admin", name="role_enum"),
        nullable=False,
        default="customer",
        index=True,
    )
    account_number: Mapped[str | None] = mapped_column(String(20), unique=True, nullable=True)
    account_balance: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    last_login: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    transactions = relationship("Transaction", back_populates="customer", lazy="selectin")
    offers = relationship("Offer", back_populates="customer", lazy="selectin")
    surveys = relationship("Survey", back_populates="customer", lazy="selectin")
    tickets = relationship("Ticket", back_populates="customer", lazy="selectin")
    churn_scores = relationship("ChurnScore", back_populates="customer", lazy="selectin")

    def __repr__(self) -> str:
        return f"<Customer(id={self.id}, name='{self.name}', role='{self.role}')>"
