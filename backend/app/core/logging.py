"""Structured logging utilities for DriftLens."""

from __future__ import annotations

import json
import logging
import os
from datetime import UTC, datetime
from typing import Any


class StructuredFormatter(logging.Formatter):
    """Format log records as single-line JSON objects for structured observability."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        extra_context = getattr(record, "context", None)
        if isinstance(extra_context, dict):
            payload["context"] = extra_context
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def get_logger(name: str, level: str | None = None) -> logging.Logger:
    """Return a configured logger using structured JSON formatting.

    Args:
        name: Logger name (typically ``__name__``).
        level: Optional explicit log level overriding ``DRIFTLENS_LOG_LEVEL``.

    Returns:
        Configured :class:`logging.Logger` instance.
    """
    logger = logging.getLogger(name)
    resolved_level = (level or os.getenv("DRIFTLENS_LOG_LEVEL", "INFO")).upper()
    logger.setLevel(getattr(logging, resolved_level, logging.INFO))

    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(StructuredFormatter())
        logger.addHandler(handler)
        logger.propagate = False

    return logger
