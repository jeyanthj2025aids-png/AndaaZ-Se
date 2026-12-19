import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Languages,
  Loader2,
  Mic,
  RefreshCw,
} from "lucide-react";
import {
  fetchTranscriptionStatus,
  startTranscription,
} from "../../api/client";

const ACTIVE_STATUSES = new Set(["queued", "uploading_audio", "in_progress"]);

const LANGUAGE_OPTIONS = [
  { value: "en-IN", label: "English (India) — en-IN" },
  { value: "ta-IN", label: "Tamil — ta-IN" },
  { value: "hi-IN", label: "Hindi — hi-IN" },
  {
    value: "auto",
    label: "Auto-detect single language (ta-IN / en-IN / hi-IN)",
  },
  {
    value: "multi",
    label: "Multi-language switching (ta-IN / en-IN / hi-IN)",
  },
];

const STATUS_META = {
  not_started: {
    label: "Ready to transcribe",
    pill: "border-border bg-canvas text-ink-muted",
  },
  queued: {
    label: "Queued",
    pill: "border-accent/40 bg-accent-soft text-accent-dark",
  },
  uploading_audio: {
    label: "Preparing audio",
    pill: "border-accent/40 bg-accent-soft text-accent-dark",
  },
  in_progress: {
    label: "Transcribing spoken instructions",
    pill: "border-accent/40 bg-accent-soft text-accent-dark",
  },
  completed: {
    label: "Transcript ready",
    pill: "border-emerald-300 bg-emerald-50 text-emerald-900",
  },
  failed: {
    label: "Transcription failed",
    pill: "border-red-300 bg-red-50 text-red-900",
  },
};

function formatTimestamp(seconds) {
  if (!Number.isFinite(seconds) || seconds < 0) {
    return "—";
  }
  const mins = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60)
    .toString()
    .padStart(2, "0");
  return `${String(mins).padStart(2, "0")}:${secs}`;
}

function formatConfidence(confidence) {
  if (!Number.isFinite(confidence)) {
    return "—";
  }
  return `${(confidence * 100).toFixed(1)}%`;
}

export function TranscriptionCard({
  video,
  mediaProcessing,
  onStatusChange,
}) {
  const [languageMode, setLanguageMode] = useState("en-IN");
  const [transcription, setTranscription] = useState({
    video_id: video.video_id,
    provider: "aws_transcribe",
    job_name: null,
    status: "not_started",
    requested_language_mode: "en-IN",
    detected_language: null,
    detected_languages: [],
    average_confidence: null,
    transcript_text: null,
    segments: [],
    segment_count: 0,
    language_limitations_note: null,
    error_code: null,
    error_message: null,
  });
  const [isStarting, setIsStarting] = useState(false);
  const [requestError, setRequestError] = useState("");

  const hasExtractedAudio = Boolean(mediaProcessing?.audio?.extracted);

  const pollStatus = useCallback(
    async (signal) => {
      try {
        const next = await fetchTranscriptionStatus(video.video_id, { signal });
        setTranscription(next);
        onStatusChange?.(next);
        setRequestError("");
      } catch (err) {
        if (err.name === "AbortError") {
          return;
        }
        setRequestError(
          err.message || "Unable to fetch transcription status."
        );
      }
    },
    [video.video_id]
  );

  useEffect(() => {
    const controller = new AbortController();
    pollStatus(controller.signal);
    return () => controller.abort();
  }, [pollStatus]);

  useEffect(() => {
    if (!ACTIVE_STATUSES.has(transcription.status)) {
      return undefined;
    }

    const controller = new AbortController();
    let cancelled = false;
    let timer = null;

    const tick = async () => {
      await pollStatus(controller.signal);
      if (!cancelled) {
        timer = setTimeout(tick, 1400);
      }
    };

    timer = setTimeout(tick, 1400);

    return () => {
      cancelled = true;
      clearTimeout(timer);
      controller.abort();
    };
  }, [transcription.status, pollStatus]);

  const handleStartTranscription = async () => {
    setIsStarting(true);
    setRequestError("");
    try {
      const started = await startTranscription(video.video_id, {
        languageMode,
      });
      setTranscription(started);
      onStatusChange?.(started);
      if (ACTIVE_STATUSES.has(started.status)) {
        await pollStatus();
      }
    } catch (err) {
      setRequestError(err.message || "Unable to start transcription.");
    } finally {
      setIsStarting(false);
    }
  };

  const statusMeta =
    STATUS_META[transcription.status] || STATUS_META.not_started;
  const isActive = ACTIVE_STATUSES.has(transcription.status) || isStarting;
  const canStart =
    hasExtractedAudio &&
    !isActive &&
    (transcription.status === "not_started" ||
      transcription.status === "failed");

  const segments = transcription.segments || [];

  return (
    <section
      aria-labelledby="transcription-heading"
      className="relative overflow-hidden rounded-3xl border border-border bg-surface p-6 text-ink shadow-editorial transition-all duration-300 sm:p-8"
    >
      <div className="flex flex-col gap-4 border-b border-border pb-5 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent-dark">
            Speech-to-Text
          </p>
          <h2
            id="transcription-heading"
            className="mt-1 font-serif text-2xl font-semibold text-ink"
          >
            Transcribe Spoken Instructions
          </h2>
          <p className="mt-1.5 text-sm text-ink-muted">
            Preserves the original spoken cooking language with timestamps and
            word confidence.
          </p>
        </div>

        <span
          className={`inline-flex shrink-0 items-center gap-2 rounded-full border px-3 py-1 text-xs font-medium ${statusMeta.pill}`}
          role="status"
          aria-live="polite"
        >
          {isActive ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
          ) : (
            <Mic className="h-3.5 w-3.5" />
          )}
          <span>{statusMeta.label}</span>
        </span>
      </div>

      {!hasExtractedAudio ? (
        <div
          role="status"
          className="mt-4 rounded-xl border border-border bg-canvas/80 p-4 text-sm text-ink-muted"
        >
          Transcription is unavailable because no audio track was extracted from
          this video
          {mediaProcessing?.audio?.reason
            ? ` (${mediaProcessing.audio.reason})`
            : "."}
        </div>
      ) : (
        <div className="mt-5 space-y-4">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
            <div className="flex-1">
              <label
                htmlFor="transcription-language"
                className="block text-xs font-medium text-ink-subtle"
              >
                Spoken Language Mode
              </label>
              <select
                id="transcription-language"
                value={languageMode}
                onChange={(e) => setLanguageMode(e.target.value)}
                disabled={isActive || transcription.status === "completed"}
                className="mt-1.5 w-full rounded-xl border border-border bg-canvas px-3.5 py-2.5 text-sm text-ink focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/30 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {LANGUAGE_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              {canStart && (
                <button
                  type="button"
                  onClick={handleStartTranscription}
                  disabled={isActive}
                  className="inline-flex items-center justify-center gap-2 rounded-full bg-accent px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:bg-accent-hover focus:outline-none focus:ring-2 focus:ring-accent/40 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  <Languages className="h-4 w-4" />
                  <span>
                    {transcription.status === "failed"
                      ? "Retry transcription"
                      : "Start transcription"}
                  </span>
                </button>
              )}

              <button
                type="button"
                onClick={() => pollStatus()}
                disabled={isStarting}
                className="inline-flex items-center justify-center gap-2 rounded-full border border-border bg-canvas px-4 py-2 text-sm font-medium text-ink transition-all duration-200 hover:-translate-y-0.5 hover:border-accent/40 hover:bg-accent-soft/60 focus:outline-none focus:ring-2 focus:ring-accent/40 disabled:cursor-not-allowed disabled:opacity-60"
              >
                <RefreshCw className="h-4 w-4 text-accent" />
                <span>Refresh status</span>
              </button>
            </div>
          </div>

          {languageMode === "multi" && (
            <p className="rounded-xl border border-border bg-canvas/70 px-3.5 py-2.5 text-xs text-ink-muted">
              Note: Multi-language detection identifies the dominant language per
              segment (works best on 30s+ of speech) and may have lower accuracy
              on rapid mid-sentence Tamil-English or Hindi-English switching.
            </p>
          )}
        </div>
      )}

      {(requestError || transcription.status === "failed") && (
        <div
          role="alert"
          className="mt-5 flex items-start gap-3 rounded-2xl border border-red-300 bg-red-50 p-4 text-sm text-red-900"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
          <div className="min-w-0 flex-1">
            <p className="font-semibold">Transcription failed</p>
            <p className="mt-0.5 text-red-800">
              {requestError ||
                transcription.error_message ||
                "An error occurred while transcribing spoken instructions."}
            </p>
          </div>
        </div>
      )}

      {transcription.status === "completed" && (
        <div className="mt-5 space-y-4">
          <div
            role="status"
            className="flex items-center gap-2.5 rounded-2xl border border-emerald-200 bg-emerald-50/75 px-4 py-3 text-sm font-medium text-emerald-950"
          >
            <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-700" />
            <span>Spoken transcript is ready.</span>
          </div>

          <dl className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="rounded-2xl border border-border bg-canvas px-4 py-3">
              <dt className="text-xs font-medium text-ink-muted">
                Detected Language
              </dt>
              <dd className="mt-1 font-mono text-sm font-semibold text-ink">
                {transcription.detected_languages?.length > 1
                  ? transcription.detected_languages.join(", ")
                  : transcription.detected_language ||
                    transcription.requested_language_mode}
              </dd>
            </div>
            <div className="rounded-2xl border border-border bg-canvas px-4 py-3">
              <dt className="text-xs font-medium text-ink-muted">
                Average Confidence
              </dt>
              <dd className="mt-1 text-sm font-semibold text-ink">
                {formatConfidence(transcription.average_confidence)}
              </dd>
            </div>
            <div className="rounded-2xl border border-border bg-canvas px-4 py-3">
              <dt className="text-xs font-medium text-ink-muted">
                Timestamped Segments
              </dt>
              <dd className="mt-1 text-sm font-semibold text-ink">
                {transcription.segment_count}
              </dd>
            </div>
          </dl>

          {transcription.language_limitations_note && (
            <p className="rounded-2xl border border-border bg-canvas px-4 py-3 text-xs text-ink-muted">
              {transcription.language_limitations_note}
            </p>
          )}

          <div className="rounded-2xl border border-border bg-canvas p-4">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-ink-subtle">
              Original Transcript
            </h3>
            <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-ink">
              {transcription.transcript_text || "No speech detected in audio."}
            </p>
          </div>

          {segments.length > 0 && (
            <div className="space-y-2">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-ink-subtle">
                Timestamped Segments
              </h3>
              <ul className="divide-y divide-border rounded-2xl border border-border bg-canvas">
                {segments.map((seg) => (
                  <li
                    key={seg.index}
                    className="flex flex-col gap-1 px-4 py-3 sm:flex-row sm:items-start sm:gap-4"
                  >
                    <div className="shrink-0 font-mono text-xs font-semibold text-accent-dark">
                      {formatTimestamp(seg.start_time_seconds)} –{" "}
                      {formatTimestamp(seg.end_time_seconds)}
                    </div>
                    <p className="flex-1 text-sm text-ink">{seg.text}</p>
                    <div className="flex shrink-0 items-center gap-2 font-mono text-xs text-ink-muted">
                      {seg.language_code && <span>{seg.language_code}</span>}
                      {seg.confidence !== null &&
                        seg.confidence !== undefined && (
                          <span>{formatConfidence(seg.confidence)}</span>
                        )}
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
