import logging
import re

from app.logging_setup import configure_logging, uvicorn_log_config


def _formatted(record_time: float, message: str = "prices checked") -> str:
    configure_logging()
    handler = logging.getLogger().handlers[0]
    record = logging.LogRecord("app", logging.INFO, __file__, 1, message, None, None)
    record.created = record_time
    return handler.format(record)


def test_log_line_format():
    assert re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d INFO prices checked", _formatted(0))


def test_log_time_is_utc_and_24_hour():
    # 2026-12-06 19:04:05 UTC
    assert _formatted(1796583845).startswith("2026-12-06 19:04:05 ")


def test_configure_twice_keeps_one_handler():
    configure_logging()
    configure_logging()
    assert len(logging.getLogger().handlers) == 1


def test_httpx_is_quiet():
    configure_logging()
    assert logging.getLogger("httpx").level == logging.WARNING
    assert logging.getLogger("httpcore").level == logging.WARNING


def test_uvicorn_uses_the_same_format():
    config = uvicorn_log_config()
    formatter = logging.config.dictConfig  # noqa: F841 (the config must be accepted by dictConfig)
    logging.config.dictConfig(config)
    for name in ["uvicorn", "uvicorn.error", "uvicorn.access"]:
        handler = logging.getLogger(name).handlers[0]
        record = logging.LogRecord(name, logging.INFO, __file__, 1, "started", None, None)
        record.created = 1796583845
        assert handler.format(record) == "2026-12-06 19:04:05 INFO started"
