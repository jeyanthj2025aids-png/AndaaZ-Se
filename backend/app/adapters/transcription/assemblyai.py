"""AssemblyAI speech-to-text adapter using REST audio upload and async job polling."""

from pathlib import Path
import time

from fastapi import status
import httpx

from app.adapters.transcription.base import (
    ParsedTranscript,
    TranscriptionJobPollResult,
)
from app.core.config import Settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.schemas.transcription import (
    TranscriptSegment,
    TranscriptionLanguageMode,
    TranscriptionStatus,
)

logger = get_logger(__name__)

_SENTENCE_END_CHARS = {".", "?", "!", "।"}
_SEGMENT_GAP_SECONDS = 1.5

_LANGUAGE_TO_ASSEMBLYAI = {
    TranscriptionLanguageMode.TA_IN.value: "ta",
    TranscriptionLanguageMode.EN_IN.value: "en",
    TranscriptionLanguageMode.HI_IN.value: "hi",
}

_ASSEMBLYAI_TO_BCP47 = {
    "ta": TranscriptionLanguageMode.TA_IN.value,
    "en": TranscriptionLanguageMode.EN_IN.value,
    "en_us": TranscriptionLanguageMode.EN_IN.value,
    "en_uk": TranscriptionLanguageMode.EN_IN.value,
    "en_au": TranscriptionLanguageMode.EN_IN.value,
    "hi": TranscriptionLanguageMode.HI_IN.value,
}

_MULTILINGUAL_LIMITATION_NOTE = (
    "AssemblyAI automatic language detection uses assemblyai-stt-3-7 with universal-2 fallback; "
    "Tamil is outside the 32-language native code-switching set, so rapid intra-sentence "
    "Tamil-English or Hindi-English code-switching accuracy is unverified without testing. "
    "Original spoken text is preserved without translation."
)
_SINGLE_LANG_MIXED_NOTE = (
    "Single-language mode preserves the primary spoken script without translation; "
    "embedded English culinary terms inside Tamil or Hindi speech may be transliterated or lower-confidence."
)


def _ms_to_seconds(value: object) -> float | None:
    if value is None:
        return None
    try:
        ms = float(value)
    except (TypeError, ValueError):
        return None
    return round(max(0.0, ms / 1000.0), 3)


def _safe_confidence(value: object) -> float | None:
    if value is None:
        return None
    try:
        conf = float(value)
    except (TypeError, ValueError):
        return None
    return max(0.0, min(1.0, round(conf, 4)))


def _normalize_detected_language(
    raw_code: object,
    *,
    requested_language_mode: str,
) -> str | None:
    if isinstance(raw_code, str) and raw_code.strip():
        cleaned = raw_code.strip().lower()
        return _ASSEMBLYAI_TO_BCP47.get(cleaned, raw_code.strip())
    if requested_language_mode in _LANGUAGE_TO_ASSEMBLYAI:
        return requested_language_mode
    return None


def _build_segments_from_words(
    words: list[dict],
    *,
    detected_language: str | None,
) -> tuple[list[TranscriptSegment], list[float]]:
    segments: list[TranscriptSegment] = []
    all_confidences: list[float] = []

    tokens: list[str] = []
    seg_start: float | None = None
    seg_end: float | None = None
    seg_confs: list[float] = []
    last_end: float | None = None

    def _flush() -> None:
        nonlocal tokens, seg_start, seg_end, seg_confs
        text = " ".join(tokens).strip()
        if text:
            segments.append(
                TranscriptSegment(
                    index=len(segments) + 1,
                    start_time_seconds=seg_start,
                    end_time_seconds=seg_end,
                    text=text,
                    language_code=detected_language,
                    confidence=(
                        round(sum(seg_confs) / len(seg_confs), 4)
                        if seg_confs
                        else None
                    ),
                )
            )
        tokens = []
        seg_start = None
        seg_end = None
        seg_confs = []

    for word in words:
        if not isinstance(word, dict):
            continue
        text = (word.get("text") or "").strip()
        if not text:
            continue

        start_s = _ms_to_seconds(word.get("start"))
        end_s = _ms_to_seconds(word.get("end"))
        conf = _safe_confidence(word.get("confidence"))
        if conf is not None:
            all_confidences.append(conf)

        if (
            start_s is not None
            and last_end is not None
            and (start_s - last_end) > _SEGMENT_GAP_SECONDS
            and tokens
        ):
            _flush()

        if seg_start is None and start_s is not None:
            seg_start = start_s
        if end_s is not None:
            seg_end = end_s
            last_end = end_s
        if conf is not None:
            seg_confs.append(conf)

        tokens.append(text)
        if text[-1] in _SENTENCE_END_CHARS:
            _flush()

    if tokens:
        _flush()

    return segments, all_confidences


def parse_assemblyai_payload(
    payload: dict,
    *,
    requested_language_mode: str,
) -> ParsedTranscript:
    """Parse completed AssemblyAI transcript JSON into normalized ParsedTranscript."""
    transcript_text = (payload.get("text") or "").strip()
    detected_language = _normalize_detected_language(
        payload.get("language_code"),
        requested_language_mode=requested_language_mode,
    )
    detected_languages: list[str] = []
    if detected_language:
        detected_languages.append(detected_language)

    segments: list[TranscriptSegment] = []
    confidences: list[float] = []

    raw_utterances = payload.get("utterances") or []
    raw_words = payload.get("words") or []

    if raw_utterances:
        for utt in raw_utterances:
            if not isinstance(utt, dict):
                continue
            utt_text = (utt.get("text") or "").strip()
            if not utt_text:
                continue
            utt_conf = _safe_confidence(utt.get("confidence"))
            if utt_conf is not None:
                confidences.append(utt_conf)
            segments.append(
                TranscriptSegment(
                    index=len(segments) + 1,
                    start_time_seconds=_ms_to_seconds(utt.get("start")),
                    end_time_seconds=_ms_to_seconds(utt.get("end")),
                    text=utt_text,
                    language_code=detected_language,
                    confidence=utt_conf,
                )
            )
    elif raw_words:
        segments, confidences = _build_segments_from_words(
            raw_words,
            detected_language=detected_language,
        )
    elif transcript_text:
        overall_conf = _safe_confidence(payload.get("confidence"))
        if overall_conf is not None:
            confidences.append(overall_conf)
        duration_s = _ms_to_seconds(payload.get("audio_duration"))
        segments.append(
            TranscriptSegment(
                index=1,
                start_time_seconds=0.0,
                end_time_seconds=duration_s,
                text=transcript_text,
                language_code=detected_language,
                confidence=overall_conf,
            )
        )

    average_confidence = (
        round(sum(confidences) / len(confidences), 4)
        if confidences
        else _safe_confidence(payload.get("confidence"))
    )

    limitation_note: str | None = None
    if (
        requested_language_mode == TranscriptionLanguageMode.AUTO_MULTI.value
        or len(detected_languages) > 1
    ):
        limitation_note = _MULTILINGUAL_LIMITATION_NOTE
    elif requested_language_mode in {
        TranscriptionLanguageMode.TA_IN.value,
        TranscriptionLanguageMode.HI_IN.value,
    }:
        limitation_note = _SINGLE_LANG_MIXED_NOTE

    return ParsedTranscript(
        transcript_text=transcript_text,
        segments=segments,
        detected_language=detected_language,
        detected_languages=detected_languages,
        average_confidence=average_confidence,
        language_limitations_note=limitation_note,
    )


class AssemblyAITranscribeAdapter:
    """AssemblyAI adapter using /v2/upload and asynchronous /v2/transcript polling."""

    provider_name = "assemblyai"

    def __init__(
        self,
        settings: Settings,
        *,
        client: httpx.Client | None = None,
        retry_delays: tuple[float, ...] = (1.0, 2.0),
    ) -> None:
        self.settings = settings
        self._client = client
        self.retry_delays = retry_delays

    def validate_language_mode(self, language_mode: str) -> str:
        """Validate requested language code or detection mode."""
        cleaned = (language_mode or "").strip()
        allowed_modes = set(self.settings.supported_stt_languages) | {
            TranscriptionLanguageMode.AUTO_SINGLE.value,
            TranscriptionLanguageMode.AUTO_MULTI.value,
        }
        if cleaned not in allowed_modes:
            supported_str = ", ".join(sorted(allowed_modes))
            raise AppError(
                f"Unsupported transcription language mode '{cleaned}'. Supported options: {supported_str}.",
                code="unsupported_language",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        return cleaned

    def validate_configuration(self) -> None:
        """Ensure ASSEMBLYAI_API_KEY is configured before starting transcription."""
        if not self.settings.effective_assemblyai_api_key:
            raise AppError(
                "ASSEMBLYAI_API_KEY is not configured. Add your AssemblyAI API key to .env "
                "or backend environment variables before running transcription.",
                code="assemblyai_configuration_error",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

    def _base_url(self) -> str:
        return self.settings.assemblyai_base_url.rstrip("/")

    def _auth_headers(self) -> dict[str, str]:
        api_key = self.settings.effective_assemblyai_api_key
        if not api_key:
            self.validate_configuration()
        assert api_key is not None
        return {"Authorization": api_key}

    def _request_with_retry(
        self,
        method: str,
        path: str,
        *,
        operation: str,
        headers: dict[str, str] | None = None,
        json_body: dict | None = None,
        content: bytes | None = None,
    ) -> dict:
        url = f"{self._base_url()}{path}"
        merged_headers = {**self._auth_headers(), **(headers or {})}
        delays = (0.0, *self.retry_delays)
        last_error: AppError | None = None

        for attempt, delay in enumerate(delays):
            if delay > 0:
                time.sleep(delay)

            try:
                if self._client is not None:
                    response = self._client.request(
                        method,
                        url,
                        headers=merged_headers,
                        json=json_body,
                        content=content,
                    )
                else:
                    with httpx.Client(
                        timeout=self.settings.assemblyai_request_timeout_seconds
                    ) as client:
                        response = client.request(
                            method,
                            url,
                            headers=merged_headers,
                            json=json_body,
                            content=content,
                        )
            except httpx.TimeoutException as exc:
                last_error = AppError(
                    f"AssemblyAI request timed out during {operation}.",
                    code="assemblyai_timeout",
                    status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                )
                if attempt < len(delays) - 1:
                    logger.warning("Retrying AssemblyAI %s after timeout.", operation)
                    continue
                raise last_error from exc
            except httpx.HTTPError as exc:
                last_error = AppError(
                    f"Unable to reach AssemblyAI during {operation}: {exc}",
                    code="assemblyai_network_error",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                )
                if attempt < len(delays) - 1:
                    logger.warning("Retrying AssemblyAI %s after network error.", operation)
                    continue
                raise last_error from exc

            if response.status_code in {401, 403}:
                raise AppError(
                    f"AssemblyAI authentication failed (HTTP {response.status_code}). Verify ASSEMBLYAI_API_KEY.",
                    code="assemblyai_auth_error",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                )

            if response.status_code == 429:
                last_error = AppError(
                    "AssemblyAI rate limit exceeded. Please try again shortly.",
                    code="assemblyai_rate_limited",
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                )
                if attempt < len(delays) - 1:
                    logger.warning("Retrying AssemblyAI %s after HTTP 429.", operation)
                    continue
                raise last_error

            if response.status_code >= 500:
                last_error = AppError(
                    f"AssemblyAI service error during {operation} (HTTP {response.status_code}).",
                    code="assemblyai_error",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                )
                if attempt < len(delays) - 1:
                    logger.warning(
                        "Retrying AssemblyAI %s after HTTP %s.",
                        operation,
                        response.status_code,
                    )
                    continue
                raise last_error

            if response.status_code >= 400:
                detail = ""
                try:
                    detail = str(response.json().get("error") or "")
                except ValueError:
                    detail = response.text[:200]
                raise AppError(
                    f"AssemblyAI rejected {operation} (HTTP {response.status_code}): {detail}".strip(),
                    code="assemblyai_error",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                )

            try:
                return response.json()
            except ValueError as exc:
                raise AppError(
                    f"AssemblyAI returned invalid JSON during {operation}.",
                    code="assemblyai_error",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                ) from exc

        assert last_error is not None
        raise last_error

    def stage_audio(self, video_id: str, local_audio_path: Path) -> tuple[str, str, str]:
        """Upload extracted WAV audio to AssemblyAI /v2/upload and return its upload_url."""
        audio_bytes = local_audio_path.read_bytes()
        data = self._request_with_retry(
            "POST",
            "/v2/upload",
            operation="audio upload",
            headers={"Content-Type": "application/octet-stream"},
            content=audio_bytes,
        )
        upload_url = (data.get("upload_url") or "").strip()
        if not upload_url:
            raise AppError(
                "AssemblyAI upload succeeded without returning an upload_url.",
                code="assemblyai_error",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )
        logger.info("Uploaded WAV audio for video_id=%s to AssemblyAI", video_id)
        return "assemblyai", upload_url, upload_url

    def cleanup_staged_audio(self, bucket: str, key: str) -> None:
        """No-op cleanup for AssemblyAI ephemeral upload URLs."""
        return None

    def start_job(
        self,
        *,
        video_id: str,
        media_uri: str,
        language_mode: str,
    ) -> str:
        """Submit an asynchronous AssemblyAI /v2/transcript job."""
        validated_mode = self.validate_language_mode(language_mode)
        payload: dict = {"audio_url": media_uri}

        if validated_mode in _LANGUAGE_TO_ASSEMBLYAI:
            lang_code = _LANGUAGE_TO_ASSEMBLYAI[validated_mode]
            payload["language_code"] = lang_code
            if lang_code == "ta":
                payload["speech_models"] = ["universal-2"]
            else:
                payload["speech_models"] = ["assemblyai-stt-3-7", "universal-2"]
        else:
            # 'auto' and 'multi' use language detection with universal-2 fallback for Tamil.
            payload["language_detection"] = True
            payload["speech_models"] = ["assemblyai-stt-3-7", "universal-2"]

        data = self._request_with_retry(
            "POST",
            "/v2/transcript",
            operation="transcript submission",
            headers={"Content-Type": "application/json"},
            json_body=payload,
        )
        transcript_id = (data.get("id") or "").strip()
        if not transcript_id:
            raise AppError(
                "AssemblyAI transcript submission did not return a job ID.",
                code="assemblyai_error",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )
        logger.info(
            "Started AssemblyAI job=%s mode=%s for video_id=%s",
            transcript_id,
            validated_mode,
            video_id,
        )
        return transcript_id

    def poll_job(
        self,
        job_name: str,
        *,
        requested_language_mode: str,
    ) -> TranscriptionJobPollResult:
        """Query GET /v2/transcript/{id} and parse completed transcript payload."""
        data = self._request_with_retry(
            "GET",
            f"/v2/transcript/{job_name}",
            operation="transcript polling",
        )
        aai_status = (data.get("status") or "").strip().lower()

        if aai_status == "queued":
            return TranscriptionJobPollResult(status=TranscriptionStatus.QUEUED)
        if aai_status == "processing":
            return TranscriptionJobPollResult(status=TranscriptionStatus.IN_PROGRESS)
        if aai_status == "error":
            return TranscriptionJobPollResult(
                status=TranscriptionStatus.FAILED,
                error_code="assemblyai_job_failed",
                error_message=data.get("error") or "AssemblyAI transcription job failed.",
            )
        if aai_status == "completed":
            parsed = parse_assemblyai_payload(
                data,
                requested_language_mode=requested_language_mode,
            )
            return TranscriptionJobPollResult(
                status=TranscriptionStatus.COMPLETED,
                parsed_transcript=parsed,
            )

        raise AppError(
            f"Unexpected AssemblyAI status '{aai_status}'.",
            code="assemblyai_error",
            status_code=status.HTTP_502_BAD_GATEWAY,
        )
