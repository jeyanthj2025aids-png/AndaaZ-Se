"""Transactional email delivery adapters."""

from app.adapters.email.base import EmailAdapter
from app.adapters.email.smtp import SMTPEmailAdapter

__all__ = ["EmailAdapter", "SMTPEmailAdapter"]
