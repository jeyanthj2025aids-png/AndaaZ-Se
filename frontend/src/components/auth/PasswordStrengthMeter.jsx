import { Check, Circle } from "lucide-react";
import { evaluatePasswordStrength } from "../../utils/passwordStrength";

const TONE_CLASSES = {
  "Not set": {
    bar: "bg-border",
    text: "text-ink-muted",
  },
  Weak: {
    bar: "bg-status-error",
    text: "text-status-error",
  },
  Fair: {
    bar: "bg-status-warning",
    text: "text-status-warning",
  },
  Good: {
    bar: "bg-accent",
    text: "text-accent-dark",
  },
  Strong: {
    bar: "bg-status-success",
    text: "text-status-success",
  },
};

const REQUIREMENTS = [
  { key: "minLength", label: "10+ characters" },
  { key: "hasUpper", label: "Uppercase letter" },
  { key: "hasLower", label: "Lowercase letter" },
  { key: "hasNumber", label: "Number" },
  { key: "hasSymbol", label: "Special character" },
];

export function PasswordStrengthMeter({ password, id = "password-strength" }) {
  const result = evaluatePasswordStrength(password);
  const tone = TONE_CLASSES[result.label] || TONE_CLASSES["Not set"];

  return (
    <div id={id} className="mt-2.5 rounded-xl border border-border bg-canvas/85 p-3">
      <div className="flex items-center justify-between gap-2 text-xs">
        <span className="font-semibold text-ink-muted">Password strength</span>
        <span className={`font-semibold ${tone.text}`} aria-live="polite">
          {result.label}
        </span>
      </div>

      <div
        role="progressbar"
        aria-label="Password strength"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={result.barPercent}
        className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-surface-muted"
      >
        <div
          className={`h-full rounded-full transition-all duration-300 ${tone.bar}`}
          style={{ width: `${result.barPercent}%` }}
        />
      </div>

      <ul className="mt-2.5 grid grid-cols-2 gap-x-3 gap-y-1 text-[11px] sm:grid-cols-3">
        {REQUIREMENTS.map(({ key, label }) => {
          const met = result.checks[key];
          return (
            <li
              key={key}
              className={`inline-flex items-center gap-1.5 ${
                met ? "font-semibold text-status-success" : "text-ink-muted"
              }`}
            >
              {met ? (
                <Check className="h-3 w-3 shrink-0" aria-hidden="true" />
              ) : (
                <Circle className="h-2.5 w-2.5 shrink-0 opacity-55" aria-hidden="true" />
              )}
              <span>{label}</span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
