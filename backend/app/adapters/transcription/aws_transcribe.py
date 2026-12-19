"""Amazon Transcribe speech-to-text adapter with S3 audio staging."""

import json
from pathlib import Path
import re
import uuid

import boto3
from botocore.exceptions import (
    BotoCoreError,
    ClientError,
    EndpointConnectionError,
    NoCredentialsError,
    PartialCredentialsError,
)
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
_MULTILINGUAL_LIMITATION_NOTE = (
    "Amazon Transcribe switches languages across segments (IdentifyMultipleLanguages, "
    "recommended for >=30s of speech) and may not reliably transcribe rapid intra-sentence "
    "Tamil-English or Hindi-English code-switching. Original spoken text is preserved without translation."
)
_SINGLE_LANG_MIXED_NOTE = (
    "Single-language mode preserves the primary spoken script without translation; "
    "embedded English culinary terms inside Tamil or Hindi speech may be transliterated or lower-confidence."
)


def _safe_float(value: object) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _join_tokens(tokens: list[tuple[str, bool]]) -> str:
    """Join pronunciation and punctuation tokens with clean spacing."""
    parts: list[str] = []
    for content, is_punctuation in tokens:
        if not content:
            continue
        if is_punctuation and parts:
            parts[-1] = f"{parts[-1]}{content}"
        else:
            parts.append(content)
    return " ".join(parts).strip()


def parse_aws_transcribe_payload(
    payload: dict,
    *,
    requested_language_mode: str,
) -> ParsedTranscript:
    """Parse raw Amazon Transcribe JSON output without translating or altering words."""
    results = payload.get("results") or {}
    transcripts = results.get("transcripts") or []
    transcript_text = ""
    if transcripts and isinstance(transcripts[0], dict):
        transcript_text = (transcripts[0].get("transcript") or "").strip()

    raw_items: list[dict] = results.get("items") or []
    pronunciation_confidences: list[float] = []
    detected_languages: list[str] = []

    def _record_lang(code: str | None) -> None:
        if code and code not in detected_languages:
            detected_languages.append(code)

    detected_language = results.get("language_code")
    _record_lang(detected_language)

    lang_id_entries = results.get("language_identification") or []
    if not detected_language and lang_id_entries and isinstance(lang_id_entries[0], dict):
        detected_language = lang_id_entries[0].get("code")
    for entry in lang_id_entries:
        if isinstance(entry, dict):
            _record_lang(entry.get("code"))

    if not detected_language and requested_language_mode in {
        TranscriptionLanguageMode.TA_IN.value,
        TranscriptionLanguageMode.EN_IN.value,
        TranscriptionLanguageMode.HI_IN.value,
    }:
        detected_language = requested_language_mode
        _record_lang(detected_language)

    for item in raw_items:
        _record_lang(item.get("language_code"))
        if item.get("type") == "pronunciation":
            alts = item.get("alternatives") or []
            if alts and isinstance(alts[0], dict):
                conf = _safe_float(alts[0].get("confidence"))
                if conf is not None:
                    pronunciation_confidences.append(conf)

    segments: list[TranscriptSegment] = []
    raw_audio_segments: list[dict] = results.get("audio_segments") or []

    if raw_audio_segments:
        for idx, seg in enumerate(raw_audio_segments, start=1):
            seg_text = (seg.get("transcript") or "").strip()
            if not seg_text:
                continue
            seg_lang = seg.get("language_code")
            _record_lang(seg_lang)

            seg_confs: list[float] = []
            for item_idx in seg.get("items") or []:
                if isinstance(item_idx, int) and 0 <= item_idx < len(raw_items):
                    ref_item = raw_items[item_idx]
                    if not seg_lang:
                        seg_lang = ref_item.get("language_code")
                    if ref_item.get("type") == "pronunciation":
                        alts = ref_item.get("alternatives") or []
                        if alts:
                            conf = _safe_float(alts[0].get("confidence"))
                            if conf is not None:
                                seg_confs.append(conf)

            avg_seg_conf = (
                round(sum(seg_confs) / len(seg_confs), 4) if seg_confs else None
            )
            segments.append(
                TranscriptSegment(
                    index=idx,
                    start_time_seconds=_safe_float(seg.get("start_time")),
                    end_time_seconds=_safe_float(seg.get("end_time")),
                    text=seg_text,
                    language_code=seg_lang or detected_language,
                    confidence=avg_seg_conf,
                )
            )
    elif raw_items:
        tokens: list[tuple[str, bool]] = []
        seg_start: float | None = None
        seg_end: float | None = None
        seg_confs: list[float] = []
        seg_lang: str | None = None
        last_end: float | None = None

        def _flush_segment() -> None:
            nonlocal tokens, seg_start, seg_end, seg_confs, seg_lang
            text = _join_tokens(tokens)
            if text:
                segments.append(
                    TranscriptSegment(
                        index=len(segments) + 1,
                        start_time_seconds=seg_start,
                        end_time_seconds=seg_end,
                        text=text,
                        language_code=seg_lang or detected_language,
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
            seg_lang = None

        for item in raw_items:
            item_type = item.get("type")
            alts = item.get("alternatives") or []
            content = (alts[0].get("content") if alts else "") or ""
            is_punct = item_type == "punctuation"
            start_t = _safe_float(item.get("start_time"))
            end_t = _safe_float(item.get("end_time"))

            if (
                not is_punct
                and start_t is not None
                and last_end is not None
                and (start_t - last_end) > _SEGMENT_GAP_SECONDS
                and tokens
            ):
                _flush_segment()

            if seg_start is None and start_t is not None:
                seg_start = start_t
            if end_t is not None:
                seg_end = end_t
                last_end = end_t
            if not seg_lang and item.get("language_code"):
                seg_lang = item.get("language_code")
            if not is_punct and alts:
                conf = _safe_float(alts[0].get("confidence"))
                if conf is not None:
                    seg_confs.append(conf)

            tokens.append((content, is_punct))
            if is_punct and content in _SENTENCE_END_CHARS:
                _flush_segment()

        if tokens:
            _flush_segment()

    average_confidence = (
        round(sum(pronunciation_confidences) / len(pronunciation_confidences), 4)
        if pronunciation_confidences
        else None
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


class AmazonTranscribeAdapter:
    """Amazon Transcribe adapter using S3 staging and asynchronous job polling."""

    provider_name = "aws_transcribe"

    def __init__(
        self,
        settings: Settings,
        *,
        session: boto3.session.Session | None = None,
    ) -> None:
        self.settings = settings
        self._session = session

    def _get_session(self) -> boto3.session.Session:
        if self._session is None:
            self._session = boto3.session.Session(region_name=self.settings.aws_region)
        return self._session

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
        """Ensure AWS region, S3 staging bucket, and credentials are available."""
        if not (self.settings.aws_region or "").strip():
            raise AppError(
                "AWS_REGION is not configured. Set AWS_REGION in the backend environment before using Amazon Transcribe.",
                code="aws_configuration_error",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        if not self.settings.effective_transcribe_bucket:
            raise AppError(
                "AWS_TRANSCRIBE_S3_BUCKET (or S3_BUCKET_NAME) is not configured. "
                "Amazon Transcribe batch jobs require an S3 bucket in the same AWS region.",
                code="aws_configuration_error",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        session = self._get_session()
        try:
            credentials = session.get_credentials()
            if credentials is None:
                raise NoCredentialsError()
            frozen = credentials.get_frozen_credentials()
            if not frozen.access_key or not frozen.secret_key:
                raise PartialCredentialsError(
                    provider="aws", cred_var="AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY"
                )
        except (NoCredentialsError, PartialCredentialsError) as exc:
            raise AppError(
                "AWS credentials are missing or incomplete. Configure standard AWS credentials "
                "(AWS_ACCESS_KEY_ID/AWS_SECRET_ACCESS_KEY, AWS_PROFILE, or IAM role) in the backend environment.",
                code="aws_credentials_missing",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            ) from exc

    def _s3_client(self):
        return self._get_session().client("s3", region_name=self.settings.aws_region)

    def _transcribe_client(self):
        return self._get_session().client(
            "transcribe", region_name=self.settings.aws_region
        )

    @staticmethod
    def _translate_aws_error(exc: Exception, *, operation: str) -> AppError:
        if isinstance(exc, (NoCredentialsError, PartialCredentialsError)):
            return AppError(
                "AWS credentials are missing or incomplete.",
                code="aws_credentials_missing",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        if isinstance(exc, EndpointConnectionError):
            return AppError(
                f"Unable to reach AWS during {operation}: {exc}",
                code="aws_network_error",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )
        if isinstance(exc, ClientError):
            err_info = exc.response.get("Error") or {}
            aws_code = err_info.get("Code", "ClientError")
            aws_msg = err_info.get("Message", str(exc))
            if aws_code in {"AccessDenied", "AccessDeniedException", "UnrecognizedClientException"}:
                return AppError(
                    f"AWS permissions or credentials rejected during {operation} ({aws_code}): {aws_msg}",
                    code="aws_permissions_error",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                )
            return AppError(
                f"Amazon Transcribe/S3 error during {operation} ({aws_code}): {aws_msg}",
                code="aws_transcribe_error",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )
        if isinstance(exc, BotoCoreError):
            return AppError(
                f"AWS SDK failure during {operation}: {exc}",
                code="aws_transcribe_error",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )
        return AppError(
            f"Unexpected AWS failure during {operation}: {exc}",
            code="aws_transcribe_error",
            status_code=status.HTTP_502_BAD_GATEWAY,
        )

    def stage_audio(self, video_id: str, local_audio_path: Path) -> tuple[str, str, str]:
        """Upload extracted WAV audio to S3 staging bucket for Amazon Transcribe."""
        bucket = self.settings.effective_transcribe_bucket
        assert bucket is not None
        prefix = self.settings.aws_transcribe_s3_prefix.strip("/")
        key = f"{prefix}/{video_id}/{uuid.uuid4().hex}_audio.wav" if prefix else f"{video_id}/audio.wav"

        try:
            self._s3_client().upload_file(
                str(local_audio_path),
                bucket,
                key,
                ExtraArgs={"ContentType": "audio/wav"},
            )
        except Exception as exc:
            raise self._translate_aws_error(exc, operation="S3 audio staging") from exc

        s3_uri = f"s3://{bucket}/{key}"
        logger.info("Staged WAV audio for video_id=%s at %s", video_id, s3_uri)
        return bucket, key, s3_uri

    def cleanup_staged_audio(self, bucket: str, key: str) -> None:
        """Delete temporary S3 audio file when cleanup is enabled."""
        if not self.settings.aws_transcribe_cleanup_staging:
            return
        try:
            self._s3_client().delete_object(Bucket=bucket, Key=key)
            logger.info("Cleaned up staged S3 audio s3://%s/%s", bucket, key)
        except Exception as exc:
            logger.warning(
                "Failed to clean up staged S3 audio s3://%s/%s: %s",
                bucket,
                key,
                exc,
            )

    def start_job(
        self,
        *,
        video_id: str,
        media_uri: str,
        language_mode: str,
    ) -> str:
        """Submit an asynchronous Amazon Transcribe job."""
        validated_mode = self.validate_language_mode(language_mode)
        clean_id = re.sub(r"[^a-zA-Z0-9._-]", "", video_id)[:20]
        job_name = f"andaaz-se-{clean_id}-{uuid.uuid4().hex[:8]}"

        params: dict = {
            "TranscriptionJobName": job_name,
            "Media": {"MediaFileUri": media_uri},
            "MediaFormat": "wav",
        }
        if validated_mode == TranscriptionLanguageMode.AUTO_SINGLE.value:
            params["IdentifyLanguage"] = True
            params["LanguageOptions"] = list(self.settings.supported_stt_languages)
        elif validated_mode == TranscriptionLanguageMode.AUTO_MULTI.value:
            params["IdentifyMultipleLanguages"] = True
            params["LanguageOptions"] = list(self.settings.supported_stt_languages)
        else:
            params["LanguageCode"] = validated_mode

        try:
            self._transcribe_client().start_transcription_job(**params)
        except Exception as exc:
            raise self._translate_aws_error(
                exc, operation="StartTranscriptionJob"
            ) from exc

        logger.info(
            "Started Amazon Transcribe job=%s mode=%s for video_id=%s",
            job_name,
            validated_mode,
            video_id,
        )
        return job_name

    def _fetch_transcript_json(self, transcript_uri: str) -> dict:
        """Fetch raw Amazon Transcribe JSON from HTTPS presigned URI or S3 URI."""
        if transcript_uri.startswith("s3://"):
            without_scheme = transcript_uri[5:]
            bucket, _, key = without_scheme.partition("/")
            try:
                obj = self._s3_client().get_object(Bucket=bucket, Key=key)
                raw_bytes = obj["Body"].read()
                return json.loads(raw_bytes.decode("utf-8"))
            except Exception as exc:
                raise self._translate_aws_error(
                    exc, operation="S3 transcript download"
                ) from exc

        try:
            resp = httpx.get(transcript_uri, timeout=30.0)
            resp.raise_for_status()
            return resp.json()
        except Exception as exc:
            raise AppError(
                f"Failed to download Amazon Transcribe output: {exc}",
                code="aws_transcribe_download_error",
                status_code=status.HTTP_502_BAD_GATEWAY,
            ) from exc

    def poll_job(
        self,
        job_name: str,
        *,
        requested_language_mode: str,
    ) -> TranscriptionJobPollResult:
        """Query GetTranscriptionJob and parse completed transcript JSON."""
        try:
            response = self._transcribe_client().get_transcription_job(
                TranscriptionJobName=job_name
            )
        except Exception as exc:
            raise self._translate_aws_error(
                exc, operation="GetTranscriptionJob"
            ) from exc

        job = response.get("TranscriptionJob") or {}
        aws_status = (job.get("TranscriptionJobStatus") or "").upper()

        if aws_status == "QUEUED":
            return TranscriptionJobPollResult(status=TranscriptionStatus.QUEUED)
        if aws_status == "IN_PROGRESS":
            return TranscriptionJobPollResult(status=TranscriptionStatus.IN_PROGRESS)
        if aws_status == "FAILED":
            failure_reason = job.get("FailureReason") or "Amazon Transcribe job failed."
            return TranscriptionJobPollResult(
                status=TranscriptionStatus.FAILED,
                error_code="aws_transcribe_job_failed",
                error_message=failure_reason,
            )
        if aws_status == "COMPLETED":
            transcript_info = job.get("Transcript") or {}
            transcript_uri = transcript_info.get("TranscriptFileUri")
            if not transcript_uri:
                raise AppError(
                    "Amazon Transcribe completed without providing a TranscriptFileUri.",
                    code="aws_transcribe_error",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                )
            payload = self._fetch_transcript_json(transcript_uri)
            parsed = parse_aws_transcribe_payload(
                payload,
                requested_language_mode=requested_language_mode,
            )
            return TranscriptionJobPollResult(
                status=TranscriptionStatus.COMPLETED,
                parsed_transcript=parsed,
            )

        raise AppError(
            f"Unexpected Amazon Transcribe status '{aws_status}'.",
            code="aws_transcribe_error",
            status_code=status.HTTP_502_BAD_GATEWAY,
        )
