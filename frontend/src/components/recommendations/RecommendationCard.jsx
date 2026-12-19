import { ArrowRight, ChefHat, Info, Search, Sparkles } from "lucide-react";

const CATEGORY_META = {
  recommended_for_you: {
    label: "Recommended For You",
    badge: "border-accent/40 bg-accent-soft text-accent-dark",
  },
  ingredient_based: {
    label: "Ingredient-Based",
    badge: "border-emerald-300 bg-emerald-50 text-emerald-900",
  },
  similar_recipe: {
    label: "Similar Recipe",
    badge: "border-forest/25 bg-surface text-forest",
  },
  related_history: {
    label: "Related Dish",
    badge: "border-gold/50 bg-accent-soft/70 text-ink",
  },
};

export function RecommendationCard({ item, onOpenSourceVideo }) {
  const catMeta = CATEGORY_META[item.category] || CATEGORY_META.recommended_for_you;
  const primarySourceVideoId =
    item.source_video_ids && item.source_video_ids.length > 0
      ? item.source_video_ids[0]
      : null;

  return (
    <article className="atelier-card-hover flex h-full flex-col justify-between rounded-2xl border border-border bg-canvas p-5 shadow-sm sm:p-6">
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span
            className={`rounded-full border px-3 py-0.5 text-xs font-semibold ${catMeta.badge}`}
          >
            {catMeta.label}
          </span>

          <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-medium text-ink-muted">
            {item.cooking_style && (
              <span className="rounded-full border border-border bg-surface px-2.5 py-0.5">
                {item.cooking_style}
              </span>
            )}
            {item.estimated_difficulty && (
              <span className="rounded-full border border-border bg-surface px-2.5 py-0.5">
                {item.estimated_difficulty}
              </span>
            )}
          </div>
        </div>

        <div>
          <h4 className="break-words font-serif text-xl font-semibold text-ink">
            {item.title}
          </h4>
          <p className="mt-1.5 text-sm leading-relaxed text-espresso">
            {item.description}
          </p>
        </div>

        {/* Grounded Explanation */}
        <div className="rounded-xl border border-forest/20 bg-surface p-3.5 text-xs leading-relaxed text-ink">
          <p className="flex items-center gap-1.5 font-semibold uppercase tracking-[0.12em] text-forest">
            <Info className="h-3.5 w-3.5 text-accent-dark" aria-hidden="true" />
            <span>Why Recommended</span>
          </p>
          <p className="mt-1 text-espresso">{item.reason}</p>

          {(item.source_titles?.length > 0 ||
            item.matched_search_queries?.length > 0) && (
            <div className="mt-2.5 flex flex-wrap gap-1.5">
              {(item.source_titles || []).map((srcTitle, idx) => (
                <span
                  key={`${srcTitle}-${idx}`}
                  className="inline-flex items-center gap-1 rounded-full border border-border bg-canvas px-2.5 py-0.5 text-[11px] font-medium text-ink-muted"
                >
                  <ChefHat className="h-3 w-3 text-accent-dark" aria-hidden="true" />
                  <span>From: {srcTitle}</span>
                </span>
              ))}
              {(item.matched_search_queries || []).map((q, idx) => (
                <span
                  key={`${q}-${idx}`}
                  className="inline-flex items-center gap-1 rounded-full border border-accent/35 bg-accent-soft px-2.5 py-0.5 text-[11px] font-medium text-accent-dark"
                >
                  <Search className="h-3 w-3" aria-hidden="true" />
                  <span>Search: {q}</span>
                </span>
              ))}
            </div>
          )}
        </div>

        {/* Clearly separated confirmed vs AI-suggested ingredients */}
        {item.matched_historical_ingredients?.length > 0 && (
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-emerald-900">
              Confirmed In Your Activity
            </p>
            <ul className="mt-1.5 flex flex-wrap gap-1.5">
              {item.matched_historical_ingredients.map((ing) => (
                <li
                  key={ing}
                  className="rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-900"
                >
                  {ing}
                </li>
              ))}
            </ul>
          </div>
        )}

        {item.suggested_dish_ingredients?.length > 0 && (
          <div>
            <p className="flex items-center gap-1 text-[11px] font-semibold uppercase tracking-[0.12em] text-ink-muted">
              <Sparkles className="h-3 w-3 text-accent-dark" aria-hidden="true" />
              <span>AI-Suggested Dish Ingredients</span>
            </p>
            <ul className="mt-1.5 flex flex-wrap gap-1.5">
              {item.suggested_dish_ingredients.map((ing) => (
                <li
                  key={ing}
                  className="rounded-full border border-border bg-surface px-2.5 py-0.5 text-xs font-medium text-ink"
                >
                  {ing}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {primarySourceVideoId && onOpenSourceVideo && (
        <div className="mt-4 border-t border-border/75 pt-3.5">
          <button
            type="button"
            onClick={() => onOpenSourceVideo(primarySourceVideoId)}
            className="atelier-btn-secondary inline-flex items-center gap-1.5 rounded-full border border-border bg-surface px-4 py-1.5 text-xs font-semibold text-ink hover:border-accent"
          >
            <span>Open Reference Dish</span>
            <ArrowRight className="h-3.5 w-3.5 text-accent-dark" aria-hidden="true" />
          </button>
        </div>
      )}
    </article>
  );
}
