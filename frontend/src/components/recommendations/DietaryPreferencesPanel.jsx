import { useEffect, useState } from "react";
import {
  AlertCircle,
  Check,
  Loader2,
  Plus,
  SlidersHorizontal,
  Trash2,
  X,
} from "lucide-react";

function TagGroupEditor({
  idPrefix,
  label,
  placeholder,
  values,
  onAdd,
  onRemove,
  badgeClass,
}) {
  const [draft, setDraft] = useState("");

  const handleAdd = (event) => {
    event?.preventDefault();
    const cleaned = draft.trim();
    if (!cleaned) return;
    onAdd(cleaned);
    setDraft("");
  };

  return (
    <div className="rounded-2xl border border-border bg-canvas p-4">
      <label
        htmlFor={`${idPrefix}-input`}
        className="text-xs font-semibold uppercase tracking-[0.14em] text-ink-muted"
      >
        {label}
      </label>

      <div className="mt-2.5 flex items-center gap-2">
        <input
          id={`${idPrefix}-input`}
          name={`${idPrefix}-input`}
          type="text"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              handleAdd();
            }
          }}
          placeholder={placeholder}
          className="min-w-0 flex-1 rounded-full border border-border bg-surface px-3.5 py-1.5 text-xs text-ink placeholder:text-ink-muted focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/30"
        />
        <button
          type="button"
          onClick={handleAdd}
          aria-label={`Add ${label}`}
          className="atelier-btn-secondary inline-flex shrink-0 items-center gap-1 rounded-full border border-border bg-surface px-3 py-1.5 text-xs font-semibold text-ink hover:border-accent"
        >
          <Plus className="h-3.5 w-3.5 text-accent-dark" aria-hidden="true" />
          <span>Add</span>
        </button>
      </div>

      {values.length === 0 ? (
        <p className="mt-2.5 text-xs text-ink-muted">None specified</p>
      ) : (
        <ul className="mt-3 flex flex-wrap gap-1.5">
          {values.map((tag) => (
            <li
              key={tag}
              className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${badgeClass}`}
            >
              <span>{tag}</span>
              <button
                type="button"
                aria-label={`Remove ${tag} from ${label}`}
                onClick={() => onRemove(tag)}
                className="rounded-full p-0.5 hover:bg-black/10 focus:outline-none focus-visible:ring-1 focus-visible:ring-accent"
              >
                <X className="h-3 w-3" aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function DietaryPreferencesPanel({
  preferences,
  isSaving = false,
  errorMessage = "",
  onSavePreferences,
  onClearPreferences,
}) {
  const [dietaryTags, setDietaryTags] = useState(
    preferences?.dietary_tags || []
  );
  const [excludedIngredients, setExcludedIngredients] = useState(
    preferences?.excluded_ingredients || []
  );
  const [preferredCuisines, setPreferredCuisines] = useState(
    preferences?.preferred_cuisines || []
  );
  const [savedBanner, setSavedBanner] = useState(false);

  useEffect(() => {
    setDietaryTags(preferences?.dietary_tags || []);
    setExcludedIngredients(preferences?.excluded_ingredients || []);
    setPreferredCuisines(preferences?.preferred_cuisines || []);
  }, [preferences]);

  const addUnique = (list, setter, item) => {
    const exists = list.some((x) => x.toLowerCase() === item.toLowerCase());
    if (!exists) {
      setter([...list, item]);
      setSavedBanner(false);
    }
  };

  const removeTag = (list, setter, item) => {
    setter(list.filter((x) => x !== item));
    setSavedBanner(false);
  };

  const hasAnyValues =
    dietaryTags.length > 0 ||
    excludedIngredients.length > 0 ||
    preferredCuisines.length > 0;

  const handleSave = async () => {
    setSavedBanner(false);
    const ok = await onSavePreferences?.({
      dietary_tags: dietaryTags,
      excluded_ingredients: excludedIngredients,
      preferred_cuisines: preferredCuisines,
    });
    if (ok) {
      setSavedBanner(true);
    }
  };

  const handleClear = async () => {
    setSavedBanner(false);
    await onClearPreferences?.();
  };

  return (
    <section
      aria-labelledby="dietary-preferences-heading"
      className="rounded-3xl border border-border bg-surface p-6 text-ink shadow-editorial sm:p-8"
    >
      <div className="flex flex-col gap-3 border-b border-border pb-5 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex items-start gap-3">
          <div
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-border bg-canvas text-accent-dark"
            aria-hidden="true"
          >
            <SlidersHorizontal className="h-4.5 w-4.5" />
          </div>
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent-dark">
              Optional Culinary Filters
            </p>
            <h2
              id="dietary-preferences-heading"
              className="mt-0.5 font-serif text-xl font-semibold text-ink sm:text-2xl"
            >
              Dietary Preferences &amp; Exclusions
            </h2>
            <p className="mt-1 text-xs leading-relaxed text-ink-muted sm:text-sm">
              Optional — Andaaz Se never assumes dietary restrictions or
              allergies unless you save them here. Excluded ingredients are
              strictly filtered on the server.
            </p>
          </div>
        </div>

        {savedBanner && (
          <span
            role="status"
            className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-emerald-300 bg-emerald-50 px-3.5 py-1 text-xs font-semibold text-emerald-900"
          >
            <Check className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Preferences saved</span>
          </span>
        )}
      </div>

      {errorMessage && (
        <div
          role="alert"
          className="mt-4 flex items-start gap-2.5 rounded-2xl border border-red-300 bg-red-50 p-3.5 text-xs text-red-900 sm:text-sm"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
          <span>{errorMessage}</span>
        </div>
      )}

      <div className="mt-5 grid grid-cols-1 gap-4 lg:grid-cols-3">
        <TagGroupEditor
          idPrefix="pref-dietary"
          label="Dietary Tags"
          placeholder="e.g. Vegetarian, High-Protein"
          values={dietaryTags}
          onAdd={(val) => addUnique(dietaryTags, setDietaryTags, val)}
          onRemove={(val) => removeTag(dietaryTags, setDietaryTags, val)}
          badgeClass="border-emerald-200 bg-emerald-50 text-emerald-900"
        />
        <TagGroupEditor
          idPrefix="pref-excluded"
          label="Excluded Ingredients"
          placeholder="e.g. Peanuts, Shellfish"
          values={excludedIngredients}
          onAdd={(val) =>
            addUnique(excludedIngredients, setExcludedIngredients, val)
          }
          onRemove={(val) =>
            removeTag(excludedIngredients, setExcludedIngredients, val)
          }
          badgeClass="border-red-200 bg-red-50 text-red-900"
        />
        <TagGroupEditor
          idPrefix="pref-cuisine"
          label="Preferred Cuisines"
          placeholder="e.g. South Indian, Punjabi"
          values={preferredCuisines}
          onAdd={(val) => addUnique(preferredCuisines, setPreferredCuisines, val)}
          onRemove={(val) =>
            removeTag(preferredCuisines, setPreferredCuisines, val)
          }
          badgeClass="border-accent/35 bg-accent-soft text-accent-dark"
        />
      </div>

      <div className="mt-5 flex flex-wrap items-center justify-end gap-3">
        {hasAnyValues && (
          <button
            type="button"
            disabled={isSaving}
            onClick={handleClear}
            className="atelier-btn-secondary inline-flex items-center gap-1.5 rounded-full border border-border bg-canvas px-4 py-2 text-xs font-semibold text-ink hover:border-red-300 hover:text-red-900 disabled:opacity-60"
          >
            <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Clear Preferences</span>
          </button>
        )}

        <button
          type="button"
          disabled={isSaving}
          onClick={handleSave}
          className="atelier-btn-primary inline-flex items-center gap-2 rounded-full bg-forest px-6 py-2.5 text-xs font-semibold text-canvas hover:bg-forest-surface disabled:opacity-60"
        >
          {isSaving ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
          ) : (
            <Check className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
          )}
          <span>Save Preferences</span>
        </button>
      </div>
    </section>
  );
}
