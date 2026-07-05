"""
AuditLog model — security audit trail from the Security/Guardrail Agent.
"""

from datetime import datetime
from sqlalchemy import String, Integer, Boolean, DateTime, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor_id: Mapped[int | None] = mapped_column(
        Integer, nullable=True,
        comment="Customer ID of the actor, null for system actions"
    )
    actor_role: Mapped[str] = mapped_column(
        String(50), nullable=False,
        comment="Role of the actor: customer, admin, system"
    )
    action: Mapped[str] = mapped_column(
        String(255), nullable=False,
        comment="What was attempted: balance_check, fd_creation, login, etc."
    )
    endpoint: Mapped[str | None] = mapped_column(
        String(255), nullable=True,
        comment="API endpoint that was called"
    )
    flagged_by_security_agent: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False,
    )
    security_verdict: Mapped[str | None] = mapped_column(
        String(50), nullable=True,
        comment="SAFE, SUSPICIOUS, or BLOCK"
    )
    reason: Mapped[str | None] = mapped_column(
        Text, nullable=True,
        comment="Explanation from the Security Agent"
    )
    ip_address: Mapped[str | None] = mapped_column(String(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    def __repr__(self) -> str:
        return f"<AuditLog(id={self.id}, action='{self.action}', flagged={self.flagged_by_security_agent})>"
