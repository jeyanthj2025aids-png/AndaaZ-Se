"""Google Gemini vision adapter using the official google-genai SDK."""

from pathlib import Path
import time

from fastapi import status
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
import httpx
from pydantic import BaseModel, Field, ValidationError

from app.core.config import Settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.schemas.media import ExtractedFrame
from app.schemas.vision import (
    FrameVisualAnalysis,
    VisualCookingAction,
    VisualIngredient,
)

logger = get_logger(__name__)

_SYSTEM_INSTRUCTION = (
    "You are a precise culinary visual inspector analyzing single frames from a "
    "cooking video. Report ONLY ingredients, quantities, utensils, equipment, "
    "cooking actions, and visual changes that are directly observable in the frame. "
    "Never invent hidden ingredients or exact measurements that cannot be seen. "
    "When an ingredient identity or quantity is unclear, set estimated_quantity/unit "
    "to null or an approximate value, set uncertainty_label to 'uncertain' or "
    "'approximate', and explain the uncertainty in uncertainty_notes."
)


class _GeminiFramePayload(BaseModel):
    """Structured JSON schema requested from Gemini for a single video frame."""

    visible_ingredients: list[VisualIngredient] = Field(default_factory=list)
    cooking_actions: list[VisualCookingAction] = Field(default_factory=list)
    utensils: list[str] = Field(default_factory=list)
    cooking_equipment: list[str] = Field(default_factory=list)
    cooking_stage: str = Field(min_length=1)
    food_appearance_changes: str | None = None
    observations: str = Field(min_length=1)
    uncertainty_notes: list[str] = Field(default_factory=list)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


_TRANSIENT_API_STATUS_CODES = {429, 500, 503}


class GeminiVisionAdapter:
    """Analyzes extracted cooking video frames via the official Google Gen AI SDK."""

    provider_name = "gemini"

    def __init__(
        self,
        settings: Settings,
        *,
        client: genai.Client | None = None,
        retry_delays: tuple[float, ...] = (1.5, 3.0),
    ) -> None:
        self.settings = settings
        self.model_name = settings.gemini_model
        self._client = client
        self._retry_delays = retry_delays

    def validate_configuration(self) -> None:
        """Ensure GEMINI_API_KEY is configured before starting visual analysis."""
        if self._client is not None:
            return
        if not self.settings.effective_gemini_api_key:
            raise AppError(
                "GEMINI_API_KEY is not configured. Add your Gemini API key to .env "
                "or backend environment variables before running visual analysis.",
                code="gemini_configuration_error",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

    def _get_client(self) -> genai.Client:
        if self._client is not None:
            return self._client
        self.validate_configuration()
        api_key = self.settings.effective_gemini_api_key
        timeout_ms = int(self.settings.gemini_timeout_seconds * 1000)
        self._client = genai.Client(
            api_key=api_key,
            http_options=genai_types.HttpOptions(timeout=timeout_ms),
        )
        return self._client

    @staticmethod
    def _build_prompt(
        frame: ExtractedFrame,
        *,
        previous_summary: str | None,
    ) -> str:
        lines = [
            f"Analyze cooking video frame #{frame.index} captured at timestamp {frame.timestamp_seconds} seconds.",
            f"Set cooking_actions[].timestamp_seconds to {frame.timestamp_seconds} for actions visible in this frame.",
            "Identify visible ingredients, visually reasonable quantity estimates (or null), utensils/cookware, "
            "cooking equipment (stove, induction, mixer, etc.), cooking actions, approximate cooking stage, "
            "changes in food appearance, and any uncertainty notes.",
        ]
        if previous_summary:
            lines.append(
                f"Previous frame context (for noticing visual progression only): {previous_summary}"
            )
        return "\n".join(lines)

    @staticmethod
    def _map_api_error(exc: genai_errors.APIError) -> AppError:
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
                "Gemini API rate limit exceeded. Please wait briefly and retry visual analysis.",
                code="gemini_rate_limit",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        if code in {408, 504}:
            return AppError(
                "Gemini API request timed out while analyzing video frames.",
                code="gemini_timeout",
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            )
        return AppError(
            f"Gemini API request failed (HTTP {code or 'unknown'}): {message}",
            code="gemini_api_error",
            status_code=status.HTTP_502_BAD_GATEWAY,
        )

    def analyze_frame(
        self,
        frame: ExtractedFrame,
        frame_path: Path,
        *,
        previous_summary: str | None = None,
    ) -> FrameVisualAnalysis:
        """Send a single JPEG frame to Gemini and validate structured JSON output."""
        image_bytes = frame_path.read_bytes()
        prompt = self._build_prompt(frame, previous_summary=previous_summary)
        client = self._get_client()

        response = None
        for attempt in range(len(self._retry_delays) + 1):
            try:
                response = client.models.generate_content(
                    model=self.model_name,
                    contents=[
                        genai_types.Part.from_bytes(
                            data=image_bytes,
                            mime_type="image/jpeg",
                        ),
                        prompt,
                    ],
                    config=genai_types.GenerateContentConfig(
                        system_instruction=_SYSTEM_INSTRUCTION,
                        temperature=0.1,
                        response_mime_type="application/json",
                        response_schema=_GeminiFramePayload,
                    ),
                )
                break
            except genai_errors.APIError as exc:
                code = getattr(exc, "code", None)
                if (
                    code in _TRANSIENT_API_STATUS_CODES
                    and attempt < len(self._retry_delays)
                ):
                    delay = self._retry_delays[attempt]
                    logger.warning(
                        "Transient Gemini API HTTP %s on frame %d; retrying in %.1fs",
                        code,
                        frame.index,
                        delay,
                    )
                    if delay > 0:
                        time.sleep(delay)
                    continue
                raise self._map_api_error(exc) from exc
            except (TimeoutError, httpx.TimeoutException) as exc:
                raise AppError(
                    "Gemini API request timed out while analyzing video frame.",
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
                    "Unexpected Gemini SDK failure on frame %d: %s", frame.index, exc
                )
                raise AppError(
                    f"Gemini SDK failed while analyzing frame #{frame.index}: {exc}",
                    code="gemini_api_error",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                ) from exc

        raw_text = (getattr(response, "text", None) or "").strip()
        if not raw_text:
            raise AppError(
                f"Gemini returned an empty response for frame #{frame.index}.",
                code="gemini_invalid_response",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )

        try:
            parsed = _GeminiFramePayload.model_validate_json(raw_text)
        except (ValidationError, ValueError) as exc:
            logger.warning(
                "Malformed Gemini JSON on frame %d: %s", frame.index, exc
            )
            raise AppError(
                f"Gemini returned malformed structured output for frame #{frame.index}.",
                code="gemini_invalid_response",
                status_code=status.HTTP_502_BAD_GATEWAY,
            ) from exc

        return FrameVisualAnalysis(
            frame_index=frame.index,
            frame_storage_key=frame.storage_key,
            timestamp_seconds=frame.timestamp_seconds,
            visible_ingredients=parsed.visible_ingredients,
            cooking_actions=parsed.cooking_actions,
            utensils=parsed.utensils,
            cooking_equipment=parsed.cooking_equipment,
            cooking_stage=parsed.cooking_stage,
            food_appearance_changes=parsed.food_appearance_changes,
            observations=parsed.observations,
            uncertainty_notes=parsed.uncertainty_notes,
            confidence=parsed.confidence,
        )
