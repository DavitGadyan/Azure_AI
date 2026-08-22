"""Structured logging with correlation and redaction.

Two rules this module enforces so nobody has to remember them at a call site:

* every log line carries the correlation id of the request that produced it, so a
  user's report of "it gave me the wrong answer at about 11am" is traceable to a
  single run across the API, the agents and Graph;
* nothing that looks like a secret, a token or an email address reaches the log sink.
  Prompts and retrieved passages are institute records — they belong in the audit
  store with access control, not in application logs.
"""

from __future__ import annotations

import logging
import re
import sys
from collections.abc import MutableMapping
from contextvars import ContextVar
from typing import Any

import structlog

correlation_id: ContextVar[str] = ContextVar("correlation_id", default="-")
principal_oid: ContextVar[str] = ContextVar("principal_oid", default="-")

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_BEARER = re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/-]+=*")
_SECRETISH_KEYS = {
    "token",
    "access_token",
    "user_token",
    "id_token",
    "authorization",
    "api_key",
    "client_secret",
    "password",
    "secret",
    "connection_string",
}


def _redact_value(value: Any) -> Any:
    if isinstance(value, str):
        value = _BEARER.sub("Bearer [redacted]", value)
        value = _EMAIL.sub("[email redacted]", value)
        return value
    if isinstance(value, dict):
        return {k: _redact_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact_value(v) for v in value]
    return value


def redact_processor(
    _logger: Any, _method: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    for key in list(event_dict):
        if key.lower() in _SECRETISH_KEYS:
            event_dict[key] = "[redacted]"
        else:
            event_dict[key] = _redact_value(event_dict[key])
    return event_dict


def context_processor(
    _logger: Any, _method: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    event_dict.setdefault("correlation_id", correlation_id.get())
    oid = principal_oid.get()
    if oid != "-":
        event_dict.setdefault("user_oid", oid)
    return event_dict


def configure_logging(level: str = "INFO", *, json_output: bool = True) -> None:
    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=level.upper())
    renderer: Any = (
        structlog.processors.JSONRenderer()
        if json_output
        else structlog.dev.ConsoleRenderer(colors=True)
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            context_processor,
            redact_processor,
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            logging.getLevelNamesMapping()[level.upper()]
        ),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str) -> Any:
    return structlog.get_logger(name)
