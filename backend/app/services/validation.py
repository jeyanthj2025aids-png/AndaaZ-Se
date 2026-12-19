"""Video filename sanitization and content-based validation."""

from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
import re

from fastapi import status

from app.core.exceptions import AppError

EXTENSION_TO_MIME: dict[str, str] = {
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".webm": "video/webm",
}

MP4_MAJOR_BRANDS: set[bytes] = {
    b"isom",
    b"iso2",
    b"iso3",
    b"iso4",
    b"iso5",
    b"iso6",
    b"mp41",
    b"mp42",
    b"avc1",
    b"M4V ",
    b"mmp4",
    b"dash",
    b"msnv",
    b"f4v ",
}

MOV_MAJOR_BRANDS: set[bytes] = {b"qt  "}
MOV_LEGACY_ATOMS: set[bytes] = {b"moov", b"wide", b"free", b"pnot"}

EBML_MAGIC = b"\x1a\x45\xdf\xa3"
HEADER_SNIFF_BYTES = 4096


@dataclass(frozen=True)
class DetectedVideoFormat:
    """Validated container format detected from actual file bytes."""

    extension: str
    mime_type: str


def sanitize_original_filename(raw_filename: str | None) -> str:
    """Strip any directory components and unsafe characters for display metadata only."""
    if not raw_filename or not raw_filename.strip():
        return "untitled_video"

    # Handle both Windows and POSIX path separators regardless of host OS.
    name = PureWindowsPath(raw_filename).name
    name = PurePosixPath(name).name
    name = re.sub(r"[\x00-\x1f\x7f]+", "", name).strip()
    if not name or name in {".", ".."}:
        return "untitled_video"
    return name[:255]


def validate_video_extension(
    sanitized_filename: str,
    allowed_extensions: list[str],
) -> str:
    """Validate that the filename has an allowed video extension."""
    ext = Path(sanitized_filename).suffix.lower()
    if not ext or ext not in allowed_extensions:
        allowed_str = ", ".join(allowed_extensions)
        raise AppError(
            f"Unsupported video file extension '{ext or 'none'}'. Allowed formats: {allowed_str}.",
            code="unsupported_file_extension",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return ext


def detect_video_container(header_bytes: bytes) -> DetectedVideoFormat | None:
    """Inspect magic bytes / container headers to determine actual video format.

    Returns None when the bytes do not match a supported MP4, MOV, or WebM container.
    """
    if len(header_bytes) < 12:
        return None

    # ISO Base Media File Format (MP4 / QuickTime MOV)
    box_size = int.from_bytes(header_bytes[0:4], "big")
    box_type = header_bytes[4:8]
    if box_type == b"ftyp" and box_size >= 16:
        major_brand = header_bytes[8:12]
        if major_brand in MOV_MAJOR_BRANDS:
            return DetectedVideoFormat(extension=".mov", mime_type="video/quicktime")
        if major_brand in MP4_MAJOR_BRANDS:
            return DetectedVideoFormat(extension=".mp4", mime_type="video/mp4")
        # Check compatible brands list if major brand is generic (e.g. 'isom' already handled).
        compat_end = min(box_size, len(header_bytes))
        compat_brands = [
            header_bytes[i : i + 4] for i in range(16, compat_end - 3, 4)
        ]
        if b"qt  " in compat_brands:
            return DetectedVideoFormat(extension=".mov", mime_type="video/quicktime")
        if any(brand in MP4_MAJOR_BRANDS for brand in compat_brands):
            return DetectedVideoFormat(extension=".mp4", mime_type="video/mp4")
        return None

    if box_type in MOV_LEGACY_ATOMS and box_size >= 8:
        return DetectedVideoFormat(extension=".mov", mime_type="video/quicktime")

    # WebM (EBML header with DocType 'webm')
    if header_bytes.startswith(EBML_MAGIC):
        ebml_window = header_bytes[:512].lower()
        if b"webm" in ebml_window:
            return DetectedVideoFormat(extension=".webm", mime_type="video/webm")

    return None


def validate_header_matches_extension(
    header_bytes: bytes,
    expected_extension: str,
) -> DetectedVideoFormat:
    """Ensure the actual file content is a valid video matching expected_extension."""
    detected = detect_video_container(header_bytes)
    if detected is None:
        raise AppError(
            "File content is not a valid MP4, MOV, or WebM video.",
            code="unsupported_file_content",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    expected_mime = EXTENSION_TO_MIME.get(expected_extension)
    if detected.extension != expected_extension or detected.mime_type != expected_mime:
        raise AppError(
            (
                f"File content ({detected.mime_type}) does not match the "
                f"'{expected_extension}' extension."
            ),
            code="file_content_mismatch",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    return detected
