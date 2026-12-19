import { BookOpen, Film, UploadCloud } from "lucide-react";

const STEPS = [
  {
    number: "01",
    icon: UploadCloud,
    title: "Upload Your Video",
    description:
      "Drop in MP4, MOV, or WebM cooking clips. Videos are validated securely and previewed right inside the studio.",
  },
  {
    number: "02",
    icon: Film,
    title: "Analyse Cooking Scenes",
    description:
      "Each cooking stage is prepared cleanly and inspected sequentially to capture ingredients, utensils, and actions.",
  },
  {
    number: "03",
    icon: BookOpen,
    title: "Discover Your Recipe",
    description:
      "Open a structured culinary recipe with ordered instructions, timestamps, provenance badges, and uncertainty notes.",
  },
];

export function HowItWorksSection() {
  return (
    <section
      id="how-it-works"
      aria-labelledby="how-it-works-heading"
      className="relative isolate scroll-mt-20 overflow-hidden border-b border-border bg-canvas py-20 sm:py-24"
    >
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 -z-20 bg-cover bg-center bg-no-repeat opacity-[0.18]"
        style={{ backgroundImage: "url('/images/feature-prep.jpg')" }}
      />
      <div
        aria-hidden="true"
        className="ivory-scrim-section pointer-events-none absolute inset-0 -z-10"
      />

      <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
        <div className="max-w-2xl">
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent-dark">
            How It Works
          </p>
          <h2
            id="how-it-works-heading"
            className="mt-3 font-serif text-3xl font-semibold tracking-tight text-ink sm:text-4xl"
          >
            From raw kitchen footage to structured visual notes.
          </h2>
          <p className="mt-4 text-base leading-relaxed text-ink-muted">
            Three deliberate stages transform real kitchen moments into an
            editorial recipe you can trust and inspect.
          </p>
        </div>

        <ol className="mt-12 grid grid-cols-1 gap-6 md:grid-cols-3">
          {STEPS.map((step, idx) => {
            const Icon = step.icon;
            return (
              <li
                key={step.number}
                style={{ animationDelay: `${idx * 80}ms` }}
                className="group atelier-card-hover animate-card-stagger rounded-2xl border border-border bg-surface p-7 shadow-editorial"
              >
                <div className="flex items-center justify-between border-b border-border/80 pb-4">
                  <span className="font-serif text-2xl font-semibold text-accent-dark tabular-nums">
                    {step.number}
                  </span>
                  <div
                    className="atelier-icon flex h-11 w-11 items-center justify-center rounded-xl border border-border bg-canvas text-forest group-hover:border-accent group-hover:bg-forest group-hover:text-canvas"
                    aria-hidden="true"
                  >
                    <Icon className="h-5 w-5" strokeWidth={1.75} />
                  </div>
                </div>
                <h3 className="mt-6 font-serif text-xl font-semibold text-ink">
                  {step.title}
                </h3>
                <p className="mt-3 text-[15px] leading-relaxed text-ink-muted">
                  {step.description}
                </p>
              </li>
            );
          })}
        </ol>
      </div>
    </section>
  );
}
