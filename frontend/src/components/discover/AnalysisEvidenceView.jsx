import {
  AlertTriangle,
  ArrowLeft,
  Clock,
  Eye,
  Flame,
  MessageSquareText,
  RotateCcw,
  Utensils,
} from "lucide-react";
import {
  CERTAINTY_BADGE_META,
  formatRecipeDuration,
  formatRecipeTimestamp,
} from "../../utils/recipeSummary";

function splitObservationBullets(observationsText, appearanceChanges) {
  const parts = String(observationsText || "")
    .split(/(?<=[.!?])\s+/)
    .map((line) => line.trim())
    .filter(Boolean);
  if (appearanceChanges && appearanceChanges.trim()) {
    parts.push(`Food appearance: ${appearanceChanges.trim()}`);
  }
  return parts;
}

export function AnalysisEvidenceView({
  video,
  mediaProcessing,
  visualAnalysis,
  transcription,
  onBackToDiscover,
  onBackToAnalyse,
  onStartNewVideo,
}) {
  const visualResults = [...(visualAnalysis?.results || [])].sort(
    (a, b) =>
      (a.timestamp_seconds ?? 0) - (b.timestamp_seconds ?? 0) ||
      (a.frame_index ?? 0) - (b.frame_index ?? 0)
  );
  const hasVisualResults =
    visualAnalysis?.status === "completed" && visualResults.length > 0;
  const hasTranscriptionResults =
    transcription?.status === "completed" &&
    Boolean(
      transcription.transcript_text ||
        (transcription.segments && transcription.segments.length > 0)
    );
  const hasAnyAnalysis = hasVisualResults || hasTranscriptionResults;

  if (!video || !hasAnyAnalysis) {
    return (
      <div className="mt-7 animate-page-enter space-y-6 text-ink">
        <section
          aria-labelledby="evidence-empty-heading"
          className="rounded-3xl border border-border bg-surface p-8 text-center shadow-editorial"
        >
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent-dark">
            Step 04 &middot; Analysis &amp; Evidence
          </p>
          <h2
            id="evidence-empty-heading"
            className="mt-2 font-serif text-2xl font-semibold text-ink"
          >
            Complete Analysis First
          </h2>
          <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-ink-muted">
            No frame observations or spoken transcript are available in this
            session yet. Complete Step 02 analysis to inspect supporting
            evidence.
          </p>
        </section>

        <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-border bg-surface px-6 py-4 text-ink shadow-editorial">
          <button
            type="button"
            onClick={video ? onBackToDiscover : onStartNewVideo}
            className="atelier-btn-secondary group inline-flex items-center gap-2 rounded-full border border-border bg-canvas px-5 py-2.5 text-sm font-semibold text-ink hover:border-accent"
          >
            <ArrowLeft
              className="atelier-icon h-4 w-4 text-accent-dark group-hover:-translate-x-0.5"
              aria-hidden="true"
            />
            <span>Previous Page</span>
          </button>

          {video ? (
            <button
              type="button"
              onClick={onBackToAnalyse}
              className="atelier-btn-primary inline-flex items-center gap-2 rounded-full bg-accent px-6 py-2.5 text-sm font-semibold text-surface hover:bg-accent-hover"
            >
              <span>Go to Analyse</span>
            </button>
          ) : (
            <button
              type="button"
              onClick={onStartNewVideo}
              className="atelier-btn-primary inline-flex items-center gap-2 rounded-full bg-accent px-6 py-2.5 text-sm font-semibold text-surface hover:bg-accent-hover"
            >
              <span>Go to Upload</span>
            </button>
          )}
        </div>
      </div>
    );
  }

  const durationLabel = formatRecipeDuration(
    mediaProcessing?.metadata?.duration_seconds
  );

  return (
    <div className="mt-7 animate-page-enter space-y-8 text-ink">
      {/* Page Heading Card above the Evidence Observations */}
      <section
        aria-labelledby="analysis-evidence-heading"
        className="rounded-3xl border border-border bg-surface p-6 shadow-editorial sm:p-8"
      >
        <div className="flex flex-col gap-5 border-b border-border pb-6 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent-dark">
              Supporting Video Observations
            </p>
            <h2
              id="analysis-evidence-heading"
              className="mt-1.5 font-serif text-3xl font-semibold text-ink sm:text-4xl"
            >
              Analysis &amp; Evidence
            </h2>
            <p className="mt-2 max-w-2xl text-sm leading-relaxed text-ink-muted sm:text-base">
              Inspect the timestamped cooking scenes, detected ingredients,
              cooking actions, equipment, and confidence levels used to compose
              your recipe.
            </p>
          </div>

          <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            <div className="rounded-2xl border border-border bg-canvas px-4 py-3">
              <dt className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-muted">
                <Eye className="h-3.5 w-3.5 text-accent-dark" aria-hidden="true" />
                <span>Frames Observed</span>
              </dt>
              <dd className="mt-1 font-serif text-xl font-semibold tabular-nums text-ink">
                {visualResults.length}
              </dd>
            </div>

            <div className="rounded-2xl border border-border bg-canvas px-4 py-3">
              <dt className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-muted">
                <Clock className="h-3.5 w-3.5 text-accent-dark" aria-hidden="true" />
                <span>Video Length</span>
              </dt>
              <dd className="mt-1 font-serif text-xl font-semibold tabular-nums text-ink">
                {durationLabel}
              </dd>
            </div>

            <div className="col-span-2 rounded-2xl border border-border bg-canvas px-4 py-3 sm:col-span-1">
              <dt className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-muted">
                <MessageSquareText
                  className="h-3.5 w-3.5 text-accent-dark"
                  aria-hidden="true"
                />
                <span>Audio Transcript</span>
              </dt>
              <dd className="mt-1 font-serif text-base font-semibold text-ink">
                {hasTranscriptionResults ? "Included" : "Visual only"}
              </dd>
            </div>
          </dl>
        </div>

        <div className="mt-6 space-y-6">
          {hasTranscriptionResults && (
            <div className="rounded-2xl border border-sky-200 bg-sky-50/70 p-5 sm:p-6">
              <p className="text-xs font-semibold uppercase tracking-[0.16em] text-sky-950">
                Spoken Audio Transcript
              </p>
              <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-espresso sm:text-base">
                {transcription.transcript_text}
              </p>
            </div>
          )}

          {visualResults.length > 0 && (
            <div className="grid grid-cols-1 gap-7 lg:grid-cols-2">
              {visualResults.map((frame, idx) => {
                const observationBullets = splitObservationBullets(
                  frame.observations,
                  frame.food_appearance_changes
                );
                const hasUncertainIngredient = (
                  frame.visible_ingredients || []
                ).some((ing) => ing.uncertainty_label === "uncertain");
                const hasUncertainty =
                  (frame.uncertainty_notes?.length || 0) > 0 ||
                  hasUncertainIngredient;
                const equipmentList = [
                  ...(frame.utensils || []),
                  ...(frame.cooking_equipment || []),
                ];

                return (
                  <article
                    key={`evidence-${frame.frame_index}-${frame.timestamp_seconds}`}
                    style={{
                      animationDelay: `${Math.min(idx, 6) * 55}ms`,
                    }}
                    className={`atelier-card-hover animate-card-stagger flex min-h-[320px] flex-col justify-between rounded-2xl border p-6 shadow-sm sm:p-7 ${
                      hasUncertainty
                        ? "border-amber-300 bg-canvas"
                        : "border-border bg-canvas"
                    }`}
                  >
                    <div className="space-y-5">
                      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-4">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="rounded-full bg-forest px-3.5 py-1 font-mono text-xs font-semibold tabular-nums text-canvas">
                            FRAME {String(frame.frame_index).padStart(2, "0")}{" "}
                            &ndash;{" "}
                            {formatRecipeTimestamp(frame.timestamp_seconds)}
                          </span>
                          <span className="rounded-full border border-border bg-surface px-3 py-1 text-xs font-semibold capitalize text-ink">
                            {frame.cooking_stage}
                          </span>
                        </div>

                        <div className="flex flex-wrap items-center gap-2">
                          {hasUncertainty && (
                            <span className="inline-flex items-center gap-1 rounded-full border border-amber-300 bg-amber-50 px-2.5 py-1 text-xs font-semibold text-amber-900">
                              <AlertTriangle
                                className="h-3.5 w-3.5 text-amber-700"
                                aria-hidden="true"
                              />
                              <span>Contains uncertainty</span>
                            </span>
                          )}
                          {frame.confidence !== null &&
                            frame.confidence !== undefined && (
                              <span className="rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 font-mono text-xs font-semibold tabular-nums text-emerald-900">
                                Confidence:{" "}
                                {(frame.confidence * 100).toFixed(0)}%
                              </span>
                            )}
                        </div>
                      </div>

                      {/* Concise observation bullet points */}
                      {observationBullets.length > 0 && (
                        <div>
                          <h3 className="text-xs font-semibold uppercase tracking-[0.14em] text-ink-muted">
                            Key Observations
                          </h3>
                          <ul className="mt-2 space-y-2 text-sm leading-relaxed text-ink sm:text-[15px]">
                            {observationBullets.map((point, pIdx) => (
                              <li key={pIdx} className="flex items-start gap-2.5">
                                <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-accent" />
                                <span>{point}</span>
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}

                      {/* Separated Detected Ingredients */}
                      <div className="rounded-xl border border-border bg-surface p-3.5">
                        <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-[0.14em] text-ink-muted">
                          <Eye
                            className="h-3.5 w-3.5 text-accent-dark"
                            aria-hidden="true"
                          />
                          <span>Detected Ingredients</span>
                        </h3>
                        {frame.visible_ingredients?.length > 0 ? (
                          <ul className="mt-2.5 flex flex-wrap gap-2">
                            {frame.visible_ingredients.map((ing, iIdx) => {
                              const qty = [
                                ing.estimated_quantity,
                                ing.unit,
                              ]
                                .filter(Boolean)
                                .join(" ");
                              const badgeClass =
                                CERTAINTY_BADGE_META[ing.uncertainty_label] ||
                                CERTAINTY_BADGE_META.uncertain;
                              return (
                                <li
                                  key={`${ing.name}-${iIdx}`}
                                  className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold ${badgeClass}`}
                                >
                                  <span>{ing.name}</span>
                                  {qty && (
                                    <span className="font-normal opacity-90">
                                      ({qty})
                                    </span>
                                  )}
                                  <span className="uppercase tracking-wider opacity-75">
                                    &middot; {ing.uncertainty_label}
                                  </span>
                                </li>
                              );
                            })}
                          </ul>
                        ) : (
                          <p className="mt-1.5 text-xs text-ink-muted">
                            None clearly visible in this frame.
                          </p>
                        )}
                      </div>

                      {/* Separated Cooking Actions */}
                      <div className="rounded-xl border border-border bg-surface p-3.5">
                        <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-[0.14em] text-ink-muted">
                          <Flame
                            className="h-3.5 w-3.5 text-accent-dark"
                            aria-hidden="true"
                          />
                          <span>Cooking Actions</span>
                        </h3>
                        {frame.cooking_actions?.length > 0 ? (
                          <ul className="mt-2 space-y-1.5 text-xs leading-relaxed text-espresso sm:text-sm">
                            {frame.cooking_actions.map((act, aIdx) => (
                              <li key={aIdx} className="flex items-start gap-2">
                                <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-forest" />
                                <span>
                                  <strong className="font-semibold capitalize text-ink">
                                    {act.action}:
                                  </strong>{" "}
                                  {act.description}
                                </span>
                              </li>
                            ))}
                          </ul>
                        ) : (
                          <p className="mt-1.5 text-xs text-ink-muted">
                            No active cooking action detected.
                          </p>
                        )}
                      </div>

                      {/* Separated Utensils & Equipment */}
                      {equipmentList.length > 0 && (
                        <div className="rounded-xl border border-border bg-surface p-3.5">
                          <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-[0.14em] text-ink-muted">
                            <Utensils
                              className="h-3.5 w-3.5 text-accent-dark"
                              aria-hidden="true"
                            />
                            <span>Utensils &amp; Equipment</span>
                          </h3>
                          <ul className="mt-2 flex flex-wrap gap-1.5">
                            {equipmentList.map((tool, tIdx) => (
                              <li
                                key={`${tool}-${tIdx}`}
                                className="rounded-full border border-border bg-canvas px-2.5 py-0.5 text-xs font-medium text-ink"
                              >
                                {tool}
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}
                    </div>

                    {frame.uncertainty_notes?.length > 0 && (
                      <div className="mt-5 flex items-start gap-2.5 rounded-xl border border-amber-300 bg-amber-50/90 px-4 py-3 text-xs leading-relaxed text-amber-950">
                        <AlertTriangle
                          className="mt-0.5 h-4 w-4 shrink-0 text-amber-700"
                          aria-hidden="true"
                        />
                        <div>
                          <strong>Uncertainty notes:</strong>{" "}
                          {frame.uncertainty_notes.join(" · ")}
                        </div>
                      </div>
                    )}
                  </article>
                );
              })}
            </div>
          )}
        </div>
      </section>

      {/* Consistent Bottom Page Navigation Bar */}
      <div className="flex flex-col items-stretch justify-between gap-4 rounded-2xl border border-border bg-surface px-6 py-4 text-ink shadow-editorial sm:flex-row sm:items-center">
        <button
          type="button"
          onClick={onBackToDiscover}
          className="atelier-btn-secondary group inline-flex items-center justify-center gap-2 rounded-full border border-border bg-canvas px-5 py-2.5 text-sm font-semibold text-ink hover:border-accent focus:outline-none focus-visible:ring-2 focus-visible:ring-accent"
        >
          <ArrowLeft
            className="atelier-icon h-4 w-4 text-accent-dark group-hover:-translate-x-0.5"
            aria-hidden="true"
          />
          <span>Previous Page</span>
        </button>

        <button
          type="button"
          onClick={onStartNewVideo}
          className="atelier-btn-primary group inline-flex items-center justify-center gap-2 rounded-full bg-accent px-6 py-2.5 text-sm font-semibold text-surface hover:bg-accent-hover focus:outline-none focus-visible:ring-2 focus-visible:ring-accent"
        >
          <RotateCcw className="atelier-icon h-4 w-4" aria-hidden="true" />
          <span>Analyze Another Video</span>
        </button>
      </div>
    </div>
  );
}
