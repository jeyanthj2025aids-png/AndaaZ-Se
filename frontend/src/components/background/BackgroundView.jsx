import {
  Activity,
  ArrowLeft,
  Clock,
  Cpu,
  Database,
  Eye,
  Film,
  HardDrive,
  Layers,
  Maximize2,
  Mic,
  Sparkles,
} from "lucide-react";
import { MAX_UPLOAD_SIZE_MB, formatBytes } from "../../utils/fileValidation";
import { formatRecipeTimestamp } from "../../utils/recipeSummary";

function formatExactDuration(seconds) {
  if (!Number.isFinite(seconds) || seconds <= 0) {
    return "—";
  }
  const mins = Math.floor(seconds / 60);
  const remSecs = Math.round(seconds % 60);
  const friendly =
    mins > 0 ? `${mins}m ${String(remSecs).padStart(2, "0")}s` : `${seconds.toFixed(1)}s`;
  return `${friendly} (${seconds.toFixed(1)}s)`;
}

function deriveVideoClarity(metadata) {
  if (!metadata?.width || !metadata?.height) {
    return "—";
  }
  const shortSide = Math.min(metadata.width, metadata.height);
  const orientation =
    metadata.width > metadata.height
      ? "Landscape"
      : metadata.height > metadata.width
        ? "Portrait"
        : "Square";

  let tier = "Low Resolution";
  if (shortSide >= 2160) tier = "4K UHD (2160p+)";
  else if (shortSide >= 1080) tier = "Full HD (1080p)";
  else if (shortSide >= 720) tier = "HD (720p)";
  else if (shortSide >= 480) tier = "Standard (480p)";

  return `${tier} · ${orientation}`;
}

function formatFps(frameRate) {
  if (!Number.isFinite(frameRate) || frameRate <= 0) {
    return "—";
  }
  return `${Number(frameRate.toFixed(2))} fps`;
}

export function BackgroundView({
  video,
  mediaProcessing,
  visualAnalysis,
  transcription,
  onPreviousPage,
}) {
  const metadata = mediaProcessing?.metadata || null;
  const audio = mediaProcessing?.audio || null;
  const frames = mediaProcessing?.frames || [];
  const totalFramesCaptured =
    frames.length > 0 ? frames.length : mediaProcessing?.frame_count || 0;
  const visualResults = visualAnalysis?.results || [];

  const uniqueIngredientsCount = new Set(
    visualResults.flatMap((frame) =>
      (frame.visible_ingredients || [])
        .map((ing) => (ing.name || "").trim().toLowerCase())
        .filter(Boolean)
    )
  ).size;

  const totalActionsCount = visualResults.reduce(
    (sum, frame) => sum + (frame.cooking_actions?.length || 0),
    0
  );

  const confidenceValues = visualResults
    .map((frame) => frame.confidence)
    .filter((value) => Number.isFinite(value));
  const avgConfidence =
    confidenceValues.length > 0
      ? `${Math.round(
          (confidenceValues.reduce((a, b) => a + b, 0) /
            confidenceValues.length) *
            100
        )}%`
      : "—";

  return (
    <div className="mt-7 animate-page-enter space-y-6 text-ink">
      {/* Empty session notice when opened before uploading */}
      {!video && (
        <section
          aria-labelledby="background-no-video-heading"
          className="rounded-3xl border border-border bg-surface p-6 shadow-editorial sm:p-8"
        >
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent-dark">
            Optional Technical Telemetry
          </p>
          <h2
            id="background-no-video-heading"
            className="mt-1 font-serif text-2xl font-semibold text-ink"
          >
            No Video Uploaded Yet
          </h2>
          <p className="mt-1.5 text-sm leading-relaxed text-ink-muted">
            Technical metrics from video processing, frame sampling, and Gemini
            visual analysis appear automatically here after you upload and
            process a cooking video.
          </p>
        </section>
      )}

      {/* Section 1: Video Technical Details & Clarity */}
      <section
        aria-labelledby="background-video-heading"
        className="rounded-3xl border border-border bg-surface p-6 shadow-editorial sm:p-8"
      >
        <div className="border-b border-border pb-4">
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent-dark">
            Media Inspection
          </p>
          <h2
            id="background-video-heading"
            className="mt-1 font-serif text-2xl font-semibold text-ink"
          >
            Video Properties &amp; Clarity
          </h2>
          <p className="mt-1 text-sm text-ink-muted">
            Actual stream properties extracted during server-side FFprobe
            inspection.
          </p>
        </div>

        <dl className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-2xl border border-border bg-canvas p-4">
            <dt className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-[0.12em] text-ink-muted">
              <Clock className="h-3.5 w-3.5 text-accent-dark" aria-hidden="true" />
              <span>Video Duration</span>
            </dt>
            <dd className="mt-1.5 font-serif text-lg font-semibold tabular-nums text-ink">
              {metadata
                ? formatExactDuration(metadata.duration_seconds)
                : video?.duration_seconds
                  ? formatExactDuration(video.duration_seconds)
                  : "—"}
            </dd>
          </div>

          <div className="rounded-2xl border border-border bg-canvas p-4">
            <dt className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-[0.12em] text-ink-muted">
              <Maximize2
                className="h-3.5 w-3.5 text-accent-dark"
                aria-hidden="true"
              />
              <span>Video Resolution</span>
            </dt>
            <dd className="mt-1.5 font-serif text-lg font-semibold tabular-nums text-ink">
              {metadata?.width && metadata?.height
                ? `${metadata.width} × ${metadata.height} px`
                : "—"}
            </dd>
          </div>

          <div className="rounded-2xl border border-border bg-canvas p-4">
            <dt className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-[0.12em] text-ink-muted">
              <Sparkles
                className="h-3.5 w-3.5 text-accent-dark"
                aria-hidden="true"
              />
              <span>Video Clarity</span>
            </dt>
            <dd className="mt-1.5 text-sm font-semibold text-ink">
              {deriveVideoClarity(metadata)}
            </dd>
          </div>

          <div className="rounded-2xl border border-border bg-canvas p-4">
            <dt className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-[0.12em] text-ink-muted">
              <Film className="h-3.5 w-3.5 text-accent-dark" aria-hidden="true" />
              <span>Frame Rate (FPS)</span>
            </dt>
            <dd className="mt-1.5 font-serif text-lg font-semibold tabular-nums text-ink">
              {metadata ? formatFps(metadata.frame_rate) : "—"}
            </dd>
          </div>
        </dl>
      </section>

      {/* Section 2: Cooking Scenes & Frame Extraction */}
      <section
        aria-labelledby="background-frames-heading"
        className="rounded-3xl border border-border bg-surface p-6 shadow-editorial sm:p-8"
      >
        <div className="border-b border-border pb-4">
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent-dark">
            Scene Sampling
          </p>
          <h2
            id="background-frames-heading"
            className="mt-1 font-serif text-2xl font-semibold text-ink"
          >
            Frame Extraction &amp; Scene Count
          </h2>
          <p className="mt-1 text-sm text-ink-muted">
            Representative JPEG frames and audio streams prepared for downstream
            analysis.
          </p>
        </div>

        <dl className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-2xl border border-border bg-canvas p-4">
            <dt className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-[0.12em] text-ink-muted">
              <Layers
                className="h-3.5 w-3.5 text-accent-dark"
                aria-hidden="true"
              />
              <span>Cooking Scenes Detected</span>
            </dt>
            <dd className="mt-1.5 font-serif text-xl font-semibold tabular-nums text-ink">
              {mediaProcessing ? mediaProcessing.frame_count ?? 0 : "—"}
            </dd>
          </div>

          <div className="rounded-2xl border border-border bg-canvas p-4">
            <dt className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-[0.12em] text-ink-muted">
              <Film className="h-3.5 w-3.5 text-accent-dark" aria-hidden="true" />
              <span>Total Frames Captured</span>
            </dt>
            <dd className="mt-1.5 font-serif text-xl font-semibold tabular-nums text-ink">
              {mediaProcessing ? totalFramesCaptured : "—"}
            </dd>
          </div>

          <div className="rounded-2xl border border-border bg-canvas p-4">
            <dt className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-[0.12em] text-ink-muted">
              <Mic className="h-3.5 w-3.5 text-accent-dark" aria-hidden="true" />
              <span>Audio Extraction</span>
            </dt>
            <dd className="mt-1.5 text-sm font-semibold text-ink">
              {!audio && "—"}
              {audio && audio.extracted && (
                <span>
                  {String(audio.format || "wav").toUpperCase()} &middot;{" "}
                  {audio.sample_rate_hz || "—"} Hz &middot;{" "}
                  {audio.channels === 1 ? "Mono" : `${audio.channels || "—"} ch`}
                </span>
              )}
              {audio && !audio.extracted && (
                <span className="text-ink-muted">
                  Not extracted ({audio.reason || "No audio stream"})
                </span>
              )}
            </dd>
          </div>

          <div className="rounded-2xl border border-border bg-canvas p-4">
            <dt className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-[0.12em] text-ink-muted">
              <Cpu className="h-3.5 w-3.5 text-accent-dark" aria-hidden="true" />
              <span>Stream Codecs</span>
            </dt>
            <dd className="mt-1.5 font-mono text-xs font-semibold text-ink">
              {metadata
                ? `${metadata.video_codec || "unknown"} / ${metadata.audio_codec || "none"}`
                : "—"}
            </dd>
          </div>
        </dl>

        <div className="mt-5">
          <h3 className="text-xs font-semibold uppercase tracking-[0.16em] text-ink-muted">
            Frame Extraction Information
          </h3>

          {frames.length === 0 ? (
            <p className="mt-2.5 rounded-2xl border border-border bg-canvas px-4 py-3 text-sm text-ink-muted">
              No extracted frame metadata recorded in this session yet.
            </p>
          ) : (
            <ul className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {frames.map((frame) => (
                <li
                  key={`${frame.index}-${frame.storage_key}`}
                  className="rounded-2xl border border-border bg-canvas p-3.5 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="rounded-full bg-forest px-2.5 py-0.5 font-mono font-semibold text-canvas">
                      Frame #{frame.index}
                    </span>
                    <span className="font-mono font-semibold tabular-nums text-accent-dark">
                      {formatRecipeTimestamp(frame.timestamp_seconds)} (
                      {Number(frame.timestamp_seconds).toFixed(1)}s)
                    </span>
                  </div>
                  <p className="mt-2 text-ink-muted">
                    Dimensions:{" "}
                    <span className="font-mono text-ink">
                      {frame.width && frame.height
                        ? `${frame.width} × ${frame.height}`
                        : "—"}
                    </span>
                  </p>
                  <p className="mt-1 break-all font-mono text-[11px] text-ink-muted">
                    {frame.storage_key}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>

      {/* Section 3: Processing & Visual Analysis Statistics */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section
          aria-labelledby="background-processing-stats-heading"
          className="rounded-3xl border border-border bg-surface p-6 shadow-editorial sm:p-7"
        >
          <div className="flex items-center gap-2 border-b border-border pb-4">
            <Database className="h-4.5 w-4.5 text-accent-dark" aria-hidden="true" />
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent-dark">
                Upload &amp; Pipeline
              </p>
              <h2
                id="background-processing-stats-heading"
                className="font-serif text-xl font-semibold text-ink"
              >
                Processing Statistics
              </h2>
            </div>
          </div>

          <dl className="mt-4 space-y-3 text-sm">
            <div className="flex items-start justify-between gap-4 rounded-xl border border-border bg-canvas px-4 py-2.5">
              <dt className="text-ink-muted">Source Filename</dt>
              <dd className="text-right font-semibold text-ink">
                {video?.original_filename || "—"}
              </dd>
            </div>
            <div className="flex items-start justify-between gap-4 rounded-xl border border-border bg-canvas px-4 py-2.5">
              <dt className="text-ink-muted">Processing Status</dt>
              <dd className="font-mono text-xs font-semibold uppercase text-ink">
                {mediaProcessing?.status || "not_started"}
              </dd>
            </div>
            <div className="flex items-start justify-between gap-4 rounded-xl border border-border bg-canvas px-4 py-2.5">
              <dt className="text-ink-muted">File Size &amp; MIME Type</dt>
              <dd className="text-right font-mono text-xs font-semibold text-ink">
                {video
                  ? `${formatBytes(video.file_size_bytes)} · ${video.mime_type}`
                  : "—"}
              </dd>
            </div>
            <div className="flex items-start justify-between gap-4 rounded-xl border border-border bg-canvas px-4 py-2.5">
              <dt className="text-ink-muted">Configured Upload Limit</dt>
              <dd className="font-mono text-xs font-semibold text-ink">
                {MAX_UPLOAD_SIZE_MB} MB
              </dd>
            </div>
            <div className="rounded-xl border border-border bg-canvas px-4 py-2.5">
              <dt className="text-xs text-ink-muted">Video ID</dt>
              <dd className="mt-0.5 break-all font-mono text-xs text-ink">
                {video?.video_id || "—"}
              </dd>
            </div>
            <div className="rounded-xl border border-border bg-canvas px-4 py-2.5">
              <dt className="text-xs text-ink-muted">Storage Key</dt>
              <dd className="mt-0.5 break-all font-mono text-xs text-ink">
                {video?.storage_key || "—"}
              </dd>
            </div>
            {audio?.storage_key && (
              <div className="rounded-xl border border-border bg-canvas px-4 py-2.5">
                <dt className="text-xs text-ink-muted">Extracted Audio Key</dt>
                <dd className="mt-0.5 break-all font-mono text-xs text-ink">
                  {audio.storage_key}
                </dd>
              </div>
            )}
          </dl>
        </section>

        <section
          aria-labelledby="background-visual-stats-heading"
          className="rounded-3xl border border-border bg-surface p-6 shadow-editorial sm:p-7"
        >
          <div className="flex items-center gap-2 border-b border-border pb-4">
            <Activity className="h-4.5 w-4.5 text-accent-dark" aria-hidden="true" />
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent-dark">
                AI Telemetry
              </p>
              <h2
                id="background-visual-stats-heading"
                className="font-serif text-xl font-semibold text-ink"
              >
                Visual Analysis Statistics
              </h2>
            </div>
          </div>

          <dl className="mt-4 space-y-3 text-sm">
            <div className="flex items-start justify-between gap-4 rounded-xl border border-border bg-canvas px-4 py-2.5">
              <dt className="text-ink-muted">Analysis Status</dt>
              <dd className="font-mono text-xs font-semibold uppercase text-ink">
                {visualAnalysis?.status || "not_started"}
              </dd>
            </div>
            <div className="flex items-start justify-between gap-4 rounded-xl border border-border bg-canvas px-4 py-2.5">
              <dt className="text-ink-muted">Provider &amp; Model</dt>
              <dd className="text-right font-mono text-xs font-semibold text-ink">
                {visualAnalysis?.provider
                  ? `${visualAnalysis.provider}${
                      visualAnalysis.model_name
                        ? ` · ${visualAnalysis.model_name}`
                        : ""
                    }`
                  : "—"}
              </dd>
            </div>
            <div className="flex items-start justify-between gap-4 rounded-xl border border-border bg-canvas px-4 py-2.5">
              <dt className="text-ink-muted">Scenes Analyzed</dt>
              <dd className="font-mono text-xs font-semibold tabular-nums text-ink">
                {visualAnalysis
                  ? `${visualAnalysis.analyzed_frame_count ?? 0} / ${
                      visualAnalysis.total_frames ?? 0
                    }`
                  : "—"}
              </dd>
            </div>
            <div className="flex items-start justify-between gap-4 rounded-xl border border-border bg-canvas px-4 py-2.5">
              <dt className="text-ink-muted">Unique Ingredients Detected</dt>
              <dd className="font-mono text-xs font-semibold tabular-nums text-ink">
                {visualResults.length > 0 ? uniqueIngredientsCount : "—"}
              </dd>
            </div>
            <div className="flex items-start justify-between gap-4 rounded-xl border border-border bg-canvas px-4 py-2.5">
              <dt className="text-ink-muted">Cooking Actions Recorded</dt>
              <dd className="font-mono text-xs font-semibold tabular-nums text-ink">
                {visualResults.length > 0 ? totalActionsCount : "—"}
              </dd>
            </div>
            <div className="flex items-start justify-between gap-4 rounded-xl border border-border bg-canvas px-4 py-2.5">
              <dt className="inline-flex items-center gap-1.5 text-ink-muted">
                <Eye className="h-3.5 w-3.5 text-accent-dark" aria-hidden="true" />
                <span>Average Frame Confidence</span>
              </dt>
              <dd className="font-mono text-xs font-semibold tabular-nums text-ink">
                {avgConfidence}
              </dd>
            </div>
            <div className="rounded-xl border border-border bg-canvas px-4 py-2.5">
              <dt className="text-xs text-ink-muted">Analysis ID</dt>
              <dd className="mt-0.5 break-all font-mono text-xs text-ink">
                {visualAnalysis?.analysis_id || "—"}
              </dd>
            </div>
            {transcription && (
              <div className="flex items-start justify-between gap-4 rounded-xl border border-border bg-canvas px-4 py-2.5">
                <dt className="inline-flex items-center gap-1.5 text-ink-muted">
                  <HardDrive
                    className="h-3.5 w-3.5 text-accent-dark"
                    aria-hidden="true"
                  />
                  <span>Transcription Status</span>
                </dt>
                <dd className="font-mono text-xs font-semibold uppercase text-ink">
                  {transcription.status || "not_started"}
                </dd>
              </div>
            )}
          </dl>
        </section>
      </div>

      {/* Consistent Bottom Page Navigation Bar */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-border bg-surface px-6 py-4 text-ink shadow-editorial">
        <button
          type="button"
          onClick={onPreviousPage}
          className="atelier-btn-secondary group inline-flex items-center gap-2 rounded-full border border-border bg-canvas px-5 py-2.5 text-sm font-semibold text-ink hover:border-accent focus:outline-none focus-visible:ring-2 focus-visible:ring-accent"
        >
          <ArrowLeft
            className="atelier-icon h-4 w-4 text-accent-dark group-hover:-translate-x-0.5"
            aria-hidden="true"
          />
          <span>Previous Page</span>
        </button>
      </div>
    </div>
  );
}
