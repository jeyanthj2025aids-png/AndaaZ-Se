import { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  Film,
  FileVideo,
  HardDrive,
  RefreshCw,
  UploadCloud,
  X,
} from "lucide-react";
import { uploadVideo } from "../../api/client";
import {
  MAX_UPLOAD_SIZE_BYTES,
  MAX_UPLOAD_SIZE_MB,
  formatBytes,
  validateSelectedVideoFile,
} from "../../utils/fileValidation";

function formatVideoDuration(seconds) {
  if (!Number.isFinite(seconds) || seconds <= 0) {
    return null;
  }
  const totalSeconds = Math.round(seconds);
  const mins = Math.floor(totalSeconds / 60);
  const secs = totalSeconds % 60;
  return `${mins}:${String(secs).padStart(2, "0")}`;
}

export function VideoUploadCard({
  maxUploadBytes = MAX_UPLOAD_SIZE_BYTES,
  onUploadSuccess,
  onResetUpload,
}) {
  const fileInputRef = useRef(null);
  const abortControllerRef = useRef(null);

  const [isDragging, setIsDragging] = useState(false);
  const [selectedFile, setSelectedFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState(null);
  const [videoDurationSeconds, setVideoDurationSeconds] = useState(null);
  const [uploadState, setUploadState] = useState("idle"); // idle | selected | uploading | success | error
  const [progress, setProgress] = useState({ loaded: 0, total: 0, percent: 0 });
  const [uploadResult, setUploadResult] = useState(null);
  const [errorMessage, setErrorMessage] = useState("");

  useEffect(() => {
    if (!selectedFile || typeof URL.createObjectURL !== "function") {
      setPreviewUrl(null);
      return undefined;
    }
    const objectUrl = URL.createObjectURL(selectedFile);
    setPreviewUrl(objectUrl);
    return () => {
      if (typeof URL.revokeObjectURL === "function") {
        URL.revokeObjectURL(objectUrl);
      }
    };
  }, [selectedFile]);

  const handleFileSelection = (file) => {
    if (!file) {
      return;
    }

    const validationError = validateSelectedVideoFile(file, maxUploadBytes);
    setUploadResult(null);
    setVideoDurationSeconds(null);
    setProgress({ loaded: 0, total: 0, percent: 0 });

    if (validationError) {
      setSelectedFile(null);
      setErrorMessage(validationError);
      setUploadState("error");
      onResetUpload?.();
      return;
    }

    setSelectedFile(file);
    setErrorMessage("");
    setUploadState("selected");
    onResetUpload?.();
  };

  const handleInputChange = (event) => {
    const file = event.target.files?.[0];
    handleFileSelection(file);
    event.target.value = "";
  };

  const handleDragOver = (event) => {
    event.preventDefault();
    if (uploadState !== "uploading") {
      setIsDragging(true);
    }
  };

  const handleDragLeave = (event) => {
    event.preventDefault();
    setIsDragging(false);
  };

  const handleDrop = (event) => {
    event.preventDefault();
    setIsDragging(false);
    if (uploadState === "uploading") {
      return;
    }
    const file = event.dataTransfer?.files?.[0];
    handleFileSelection(file);
  };

  const handleReset = () => {
    setSelectedFile(null);
    setUploadResult(null);
    setVideoDurationSeconds(null);
    setErrorMessage("");
    setProgress({ loaded: 0, total: 0, percent: 0 });
    setUploadState("idle");
    onResetUpload?.();
  };

  const handleUpload = async () => {
    if (!selectedFile || uploadState === "uploading") {
      return;
    }

    const controller = new AbortController();
    abortControllerRef.current = controller;
    setUploadState("uploading");
    setErrorMessage("");
    setUploadResult(null);
    setProgress({ loaded: 0, total: selectedFile.size, percent: 0 });

    try {
      const result = await uploadVideo(selectedFile, {
        signal: controller.signal,
        onProgress: (nextProgress) => {
          setProgress(nextProgress);
        },
      });
      setUploadResult(result);
      setUploadState("success");
      onUploadSuccess?.({
        ...result,
        duration_seconds: videoDurationSeconds,
      });
    } catch (err) {
      setErrorMessage(err.message || "Video upload failed.");
      setUploadState("error");
    } finally {
      abortControllerRef.current = null;
    }
  };

  const handleCancelUpload = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
  };

  const handleVideoMetadata = (event) => {
    const duration = event.currentTarget?.duration;
    if (Number.isFinite(duration) && duration > 0) {
      setVideoDurationSeconds(duration);
      if (uploadResult) {
        onUploadSuccess?.({
          ...uploadResult,
          duration_seconds: duration,
        });
      }
    }
  };

  const isUploading = uploadState === "uploading";
  const formattedDuration = formatVideoDuration(videoDurationSeconds);

  return (
    <section
      aria-labelledby="video-upload-heading"
      className="rounded-3xl border border-border bg-surface p-6 text-ink shadow-editorial transition-all duration-300 sm:p-8"
    >
      <div className="flex flex-col gap-3 border-b border-border pb-5 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent-dark">
            Step 01 &middot; Culinary Footage
          </p>
          <h2
            id="video-upload-heading"
            className="mt-1 font-serif text-2xl font-semibold text-ink"
          >
            Upload a Cooking Video
          </h2>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs text-ink-muted">
          <span className="rounded-full border border-border bg-canvas px-3 py-1 font-semibold text-ink">
            MP4
          </span>
          <span className="rounded-full border border-border bg-canvas px-3 py-1 font-semibold text-ink">
            MOV
          </span>
          <span className="rounded-full border border-border bg-canvas px-3 py-1 font-semibold text-ink">
            WebM
          </span>
        </div>
      </div>

      {uploadState !== "success" && (
        <div
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
          className={`group relative mt-6 rounded-2xl border-2 border-dashed px-6 py-12 text-center transition-all duration-300 sm:py-14 ${
            isDragging
              ? "scale-[1.008] border-accent bg-accent-soft shadow-inner"
              : "border-accent/55 bg-canvas/85 hover:border-accent hover:bg-accent-soft/45"
          } ${isUploading ? "pointer-events-none opacity-80" : ""}`}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".mp4,.mov,.webm,video/mp4,video/quicktime,video/webm"
            onChange={handleInputChange}
            disabled={isUploading}
            className="sr-only"
            aria-label="Choose cooking video file"
          />

          <div
            className={`mx-auto flex h-16 w-16 items-center justify-center rounded-2xl border transition-all duration-300 ${
              isDragging
                ? "scale-105 border-accent bg-accent text-surface"
                : "border-forest/20 bg-forest text-canvas group-hover:scale-105 group-hover:border-accent"
            }`}
            aria-hidden="true"
          >
            <UploadCloud
              className="atelier-icon h-7 w-7 text-accent"
              strokeWidth={1.85}
            />
          </div>

          <p className="mt-5 font-serif text-2xl font-semibold text-ink">
            Drop your cooking video here
          </p>
          <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-ink-muted">
            Supports MP4, MOV, and WebM cooking videos. Your video is checked
            safely before upload.
          </p>

          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            disabled={isUploading}
            className="atelier-btn-secondary mt-6 inline-flex items-center justify-center gap-2 rounded-full bg-forest px-6 py-2.5 text-sm font-semibold text-canvas shadow-sm hover:bg-forest-surface focus:outline-none focus-visible:ring-2 focus-visible:ring-accent disabled:cursor-not-allowed disabled:opacity-60"
          >
            <Film
              className="atelier-icon h-4 w-4 text-accent"
              aria-hidden="true"
            />
            <span>Browse files</span>
          </button>
        </div>
      )}

      {selectedFile && uploadState !== "success" && (
        <div className="mt-5 animate-fade-up rounded-2xl border border-border bg-canvas p-5">
          <div className="flex items-start justify-between gap-3">
            <div className="flex min-w-0 items-center gap-3.5">
              <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-forest text-accent">
                <FileVideo className="h-5 w-5" aria-hidden="true" />
              </div>
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold text-ink">
                  {selectedFile.name}
                </p>
                <p className="mt-0.5 text-xs font-medium text-ink-muted">
                  {formatBytes(selectedFile.size)}
                </p>
              </div>
            </div>

            {!isUploading && (
              <button
                type="button"
                onClick={handleReset}
                aria-label="Remove selected file"
                className="rounded-lg border border-border bg-surface p-1.5 text-ink-muted transition-colors hover:border-accent hover:text-ink focus:outline-none focus-visible:ring-2 focus-visible:ring-accent"
              >
                <X className="h-4 w-4" />
              </button>
            )}
          </div>

          {isUploading && (
            <div className="mt-4 space-y-2.5 rounded-xl border border-accent/30 bg-surface p-3.5 shadow-sm">
              <div className="flex items-center justify-between gap-2 text-xs text-ink-muted">
                <span className="inline-flex items-center gap-2 font-semibold text-ink">
                  <span
                    aria-hidden="true"
                    className="inline-flex h-2.5 w-2.5 animate-copper-breathe rounded-full bg-accent"
                  />
                  <span>Uploading video securely...</span>
                </span>
                <span className="font-mono font-semibold tabular-nums text-ink">
                  {formatBytes(progress.loaded)} /{" "}
                  {formatBytes(progress.total || selectedFile.size)} (
                  {progress.percent}%)
                </span>
              </div>
              <div
                role="progressbar"
                aria-label="Video upload progress"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={progress.percent}
                className="relative h-3 w-full overflow-hidden rounded-full border border-border bg-champagne/80"
              >
                <div
                  className="relative h-full overflow-hidden rounded-full bg-gradient-to-r from-accent-dark via-accent to-gold transition-all duration-200"
                  style={{ width: `${progress.percent}%` }}
                >
                  <div className="absolute inset-0 w-1/2 animate-shimmer-beam bg-gradient-to-r from-transparent via-white/45 to-transparent" />
                </div>
              </div>
            </div>
          )}

          <div className="mt-5 flex flex-wrap items-center gap-3">
            {!isUploading ? (
              <button
                type="button"
                onClick={handleUpload}
                className="atelier-btn-primary inline-flex items-center justify-center rounded-full bg-accent px-6 py-2.5 text-sm font-semibold text-surface shadow-sm hover:bg-accent-hover focus:outline-none focus-visible:ring-2 focus-visible:ring-accent"
              >
                Upload video
              </button>
            ) : (
              <button
                type="button"
                onClick={handleCancelUpload}
                className="atelier-btn-secondary inline-flex items-center justify-center rounded-full border border-border bg-surface px-5 py-2 text-sm font-semibold text-ink hover:bg-champagne/50 focus:outline-none focus-visible:ring-2 focus-visible:ring-accent"
              >
                Cancel upload
              </button>
            )}
          </div>
        </div>
      )}

      {uploadState === "error" && errorMessage && (
        <div
          role="alert"
          className="mt-5 flex items-start gap-3 rounded-2xl border border-red-300 bg-red-50 p-4 text-sm text-red-900"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
          <div className="min-w-0 flex-1">
            <p className="font-semibold">Upload could not be completed</p>
            <p className="mt-0.5 text-red-800">{errorMessage}</p>
          </div>
        </div>
      )}

      {uploadState === "success" && uploadResult && (
        <div className="mt-6 animate-fade-up space-y-5">
          <div
            role="status"
            className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-emerald-300 bg-emerald-50/85 px-4 py-3 text-sm text-ink shadow-sm"
          >
            <div className="flex items-center gap-3">
              <span className="animate-badge-pop inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-emerald-600 to-forest text-white ring-4 ring-emerald-500/15 shadow-sm">
                <CheckCircle2
                  className="atelier-tick-draw h-4 w-4 text-white"
                  aria-hidden="true"
                />
              </span>
              <span>
                <strong className="font-semibold text-forest">
                  Video validated and stored
                </strong>{" "}
                &mdash; ready for analysis selection below.
              </span>
            </div>

            <button
              type="button"
              onClick={handleReset}
              className="atelier-btn-secondary inline-flex items-center gap-1.5 rounded-full border border-border bg-surface px-3.5 py-1.5 text-xs font-semibold text-ink hover:border-accent hover:bg-accent-soft/60 focus:outline-none focus-visible:ring-2 focus-visible:ring-accent"
            >
              <RefreshCw className="h-3.5 w-3.5 text-accent-dark" aria-hidden="true" />
              <span>Replace video</span>
            </button>
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <div className="overflow-hidden rounded-2xl border border-border bg-forest p-2 shadow-editorial lg:col-span-5">
              {previewUrl ? (
                <video
                  src={previewUrl}
                  controls
                  playsInline
                  preload="metadata"
                  onLoadedMetadata={handleVideoMetadata}
                  aria-label="Uploaded cooking video preview"
                  className="aspect-video h-full w-full rounded-xl bg-forest object-contain"
                />
              ) : (
                <div className="flex aspect-video flex-col items-center justify-center gap-2 rounded-xl bg-forest-surface p-6 text-center text-champagne">
                  <Film className="h-8 w-8 text-accent" aria-hidden="true" />
                  <span className="text-xs font-medium">
                    Preview ready in browser
                  </span>
                </div>
              )}
            </div>

            <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:col-span-7">
              <div className="rounded-xl border border-border bg-canvas px-4 py-3 sm:col-span-2">
                <dt className="text-xs font-medium text-ink-muted">
                  File Name
                </dt>
                <dd className="mt-1 truncate font-serif text-base font-semibold text-ink">
                  {uploadResult.original_filename}
                </dd>
              </div>

              <div className="rounded-xl border border-border bg-canvas px-4 py-3">
                <dt className="flex items-center gap-1.5 text-xs font-medium text-ink-muted">
                  <Clock className="h-3.5 w-3.5 text-accent-dark" aria-hidden="true" />
                  <span>Duration</span>
                </dt>
                <dd className="mt-1 text-sm font-semibold tabular-nums text-ink">
                  {formattedDuration || "Detected during preparation"}
                </dd>
              </div>

              <div className="rounded-xl border border-border bg-canvas px-4 py-3">
                <dt className="flex items-center gap-1.5 text-xs font-medium text-ink-muted">
                  <HardDrive className="h-3.5 w-3.5 text-accent-dark" aria-hidden="true" />
                  <span>File Size</span>
                </dt>
                <dd className="mt-1 text-sm font-semibold text-ink">
                  {formatBytes(uploadResult.file_size_bytes)}
                </dd>
              </div>

              <div className="rounded-xl border border-border bg-canvas px-4 py-3 sm:col-span-2">
                <dt className="text-xs font-medium text-ink-muted">
                  Upload Status
                </dt>
                <dd className="mt-1 text-sm font-semibold capitalize text-forest">
                  {uploadResult.status}
                </dd>
              </div>
            </dl>
          </div>
        </div>
      )}
    </section>
  );
}
