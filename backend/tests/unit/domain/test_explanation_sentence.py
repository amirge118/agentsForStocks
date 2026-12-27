"""Figures are formatted here; the frontend only shows `display`."""

import pytest

from app.domain.explanations.sentence import decimal, money, number, percent, signed


@pytest.mark.unit
def test_figures() -> None:
    assert percent("a", -0.0981).display == "-9.8%"
    assert percent("a", 0.02).display == "+2.0%"
    assert percent("a", 0.445, sign=False).display == "44.5%"
    assert signed("a", 9.25).display == "+9.3"
    assert decimal("a", 1.0).display == "1.00"
    assert [money("a", b).display for b in (3421.0, 812.4, 0.25)] == ["$3.42T", "$812.4B", "$250M"]


@pytest.mark.unit
@pytest.mark.parametrize("value", [None, True, "3", float("nan"), float("inf")])
def test_only_a_finite_number_is_known(value: object) -> None:
    assert number(value) is None
