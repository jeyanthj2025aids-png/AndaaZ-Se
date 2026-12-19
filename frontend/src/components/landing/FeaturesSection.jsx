import { CheckCircle2, Clock3, ShieldCheck, SlidersHorizontal } from "lucide-react";

const FEATURE_BLOCKS = [
  {
    icon: CheckCircle2,
    badge: "Available Now",
    badgeStyle: "border-forest/25 bg-forest/10 text-forest",
    title: "Visual & Recipe Intelligence",
    description:
      "Inspects cooking scenes to identify visible ingredients, cookware, techniques, and stage transitions, synthesizing them into clear steps.",
  },
  {
    icon: SlidersHorizontal,
    badge: "Honest Provenance",
    badgeStyle: "border-accent/45 bg-accent-soft text-accent-dark",
    title: "Calibrated Uncertainty Labels",
    description:
      "Traditional cooking relies on intuition rather than scales. Every item distinguishes certain observations from approximate and uncertain estimates.",
  },
  {
    icon: Clock3,
    badge: "AWS Integration Staged",
    badgeStyle: "border-border bg-surface-muted text-espresso",
    title: "Multilingual Audio Readiness",
    description:
      "Spoken audio extraction is built in and ready for Tamil, English, and Hindi transcription whenever cloud speech credentials are enabled.",
  },
  {
    icon: ShieldCheck,
    badge: "Evidence-Backed",
    badgeStyle: "border-border bg-surface-muted text-espresso",
    title: "Supporting Frame Evidence",
    description:
      "Every synthesized dish preserves source timestamps and an expandable drawer of frame observations so nothing is hidden.",
  },
];

export function FeaturesSection() {
  return (
    <section
      id="features"
      aria-labelledby="features-heading"
      className="relative isolate scroll-mt-20 overflow-hidden border-b border-border bg-surface-muted/45 py-20 sm:py-24"
    >
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 -z-20 bg-cover bg-center bg-no-repeat opacity-[0.16]"
        style={{ backgroundImage: "url('/images/hero-culinary.jpg')" }}
      />
      <div
        aria-hidden="true"
        className="ivory-scrim-studio pointer-events-none absolute inset-0 -z-10"
      />

      <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
        <div className="grid grid-cols-1 items-start gap-12 lg:grid-cols-12 lg:gap-14">
          <div className="lg:col-span-5">
            <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent-dark">
              Built for Real Kitchens
            </p>
            <h2
              id="features-heading"
              className="mt-3 font-serif text-3xl font-semibold tracking-tight text-ink sm:text-4xl"
            >
              Thoughtful culinary analysis without guesswork.
            </h2>
            <p className="mt-4 text-base leading-relaxed text-ink-muted">
              Every recipe stays anchored in what was actually cooked and
              observed, highlighting approximate{" "}
              <em className="font-serif italic text-ink">andaaz</em>{" "}
              measurements rather than fabricating precision.
            </p>

            <div className="mt-8 grid grid-cols-2 gap-4">
              <figure className="atelier-card-hover group overflow-hidden rounded-2xl border border-border bg-surface p-2 shadow-editorial">
                <div className="overflow-hidden rounded-xl">
                  <img
                    src="/images/feature-prep.jpg"
                    alt="Stone mortar and pestle with crushed pistachios, fresh parsley, and sliced red onion on a wooden board"
                    className="atelier-img-zoom aspect-[4/3] w-full object-cover"
                  />
                </div>
              </figure>
              <figure className="atelier-card-hover group overflow-hidden rounded-2xl border border-border bg-surface p-2 shadow-editorial">
                <div className="overflow-hidden rounded-xl">
                  <img
                    src="/images/feature-tempering.jpg"
                    alt="Whole spices and curry leaves tempering in golden oil inside a dark pan"
                    className="atelier-img-zoom aspect-[4/3] w-full object-cover"
                  />
                </div>
              </figure>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:col-span-7">
            {FEATURE_BLOCKS.map((item) => {
              const Icon = item.icon;
              return (
                <article
                  key={item.title}
                  className="group atelier-card-hover flex flex-col justify-between rounded-2xl border border-border bg-surface p-6 shadow-editorial"
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <div
                        className="atelier-icon flex h-10 w-10 items-center justify-center rounded-xl border border-border bg-canvas text-forest group-hover:border-accent group-hover:bg-accent group-hover:text-surface"
                        aria-hidden="true"
                      >
                        <Icon className="h-5 w-5" strokeWidth={1.8} />
                      </div>
                      <span
                        className={`rounded-full border px-3 py-0.5 text-xs font-semibold ${item.badgeStyle}`}
                      >
                        {item.badge}
                      </span>
                    </div>

                    <h3 className="mt-5 font-serif text-lg font-semibold text-ink">
                      {item.title}
                    </h3>
                    <p className="mt-2 text-sm leading-relaxed text-ink-muted">
                      {item.description}
                    </p>
                  </div>
                </article>
              );
            })}
          </div>
        </div>
      </div>
    </section>
  );
}
