import json
import logging

import pytest

from app.core.logging import (
    REDACTED,
    ContextFilter,
    JsonFormatter,
    TextFormatter,
    configure_logging,
    scrub,
)


def _record(**extra) -> logging.LogRecord:
    record = logging.LogRecord(
        "app.agents.runner", logging.ERROR, __file__, 1, "Agent run failed", (), None
    )
    for key, value in extra.items():
        setattr(record, key, value)
    return record


@pytest.mark.unit
def test_text_format_appends_extra_fields() -> None:
    """Regression: the plain stdlib format dropped symbol / run_id / error."""
    line = TextFormatter().format(
        _record(agent="moat", symbol="AAPL", run_id="r-1", error="HTTP 403")
    )
    assert line.endswith(
        "ERROR app.agents.runner Agent run failed agent=moat symbol=AAPL run_id=r-1 error=HTTP 403"
    )


@pytest.mark.unit
def test_text_format_without_extras_is_unchanged() -> None:
    assert TextFormatter().format(_record()).endswith("app.agents.runner Agent run failed")


@pytest.mark.unit
def test_json_format_is_one_parseable_object() -> None:
    payload = json.loads(JsonFormatter().format(_record(symbol="AAPL", counts={"failed": 1})))
    assert payload["level"] == "ERROR"
    assert payload["logger"] == "app.agents.runner"
    assert payload["message"] == "Agent run failed"
    assert payload["symbol"] == "AAPL"
    assert payload["counts"] == {"failed": 1}
    assert payload["ts"].endswith("+00:00")


@pytest.mark.unit
def test_json_format_includes_exceptions_and_unserialisable_values() -> None:
    try:
        raise RuntimeError("boom")
    except RuntimeError:
        import sys

        record = _record(when=object())
        record.exc_info = sys.exc_info()
    payload = json.loads(JsonFormatter().format(record))
    assert "RuntimeError: boom" in payload["exc_info"]
    assert payload["when"].startswith("<object")


@pytest.mark.unit
@pytest.mark.parametrize(
    "key",
    [
        "api_key",
        "authorization",
        "openviking_api_key",
        "TOKEN",
        "password",
        "access_token",
        "password_hash",
        "fmp_apikey",
    ],
)
def test_sensitive_extras_are_redacted(key: str) -> None:
    record = _record(**{key: "s3cret"})
    assert "s3cret" not in TextFormatter().format(record)
    assert json.loads(JsonFormatter().format(record))[key] == REDACTED


@pytest.mark.unit
def test_configure_logging_is_idempotent_and_keeps_foreign_handlers() -> None:
    root = logging.getLogger()
    foreign = logging.NullHandler()
    root.addHandler(foreign)
    saved_level = root.level
    try:
        configure_logging("json", "warning")
        configure_logging("text", "debug")
        ours = [h for h in root.handlers if getattr(h, "_agents_for_stocks_handler", False)]
        assert len(ours) == 1
        assert isinstance(ours[0].formatter, TextFormatter)
        assert foreign in root.handlers
        assert root.level == logging.DEBUG
    finally:
        root.removeHandler(foreign)
        for h in [h for h in root.handlers if getattr(h, "_agents_for_stocks_handler", False)]:
            root.removeHandler(h)
        root.setLevel(saved_level)


@pytest.mark.unit
@pytest.mark.parametrize(
    "text,expected",
    [
        (
            "GET https://fmp/api/v3/profile/AAPL?limit=5&apikey=abc123 200",
            "GET https://fmp/api/v3/profile/AAPL?limit=5&apikey=*** 200",
        ),
        ("token=xyz password=hunter2", "token=*** password=***"),
        ("API_KEY=k1&x=1", "API_KEY=***&x=1"),
        ("symbol=AAPL limit=5", "symbol=AAPL limit=5"),
    ],
)
def test_scrub_removes_secrets_from_urls_and_text(text: str, expected: str) -> None:
    assert scrub(text) == expected


@pytest.mark.unit
def test_formatted_messages_never_contain_url_secrets() -> None:
    """Regression: httpx logged FMP request URLs including ?apikey=<key> at INFO."""
    record = logging.LogRecord(
        "httpx",
        logging.INFO,
        __file__,
        1,
        "HTTP Request: GET %s",
        ("https://x/y?apikey=LEAK",),
        None,
    )
    assert "LEAK" not in TextFormatter().format(record)
    assert "LEAK" not in JsonFormatter().format(record)


@pytest.mark.unit
def test_configure_logging_quiets_url_logging_libraries() -> None:
    root = logging.getLogger()
    saved = root.level
    try:
        configure_logging("text", "info")
        assert logging.getLogger("httpx").level == logging.WARNING
        assert logging.getLogger("httpcore").level == logging.WARNING
    finally:
        for h in [h for h in root.handlers if getattr(h, "_agents_for_stocks_handler", False)]:
            root.removeHandler(h)
        root.setLevel(saved)


@pytest.mark.unit
@pytest.mark.parametrize(
    "key", ["input_tokens", "output_tokens", "cache_read_tokens", "max_tokens", "tokenizer"]
)
def test_token_counters_are_not_redacted(key: str) -> None:
    """Regression: substring matching turned every `*_tokens` count into ***."""
    assert json.loads(JsonFormatter().format(_record(**{key: 1200})))[key] == 1200


@pytest.mark.unit
def test_run_context_is_added_to_every_record() -> None:
    from app.core.context import bind

    record = _record(agent="explicit")
    with bind(pipeline_run_id="p1", run_id="r1", agent="moat"):
        assert ContextFilter().filter(record) is True
    payload = json.loads(JsonFormatter().format(record))
    assert (payload["pipeline_run_id"], payload["run_id"]) == ("p1", "r1")
    assert payload["agent"] == "explicit"  # an explicit extra= value wins


@pytest.mark.unit
def test_uvicorn_logs_go_through_our_handler() -> None:
    root = logging.getLogger()
    saved = root.level
    access = logging.getLogger("uvicorn.access")
    access.addHandler(logging.NullHandler())
    access.propagate = False
    try:
        configure_logging("json", "info")
        assert access.handlers == [] and access.propagate is True
        ours = [h for h in root.handlers if getattr(h, "_agents_for_stocks_handler", False)]
        assert any(isinstance(f, ContextFilter) for f in ours[0].filters)
        assert logging.getLogger("httpx2").level == logging.WARNING
    finally:
        for h in [h for h in root.handlers if getattr(h, "_agents_for_stocks_handler", False)]:
            root.removeHandler(h)
        root.setLevel(saved)


@pytest.mark.unit
def test_the_access_log_drops_the_symbol_of_a_correction() -> None:
    """A correction is the user's own: which stock has one stays out of the logs."""
    configure_logging()
    access = logging.getLogger("uvicorn.access")
    lines: list[str] = []

    class Keep(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            lines.append(record.getMessage())

    handler, level = Keep(), access.level
    access.addHandler(handler)
    access.setLevel(logging.INFO)
    try:
        for path in ("/api/v1/symbols/JPM/classification?x=1", "/api/v1/symbols/JPM/prices"):
            access.info('%s - "%s %s HTTP/%s" %d', "1.2.3.4:5", "PUT", path, "1.1", 200)
    finally:
        access.removeHandler(handler)
        access.setLevel(level)

    assert lines == [
        '1.2.3.4:5 - "PUT /api/v1/symbols/{symbol}/classification?x=1 HTTP/1.1" 200',
        '1.2.3.4:5 - "PUT /api/v1/symbols/JPM/prices HTTP/1.1" 200',
    ]
