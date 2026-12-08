"""The CI guard fails Postgres skips in CI and leaves them alone locally (T-11, G1)."""

import pytest

pytest_plugins = ["pytester"]

POSTGRES_TEST = """
import pytest

pytestmark = pytest.mark.skipif(True, reason="TEST_POSTGRES_URL not set")

def test_pg_one(): pass
def test_pg_two(): pass
"""

OTHER_SKIP_TEST = """
import pytest

@pytest.mark.skip(reason="something else")
def test_other(): pass
"""


def _run(pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch, ci: str | None, source: str):
    if ci is None:
        monkeypatch.delenv("CI", raising=False)
    else:
        monkeypatch.setenv("CI", ci)
    pytester.makepyfile(test_sample=source)
    return pytester.runpytest("-p", "tests.ci_guard", "-p", "no:cacheprovider")


def test_ci_turns_postgres_skips_into_failures(pytester, monkeypatch):
    result = _run(pytester, monkeypatch, "true", POSTGRES_TEST)
    result.assert_outcomes(errors=2)  # skipif fires in setup: pytest reports ERROR
    result.stdout.fnmatch_lines(["*test_pg_one*Postgres test was skipped in CI*"])
    result.stdout.fnmatch_lines(["*test_pg_two*Postgres test was skipped in CI*"])


def test_local_run_keeps_postgres_skips(pytester, monkeypatch):
    _run(pytester, monkeypatch, None, POSTGRES_TEST).assert_outcomes(skipped=2)


def test_ci_leaves_unrelated_skips_alone(pytester, monkeypatch):
    _run(pytester, monkeypatch, "true", OTHER_SKIP_TEST).assert_outcomes(skipped=1)
