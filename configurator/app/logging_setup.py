"""One log line format for the app and uvicorn: YYYY-MM-DD HH:MM:SS LEVEL message, 24-hour, UTC."""

import logging
import logging.config
import time

LOG_FORMAT = "%(asctime)s %(levelname)s %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


class UTCFormatter(logging.Formatter):
    converter = time.gmtime


def _formatter() -> logging.Formatter:
    return UTCFormatter(LOG_FORMAT, DATE_FORMAT)


def configure_logging() -> None:
    root = logging.getLogger()
    for handler in list(root.handlers):
        root.removeHandler(handler)
    handler = logging.StreamHandler()
    handler.setFormatter(_formatter())
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    # httpx2 logs every request URL at INFO; the URLs hold no secret, but the noise is not wanted.
    for name in ("httpx", "httpx2", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)


def uvicorn_log_config() -> dict:
    """uvicorn's log_config, with the same format as the app."""
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {"default": {"()": UTCFormatter, "fmt": LOG_FORMAT, "datefmt": DATE_FORMAT}},
        "handlers": {"default": {"class": "logging.StreamHandler", "formatter": "default", "stream": "ext://sys.stdout"}},
        "loggers": {
            name: {"handlers": ["default"], "level": "INFO", "propagate": False}
            for name in ("uvicorn", "uvicorn.error", "uvicorn.access")
        },
    }
