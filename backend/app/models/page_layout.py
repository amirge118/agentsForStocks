"""
PageLayout — the block ids a page shows, in order (ADR-0001 §2). One row per page;
no row means the default, which lives in code (domain/inventory/layout.py).
"""

from datetime import datetime

from sqlalchemy import JSON, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.clock import utcnow
from app.models.base import Base


class PageLayout(Base):
    __tablename__ = "page_layouts"

    page: Mapped[str] = mapped_column(String(32), primary_key=True)
    blocks: Mapped[list] = mapped_column(JSON, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    def __repr__(self) -> str:
        return f"<PageLayout {self.page}>"
