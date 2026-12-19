"""Cloudflare Workers AI vision adapter using the official REST API."""

import base64
import json
from pathlib import Path
import re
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
    "'approximate', and explain the uncertainty in uncertainty_notes. "
    "Return ONLY valid JSON matching the requested schema, with no extra prose."
)

_TRANSIENT_API_STATUS_CODES = {429, 500, 502, 503, 504}
_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)

_CLOUDFLARE_JSON_SCHEMA_HINT = {
    "visible_ingredients": [
        {
            "name": "string",
            "estimated_quantity": "string or null",
            "unit": "string or null",
            "uncertainty_label": "certain | approximate | uncertain",
        }
    ],
    "cooking_actions": [
        {
            "action": "string",
            "description": "string",
            "timestamp_seconds": 0.0,
        }
    ],
    "utensils": ["string"],
    "cooking_equipment": ["string"],
    "cooking_stage": "string",
    "food_appearance_changes": "string or null",
    "observations": "string",
    "uncertainty_notes": ["string"],
    "confidence": "number between 0.0 and 1.0 or null",
}


class _CloudflareFramePayload(BaseModel):
    """Structured JSON payload validated from Cloudflare Workers AI output."""

    visible_ingredients: list[VisualIngredient] = Field(default_factory=list)
    cooking_actions: list[VisualCookingAction] = Field(default_factory=list)
    utensils: list[str] = Field(default_factory=list)
    cooking_equipment: list[str] = Field(default_factory=list)
    cooking_stage: str = Field(min_length=1)
    food_appearance_changes: str | None = None
    observations: str = Field(min_length=1)
    uncertainty_notes: list[str] = Field(default_factory=list)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class CloudflareVisionAdapter:
    """Analyzes extracted cooking video frames via Cloudflare Workers AI REST API."""

    provider_name = "cloudflare"

    def __init__(
        self,
        settings: Settings,
        *,
        client: httpx.Client | None = None,
        retry_delays: tuple[float, ...] = (1.5, 3.0),
    ) -> None:
        self.settings = settings
        self.model_name = settings.cloudflare_vision_model
        self._client = client
        self._retry_delays = retry_delays

    def validate_configuration(self) -> None:
        """Ensure CLOUDFLARE_API_TOKEN, CLOUDFLARE_ACCOUNT_ID, and model are configured."""
        if not (self.model_name or "").strip():
            raise AppError(
                "CLOUDFLARE_VISION_MODEL is not configured.",
                code="cloudflare_configuration_error",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        if self._client is not None:
            return
        if (
            not self.settings.effective_cloudflare_api_token
            or not self.settings.effective_cloudflare_account_id
        ):
            raise AppError(
                "CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID must be configured in .env "
                "or backend environment variables before running Cloudflare visual analysis.",
                code="cloudflare_configuration_error",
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
            f"Return ONLY a JSON object matching this schema: {json.dumps(_CLOUDFLARE_JSON_SCHEMA_HINT)}",
        ]
        if previous_summary:
            lines.append(
                f"Previous frame context (for noticing visual progression only): {previous_summary}"
            )
        return "\n".join(lines)

    @staticmethod
    def _extract_error_detail(response: httpx.Response) -> str:
        try:
            body = response.json()
        except ValueError:
            return response.text[:200]
        if isinstance(body, dict):
            errors = body.get("errors")
            if isinstance(errors, list) and errors:
                first = errors[0]
                if isinstance(first, dict):
                    return str(first.get("message") or first)
                return str(first)
            if "error" in body:
                return str(body["error"])
        return str(body)[:200]

    def _map_http_error(self, response: httpx.Response) -> AppError:
        code = response.status_code
        detail = self._extract_error_detail(response)
        lowered = detail.lower()

        if any(
            tok in lowered
            for tok in ("model agreement", "agree", "license", "licence", "terms", "5016")
        ):
            return AppError(
                f"Cloudflare model '{self.model_name}' requires accepting Meta's license agreement first (send prompt='agree' once on this account).",
                code="cloudflare_license_required",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        if code in {401, 403}:
            return AppError(
                f"Cloudflare Workers AI authentication failed (HTTP {code}). Verify CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID.",
                code="cloudflare_auth_error",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )

        if code == 429 or any(tok in lowered for tok in ("quota", "neuron", "daily limit", "rate limit")):
            return AppError(
                "Cloudflare Workers AI rate limit or daily free-tier Neuron quota exceeded. Please wait for quota reset or upgrade plan.",
                code="cloudflare_quota_exceeded",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        if code == 404 or (
            code == 400
            and any(tok in lowered for tok in ("model", "not found", "unsupported", "no such"))
        ):
            return AppError(
                f"Cloudflare model '{self.model_name}' is unsupported or unavailable: {detail}".strip(),
                code="cloudflare_unsupported_model",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        if code in {408, 504}:
            return AppError(
                "Cloudflare Workers AI request timed out while analyzing video frames.",
                code="cloudflare_timeout",
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            )

        return AppError(
            f"Cloudflare Workers AI request failed (HTTP {code}): {detail}".strip(),
            code="cloudflare_api_error",
            status_code=status.HTTP_502_BAD_GATEWAY,
        )

    def _post_ai_run(self, payload: dict, *, frame_index: int) -> dict:
        token = self.settings.effective_cloudflare_api_token
        account_id = self.settings.effective_cloudflare_account_id
        if (not token or not account_id) and self._client is None:
            self.validate_configuration()

        effective_account = account_id or "injected-test-account"
        effective_token = token or "injected-test-token"
        url = (
            f"{self.settings.cloudflare_base_url.rstrip('/')}"
            f"/accounts/{effective_account}/ai/run/{self.model_name}"
        )
        headers = {
            "Authorization": f"Bearer {effective_token}",
            "Content-Type": "application/json",
        }

        for attempt in range(len(self._retry_delays) + 1):
            try:
                if self._client is not None:
                    response = self._client.post(url, headers=headers, json=payload)
                else:
                    with httpx.Client(
                        timeout=self.settings.cloudflare_timeout_seconds
                    ) as client:
                        response = client.post(url, headers=headers, json=payload)
            except httpx.TimeoutException as exc:
                if attempt < len(self._retry_delays):
                    delay = self._retry_delays[attempt]
                    logger.warning(
                        "Cloudflare API timeout on frame %d; retrying in %.1fs",
                        frame_index,
                        delay,
                    )
                    if delay > 0:
                        time.sleep(delay)
                    continue
                raise AppError(
                    "Cloudflare Workers AI request timed out while analyzing video frame.",
                    code="cloudflare_timeout",
                    status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                ) from exc
            except httpx.HTTPError as exc:
                raise AppError(
                    f"Network error communicating with Cloudflare Workers AI: {exc}",
                    code="cloudflare_network_error",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                ) from exc

            if (
                response.status_code in _TRANSIENT_API_STATUS_CODES
                and attempt < len(self._retry_delays)
            ):
                delay = self._retry_delays[attempt]
                logger.warning(
                    "Transient Cloudflare HTTP %s on frame %d; retrying in %.1fs",
                    response.status_code,
                    frame_index,
                    delay,
                )
                if delay > 0:
                    time.sleep(delay)
                continue

            if response.status_code >= 400:
                raise self._map_http_error(response)

            content_type = (response.headers.get("content-type") or "").lower()
            raw_body_text = response.text
            if payload.get("stream") and (
                "text/event-stream" in content_type
                or raw_body_text.lstrip().startswith("data:")
            ):
                body = self._parse_sse_stream(raw_body_text, frame_index=frame_index)
                logger.debug(
                    "Cloudflare ai/run SSE response frame=%d model=%s status=%d",
                    frame_index,
                    self.model_name,
                    response.status_code,
                )
                return body

            try:
                body = response.json()
            except ValueError as exc:
                raise AppError(
                    f"Cloudflare returned invalid JSON payload for frame #{frame_index}.",
                    code="cloudflare_invalid_response",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                ) from exc

            if isinstance(body, dict) and body.get("success") is False:
                raise self._map_http_error(response)

            result_obj = body.get("result") if isinstance(body, dict) else None
            logger.debug(
                "Cloudflare ai/run response frame=%d model=%s status=%d top_keys=%s result_keys=%s",
                frame_index,
                self.model_name,
                response.status_code,
                sorted(body.keys()) if isinstance(body, dict) else type(body).__name__,
                sorted(result_obj.keys())
                if isinstance(result_obj, dict)
                else type(result_obj).__name__,
            )
            return body

        raise AppError(
            f"Cloudflare Workers AI request failed for frame #{frame_index}.",
            code="cloudflare_api_error",
            status_code=status.HTTP_502_BAD_GATEWAY,
        )

    @staticmethod
    def _parse_sse_stream(raw_sse: str, *, frame_index: int) -> dict:
        """Extract final answer from Cloudflare Moondream SSE data events."""
        if not raw_sse or not raw_sse.strip():
            raise AppError(
                f"Cloudflare returned an empty streaming response for frame #{frame_index}.",
                code="cloudflare_invalid_response",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )

        final_answer: str | None = None
        last_chunk_answer: str | None = None

        for raw_line in raw_sse.splitlines():
            line = raw_line.strip()
            if not line.startswith("data:"):
                continue
            event_payload = line[5:].strip()
            if not event_payload or event_payload == "[DONE]":
                continue
            try:
                event = json.loads(event_payload)
            except ValueError:
                logger.warning(
                    "Skipping malformed Cloudflare SSE event on frame=%d",
                    frame_index,
                )
                continue

            if not isinstance(event, dict):
                continue

            output_list = event.get("output")
            if isinstance(output_list, list) and output_list:
                last_item = output_list[-1]
                if isinstance(last_item, dict):
                    ans = last_item.get("answer")
                    if isinstance(ans, str) and ans.strip():
                        final_answer = ans

            chunk = event.get("chunk")
            if isinstance(chunk, dict):
                chunk_ans = chunk.get("answer")
                if isinstance(chunk_ans, str) and chunk_ans.strip():
                    last_chunk_answer = chunk_ans

        resolved = final_answer if final_answer is not None else last_chunk_answer
        if not resolved or not resolved.strip():
            raise AppError(
                f"Cloudflare streaming response returned no answer for frame #{frame_index}.",
                code="cloudflare_invalid_response",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )
        return {"success": True, "result": {"answer": resolved}}

    @staticmethod
    def _parse_model_output(body: dict, *, frame_index: int) -> _CloudflareFramePayload:
        result = body.get("result") if isinstance(body, dict) else None
        raw_output = None
        if isinstance(result, dict):
            raw_output = result.get("response")
            if raw_output is None or raw_output == "":
                raw_output = result.get("answer")

        if isinstance(raw_output, dict):
            try:
                return _CloudflareFramePayload.model_validate(raw_output)
            except ValidationError as exc:
                logger.warning(
                    "Malformed Cloudflare structured dict on frame %d: %s",
                    frame_index,
                    exc,
                )
                raise AppError(
                    f"Cloudflare returned malformed structured output for frame #{frame_index}.",
                    code="cloudflare_invalid_response",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                ) from exc

        raw_text = (raw_output if isinstance(raw_output, str) else "").strip()
        if not raw_text:
            result_keys = (
                sorted(result.keys())
                if isinstance(result, dict)
                else type(result).__name__
            )
            logger.warning(
                "Cloudflare empty output on frame=%d result_keys=%s",
                frame_index,
                result_keys,
            )
            raise AppError(
                f"Cloudflare returned an empty response for frame #{frame_index}.",
                code="cloudflare_invalid_response",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )

        cleaned = _CODE_FENCE_RE.sub("", raw_text).strip()
        if not cleaned.startswith("{"):
            start_idx = cleaned.find("{")
            end_idx = cleaned.rfind("}")
            if start_idx != -1 and end_idx > start_idx:
                cleaned = cleaned[start_idx : end_idx + 1]

        try:
            return _CloudflareFramePayload.model_validate_json(cleaned)
        except (ValidationError, ValueError) as exc:
            logger.warning(
                "Malformed Cloudflare JSON on frame %d: %s", frame_index, exc
            )
            raise AppError(
                f"Cloudflare returned malformed structured output for frame #{frame_index}.",
                code="cloudflare_invalid_response",
                status_code=status.HTTP_502_BAD_GATEWAY,
            ) from exc

    def _is_moondream_model(self) -> bool:
        return self.model_name.strip().lower().startswith("@cf/moondream/")

    def _build_request_payload(
        self,
        *,
        prompt: str,
        image_b64: str,
    ) -> dict:
        data_uri = f"data:image/jpeg;base64,{image_b64}"
        if self._is_moondream_model():
            return {
                "task": "query",
                "image": data_uri,
                "question": f"{_SYSTEM_INSTRUCTION}\n\n{prompt}",
                "reasoning": False,
                "stream": True,
                "temperature": 0.1,
                "max_tokens": 1024,
            }
        return {
            "messages": [
                {"role": "system", "content": _SYSTEM_INSTRUCTION},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {"url": data_uri},
                        },
                    ],
                },
            ],
            "temperature": 0.1,
            "max_tokens": 1024,
        }

    def analyze_frame(
        self,
        frame: ExtractedFrame,
        frame_path: Path,
        *,
        previous_summary: str | None = None,
    ) -> FrameVisualAnalysis:
        """Send a single JPEG frame to Cloudflare Workers AI and validate structured output."""
        image_b64 = base64.b64encode(frame_path.read_bytes()).decode("ascii")
        prompt = self._build_prompt(frame, previous_summary=previous_summary)
        request_payload = self._build_request_payload(
            prompt=prompt,
            image_b64=image_b64,
        )

        body = self._post_ai_run(request_payload, frame_index=frame.index)
        parsed = self._parse_model_output(body, frame_index=frame.index)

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
