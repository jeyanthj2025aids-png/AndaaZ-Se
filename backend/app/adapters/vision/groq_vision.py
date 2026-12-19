"""Groq vision adapter using Groq's OpenAI-compatible Chat Completions API."""

import base64
from pathlib import Path
import time

from fastapi import status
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

_TRANSIENT_API_STATUS_CODES = {429, 500, 502, 503}

_GROQ_FRAME_JSON_SCHEMA = {
    "name": "frame_visual_analysis",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "visible_ingredients": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "estimated_quantity": {"type": ["string", "null"]},
                        "unit": {"type": ["string", "null"]},
                        "uncertainty_label": {
                            "type": "string",
                            "enum": ["certain", "approximate", "uncertain"],
                        },
                    },
                    "required": [
                        "name",
                        "estimated_quantity",
                        "unit",
                        "uncertainty_label",
                    ],
                    "additionalProperties": False,
                },
            },
            "cooking_actions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "action": {"type": "string"},
                        "description": {"type": "string"},
                        "timestamp_seconds": {"type": "number"},
                    },
                    "required": ["action", "description", "timestamp_seconds"],
                    "additionalProperties": False,
                },
            },
            "utensils": {"type": "array", "items": {"type": "string"}},
            "cooking_equipment": {"type": "array", "items": {"type": "string"}},
            "cooking_stage": {"type": "string"},
            "food_appearance_changes": {"type": ["string", "null"]},
            "observations": {"type": "string"},
            "uncertainty_notes": {"type": "array", "items": {"type": "string"}},
            "confidence": {"type": ["number", "null"]},
        },
        "required": [
            "visible_ingredients",
            "cooking_actions",
            "utensils",
            "cooking_equipment",
            "cooking_stage",
            "food_appearance_changes",
            "observations",
            "uncertainty_notes",
            "confidence",
        ],
        "additionalProperties": False,
    },
}


class _GroqFramePayload(BaseModel):
    """Structured JSON schema requested from Groq for a single video frame."""

    visible_ingredients: list[VisualIngredient] = Field(default_factory=list)
    cooking_actions: list[VisualCookingAction] = Field(default_factory=list)
    utensils: list[str] = Field(default_factory=list)
    cooking_equipment: list[str] = Field(default_factory=list)
    cooking_stage: str = Field(min_length=1)
    food_appearance_changes: str | None = None
    observations: str = Field(min_length=1)
    uncertainty_notes: list[str] = Field(default_factory=list)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class GroqVisionAdapter:
    """Analyzes extracted cooking video frames via Groq vision chat completions."""

    provider_name = "groq"

    def __init__(
        self,
        settings: Settings,
        *,
        client: httpx.Client | None = None,
        retry_delays: tuple[float, ...] = (1.5, 3.0),
    ) -> None:
        self.settings = settings
        self.model_name = settings.groq_vision_model
        self._client = client
        self._retry_delays = retry_delays

    def validate_configuration(self) -> None:
        """Ensure GROQ_API_KEY and model are configured before starting visual analysis."""
        if not (self.model_name or "").strip():
            raise AppError(
                "GROQ_VISION_MODEL is not configured.",
                code="groq_configuration_error",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        if self._client is not None:
            return
        if not self.settings.effective_groq_api_key:
            raise AppError(
                "GROQ_API_KEY is not configured. Add your Groq API key to .env "
                "or backend environment variables before running visual analysis.",
                code="groq_configuration_error",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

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

    def _map_http_error(self, response: httpx.Response) -> AppError:
        code = response.status_code
        detail = ""
        try:
            err_obj = response.json().get("error") or {}
            if isinstance(err_obj, dict):
                detail = str(err_obj.get("message") or "")
            else:
                detail = str(err_obj)
        except ValueError:
            detail = response.text[:200]

        if code in {401, 403}:
            return AppError(
                f"Groq API authentication failed (HTTP {code}). Verify GROQ_API_KEY.",
                code="groq_auth_error",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )
        if code == 429:
            return AppError(
                "Groq API rate limit exceeded. Please wait briefly and retry visual analysis.",
                code="groq_rate_limit",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        if code in {408, 504}:
            return AppError(
                "Groq API request timed out while analyzing video frames.",
                code="groq_timeout",
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            )
        lowered = detail.lower()
        if code == 404 or (
            code == 400
            and any(
                token in lowered
                for token in ("model", "decommissioned", "not supported", "does not support")
            )
        ):
            return AppError(
                f"Groq model '{self.model_name}' is unsupported or unavailable: {detail}".strip(),
                code="groq_unsupported_model",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        return AppError(
            f"Groq API request failed (HTTP {code}): {detail}".strip(),
            code="groq_api_error",
            status_code=status.HTTP_502_BAD_GATEWAY,
        )

    def _post_chat_completion(self, payload: dict, *, frame_index: int) -> dict:
        api_key = self.settings.effective_groq_api_key
        if not api_key and self._client is None:
            self.validate_configuration()
        headers = {
            "Authorization": f"Bearer {api_key or 'injected-test-client'}",
            "Content-Type": "application/json",
        }
        url = f"{self.settings.groq_base_url.rstrip('/')}/chat/completions"

        for attempt in range(len(self._retry_delays) + 1):
            try:
                if self._client is not None:
                    response = self._client.post(url, headers=headers, json=payload)
                else:
                    with httpx.Client(
                        timeout=self.settings.groq_timeout_seconds
                    ) as client:
                        response = client.post(url, headers=headers, json=payload)
            except httpx.TimeoutException as exc:
                if attempt < len(self._retry_delays):
                    delay = self._retry_delays[attempt]
                    logger.warning(
                        "Groq API timeout on frame %d; retrying in %.1fs",
                        frame_index,
                        delay,
                    )
                    if delay > 0:
                        time.sleep(delay)
                    continue
                raise AppError(
                    "Groq API request timed out while analyzing video frame.",
                    code="groq_timeout",
                    status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                ) from exc
            except httpx.HTTPError as exc:
                raise AppError(
                    f"Network error communicating with Groq API: {exc}",
                    code="groq_network_error",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                ) from exc

            if (
                response.status_code in _TRANSIENT_API_STATUS_CODES
                and attempt < len(self._retry_delays)
            ):
                delay = self._retry_delays[attempt]
                logger.warning(
                    "Transient Groq API HTTP %s on frame %d; retrying in %.1fs",
                    response.status_code,
                    frame_index,
                    delay,
                )
                if delay > 0:
                    time.sleep(delay)
                continue

            if response.status_code >= 400:
                raise self._map_http_error(response)

            try:
                return response.json()
            except ValueError as exc:
                raise AppError(
                    f"Groq returned invalid JSON payload for frame #{frame_index}.",
                    code="groq_invalid_response",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                ) from exc

        raise AppError(
            f"Groq API request failed for frame #{frame_index}.",
            code="groq_api_error",
            status_code=status.HTTP_502_BAD_GATEWAY,
        )

    def analyze_frame(
        self,
        frame: ExtractedFrame,
        frame_path: Path,
        *,
        previous_summary: str | None = None,
    ) -> FrameVisualAnalysis:
        """Send a single JPEG frame to Groq and validate structured JSON output."""
        image_b64 = base64.b64encode(frame_path.read_bytes()).decode("ascii")
        prompt = self._build_prompt(frame, previous_summary=previous_summary)

        request_payload = {
            "model": self.model_name,
            "temperature": 0.1,
            "messages": [
                {"role": "system", "content": _SYSTEM_INSTRUCTION},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{image_b64}",
                            },
                        },
                    ],
                },
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": _GROQ_FRAME_JSON_SCHEMA,
            },
        }

        data = self._post_chat_completion(request_payload, frame_index=frame.index)
        choices = data.get("choices") or []
        raw_text = ""
        if choices and isinstance(choices[0], dict):
            message = choices[0].get("message") or {}
            raw_text = (message.get("content") or "").strip()

        if not raw_text:
            raise AppError(
                f"Groq returned an empty response for frame #{frame.index}.",
                code="groq_invalid_response",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )

        try:
            parsed = _GroqFramePayload.model_validate_json(raw_text)
        except (ValidationError, ValueError) as exc:
            logger.warning("Malformed Groq JSON on frame %d: %s", frame.index, exc)
            raise AppError(
                f"Groq returned malformed structured output for frame #{frame.index}.",
                code="groq_invalid_response",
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
