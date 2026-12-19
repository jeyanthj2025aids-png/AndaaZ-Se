import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  Check,
  CheckCircle2,
  Film,
  Loader2,
  Play,
  RefreshCw,
} from "lucide-react";
import {
  fetchMediaProcessingStatus,
  startMediaProcessing,
} from "../../api/client";

const ACTIVE_STATUSES = new Set([
  "queued",
  "probing",
  "extracting_audio",
  "sampling_frames",
]);

const STATUS_META = {
  not_started: {
    label: "Ready to prepare",
    pill: "border-border bg-canvas text-ink-muted",
  },
  queued: {
    label: "Preparing video",
    pill: "border-accent/40 bg-accent-soft text-accent-dark",
  },
  probing: {
    label: "Preparing video",
    pill: "border-accent/40 bg-accent-soft text-accent-dark",
  },
  extracting_audio: {
    label: "Extracting audio",
    pill: "border-accent/40 bg-accent-soft text-accent-dark",
  },
  sampling_frames: {
    label: "Inspecting cooking scenes",
    pill: "border-accent/40 bg-accent-soft text-accent-dark",
  },
  completed: {
    label: "Ready for analysis",
    pill: "border-emerald-300 bg-emerald-50 text-emerald-900",
  },
  failed: {
    label: "Preparation failed",
    pill: "border-red-300 bg-red-50 text-red-900",
  },
};

const USER_STAGES = [
  {
    id: "prepare",
    number: "01",
    label: "Preparing video",
    caption: "Validating video container & duration",
  },
  {
    id: "audio",
    number: "02",
    label: "Extracting audio",
    caption: "Separating spoken culinary audio",
  },
  {
    id: "scenes",
    number: "03",
    label: "Inspecting cooking scenes",
    caption: "Capturing representative cooking frames",
  },
  {
    id: "ready",
    number: "04",
    label: "Preparing analysis",
    caption: "Readying scenes for visual intelligence",
  },
];

function getStageState(stageId, status) {
  if (status === "completed") {
    return "completed";
  }

  if (status === "queued" || status === "probing") {
    return stageId === "prepare" ? "active" : "pending";
  }

  if (status === "extracting_audio") {
    if (stageId === "prepare") return "completed";
    if (stageId === "audio") return "active";
    return "pending";
  }

  if (status === "sampling_frames") {
    if (stageId === "prepare" || stageId === "audio") return "completed";
    if (stageId === "scenes") return "active";
    return "pending";
  }

  if (status === "failed") {
    return "failed";
  }

  return "pending";
}

function getTimelineLineWidth(status) {
  if (status === "completed") return "100%";
  if (status === "sampling_frames") return "66.66%";
  if (status === "extracting_audio") return "33.33%";
  return "0%";
}

function formatDuration(seconds) {
  if (!Number.isFinite(seconds) || seconds <= 0) {
    return "—";
  }
  if (seconds < 60) {
    return `${seconds.toFixed(1)}s`;
  }
  const mins = Math.floor(seconds / 60);
  const secs = (seconds % 60).toFixed(0).padStart(2, "0");
  return `${mins}m ${secs}s`;
}

export function MediaProcessingCard({
  video,
  onStatusChange,
  autoStart = false,
}) {
  const [processing, setProcessing] = useState({
    video_id: video.video_id,
    status: "not_started",
    metadata: null,
    audio: null,
    frames: [],
    frame_count: 0,
    error_code: null,
    error_message: null,
  });
  const [isStarting, setIsStarting] = useState(false);
  const [requestError, setRequestError] = useState("");
  const autoTriggeredRef = useRef(false);

  const pollStatus = useCallback(
    async (signal) => {
      try {
        const next = await fetchMediaProcessingStatus(video.video_id, {
          signal,
        });
        setProcessing(next);
        onStatusChange?.(next);
        setRequestError("");
        return next;
      } catch (err) {
        if (err.name === "AbortError") {
          return null;
        }
        setRequestError(
          err.message || "Unable to check video preparation status."
        );
        return null;
      }
    },
    [video.video_id]
  );

  const handleStartProcessing = useCallback(async () => {
    setIsStarting(true);
    setRequestError("");
    try {
      const started = await startMediaProcessing(video.video_id);
      setProcessing(started);
      onStatusChange?.(started);
      if (ACTIVE_STATUSES.has(started.status)) {
        await pollStatus();
      }
    } catch (err) {
      setRequestError(err.message || "Unable to start video preparation.");
    } finally {
      setIsStarting(false);
    }
  }, [video.video_id, pollStatus]);

  useEffect(() => {
    autoTriggeredRef.current = false;
  }, [video.video_id]);

  useEffect(() => {
    const controller = new AbortController();
    (async () => {
      const current = await pollStatus(controller.signal);
      if (
        !controller.signal.aborted &&
        autoStart &&
        current?.status === "not_started" &&
        !autoTriggeredRef.current
      ) {
        autoTriggeredRef.current = true;
        await handleStartProcessing();
      }
    })();
    return () => controller.abort();
  }, [pollStatus, autoStart, handleStartProcessing]);

  useEffect(() => {
    if (!ACTIVE_STATUSES.has(processing.status)) {
      return undefined;
    }

    const controller = new AbortController();
    let cancelled = false;
    let timer = null;

    const tick = async () => {
      await pollStatus(controller.signal);
      if (!cancelled) {
        timer = setTimeout(tick, 900);
      }
    };

    timer = setTimeout(tick, 900);

    return () => {
      cancelled = true;
      clearTimeout(timer);
      controller.abort();
    };
  }, [processing.status, pollStatus]);

  const statusMeta =
    STATUS_META[processing.status] || STATUS_META.not_started;
  const isActive = ACTIVE_STATUSES.has(processing.status) || isStarting;
  const canStart =
    !isActive &&
    (processing.status === "not_started" || processing.status === "failed");

  const metadata = processing.metadata;
  const audio = processing.audio;
  const lineWidth = getTimelineLineWidth(processing.status);

  return (
    <section
      aria-labelledby="media-processing-heading"
      className="relative overflow-hidden rounded-3xl border border-border bg-surface p-6 text-ink shadow-editorial transition-all duration-300 sm:p-8"
    >
      {isActive && (
        <div
          aria-hidden="true"
          className="absolute inset-x-0 top-0 h-1 overflow-hidden bg-accent-soft"
        >
          <div className="h-full w-1/2 animate-shimmer-beam bg-gradient-to-r from-transparent via-accent to-transparent" />
        </div>
      )}
      {processing.status === "completed" && (
        <div
          aria-hidden="true"
          className="absolute inset-x-0 top-0 h-1 bg-emerald-600"
        />
      )}

      <div className="flex flex-col gap-4 border-b border-border pb-5 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent-dark">
            Video Preparation
          </p>
          <h2
            id="media-processing-heading"
            className="mt-1 font-serif text-2xl font-semibold text-ink"
          >
            Preparing Your Cooking Video
          </h2>
          <p className="mt-1.5 text-sm leading-relaxed text-ink-muted">
            Checking{" "}
            <span className="font-semibold text-ink">
              {video.original_filename}
            </span>{" "}
            and separating cooking scenes so AI inspection can begin.
          </p>
        </div>

        <span
          className={`inline-flex shrink-0 items-center gap-2 rounded-full border px-3.5 py-1.5 text-xs font-semibold transition-all duration-300 ${
            isActive ? "animate-copper-breathe " : ""
          }${statusMeta.pill}`}
          role="status"
          aria-live="polite"
        >
          {isActive ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin text-accent-dark" />
          ) : (
            <Film className="atelier-icon h-3.5 w-3.5" />
          )}
          <span>{statusMeta.label}</span>
        </span>
      </div>

      {/* Sequential 4-stage progress timeline with stylish tick nodes and uniform cards */}
      <div className="relative mt-7">
        {/* Desktop horizontal progress track */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute left-[12.5%] right-[12.5%] top-[1.35rem] hidden h-2 overflow-hidden rounded-full border border-border bg-champagne/65 md:block"
        >
          <div
            className="h-full rounded-full bg-gradient-to-r from-emerald-600 via-emerald-500 to-accent transition-all duration-700 ease-out"
            style={{ width: lineWidth }}
          />
          {isActive && (
            <div className="absolute inset-y-0 left-0 w-1/3 animate-shimmer-beam bg-gradient-to-r from-transparent via-surface/95 to-transparent" />
          )}
        </div>

        <ol
          aria-label="Video preparation stages"
          className="relative grid grid-cols-1 gap-4 md:grid-cols-4 md:items-stretch md:gap-4"
        >
          {USER_STAGES.map((stage, idx) => {
            const state = getStageState(stage.id, processing.status);
            const isLast = idx === USER_STAGES.length - 1;

            return (
              <li
                key={stage.id}
                data-stage-state={state}
                style={{ animationDelay: `${idx * 75}ms` }}
                className={`animate-card-stagger relative flex items-start gap-3.5 md:flex-col md:items-center md:text-center ${
                  !isLast ? "pb-3 md:pb-0" : ""
                }`}
              >
                {/* Mobile vertical connector line */}
                {!isLast && (
                  <span
                    aria-hidden="true"
                    className={`absolute left-[1.45rem] top-11 bottom-0 w-0.5 transition-colors duration-500 md:hidden ${
                      state === "completed"
                        ? "bg-emerald-600"
                        : state === "active"
                          ? "bg-accent"
                          : "bg-border"
                    }`}
                  />
                )}

                <div
                  className={`relative z-10 flex h-12 w-12 shrink-0 items-center justify-center rounded-full border-2 font-mono text-xs font-semibold tabular-nums transition-all duration-300 ${
                    state === "completed"
                      ? "animate-badge-pop border-emerald-500 bg-gradient-to-br from-emerald-600 to-forest text-white ring-4 ring-emerald-500/15 shadow-sm"
                      : state === "active"
                        ? "animate-copper-breathe scale-110 border-accent bg-gradient-to-br from-accent to-accent-dark text-surface ring-4 ring-accent/20 shadow-md"
                        : state === "failed"
                          ? "border-red-400 bg-red-50 text-red-700"
                          : "border-border bg-canvas text-ink-muted"
                  }`}
                >
                  {state === "completed" ? (
                    <Check
                      className="atelier-tick-draw h-5 w-5 text-white"
                      strokeWidth={2.75}
                      aria-hidden="true"
                    />
                  ) : state === "active" ? (
                    <Loader2
                      className="h-5 w-5 animate-spin text-surface"
                      aria-hidden="true"
                    />
                  ) : (
                    <span>{stage.number}</span>
                  )}
                </div>

                <div
                  className={`flex h-full w-full flex-col justify-between rounded-2xl border px-3.5 py-3.5 transition-all duration-300 ${
                    state === "completed"
                      ? "border-emerald-200 bg-emerald-50/75 text-emerald-950 shadow-sm"
                      : state === "active"
                        ? "border-accent bg-forest text-canvas shadow-copper-selected"
                        : state === "failed"
                          ? "border-red-200 bg-red-50/60 text-ink-muted"
                          : "border-border bg-canvas text-ink-muted"
                  }`}
                >
                  <div>
                    <div className="flex items-center justify-between gap-2 md:justify-center">
                      <span
                        className={`rounded-full px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-[0.14em] ${
                          state === "completed"
                            ? "bg-emerald-600/15 text-emerald-900"
                            : state === "active"
                              ? "bg-gold/20 text-gold"
                              : "bg-champagne/60 text-ink-muted"
                        }`}
                      >
                        Step {stage.number}
                      </span>
                    </div>
                    <p
                      className={`mt-2 text-sm font-semibold leading-snug capitalize ${
                        state === "active" ? "text-canvas" : "text-ink"
                      }`}
                    >
                      {stage.label}
                    </p>
                  </div>

                  <p
                    className={`mt-2 inline-flex items-center justify-center gap-1 text-xs font-medium leading-relaxed ${
                      state === "completed"
                        ? "text-emerald-800"
                        : state === "active"
                          ? "text-champagne"
                          : "text-ink-muted"
                    }`}
                  >
                    {state === "completed" && (
                      <Check
                        className="h-3.5 w-3.5 shrink-0 text-emerald-700"
                        strokeWidth={2.5}
                        aria-hidden="true"
                      />
                    )}
                    <span>
                      {state === "completed"
                        ? "Completed"
                        : state === "active"
                          ? stage.caption
                          : state === "failed"
                            ? "Stopped"
                            : stage.caption}
                    </span>
                  </p>
                </div>
              </li>
            );
          })}
        </ol>
      </div>

      <div className="mt-6 flex flex-wrap items-center gap-3">
        {canStart && (
          <button
            type="button"
            onClick={handleStartProcessing}
            disabled={isActive}
            className="atelier-btn-primary group inline-flex items-center justify-center gap-2 rounded-full bg-accent px-6 py-2.5 text-sm font-semibold text-surface hover:bg-accent-hover focus:outline-none focus-visible:ring-2 focus-visible:ring-accent disabled:cursor-not-allowed disabled:opacity-60"
          >
            <Play className="atelier-icon h-4 w-4" />
            <span>
              {processing.status === "failed"
                ? "Retry preparation"
                : "Prepare video"}
            </span>
          </button>
        )}

        <button
          type="button"
          onClick={() => pollStatus()}
          disabled={isStarting}
          className="atelier-btn-secondary group inline-flex items-center justify-center gap-2 rounded-full border border-border bg-canvas px-4 py-2 text-sm font-semibold text-ink hover:bg-accent-soft/50 focus:outline-none focus-visible:ring-2 focus-visible:ring-accent disabled:cursor-not-allowed disabled:opacity-60"
        >
          <RefreshCw className="atelier-icon h-4 w-4 text-accent-dark" />
          <span>Refresh status</span>
        </button>
      </div>

      {(requestError || processing.status === "failed") && (
        <div
          role="alert"
          className="mt-5 flex items-start gap-3 rounded-2xl border border-red-300 bg-red-50 p-4 text-sm text-red-900"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
          <div className="min-w-0 flex-1">
            <p className="font-semibold">Unable to prepare this video</p>
            <p className="mt-0.5 text-red-800">
              {requestError ||
                processing.error_message ||
                "An unknown error occurred while preparing your video."}
            </p>
          </div>
        </div>
      )}

      {processing.status === "completed" && (
        <div
          role="status"
          className="animate-badge-pop mt-5 flex items-center gap-2.5 rounded-2xl border border-emerald-200 bg-emerald-50/75 px-4 py-3 text-sm font-medium text-emerald-950"
        >
          <CheckCircle2 className="h-4.5 w-4.5 shrink-0 text-emerald-700" />
          <span>
            Your cooking video is ready for step-by-step recipe analysis.
          </span>
        </div>
      )}

      {(metadata || audio) && (
        <dl className="mt-5 grid grid-cols-1 gap-3.5 border-t border-border pt-5 sm:grid-cols-2">
          <div className="atelier-card-hover animate-card-stagger stagger-1 rounded-2xl border border-border bg-canvas px-4 py-4">
            <dt className="text-xs font-semibold uppercase tracking-[0.12em] text-ink-muted">
              Duration
            </dt>
            <dd className="mt-1.5 font-serif text-xl font-semibold tabular-nums text-ink">
              {metadata ? formatDuration(metadata.duration_seconds) : "—"}
            </dd>
          </div>

          <div className="atelier-card-hover animate-card-stagger stagger-2 rounded-2xl border border-border bg-canvas px-4 py-4">
            <dt className="text-xs font-semibold uppercase tracking-[0.12em] text-ink-muted">
              Audio Track
            </dt>
            <dd className="mt-1.5 text-sm font-semibold text-ink">
              {!audio && "—"}
              {audio && audio.extracted && (
                <span>Captured for voice review</span>
              )}
              {audio && !audio.extracted && (
                <span className="text-ink-muted">
                  Unavailable ({audio.reason || "No audio stream"})
                </span>
              )}
            </dd>
          </div>
        </dl>
      )}
    </section>
  );
}
