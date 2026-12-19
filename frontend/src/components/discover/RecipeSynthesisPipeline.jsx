import { AlertCircle, Check, Loader2 } from "lucide-react";

export const RECIPE_SYNTHESIS_STAGES = [
  {
    id: "observations",
    number: "01",
    label: "Reviewing Cooking Observations",
    pendingNote: "Awaiting confirmed scenes",
    activeNote: "Gathering confirmed visual & spoken cues",
  },
  {
    id: "ingredients",
    number: "02",
    label: "Identifying Ingredients",
    pendingNote: "Pending AI synthesis",
    activeNote: "Extracting ingredients & quantities via AI",
  },
  {
    id: "actions",
    number: "03",
    label: "Understanding Cooking Actions",
    pendingNote: "Pending AI synthesis",
    activeNote: "Mapping techniques & cookware actions",
  },
  {
    id: "instructions",
    number: "04",
    label: "Organizing Recipe Instructions",
    pendingNote: "Pending AI synthesis",
    activeNote: "Ordering steps, timings & uncertainty notes",
  },
  {
    id: "finalizing",
    number: "05",
    label: "Finalizing Your Recipe",
    pendingNote: "Awaiting structured validation",
    activeNote: "Validating recipe structure",
  },
];

function getSynthesisStageState(stageId, status, isStarting) {
  const effectiveStatus =
    status === "not_started" && isStarting ? "queued" : status;

  if (effectiveStatus === "completed") {
    return "completed";
  }
  if (effectiveStatus === "failed") {
    return stageId === "observations" ? "completed" : "failed";
  }
  if (effectiveStatus === "queued") {
    return stageId === "observations" ? "active" : "pending";
  }
  if (effectiveStatus === "synthesizing") {
    if (stageId === "observations") return "completed";
    if (
      stageId === "ingredients" ||
      stageId === "actions" ||
      stageId === "instructions"
    ) {
      return "active";
    }
    return "pending";
  }
  return "pending";
}

function getPipelineTrackWidth(status, isStarting) {
  const effectiveStatus =
    status === "not_started" && isStarting ? "queued" : status;
  if (effectiveStatus === "completed") return "100%";
  if (effectiveStatus === "synthesizing") return "62%";
  if (effectiveStatus === "queued") return "18%";
  return "0%";
}

export function RecipeSynthesisPipeline({
  status = "not_started",
  isStarting = false,
  compact = false,
}) {
  const isActive =
    status === "queued" || status === "synthesizing" || isStarting;
  const trackWidth = getPipelineTrackWidth(status, isStarting);

  if (compact && status === "completed") {
    return (
      <div
        aria-label="Completed recipe generation stages"
        className="rounded-2xl border border-emerald-200 bg-surface px-4 py-3.5 shadow-sm sm:px-6"
      >
        <ol className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-5">
          {RECIPE_SYNTHESIS_STAGES.map((stage) => (
            <li
              key={stage.id}
              data-recipe-stage-state="completed"
              className="flex items-center gap-2.5 rounded-xl border border-emerald-200 bg-emerald-50/75 px-3 py-2 text-xs font-semibold text-emerald-950"
            >
              <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-emerald-600 text-white">
                <Check className="h-3.5 w-3.5" strokeWidth={2.75} aria-hidden="true" />
              </span>
              <span className="leading-snug">{stage.label}</span>
            </li>
          ))}
        </ol>
      </div>
    );
  }

  return (
    <div className="relative mt-6">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute left-[10%] right-[10%] top-[1.35rem] hidden h-2 overflow-hidden rounded-full border border-border bg-champagne/65 md:block"
      >
        <div
          className={`h-full rounded-full transition-all duration-700 ease-out ${
            status === "failed"
              ? "bg-red-500"
              : "bg-gradient-to-r from-emerald-600 via-emerald-500 to-accent"
          }`}
          style={{ width: trackWidth }}
        />
        {isActive && (
          <div className="absolute inset-y-0 left-0 w-1/3 animate-shimmer-beam bg-gradient-to-r from-transparent via-surface/95 to-transparent" />
        )}
      </div>

      <ol
        aria-label="Recipe generation stages"
        className="relative grid grid-cols-1 gap-3.5 md:grid-cols-5 md:items-stretch md:gap-3"
      >
        {RECIPE_SYNTHESIS_STAGES.map((stage, idx) => {
          const state = getSynthesisStageState(stage.id, status, isStarting);
          const isLast = idx === RECIPE_SYNTHESIS_STAGES.length - 1;

          return (
            <li
              key={stage.id}
              data-recipe-stage-state={state}
              style={{ animationDelay: `${idx * 65}ms` }}
              className={`animate-card-stagger relative flex items-start gap-3 md:flex-col md:items-center md:text-center ${
                !isLast ? "pb-2 md:pb-0" : ""
              }`}
            >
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
                      ? "animate-copper-breathe scale-105 border-accent bg-gradient-to-br from-accent to-accent-dark text-surface ring-4 ring-accent/20 shadow-md"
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
                ) : state === "failed" ? (
                  <AlertCircle className="h-5 w-5 text-red-600" aria-hidden="true" />
                ) : (
                  <span>{stage.number}</span>
                )}
              </div>

              <div
                className={`flex h-full w-full flex-col justify-between rounded-2xl border px-3 py-3 transition-all duration-300 ${
                  state === "completed"
                    ? "border-emerald-200 bg-emerald-50/75 text-emerald-950 shadow-sm"
                    : state === "active"
                      ? "border-accent bg-forest text-canvas shadow-copper-selected"
                      : state === "failed"
                        ? "border-red-200 bg-red-50/70 text-red-950"
                        : "border-border bg-canvas text-ink-muted"
                }`}
              >
                <div>
                  <span
                    className={`inline-block rounded-full px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-[0.14em] ${
                      state === "completed"
                        ? "bg-emerald-600/15 text-emerald-900"
                        : state === "active"
                          ? "bg-gold/20 text-gold"
                          : state === "failed"
                            ? "bg-red-200/70 text-red-900"
                            : "bg-champagne/60 text-ink-muted"
                    }`}
                  >
                    Stage {stage.number}
                  </span>
                  <p
                    className={`mt-1.5 text-sm font-semibold leading-snug ${
                      state === "active" ? "text-canvas" : "text-ink"
                    }`}
                  >
                    {stage.label}
                  </p>
                </div>

                <p
                  className={`mt-2 text-xs font-medium leading-relaxed ${
                    state === "completed"
                      ? "text-emerald-800"
                      : state === "active"
                        ? "text-champagne"
                        : state === "failed"
                          ? "text-red-800"
                          : "text-ink-muted"
                  }`}
                >
                  {state === "completed"
                    ? "Verified"
                    : state === "active"
                      ? stage.activeNote
                      : state === "failed"
                        ? "Stopped"
                        : stage.pendingNote}
                </p>
              </div>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
