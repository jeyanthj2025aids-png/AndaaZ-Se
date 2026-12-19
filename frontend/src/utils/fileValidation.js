export const ALLOWED_VIDEO_EXTENSIONS = [".mp4", ".mov", ".webm"];

const configuredMb = Number(import.meta.env.VITE_MAX_UPLOAD_SIZE_MB);
export const MAX_UPLOAD_SIZE_MB =
  Number.isFinite(configuredMb) && configuredMb > 0 ? configuredMb : 200;
export const MAX_UPLOAD_SIZE_BYTES = MAX_UPLOAD_SIZE_MB * 1024 * 1024;

export function formatBytes(bytes) {
  if (!Number.isFinite(bytes) || bytes < 0) {
    return "0 B";
  }
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  const units = ["KB", "MB", "GB"];
  let value = bytes / 1024;
  let unitIndex = 0;
  while (value >= 1024 && unitIndex < units.length - 1) {
    value /= 1024;
    unitIndex += 1;
  }
  return `${value.toFixed(value >= 10 ? 1 : 2)} ${units[unitIndex]}`;
}

export function validateSelectedVideoFile(
  file,
  maxBytes = MAX_UPLOAD_SIZE_BYTES
) {
  if (!file) {
    return "Please select a video file to upload.";
  }

  const fileName = (file.name || "").trim();
  const dotIndex = fileName.lastIndexOf(".");
  const ext = dotIndex >= 0 ? fileName.slice(dotIndex).toLowerCase() : "";

  if (!ALLOWED_VIDEO_EXTENSIONS.includes(ext)) {
    return `Unsupported file type '${ext || "unknown"}'. Please select an MP4, MOV, or WebM video.`;
  }

  if (file.size === 0) {
    return "The selected file is empty (0 bytes).";
  }

  if (file.size > maxBytes) {
    return "This file is too large to upload. Please choose a smaller cooking video.";
  }

  return null;
}
