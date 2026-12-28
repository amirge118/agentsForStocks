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
    assert percent("a", -0.0004).display == "0.0%"
    assert decimal("a", -0.001).display == "0.00"
    shown = [money("a", b) for b in (3421.0, 999.96, 812.4, 0.25)]
    assert [(figure.display, figure.unit) for figure in shown] == [
        ("3.42", "טריליון דולר"),
        ("1.00", "טריליון דולר"),
        ("812.4", "מיליארד דולר"),
        ("250", "מיליון דולר"),
    ]


@pytest.mark.unit
@pytest.mark.parametrize("value", [None, True, "3", float("nan"), float("inf")])
def test_only_a_finite_number_is_known(value: object) -> None:
    assert number(value) is None


@pytest.mark.unit
@pytest.mark.parametrize("value", [1e18, -1e25, 1e300, 10**400, -(10**400)])
def test_an_absurd_figure_is_unknown(value: float) -> None:
    assert number(value) is None
