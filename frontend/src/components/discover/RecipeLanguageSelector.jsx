import { AlertCircle, Globe, Loader2, RefreshCw } from "lucide-react";
import { RECIPE_LANGUAGES, getRecipeLanguageMeta } from "../../utils/recipeSummary";

export function RecipeLanguageSelector({
  selectedLanguage = "en",
  translatingTo = null,
  cachedLanguageCodes = [],
  translationError = "",
  failedLanguage = null,
  onSelectLanguage,
  onRetryTranslation,
}) {
  const activeMeta = getRecipeLanguageMeta(selectedLanguage);
  const isTranslating = Boolean(translatingTo);
  const cachedSet = new Set(["en", ...cachedLanguageCodes]);

  return (
    <section
      aria-labelledby="recipe-language-heading"
      className="rounded-3xl border border-border bg-surface p-5 text-ink shadow-editorial sm:p-6"
    >
      <div className="flex flex-col gap-3 border-b border-border pb-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-3">
          <div
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-border bg-canvas text-accent-dark"
            aria-hidden="true"
          >
            <Globe className="h-4.5 w-4.5" />
          </div>
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent-dark">
              Multilingual Cookbook
            </p>
            <h3
              id="recipe-language-heading"
              className="mt-0.5 font-serif text-lg font-semibold text-ink sm:text-xl"
            >
              Read Recipe in Your Language
            </h3>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {isTranslating ? (
            <span
              role="status"
              aria-live="polite"
              className="animate-copper-breathe inline-flex items-center gap-2 rounded-full border border-accent/40 bg-accent-soft px-3.5 py-1.5 text-xs font-semibold text-accent-dark"
            >
              <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              <span>
                Translating to {getRecipeLanguageMeta(translatingTo).label}...
              </span>
            </span>
          ) : (
            <span className="inline-flex items-center gap-2 rounded-full border border-forest/25 bg-canvas px-3.5 py-1.5 text-xs font-semibold text-forest">
              <span>
                Active: {activeMeta.nativeLabel}
                {activeMeta.code !== "en" ? ` (${activeMeta.label})` : ""}
              </span>
            </span>
          )}
        </div>
      </div>

      <div
        role="group"
        aria-label="Select recipe language"
        className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-6"
      >
        {RECIPE_LANGUAGES.map((lang) => {
          const isSelected = selectedLanguage === lang.code;
          const isLoadingThis = translatingTo === lang.code;
          const isCached = cachedSet.has(lang.code);

          return (
            <button
              key={lang.code}
              type="button"
              aria-pressed={isSelected}
              disabled={isTranslating}
              onClick={() => onSelectLanguage?.(lang.code)}
              className={`atelier-card-hover group flex flex-col items-start justify-between rounded-2xl border px-3.5 py-2.5 text-left transition-all duration-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-accent disabled:cursor-wait ${
                isSelected
                  ? "border-2 border-accent bg-forest text-canvas shadow-copper-selected"
                  : "border-border bg-canvas text-ink hover:border-accent hover:bg-surface"
              }`}
            >
              <span className="flex w-full items-center justify-between gap-1.5">
                <span
                  className={`text-sm font-semibold leading-snug ${
                    isSelected ? "text-canvas" : "text-ink"
                  }`}
                >
                  {lang.nativeLabel}
                </span>
                {isLoadingThis && (
                  <Loader2
                    className="h-3.5 w-3.5 shrink-0 animate-spin text-accent"
                    aria-hidden="true"
                  />
                )}
              </span>

              <span
                className={`mt-1 flex w-full items-center justify-between gap-1 text-[11px] font-medium ${
                  isSelected ? "text-champagne" : "text-ink-muted"
                }`}
              >
                <span>{lang.label}</span>
                {lang.code !== "en" && isCached && (
                  <span
                    className={isSelected ? "text-gold" : "text-emerald-800"}
                  >
                    Cached
                  </span>
                )}
              </span>
            </button>
          );
        })}
      </div>

      {translationError && (
        <div
          role="alert"
          className="mt-4 flex flex-col gap-3 rounded-2xl border border-red-300 bg-red-50 p-4 text-sm text-red-900 sm:flex-row sm:items-center sm:justify-between"
        >
          <div className="flex items-start gap-2.5">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
            <div>
              <p className="font-semibold">
                Unable to load{" "}
                {failedLanguage
                  ? getRecipeLanguageMeta(failedLanguage).label
                  : "translated"}{" "}
                recipe
              </p>
              <p className="mt-0.5 text-red-800">{translationError}</p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {failedLanguage && failedLanguage !== "en" && (
              <button
                type="button"
                onClick={() => onRetryTranslation?.(failedLanguage)}
                disabled={isTranslating}
                className="atelier-btn-primary inline-flex items-center gap-1.5 rounded-full bg-accent px-4 py-1.5 text-xs font-semibold text-surface hover:bg-accent-hover disabled:opacity-60"
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Retry</span>
              </button>
            )}
            <button
              type="button"
              onClick={() => onSelectLanguage?.("en")}
              className="atelier-btn-secondary inline-flex items-center rounded-full border border-red-300 bg-white px-4 py-1.5 text-xs font-semibold text-red-900 hover:bg-red-100"
            >
              Show English Original
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
