export function formatRecipeTimestamp(seconds) {
  if (!Number.isFinite(seconds) || seconds < 0) {
    return "—";
  }
  const mins = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60)
    .toString()
    .padStart(2, "0");
  return `${String(mins).padStart(2, "0")}:${secs}`;
}

export function formatRecipeDuration(seconds) {
  if (!Number.isFinite(seconds) || seconds <= 0) {
    return "—";
  }
  if (seconds < 60) {
    return `${seconds.toFixed(1)}s`;
  }
  const mins = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60)
    .toString()
    .padStart(2, "0");
  return `${mins}m ${secs}s`;
}

export function formatIngredientMeasure(ingredient) {
  if (!ingredient.quantity && !ingredient.unit) {
    return "Amount uncertain";
  }
  return [ingredient.quantity, ingredient.unit].filter(Boolean).join(" ");
}

export const INGREDIENT_SOURCE_META = {
  visually_observed: {
    label: "Visually Observed",
    badge: "border-emerald-200 bg-emerald-50 text-emerald-900",
  },
  spoken: {
    label: "Spoken",
    badge: "border-sky-200 bg-sky-50 text-sky-900",
  },
  inferred: {
    label: "Inferred",
    badge: "border-border bg-canvas text-ink-muted",
  },
};

export const CERTAINTY_BADGE_META = {
  certain: "border-emerald-200 bg-emerald-50 text-emerald-900",
  approximate: "border-accent/40 bg-accent-soft text-accent-dark",
  uncertain: "border-amber-300 bg-amber-50 text-amber-900",
};

export const RECIPE_LANGUAGES = [
  { code: "en", label: "English", nativeLabel: "English" },
  { code: "ta", label: "Tamil", nativeLabel: "தமிழ்" },
  { code: "hi", label: "Hindi", nativeLabel: "हिन्दी" },
  { code: "kn", label: "Kannada", nativeLabel: "ಕನ್ನಡ" },
  { code: "mr", label: "Marathi", nativeLabel: "मराठी" },
  { code: "ml", label: "Malayalam", nativeLabel: "മലയാളം" },
];

export function getRecipeLanguageMeta(code) {
  return (
    RECIPE_LANGUAGES.find((lang) => lang.code === code) || RECIPE_LANGUAGES[0]
  );
}
