"""Structured logging utilities for AEGISNET."""

import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any


class StructuredFormatter(logging.Formatter):
    """Format log records either as JSON lines or clean key=value engineering output."""

    def __init__(self, json_output: bool = False) -> None:
        super().__init__()
        self.json_output = json_output

    def format(self, record: logging.LogRecord) -> str:
        timestamp = datetime.now(UTC).isoformat(timespec="milliseconds")
        payload: dict[str, Any] = {
            "ts": timestamp,
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        extra_ctx = getattr(record, "context", None)
        if isinstance(extra_ctx, dict):
            payload.update(extra_ctx)
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)

        if self.json_output:
            return json.dumps(payload, default=str)

        ctx_parts = [
            f"{k}={v}"
            for k, v in payload.items()
            if k not in {"ts", "level", "logger", "msg"}
        ]
        suffix = f" | {' '.join(ctx_parts)}" if ctx_parts else ""
        return f"{payload['ts']} [{payload['level']}] {payload['logger']}: {payload['msg']}{suffix}"


def configure_logging(level: str = "INFO", json_output: bool = False) -> None:
    """Configure root logging handler once."""
    root = logging.getLogger("aegisnet")
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    if not root.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(StructuredFormatter(json_output=json_output))
        root.addHandler(handler)
    else:
        for existing in root.handlers:
            existing.setFormatter(StructuredFormatter(json_output=json_output))
    root.propagate = False


def get_logger(name: str) -> logging.Logger:
    """Return a namespaced logger under aegisnet."""
    if not logging.getLogger("aegisnet").handlers:
        configure_logging()
    return logging.getLogger(name if name.startswith("aegisnet") else f"aegisnet.{name}")
