import { Check } from "lucide-react";

const STEPS = [
  { id: "upload", number: "01", label: "Upload" },
  { id: "analyse", number: "02", label: "Analyse" },
  { id: "discover", number: "03", label: "Discover" },
  { id: "evidence", number: "04", label: "Analysis & Evidence" },
];

export function StudioStepIndicator({ currentStep = "upload" }) {
  const activeIdx = Math.max(
    0,
    STEPS.findIndex((step) => step.id === currentStep)
  );

  return (
    <nav
      aria-label="Studio workflow steps"
      className="inline-flex items-center gap-1 whitespace-nowrap rounded-full border border-gold/25 bg-forest-surface p-1 shadow-sm"
    >
      {STEPS.map((step, index) => {
        const isCurrent = step.id === currentStep;
        const isCompleted = index < activeIdx;

        return (
          <div key={step.id} className="flex items-center gap-1">
            <span
              aria-current={isCurrent ? "step" : undefined}
              className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium transition-all duration-300 ${
                isCurrent
                  ? "bg-canvas text-ink shadow-sm"
                  : isCompleted
                    ? "border border-emerald-400/40 bg-emerald-950/60 text-canvas"
                    : "text-champagne"
              }`}
            >
              <span
                className={`inline-flex h-5 min-w-[1.35rem] items-center justify-center rounded-full px-1 font-mono text-[11px] font-semibold tabular-nums transition-colors ${
                  isCurrent
                    ? "bg-accent text-surface"
                    : isCompleted
                      ? "bg-emerald-500/25 text-emerald-200"
                      : "bg-forest text-gold"
                }`}
              >
                {step.number}
              </span>
              <span className={isCurrent ? "font-semibold tracking-tight" : ""}>
                {step.label}
              </span>
              {isCompleted && (
                <Check
                  className="h-3.5 w-3.5 text-emerald-300"
                  aria-hidden="true"
                />
              )}
            </span>

            {index < STEPS.length - 1 && (
              <span
                aria-hidden="true"
                className="px-0.5 text-xs text-gold/50 select-none"
              >
                /
              </span>
            )}
          </div>
        );
      })}
    </nav>
  );
}
