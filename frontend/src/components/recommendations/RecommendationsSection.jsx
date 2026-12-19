import { useMemo, useState } from "react";
import { AlertCircle, Loader2, RefreshCw, Sparkles } from "lucide-react";
import { RecommendationCard } from "./RecommendationCard";

const CATEGORY_TABS = [
  { id: "all", label: "All Suggestions" },
  { id: "recommended_for_you", label: "Recommended For You" },
  { id: "ingredient_based", label: "Ingredient-Based" },
  { id: "similar_recipe", label: "Similar Recipes" },
  { id: "related_history", label: "Related Dishes" },
];

export function RecommendationsSection({
  eyebrow = "AI Culinary Discovery",
  heading = "Recommended For You",
  description = "New dish ideas grounded strictly in your analyzed videos, confirmed ingredients, searches, and saved preferences.",
  data = null,
  isLoading = false,
  errorMessage = "",
  onRetry,
  onRefresh,
  onOpenSourceVideo,
  categoryOptions = ["recommended_for_you", "ingredient_based", "related_history"],
}) {
  const [selectedCategory, setSelectedCategory] = useState("all");

  const recommendations = data?.recommendations || [];

  const availableTabs = useMemo(() => {
    const present = new Set(recommendations.map((r) => r.category));
    const tabs = CATEGORY_TABS.filter(
      (tab) =>
        tab.id === "all" ||
        (categoryOptions.includes(tab.id) && present.has(tab.id))
    );
    return tabs;
  }, [recommendations, categoryOptions]);

  const filteredItems = useMemo(() => {
    if (selectedCategory === "all") return recommendations;
    return recommendations.filter((item) => item.category === selectedCategory);
  }, [recommendations, selectedCategory]);

  const headingId = useMemo(
    () => `rec-heading-${heading.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`,
    [heading]
  );

  return (
    <section
      aria-labelledby={headingId}
      className="rounded-3xl border border-border bg-surface p-6 text-ink shadow-editorial sm:p-8"
    >
      <div className="flex flex-col gap-4 border-b border-border pb-5 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <p className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-[0.2em] text-accent-dark">
            <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{eyebrow}</span>
          </p>
          <h2
            id={headingId}
            className="mt-1 font-serif text-2xl font-semibold text-ink sm:text-3xl"
          >
            {heading}
          </h2>
          <p className="mt-1.5 text-sm leading-relaxed text-ink-muted">
            {description}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {data && data.based_on_videos_count > 0 && (
            <span className="rounded-full border border-border bg-canvas px-3 py-1 text-xs font-semibold text-ink-muted">
              Based on {data.based_on_videos_count} analyzed video
              {data.based_on_videos_count === 1 ? "" : "s"}
            </span>
          )}
          {data?.cached && recommendations.length > 0 && (
            <span className="rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-900">
              Cached
            </span>
          )}
          {onRefresh && (
            <button
              type="button"
              disabled={isLoading}
              onClick={onRefresh}
              className="atelier-btn-secondary inline-flex items-center gap-1.5 rounded-full border border-border bg-canvas px-4 py-2 text-xs font-semibold text-ink hover:border-accent disabled:opacity-60"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 text-accent-dark ${
                  isLoading ? "animate-spin" : ""
                }`}
                aria-hidden="true"
              />
              <span>Refresh Suggestions</span>
            </button>
          )}
        </div>
      </div>

      {/* Category Filter Tabs when multiple categories exist */}
      {availableTabs.length > 2 && !isLoading && (
        <div
          role="group"
          aria-label="Filter recommendation categories"
          className="mt-5 flex flex-wrap gap-2"
        >
          {availableTabs.map((tab) => {
            const isSelected = selectedCategory === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                aria-pressed={isSelected}
                onClick={() => setSelectedCategory(tab.id)}
                className={`rounded-full border px-3.5 py-1.5 text-xs font-semibold transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                  isSelected
                    ? "border-accent bg-forest text-canvas"
                    : "border-border bg-canvas text-ink hover:border-accent"
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </div>
      )}

      {errorMessage && (
        <div
          role="alert"
          className="mt-5 flex flex-col gap-3 rounded-2xl border border-red-300 bg-red-50 p-4 text-sm text-red-900 sm:flex-row sm:items-center sm:justify-between"
        >
          <div className="flex items-start gap-2.5">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
            <div>
              <p className="font-semibold">
                Unable to load AI recommendations right now
              </p>
              <p className="mt-0.5 text-red-800">{errorMessage}</p>
            </div>
          </div>

          {onRetry && (
            <button
              type="button"
              onClick={onRetry}
              className="atelier-btn-primary inline-flex shrink-0 items-center gap-1.5 rounded-full bg-accent px-5 py-2 text-xs font-semibold text-surface hover:bg-accent-hover"
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Retry</span>
            </button>
          )}
        </div>
      )}

      {isLoading && (
        <div
          role="status"
          aria-live="polite"
          className="mt-6 flex flex-col items-center justify-center gap-3 rounded-2xl border border-border bg-canvas py-10 text-center"
        >
          <Loader2 className="h-6 w-6 animate-spin text-accent-dark" />
          <p className="text-sm font-semibold text-ink">
            Analyzing your cooking history for personalized suggestions...
          </p>
        </div>
      )}

      {!isLoading && !errorMessage && filteredItems.length === 0 && (
        <div className="mt-6 rounded-2xl border border-border bg-canvas px-6 py-9 text-center">
          <p className="font-serif text-lg font-semibold text-ink">
            No recommendations available yet
          </p>
          <p className="mx-auto mt-1.5 max-w-lg text-sm text-ink-muted">
            {data?.empty_reason ||
              "Upload and complete analysis on at least one cooking video to receive personalized dish ideas grounded in your real activity."}
          </p>
        </div>
      )}

      {!isLoading && filteredItems.length > 0 && (
        <div className="mt-6 grid grid-cols-1 gap-5 md:grid-cols-2">
          {filteredItems.map((item, idx) => (
            <RecommendationCard
              key={`${item.title}-${idx}`}
              item={item}
              onOpenSourceVideo={onOpenSourceVideo}
            />
          ))}
        </div>
      )}
    </section>
  );
}
