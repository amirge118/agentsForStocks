import pytest

from app.repositories.symbol_classifications import SymbolClassificationRepository


@pytest.mark.unit
async def test_save_replaces_delete_removes_and_all_is_narrowed(db_session) -> None:
    repo = SymbolClassificationRepository(db_session)
    await repo.save("AAPL", "energy", "one")
    await repo.save("AAPL", None, "two")
    await repo.save("JPM", "utilities", None)

    found = await repo.all(["AAPL", "SPY"])
    assert {s: (r.sector, r.niche) for s, r in found.items()} == {"AAPL": (None, "two")}

    await repo.delete("AAPL")
    await repo.delete("AAPL")
    assert set(await repo.all(["AAPL", "JPM"])) == {"JPM"}
