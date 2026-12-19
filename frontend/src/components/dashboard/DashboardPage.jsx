import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  BookOpen,
  ChefHat,
  Clock,
  Eye,
  Film,
  Globe,
  Loader2,
  Plus,
  RefreshCw,
  Search,
  Sparkles,
} from "lucide-react";
import {
  clearPreferences,
  fetchDashboard,
  fetchDashboardRecommendations,
  fetchMediaProcessingStatus,
  fetchPreferences,
  fetchTranscriptionStatus,
  fetchVideoMetadata,
  fetchVisualAnalysisStatus,
  resolveApiUrl,
  savePreferences,
} from "../../api/client";
import { DietaryPreferencesPanel } from "../recommendations/DietaryPreferencesPanel";
import { RecommendationsSection } from "../recommendations/RecommendationsSection";
import {
  formatRecipeDuration,
  getRecipeLanguageMeta,
} from "../../utils/recipeSummary";

const PAGE_LIMIT = 8;

const STATUS_BADGE_META = {
  "Recipe Generated":
    "border-emerald-300 bg-emerald-50 text-emerald-900",
  Analysing: "border-accent/40 bg-accent-soft text-accent-dark",
  Processing: "border-amber-300 bg-amber-50 text-amber-900",
  Uploaded: "border-border bg-canvas text-ink-muted",
  Failed: "border-red-300 bg-red-50 text-red-900",
};

const FILTER_OPTIONS = [
  { id: "all", label: "All Activity" },
  { id: "recipe_generated", label: "Recipe Generated" },
  { id: "in_progress", label: "In Progress" },
  { id: "failed", label: "Failed" },
  { id: "uploaded", label: "Uploaded" },
];

function formatUploadDate(isoValue) {
  if (!isoValue) return "—";
  const parsed = new Date(isoValue);
  if (Number.isNaN(parsed.getTime())) return "—";
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(parsed);
}

function ActivityThumbnail({ item }) {
  const [imgFailed, setImgFailed] = useState(false);

  if (item.thumbnail_url && !imgFailed) {
    return (
      <div className="relative h-40 w-full shrink-0 overflow-hidden rounded-2xl border border-border bg-forest sm:h-32 sm:w-44">
        <img
          src={resolveApiUrl(item.thumbnail_url)}
          alt={`Frame preview from ${item.recipe_title || item.original_filename}`}
          onError={() => setImgFailed(true)}
          className="atelier-img-zoom h-full w-full object-cover"
        />
      </div>
    );
  }

  return (
    <div
      aria-hidden="true"
      className="flex h-40 w-full shrink-0 flex-col items-center justify-center gap-2 rounded-2xl border border-gold/25 bg-forest text-champagne sm:h-32 sm:w-44"
    >
      <div className="flex h-11 w-11 items-center justify-center rounded-xl border border-gold/30 bg-forest-surface text-accent">
        {item.recipe_status === "completed" ? (
          <ChefHat className="h-5 w-5" />
        ) : (
          <Film className="h-5 w-5" />
        )}
      </div>
      <span className="text-[11px] font-medium uppercase tracking-[0.14em] text-gold">
        {item.recipe_status === "completed" ? "Saved Recipe" : "Video Clip"}
      </span>
    </div>
  );
}

export function DashboardPage({
  isActive = true,
  activeSessionVideoId = null,
  activeSessionLanguage = "en",
  persistedState = null,
  onPersistedStateChange,
  onStartNewAnalysis,
  onOpenHistoricalSession,
  onPreviousPage,
}) {
  const [dashboard, setDashboard] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState("");
  const [searchInput, setSearchInput] = useState(
    () => persistedState?.searchInput ?? ""
  );
  const [appliedSearch, setAppliedSearch] = useState(
    () => persistedState?.appliedSearch ?? ""
  );
  const [statusFilter, setStatusFilter] = useState(
    () => persistedState?.statusFilter ?? "all"
  );
  const [offset, setOffset] = useState(() => persistedState?.offset ?? 0);
  const [openingVideoKey, setOpeningVideoKey] = useState(null);
  const [openError, setOpenError] = useState("");
  const [preferences, setPreferences] = useState({
    dietary_tags: [],
    excluded_ingredients: [],
    preferred_cuisines: [],
  });
  const [isSavingPreferences, setIsSavingPreferences] = useState(false);
  const [preferencesError, setPreferencesError] = useState("");
  const [recommendationsData, setRecommendationsData] = useState(null);
  const [isLoadingRecommendations, setIsLoadingRecommendations] = useState(false);
  const [recommendationsError, setRecommendationsError] = useState("");
  const hasRestoredScrollRef = useRef(false);

  useEffect(() => {
    onPersistedStateChange?.((prev) => ({
      ...(prev || {}),
      searchInput,
      appliedSearch,
      statusFilter,
      offset,
    }));
  }, [searchInput, appliedSearch, statusFilter, offset, onPersistedStateChange]);

  useEffect(() => {
    if (
      !isActive ||
      isLoading ||
      !dashboard ||
      hasRestoredScrollRef.current
    ) {
      return;
    }
    hasRestoredScrollRef.current = true;
    const savedY = persistedState?.scrollY ?? 0;
    if (savedY > 0 && typeof window.scrollTo === "function") {
      window.scrollTo({ top: savedY, behavior: "auto" });
    }
  }, [isActive, isLoading, dashboard, persistedState?.scrollY]);

  const loadDashboard = useCallback(
    async (signal) => {
      setIsLoading(true);
      setErrorMessage("");
      try {
        const data = await fetchDashboard({
          limit: PAGE_LIMIT,
          offset,
          search: appliedSearch,
          status: statusFilter,
          signal,
        });
        setDashboard(data);
      } catch (err) {
        if (err.name === "AbortError") {
          return;
        }
        setErrorMessage(
          err.message || "Unable to load dashboard activity history."
        );
      } finally {
        setIsLoading(false);
      }
    },
    [offset, appliedSearch, statusFilter]
  );

  useEffect(() => {
    if (!isActive) {
      return undefined;
    }
    const controller = new AbortController();
    loadDashboard(controller.signal);
    return () => controller.abort();
  }, [isActive, loadDashboard]);

  const loadPreferences = useCallback(async (signal) => {
    try {
      const data = await fetchPreferences({ signal });
      if (data && Array.isArray(data.dietary_tags)) {
        setPreferences(data);
      }
    } catch {
      // Optional preferences failure stays non-blocking for Dashboard
    }
  }, []);

  const loadRecommendations = useCallback(
    async ({ refresh = false, signal } = {}) => {
      setIsLoadingRecommendations(true);
      setRecommendationsError("");
      try {
        const data = await fetchDashboardRecommendations({ refresh, signal });
        setRecommendationsData(data);
      } catch (err) {
        if (err.name === "AbortError") {
          return;
        }
        setRecommendationsError(
          err.message || "Unable to load AI recommendations right now."
        );
      } finally {
        setIsLoadingRecommendations(false);
      }
    },
    []
  );

  useEffect(() => {
    if (!isActive) {
      return undefined;
    }
    const controller = new AbortController();
    loadPreferences(controller.signal);
    loadRecommendations({ signal: controller.signal });
    return () => controller.abort();
  }, [isActive, loadPreferences, loadRecommendations]);

  // Refresh recommendations when an active search completes so search signals apply cleanly
  const prevSearchRef = useRef(appliedSearch);
  useEffect(() => {
    if (!isActive || isLoading) {
      return;
    }
    if (prevSearchRef.current !== appliedSearch) {
      prevSearchRef.current = appliedSearch;
      if (appliedSearch) {
        loadRecommendations();
      }
    }
  }, [isActive, isLoading, appliedSearch, loadRecommendations]);

  const handleSavePreferences = async (nextPrefs) => {
    setIsSavingPreferences(true);
    setPreferencesError("");
    try {
      const saved = await savePreferences(nextPrefs);
      setPreferences(saved);
      await loadRecommendations();
      return true;
    } catch (err) {
      setPreferencesError(err.message || "Unable to save dietary preferences.");
      return false;
    } finally {
      setIsSavingPreferences(false);
    }
  };

  const handleClearPreferences = async () => {
    setIsSavingPreferences(true);
    setPreferencesError("");
    try {
      const cleared = await clearPreferences();
      setPreferences(cleared);
      await loadRecommendations();
    } catch (err) {
      setPreferencesError(err.message || "Unable to clear preferences.");
    } finally {
      setIsSavingPreferences(false);
    }
  };

  const handleSearchSubmit = (event) => {
    event.preventDefault();
    setOffset(0);
    setAppliedSearch(searchInput.trim());
  };

  const handleFilterChange = (nextFilter) => {
    setOffset(0);
    setStatusFilter(nextFilter);
  };

  const handleClearFilters = () => {
    setSearchInput("");
    setAppliedSearch("");
    setStatusFilter("all");
    setOffset(0);
  };

  const handleOpenActivity = async (item, targetStep) => {
    setOpeningVideoKey(`${item.video_id}:${targetStep}`);
    setOpenError("");
    const currentScrollY =
      typeof window.scrollY === "number" ? window.scrollY : 0;
    onPersistedStateChange?.((prev) => ({
      ...(prev || {}),
      searchInput,
      appliedSearch,
      statusFilter,
      offset,
      scrollY: currentScrollY,
    }));
    try {
      const [video, mediaProcessing, visualAnalysis, transcription] =
        await Promise.all([
          fetchVideoMetadata(item.video_id),
          fetchMediaProcessingStatus(item.video_id).catch(() => null),
          fetchVisualAnalysisStatus(item.video_id).catch(() => null),
          fetchTranscriptionStatus(item.video_id).catch(() => null),
        ]);

      const selectedMode =
        transcription?.status === "completed" ? "complete" : "visual";

      onOpenHistoricalSession?.(
        {
          key: `${item.video_id}-${Date.now()}`,
          video,
          mediaProcessing,
          visualAnalysis,
          transcription,
          selectedMode,
          preferredLanguage:
            item.video_id === activeSessionVideoId
              ? activeSessionLanguage
              : "en",
        },
        targetStep
      );
    } catch (err) {
      setOpenError(
        err.message ||
          "Unable to reopen that cooking video record. Please retry."
      );
    } finally {
      setOpeningVideoKey(null);
    }
  };

  const summary = dashboard?.summary;
  const items = dashboard?.items || [];
  const pagination = dashboard?.pagination || {
    total: 0,
    limit: PAGE_LIMIT,
    offset: 0,
    has_more: false,
  };
  const latestRecipeItem = items.find(
    (entry) => entry.recipe_status === "completed" && entry.recipe_title
  );

  return (
    <div className="relative isolate min-h-[calc(100vh-4.5rem)] bg-canvas text-ink">
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 -z-20 bg-cover bg-center bg-no-repeat opacity-[0.24]"
        style={{ backgroundImage: "url('/images/feature-prep.jpg')" }}
      />
      <div
        aria-hidden="true"
        className="ivory-scrim-studio pointer-events-none fixed inset-0 -z-10"
      />

      <main className="mx-auto max-w-6xl space-y-7 px-4 py-8 sm:px-6 sm:py-10">
        {/* Welcome Hero Banner */}
        <section
          aria-labelledby="dashboard-welcome-heading"
          className="relative isolate overflow-hidden rounded-3xl border border-gold/30 bg-forest p-6 text-canvas shadow-editorial sm:p-9"
        >
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 -z-20 bg-cover bg-center bg-no-repeat opacity-25"
            style={{ backgroundImage: "url('/images/hero-culinary.jpg')" }}
          />
          <div
            aria-hidden="true"
            className="dark-scrim-hero pointer-events-none absolute inset-0 -z-10"
          />

          <div className="flex flex-col gap-6 lg:flex-row lg:items-end lg:justify-between">
            <div className="max-w-2xl">
              <p className="inline-flex items-center gap-2 rounded-full border border-gold/40 bg-forest-surface px-3.5 py-1 text-xs font-semibold uppercase tracking-[0.18em] text-gold">
                <Sparkles
                  className="h-3.5 w-3.5 text-accent"
                  aria-hidden="true"
                />
                <span>Atelier Workspace &middot; Activity History</span>
              </p>
              <h1
                id="dashboard-welcome-heading"
                className="mt-4 font-serif text-3xl font-semibold tracking-tight text-canvas sm:text-4xl"
              >
                Welcome back to your culinary studio.
              </h1>
              <p className="mt-2.5 text-base leading-relaxed text-champagne">
                Revisit past cooking videos, reopen saved structured recipes
                without re-analyzing footage, or start a new recipe discovery
                session.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={() => loadDashboard()}
                disabled={isLoading}
                className="atelier-btn-secondary inline-flex items-center gap-2 rounded-full border border-gold/35 bg-forest-surface px-4 py-2.5 text-xs font-semibold text-canvas hover:border-gold disabled:opacity-60"
              >
                <RefreshCw
                  className={`h-3.5 w-3.5 text-accent ${
                    isLoading ? "animate-spin" : ""
                  }`}
                  aria-hidden="true"
                />
                <span>Refresh</span>
              </button>

              <button
                type="button"
                onClick={onStartNewAnalysis}
                className="atelier-btn-primary group inline-flex items-center gap-2 rounded-full bg-accent px-6 py-3 text-sm font-semibold text-surface hover:bg-accent-hover focus:outline-none focus-visible:ring-2 focus-visible:ring-gold"
              >
                <Plus className="h-4 w-4" aria-hidden="true" />
                <span>Start New Analysis</span>
              </button>
            </div>
          </div>
        </section>

        {/* Real Summary Metrics Grid */}
        <section aria-label="Workspace statistics">
          <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="atelier-card-hover rounded-2xl border border-border bg-surface p-5 shadow-editorial">
              <dt className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-[0.14em] text-ink-muted">
                <Film className="h-4 w-4 text-accent-dark" aria-hidden="true" />
                <span>Videos Analyzed</span>
              </dt>
              <dd className="mt-2 font-serif text-3xl font-semibold tabular-nums text-ink">
                {summary ? summary.total_videos_analyzed : "—"}
              </dd>
              <p className="mt-1 text-xs text-ink-muted">
                {summary
                  ? `${summary.total_videos_uploaded} total uploaded`
                  : "Loading studio count"}
              </p>
            </div>

            <div className="atelier-card-hover rounded-2xl border border-border bg-surface p-5 shadow-editorial">
              <dt className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-[0.14em] text-ink-muted">
                <BookOpen
                  className="h-4 w-4 text-accent-dark"
                  aria-hidden="true"
                />
                <span>Recipes Generated</span>
              </dt>
              <dd className="mt-2 font-serif text-3xl font-semibold tabular-nums text-ink">
                {summary ? summary.total_recipes_generated : "—"}
              </dd>
              <p className="mt-1 text-xs text-ink-muted">
                {summary
                  ? `${summary.total_translations_cached} cached translation${
                      summary.total_translations_cached === 1 ? "" : "s"
                    }`
                  : "Saved structured recipes"}
              </p>
            </div>

            <div className="atelier-card-hover rounded-2xl border border-border bg-surface p-5 shadow-editorial">
              <dt className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-[0.14em] text-ink-muted">
                <ChefHat
                  className="h-4 w-4 text-accent-dark"
                  aria-hidden="true"
                />
                <span>Latest Generated Dish</span>
              </dt>
              <dd className="mt-2 truncate font-serif text-xl font-semibold text-ink">
                {latestRecipeItem?.recipe_title || "No recipe yet"}
              </dd>
              <p className="mt-1.5 text-xs text-ink-muted">
                {latestRecipeItem
                  ? formatUploadDate(latestRecipeItem.uploaded_at)
                  : "Complete Step 03 to save a recipe"}
              </p>
            </div>

            <div className="atelier-card-hover rounded-2xl border border-border bg-surface p-5 shadow-editorial">
              <dt className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-[0.14em] text-ink-muted">
                <Clock
                  className="h-4 w-4 text-accent-dark"
                  aria-hidden="true"
                />
                <span>Pending or Failed</span>
              </dt>
              <dd className="mt-2 font-serif text-3xl font-semibold tabular-nums text-ink">
                {summary ? summary.incomplete_or_failed_count : "—"}
              </dd>
              <p className="mt-1 text-xs text-ink-muted">
                Videos awaiting recipe completion
              </p>
            </div>
          </dl>
        </section>

        {/* Activity History Card */}
        <section
          aria-labelledby="activity-history-heading"
          className="rounded-3xl border border-border bg-surface p-6 shadow-editorial sm:p-8"
        >
          <div className="flex flex-col gap-4 border-b border-border pb-6 lg:flex-row lg:items-end lg:justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent-dark">
                Cooking Archive
              </p>
              <h2
                id="activity-history-heading"
                className="mt-1 font-serif text-2xl font-semibold text-ink sm:text-3xl"
              >
                Activity History
              </h2>
              <p className="mt-1 text-sm text-ink-muted">
                Inspect uploaded cooking videos, reopen saved recipes, or check
                scene evidence.
              </p>
            </div>

            <form
              onSubmit={handleSearchSubmit}
              className="flex w-full flex-col gap-2 sm:w-auto sm:flex-row sm:items-center"
            >
              <div className="relative">
                <Search
                  className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-muted"
                  aria-hidden="true"
                />
                <input
                  type="search"
                  value={searchInput}
                  onChange={(e) => setSearchInput(e.target.value)}
                  placeholder="Search recipe or filename..."
                  aria-label="Search cooking history"
                  className="w-full rounded-full border border-border bg-canvas py-2 pl-10 pr-4 text-sm text-ink placeholder:text-ink-muted focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/30 sm:w-64"
                />
              </div>
              <button
                type="submit"
                className="atelier-btn-secondary rounded-full border border-border bg-canvas px-4 py-2 text-xs font-semibold text-ink hover:border-accent"
              >
                Search
              </button>
            </form>
          </div>

          {/* Status Filter Pills */}
          <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
            <div
              role="group"
              aria-label="Filter history by status"
              className="flex flex-wrap items-center gap-2"
            >
              {FILTER_OPTIONS.map((opt) => {
                const isSelected = statusFilter === opt.id;
                return (
                  <button
                    key={opt.id}
                    type="button"
                    aria-pressed={isSelected}
                    onClick={() => handleFilterChange(opt.id)}
                    className={`rounded-full border px-3.5 py-1.5 text-xs font-semibold transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                      isSelected
                        ? "border-accent bg-forest text-canvas"
                        : "border-border bg-canvas text-ink hover:border-accent"
                    }`}
                  >
                    {opt.label}
                  </button>
                );
              })}
            </div>

            <span className="text-xs font-semibold tabular-nums text-ink-muted">
              {pagination.total} matching{" "}
              {pagination.total === 1 ? "video" : "videos"}
            </span>
          </div>

          {openError && (
            <div
              role="alert"
              className="mt-5 flex items-start gap-3 rounded-2xl border border-red-300 bg-red-50 p-4 text-sm text-red-900"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
              <span>{openError}</span>
            </div>
          )}

          {errorMessage && (
            <div
              role="alert"
              className="mt-6 flex flex-col gap-3 rounded-2xl border border-red-300 bg-red-50 p-5 text-sm text-red-900 sm:flex-row sm:items-center sm:justify-between"
            >
              <div className="flex items-start gap-3">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
                <div>
                  <p className="font-semibold">
                    Could not retrieve activity history
                  </p>
                  <p className="mt-0.5 text-red-800">{errorMessage}</p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => loadDashboard()}
                className="atelier-btn-primary inline-flex shrink-0 items-center gap-1.5 rounded-full bg-accent px-5 py-2 text-xs font-semibold text-surface hover:bg-accent-hover"
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Retry</span>
              </button>
            </div>
          )}

          {isLoading && !dashboard && !errorMessage && (
            <div
              role="status"
              aria-live="polite"
              className="mt-8 flex flex-col items-center justify-center gap-3 rounded-2xl border border-border bg-canvas py-14 text-center"
            >
              <Loader2 className="h-7 w-7 animate-spin text-accent-dark" />
              <p className="text-sm font-semibold text-ink">
                Loading your cooking video history...
              </p>
            </div>
          )}

          {!isLoading && !errorMessage && items.length === 0 && (
            <div className="mt-7 rounded-2xl border border-border bg-canvas px-6 py-12 text-center">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl border border-border bg-surface text-accent-dark">
                <Film className="h-6 w-6" aria-hidden="true" />
              </div>
              <h3 className="mt-4 font-serif text-xl font-semibold text-ink">
                {appliedSearch || statusFilter !== "all"
                  ? "No matching cooking activities"
                  : "No cooking videos analyzed yet"}
              </h3>
              <p className="mx-auto mt-1.5 max-w-md text-sm text-ink-muted">
                {appliedSearch || statusFilter !== "all"
                  ? "Try clearing your search or status filter to see all videos."
                  : "Upload a cooking video in the studio to inspect its scenes and generate your first structured recipe."}
              </p>
              <div className="mt-5 flex flex-wrap justify-center gap-3">
                {appliedSearch || statusFilter !== "all" ? (
                  <button
                    type="button"
                    onClick={handleClearFilters}
                    className="atelier-btn-secondary rounded-full border border-border bg-surface px-5 py-2.5 text-sm font-semibold text-ink hover:border-accent"
                  >
                    Clear Filters
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={onStartNewAnalysis}
                    className="atelier-btn-primary inline-flex items-center gap-2 rounded-full bg-accent px-6 py-2.5 text-sm font-semibold text-surface hover:bg-accent-hover"
                  >
                    <Plus className="h-4 w-4" aria-hidden="true" />
                    <span>Upload First Video</span>
                  </button>
                )}
              </div>
            </div>
          )}

          {items.length > 0 && (
            <ul className="mt-6 space-y-4">
              {items.map((item) => {
                const badgeClass =
                  STATUS_BADGE_META[item.activity_status] ||
                  STATUS_BADGE_META.Uploaded;
                const hasCompletedRecipe = item.recipe_status === "completed";
                const hasCompletedEvidence =
                  item.visual_analysis_status === "completed" ||
                  item.transcription_status === "completed";
                const activeLangCode =
                  item.video_id === activeSessionVideoId && hasCompletedRecipe
                    ? activeSessionLanguage
                    : item.active_language;
                const langMeta = activeLangCode
                  ? getRecipeLanguageMeta(activeLangCode)
                  : null;
                const isOpeningRecipe =
                  openingVideoKey === `${item.video_id}:discover`;
                const isOpeningEvidence =
                  openingVideoKey === `${item.video_id}:evidence`;
                const isOpeningAnalyse =
                  openingVideoKey === `${item.video_id}:analyse`;

                return (
                  <li
                    key={item.video_id}
                    className="atelier-card-hover flex flex-col gap-5 rounded-2xl border border-border bg-canvas p-5 sm:flex-row sm:items-start"
                  >
                    <ActivityThumbnail item={item} />

                    <div className="flex min-w-0 flex-1 flex-col justify-between gap-4">
                      <div>
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span
                            className={`rounded-full border px-3 py-0.5 text-xs font-semibold ${badgeClass}`}
                          >
                            {item.activity_status}
                          </span>

                          <span className="text-xs font-medium text-ink-muted">
                            Uploaded {formatUploadDate(item.uploaded_at)}
                          </span>
                        </div>

                        <h3 className="mt-2.5 break-words font-serif text-xl font-semibold text-ink">
                          {item.recipe_title || item.original_filename}
                        </h3>

                        {item.recipe_title && (
                          <p className="mt-0.5 truncate text-xs font-medium text-ink-muted">
                            Video: {item.original_filename}
                          </p>
                        )}

                        {item.recipe_description && (
                          <p className="mt-1.5 line-clamp-2 text-sm leading-relaxed text-espresso">
                            {item.recipe_description}
                          </p>
                        )}

                        <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-ink-muted">
                          {item.duration_seconds !== null &&
                            item.duration_seconds !== undefined && (
                              <span className="inline-flex items-center gap-1 rounded-full border border-border bg-surface px-2.5 py-0.5 font-medium text-ink">
                                <Clock className="h-3 w-3 text-accent-dark" />
                                {formatRecipeDuration(item.duration_seconds)}
                              </span>
                            )}

                          <span className="rounded-full border border-border bg-surface px-2.5 py-0.5 font-medium capitalize text-ink">
                            Analysis: {item.visual_analysis_status.replaceAll("_", " ")}
                          </span>

                          <span className="rounded-full border border-border bg-surface px-2.5 py-0.5 font-medium capitalize text-ink">
                            Recipe: {item.recipe_status.replaceAll("_", " ")}
                          </span>

                          {langMeta && (
                            <span className="inline-flex items-center gap-1 rounded-full border border-forest/20 bg-surface px-2.5 py-0.5 font-semibold text-forest">
                              <Globe className="h-3 w-3 text-accent-dark" />
                              <span>{langMeta.label}</span>
                            </span>
                          )}
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center gap-2.5 border-t border-border/75 pt-3.5">
                        {hasCompletedRecipe && (
                          <button
                            type="button"
                            disabled={Boolean(openingVideoKey)}
                            onClick={() => handleOpenActivity(item, "discover")}
                            className="atelier-btn-primary inline-flex items-center gap-2 rounded-full bg-forest px-5 py-2 text-xs font-semibold text-canvas hover:bg-forest-surface disabled:opacity-60"
                          >
                            {isOpeningRecipe ? (
                              <Loader2 className="h-3.5 w-3.5 animate-spin" />
                            ) : (
                              <BookOpen className="h-3.5 w-3.5 text-accent" />
                            )}
                            <span>Open Recipe</span>
                            <ArrowRight className="h-3.5 w-3.5 text-accent" />
                          </button>
                        )}

                        {!hasCompletedRecipe && hasCompletedEvidence && (
                          <button
                            type="button"
                            disabled={Boolean(openingVideoKey)}
                            onClick={() => handleOpenActivity(item, "discover")}
                            className="atelier-btn-primary inline-flex items-center gap-2 rounded-full bg-accent px-5 py-2 text-xs font-semibold text-surface hover:bg-accent-hover disabled:opacity-60"
                          >
                            {isOpeningRecipe ? (
                              <Loader2 className="h-3.5 w-3.5 animate-spin" />
                            ) : (
                              <Sparkles className="h-3.5 w-3.5" />
                            )}
                            <span>Generate Recipe</span>
                          </button>
                        )}

                        {hasCompletedEvidence && (
                          <button
                            type="button"
                            disabled={Boolean(openingVideoKey)}
                            onClick={() => handleOpenActivity(item, "evidence")}
                            className="atelier-btn-secondary inline-flex items-center gap-1.5 rounded-full border border-border bg-surface px-4 py-2 text-xs font-semibold text-ink hover:border-accent disabled:opacity-60"
                          >
                            {isOpeningEvidence ? (
                              <Loader2 className="h-3.5 w-3.5 animate-spin" />
                            ) : (
                              <Eye className="h-3.5 w-3.5 text-accent-dark" />
                            )}
                            <span>View Evidence</span>
                          </button>
                        )}

                        {!hasCompletedRecipe && (
                          <button
                            type="button"
                            disabled={Boolean(openingVideoKey)}
                            onClick={() => handleOpenActivity(item, "analyse")}
                            className="atelier-btn-secondary inline-flex items-center gap-1.5 rounded-full border border-border bg-surface px-4 py-2 text-xs font-semibold text-ink hover:border-accent disabled:opacity-60"
                          >
                            {isOpeningAnalyse && (
                              <Loader2 className="h-3.5 w-3.5 animate-spin" />
                            )}
                            <span>
                              {item.activity_status === "Failed"
                                ? "Inspect Error & Retry"
                                : "Continue Analysis"}
                            </span>
                          </button>
                        )}
                      </div>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}

          {/* Pagination Footer */}
          {pagination.total > PAGE_LIMIT && (
            <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-border pt-5">
              <p className="text-xs font-medium text-ink-muted">
                Showing {pagination.offset + 1}&ndash;
                {Math.min(
                  pagination.offset + items.length,
                  pagination.total
                )}{" "}
                of {pagination.total}
              </p>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={pagination.offset === 0 || isLoading}
                  onClick={() =>
                    setOffset(Math.max(0, pagination.offset - PAGE_LIMIT))
                  }
                  className="atelier-btn-secondary rounded-full border border-border bg-canvas px-4 py-1.5 text-xs font-semibold text-ink hover:border-accent disabled:opacity-50"
                >
                  Previous
                </button>
                <button
                  type="button"
                  disabled={!pagination.has_more || isLoading}
                  onClick={() => setOffset(pagination.offset + PAGE_LIMIT)}
                  className="atelier-btn-secondary rounded-full border border-border bg-canvas px-4 py-1.5 text-xs font-semibold text-ink hover:border-accent disabled:opacity-50"
                >
                  Next
                </button>
              </div>
            </div>
          )}
        </section>

        {/* Optional Dietary & Culinary Preferences */}
        <DietaryPreferencesPanel
          preferences={preferences}
          isSaving={isSavingPreferences}
          errorMessage={preferencesError}
          onSavePreferences={handleSavePreferences}
          onClearPreferences={handleClearPreferences}
        />

        {/* Activity-Driven AI Recipe Recommendations */}
        <RecommendationsSection
          eyebrow="Activity & Ingredient Discovery"
          heading="Recommended For You"
          description="Tailored dish ideas synthesized from your analyzed videos, recurring ingredients, recorded searches, and saved dietary preferences."
          data={recommendationsData}
          isLoading={isLoadingRecommendations}
          errorMessage={recommendationsError}
          onRetry={() => loadRecommendations()}
          onRefresh={() => loadRecommendations({ refresh: true })}
          onOpenSourceVideo={(videoId) =>
            handleOpenActivity({ video_id: videoId }, "discover")
          }
          categoryOptions={[
            "recommended_for_you",
            "ingredient_based",
            "similar_recipe",
            "related_history",
          ]}
        />

        {/* Consistent Bottom Navigation Bar */}
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-border bg-surface px-6 py-4 text-ink shadow-editorial">
          <button
            type="button"
            onClick={onPreviousPage}
            className="atelier-btn-secondary group inline-flex items-center gap-2 rounded-full border border-border bg-canvas px-5 py-2.5 text-sm font-semibold text-ink hover:border-accent"
          >
            <ArrowLeft
              className="atelier-icon h-4 w-4 text-accent-dark group-hover:-translate-x-0.5"
              aria-hidden="true"
            />
            <span>Previous Page</span>
          </button>

          <button
            type="button"
            onClick={onStartNewAnalysis}
            className="atelier-btn-primary inline-flex items-center gap-2 rounded-full bg-accent px-6 py-2.5 text-sm font-semibold text-surface hover:bg-accent-hover"
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            <span>New Video Analysis</span>
          </button>
        </div>
      </main>
    </div>
  );
}
