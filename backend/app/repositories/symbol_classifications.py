"""SymbolClassificationRepository — the user's corrections, one row per corrected stock."""

from collections.abc import Iterable

from sqlalchemy import delete, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.models.symbol_classification import SymbolClassification


class SymbolClassificationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def all(self, symbols: Iterable[str]) -> dict[str, SymbolClassification]:
        """{symbol: correction} for those of `symbols` that have one."""
        stmt = (
            select(SymbolClassification)
            .where(SymbolClassification.symbol.in_(list(symbols)))
            .execution_options(populate_existing=True)  # save() writes past the identity map
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        return {row.symbol: row for row in rows}

    async def save(self, symbol: str, sector: str | None, niche: str | None) -> None:
        """Insert or replace the whole correction: of two writes the last one wins."""
        dialect = self._session.get_bind().dialect.name
        insert = sqlite.insert if dialect == "sqlite" else postgresql.insert
        values = {"sector": sector, "niche": niche, "updated_at": utcnow()}
        stmt = (
            insert(SymbolClassification)
            .values(symbol=symbol, **values)
            .on_conflict_do_update(index_elements=["symbol"], set_=values)
        )
        await self._session.execute(stmt)

    async def delete(self, symbol: str) -> None:
        await self._session.execute(
            delete(SymbolClassification).where(SymbolClassification.symbol == symbol)
        )
