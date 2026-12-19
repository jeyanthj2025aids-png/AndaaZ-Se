import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Eye,
  Loader2,
  RefreshCw,
  Sparkles,
} from "lucide-react";
import {
  fetchVisualAnalysisStatus,
  startVisualAnalysis,
} from "../../api/client";

const ACTIVE_STATUSES = new Set(["queued", "analyzing_frames"]);

const STATUS_META = {
  not_started: {
    label: "Ready for visual analysis",
    pill: "border-border bg-canvas text-ink-muted",
  },
  queued: {
    label: "Queued",
    pill: "border-accent/40 bg-accent-soft text-accent-dark",
  },
  analyzing_frames: {
    label: "Analyzing cooking scenes",
    pill: "border-accent/40 bg-accent-soft text-accent-dark",
  },
  completed: {
    label: "Visual analysis complete",
    pill: "border-emerald-300 bg-emerald-50 text-emerald-900",
  },
  failed: {
    label: "Visual analysis failed",
    pill: "border-red-300 bg-red-50 text-red-900",
  },
};

export function VisualAnalysisCard({
  video,
  mediaProcessing,
  onStatusChange,
  autoStart = false,
}) {
  const [analysis, setAnalysis] = useState({
    video_id: video.video_id,
    analysis_id: null,
    provider: "gemini",
    model_name: null,
    status: "not_started",
    total_frames: mediaProcessing?.frame_count || 0,
    analyzed_frame_count: 0,
    results: [],
    error_code: null,
    error_message: null,
  });
  const [isStarting, setIsStarting] = useState(false);
  const [requestError, setRequestError] = useState("");
  const autoTriggeredRef = useRef(false);

  const hasExtractedFrames = (mediaProcessing?.frame_count || 0) > 0;

  const pollStatus = useCallback(
    async (signal) => {
      try {
        const next = await fetchVisualAnalysisStatus(video.video_id, {
          signal,
        });
        setAnalysis(next);
        onStatusChange?.(next);
        setRequestError("");
        return next;
      } catch (err) {
        if (err.name === "AbortError") {
          return null;
        }
        setRequestError(
          err.message || "Unable to fetch visual analysis status."
        );
        return null;
      }
    },
    [video.video_id]
  );

  const handleStartVisualAnalysis = useCallback(async () => {
    setIsStarting(true);
    setRequestError("");
    try {
      const started = await startVisualAnalysis(video.video_id);
      setAnalysis(started);
      onStatusChange?.(started);
      if (ACTIVE_STATUSES.has(started.status)) {
        await pollStatus();
      }
    } catch (err) {
      setRequestError(err.message || "Unable to start visual analysis.");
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
        hasExtractedFrames &&
        current?.status === "not_started" &&
        !autoTriggeredRef.current
      ) {
        autoTriggeredRef.current = true;
        await handleStartVisualAnalysis();
      }
    })();
    return () => controller.abort();
  }, [pollStatus, autoStart, hasExtractedFrames, handleStartVisualAnalysis]);

  useEffect(() => {
    if (!ACTIVE_STATUSES.has(analysis.status)) {
      return undefined;
    }

    const controller = new AbortController();
    let cancelled = false;
    let timer = null;

    const tick = async () => {
      await pollStatus(controller.signal);
      if (!cancelled) {
        timer = setTimeout(tick, 1100);
      }
    };

    timer = setTimeout(tick, 1100);

    return () => {
      cancelled = true;
      clearTimeout(timer);
      controller.abort();
    };
  }, [analysis.status, pollStatus]);

  const statusMeta = STATUS_META[analysis.status] || STATUS_META.not_started;
  const isActive = ACTIVE_STATUSES.has(analysis.status) || isStarting;
  const canStart =
    hasExtractedFrames &&
    !isActive &&
    (analysis.status === "not_started" || analysis.status === "failed");

  return (
    <section
      aria-labelledby="visual-analysis-heading"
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
      {analysis.status === "completed" && (
        <div
          aria-hidden="true"
          className="absolute inset-x-0 top-0 h-1 bg-emerald-600"
        />
      )}

      <div className="flex flex-col gap-4 border-b border-border pb-5 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent-dark">
            Visual Intelligence
          </p>
          <h2
            id="visual-analysis-heading"
            className="mt-1 font-serif text-2xl font-semibold text-ink"
          >
            Analyze Cooking Scenes
          </h2>
          <p className="mt-1.5 text-sm leading-relaxed text-ink-muted">
            Identifies visible ingredients, cooking actions, cookware, stage
            transitions, and uncertain details across your video.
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
            <Eye className="atelier-icon h-3.5 w-3.5" />
          )}
          <span>{statusMeta.label}</span>
        </span>
      </div>

      {!hasExtractedFrames ? (
        <div
          role="status"
          className="mt-5 rounded-2xl border border-border bg-canvas p-4 text-sm text-ink-muted"
        >
          Visual analysis needs prepared cooking scenes from video preparation
          first.
        </div>
      ) : (
        <div className="mt-6 flex flex-wrap items-center gap-3">
          {canStart && (
            <button
              type="button"
              onClick={handleStartVisualAnalysis}
              disabled={isActive}
              className="atelier-btn-primary group inline-flex items-center justify-center gap-2 rounded-full bg-accent px-6 py-2.5 text-sm font-semibold text-surface hover:bg-accent-hover focus:outline-none focus-visible:ring-2 focus-visible:ring-accent disabled:cursor-not-allowed disabled:opacity-60"
            >
              <Sparkles className="atelier-icon h-4 w-4" />
              <span>
                {analysis.status === "failed"
                  ? "Retry visual analysis"
                  : "Start visual analysis"}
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

          {isActive && (
            <span className="inline-flex items-center gap-1.5 rounded-full border border-accent/35 bg-accent-soft px-3 py-1 text-xs font-semibold text-accent-dark">
              <span
                aria-hidden="true"
                className="h-2 w-2 animate-copper-breathe rounded-full bg-accent"
              />
              <span>Auto-updating live</span>
            </span>
          )}
        </div>
      )}

      {isActive && analysis.total_frames > 0 && (
        <div className="mt-4 space-y-1.5">
          <div
            role="progressbar"
            aria-label="Visual scene analysis progress"
            aria-valuemin={0}
            aria-valuemax={analysis.total_frames}
            aria-valuenow={analysis.analyzed_frame_count}
            className="relative h-2.5 w-full overflow-hidden rounded-full border border-border bg-champagne/75"
          >
            <div
              className="relative h-full overflow-hidden rounded-full bg-gradient-to-r from-accent-dark via-accent to-gold transition-all duration-500"
              style={{
                width: `${Math.min(
                  100,
                  Math.round(
                    (analysis.analyzed_frame_count / analysis.total_frames) *
                      100
                  )
                )}%`,
              }}
            >
              <div className="absolute inset-0 w-1/2 animate-shimmer-beam bg-gradient-to-r from-transparent via-white/40 to-transparent" />
            </div>
          </div>
        </div>
      )}

      {(requestError || analysis.status === "failed") && (
        <div
          role="alert"
          className="mt-5 flex items-start gap-3 rounded-2xl border border-red-300 bg-red-50 p-4 text-sm text-red-900"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
          <div className="min-w-0 flex-1">
            <p className="font-semibold">Visual analysis could not complete</p>
            <p className="mt-0.5 text-red-800">
              {requestError ||
                analysis.error_message ||
                "An error occurred while analyzing cooking scenes."}
            </p>
          </div>
        </div>
      )}

      {analysis.status === "completed" && (
        <div className="mt-5">
          <div
            role="status"
            className="animate-badge-pop flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-emerald-200 bg-emerald-50/75 px-4 py-3 text-sm font-medium text-emerald-950"
          >
            <div className="flex items-center gap-2.5">
              <CheckCircle2 className="h-4.5 w-4.5 shrink-0 text-emerald-700" />
              <span>
                Your cooking scenes have been inspected. Continue to Discover to
                build your recipe.
              </span>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
