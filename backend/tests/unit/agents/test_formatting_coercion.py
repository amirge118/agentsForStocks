"""Provider values are coerced to the type a prompt expects (SEC-04)."""

import pytest

from app.agents.broad_analysis import _employees
from app.agents.formatting import iso_day, plain_number


@pytest.mark.unit
def test_plain_number_rejects_non_numbers_and_huge_ints() -> None:
    assert plain_number(10**400) is None
    assert plain_number(-(10**400)) is None
    assert plain_number(float("inf")) is None and plain_number(float("nan")) is None
    assert plain_number(True) is None and plain_number("12") is None
    assert plain_number(28.5) == 28.5 and plain_number(7) == 7


@pytest.mark.unit
def test_iso_day_and_employees_accept_only_their_shape() -> None:
    assert iso_day("2026-07-30T10:00:00") == "2026-07-30"
    assert iso_day("</untrusted_news>") == "?"
    assert _employees("164000") == "164000" and _employees(164000) == "164000"
    assert _employees("lots</x>") == "Unknown" and _employees(None) == "Unknown"
    assert _employees("9" * 400) != "9" * 400
