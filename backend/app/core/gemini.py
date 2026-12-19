"""Shared Gemini structured JSON generation and error mapping utilities."""

import time
from typing import TypeVar

from fastapi import status
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import Settings
from app.core.exceptions import AppError
from app.core.logging import get_logger

logger = get_logger(__name__)

_TRANSIENT_API_STATUS_CODES = {429, 500, 503}

SchemaT = TypeVar("SchemaT", bound=BaseModel)


def validate_gemini_configuration(
    settings: Settings, *, client: genai.Client | None = None
) -> None:
    """Ensure GEMINI_API_KEY is set when no injected test client is provided."""
    if client is not None:
        return
    if not settings.effective_gemini_api_key:
        raise AppError(
            "GEMINI_API_KEY is not configured. Add your Gemini API key to .env "
            "or backend environment variables.",
            code="gemini_configuration_error",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )


def create_gemini_client(settings: Settings) -> genai.Client:
    """Construct a configured google-genai client with request timeout."""
    validate_gemini_configuration(settings)
    timeout_ms = int(settings.gemini_timeout_seconds * 1000)
    return genai.Client(
        api_key=settings.effective_gemini_api_key,
        http_options=genai_types.HttpOptions(timeout=timeout_ms),
    )


def map_gemini_api_error(
    exc: genai_errors.APIError, *, action_label: str = "request"
) -> AppError:
    """Map Gemini SDK APIError codes into consistent Andaaz Se AppErrors."""
    code = getattr(exc, "code", None)
    message = getattr(exc, "message", None) or str(exc)
    if code in {401, 403}:
        return AppError(
            f"Gemini API authentication failed (HTTP {code}). Verify GEMINI_API_KEY.",
            code="gemini_auth_error",
            status_code=status.HTTP_502_BAD_GATEWAY,
        )
    if code == 429:
        return AppError(
            f"Gemini API rate limit exceeded during {action_label}. Please wait briefly and retry.",
            code="gemini_rate_limit",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )
    if code in {408, 504}:
        return AppError(
            f"Gemini API request timed out during {action_label}.",
            code="gemini_timeout",
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
        )
    return AppError(
        f"Gemini API request failed (HTTP {code or 'unknown'}): {message}",
        code="gemini_api_error",
        status_code=status.HTTP_502_BAD_GATEWAY,
    )


def generate_structured_with_gemini(
    *,
    client: genai.Client,
    model_name: str,
    prompt: str,
    system_instruction: str,
    schema_cls: type[SchemaT],
    temperature: float,
    retry_delays: tuple[float, ...],
    context_label: str,
    action_label: str = "request",
) -> SchemaT:
    """Invoke Gemini structured JSON output with retry backoff and strict Pydantic validation."""
    response = None
    for attempt in range(len(retry_delays) + 1):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=genai_types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    temperature=temperature,
                    response_mime_type="application/json",
                    response_schema=schema_cls,
                ),
            )
            break
        except genai_errors.APIError as exc:
            code = getattr(exc, "code", None)
            if code in _TRANSIENT_API_STATUS_CODES and attempt < len(retry_delays):
                delay = retry_delays[attempt]
                logger.warning(
                    "Transient Gemini API HTTP %s during %s; retrying in %.1fs",
                    code,
                    context_label,
                    delay,
                )
                if delay > 0:
                    time.sleep(delay)
                continue
            raise map_gemini_api_error(exc, action_label=action_label) from exc
        except (TimeoutError, httpx.TimeoutException) as exc:
            raise AppError(
                f"Gemini API request timed out during {context_label}.",
                code="gemini_timeout",
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            ) from exc
        except httpx.HTTPError as exc:
            raise AppError(
                f"Network error communicating with Gemini API: {exc}",
                code="gemini_network_error",
                status_code=status.HTTP_502_BAD_GATEWAY,
            ) from exc
        except Exception as exc:
            logger.exception(
                "Unexpected Gemini SDK failure during %s: %s",
                context_label,
                exc,
            )
            raise AppError(
                f"Gemini SDK failed during {context_label}: {exc}",
                code="gemini_api_error",
                status_code=status.HTTP_502_BAD_GATEWAY,
            ) from exc

    raw_text = (getattr(response, "text", None) or "").strip()
    if not raw_text:
        raise AppError(
            f"Gemini returned an empty response during {context_label}.",
            code="gemini_invalid_response",
            status_code=status.HTTP_502_BAD_GATEWAY,
        )

    try:
        return schema_cls.model_validate_json(raw_text)
    except (ValidationError, ValueError) as exc:
        logger.warning("Malformed Gemini JSON during %s: %s", context_label, exc)
        raise AppError(
            f"Gemini returned malformed structured output during {context_label}.",
            code="gemini_invalid_response",
            status_code=status.HTTP_502_BAD_GATEWAY,
        ) from exc
