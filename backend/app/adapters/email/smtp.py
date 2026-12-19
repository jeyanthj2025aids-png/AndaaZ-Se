"""SMTP email adapter with honest configuration reporting."""

from email.message import EmailMessage
import smtplib

from fastapi import status

from app.core.config import EmailProvider, Settings
from app.core.exceptions import AppError
from app.core.logging import get_logger

logger = get_logger(__name__)


class SMTPEmailAdapter:
    """Sends transactional verification and recovery emails via SMTP."""

    provider_name = "smtp"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def is_configured(self) -> bool:
        return bool(
            self.settings.email_provider == EmailProvider.SMTP
            and (self.settings.smtp_host or "").strip()
            and (self.settings.smtp_from_email or "").strip()
        )

    def configuration_error(self) -> str | None:
        if self.is_configured():
            return None
        return (
            "Transactional email provider is not configured. Set EMAIL_PROVIDER=smtp, "
            "SMTP_HOST, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD, and SMTP_FROM_EMAIL "
            "in backend environment configuration."
        )

    def _ensure_configured(self) -> None:
        err = self.configuration_error()
        if err:
            raise AppError(
                err,
                code="email_provider_not_configured",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

    def _send(self, message: EmailMessage) -> None:
        self._ensure_configured()
        host = (self.settings.smtp_host or "").strip()
        port = self.settings.smtp_port
        username = (self.settings.smtp_username or "").strip()
        password = self.settings.effective_smtp_password
        try:
            with smtplib.SMTP(host, port, timeout=15) as server:
                server.ehlo()
                if self.settings.smtp_use_tls:
                    server.starttls()
                    server.ehlo()
                if username and password:
                    server.login(username, password)
                server.send_message(message)
        except Exception as exc:
            logger.error("Failed to send transactional email via %s:%s", host, port)
            raise AppError(
                "Unable to send authentication email right now. Please try again shortly.",
                code="email_delivery_failed",
                status_code=status.HTTP_502_BAD_GATEWAY,
            ) from exc

    def send_verification_email(
        self,
        *,
        recipient_email: str,
        full_name: str,
        verification_url: str,
        expires_minutes: int,
    ) -> None:
        msg = EmailMessage()
        msg["Subject"] = "Verify your Andaaz Se account"
        msg["From"] = (self.settings.smtp_from_email or "").strip()
        msg["To"] = recipient_email
        msg.set_content(
            f"Hello {full_name},\n\n"
            f"Confirm your email ownership for Andaaz Se using the link below "
            f"(expires in {expires_minutes} minutes):\n\n"
            f"{verification_url}\n\n"
            f"If you did not register for Andaaz Se, you can ignore this message."
        )
        self._send(msg)
        logger.info("Sent verification email via SMTP")

    def send_password_reset_email(
        self,
        *,
        recipient_email: str,
        full_name: str,
        reset_url: str,
        expires_minutes: int,
    ) -> None:
        msg = EmailMessage()
        msg["Subject"] = "Reset your Andaaz Se password"
        msg["From"] = (self.settings.smtp_from_email or "").strip()
        msg["To"] = recipient_email
        msg.set_content(
            f"Hello {full_name},\n\n"
            f"Reset your Andaaz Se password using the link below "
            f"(expires in {expires_minutes} minutes):\n\n"
            f"{reset_url}\n\n"
            f"If you did not request a password reset, you can safely ignore this message."
        )
        self._send(msg)
        logger.info("Sent password reset email via SMTP")
