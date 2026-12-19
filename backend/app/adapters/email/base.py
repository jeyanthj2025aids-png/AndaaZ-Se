"""Email provider abstraction for verification and password recovery links."""

from typing import Protocol


class EmailAdapter(Protocol):
    """Contract for sending transactional authentication emails."""

    provider_name: str

    def is_configured(self) -> bool:
        """Return True when real email delivery credentials are configured."""
        ...

    def configuration_error(self) -> str | None:
        """Describe missing configuration when provider is unavailable."""
        ...

    def send_verification_email(
        self,
        *,
        recipient_email: str,
        full_name: str,
        verification_url: str,
        expires_minutes: int,
    ) -> None:
        """Deliver an email ownership verification link."""
        ...

    def send_password_reset_email(
        self,
        *,
        recipient_email: str,
        full_name: str,
        reset_url: str,
        expires_minutes: int,
    ) -> None:
        """Deliver a single-use password reset link."""
        ...
