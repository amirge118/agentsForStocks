"""
Claim — one testable assumption behind a stored result (ADR-0001 §1, app/domain/claims.py).

Written once and resolved once: on Postgres triggers (migration 0012) refuse every
other update, every delete and TRUNCATE. Only `status`, `status_reason`, `actual_*` and
`resolved_at` ever change, and only from `open`.
"""

from datetime import date, datetime
from uuid import uuid4

from sqlalchemy import Date, DateTime, Float, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.clock import utcnow
from app.models.base import Base


class Claim(Base):
    __tablename__ = "claims"
    __table_args__ = (
        UniqueConstraint(
            "symbol", "agent", "claim_type", "run_date", name="uq_claim_symbol_agent_type_date"
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    # The result behind the claim; the signal is copied because a forced rerun replaces it
    symbol: Mapped[str] = mapped_column(String, nullable=False)
    agent: Mapped[str] = mapped_column(String, nullable=False)
    run_date: Mapped[date] = mapped_column(Date, nullable=False)
    run_id: Mapped[str] = mapped_column(String, nullable=False)
    signal: Mapped[str] = mapped_column(String, nullable=False)
    # The test
    claim_type: Mapped[str] = mapped_column(String, nullable=False)
    rule_version: Mapped[int] = mapped_column(Integer, nullable=False)
    metric: Mapped[str] = mapped_column(String, nullable=False)
    direction: Mapped[str] = mapped_column(String, nullable=False)  # gte | lt | lte
    threshold: Mapped[float] = mapped_column(Float, nullable=False)
    # The last reported figure when the claim was made
    baseline_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    baseline_period: Mapped[date | None] = mapped_column(Date, nullable=True)
    baseline_source: Mapped[str | None] = mapped_column(String, nullable=True)  # fmp | yahoo
    due_event: Mapped[str] = mapped_column(String, nullable=False)
    due_by: Mapped[date] = mapped_column(Date, nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    # Resolution: null until the report decides it
    status: Mapped[str] = mapped_column(
        String, nullable=False, default="open", server_default="open"
    )
    status_reason: Mapped[str | None] = mapped_column(String, nullable=True)
    actual_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    actual_period: Mapped[date | None] = mapped_column(Date, nullable=True)
    actual_source: Mapped[str | None] = mapped_column(String, nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    def __repr__(self) -> str:
        return f"<Claim {self.symbol} {self.agent}/{self.claim_type} {self.run_date} {self.status}>"
