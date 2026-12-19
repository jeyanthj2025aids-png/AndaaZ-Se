import { AlertTriangle, Check, Eye, Layers, Mic } from "lucide-react";

function AudioIllustrativePanel({ isSelected, isAvailable }) {
  return (
    <div
      className={`relative flex h-28 w-full flex-col justify-between overflow-hidden rounded-xl border p-3.5 transition-colors duration-200 ${
        isSelected
          ? "border-gold/40 bg-forest-surface text-canvas"
          : isAvailable
            ? "border-border bg-forest text-canvas"
            : "border-[#CFC0A8] bg-[#E7D9C3]/75 text-ink"
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <span
          className={`text-[11px] font-semibold uppercase tracking-[0.14em] ${
            isSelected || isAvailable ? "text-gold" : "text-ink-muted"
          }`}
        >
          Illustrative Audio Flow
        </span>
        <Mic
          className={`atelier-icon h-4 w-4 ${
            isSelected || isAvailable ? "text-accent" : "text-ink-muted"
          }`}
          aria-hidden="true"
        />
      </div>

      <svg
        viewBox="0 0 240 44"
        className="h-10 w-full"
        aria-hidden="true"
        fill="none"
      >
        <path
          d="M6 22 H44 C56 22 60 8 72 8 C84 8 88 36 100 36 C112 36 116 12 128 12 C140 12 144 32 156 32 C168 32 172 22 184 22 H234"
          stroke={isSelected || isAvailable ? "#C47745" : "#6B675D"}
          strokeWidth="2"
          strokeLinecap="round"
        />
        <circle
          cx="44"
          cy="22"
          r="3"
          fill={isSelected || isAvailable ? "#C8A46B" : "#6B675D"}
        />
        <circle
          cx="184"
          cy="22"
          r="3"
          fill={isSelected || isAvailable ? "#C8A46B" : "#6B675D"}
        />
      </svg>

      <div className="flex items-center justify-between text-[11px]">
        <span
          className={
            isSelected || isAvailable ? "text-champagne" : "text-ink-muted"
          }
        >
          Spoken cues &amp; speech segments
        </span>
        <span
          className={`font-mono ${
            isSelected || isAvailable ? "text-champagne/80" : "text-ink-muted"
          }`}
        >
          STT
        </span>
      </div>
    </div>
  );
}

function VisualIllustrativePanel({ isSelected }) {
  return (
    <figure
      className={`relative h-28 w-full overflow-hidden rounded-xl border transition-colors duration-200 ${
        isSelected ? "border-gold/55" : "border-border"
      }`}
    >
      <img
        src="/images/feature-tempering.jpg"
        alt="Illustrative culinary preparation scene representing visual frame inspection"
        className="atelier-img-zoom h-full w-full object-cover"
      />
      <div
        aria-hidden="true"
        className="absolute inset-0 bg-gradient-to-t from-forest/85 via-forest/20 to-transparent"
      />
      <span
        aria-hidden="true"
        className="absolute left-2.5 top-2.5 h-2.5 w-2.5 border-l-2 border-t-2 border-gold/85"
      />
      <span
        aria-hidden="true"
        className="absolute right-2.5 top-2.5 h-2.5 w-2.5 border-r-2 border-t-2 border-gold/85"
      />
      <figcaption className="absolute inset-x-3 bottom-2 flex items-center justify-between gap-2 text-[11px] font-medium text-canvas">
        <span>Illustrative culinary scene</span>
        <span className="rounded bg-forest/85 px-1.5 py-0.5 font-mono text-[10px] text-gold">
          Vision AI
        </span>
      </figcaption>
    </figure>
  );
}

function CompleteIllustrativePanel({ isSelected, isAvailable }) {
  return (
    <div
      className={`grid h-28 w-full grid-cols-2 overflow-hidden rounded-xl border transition-colors duration-200 ${
        isSelected
          ? "border-gold/45 bg-forest-surface"
          : isAvailable
            ? "border-border bg-forest"
            : "border-[#CFC0A8] bg-[#E7D9C3]/75"
      }`}
    >
      <div className="relative h-full overflow-hidden">
        <img
          src="/images/feature-prep.jpg"
          alt="Illustrative culinary ingredients scene representing combined visual and audio analysis"
          className="h-full w-full object-cover"
        />
        <div
          aria-hidden="true"
          className="absolute inset-0 bg-gradient-to-t from-forest/80 via-transparent to-transparent"
        />
        <span className="absolute bottom-1.5 left-2 text-[10px] font-medium text-canvas">
          Illustrative scene
        </span>
      </div>

      <div
        className={`flex flex-col justify-between p-3 ${
          isSelected || isAvailable ? "text-canvas" : "text-ink"
        }`}
      >
        <span
          className={`text-[10px] font-semibold uppercase tracking-[0.12em] ${
            isSelected || isAvailable ? "text-gold" : "text-ink-muted"
          }`}
        >
          Combined Flow
        </span>
        <div className="space-y-1 text-[11px] leading-snug">
          <p className={isSelected || isAvailable ? "text-champagne" : "text-ink"}>
            Audio Transcript
          </p>
          <p className={isSelected || isAvailable ? "text-accent" : "text-ink-muted"}>
            + Visual Frames
          </p>
        </div>
        <span
          className={`font-mono text-[10px] ${
            isSelected || isAvailable ? "text-champagne/80" : "text-ink-muted"
          }`}
        >
          Dual dependency
        </span>
      </div>
    </div>
  );
}

const OPTIONS = [
  {
    id: "audio",
    title: "Audio Intelligence",
    description: "Understand spoken ingredients, quantities and instructions.",
    icon: Mic,
    providerLabel: "Speech Recognition",
    panel: AudioIllustrativePanel,
    unavailableHint:
      "Requires AWS S3 staging bucket and AWS credentials on the backend.",
  },
  {
    id: "visual",
    title: "Visual Intelligence",
    description: "Understand visible ingredients, cooking actions and utensils.",
    icon: Eye,
    providerLabel: "Visual AI",
    panel: VisualIllustrativePanel,
    unavailableHint: "Requires Gemini API configuration on the backend.",
  },
  {
    id: "complete",
    title: "Complete Analysis",
    description: "Use both audio and visual intelligence.",
    icon: Layers,
    providerLabel: "Audio + Visual",
    panel: CompleteIllustrativePanel,
    unavailableHint:
      "Requires both Speech Recognition and Visual AI to be active.",
  },
];

export function AnalysisModeSelector({
  selectedMode,
  onSelectMode,
  capabilities,
  disabled = false,
}) {
  const audioUnavailable = !capabilities?.audio?.available;

  const availableIds = OPTIONS.filter(
    (opt) => !disabled && capabilities?.[opt.id]?.available
  ).map((opt) => opt.id);

  const handleRadioKeyDown = (event, currentId) => {
    if (
      !["ArrowRight", "ArrowDown", "ArrowLeft", "ArrowUp"].includes(event.key)
    ) {
      return;
    }
    if (availableIds.length === 0) {
      return;
    }
    event.preventDefault();
    const currentIdx = availableIds.indexOf(currentId);
    const step =
      event.key === "ArrowRight" || event.key === "ArrowDown" ? 1 : -1;
    const nextIdx =
      currentIdx === -1
        ? 0
        : (currentIdx + step + availableIds.length) % availableIds.length;
    onSelectMode?.(availableIds[nextIdx]);
  };

  return (
    <section
      aria-labelledby="analysis-selection-heading"
      className="rounded-3xl border border-border bg-surface p-6 text-ink shadow-editorial sm:p-8"
    >
      <div className="flex flex-col gap-2 border-b border-border pb-5 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent-dark">
            Analysis Mode
          </p>
          <h2
            id="analysis-selection-heading"
            className="mt-1 font-serif text-2xl font-semibold text-ink"
          >
            Choose how to inspect this video
          </h2>
          <p className="mt-1 text-sm text-ink-muted">
            Select an available intelligence mode below after your video
            finishes uploading.
          </p>
        </div>
      </div>

      {audioUnavailable && (
        <div
          role="status"
          className="mt-5 flex items-start gap-3 rounded-2xl border border-champagne bg-accent-soft/65 p-4 text-xs leading-relaxed text-ink sm:text-sm"
        >
          <AlertTriangle
            className="mt-0.5 h-4 w-4 shrink-0 text-accent-dark"
            aria-hidden="true"
          />
          <div>
            <p className="font-semibold text-ink">
              Audio Intelligence is temporarily unavailable
            </p>
            <p className="mt-0.5 text-ink-muted">
              {capabilities?.audio?.reason} You can select{" "}
              <strong className="text-ink">Visual Intelligence</strong>{" "}
              independently right now.
            </p>
          </div>
        </div>
      )}

      <div
        role="radiogroup"
        aria-label="Analysis intelligence mode"
        className="mt-6 grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3"
      >
        {OPTIONS.map((option, idx) => {
          const Icon = option.icon;
          const Panel = option.panel;
          const cap = capabilities?.[option.id] || {
            available: false,
            reason: "",
          };
          const isAvailable = cap.available;
          const isSelected = selectedMode === option.id && isAvailable;
          const isBlocked = disabled || !isAvailable;

          return (
            <button
              key={option.id}
              type="button"
              role="radio"
              aria-label={option.title}
              aria-checked={isSelected}
              aria-disabled={!isAvailable}
              disabled={isBlocked}
              onKeyDown={(e) => handleRadioKeyDown(e, option.id)}
              onClick={() => {
                if (!isBlocked) {
                  onSelectMode?.(option.id);
                }
              }}
              className={`group atelier-card-hover relative flex flex-col justify-between rounded-2xl border p-5 text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-surface ${
                idx === 2 ? "md:col-span-2 lg:col-span-1" : ""
              } ${
                !isAvailable
                  ? "cursor-not-allowed border-[#CFC0A8] bg-[#EFE6D8] text-ink"
                  : isSelected
                    ? "-translate-y-0.5 border-2 border-accent bg-forest text-canvas shadow-copper-selected"
                    : disabled
                      ? "cursor-not-allowed border-border bg-canvas/80 opacity-85"
                      : "cursor-pointer border-border bg-canvas hover:bg-surface"
              }`}
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <div
                      className={`atelier-icon flex h-10 w-10 items-center justify-center rounded-xl border ${
                        isSelected
                          ? "border-accent bg-accent text-surface"
                          : isAvailable
                            ? "border-border bg-surface text-forest group-hover:border-accent"
                            : "border-[#C8B8A0] bg-surface text-ink-muted"
                      }`}
                      aria-hidden="true"
                    >
                      <Icon className="h-4.5 w-4.5" strokeWidth={1.85} />
                    </div>
                    <span
                      className={`font-mono text-xs font-medium ${
                        isSelected ? "text-champagne" : "text-ink-muted"
                      }`}
                    >
                      {option.providerLabel}
                    </span>
                  </div>

                  <span
                    className={`inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full border transition-all duration-200 ${
                      isSelected
                        ? "scale-105 border-accent bg-accent text-surface shadow-sm"
                        : isAvailable
                          ? "border-border bg-surface text-transparent group-hover:border-accent"
                          : "border-[#C8B8A0] bg-surface/80 text-transparent"
                    }`}
                    aria-hidden="true"
                  >
                    <Check className="h-3.5 w-3.5" strokeWidth={3} />
                  </span>
                </div>

                <div className="mt-4">
                  <Panel isSelected={isSelected} isAvailable={isAvailable} />
                </div>

                <h3
                  className={`mt-4 font-serif text-lg font-semibold ${
                    isSelected ? "text-canvas" : "text-ink"
                  }`}
                >
                  {option.title}
                </h3>

                <p
                  className={`mt-1.5 text-sm leading-relaxed ${
                    isSelected ? "text-champagne" : "text-ink-muted"
                  }`}
                >
                  {option.description}
                </p>

                {!isAvailable && (
                  <p className="mt-2.5 text-xs font-medium text-ink-muted">
                    {option.unavailableHint}
                  </p>
                )}
              </div>

              <div
                className={`mt-4 flex items-center justify-between gap-2 border-t pt-3 ${
                  isSelected ? "border-gold/25" : "border-border"
                }`}
              >
                <span
                  className={`rounded-full border px-3 py-0.5 text-xs font-semibold ${
                    isSelected
                      ? "border-accent bg-accent text-surface"
                      : isAvailable
                        ? "border-forest/25 bg-forest/10 text-forest"
                        : "border-[#C8B79E] bg-surface text-ink"
                  }`}
                >
                  {isSelected
                    ? "Selected"
                    : isAvailable
                      ? "Available"
                      : "Temporarily Unavailable"}
                </span>

                {isSelected && (
                  <span className="text-xs font-semibold text-gold">
                    Ready for Step 02
                  </span>
                )}
              </div>
            </button>
          );
        })}
      </div>
    </section>
  );
}
