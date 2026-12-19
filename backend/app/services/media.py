"""FFmpeg and FFprobe media processing utilities."""

from dataclasses import dataclass
import json
from pathlib import Path
import re
import shutil
import subprocess

from fastapi import status

from app.core.config import Settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.schemas.media import AudioExtractionResult, ExtractedFrame, VideoMetadata

logger = get_logger(__name__)

_SHOWINFO_PTS_RE = re.compile(r"pts_time:([0-9]+(?:\.[0-9]+)?)")
_SHOWINFO_SIZE_RE = re.compile(r"\bs:(\d+)x(\d+)\b")

FFMPEG_INSTALL_HINT = (
    "FFmpeg and FFprobe must be installed and available on PATH (or configured via "
    "FFMPEG_PATH / FFPROBE_PATH). On Windows, install with: "
    "`winget install Gyan.FFmpeg` and restart your terminal/server."
)


@dataclass(frozen=True)
class MediaTools:
    """Resolved executable paths for FFmpeg and FFprobe."""

    ffmpeg: str
    ffprobe: str


def _resolve_executable(configured: str, tool_name: str) -> str:
    """Resolve an executable from an explicit path or system PATH."""
    candidate = configured.strip()
    if not candidate:
        raise AppError(
            f"{tool_name} executable path is empty. {FFMPEG_INSTALL_HINT}",
            code="ffmpeg_unavailable",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    path_obj = Path(candidate)
    if path_obj.is_absolute() or any(sep in candidate for sep in ("/", "\\")):
        if path_obj.is_file():
            return str(path_obj)
        raise AppError(
            f"{tool_name} was not found at '{candidate}'. {FFMPEG_INSTALL_HINT}",
            code="ffmpeg_unavailable",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    resolved = shutil.which(candidate)
    if resolved is None:
        raise AppError(
            f"{tool_name} ('{candidate}') is not available on PATH. {FFMPEG_INSTALL_HINT}",
            code="ffmpeg_unavailable",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    return resolved


def resolve_media_tools(settings: Settings) -> MediaTools:
    """Verify both FFmpeg and FFprobe are available before running media tasks."""
    return MediaTools(
        ffmpeg=_resolve_executable(settings.ffmpeg_path, "FFmpeg"),
        ffprobe=_resolve_executable(settings.ffprobe_path, "FFprobe"),
    )


def _run_subprocess(
    args: list[str],
    *,
    timeout_seconds: int,
    action_label: str,
) -> subprocess.CompletedProcess[str]:
    """Run an external command safely with argument lists and strict timeouts."""
    try:
        return subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            shell=False,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        logger.warning("%s timed out after %ds", action_label, timeout_seconds)
        raise AppError(
            f"{action_label} timed out after {timeout_seconds} seconds.",
            code="media_processing_timeout",
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
        ) from exc
    except (FileNotFoundError, OSError) as exc:
        logger.error("Failed to launch %s: %s", args[0], exc)
        raise AppError(
            f"Unable to execute {args[0]}: {exc}. {FFMPEG_INSTALL_HINT}",
            code="ffmpeg_unavailable",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        ) from exc


def _parse_frame_rate(raw_rate: str | None) -> float | None:
    """Parse FFprobe rational frame rate strings like '30000/1001' safely."""
    if not raw_rate or raw_rate in {"0/0", "N/A"}:
        return None
    if "/" in raw_rate:
        num_str, den_str = raw_rate.split("/", maxsplit=1)
        try:
            num = float(num_str)
            den = float(den_str)
        except ValueError:
            return None
        if den <= 0 or num <= 0:
            return None
        return round(num / den, 3)
    try:
        value = float(raw_rate)
    except ValueError:
        return None
    return round(value, 3) if value > 0 else None


def _parse_positive_float(raw_value: object) -> float | None:
    """Parse a positive floating-point value from FFprobe metadata."""
    if raw_value is None:
        return None
    try:
        parsed = float(raw_value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def probe_video(
    input_path: Path,
    *,
    tools: MediaTools,
    timeout_seconds: int,
) -> VideoMetadata:
    """Inspect video streams via FFprobe and verify at least one frame decodes."""
    probe_result = _run_subprocess(
        [
            tools.ffprobe,
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(input_path),
        ],
        timeout_seconds=timeout_seconds,
        action_label="Video metadata inspection",
    )

    if probe_result.returncode != 0:
        detail = probe_result.stderr.strip() or "FFprobe failed to read video container."
        raise AppError(
            f"Video file is corrupted or unsupported: {detail}",
            code="corrupted_video",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    try:
        probe_json = json.loads(probe_result.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise AppError(
            "Unable to parse video metadata from FFprobe output.",
            code="corrupted_video",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        ) from exc

    streams = probe_json.get("streams") or []
    fmt = probe_json.get("format") or {}

    video_stream = next(
        (
            stream
            for stream in streams
            if stream.get("codec_type") == "video"
            and not (stream.get("disposition") or {}).get("attached_pic")
        ),
        None,
    )
    if video_stream is None:
        raise AppError(
            "Uploaded file does not contain a valid video stream.",
            code="missing_video_stream",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    width = int(video_stream.get("width") or 0)
    height = int(video_stream.get("height") or 0)
    video_codec = (video_stream.get("codec_name") or "").strip()
    duration = _parse_positive_float(video_stream.get("duration")) or _parse_positive_float(
        fmt.get("duration")
    )

    if width <= 0 or height <= 0 or not video_codec or duration is None:
        raise AppError(
            "Video stream metadata is incomplete or invalid (missing dimensions, codec, or duration).",
            code="corrupted_video",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    audio_stream = next(
        (stream for stream in streams if stream.get("codec_type") == "audio"),
        None,
    )
    frame_rate = _parse_frame_rate(
        video_stream.get("avg_frame_rate")
    ) or _parse_frame_rate(video_stream.get("r_frame_rate"))

    # Confirm the video bitstream is actually decodable, not just header-valid.
    decode_check = _run_subprocess(
        [
            tools.ffmpeg,
            "-v",
            "error",
            "-i",
            str(input_path),
            "-map",
            "0:v:0",
            "-frames:v",
            "1",
            "-f",
            "null",
            "-",
        ],
        timeout_seconds=timeout_seconds,
        action_label="Video decodability check",
    )
    if decode_check.returncode != 0:
        detail = decode_check.stderr.strip() or "Failed to decode video frames."
        raise AppError(
            f"Video stream is corrupted and cannot be decoded: {detail}",
            code="corrupted_video",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    return VideoMetadata(
        duration_seconds=round(duration, 3),
        width=width,
        height=height,
        video_codec=video_codec,
        audio_codec=audio_stream.get("codec_name") if audio_stream else None,
        frame_rate=frame_rate,
        has_audio=audio_stream is not None,
    )


def extract_audio(
    input_path: Path,
    *,
    output_dir: Path,
    video_id: str,
    metadata: VideoMetadata,
    tools: MediaTools,
    timeout_seconds: int,
) -> AudioExtractionResult:
    """Extract mono 16 kHz PCM WAV audio when an audio stream exists."""
    if not metadata.has_audio:
        logger.info("Skipping audio extraction for video_id=%s (no audio stream)", video_id)
        return AudioExtractionResult(
            extracted=False,
            reason="Video does not contain an audio stream.",
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    target_wav = output_dir / "audio.wav"
    temp_wav = output_dir / ".audio.part.wav"
    temp_wav.unlink(missing_ok=True)

    try:
        result = _run_subprocess(
            [
                tools.ffmpeg,
                "-y",
                "-v",
                "error",
                "-i",
                str(input_path),
                "-vn",
                "-acodec",
                "pcm_s16le",
                "-ar",
                "16000",
                "-ac",
                "1",
                str(temp_wav),
            ],
            timeout_seconds=timeout_seconds,
            action_label="Audio extraction",
        )
        if result.returncode != 0 or not temp_wav.is_file() or temp_wav.stat().st_size <= 44:
            detail = result.stderr.strip() or "FFmpeg failed to write valid WAV output."
            raise AppError(
                f"Audio extraction failed: {detail}",
                code="audio_extraction_failed",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        temp_wav.replace(target_wav)
    except Exception:
        temp_wav.unlink(missing_ok=True)
        raise

    return AudioExtractionResult(
        extracted=True,
        format="wav",
        sample_rate_hz=16000,
        channels=1,
        storage_key=f"processed/{video_id}/audio.wav",
    )


def sample_frames(
    input_path: Path,
    *,
    frames_dir: Path,
    video_id: str,
    metadata: VideoMetadata,
    settings: Settings,
    tools: MediaTools,
) -> list[ExtractedFrame]:
    """Sample non-duplicate JPEG frames at configurable intervals up to max_extracted_frames."""
    frames_dir.mkdir(parents=True, exist_ok=True)
    for stale_file in frames_dir.glob("*.jpg"):
        stale_file.unlink(missing_ok=True)

    effective_interval = max(
        settings.frame_sample_interval_seconds,
        metadata.duration_seconds / settings.max_extracted_frames,
    )
    filter_chain = (
        f"fps=1/{effective_interval:.6f},"
        "mpdecimate,"
        f"scale='min({settings.frame_max_width},iw)':-2,"
        "showinfo"
    )
    output_pattern = frames_dir / "frame_%04d.jpg"

    result = _run_subprocess(
        [
            tools.ffmpeg,
            "-y",
            "-i",
            str(input_path),
            "-vf",
            filter_chain,
            "-fps_mode",
            "vfr",
            "-frames:v",
            str(settings.max_extracted_frames),
            "-q:v",
            str(settings.frame_jpeg_quality),
            str(output_pattern),
        ],
        timeout_seconds=settings.media_process_timeout_seconds,
        action_label="Frame sampling",
    )

    if result.returncode != 0:
        detail = result.stderr.strip() or "FFmpeg failed during frame sampling."
        raise AppError(
            f"Frame sampling failed: {detail}",
            code="frame_sampling_failed",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    frame_files = sorted(frames_dir.glob("frame_*.jpg"))
    if not frame_files:
        raise AppError(
            "Frame sampling produced no output frames.",
            code="frame_sampling_failed",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    # Parse showinfo entries that carry pts_time, matching extracted frame order.
    showinfo_lines = [
        line
        for line in (result.stderr or "").splitlines()
        if "Parsed_showinfo" in line and "pts_time:" in line
    ]
    extracted_frames: list[ExtractedFrame] = []
    for idx, frame_path in enumerate(frame_files, start=1):
        timestamp_seconds = round((idx - 1) * effective_interval, 3)
        width: int | None = None
        height: int | None = None
        if idx - 1 < len(showinfo_lines):
            info_line = showinfo_lines[idx - 1]
            pts_match = _SHOWINFO_PTS_RE.search(info_line)
            if pts_match:
                timestamp_seconds = round(float(pts_match.group(1)), 3)
            size_match = _SHOWINFO_SIZE_RE.search(info_line)
            if size_match:
                width = int(size_match.group(1))
                height = int(size_match.group(2))

        extracted_frames.append(
            ExtractedFrame(
                index=idx,
                timestamp_seconds=timestamp_seconds,
                storage_key=f"processed/{video_id}/frames/{frame_path.name}",
                width=width,
                height=height,
            )
        )

    return extracted_frames
