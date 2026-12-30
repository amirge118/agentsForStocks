"""
SymbolClassification — the user's correction of a stock's sector and niche
(ADR-0001 §3). Display only: nothing that analyses a stock reads it. A null sector
means the provider's.
"""

from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.clock import utcnow
from app.models.base import Base


class SymbolClassification(Base):
    __tablename__ = "symbol_classifications"

    symbol: Mapped[str] = mapped_column(String(10), primary_key=True)
    sector: Mapped[str | None] = mapped_column(String(32))
    niche: Mapped[str | None] = mapped_column(String(40))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    def __repr__(self) -> str:
        return "<SymbolClassification>"  # which stock was corrected stays out of logs
