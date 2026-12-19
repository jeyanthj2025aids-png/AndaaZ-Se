import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Check,
  Clock,
  Copy,
  Eye,
  HelpCircle,
  Loader2,
  MessageSquareText,
  Printer,
  RefreshCw,
  RotateCcw,
  Sparkles,
  Users,
} from "lucide-react";
import {
  fetchRecipeStatus,
  fetchVideoRecommendations,
  startRecipeSynthesis,
  translateRecipe,
} from "../../api/client";
import {
  CERTAINTY_BADGE_META,
  INGREDIENT_SOURCE_META,
  formatIngredientMeasure,
  formatRecipeDuration,
  formatRecipeTimestamp,
  getRecipeLanguageMeta,
} from "../../utils/recipeSummary";
import { RecommendationsSection } from "../recommendations/RecommendationsSection";
import { RecipeLanguageSelector } from "./RecipeLanguageSelector";
import { RecipeSynthesisPipeline } from "./RecipeSynthesisPipeline";

const ACTIVE_SYNTHESIS_STATUSES = new Set(["queued", "synthesizing"]);

export function DiscoverRecipeView({
  video,
  mediaProcessing,
  visualAnalysis,
  transcription,
  selectedLanguage: controlledLanguage,
  onLanguageChange,
  recipeTranslations: controlledTranslations,
  onCacheTranslation,
  onBackToAnalyse,
  onPreviousPage,
  onOpenEvidence,
  onStartNewVideo,
  onOpenReferenceVideo,
}) {
  const [recipeJob, setRecipeJob] = useState({
    video_id: video?.video_id || null,
    recipe_id: null,
    status: "not_started",
    audio_included: false,
    visual_frames_used: 0,
    recipe: null,
    error_code: null,
    error_message: null,
  });
  const [isStarting, setIsStarting] = useState(false);
  const [requestError, setRequestError] = useState("");
  const [localLanguage, setLocalLanguage] = useState("en");
  const [localTranslations, setLocalTranslations] = useState({});
  const [translatingTo, setTranslatingTo] = useState(null);
  const [translationError, setTranslationError] = useState("");
  const [failedLanguage, setFailedLanguage] = useState(null);
  const [checkedIngredients, setCheckedIngredients] = useState({});
  const [copiedRecipe, setCopiedRecipe] = useState(false);
  const [videoRecs, setVideoRecs] = useState(null);
  const [isLoadingRecs, setIsLoadingRecs] = useState(false);
  const [recsError, setRecsError] = useState("");
  const autoTriggeredRef = useRef(false);
  const translateAbortRef = useRef(null);

  const activeLanguage = controlledLanguage ?? localLanguage;
  const translationsByRecipe = controlledTranslations ?? localTranslations;

  const setActiveLanguage = useCallback(
    (code) => {
      if (onLanguageChange) {
        onLanguageChange(code);
      } else {
        setLocalLanguage(code);
      }
    },
    [onLanguageChange]
  );

  const saveCachedTranslation = useCallback(
    (recipeId, langCode, translatedPayload) => {
      if (onCacheTranslation) {
        onCacheTranslation(recipeId, langCode, translatedPayload);
      } else {
        setLocalTranslations((prev) => ({
          ...prev,
          [recipeId]: {
            ...(prev[recipeId] || {}),
            [langCode]: translatedPayload,
          },
        }));
      }
    },
    [onCacheTranslation]
  );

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

  const pollStatus = useCallback(
    async (signal) => {
      if (!video?.video_id) return null;
      try {
        const next = await fetchRecipeStatus(video.video_id, { signal });
        setRecipeJob(next);
        setRequestError("");
        return next;
      } catch (err) {
        if (err.name === "AbortError") {
          return null;
        }
        setRequestError(
          err.message || "Unable to retrieve synthesized recipe status."
        );
        return null;
      }
    },
    [video?.video_id]
  );

  const handleTriggerSynthesis = useCallback(async () => {
    if (!video?.video_id) return;
    setIsStarting(true);
    setRequestError("");
    setTranslationError("");
    setFailedLanguage(null);
    setActiveLanguage("en");
    try {
      const started = await startRecipeSynthesis(video.video_id);
      setRecipeJob(started);
      if (ACTIVE_SYNTHESIS_STATUSES.has(started.status)) {
        await pollStatus();
      }
    } catch (err) {
      setRequestError(err.message || "Unable to synthesize recipe.");
    } finally {
      setIsStarting(false);
    }
  }, [video?.video_id, pollStatus, setActiveLanguage]);

  useEffect(() => {
    autoTriggeredRef.current = false;
    setCheckedIngredients({});
    setCopiedRecipe(false);
    setTranslationError("");
    setFailedLanguage(null);
    return () => {
      translateAbortRef.current?.abort();
    };
  }, [video?.video_id]);

  useEffect(() => {
    if (!video?.video_id || !hasAnyAnalysis) {
      return undefined;
    }

    const controller = new AbortController();
    (async () => {
      const current = await pollStatus(controller.signal);
      if (
        !controller.signal.aborted &&
        current?.status === "not_started" &&
        !autoTriggeredRef.current
      ) {
        autoTriggeredRef.current = true;
        await handleTriggerSynthesis();
      }
    })();

    return () => controller.abort();
  }, [video?.video_id, hasAnyAnalysis, pollStatus, handleTriggerSynthesis]);

  useEffect(() => {
    if (!ACTIVE_SYNTHESIS_STATUSES.has(recipeJob.status)) {
      return undefined;
    }

    const controller = new AbortController();
    let cancelled = false;
    let timer = null;

    const tick = async () => {
      await pollStatus(controller.signal);
      if (!cancelled) {
        timer = setTimeout(tick, 1000);
      }
    };

    timer = setTimeout(tick, 1000);

    return () => {
      cancelled = true;
      clearTimeout(timer);
      controller.abort();
    };
  }, [recipeJob.status, pollStatus]);

  const toggleIngredientChecked = (key) => {
    setCheckedIngredients((prev) => ({
      ...prev,
      [key]: !prev[key],
    }));
  };

  const handleCopyRecipe = async (recipeData) => {
    if (!recipeData || typeof navigator?.clipboard?.writeText !== "function") {
      return;
    }
    const lines = [
      recipeData.dish_title,
      recipeData.short_description,
      "",
      `Prep Time: ${recipeData.prep_time || "Unknown"} | Cook Time: ${
        recipeData.cook_time || "Unknown"
      } | Servings: ${recipeData.servings || "Unknown"}`,
      "",
      "INGREDIENTS:",
      ...(recipeData.ingredients || []).map(
        (ing) =>
          `- ${ing.name}: ${formatIngredientMeasure(ing)} [${ing.certainty}]`
      ),
      "",
      "COOKING INSTRUCTIONS:",
      ...(recipeData.instructions || []).map((step, i) => {
        const ts =
          step.timestamp_seconds !== null && step.timestamp_seconds !== undefined
            ? ` (${formatRecipeTimestamp(step.timestamp_seconds)})`
            : "";
        return `${step.step_number || i + 1}. ${step.title}${ts}: ${
          step.instruction
        }`;
      }),
    ];
    if (recipeData.tips_and_uncertainties?.length > 0) {
      lines.push("", "NOTES & UNCERTAINTIES:");
      recipeData.tips_and_uncertainties.forEach((tip) => lines.push(`- ${tip}`));
    }
    try {
      await navigator.clipboard.writeText(lines.join("\n"));
      setCopiedRecipe(true);
      window.setTimeout(() => setCopiedRecipe(false), 2500);
    } catch {
      // Clipboard write may be blocked in non-HTTPS contexts
    }
  };

  if (!video || !hasAnyAnalysis) {
    return (
      <div className="mt-7 animate-page-enter space-y-6 text-ink">
        <section
          aria-labelledby="discover-empty-heading"
          className="rounded-3xl border border-border bg-surface p-8 text-center text-ink shadow-editorial"
        >
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent-dark">
            Step 03 &middot; Discover
          </p>
          <h2
            id="discover-empty-heading"
            className="mt-2 font-serif text-2xl font-semibold text-ink"
          >
            Complete Analysis First
          </h2>
          <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-ink-muted">
            No completed cooking analysis is available in this session yet. Run
            analysis on your video first to generate your structured recipe.
          </p>
          <div className="mt-6 flex flex-wrap justify-center gap-3">
            {video ? (
              <button
                type="button"
                onClick={onBackToAnalyse}
                className="atelier-btn-primary inline-flex items-center gap-2 rounded-full bg-accent px-6 py-2.5 text-sm font-semibold text-surface hover:bg-accent-hover"
              >
                <ArrowLeft className="h-4 w-4" aria-hidden="true" />
                <span>Return to Analyse</span>
              </button>
            ) : (
              <button
                type="button"
                onClick={onStartNewVideo}
                className="atelier-btn-primary inline-flex items-center gap-2 rounded-full bg-accent px-6 py-2.5 text-sm font-semibold text-surface hover:bg-accent-hover"
              >
                <ArrowLeft className="h-4 w-4" aria-hidden="true" />
                <span>Go to Upload</span>
              </button>
            )}
          </div>
        </section>

        <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-border bg-surface px-6 py-4 text-ink shadow-editorial">
          <button
            type="button"
            onClick={
              onPreviousPage || (video ? onBackToAnalyse : onStartNewVideo)
            }
            className="atelier-btn-secondary group inline-flex items-center gap-2 rounded-full border border-border bg-canvas px-5 py-2.5 text-sm font-semibold text-ink hover:border-accent"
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

  const isSynthesizing =
    ACTIVE_SYNTHESIS_STATUSES.has(recipeJob.status) || isStarting;
  const isFailed = Boolean(requestError) || recipeJob.status === "failed";
  const originalRecipe =
    recipeJob.status === "completed" ? recipeJob.recipe : null;

  const loadVideoRecommendations = useCallback(
    async ({ refresh = false, signal } = {}) => {
      if (!video?.video_id) return;
      setIsLoadingRecs(true);
      setRecsError("");
      try {
        const res = await fetchVideoRecommendations(video.video_id, {
          refresh,
          signal,
        });
        setVideoRecs(res);
      } catch (err) {
        if (err.name === "AbortError") {
          return;
        }
        setRecsError(
          err.message || "Unable to load similar recipe suggestions."
        );
      } finally {
        setIsLoadingRecs(false);
      }
    },
    [video?.video_id]
  );

  useEffect(() => {
    setVideoRecs(null);
    setRecsError("");
  }, [video?.video_id]);

  useEffect(() => {
    if (!video?.video_id || !originalRecipe) {
      return undefined;
    }
    const controller = new AbortController();
    loadVideoRecommendations({ signal: controller.signal });
    return () => controller.abort();
  }, [video?.video_id, originalRecipe, loadVideoRecommendations]);
  const recipeKey = recipeJob.recipe_id || video?.video_id || "default";
  const currentRecipeTranslations = translationsByRecipe[recipeKey] || {};
  const displayedRecipe =
    activeLanguage === "en"
      ? originalRecipe
      : currentRecipeTranslations[activeLanguage] || originalRecipe;
  const recipe = displayedRecipe;
  const durationLabel = formatRecipeDuration(
    mediaProcessing?.metadata?.duration_seconds
  );

  const handleSelectLanguage = useCallback(
    async (targetCode, { forceRefresh = false } = {}) => {
      setTranslationError("");
      setFailedLanguage(null);

      if (targetCode === "en") {
        translateAbortRef.current?.abort();
        setTranslatingTo(null);
        setActiveLanguage("en");
        return;
      }

      if (!forceRefresh && currentRecipeTranslations[targetCode]) {
        setActiveLanguage(targetCode);
        return;
      }

      if (!video?.video_id || !originalRecipe) {
        return;
      }

      translateAbortRef.current?.abort();
      const controller = new AbortController();
      translateAbortRef.current = controller;

      setTranslatingTo(targetCode);
      try {
        const res = await translateRecipe(video.video_id, targetCode, {
          signal: controller.signal,
        });
        saveCachedTranslation(recipeKey, targetCode, res.recipe);
        setActiveLanguage(targetCode);
      } catch (err) {
        if (err.name === "AbortError") {
          return;
        }
        setFailedLanguage(targetCode);
        setTranslationError(
          err.message ||
            `Could not translate recipe to ${
              getRecipeLanguageMeta(targetCode).label
            }.`
        );
      } finally {
        if (translateAbortRef.current === controller) {
          setTranslatingTo(null);
        }
      }
    },
    [
      currentRecipeTranslations,
      originalRecipe,
      recipeKey,
      saveCachedTranslation,
      setActiveLanguage,
      video?.video_id,
    ]
  );

  // Sync automatically if user navigated back to Discover with a previously chosen non-English language not yet cached locally
  useEffect(() => {
    if (
      originalRecipe &&
      activeLanguage !== "en" &&
      !currentRecipeTranslations[activeLanguage] &&
      !translatingTo &&
      !translationError
    ) {
      handleSelectLanguage(activeLanguage);
    }
  }, [
    activeLanguage,
    currentRecipeTranslations,
    handleSelectLanguage,
    originalRecipe,
    translatingTo,
    translationError,
  ]);

  return (
    <div className="mt-7 animate-page-enter space-y-8 text-ink">
      {/* Synthesis Loading or Failure Card */}
      {!recipe && (
        <section
          aria-labelledby="discover-synthesis-status-heading"
          className="relative overflow-hidden rounded-3xl border border-border bg-surface p-6 shadow-editorial sm:p-8"
        >
          {isSynthesizing && (
            <div
              aria-hidden="true"
              className="absolute inset-x-0 top-0 h-1 overflow-hidden bg-accent-soft"
            >
              <div className="h-full w-1/2 animate-shimmer-beam bg-gradient-to-r from-transparent via-accent to-transparent" />
            </div>
          )}

          <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent-dark">
                Step 03 &middot; Recipe Synthesis
              </p>
              <h2
                id="discover-synthesis-status-heading"
                className="mt-1.5 font-serif text-2xl font-semibold text-ink sm:text-3xl"
              >
                {isSynthesizing
                  ? "Composing Your Culinary Recipe"
                  : isFailed
                    ? "Recipe Synthesis Could Not Complete"
                    : "Ready to Synthesize Recipe"}
              </h2>
              <p className="mt-2 text-sm leading-relaxed text-ink-muted sm:text-base">
                Combining verified visual observations
                {hasTranscriptionResults
                  ? " and spoken instructions"
                  : " (visual-only mode)"}{" "}
                into a structured editorial cookbook.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              <button
                type="button"
                onClick={onBackToAnalyse}
                className="atelier-btn-secondary inline-flex items-center gap-1.5 rounded-full border border-border bg-canvas px-4 py-2 text-xs font-semibold text-ink"
              >
                <ArrowLeft className="h-3.5 w-3.5 text-accent-dark" aria-hidden="true" />
                <span>Back to Analyse</span>
              </button>
              {isSynthesizing && (
                <span
                  role="status"
                  aria-live="polite"
                  className="animate-copper-breathe inline-flex items-center gap-2 rounded-full border border-accent/40 bg-accent-soft px-4 py-1.5 text-xs font-semibold text-accent-dark"
                >
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  <span>
                    {recipeJob.status === "queued"
                      ? "Queued · Reviewing observations"
                      : "Auto-updating live"}
                  </span>
                </span>
              )}
            </div>
          </div>

          <RecipeSynthesisPipeline
            status={recipeJob.status}
            isStarting={isStarting}
          />

          {isFailed && (
            <div
              role="alert"
              className="mt-5 flex items-start gap-3 rounded-2xl border border-red-300 bg-red-50 p-4 text-sm text-red-900"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
              <div className="min-w-0 flex-1">
                <p className="font-semibold">Unable to synthesize recipe</p>
                <p className="mt-0.5 text-red-800">
                  {requestError ||
                    recipeJob.error_message ||
                    "An error occurred while synthesizing your recipe."}
                </p>
              </div>
            </div>
          )}

          {!isSynthesizing && (
            <div className="mt-6 flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={handleTriggerSynthesis}
                className="atelier-btn-primary inline-flex items-center gap-2 rounded-full bg-accent px-6 py-2.5 text-sm font-semibold text-surface hover:bg-accent-hover"
              >
                <Sparkles className="atelier-icon h-4 w-4" aria-hidden="true" />
                <span>
                  {isFailed ? "Retry recipe synthesis" : "Generate recipe"}
                </span>
              </button>
              <button
                type="button"
                onClick={() => pollStatus()}
                className="atelier-btn-secondary inline-flex items-center gap-2 rounded-full border border-border bg-canvas px-4 py-2 text-sm font-semibold text-ink"
              >
                <RefreshCw className="atelier-icon h-4 w-4 text-accent-dark" aria-hidden="true" />
                <span>Refresh status</span>
              </button>
            </div>
          )}
        </section>
      )}

      {/* Completed Digital Cookbook Presentation */}
      {recipe && (
        <>
          {/* Verified 5-Stage Synthesis Completion Strip */}
          <RecipeSynthesisPipeline status="completed" compact />

          {/* Multilingual Recipe Selector (English, Tamil, Hindi, Kannada, Marathi, Malayalam) */}
          <RecipeLanguageSelector
            selectedLanguage={activeLanguage}
            translatingTo={translatingTo}
            cachedLanguageCodes={Object.keys(currentRecipeTranslations)}
            translationError={translationError}
            failedLanguage={failedLanguage}
            onSelectLanguage={(code) => handleSelectLanguage(code)}
            onRetryTranslation={(code) =>
              handleSelectLanguage(code, { forceRefresh: true })
            }
          />

          {/* Deep Forest Cookbook Hero matching Screenshot 1 & 2 */}
          <section
            aria-labelledby="discover-recipe-title"
            lang={activeLanguage}
            className="relative isolate overflow-hidden rounded-3xl border border-gold/30 bg-forest p-6 text-canvas shadow-editorial sm:p-9"
          >
            <div
              aria-hidden="true"
              className="pointer-events-none absolute inset-0 -z-20 bg-cover bg-center bg-no-repeat opacity-30"
              style={{ backgroundImage: "url('/images/hero-culinary.jpg')" }}
            />
            <div
              aria-hidden="true"
              className="dark-scrim-hero pointer-events-none absolute inset-0 -z-10"
            />

            <div className="flex flex-col gap-6 lg:flex-row lg:items-start lg:justify-between">
              <div className="max-w-2xl">
                <div className="inline-flex items-center gap-2 rounded-full border border-gold/40 bg-forest-surface px-3.5 py-1 text-xs font-semibold uppercase tracking-[0.18em] text-gold">
                  <Sparkles
                    className="atelier-icon h-3.5 w-3.5 text-accent"
                    aria-hidden="true"
                  />
                  <span>Atelier Cookbook Edition</span>
                </div>
                <h2
                  id="discover-recipe-title"
                  className="mt-4 break-words font-serif text-3xl font-semibold leading-tight tracking-tight text-canvas sm:text-4xl lg:text-[2.75rem]"
                >
                  {recipe.dish_title}
                </h2>
                <p className="mt-3 break-words text-base leading-relaxed text-champagne sm:text-lg">
                  {recipe.short_description}
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2.5">
                <button
                  type="button"
                  onClick={onBackToAnalyse}
                  className="atelier-btn-secondary group inline-flex items-center gap-1.5 rounded-full border border-gold/35 bg-forest-surface px-4 py-2 text-xs font-semibold text-canvas hover:border-gold focus:outline-none focus-visible:ring-2 focus-visible:ring-gold"
                >
                  <ArrowLeft
                    className="atelier-icon h-3.5 w-3.5 text-accent group-hover:-translate-x-0.5"
                    aria-hidden="true"
                  />
                  <span>Back to Analyse</span>
                </button>
                <button
                  type="button"
                  onClick={() => handleCopyRecipe(recipe)}
                  className="atelier-btn-secondary group inline-flex items-center gap-1.5 rounded-full border border-gold/35 bg-forest-surface px-4 py-2 text-xs font-semibold text-canvas hover:border-gold focus:outline-none focus-visible:ring-2 focus-visible:ring-gold"
                >
                  {copiedRecipe ? (
                    <Check
                      className="h-3.5 w-3.5 text-emerald-300"
                      aria-hidden="true"
                    />
                  ) : (
                    <Copy
                      className="atelier-icon h-3.5 w-3.5 text-accent"
                      aria-hidden="true"
                    />
                  )}
                  <span>{copiedRecipe ? "Recipe Copied" : "Copy Recipe"}</span>
                </button>
                <button
                  type="button"
                  onClick={() =>
                    typeof window.print === "function" && window.print()
                  }
                  className="atelier-btn-secondary group inline-flex items-center gap-1.5 rounded-full border border-gold/35 bg-forest-surface px-4 py-2 text-xs font-semibold text-canvas hover:border-gold focus:outline-none focus-visible:ring-2 focus-visible:ring-gold"
                >
                  <Printer
                    className="atelier-icon h-3.5 w-3.5 text-accent"
                    aria-hidden="true"
                  />
                  <span>Print</span>
                </button>
                <button
                  type="button"
                  onClick={handleTriggerSynthesis}
                  disabled={isSynthesizing}
                  className="atelier-btn-secondary group inline-flex items-center gap-1.5 rounded-full border border-gold/35 bg-forest-surface px-4 py-2 text-xs font-semibold text-gold hover:border-gold disabled:opacity-60"
                >
                  <RefreshCw className="atelier-icon h-3.5 w-3.5 text-accent" aria-hidden="true" />
                  <span>Regenerate</span>
                </button>
                <button
                  type="button"
                  onClick={onStartNewVideo}
                  className="atelier-btn-primary group inline-flex items-center gap-1.5 rounded-full bg-accent px-5 py-2 text-xs font-semibold text-surface hover:bg-accent-hover focus:outline-none focus-visible:ring-2 focus-visible:ring-gold"
                >
                  <RotateCcw className="atelier-icon h-3.5 w-3.5" aria-hidden="true" />
                  <span>Analyze Another Video</span>
                </button>
              </div>
            </div>

            {/* Recipe Overview Strip */}
            <dl className="mt-7 grid grid-cols-2 gap-3.5 border-t border-gold/25 pt-6 sm:grid-cols-4">
              <div className="atelier-card-hover rounded-2xl border border-gold/25 bg-forest-surface px-4 py-4">
                <dt className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-[0.14em] text-gold">
                  <Clock className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
                  <span>Prep Time</span>
                </dt>
                <dd className="mt-1.5 font-serif text-lg font-semibold text-canvas">
                  {recipe.prep_time || "Unknown"}
                </dd>
              </div>

              <div className="atelier-card-hover rounded-2xl border border-gold/25 bg-forest-surface px-4 py-4">
                <dt className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-[0.14em] text-gold">
                  <Clock className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
                  <span>Cooking Time</span>
                </dt>
                <dd className="mt-1.5 font-serif text-lg font-semibold text-canvas">
                  {recipe.cook_time || "Unknown"}
                </dd>
              </div>

              <div className="atelier-card-hover rounded-2xl border border-gold/25 bg-forest-surface px-4 py-4">
                <dt className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-[0.14em] text-gold">
                  <Users className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
                  <span>Servings</span>
                </dt>
                <dd className="mt-1.5 font-serif text-lg font-semibold text-canvas">
                  {recipe.servings || "Unknown"}
                </dd>
              </div>

              <div className="atelier-card-hover rounded-2xl border border-gold/25 bg-forest-surface px-4 py-4">
                <dt className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-[0.14em] text-gold">
                  <Eye className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
                  <span>Source Video</span>
                </dt>
                <dd className="mt-1.5 text-sm font-semibold tabular-nums text-canvas">
                  {durationLabel} &middot;{" "}
                  {recipeJob.audio_included ? "Visual + Audio" : "Visual only"}
                </dd>
              </div>
            </dl>
          </section>

          {/* Missing Audio Notice & Provenance Legend */}
          <div className="space-y-3">
            {recipe.missing_audio_used && (
              <div
                role="status"
                className="flex items-start gap-3 rounded-2xl border border-amber-300 bg-surface px-5 py-3.5 text-sm text-ink shadow-editorial"
              >
                <AlertTriangle
                  className="mt-0.5 h-4.5 w-4.5 shrink-0 text-amber-700"
                  aria-hidden="true"
                />
                <span className="text-ink-muted">
                  Generated from visual cooking frames without spoken audio.
                  Exact quantities, timings, and hidden spices may be marked
                  uncertain.
                </span>
              </div>
            )}

            <div
              aria-label="Information source legend"
              className="flex flex-wrap items-center gap-2.5 rounded-2xl border border-border bg-surface px-5 py-3.5 text-xs text-ink-muted shadow-editorial sm:text-sm"
            >
              <span className="font-semibold text-ink">
                Provenance &amp; certainty:
              </span>
              <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-0.5 text-xs font-semibold text-emerald-900">
                <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                Visually Observed
              </span>
              <span className="inline-flex items-center gap-1.5 rounded-full border border-sky-200 bg-sky-50 px-3 py-0.5 text-xs font-semibold text-sky-900">
                <MessageSquareText className="h-3.5 w-3.5" aria-hidden="true" />
                Spoken
              </span>
              <span className="inline-flex items-center gap-1.5 rounded-full border border-border bg-canvas px-3 py-0.5 text-xs font-semibold text-ink-muted">
                <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                Inferred
              </span>
              <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-300 bg-amber-50 px-3 py-0.5 text-xs font-semibold text-amber-900">
                <HelpCircle className="h-3.5 w-3.5" aria-hidden="true" />
                Uncertain / Approximate
              </span>
            </div>
          </div>

          {/* Spacious Ingredients Section */}
          <section
            aria-labelledby="discover-ingredients-heading"
            lang={activeLanguage}
            className="rounded-3xl border border-border bg-surface p-6 shadow-editorial sm:p-8"
          >
            <div className="flex flex-wrap items-end justify-between gap-3 border-b border-border pb-4">
              <div>
                <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent-dark">
                  Mise en Place
                </p>
                <h3
                  id="discover-ingredients-heading"
                  className="mt-1 font-serif text-2xl font-semibold text-ink sm:text-3xl"
                >
                  Ingredients &amp; Certainty
                </h3>
              </div>
              <span className="rounded-full border border-border bg-canvas px-3.5 py-1 text-xs font-semibold tabular-nums text-ink">
                {recipe.ingredients.length} ingredient
                {recipe.ingredients.length === 1 ? "" : "s"}
              </span>
            </div>

            {recipe.ingredients.length === 0 ? (
              <p className="mt-5 rounded-2xl border border-border bg-canvas px-5 py-4 text-sm text-ink-muted">
                No clear ingredients could be confirmed from the analyzed scenes.
              </p>
            ) : (
              <ul className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {recipe.ingredients.map((ing, idx) => {
                  const ingKey = `${ing.name}-${idx}`;
                  const isGathered = Boolean(checkedIngredients[ingKey]);
                  const sourceMeta =
                    INGREDIENT_SOURCE_META[ing.source] ||
                    INGREDIENT_SOURCE_META.visually_observed;
                  const certaintyStyle =
                    CERTAINTY_BADGE_META[ing.certainty] ||
                    CERTAINTY_BADGE_META.uncertain;

                  return (
                    <li
                      key={ingKey}
                      style={{
                        animationDelay: `${Math.min(idx, 8) * 45}ms`,
                      }}
                      className={`atelier-card-hover animate-card-stagger flex flex-col justify-between rounded-2xl border p-5 transition-colors duration-200 ${
                        isGathered
                          ? "border-emerald-300 bg-emerald-50/55"
                          : "border-border bg-canvas"
                      }`}
                    >
                      <div>
                        <div className="flex items-start justify-between gap-2">
                          <div className="flex min-w-0 items-start gap-2.5">
                            <button
                              type="button"
                              role="checkbox"
                              aria-checked={isGathered}
                              aria-label={`Mark ${ing.name} as gathered`}
                              onClick={() => toggleIngredientChecked(ingKey)}
                              className={`mt-1 inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-md border transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                                isGathered
                                  ? "border-emerald-600 bg-emerald-600 text-white"
                                  : "border-border bg-surface text-transparent hover:border-accent"
                              }`}
                            >
                              <Check className="h-3.5 w-3.5" strokeWidth={2.8} aria-hidden="true" />
                            </button>
                            <h4
                              className={`font-serif text-lg font-semibold ${
                                isGathered
                                  ? "text-ink-muted line-through"
                                  : "text-ink"
                              }`}
                            >
                              {ing.name}
                            </h4>
                          </div>
                          <span
                            className={`shrink-0 rounded-full border px-2.5 py-0.5 text-xs font-semibold capitalize ${certaintyStyle}`}
                          >
                            {ing.certainty}
                          </span>
                        </div>

                        {ing.preparation_note && (
                          <p className="mt-0.5 font-serif text-sm italic text-ink-muted">
                            {ing.preparation_note}
                          </p>
                        )}

                        <div className="mt-3 flex items-center justify-between gap-2 rounded-xl border border-border/80 bg-surface px-3 py-2">
                          <span className="text-[11px] font-semibold uppercase tracking-[0.12em] text-ink-muted">
                            Quantity
                          </span>
                          <span
                            className={`text-sm font-semibold tabular-nums ${
                              ing.certainty === "uncertain" ||
                              (!ing.quantity && !ing.unit)
                                ? "inline-flex items-center gap-1 text-amber-800"
                                : "text-espresso"
                            }`}
                          >
                            {(ing.certainty === "uncertain" ||
                              (!ing.quantity && !ing.unit)) && (
                              <HelpCircle
                                className="h-3.5 w-3.5 shrink-0 text-amber-700"
                                aria-hidden="true"
                              />
                            )}
                            <span>{formatIngredientMeasure(ing)}</span>
                          </span>
                        </div>

                        {ing.notes && (
                          <p className="mt-2.5 text-xs leading-relaxed text-ink-muted">
                            {ing.notes}
                          </p>
                        )}
                      </div>

                      <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-border/75 pt-3">
                        <span
                          className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${sourceMeta.badge}`}
                        >
                          {sourceMeta.label}
                        </span>

                        {ing.evidence_timestamps?.length > 0 && (
                          <span className="font-mono text-xs font-semibold tabular-nums text-accent-dark">
                            {ing.evidence_timestamps
                              .map((ts) => formatRecipeTimestamp(ts))
                              .join(", ")}
                          </span>
                        )}
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>

          {/* Spacious Numbered Cooking Instructions */}
          <section
            aria-labelledby="discover-instructions-heading"
            lang={activeLanguage}
            className="rounded-3xl border border-border bg-surface p-6 shadow-editorial sm:p-8"
          >
            <div className="flex flex-wrap items-end justify-between gap-3 border-b border-border pb-4">
              <div>
                <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent-dark">
                  Culinary Method
                </p>
                <h3
                  id="discover-instructions-heading"
                  className="mt-1 font-serif text-2xl font-semibold text-ink sm:text-3xl"
                >
                  Ordered Cooking Instructions
                </h3>
              </div>
              <span className="rounded-full border border-border bg-canvas px-3.5 py-1 text-xs font-semibold tabular-nums text-ink">
                {recipe.instructions.length} step
                {recipe.instructions.length === 1 ? "" : "s"}
              </span>
            </div>

            {recipe.instructions.length === 0 ? (
              <p className="mt-5 rounded-2xl border border-border bg-canvas p-5 text-sm text-ink-muted">
                No cooking instructions could be confirmed from the analyzed
                scenes.
              </p>
            ) : (
              <ol className="mt-6 space-y-5">
                {recipe.instructions.map((step, index) => {
                  const certaintyStyle =
                    CERTAINTY_BADGE_META[step.certainty] ||
                    CERTAINTY_BADGE_META.approximate;

                  return (
                    <li
                      key={`${step.step_number}-${index}`}
                      style={{
                        animationDelay: `${Math.min(index, 8) * 55}ms`,
                      }}
                      className="atelier-card-hover animate-card-stagger flex flex-col gap-4 rounded-2xl border border-border bg-canvas p-5 sm:flex-row sm:items-start sm:gap-6 sm:p-6"
                    >
                      <div className="flex shrink-0 items-center gap-3 sm:flex-col sm:items-center sm:pt-0.5">
                        <span className="inline-flex h-12 w-12 items-center justify-center rounded-2xl bg-forest font-serif text-2xl font-semibold tabular-nums text-canvas shadow-sm">
                          {String(step.step_number || index + 1).padStart(
                            2,
                            "0"
                          )}
                        </span>
                        {step.timestamp_seconds !== null &&
                          step.timestamp_seconds !== undefined && (
                            <span className="inline-flex items-center gap-1 rounded-full bg-accent-soft px-2.5 py-1 font-mono text-xs font-semibold tabular-nums text-accent-dark">
                              <Clock className="h-3 w-3" aria-hidden="true" />
                              {formatRecipeTimestamp(step.timestamp_seconds)}
                            </span>
                          )}
                      </div>

                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <h4 className="font-serif text-xl font-semibold text-ink">
                            {step.title}
                          </h4>

                          <div className="flex flex-wrap items-center gap-1.5">
                            {step.duration_note && (
                              <span className="rounded-full border border-border bg-surface px-2.5 py-0.5 text-xs font-medium text-ink-muted">
                                {step.duration_note}
                              </span>
                            )}
                            {(step.sources || []).map((src) => {
                              const meta =
                                INGREDIENT_SOURCE_META[src] ||
                                INGREDIENT_SOURCE_META.visually_observed;
                              return (
                                <span
                                  key={src}
                                  className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${meta.badge}`}
                                >
                                  {meta.label}
                                </span>
                              );
                            })}
                            <span
                              className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold capitalize ${certaintyStyle}`}
                            >
                              {step.certainty}
                            </span>
                          </div>
                        </div>

                        <p className="mt-2.5 text-[15px] leading-relaxed text-espresso sm:text-base">
                          {step.instruction}
                        </p>

                        {(step.uncertainty_note ||
                          step.certainty === "uncertain") && (
                          <div className="mt-3.5 flex items-start gap-2.5 rounded-xl border border-amber-300 bg-amber-50/90 px-4 py-2.5 text-xs leading-relaxed text-amber-950 sm:text-sm">
                            <AlertTriangle
                              className="mt-0.5 h-4 w-4 shrink-0 text-amber-700"
                              aria-hidden="true"
                            />
                            <span>
                              {step.uncertainty_note ||
                                "Exact timing or technique for this step was inferred with uncertainty."}
                            </span>
                          </div>
                        )}
                      </div>
                    </li>
                  );
                })}
              </ol>
            )}
          </section>

          {/* Important Tips & Uncertainties */}
          {(recipe.tips_and_uncertainties?.length > 0 ||
            recipe.confidence_summary) && (
            <section
              aria-labelledby="discover-tips-heading"
              lang={activeLanguage}
              className="rounded-3xl border border-border bg-surface p-6 shadow-editorial sm:p-8"
            >
              <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent-dark">
                Kitchen Notes &amp; Reliability
              </p>
              <h3
                id="discover-tips-heading"
                className="mt-1 font-serif text-2xl font-semibold text-ink"
              >
                Important Tips &amp; Uncertainties
              </h3>

              {recipe.confidence_summary && (
                <p className="mt-2.5 text-sm leading-relaxed text-ink-muted sm:text-base">
                  {recipe.confidence_summary}
                </p>
              )}

              {recipe.tips_and_uncertainties?.length > 0 && (
                <ul className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-2">
                  {recipe.tips_and_uncertainties.map((tip, idx) => (
                    <li
                      key={idx}
                      className="flex items-start gap-3 rounded-2xl border border-amber-200 bg-amber-50/80 px-4 py-3.5 text-sm leading-relaxed text-amber-950"
                    >
                      <AlertTriangle
                        className="mt-0.5 h-4 w-4 shrink-0 text-amber-700"
                        aria-hidden="true"
                      />
                      <span>{tip}</span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          )}

          {/* Video-Anchored Similar Recipes & Related Dishes */}
          <RecommendationsSection
            eyebrow="Similar & Related Inspiration"
            heading="Similar Recipes & Related Dishes"
            description="New dishes related to this recipe, ingredients observed in your video, and your overall cooking history."
            data={videoRecs}
            isLoading={isLoadingRecs}
            errorMessage={recsError}
            onRetry={() => loadVideoRecommendations()}
            onRefresh={() => loadVideoRecommendations({ refresh: true })}
            onOpenSourceVideo={onOpenReferenceVideo}
            categoryOptions={[
              "similar_recipe",
              "related_history",
              "ingredient_based",
              "recommended_for_you",
            ]}
          />
        </>
      )}

      {/* Bottom Page Navigation Bar: Previous Page + Separate Analysis & Evidence Page */}
      <div className="flex flex-col items-stretch justify-between gap-4 rounded-2xl border border-border bg-surface px-6 py-4 text-ink shadow-editorial sm:flex-row sm:items-center">
        <button
          type="button"
          onClick={onPreviousPage || onBackToAnalyse}
          className="atelier-btn-secondary group inline-flex items-center justify-center gap-2 rounded-full border border-border bg-canvas px-5 py-2.5 text-sm font-semibold text-ink hover:border-accent focus:outline-none focus-visible:ring-2 focus-visible:ring-accent"
        >
          <ArrowLeft
            className="atelier-icon h-4 w-4 text-accent-dark group-hover:-translate-x-0.5"
            aria-hidden="true"
          />
          <span>Previous Page</span>
        </button>

        <div className="flex flex-wrap items-center justify-end gap-3">
          {hasAnyAnalysis && (
            <button
              type="button"
              onClick={onOpenEvidence}
              className="atelier-btn-primary group inline-flex items-center justify-center gap-2 rounded-full bg-forest px-6 py-2.5 text-sm font-semibold text-canvas hover:bg-forest-surface focus:outline-none focus-visible:ring-2 focus-visible:ring-gold"
            >
              <span>Analysis &amp; Evidence</span>
              <ArrowRight
                className="atelier-icon h-4 w-4 text-accent group-hover:translate-x-1"
                aria-hidden="true"
              />
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
