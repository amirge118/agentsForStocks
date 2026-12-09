"""
CI guard: a skipped Postgres test is a failure when running in CI.

Postgres tests skip themselves with the reason "TEST_POSTGRES_URL not set". Locally
that is fine. In CI (CI=true, which GitHub Actions sets) it would mean a broken
TEST_POSTGRES_URL or service quietly turns the whole Postgres suite into skips while
the run stays green. The guard is reason-based, so it covers every test file that
uses the same skip reason without a list of tests.
"""

import os

import pytest

POSTGRES_SKIP_REASON = "TEST_POSTGRES_URL not set"


def _in_ci() -> bool:
    return os.environ.get("CI", "").strip().lower() in {"1", "true"}


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo):
    outcome = yield
    report = outcome.get_result()
    if not (_in_ci() and report.skipped and isinstance(report.longrepr, tuple)):
        return
    if POSTGRES_SKIP_REASON not in str(report.longrepr[-1]):
        return
    report.outcome = "failed"
    report.longrepr = (
        f"{item.nodeid}: Postgres test was skipped in CI ({POSTGRES_SKIP_REASON}). "
        "CI must run these tests: check that TEST_POSTGRES_URL is set and the "
        "postgres service is healthy."
    )
