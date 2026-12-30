"""PageLayoutRepository — the saved layout of a page, replaced as a whole."""

from sqlalchemy import delete, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.models.page_layout import PageLayout


class PageLayoutRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def blocks(self, page: str) -> object:
        """The saved JSON as it is; None without a row."""
        stmt = select(PageLayout.blocks).where(PageLayout.page == page)
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def save(self, page: str, blocks: list[str]) -> None:
        """Insert or replace: of two writes the last one wins, also when both are first."""
        dialect = self._session.get_bind().dialect.name
        insert = sqlite.insert if dialect == "sqlite" else postgresql.insert
        now = utcnow()
        stmt = (
            insert(PageLayout)
            .values(page=page, blocks=blocks, updated_at=now)
            .on_conflict_do_update(
                index_elements=["page"], set_={"blocks": blocks, "updated_at": now}
            )
        )
        await self._session.execute(stmt)

    async def delete(self, page: str) -> None:
        await self._session.execute(delete(PageLayout).where(PageLayout.page == page))
