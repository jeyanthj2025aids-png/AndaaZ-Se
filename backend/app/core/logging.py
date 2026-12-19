"""Structured logging setup with credential redaction for the Andaaz Se backend."""

import logging
import re
import sys

_SENSITIVE_PATTERNS = [
    (re.compile(r"(Bearer\s+)[A-Za-z0-9._~+/=-]+", re.IGNORECASE), r"\1[REDACTED]"),
    (
        re.compile(
            r"((?:password|token|secret|api_key|smtp_password)\s*[=:]\s*)([^\s,;'\"]+)",
            re.IGNORECASE,
        ),
        r"\1[REDACTED]",
    ),
]


class CredentialRedactingFilter(logging.Filter):
    """Scrub tokens, passwords, and API secrets from log messages."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            rendered = record.getMessage()
            for pattern, repl in _SENSITIVE_PATTERNS:
                rendered = pattern.sub(repl, rendered)
            record.msg = rendered
            record.args = ()
        except Exception:
            pass
        return True


def configure_logging(level: str = "INFO") -> None:
    """Configure root logging format, output stream, and secret redaction."""
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(
        level=numeric_level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
        stream=sys.stdout,
        force=True,
    )
    redactor = CredentialRedactingFilter()
    for handler in logging.getLogger().handlers:
        handler.addFilter(redactor)


def get_logger(name: str) -> logging.Logger:
    """Return a module-scoped logger."""
    return logging.getLogger(name)
